"""Stateful, weighted synthetic-persona opinion panel for event paths.

Each event response is conditional on the persona's current state. Exposure is
explicit and persona-specific; no event-to-population reach is inferred here.
The panel is a modeling device, not a probability sample of voters.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import math
import os
import selectors
import signal
import tempfile
import time
from pathlib import Path
import subprocess
import sys
from typing import Callable, Mapping, Sequence
from zoneinfo import ZoneInfo

from scripts.trajectories.impact_context import context_key, event_context_key


class PanelResponseUnavailable(ValueError):
    """The event response or exposure needed for a panel update is unavailable."""


def load_panel_artifact(path: str | Path, expected_shares: Vector, choice_universe_version: str,
                        baseline_sha256: str) -> tuple[PersonaPanel, str]:
    """Load a frozen panel and bind it to a baseline and choice universe."""
    path = Path(path)
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, Mapping) or value.get("schemaVersion") != 1:
        raise ValueError("unsupported persona panel artifact schema")
    if value.get("choiceUniverseVersion") != choice_universe_version:
        raise ValueError("persona panel choice universe differs from the baseline")
    if value.get("baselineSha256") != baseline_sha256:
        raise ValueError("persona panel was calibrated against a different frozen baseline")
    panel = PersonaPanel.create(
        value.get("states", {}), value.get("weights", {}), value.get("choices", ()),
        expected_shares=expected_shares, weight_basis=value.get("weightBasis", ""),
    )
    if set(panel.choices) != set(expected_shares):
        raise ValueError("persona panel choices differ from the baseline")
    if value.get("initialFingerprint") and value["initialFingerprint"] != panel.fingerprint():
        raise ValueError("persona panel initial fingerprint does not match contents")
    return panel, sha256(raw).hexdigest()


class ExposurePlan:
    """Frozen reviewed exposures or deterministic reach-sensitivity scenarios."""

    def __init__(self, value: Mapping[str, object], panel: PersonaPanel, panel_sha256: str,
                 *, start_date: date, choice_universe_version: str,
                 scenario_name: str | None = None) -> None:
        if value.get("schemaVersion") != 1:
            raise ValueError("unsupported panel exposure plan schema")
        status = value.get("status")
        if status not in {"reviewed", "scenario_assumption"}:
            raise ValueError("exposure plan must be reviewed or an explicitly labeled scenario assumption")
        if value.get("panelSha256") != panel_sha256:
            raise ValueError("exposure plan does not bind to this frozen persona panel")
        if value.get("choiceUniverseVersion") != choice_universe_version:
            raise ValueError("exposure plan choice universe differs from baseline")
        self.status = str(status)
        self.scenario_name: str | None = None
        self.scenario_rate: float | None = None
        self.selection_seed = str(value.get("selectionSeed", "exposure-sensitivity-v1"))
        self.realized_reach_by_event: dict[str, float] = {}
        self.reviewer: str | None = None
        self.reviewed_at: str | None = None
        if status == "reviewed":
            if scenario_name is not None:
                raise ValueError("--exposure-scenario is only valid for a scenario-assumption plan")
            if not isinstance(value.get("reviewer"), str) or not value["reviewer"].strip():
                raise ValueError("exposure plan requires a reviewer")
            if "renseigner" in value["reviewer"].lower() or value["reviewer"].strip().lower() in {"todo", "tbd"}:
                raise ValueError("exposure plan reviewer is still a template placeholder")
            reviewed = value.get("reviewedAt")
            if not isinstance(reviewed, str):
                raise ValueError("exposure plan requires reviewedAt")
            try:
                reviewed_at = datetime.fromisoformat(reviewed.replace("Z", "+00:00"))
            except ValueError:
                raise ValueError("exposure plan reviewedAt must be timezone aware") from None
            if reviewed_at.tzinfo is None or reviewed_at.astimezone(ZoneInfo("Europe/Paris")).date() > start_date:
                raise ValueError("exposure plan review must be timezone-aware and no later than scenario start")
            self.reviewer = value["reviewer"].strip()
            self.reviewed_at = reviewed
        else:
            scenarios = value.get("reachScenarios")
            if not isinstance(scenarios, Mapping) or scenario_name not in scenarios:
                raise ValueError("scenario-assumption plan requires --exposure-scenario naming one supplied reach case")
            rate = scenarios[scenario_name]
            if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate <= 1:
                raise ValueError("selected exposure scenario reach rate must be in [0,1]")
            if value.get("evidenceGrade") != "unmeasured_reach_sensitivity_assumption":
                raise ValueError("scenario exposure plans must preserve the unmeasured-reach evidence grade")
            self.scenario_name = scenario_name
            self.scenario_rate = float(rate)
        policies = value.get("policies")
        if not isinstance(policies, list) or not policies:
            raise ValueError("exposure plan requires at least one event exposure policy")
        self.panel = panel
        self.policies: dict[tuple[str, str], Mapping[str, object]] = {}
        for policy in policies:
            if not isinstance(policy, Mapping):
                raise ValueError("exposure policy entries must be objects")
            kind, intensity = policy.get("eventType"), policy.get("intensity")
            if not isinstance(kind, str) or intensity not in {"zero", "ordinary", "high", "extreme"}:
                raise ValueError("each exposure policy requires eventType and a supported intensity")
            key = (kind, str(intensity))
            if key in self.policies:
                raise ValueError(f"duplicate exposure policy for {key}")
            if status == "reviewed":
                exposures = policy.get("exposureByPersona")
                if not isinstance(exposures, Mapping) or set(exposures) != set(panel.persona_ids):
                    raise ValueError(f"exposure policy {key} must cover the exact frozen persona roster")
                for persona_id, z in exposures.items():
                    if type(z) not in (int, float) or not math.isfinite(z) or not 0 <= z <= 1:
                        raise ValueError(f"invalid exposure for {key}/{persona_id}")
            prompt = policy.get("eventPrompt")
            if not isinstance(prompt, Mapping):
                raise ValueError(f"exposure policy {key} requires eventPrompt")
            if not isinstance(prompt.get("titleTemplate"), str) or not isinstance(prompt.get("descriptionTemplate"), str):
                raise ValueError(f"eventPrompt {key} requires titleTemplate and descriptionTemplate")
            if any("renseigner" in str(prompt[field]).lower() for field in ("titleTemplate", "descriptionTemplate")):
                raise ValueError(f"eventPrompt {key} still contains a template placeholder")
            if not isinstance(policy.get("basis"), str) or len(policy["basis"].strip()) < 20:
                raise ValueError(f"exposure policy {key} requires a substantive basis")
            if not isinstance(policy.get("sourceReference"), str) or not policy["sourceReference"].strip():
                raise ValueError(f"exposure policy {key} requires a sourceReference")
            if "renseigner" in policy["basis"].lower() or "renseigner" in policy["sourceReference"].lower():
                raise ValueError(f"exposure policy {key} still contains a template placeholder")
            self.policies[key] = policy
        self.sha256 = sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                        separators=(",", ":"), allow_nan=False).encode()).hexdigest()

    def provenance_for(self, event: object) -> dict[str, object]:
        policy = self.policy_for(event)
        result = {
            "planSha256": self.sha256,
            "planStatus": self.status,
            "eventType": policy["eventType"],
            "intensity": policy["intensity"],
            "basis": policy["basis"],
            "sourceReference": policy["sourceReference"],
        }
        if self.status == "reviewed":
            result.update({"reviewer": self.reviewer, "reviewedAt": self.reviewed_at,
                           "policyReviewer": policy.get("reviewer", self.reviewer),
                           "policyReviewedAt": policy.get("reviewedAt", self.reviewed_at)})
        else:
            event_key = str(getattr(event, "occurrence_id", getattr(event, "occurrenceId", "")))
            result.update({"exposureScenario": self.scenario_name,
                           "assumedReachRate": self.scenario_rate,
                           "realizedWeightedReach": self.realized_reach_by_event.get(event_key),
                           "selectionMethod": "deterministic_occurrence_weighted_hash_order_fractional_boundary",
                           "selectionSeed": self.selection_seed,
                           "evidenceGrade": "unmeasured_reach_sensitivity_assumption"})
        return result

    def policy_for(self, event: object) -> Mapping[str, object]:
        key = (str(getattr(event, "event_type")), str(getattr(event, "impact_intensity")))
        policy = self.policies.get(key)
        if policy is None:
            raise PanelResponseUnavailable(f"no reviewed exposure policy for event type/intensity {key}")
        return policy

    def exposure_for(self, event: object, _panel: PersonaPanel) -> Mapping[str, float]:
        policy = self.policy_for(event)
        if self.status == "reviewed":
            return policy["exposureByPersona"]  # type: ignore[return-value]
        event_key = str(getattr(event, "occurrence_id", getattr(event, "occurrenceId", "")))
        target = float(self.scenario_rate or 0)
        digest = lambda persona_id: sha256(f"{self.selection_seed}|{self.scenario_name}|{event_key}|{persona_id}".encode()).hexdigest()
        ordered = sorted(self.panel.persona_ids, key=lambda persona_id: (digest(persona_id), persona_id))
        remaining = target
        exposure: dict[str, float] = {}
        for persona_id in ordered:
            if remaining <= 1e-15:
                exposure[persona_id] = 0.0
                continue
            mass = self.panel.weights[persona_id]
            z = min(1.0, remaining / mass)
            exposure[persona_id] = z
            remaining -= z * mass
        self.realized_reach_by_event[event_key] = math.fsum(self.panel.weights[key] * value for key, value in exposure.items())
        return exposure

    def obsv_event(self, event: object, *, start_date: date) -> dict[str, str]:
        policy = self.policy_for(event)
        prompt = policy["eventPrompt"]
        details = getattr(event, "details", {})
        substitutions = {
            "{eventType}": str(getattr(event, "event_type")),
            "{actors}": ", ".join(getattr(event, "actors", ())),
            "{targets}": ", ".join(getattr(event, "targets", ())),
            "{details}": json.dumps(details, sort_keys=True, ensure_ascii=False),
            "{weekIndex}": str(getattr(event, "week_index")),
            "{intensity}": str(getattr(event, "impact_intensity")),
        }
        title = str(prompt["titleTemplate"])
        description = str(prompt["descriptionTemplate"])
        for placeholder, replacement in substitutions.items():
            title = title.replace(placeholder, replacement)
            description = description.replace(placeholder, replacement)
        if any(placeholder in title or placeholder in description for placeholder in substitutions):
            raise PanelResponseUnavailable("an OBSV event-context template contains an unresolved placeholder")
        if len(title.strip()) < 8 or len(description.strip()) < 30:
            raise PanelResponseUnavailable("rendered OBSV event context is too short")
        event_date = getattr(event, "event_date", None) or (start_date + timedelta(weeks=int(getattr(event, "week_index")))).isoformat()
        return {"title": title, "description": description, "occurredAt": event_date}


class ObsvNodeBridge:
    """Persistent bridge with one process-wide deadline and provider-attempt budget.

    Audit entries are written by the Node process *before* each provider request.
    The deadline spans startup, all requests, retries and response transmission.
    """

    def __init__(self, *, persona_index: str | Path, batch: int = 4, concurrency: int = 4,
                 command: Sequence[str] | None = None, deadline_seconds: float = 300,
                 max_provider_attempts: int = 1000, audit_path: str | Path | None = None,
                 diagnostic_capture_path: str | Path | None = None) -> None:
        if type(batch) is not int or batch < 1 or type(concurrency) is not int or concurrency < 1:
            raise ValueError("OBSV batch and concurrency must be positive integers")
        if type(max_provider_attempts) is not int or max_provider_attempts < 1:
            raise ValueError("provider attempt budget must be a positive integer")
        if type(deadline_seconds) not in (int, float) or not math.isfinite(deadline_seconds) or deadline_seconds <= 0:
            raise ValueError("bridge deadline must be a positive finite duration")
        self.deadline = time.monotonic() + deadline_seconds
        self.max_provider_attempts = max_provider_attempts
        if audit_path is None:
            fd, name = tempfile.mkstemp(prefix="obsv-provider-audit-", suffix=".jsonl")
            os.close(fd)
            self.audit_path = Path(name)
        else:
            self.audit_path = Path(audit_path).absolute()
            fd = os.open(self.audit_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        self.diagnostic_capture_path = None
        if diagnostic_capture_path is not None:
            self.diagnostic_capture_path = Path(diagnostic_capture_path).absolute()
            fd = os.open(self.diagnostic_capture_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        root = Path(__file__).resolve().parents[2]
        script = root / "scripts/trajectories/obsv-panel-bridge.ts"
        launch = list(command) if command is not None else [
            "node", "--env-file-if-exists=.env", "--env-file-if-exists=.env.local",
            "--import", "tsx", str(script),
        ]
        env = os.environ.copy()
        env.update({"OBSV_PROVIDER_ATTEMPT_LIMIT": str(max_provider_attempts),
                    "OBSV_PROVIDER_AUDIT_PATH": str(self.audit_path)})
        # Do not inherit a capture destination from a caller's environment.
        env.pop("OBSV_DIAGNOSTIC_CAPTURE_PATH", None)
        if self.diagnostic_capture_path is not None:
            env["OBSV_DIAGNOSTIC_CAPTURE_PATH"] = str(self.diagnostic_capture_path)
        try:
            self.process = subprocess.Popen(launch, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=sys.stderr, bufsize=0, start_new_session=True, env=env)
        except OSError as error:
            raise PanelResponseUnavailable(f"could not start OBSV bridge: {error}") from error
        os.set_blocking(self.process.stdin.fileno(), False)
        os.set_blocking(self.process.stdout.fileno(), False)
        self._buffer = bytearray()
        self.persona_index = str(persona_index)
        self.batch = batch
        self.concurrency = concurrency
        self.last_provenance: dict[str, object] | None = None

    def _abort(self) -> None:
        # The child has its own process group, so its descendants receive SIGKILL too.
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.process.wait()

    def _remaining(self) -> float:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self._abort()
            raise PanelResponseUnavailable("OBSV bridge session deadline exceeded; process group terminated")
        return remaining

    def _wait_fd(self, fd: int, mode: int) -> None:
        with selectors.DefaultSelector() as selector:
            selector.register(fd, mode)
            if not selector.select(self._remaining()):
                self._abort()
                raise PanelResponseUnavailable("OBSV bridge session deadline exceeded; process group terminated")

    def __call__(self, event: Mapping[str, object], states: Mapping[str, Vector]) -> Mapping[str, Vector]:
        self.last_provenance = None
        self._remaining()
        if self.process.poll() is not None or self.process.stdin is None or self.process.stdout is None:
            raise PanelResponseUnavailable("OBSV bridge process is not running")
        seed = sha256(_canonical({"event": event, "personaIds": sorted(states)}).encode()).hexdigest()[:16]
        request = {"event": event, "currentStates": states, "seed": seed,
                   "personaIndex": self.persona_index, "batch": self.batch, "concurrency": self.concurrency}
        payload = (_canonical(request) + "\n").encode()
        try:
            sent = 0
            while sent < len(payload):
                self._wait_fd(self.process.stdin.fileno(), selectors.EVENT_WRITE)
                sent += os.write(self.process.stdin.fileno(), payload[sent:])
            while b"\n" not in self._buffer:
                self._wait_fd(self.process.stdout.fileno(), selectors.EVENT_READ)
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk:
                    raise PanelResponseUnavailable("OBSV bridge closed without a response")
                self._buffer.extend(chunk)
                if len(self._buffer) > 100_000_000:
                    self._abort()
                    raise PanelResponseUnavailable("OBSV bridge response exceeds size limit")
        except (BrokenPipeError, OSError) as error:
            raise PanelResponseUnavailable(f"OBSV bridge I/O failed: {error}") from error
        line, _, remainder = self._buffer.partition(b"\n")
        self._buffer = bytearray(remainder)
        self._remaining()
        try:
            envelope = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise PanelResponseUnavailable("OBSV bridge returned malformed JSON") from error
        if not envelope.get("ok"):
            raise PanelResponseUnavailable(str(envelope.get("error", "OBSV bridge failed")))
        result = envelope.get("result")
        if not isinstance(result, Mapping) or result.get("responses") is None:
            raise PanelResponseUnavailable("OBSV bridge response omitted conditional vectors")
        baselines = result.get("baselines")
        if not isinstance(baselines, Mapping) or set(baselines) != set(states):
            raise PanelResponseUnavailable("OBSV bridge returned an incomplete no-event baseline roster")
        for persona_id, current in states.items():
            observed = baselines[persona_id]
            if not isinstance(observed, Mapping) or any(abs(float(observed[key]) - float(current[key])) > 1e-8 for key in current):
                raise PanelResponseUnavailable(f"OBSV no-event baseline changed for persona {persona_id}")
        responses = result["responses"]
        if not isinstance(responses, Mapping) or set(responses) != set(states):
            raise PanelResponseUnavailable("OBSV bridge returned an incomplete exposed-persona roster")
        diagnostics = result.get("diagnostics", [])
        models = {d.get("resolvedModel") for d in diagnostics if isinstance(d, Mapping) and d.get("resolvedModel")}
        prompts = {d.get("promptSha256") for d in diagnostics if isinstance(d, Mapping) and d.get("promptSha256")}
        self.last_provenance = {
            "provider": "evaluateCurrentStateEvent", "seed": seed,
            "diagnosticPromptVariant": result.get("diagnosticPromptVariant"),
            "diagnosticArmOrder": result.get("diagnosticArmOrder"),
            "model": next(iter(models)) if len(models) == 1 else None,
            "promptSha256": next(iter(prompts)) if len(prompts) == 1 else None,
            "codeVersion": envelope.get("codeVersion"), "codeFiles": envelope.get("codeFiles"),
            "providerAuditPath": str(self.audit_path), "providerAttemptLimit": self.max_provider_attempts,
            "stateTreatment": result.get("stateTreatment"), "evidenceGrade": result.get("evidenceGrade"),
            "claimBoundary": result.get("claimBoundary"), "diagnostics": diagnostics,
        }
        self._remaining()
        return responses  # type: ignore[return-value]

    def close(self) -> None:
        if self.process.poll() is None:
            if self.process.stdin:
                self.process.stdin.close()
            try:
                self.process.wait(timeout=max(0.001, min(1.0, self.deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                self._abort()
        for pipe in (self.process.stdin, self.process.stdout):
            if pipe and not pipe.closed:
                pipe.close()

    def __enter__(self) -> "ObsvNodeBridge":
        return self

    def __exit__(self, *_args) -> None:
        self.close()


Vector = Mapping[str, float]
ResponseFunction = Callable[[Mapping[str, object], Mapping[str, Vector]], Mapping[str, Vector]]


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _vector(value: Vector, choices: Sequence[str], label: str, tolerance: float) -> dict[str, float]:
    if not isinstance(value, Mapping) or set(value) != set(choices):
        raise ValueError(f"{label} must contain exactly the panel choice universe")
    result: dict[str, float] = {}
    for choice in choices:
        number = value[choice]
        if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
            raise ValueError(f"{label}[{choice!r}] must be finite and nonnegative")
        result[choice] = float(number)
    if abs(math.fsum(result.values()) - 1.0) > tolerance:
        raise ValueError(f"{label} must sum to one")
    return result


@dataclass(slots=True)
class PersonaPanel:
    """Current states and fixed population weights for a synthetic panel."""

    persona_ids: tuple[str, ...]
    weights: dict[str, float]
    states: dict[str, dict[str, float]]
    choices: tuple[str, ...]
    weight_basis: str
    # Each persona's state with structural transfers only (no persuasion); `fade` pulls states back toward it.
    anchor: dict[str, dict[str, float]] | None = None

    @classmethod
    def create(
        cls, states: Mapping[str, Vector], weights: Mapping[str, float],
        choices: Sequence[str], *, expected_shares: Vector | None = None,
        weight_basis: str, tolerance: float = 1e-8,
    ) -> "PersonaPanel":
        keys = tuple(choices)
        if not keys or len(set(keys)) != len(keys):
            raise ValueError("choices must be a nonempty unique sequence")
        if not states or set(states) != set(weights):
            raise ValueError("states and explicit weights must have the same nonempty persona roster")
        if not isinstance(weight_basis, str) or not weight_basis.strip():
            raise ValueError("weight_basis must document where the panel weights came from")
        clean_weights: dict[str, float] = {}
        for persona_id, weight in weights.items():
            if not isinstance(persona_id, str) or not persona_id:
                raise ValueError("persona IDs must be nonempty strings")
            if type(weight) not in (int, float) or not math.isfinite(weight) or weight < 0:
                raise ValueError(f"weight for {persona_id!r} must be finite and nonnegative")
            clean_weights[persona_id] = float(weight)
        total_weight = math.fsum(clean_weights.values())
        if total_weight <= 0:
            raise ValueError("panel weights must have positive total")
        clean_weights = {key: value / total_weight for key, value in clean_weights.items()}
        clean_states = {persona_id: _vector(state, keys, f"state {persona_id}", tolerance)
                        for persona_id, state in states.items()}
        panel = cls(tuple(states), clean_weights, clean_states, keys, weight_basis.strip(),
                    {persona_id: dict(state) for persona_id, state in clean_states.items()})
        if expected_shares is not None:
            target = _vector(expected_shares, keys, "expected shares", tolerance)
            aggregate = panel.aggregate()
            if any(abs(aggregate[key] - target[key]) > tolerance for key in keys):
                raise ValueError("weighted panel baseline does not match the requested initial share vector")
        return panel

    def aggregate(self) -> dict[str, float]:
        return {choice: math.fsum(self.weights[persona_id] * self.states[persona_id][choice]
                                  for persona_id in self.persona_ids)
                for choice in self.choices}

    def fingerprint(self) -> str:
        return sha256(_canonical({"ids": self.persona_ids, "weights": self.weights,
                                 "states": self.states, "choices": self.choices,
                                 "weightBasis": self.weight_basis}).encode()).hexdigest()

    def apply_matrix(self, matrix: Mapping[str, Vector]) -> None:
        """Apply a common structural transfer to every persona atomically."""
        clean_matrix = {source: _vector(row, self.choices, f"matrix row {source}", 1e-8)
                        for source, row in matrix.items()}
        if set(clean_matrix) != set(self.choices):
            raise ValueError("matrix must cover exactly the panel choice universe")
        def transfer(states):
            return {persona_id: {destination: math.fsum(states[persona_id][source] * clean_matrix[source][destination]
                                                        for source in self.choices)
                                 for destination in self.choices}
                    for persona_id in self.persona_ids}
        self.states = transfer(self.states)
        if self.anchor is not None:
            self.anchor = transfer(self.anchor)

    def fade(self, retention: float) -> None:
        """Keep `retention` of each persona's deviation from its no-persuasion anchor (a convex mix, so still a simplex)."""
        if type(retention) not in (int, float) or not 0 <= retention <= 1 or self.anchor is None:
            raise ValueError("retention must be in [0, 1] and the panel must have an anchor")
        self.states = {persona_id: {choice: self.anchor[persona_id][choice]
                                    + retention * (self.states[persona_id][choice] - self.anchor[persona_id][choice])
                                    for choice in self.choices}
                       for persona_id in self.persona_ids}

    def apply_event(
        self, event: Mapping[str, object], exposure: Mapping[str, float],
        respond: ResponseFunction, *, cache: "ExactStateResponseCache | None" = None,
        cache_namespace: str = "", tolerance: float = 1e-8, impact_gain: float = 1.0,
    ) -> dict[str, object]:
        """Ask OBSV for exposed current-state responses, then mix by reach.

        ``impact_gain`` scales the size of the update: the mixing weight is ``min(1, gain * reach)``.
        It is a calibration of effect size (fitted on 2022 backtest), not of who is reached.

        ``exposure[id]`` is the probability/fraction of persona ``id`` reached.
        The callback receives only positive-exposure personas and their current
        vectors; it must return their conditional with-event vectors. The state
        changes only after every required response validates successfully.
        """
        if not isinstance(exposure, Mapping) or set(exposure) != set(self.persona_ids):
            raise PanelResponseUnavailable("explicit exposure is required for every panel persona")
        reach: dict[str, float] = {}
        for persona_id in self.persona_ids:
            z = exposure[persona_id]
            if type(z) not in (int, float) or not math.isfinite(z) or not 0 <= z <= 1:
                raise PanelResponseUnavailable(f"exposure for {persona_id!r} must be in [0, 1]")
            reach[persona_id] = float(z)
        active = {persona_id: dict(self.states[persona_id]) for persona_id in self.persona_ids if reach[persona_id] > 0}
        signature = {"event": event, "namespace": cache_namespace, "panel": self.fingerprint()}
        states_before = {persona_id: dict(state) for persona_id, state in self.states.items()}
        resolved: dict[str, dict[str, float]] = {}
        missing = active
        cached_personas: set[str] = set()
        if cache is not None and missing:
            resolved, missing = cache.get_many(signature, missing, self.choices)
            cached_personas = set(resolved)
        if missing:
            try:
                raw = respond(event, missing)
            except Exception as error:
                raise PanelResponseUnavailable(f"OBSV response unavailable: {error}") from error
            if not isinstance(raw, Mapping) or set(raw) != set(missing):
                raise PanelResponseUnavailable("OBSV must return exactly one conditional vector per exposed persona")
            try:
                fresh = {persona_id: _vector(raw[persona_id], self.choices,
                                             f"OBSV response {persona_id}", tolerance)
                         for persona_id in missing}
            except (TypeError, ValueError) as error:
                raise PanelResponseUnavailable(f"OBSV returned an invalid conditional vector: {error}") from error
            resolved.update(fresh)
            if cache is not None:
                cache.put_many(signature, missing, fresh)
        if type(impact_gain) not in (int, float) or not math.isfinite(impact_gain) or impact_gain < 0:
            raise PanelResponseUnavailable("impact_gain must be a finite non-negative number")
        updated: dict[str, dict[str, float]] = {}
        for persona_id in self.persona_ids:
            before = self.states[persona_id]
            z = min(1.0, float(impact_gain) * reach[persona_id])
            after_event = resolved.get(persona_id, before)
            mixed = {choice: (1 - z) * before[choice] + z * after_event[choice]
                     for choice in self.choices}
            updated[persona_id] = _vector(mixed, self.choices, f"updated state {persona_id}", tolerance)
        before_aggregate = self.aggregate()
        self.states = updated
        after_aggregate = self.aggregate()
        delta = {choice: after_aggregate[choice] - before_aggregate[choice] for choice in self.choices}
        return {
            "method": "stateful_persona_panel",
            "weightBasis": self.weight_basis,
            "panelFingerprintBefore": signature["panel"],
            "exposedPersonaCount": len(active),
            "cachedResponsePersonaCount": len(cached_personas),
            "positiveExposureWeight": math.fsum(self.weights[persona_id] * reach[persona_id]
                                                 for persona_id in self.persona_ids),
            "sharesBefore": before_aggregate,
            "sharesAfter": after_aggregate,
            "delta": delta,
            "exposure": reach,
            "impactGain": float(impact_gain),
            "statesBefore": states_before,
            "conditionalResponses": resolved,
            "statesAfter": {persona_id: dict(state) for persona_id, state in self.states.items()},
            "weights": dict(self.weights),
            "claimBoundary": "synthetic panel scenario conditional on explicit exposure and OBSV responses; not an empirical voter effect",
        }


