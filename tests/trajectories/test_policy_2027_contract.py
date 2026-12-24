import unittest
from unittest import mock
import json
import tempfile
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from scripts.trajectories.coupled_demo import run_coupled_demo
from types import SimpleNamespace

from scripts.trajectories.coupled_simulation import _capped_planned_events, run_coupled_path
from scripts.trajectories.policy_2027 import POLICY_VERSION, make_options, make_scheduled_events
from scripts.trajectories.ontology import CampaignState
from scripts.trajectories.run_2027 import coverage_by_event_type
from scripts.trajectories import gdelt_candidate_review
from scripts.trajectories.persona_panel import PersonaPanel, replay_panel_trace


class Policy2027ContractTests(unittest.TestCase):
    def test_2027_runner_uses_strict_aggregate_impacts(self):
        root = Path(__file__).resolve().parents[2]
        baseline = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        with patch("scripts.trajectories.coupled_demo.run_coupled_path", return_value={}) as runner:
            run_coupled_demo(seed=2027, weeks=1, baseline_path=baseline, policy_2027=True)
        options = runner.call_args.kwargs
        self.assertNotIn("impact_transform", options)
        self.assertNotIn("structural_row_policy", options)
        self.assertEqual(options["generator_provenance"]["campaignOptionPolicy"], POLICY_VERSION)

    def test_2027_coupled_path_advances_weighted_panel_from_explicit_exposure(self):
        root = Path(__file__).resolve().parents[2]
        baseline_path = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        baseline = json.loads(baseline_path.read_text())
        shares = baseline["shares"]
        panel = PersonaPanel.create(
            {"fixture-panel": shares}, {"fixture-panel": 1.0}, tuple(shares),
            expected_shares=shares, weight_basis="test fixture: one synthetic panel unit",
        )
        exposure_calls = []

        def exposure(event, current_panel):
            exposure_calls.append(event.occurrence_id)
            return {persona_id: 1.0 for persona_id in current_panel.persona_ids}

        def respond(_event, states):
            result = {}
            for persona_id, state in states.items():
                updated = dict(state)
                positive = [key for key, value in updated.items()
                            if key not in {"abstention", "other"} and value > .001]
                if len(positive) > 1:
                    updated[positive[0]] -= .001
                    updated[positive[1]] += .001
                result[persona_id] = updated
            return result

        result = run_coupled_demo(seed=2027, weeks=4, baseline_path=baseline_path,
                                  policy_2027=True, persona_panel=panel,
                                  panel_exposure_policy=exposure, panel_response=respond)
        self.assertTrue(exposure_calls)
        self.assertEqual(result["opinionResponseMechanism"], "stateful_weighted_persona_panel_with_explicit_exposure")
        replay = replay_panel_trace(result)
        self.assertEqual(replay["status"], "replayed")
        updates = [row for row in result["eventTrace"]
                   if row["response"]["transition"].get("kind") == "persona_panel_update"]
        self.assertTrue(updates)
        for row in updates:
            transition = row["response"]["transition"]
            self.assertEqual(transition["statesBefore"].keys(), transition["statesAfter"].keys())
            self.assertEqual(transition["exposedPersonaCount"], 1)
            self.assertAlmostEqual(sum(row["sharesAfter"].values()), 1.0)
        final_panel = panel.aggregate()
        final_path = result["weekly"][-1]["sharesAfter"]
        for choice in final_path:
            self.assertAlmostEqual(final_panel[choice], final_path[choice])
        tampered = json.loads(json.dumps(result))
        target = next(row for row in tampered["eventTrace"]
                      if row["response"]["transition"].get("kind") == "persona_panel_update")
        target["response"]["transition"]["statesAfter"]["fixture-panel"]["other"] += .01
        with self.assertRaisesRegex(ValueError, "post-event state"):
            replay_panel_trace(tampered)

        for field, mutate, message in (
            ("delta", lambda t: t["delta"].__setitem__("other", t["delta"]["other"] + .01), "delta"),
            ("response-source-count", lambda t: t.__setitem__("onlineObsvResponseCount", 0), "provenance count"),
            ("exposure-weight", lambda t: t.__setitem__("positiveExposureWeight", .5), "positiveExposureWeight"),
        ):
            with self.subTest(field=field):
                changed = json.loads(json.dumps(result))
                target = next(row for row in changed["eventTrace"]
                              if row["response"]["transition"].get("kind") == "persona_panel_update")
                mutate(target["response"]["transition"])
                with self.assertRaisesRegex(ValueError, message):
                    replay_panel_trace(changed)

    def test_stateful_event_mixes_exact_precompute_and_fallback_then_replays(self):
        root = Path(__file__).resolve().parents[2]
        baseline_path = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        baseline = json.loads(baseline_path.read_text())
        shares = baseline["shares"]
        weights = {"cached": .4, "fallback": .4, "unexposed": .2}
        states = {persona_id: dict(shares) for persona_id in weights}
        panel = PersonaPanel.create(states, weights, tuple(shares), expected_shares=shares,
                                    weight_basis="test fixture: mixed exact and fallback exposure")
        fallback_calls = []

        def shifted(state, amount):
            result = dict(state)
            candidates = [key for key, value in result.items()
                          if key not in {"abstention", "other"} and value > amount]
            result[candidates[0]] -= amount
            result[candidates[1]] += amount
            return result

        def exact_fixture_lookup(items, choices, **_kwargs):
            result = {}
            for item in items:
                event = item.to_dict()
                state = states["cached"]
                represented = 1 - state.get("other", 0.0)
                conditional = {choice: (state[choice] / represented if choice != "other" else 0.0)
                               for choice in choices}
                binding = {
                    "matchPolicy": "exact_event_context", "actors": list(event["actors"]),
                    "targets": list(event["targets"]), "eventDetails": event["details"],
                    "weekIndex": event["weekIndex"], "eventDate": event["eventDate"],
                    "subjectId": event["subjectId"], "reviewer": "fixture reviewer",
                    "rationale": "Exact generated event context used for an end-to-end fixture.",
                    "reviewedAt": "2026-12-01T10:00:00Z",
                }
                result[item.occurrence_id] = {
                    "status": "selected_hierarchical_impact", "evidenceGrade": "synthetic_scenario",
                    "eventType": event["eventType"], "impactIntensity": event["impactIntensity"],
                    "contextBinding": binding,
                    "pairedContrasts": [{"sampleUnitId": "cached", "inputBaseline": conditional,
                                         "controlVector": conditional, "eventVector": conditional}],
                }
            return result

        def exposure(_event, current_panel):
            return {persona_id: float(persona_id in {"cached", "fallback"})
                    for persona_id in current_panel.persona_ids}

        def fallback(event, requested_states):
            fallback_calls.append((event.occurrence_id, tuple(sorted(requested_states))))
            return {persona_id: shifted(state, .003) for persona_id, state in requested_states.items()}

        fallback.last_provenance = {"provider": "fixture_fallback", "version": "test-v1"}
        with patch("scripts.trajectories.coupled_simulation.lookup_event_impacts",
                   side_effect=exact_fixture_lookup):
            first = run_coupled_demo(seed=2047, weeks=4, baseline_path=baseline_path,
                                     policy_2027=True, persona_panel=panel,
                                     panel_exposure_policy=exposure, panel_response=fallback)
            first_calls = list(fallback_calls)
            fallback_calls.clear()
            replay_panel = PersonaPanel.create(states, weights, tuple(shares), expected_shares=shares,
                                               weight_basis="test fixture: mixed exact and fallback exposure")
            second = run_coupled_demo(seed=2047, weeks=4, baseline_path=baseline_path,
                                      policy_2027=True, persona_panel=replay_panel,
                                      panel_exposure_policy=exposure, panel_response=fallback)

        updates = [row for row in first["eventTrace"]
                   if row["response"]["transition"].get("kind") == "persona_panel_update"]
        self.assertTrue(updates)
        self.assertTrue(first_calls)
        for row in updates:
            transition = row["response"]["transition"]
            self.assertEqual(transition["exposedPersonaCount"], 2)
            self.assertAlmostEqual(transition["positiveExposureWeight"], .8)
            self.assertEqual(transition["responseSources"], {
                "cached": "exact_paired_precompute", "fallback": "online_obsv",
            })
            self.assertEqual(transition["exactPrecomputedResponseCount"], 1)
            self.assertEqual(transition["onlineObsvResponseCount"], 1)
            self.assertEqual(transition["obsvProvider"], {"provider": "fixture_fallback", "version": "test-v1"})
            self.assertEqual(transition["statesAfter"]["unexposed"], transition["statesBefore"]["unexposed"])
            weighted = {choice: sum(transition["weights"][persona_id] * state[choice]
                                    for persona_id, state in transition["statesAfter"].items())
                        for choice in shares}
            for choice in shares:
                self.assertAlmostEqual(weighted[choice], row["sharesAfter"][choice])
        self.assertEqual(first["eventTrace"], second["eventTrace"])
        self.assertEqual(first["recordHash"], second["recordHash"])
        self.assertEqual(replay_panel_trace(first)["status"], "replayed")

    def test_missing_path_exposure_is_unavailable_not_zero_effect(self):
        root = Path(__file__).resolve().parents[2]
        baseline_path = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        shares = json.loads(baseline_path.read_text())["shares"]
        panel = PersonaPanel.create({"fixture-panel": shares}, {"fixture-panel": 1.0}, tuple(shares),
                                    expected_shares=shares, weight_basis="test fixture")
        response_calls = []
        result = run_coupled_demo(
            seed=2027, weeks=4, baseline_path=baseline_path, policy_2027=True,
            persona_panel=panel, panel_exposure_policy=lambda *_: {},
            panel_response=lambda *_: response_calls.append("called"),
        )
        unavailable = [row for row in result["eventTrace"] if row["response"]["status"] == "impact_unavailable"]
        self.assertTrue(unavailable)
        for row in unavailable:
            transition = row["response"]["transition"]
            self.assertEqual(transition["sharesBefore"], transition["sharesAfter"])
            self.assertIn("explicit exposure", transition["reason"])
        self.assertEqual(response_calls, [])

    def test_malformed_current_state_response_is_recorded_unavailable_without_panel_mutation(self):
        root = Path(__file__).resolve().parents[2]
        baseline_path = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        shares = json.loads(baseline_path.read_text())["shares"]
        panel = PersonaPanel.create({"fixture-panel": shares}, {"fixture-panel": 1.0}, tuple(shares),
                                    expected_shares=shares, weight_basis="test fixture")

        def malformed(_event, states):
            return {persona_id: {choice: .5 for choice in state}
                    for persona_id, state in states.items()}

        result = run_coupled_demo(seed=2027, weeks=4, baseline_path=baseline_path, policy_2027=True,
                                  persona_panel=panel,
                                  panel_exposure_policy=lambda _event, current: {key: 1.0 for key in current.persona_ids},
                                  panel_response=malformed)
        unavailable = [row for row in result["eventTrace"] if row["response"]["status"] == "impact_unavailable"]
        self.assertTrue(unavailable)
        for row in unavailable:
            reason = row["response"]["transition"]["reason"]
            self.assertTrue("invalid conditional vector" in reason or "inactive choice" in reason, reason)
            self.assertEqual(row["sharesBefore"], row["sharesAfter"])

    def test_single_persona_and_projection_are_rejected(self):
        args = (None, None, None, None, None)
        with self.assertRaisesRegex(ValueError, "single persona"):
            run_coupled_path(*args, weeks=1, seed=1, impact_sampling="paired_unit")
        with self.assertRaisesRegex(ValueError, "transforms are not supported"):
            run_coupled_path(*args, weeks=1, seed=1, impact_transform=lambda *_: ({}, {}))

    def test_impact_coverage_breakdown_keeps_unavailable_and_controls_distinct(self):
        groups = coverage_by_event_type([
            {"eventType": "debate", "impactIntensity": "high", "response": {"status": "impact_unavailable"}},
            {"eventType": "debate", "impactIntensity": "zero", "response": {"status": "selected_hierarchical_impact"}},
        ])
        coverage_by_event_type([{"eventType": "withdrawal", "response": {"status": "structural_transfer_only"}}], groups)
        self.assertEqual(groups["debate"]["statuses"], {"impact_unavailable": 1, "selected_hierarchical_impact": 1})
        self.assertEqual(groups["debate"]["intensities"], {"high": 1, "zero": 1})
        self.assertEqual(groups["debate"]["statusesByIntensity"]["high"], {"impact_unavailable": 1})
        self.assertEqual(sum(row["eventCount"] for row in groups.values()), 3)

    def test_rolling_policy_keeps_debates_on_original_weeks(self):
        shares = {"a": .4, "b": .3, "c": .3}
        full = make_scheduled_events("full", 17, 7, shares, tuple(shares))[0][4]
        rolling = make_scheduled_events("rolling", 15, 7, shares, tuple(shares), week_offset=2)[0][2]
        debates = lambda events: [event for event in events if str(event.event_type) == "debate"]
        self.assertEqual(len(debates(full)), 1)
        self.assertEqual(debates(full)[0].actors, debates(rolling)[0].actors)
        self.assertEqual(dict(debates(full)[0].details)["debate_id"], dict(debates(rolling)[0].details)["debate_id"])

    def test_withdrawn_candidate_cannot_endorse_ratify_or_be_endorsed(self):
        state = CampaignState.initial({"a": "withdrawn", "b": "active", "c": "active"})
        offered = make_options("withdrawn-check", 7)(state, {}, 2)
        for event in offered:
            self.assertFalse("a" in event.actors + event.targets, f"{event.event_type} involves withdrawn candidate")
        self.assertTrue(any(str(e.event_type) == "endorsement" and e.actors == ("b",) for e in offered))

    def test_programmatic_rolling_calendar_cannot_misstate_its_offset(self):
        root = Path(__file__).resolve().parents[2]
        baseline = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        with self.assertRaisesRegex(ValueError, "start and week offset"):
            run_coupled_demo(seed=7, weeks=2, baseline_path=baseline, policy_2027=True,
                             calendar_start="2027-01-04", calendar_week_offset=1)

    def test_coverage_separates_identity_controls_from_nonzero_levels(self):
        root = Path(__file__).resolve().parents[2]
        baseline = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        result = run_coupled_demo(seed=2027, weeks=2, baseline_path=baseline, policy_2027=True)
        coverage = result["impactCoverage"]
        self.assertEqual(coverage["selectedImpactCount"], coverage["selectedZeroIntensityControlCount"] + coverage["selectedNonzeroIntensityImpactCount"])

    def test_infeasible_impact_preserves_shares_and_replay_explains_rejection(self):
        root = Path(__file__).resolve().parents[2]
        baseline = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        library = root / "data/trajectories/impact-library/precomputed-context-seed2042-pathcomplete-2026-12-17.json"
        # This seed's infeasible cells come from a quick run of charges, which campaign timing now prevents.
        with mock.patch("scripts.trajectories.coupled_demo.replace", lambda legal, **_: legal):
            result = run_coupled_demo(seed=2042, weeks=17, baseline_path=baseline, policy_2027=True,
                                      impact_library_path=library, parameter_mode="posterior", calendar_start="2026-12-21")
        rejected = [row for row in result["eventTrace"] if row["response"]["transition"].get("label") == "infeasible_precomputed_impact_rejected"]
        self.assertGreaterEqual(len(rejected), 1)
        for row in rejected:
            response = row["response"]
            transition = response["transition"]
            self.assertEqual(response["status"], "impact_unavailable")
            self.assertEqual(transition["sharesBefore"], transition["sharesAfter"])
            self.assertIn("infeasible", transition["rejectionReason"])
            self.assertTrue(any(transition["rejectedProjectedDelta"].values()))
        self.assertGreaterEqual(result["impactCoverage"]["unavailableImpactCount"], len(rejected))

    def test_invalid_impact_is_not_silently_treated_as_infeasible(self):
        root = Path(__file__).resolve().parents[2]
        baseline = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        # A 4-week horizon cannot admit planned context under the share cap; disable it so impacts are reached.
        with patch("scripts.trajectories.policy_2027.UNTARGETED_CONTEXT_SHARE_CAP", 1.0), \
             patch("scripts.trajectories.coupled_simulation.apply_aggregate_delta", side_effect=ValueError("invalid impact data")):
            with self.assertRaisesRegex(ValueError, "invalid impact data"):
                run_coupled_demo(seed=2027, weeks=4, baseline_path=baseline, policy_2027=True)

    def test_weekly_ids_include_planned_and_sampled_events_in_order(self):
        root = Path(__file__).resolve().parents[2]
        baseline = root / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
        # A 4-week horizon cannot admit planned context under the share cap; disable it to exercise planned events.
        with patch("scripts.trajectories.policy_2027.UNTARGETED_CONTEXT_SHARE_CAP", 1.0):
            result = run_coupled_demo(seed=2027, weeks=4, baseline_path=baseline, policy_2027=True)
        self.assertIn("planned_sequence", {event["origin"] for event in result["eventPath"]})
        self.assertTrue(any(week["eventOccurrenceIds"] and week["campaignSampling"]["emitted"] == 0
                            for week in result["weekly"]))
        for week in result["weekly"]:
            expected = [event["occurrenceId"] for event in result["eventPath"] if event["weekIndex"] == week["weekIndex"]]
            self.assertEqual(week["eventOccurrenceIds"], expected)

    def test_untargeted_context_cap_admits_opening_week_without_breaking_long_run_share(self):
        def context():
            return SimpleNamespace(event=SimpleNamespace(event_type="context_news", actors=(), targets=()))
        def applied(kind):
            return SimpleNamespace(event_type=kind, actors=(), targets=())
        # Opening week: three planned context events and no applied history. The cap must not starve it.
        kept = _capped_planned_events([context(), context(), context()], [], 0.55)
        self.assertEqual(len(kept), 3)
        # Once the sample is established the cap binds: 4 context of 5 applied is over 0.55, so it is dropped.
        history = [applied("context_news")] * 2 + [applied("candidate_speech")] * 2
        kept = _capped_planned_events([context()], history, 0.55)
        self.assertEqual(len(kept), 0)

    def test_candidate_review_does_not_rewrite_a_mismatched_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "gdelt-events-fr-presidential-2017-window.jsonl"
            original = '{"eventDate":"2017-01-01"}\n'
            source.write_text(original)
            manifest = root / "gdelt-events-fr-presidential-2017-window.manifest.json"
            manifest.write_text(json.dumps({"window": {"start": "2018-01-01", "end": "2018-05-20"}}))
            with patch.object(gdelt_candidate_review, "OUT", root), patch.object(gdelt_candidate_review, "SOURCE", source):
                with self.assertRaisesRegex(ValueError, "mismatched window"):
                    gdelt_candidate_review.clean_coarse_name_matches()
            self.assertEqual(source.read_text(), original)

    def test_candidate_review_checks_reconstructed_uncompressed_hash_without_rewriting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "gdelt-events-fr-presidential-2017-window.jsonl"
            original = '{"eventDate":"2017-01-01","matchBasis":"action_geography_france"}\n'
            source.write_text(original)
            expected = sha256(original.encode()).hexdigest()
            manifest = root / "gdelt-events-fr-presidential-2017-window.manifest.json"
            manifest.write_text(json.dumps({"window": {"start": "2016-12-04", "end": "2017-04-22"}, "output": {"sha256": "compressed-hash", "uncompressedSha256": expected}}))
            with patch.object(gdelt_candidate_review, "OUT", root), patch.object(gdelt_candidate_review, "SOURCE", source):
                self.assertEqual(gdelt_candidate_review.clean_coarse_name_matches(), (0, expected))
            self.assertEqual(source.read_text(), original)


if __name__ == "__main__":
    unittest.main()
