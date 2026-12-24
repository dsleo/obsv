import hashlib
import json
from datetime import date
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

from scripts.trajectories.persona_panel import (
    ExactStateResponseCache, ExposurePlan, ObsvNodeBridge, PanelResponseUnavailable,
    PersonaPanel, exact_precomputed_responses, load_panel_artifact,
)
from scripts.trajectories.build_exposure_plan_template import build_template


class PersonaPanelTests(unittest.TestCase):
    def setUp(self):
        self.choices = ("a", "b", "abstention", "other")
        self.states = {
            "p1": {"a": .8, "b": .1, "abstention": .05, "other": .05},
            "p2": {"a": .2, "b": .6, "abstention": .1, "other": .1},
        }
        self.weights = {"p1": .25, "p2": .75}
        self.target = {key: sum(self.weights[p] * self.states[p][key] for p in self.states)
                       for key in self.choices}
        self.panel = PersonaPanel.create(
            self.states, self.weights, self.choices, expected_shares=self.target,
            weight_basis="fixture: explicitly supplied unequal weights",
        )

    def test_fade_keeps_a_share_of_persuasion_and_leaves_structural_transfers(self):
        self.panel.states["p1"] = {"a": .6, "b": .3, "abstention": .05, "other": .05}  # persuasion moved .2 from a to b
        self.panel.fade(.5)
        self.assertAlmostEqual(self.panel.states["p1"]["a"], .7)
        self.assertAlmostEqual(self.panel.states["p1"]["b"], .2)
        self.assertEqual(self.panel.states["p2"], self.states["p2"])
        identity = {c: {d: float(c == d) for d in self.choices} for c in self.choices}
        withdraw_b = {**identity, "b": {"a": 0.0, "b": 0.0, "abstention": 1.0, "other": 0.0}}
        self.panel.apply_matrix(withdraw_b)
        self.panel.fade(0)  # nothing of the persuasion left: back to the no-persuasion state, with b still withdrawn
        self.assertAlmostEqual(self.panel.states["p1"]["a"], .8)
        self.assertAlmostEqual(self.panel.states["p1"]["b"], 0)
        self.assertAlmostEqual(self.panel.states["p1"]["abstention"], .15)
        with self.assertRaises(ValueError):
            self.panel.fade(1.5)

    def test_impact_gain_scales_the_update_but_not_the_reach(self):
        def respond(event, states):
            return {
                "p1": {"a": .6, "b": .3, "abstention": .05, "other": .05},
                "p2": {"a": .2, "b": .6, "abstention": .1, "other": .1},
            }

        base = self.panel.apply_event({"id": "e1", "context": "fixture"}, {"p1": 1.0, "p2": .5}, respond)
        panel = PersonaPanel.create(self.states, self.weights, self.choices, weight_basis="fixture")
        half = panel.apply_event({"id": "e1", "context": "fixture"}, {"p1": 1.0, "p2": .5}, respond, impact_gain=.5)
        self.assertAlmostEqual(half["positiveExposureWeight"], base["positiveExposureWeight"])
        self.assertEqual(half["impactGain"], .5)
        # gain .5 at full reach moves p1 half as far; p2 (reach .5 -> effective .25) moves half as far too
        self.assertAlmostEqual(half["statesAfter"]["p1"]["a"] - self.states["p1"]["a"],
                               .5 * (base["statesAfter"]["p1"]["a"] - self.states["p1"]["a"]))
        self.assertAlmostEqual(half["statesAfter"]["p2"]["a"] - self.states["p2"]["a"],
                               .5 * (base["statesAfter"]["p2"]["a"] - self.states["p2"]["a"]))

    def test_explicit_weights_conditioned_responses_and_exposure_aggregate(self):
        seen = {}

        def respond(event, states):
            seen.update(states)
            return {
                "p1": {"a": .6, "b": .3, "abstention": .05, "other": .05},
                "p2": {"a": .2, "b": .6, "abstention": .1, "other": .1},
            }

        exposure = {"p1": 1.0, "p2": .5}
        result = self.panel.apply_event({"id": "e1", "context": "fixture"}, exposure, respond)
        self.assertEqual(set(seen), {"p1", "p2"})
        self.assertEqual(seen["p1"], self.states["p1"])
        self.assertAlmostEqual(result["sharesAfter"]["a"], .25 * .6 + .75 * .2)
        self.assertAlmostEqual(result["sharesAfter"]["b"], .25 * .3 + .75 * .6)
        self.assertAlmostEqual(sum(result["sharesAfter"].values()), 1)
        self.assertAlmostEqual(result["positiveExposureWeight"], .625)

    def test_sensitivity_plan_fixes_reach_case_but_samples_per_occurrence(self):
        value = {
            "schemaVersion": 1, "status": "scenario_assumption",
            "evidenceGrade": "unmeasured_reach_sensitivity_assumption",
            "panelSha256": "panel-hash", "choiceUniverseVersion": "choices-v1",
            "selectionSeed": "fixture-seed", "reachScenarios": {"half": .5},
            "policies": [{
                "eventType": "debate", "intensity": "ordinary",
                "eventPrompt": {"titleTemplate": "Scenario {eventType}",
                                "descriptionTemplate": "Hypothetical campaign event for {actors}; {details}"},
                "basis": "Unmeasured reach sensitivity assumption for a fixture.",
                "sourceReference": "fixture-no-observed-audience",
            }],
        }
        plan = ExposurePlan(value, self.panel, "panel-hash", start_date=date(2027, 1, 4),
                            choice_universe_version="choices-v1", scenario_name="half")
        event1 = SimpleNamespace(event_type="debate", impact_intensity="ordinary", occurrence_id="event-1")
        event2 = SimpleNamespace(event_type="debate", impact_intensity="ordinary", occurrence_id="event-2")
        exposure1 = plan.exposure_for(event1, self.panel)
        exposure2 = plan.exposure_for(event2, self.panel)
        self.assertEqual(exposure1, plan.exposure_for(event1, self.panel))
        for exposure in (exposure1, exposure2):
            self.assertAlmostEqual(sum(self.panel.weights[key] * exposure[key] for key in exposure), .5)
        provenance = plan.provenance_for(event1)
        self.assertEqual(provenance["selectionMethod"],
                         "deterministic_occurrence_weighted_hash_order_fractional_boundary")
        self.assertEqual(provenance["exposureScenario"], "half")
        self.assertAlmostEqual(provenance["assumedReachRate"], .5)
        self.assertAlmostEqual(provenance["realizedWeightedReach"], .5)

    def test_zero_exposure_skips_obsv_and_missing_exposure_is_unavailable(self):
        result = self.panel.apply_event({"id": "e"}, {"p1": 0, "p2": 0},
                                        lambda *_: self.fail("no persona is exposed"))
        self.assertEqual(result["sharesAfter"], self.target)
        before = self.panel.fingerprint()
        with self.assertRaises(PanelResponseUnavailable):
            self.panel.apply_event({"id": "e"}, {"p1": 1}, lambda *_: {})
        self.assertEqual(self.panel.fingerprint(), before)

    def test_invalid_or_partial_obsv_response_does_not_partially_update_panel(self):
        before = self.panel.fingerprint()
        invalid = {"p1": {"a": .8, "b": .8, "abstention": 0, "other": 0},
                   "p2": self.states["p2"]}
        with self.assertRaises(PanelResponseUnavailable):
            self.panel.apply_event({"id": "e"}, {"p1": 1, "p2": 1}, lambda *_: invalid)
        self.assertEqual(self.panel.fingerprint(), before)
        with self.assertRaises(PanelResponseUnavailable):
            self.panel.apply_event({"id": "e"}, {"p1": 1, "p2": 0}, lambda *_: {})
        self.assertEqual(self.panel.fingerprint(), before)

    def test_cache_reuses_only_exact_event_context_panel_state_and_namespace(self):
        cache = ExactStateResponseCache()
        calls = []

        def identity(_event, states):
            calls.append(tuple(states))
            return states

        exposure = {"p1": 1, "p2": 0}
        first = self.panel.apply_event({"id": "same", "context": "A"}, exposure, identity,
                                       cache=cache, cache_namespace="model-prompt-v1")
        second = self.panel.apply_event({"id": "same", "context": "A"}, exposure, identity,
                                        cache=cache, cache_namespace="model-prompt-v1")
        self.assertEqual(first["cachedResponsePersonaCount"], 0)
        self.assertEqual(second["cachedResponsePersonaCount"], 1)
        self.assertEqual(len(calls), 1)
        self.panel.apply_event({"id": "same", "context": "B"}, exposure, identity,
                               cache=cache, cache_namespace="model-prompt-v1")
        self.panel.apply_event({"id": "same", "context": "A"}, exposure, identity,
                               cache=cache, cache_namespace="model-prompt-v2")
        self.assertEqual(len(calls), 3)

    def test_panel_requires_explicit_weights_and_must_match_initial_baseline(self):
        with self.assertRaisesRegex(ValueError, "explicit weights"):
            PersonaPanel.create(self.states, {}, self.choices, weight_basis="unknown")
        with self.assertRaisesRegex(ValueError, "does not match"):
            PersonaPanel.create(self.states, self.weights, self.choices,
                                expected_shares={"a": .25, "b": .25, "abstention": .25, "other": .25},
                                weight_basis="fixture")

    def test_precompute_is_reused_only_for_exact_reviewed_context_and_persona_baseline(self):
        choices = ("a", "b", "abstention", "other")
        event = {"eventType": "debate", "impactIntensity": "ordinary",
                 "actors": ["actor-a"], "targets": ["target-b"], "details": {"debateId": "d1"},
                 "weekIndex": 3, "eventDate": "2027-03-01", "subjectId": None}
        binding = {
            "matchPolicy": "exact_event_context", "actors": ["actor-a"], "targets": ["target-b"],
            "eventDetails": {"debateId": "d1"}, "weekIndex": 3, "eventDate": "2027-03-01",
            "subjectId": None, "reviewer": "reviewer", "rationale": "Exact scenario fixture binding for test.",
            "reviewedAt": "2026-12-01T10:00:00Z",
        }
        current = {"p1": {"a": .4, "b": .4, "abstention": .1, "other": .1}}
        baseline = {"a": 4 / 9, "b": 4 / 9, "abstention": 1 / 9, "other": 0.0}
        event_vector = {"a": 3 / 9, "b": 5 / 9, "abstention": 1 / 9, "other": 0.0}
        impact = {"status": "selected_hierarchical_impact", "evidenceGrade": "synthetic_scenario",
                  "eventType": "debate", "impactIntensity": "ordinary",
                  "contextBinding": binding,
                  "pairedContrasts": [{"sampleUnitId": "p1", "inputBaseline": baseline,
                                       "controlVector": baseline, "eventVector": event_vector}]}
        reused, reasons = exact_precomputed_responses(impact, event, current, choices)
        self.assertIn("p1", reused)
        self.assertAlmostEqual(reused["p1"]["a"], .3)
        self.assertAlmostEqual(reused["p1"]["b"], .5)
        self.assertAlmostEqual(reused["p1"]["other"], .1)
        self.assertIn("exact reviewed context", reasons["p1"])

        changed_context = dict(event, details={"debateId": "different"})
        self.assertEqual(exact_precomputed_responses(impact, changed_context, current, choices)[0], {})
        changed_state = {"p1": dict(current["p1"], a=.41, b=.39)}
        self.assertEqual(exact_precomputed_responses(impact, event, changed_state, choices)[0], {})

    def test_panel_file_is_frozen_to_baseline_and_exposure_policy_is_reviewed_and_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "panel.json"
            value = {
                "schemaVersion": 1, "choiceUniverseVersion": "choices-v1", "baselineSha256": "baseline-hash",
                "states": self.states, "weights": self.weights, "choices": list(self.choices),
                "weightBasis": "fixture weights",
            }
            path.write_text(json.dumps(value))
            panel, digest = load_panel_artifact(path, self.target, "choices-v1", "baseline-hash")
            self.assertEqual(panel.aggregate(), self.target)
            with self.assertRaisesRegex(ValueError, "different frozen baseline"):
                load_panel_artifact(path, self.target, "choices-v1", "different-hash")
            exposure_value = {
                "schemaVersion": 1, "status": "reviewed", "panelSha256": digest, "choiceUniverseVersion": "choices-v1",
                "reviewer": "reviewer", "reviewedAt": "2026-12-01T10:00:00Z",
                "policies": [{
                    "eventType": "debate", "intensity": "ordinary",
                    "exposureByPersona": {"p1": .5, "p2": 1.0},
                    "eventPrompt": {"titleTemplate": "Scenario {eventType}",
                                    "descriptionTemplate": "Campaign event for {actors}; details {details}"},
                    "basis": "Reviewed exposure assumption for this path fixture.",
                    "sourceReference": "analyst-scenario-fixture",
                }],
            }
            plan = ExposurePlan(exposure_value, panel, digest, start_date=date(2027, 1, 4),
                                choice_universe_version="choices-v1")
            event = SimpleNamespace(event_type="debate", impact_intensity="ordinary", actors=("a",),
                                    targets=(), details={"id": "d1"}, week_index=2, event_date=None)
            self.assertEqual(plan.exposure_for(event, panel), {"p1": .5, "p2": 1.0})
            rendered = plan.obsv_event(event, start_date=date(2027, 1, 4))
            self.assertIn("a", rendered["description"])
            self.assertEqual(rendered["occurredAt"], "2027-01-18")
            exposure_value["policies"][0]["exposureByPersona"].pop("p2")
            with self.assertRaisesRegex(ValueError, "exact frozen persona roster"):
                ExposurePlan(exposure_value, panel, digest, start_date=date(2027, 1, 4),
                             choice_universe_version="choices-v1")

    def test_obsv_node_bridge_jsonl_round_trip_validates_state_baseline(self):
        state = {"a": .4, "b": .3, "abstention": .2, "other": .1}
        fake_bridge = (
            "import json,sys\n"
            "for line in sys.stdin:\n"
            " r=json.loads(line); s=r['currentStates']; "
            "print(json.dumps({'ok':True,'result':{'responses':s,'baselines':s,'stateTreatment':'test',"
            "'evidenceGrade':'fixture','claimBoundary':'fixture','diagnostics':[]}}),flush=True)\n"
        )
        bridge = ObsvNodeBridge(persona_index="fixture-index", command=[sys.executable, "-u", "-c", fake_bridge])
        try:
            self.assertEqual(bridge({"title": "fixture", "description": "fixture event", "occurredAt": "2027-01-01"},
                                    {"persona": state}), {"persona": state})
            self.assertEqual(bridge.last_provenance["provider"], "evaluateCurrentStateEvent")
        finally:
            bridge.close()

    def test_raw_baseline_rejection_from_bridge_leaves_panel_and_cache_unchanged(self):
        fake = ("import json,sys\n"
                "sys.stdin.readline()\n"
                "print(json.dumps({'ok':False,'error':'OBSV raw no-event baseline differs from the current represented-choice state'}),flush=True)\n")
        before = self.panel.fingerprint()
        cache = ExactStateResponseCache()
        with ObsvNodeBridge(persona_index="fixture", command=[sys.executable, "-u", "-c", fake],
                            deadline_seconds=2, max_provider_attempts=1) as bridge:
            with self.assertRaisesRegex(PanelResponseUnavailable, "raw no-event baseline differs"):
                self.panel.apply_event({"title": "fixture"}, {"p1": 1, "p2": 1}, bridge,
                                       cache=cache, cache_namespace="fixture")
        self.assertEqual(self.panel.fingerprint(), before)
        self.assertEqual(cache._responses, {})

    def test_obsv_deadline_terminates_hung_bridge_and_closes_pipes(self):
        import time
        fake = "import sys,time\nsys.stdin.readline()\ntime.sleep(30)\n"
        bridge = ObsvNodeBridge(persona_index="fixture", command=[sys.executable, "-u", "-c", fake],
                                deadline_seconds=.25, max_provider_attempts=2)
        started = time.monotonic()
        try:
            with self.assertRaisesRegex(PanelResponseUnavailable, "deadline exceeded"):
                bridge({"title": "fixture"}, {"p": {"a": 1.0}})
            self.assertLess(time.monotonic() - started, 2)
            self.assertIsNotNone(bridge.process.poll())
        finally:
            bridge.close()

    def test_bridge_records_resolved_model_and_prompt_provenance(self):
        fake = ("import json,sys\n"
                "r=json.loads(sys.stdin.readline()); s=r['currentStates']; "
                "print(json.dumps({'ok':True,'codeVersion':'code','codeFiles':[],"
                "'result':{'responses':s,'baselines':s,'diagnostics':[{'resolvedModel':'resolved',"
                "'promptSha256':'prompt','requestSha256':'request'}]}}),flush=True)\n")
        with ObsvNodeBridge(persona_index="fixture", command=[sys.executable, "-u", "-c", fake],
                            deadline_seconds=2, max_provider_attempts=1) as bridge:
            bridge({"title": "fixture"}, {"p": {"a": 1.0}})
            self.assertEqual(bridge.last_provenance['model'], 'resolved')
            self.assertEqual(bridge.last_provenance['promptSha256'], 'prompt')
            self.assertEqual(bridge.last_provenance['codeVersion'], 'code')

    def test_exposure_template_is_explicitly_draft_and_never_fills_zero_reach(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "panel.json"
            path.write_text(json.dumps({
                "schemaVersion": 1, "choiceUniverseVersion": "choices-v1",
                "states": self.states,
            }))
            template = build_template(path)
            self.assertEqual(template["status"], "draft")
            self.assertTrue(template["policies"])
            self.assertTrue(all(value is None for value in template["policies"][0]["exposureByPersona"].values()))


if __name__ == "__main__":
    unittest.main()