class ExactStateResponseCache:
    """Cache only responses for identical event, persona, model and current state."""

    def __init__(self) -> None:
        self._responses: dict[str, dict[str, float]] = {}

    def _key(self, signature: Mapping[str, object], persona_id: str, state: Vector) -> str:
        return sha256(_canonical({"signature": signature, "personaId": persona_id,
                                  "state": state}).encode()).hexdigest()

    def get_many(self, signature: Mapping[str, object], states: Mapping[str, Vector], choices: Sequence[str]):
        hit: dict[str, dict[str, float]] = {}
        missing: dict[str, Vector] = {}
        for persona_id, state in states.items():
            key = self._key(signature, persona_id, state)
            if key in self._responses:
                hit[persona_id] = _vector(self._responses[key], choices, "cached response", 1e-8)
            else:
                missing[persona_id] = state
        return hit, missing

    def put_many(self, signature: Mapping[str, object], states: Mapping[str, Vector], responses: Mapping[str, Vector]) -> None:
        for persona_id, state in states.items():
            self._responses[self._key(signature, persona_id, state)] = dict(responses[persona_id])


def exact_precomputed_responses(
    impact: Mapping[str, object], event: Mapping[str, object], states: Mapping[str, Vector],
    choices: Sequence[str], *, tolerance: float = 1e-8,
) -> tuple[dict[str, dict[str, float]], dict[str, str]]:
    """Reuse paired OBSV vectors only for a reviewed exact context and exact input state.

    Synthetic precompute baselines conventionally carry `other=0`. Compare
    those baselines to the current represented-choice distribution conditional
    on each persona's fixed `other` share, then restore that share on output.
    Context/type-only matches and aggregate-only contrasts are never cache hits.
    """
    pairs = impact.get("pairedContrasts")
    binding = impact.get("contextBinding")
    required = (impact.get("status") == "selected_hierarchical_impact"
                and impact.get("evidenceGrade") == "synthetic_scenario"
                and impact.get("eventType") == event.get("eventType")
                and impact.get("impactIntensity") == event.get("impactIntensity")
                and isinstance(binding, Mapping)
                and isinstance(pairs, Sequence))
    if not required:
        return {}, {persona_id: "no exact reviewed paired precompute" for persona_id in states}
    try:
        exact_context = context_key(binding) == event_context_key(
            event.get("actors", ()), event.get("targets", ()), event.get("details", {}),
            event.get("weekIndex"), event.get("eventDate"), event.get("subjectId"),
        )
    except (TypeError, ValueError):
        exact_context = False
    if not exact_context or set(binding.get("actors", ())) != set(event.get("actors", ())):
        return {}, {persona_id: "paired precompute context does not match the path event" for persona_id in states}
    by_id: dict[str, Mapping[str, object]] = {}
    for pair in pairs:
        if not isinstance(pair, Mapping) or not isinstance(pair.get("sampleUnitId"), str):
            continue
        persona_id = str(pair["sampleUnitId"])
        if persona_id in by_id:
            raise ValueError(f"paired precompute contains duplicate persona {persona_id!r}")
        by_id[persona_id] = pair
    responses: dict[str, dict[str, float]] = {}
    reasons: dict[str, str] = {}
    for persona_id, state in states.items():
        pair = by_id.get(persona_id)
        baseline = pair.get("inputBaseline") if pair else None
        event_vector = pair.get("eventVector") if pair else None
        if not isinstance(baseline, Mapping) or not isinstance(event_vector, Mapping):
            reasons[persona_id] = "persona is absent from the precomputed paired sample"
            continue
        current = _vector(state, choices, f"current state {persona_id}", tolerance)
        other = current.get("other", 0.0)
        represented = 1.0 - other
        if represented <= 0:
            reasons[persona_id] = "current state has no represented-choice mass"
            continue
        expected = {choice: (current[choice] / represented if choice != "other" else 0.0) for choice in choices}
        try:
            cached_baseline = _vector(baseline, choices, f"cached input baseline {persona_id}", tolerance)
            cached_event = _vector(event_vector, choices, f"cached event response {persona_id}", tolerance)
        except ValueError:
            reasons[persona_id] = "precomputed persona vectors are invalid"
            continue
        if any(abs(expected[choice] - cached_baseline[choice]) > tolerance for choice in choices):
            reasons[persona_id] = "current persona state differs from the precomputed input baseline"
            continue
        restored = {choice: cached_event[choice] * represented if choice != "other" else other for choice in choices}
        responses[persona_id] = _vector(restored, choices, f"restored cached response {persona_id}", tolerance)
        reasons[persona_id] = "exact reviewed context and exact persona baseline matched"
    return responses, reasons


