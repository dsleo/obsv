import unittest
from dataclasses import replace

from scripts.trajectories.event_threads import (
    EventThread, ThreadedCampaignState, ThreadedEvent, start_thread, advance_thread,
    apply_threaded_event, apply_threaded_sequence, review_threaded_sequence,
    EventSequenceRejected, SequenceIssueKind,
)
from scripts.trajectories.ontology import (
    CampaignState, build_event, generated_occurrence_id, generation_key_for_slot,
)


def event(kind, key, actor="ada"):
    kwargs = {}
    if kind == "statement":
        kwargs = {"details": {"claim_id": key, "statement_kind": "claim"}}
    return build_event(kind, actors=(actor,), occurrence_id=key, generation_key=key, **kwargs)


class EventThreadTests(unittest.TestCase):
    def test_threaded_event_requires_stable_identity_in_addition_to_occurrence_id(self):
        root = start_thread(build_event("statement", actors=("ada",), occurrence_id="one", generation_key="statement:one",
                                        week_index=0, details={"claim_id": "statement", "statement_kind": "claim"}), thread_id="statement",
                            family="campaign_activity", stage="reported")
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active"}))
        self.assertIn("one", apply_threaded_event(initial, root, week_index=0).campaign.occurrence_ids)
        with self.assertRaisesRegex(ValueError, "generation_key"):
            start_thread(build_event("statement", actors=("ada",), occurrence_id="two",
                                     week_index=0, details={"claim_id": "statement-two", "statement_kind": "claim"}), thread_id="statement-two",
                         family="campaign_activity", stage="reported")

    def setUp(self):
        self.initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "benoit": "active"}))
        self.root = start_thread(event("judicial_matter_opened", "opened"),
                                 thread_id="case", family="legal_process", stage="opened",
                                 participants=("ada",), prior_type="judicial")

    def test_full_legal_replay_supports_decision_after_investigation(self):
        state = apply_threaded_event(self.initial, self.root, week_index=0)
        for week, kind, stage in ((2, "investigation_opened", "investigation"),
                                  (8, "decision_issued", "decision"), (9, "appeal_filed", "appeal")):
            follow = advance_thread(event(kind, kind), state.thread("case"), stage=stage,
                                    available_from_week=week)
            with self.assertRaises(ValueError):
                apply_threaded_event(state, follow, week_index=week - 1)
            state = apply_threaded_event(state, follow, week_index=week)
        self.assertEqual(state.thread("case").occurrence_count, 4)
        self.assertEqual(state.thread("case").stage, "appeal")

    def test_charge_requires_an_investigation_and_does_not_imply_guilt_or_disqualification(self):
        state = apply_threaded_event(self.initial, self.root, week_index=0)
        charge_event = event("charge_issued", "charge")
        with self.assertRaises(ValueError):
            advance_thread(charge_event, state.thread("case"), stage="charged", available_from_week=1)
        with self.assertRaisesRegex(ValueError, "process transition"):
            from scripts.trajectories.ontology import apply_event
            apply_event(state.campaign, charge_event)
        investigation = advance_thread(event("investigation_opened", "investigation"), state.thread("case"),
                                       stage="investigation", available_from_week=1)
        state = apply_threaded_event(state, investigation, week_index=1)
        charge = advance_thread(charge_event, state.thread("case"), stage="charged", available_from_week=2)
        state = apply_threaded_event(state, charge, week_index=2)
        self.assertEqual(state.thread("case").stage, "charged")
        self.assertEqual(state.campaign.facts, self.initial.campaign.facts)
        with self.assertRaises(ValueError):
            advance_thread(event("charge_issued", "repeat-charge"), state.thread("case"),
                           stage="charged", available_from_week=3)
        decision = advance_thread(event("decision_issued", "decision"), state.thread("case"),
                                  stage="decision", available_from_week=3)
        self.assertEqual(apply_threaded_event(state, decision, week_index=3).thread("case").stage, "decision")

    def test_followup_cannot_be_scheduled_before_an_already_replayed_root(self):
        state = apply_threaded_event(self.initial, self.root, week_index=5)
        with self.assertRaisesRegex(ValueError, "precede"):
            advance_thread(event("decision_issued", "decision"), state.thread("case"),
                           stage="decision", available_from_week=1)

    def test_broad_labels_cannot_establish_or_advance_legal_stage(self):
        with self.assertRaises(ValueError):
            start_thread(event("judicial", "generic"), thread_id="case", family="legal_process", stage="opened")
        state = apply_threaded_event(self.initial, self.root, week_index=0)
        with self.assertRaises(ValueError):
            advance_thread(event("judicial", "generic"), state.thread("case"), stage="decision", available_from_week=0)
        generic = start_thread(event("judicial", "generic"), thread_id="unknown",
                               family="legal_process", stage="unclassified")
        self.assertEqual(apply_threaded_event(state, generic, week_index=0).thread("unknown").stage, "unclassified")

    def test_replay_rejects_duplicates_skipped_stages_and_changed_subject(self):
        state = apply_threaded_event(self.initial, self.root, week_index=0)
        with self.assertRaises(ValueError):
            apply_threaded_event(state, self.root, week_index=0)
        with self.assertRaises(ValueError):
            advance_thread(event("appeal_filed", "appeal"), state.thread("case"), stage="appeal", available_from_week=1)
        with self.assertRaises(ValueError):
            advance_thread(event("decision_issued", "decision", actor="benoit"), state.thread("case"),
                           stage="decision", available_from_week=1)
        self.assertEqual(state.thread("case").stage, "opened")

    def test_planned_sequence_applies_atomically_in_transition_order(self):
        root = self.root
        investigation = advance_thread(event("investigation_opened", "investigation"),
                                       EventThread("case", "legal_process", "opened", ("ada",)),
                                       stage="investigation", available_from_week=2)
        decision = advance_thread(event("decision_issued", "decision"),
                                  EventThread("case", "legal_process", "investigation", ("ada",)),
                                  stage="decision", available_from_week=8)
        result = apply_threaded_sequence(self.initial, (root, investigation, decision), (0, 2, 8))
        self.assertEqual(result.state.thread("case").stage, "decision")
        self.assertEqual(result.state.thread("case").occurrence_count, 3)

    def test_sequence_flags_reused_generation_slot_as_duplicate(self):
        root = self.root
        duplicate = start_thread(
            build_event("judicial_matter_opened", actors=("ada",), occurrence_id="opened-copy",
                        generation_key=root.event.generation_key),
            thread_id="case-copy", family="legal_process", stage="opened", participants=("ada",),
        )
        review = review_threaded_sequence(self.initial, (root, duplicate), (0, 0))
        self.assertFalse(review.ready_to_apply)
        self.assertTrue(any(issue.kind == SequenceIssueKind.DUPLICATE for issue in review.issues))
        with self.assertRaises(EventSequenceRejected):
            apply_threaded_sequence(self.initial, (root, duplicate), (0, 0))
        self.assertEqual(self.initial.campaign.occurrence_ids, frozenset())

    def test_same_matter_and_week_is_caught_without_shared_generation_key(self):
        duplicate = start_thread(
            build_event("judicial_matter_opened", actors=("ada",), occurrence_id="opened-alt",
                        generation_key="independent-producer:opened"),
            thread_id="case", family="legal_process", stage="opened", participants=("ada",),
        )
        review = review_threaded_sequence(self.initial, (self.root, duplicate), (0, 0))
        self.assertTrue(any(issue.kind == SequenceIssueKind.DUPLICATE for issue in review.issues))

    def test_reopening_an_existing_process_is_rejected(self):
        first = start_thread(
            build_event("judicial_matter_opened", actors=("ada",), occurrence_id="opened-a",
                        generation_key="producer-a:opened", details={"matter_id": "case", "institution_id": "court-a"}),
            thread_id="case", family="legal_process", stage="opened", participants=("ada",),
        )
        conflicting = start_thread(
            build_event("judicial_matter_opened", actors=("ada",), occurrence_id="opened-b",
                        generation_key="producer-b:opened", details={"matter_id": "case", "institution_id": "court-b"}),
            thread_id="case", family="legal_process", stage="opened", participants=("ada",),
        )
        review = review_threaded_sequence(self.initial, (first, conflicting), (0, 0))
        self.assertTrue(any(issue.kind == SequenceIssueKind.DUPLICATE for issue in review.issues))

    def test_sequence_flags_invalid_event_evolution_as_contradiction(self):
        opened = EventThread("case", "legal_process", "opened", ("ada",))
        investigation = advance_thread(event("investigation_opened", "investigation"), opened,
                                       stage="investigation", available_from_week=2)
        decision_from_opened = advance_thread(event("decision_issued", "decision"), opened,
                                              stage="decision", available_from_week=8)
        review = review_threaded_sequence(self.initial, (self.root, investigation, decision_from_opened), (0, 2, 8))
        self.assertTrue(any(issue.kind == SequenceIssueKind.CONTRADICTION for issue in review.issues))

    def test_distinct_processes_do_not_require_semantic_adjudication(self):
        other = start_thread(event("judicial_matter_opened", "other-opening"), thread_id="other-case",
                             family="legal_process", stage="opened", participants=("ada",))
        applied = apply_threaded_sequence(self.initial, (self.root, other), (0, 0))
        self.assertTrue(applied.review.ready_to_apply)
        self.assertEqual({t.thread_id for t in applied.state.threads}, {"case", "other-case"})

    def test_generation_key_is_stable_for_the_same_cause_and_output_slot(self):
        first = generation_key_for_slot(path_id="path-3", week_index=16, slot=2)
        second = generation_key_for_slot(path_id="path-3", week_index=16, slot=2)
        alternative = generation_key_for_slot(path_id="path-3", week_index=16, slot=3)
        self.assertEqual(first, second)
        self.assertNotEqual(first, alternative)
        self.assertEqual(generated_occurrence_id(first), generated_occurrence_id(second))
        self.assertNotEqual(generated_occurrence_id(first), generated_occurrence_id(alternative))


if __name__ == "__main__":
    unittest.main()