def replay_panel_trace(record: Mapping[str, object], *, tolerance: float = 1e-8) -> dict[str, object]:
    """Deterministically replay and audit a stored stateful panel path record."""
    inputs = record.get("scenarioInputs")
    panel_record = inputs.get("personaPanel") if isinstance(inputs, Mapping) else None
    if not isinstance(panel_record, Mapping):
        raise ValueError("record does not contain a replayable persona panel")
    initial_states = panel_record.get("initialStates")
    weights = panel_record.get("weights")
    choices = panel_record.get("choices")
    if not isinstance(initial_states, Mapping) or not isinstance(weights, Mapping) or not isinstance(choices, Sequence):
        raise ValueError("persona panel replay input is incomplete")
    panel = PersonaPanel.create(initial_states, weights, choices,
                                expected_shares=record.get("baseline", {}).get("shares"),
                                weight_basis=str(panel_record.get("weightBasis", "")), tolerance=tolerance)
    if panel.fingerprint() != panel_record.get("initialFingerprint"):
        raise ValueError("initial persona panel fingerprint does not match the record")
    rows = record.get("eventTrace")
    if not isinstance(rows, Sequence):
        raise ValueError("eventTrace must be a sequence")

    def assert_vector_matches(label: str, expected: object, actual: Mapping[str, float]) -> None:
        if not isinstance(expected, Mapping) or set(expected) != set(panel.choices):
            raise ValueError(f"{label} does not cover the panel choice universe")
        for choice in panel.choices:
            value = expected[choice]
            if type(value) not in (int, float) or not math.isfinite(value) or abs(float(value) - actual[choice]) > tolerance:
                raise ValueError(f"{label} differs from deterministic panel replay")

    retention = panel_record.get("persuasionRetention", 1.0)
    week = 0
    for row in rows:
        if not isinstance(row, Mapping) or not isinstance(row.get("response"), Mapping):
            raise ValueError("malformed event trace row")
        while retention != 1.0 and week < row["weekIndex"]:  # the simulation fades at the start of each later week
            week += 1
            panel.fade(retention)
        assert_vector_matches("event sharesBefore", row.get("sharesBefore"), panel.aggregate())
        transition = row["response"].get("transition")
        if not isinstance(transition, Mapping):
            raise ValueError("event trace row is missing its transition")
        kind = transition.get("kind")
        if kind == "persona_panel_update":
            states_before = transition.get("statesBefore")
            if not isinstance(states_before, Mapping) or set(states_before) != set(panel.persona_ids) or any(
                not isinstance(states_before[persona_id], Mapping) or any(
                    type(states_before[persona_id].get(choice)) not in (int, float)
                    or abs(float(states_before[persona_id][choice]) - panel.states[persona_id][choice]) > tolerance
                    for choice in panel.choices
                ) for persona_id in panel.persona_ids
            ):
                raise ValueError("persona panel pre-event state differs from the frozen trace")
            exposure = transition.get("exposure")
            responses = transition.get("conditionalResponses")
            if not isinstance(exposure, Mapping) or not isinstance(responses, Mapping):
                raise ValueError("persona panel transition is missing exposure or conditional responses")
            derived = panel.apply_event(row, exposure, lambda _event, _states: responses,
                                        cache_namespace="obsv-current-state-response-v1", tolerance=tolerance,
                                        impact_gain=transition.get("impactGain", 1.0))
            states_after = transition.get("statesAfter")
            if not isinstance(states_after, Mapping) or set(states_after) != set(panel.persona_ids) or any(
                not isinstance(states_after[persona_id], Mapping) or any(
                    type(states_after[persona_id].get(choice)) not in (int, float)
                    or abs(float(states_after[persona_id][choice]) - panel.states[persona_id][choice]) > tolerance
                    for choice in panel.choices
                ) for persona_id in panel.persona_ids
            ):
                raise ValueError("persona panel post-event state differs from deterministic replay")
            for field in ("sharesBefore", "sharesAfter", "delta"):
                assert_vector_matches(f"persona transition {field}", transition.get(field), derived[field])
            assert_vector_matches("top-level event sharesAfter", row.get("sharesAfter"), derived["sharesAfter"])
            if transition.get("panelFingerprintBefore") != derived["panelFingerprintBefore"]:
                raise ValueError("persona panel pre-event fingerprint differs from replay")
            if transition.get("weights") != panel.weights or transition.get("weightBasis") != panel.weight_basis:
                raise ValueError("persona panel weights or weight basis differ from replay input")
            for field in ("exposedPersonaCount", "positiveExposureWeight"):
                actual = transition.get(field)
                expected = derived[field]
                if type(actual) not in (int, float) or abs(float(actual) - float(expected)) > tolerance:
                    raise ValueError(f"persona panel {field} differs from deterministic replay")
            if transition.get("method") != derived["method"]:
                raise ValueError("persona panel method differs from replay")

            sources = transition.get("responseSources")
            if not isinstance(sources, Mapping) or set(sources) != set(responses):
                raise ValueError("persona response-source trace does not cover conditional responses")
            allowed_sources = {"exact_paired_precompute", "online_obsv", "exact_state_cache"}
            if any(source not in allowed_sources for source in sources.values()):
                raise ValueError("persona response-source trace contains an unknown source")
            expected_counts = {
                "cachedResponsePersonaCount": sum(source == "exact_state_cache" for source in sources.values()),
                "exactPrecomputedResponseCount": sum(source == "exact_paired_precompute" for source in sources.values()),
                "onlineObsvResponseCount": sum(source == "online_obsv" for source in sources.values()),
            }
            for field, expected in expected_counts.items():
                if transition.get(field) != expected:
                    raise ValueError(f"persona response provenance count {field} is inconsistent")
            exposure_policy = transition.get("exposurePolicy")
            if isinstance(exposure_policy, Mapping):
                realized = exposure_policy.get("realizedWeightedReach")
                if realized is not None and (type(realized) not in (int, float)
                    or abs(float(realized) - float(derived["positiveExposureWeight"])) > tolerance):
                    raise ValueError("exposure-policy realized reach differs from replay")
                if exposure_policy.get("planStatus") == "scenario_assumption":
                    assumed = exposure_policy.get("assumedReachRate")
                    if type(assumed) not in (int, float) or abs(float(assumed) - float(derived["positiveExposureWeight"])) > tolerance:
                        raise ValueError("exposure-policy assumed reach differs from replay")
            if transition.get("obsvProvider") is not None and not isinstance(transition.get("obsvProvider"), Mapping):
                raise ValueError("OBSV provider provenance must be an object or null")
            response = row["response"]
            assert_vector_matches("selected impact delta", response.get("impact"), derived["delta"])
        else:
            for structural in row.get("structuralTransitions", ()):
                matrix = structural.get("effectiveMatrix") if isinstance(structural, Mapping) else None
                if not isinstance(matrix, Mapping):
                    raise ValueError("structural panel transition is missing its effective matrix")
                panel.apply_matrix(matrix)
        assert_vector_matches("weighted persona panel aggregate", row.get("sharesAfter"), panel.aggregate())
    while retention != 1.0 and week < len(record.get("weekly", ())) - 1:
        week += 1
        panel.fade(retention)
    if panel.fingerprint() != panel_record.get("finalFingerprint") or panel.states != panel_record.get("finalStates"):
        raise ValueError("final persona panel differs from the frozen replay record")
    return {"status": "replayed", "eventCount": len(rows), "finalFingerprint": panel.fingerprint(),
            "finalShares": panel.aggregate(), "claimBoundary": "deterministic replay validates mechanics, not scientific response validity"}
