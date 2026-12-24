import unittest

from scripts.trajectories.ontology import (
    CampaignState,
    EventTemplate,
    EventType,
    InvalidEvent,
    apply_event,
    debate,
    disqualify,
    endorse,
    build_event,
    open_inquiry,
    permit_disqualification,
    withdraw,
    withdraw_with_endorsement,
)


class OntologyTests(unittest.TestCase):
    def setUp(self):
        self.state = CampaignState.initial({"alice": "active", "bob": "standby", "carol": "active"})

    def test_debate_is_valid_only_for_active_candidate(self):
        first = apply_event(self.state, debate("alice", debate_id="fixture-1", week_index=0))
        self.assertEqual(first.facts, self.state.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, debate("bob", debate_id="fixture-2", week_index=0))

    def test_withdrawal_removes_candidate_from_active_lineup(self):
        result = apply_event(self.state, withdraw("alice"))
        self.assertEqual(result.status("alice"), "withdrawn")
        with self.assertRaises(InvalidEvent):
            apply_event(result, debate("alice", debate_id="fixture-later", week_index=1))

    def test_non_candidacy_records_a_decline_without_withdrawing_an_active_candidate(self):
        event = build_event("non_candidacy", actors=("bob",), details={"contest_id": "presidential"})
        result = apply_event(self.state, event)
        self.assertEqual(result.status("bob"), "standby")
        self.assertIn("declined_candidacy:bob:presidential", result.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(result, event)
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, build_event("non_candidacy", actors=("alice",), details={"contest_id": "presidential"}))

    def test_primary_entry_is_contest_scoped_and_does_not_activate_the_main_lineup(self):
        first = build_event("primary_candidacy", actors=("bob",), details={"contest_id": "party-primary"})
        result = apply_event(self.state, first)
        self.assertEqual(result.status("bob"), "standby")
        self.assertIn("primary_candidate:bob:party-primary", result.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(result, first)
        another = build_event("primary_candidacy", actors=("bob",), details={"contest_id": "another-primary"})
        self.assertIn("primary_candidate:bob:another-primary", apply_event(result, another).facts)
        with self.assertRaisesRegex(InvalidEvent, "unknown campaign participants"):
            apply_event(self.state, build_event("primary_candidacy", actors=("unknown",), details={"contest_id": "party-primary"}))

    def test_agreement_ratification_after_withdrawal_preserves_the_prior_endorsement(self):
        withdrawn = apply_event(self.state, withdraw_with_endorsement("alice", "carol"))
        ratification = build_event("agreement_ratified", actors=("alice",), targets=("carol",),
                                   details={"agreement_id": "alliance", "ratifier_id": "party-members"})
        result = apply_event(withdrawn, ratification)
        self.assertEqual(result.status("alice"), "withdrawn")
        self.assertIn("endorsed:alice:carol", result.facts)
        self.assertIn("agreement_ratified:alliance", result.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(result, ratification)
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, build_event("agreement_ratified", actors=("alice",), targets=("bob",),
                                               details={"agreement_id": "other"}))

    def test_surrogate_can_announce_a_candidates_proposal_without_joining_the_lineup(self):
        event = build_event("proposal", actors=("alice",), week_index=0,
                            details={"policy_area_id": "pensions", "announcer_id": "spokesperson"})
        result = apply_event(self.state, event)
        self.assertEqual(result.candidates, self.state.candidates)
        self.assertEqual(dict(event.details)["announcer_id"], "spokesperson")
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, build_event("proposal", actors=("bob",), week_index=0,
                                              details={"policy_area_id": "pensions", "announcer_id": "spokesperson"}))

    def test_disqualification_requires_explicit_permission_and_can_activate_standby(self):
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, disqualify("alice", "bob", scenario_basis="Explicit pre-ballot replacement scenario; not a legal inference"))
        investigated = apply_event(self.state, open_inquiry("alice"))
        with self.assertRaises(InvalidEvent):
            apply_event(investigated, disqualify("alice", "bob", scenario_basis="Explicit pre-ballot replacement scenario; not a legal inference"))
        permitted = apply_event(investigated, permit_disqualification("alice"))
        result = apply_event(permitted, disqualify("alice", "bob", scenario_basis="Explicit pre-ballot replacement scenario; not a legal inference"))
        self.assertEqual(result.status("alice"), "withdrawn")
        self.assertEqual(result.status("bob"), "active")
        self.assertNotIn("disqualification_permitted:alice", result.facts)

    def test_withdrawal_with_endorsement_is_one_atomic_transition(self):
        result = apply_event(self.state, withdraw_with_endorsement("alice", "carol"))
        self.assertEqual(result.status("alice"), "withdrawn")
        self.assertEqual(result.status("carol"), "active")
        self.assertIn("endorsed:alice:carol", result.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(result, endorse("alice", "carol"))  # relation already exists

    def test_inquiry_and_disqualification_permission_are_distinct_facts(self):
        investigated = apply_event(self.state, open_inquiry("alice"))
        self.assertIn("inquiry_open:alice", investigated.facts)
        self.assertNotIn("disqualification_permitted:alice", investigated.facts)
        permitted = apply_event(investigated, permit_disqualification("alice"))
        self.assertIn("disqualification_permitted:alice", permitted.facts)

    def test_occurrence_id_blocks_duplicate_but_allows_distinct_recurrence(self):
        first = EventTemplate(EventType.DEBATE, actors=("alice",), occurrence_id="debate-1",
                              week_index=0, details=(("debate_id", "fixture-1"),))
        duplicate = EventTemplate(EventType.DEBATE, actors=("alice",), occurrence_id="debate-1",
                                  week_index=0, details=(("debate_id", "fixture-1"),))
        later = EventTemplate(EventType.DEBATE, actors=("alice",), occurrence_id="debate-2",
                              week_index=1, details=(("debate_id", "fixture-2"),))

        after_first = apply_event(self.state, first)
        with self.assertRaises(InvalidEvent):
            apply_event(after_first, duplicate)
        after_later = apply_event(after_first, later)
        self.assertEqual(after_later.occurrence_ids, frozenset({"debate-1", "debate-2"}))

    def test_non_candidate_news_can_depend_on_and_add_general_facts(self):
        report = EventTemplate(
            event_type="context:economy",
            actors=("national-statistics-office",),
            requires=frozenset({"phase:campaign"}),
            adds=frozenset({"economic_report:published"}),
            occurrence_id="report-1",
            week_index=0,
            details=(
                ("indicator_id", "consumer-price-index"), ("value", 103.4),
                ("unit", "index-points"), ("geography_id", "france"),
                ("reference_period", "2026-10"),
            ),
        )
        state = CampaignState.initial({"alice": "active"}, facts={"phase:campaign"})
        after_report = apply_event(state, report)
        followup = EventTemplate(
            event_type="statement",
            actors=("newsroom",),
            requires=frozenset({"economic_report:published"}),
            adds=frozenset({"story:covered"}),
            occurrence_id="statement-1",
            week_index=0,
            details=(("claim_id", "covered-economic-report"), ("statement_kind", "claim")),
        )
        after_followup = apply_event(after_report, followup)
        self.assertIn("story:covered", after_followup.facts)

    def test_generic_event_is_rejected_when_prior_event_precondition_is_missing(self):
        state = CampaignState.initial({"alice": "active"})
        followup = EventTemplate(
            event_type="statement",
            actors=("newsroom",),
            requires=frozenset({"economic_report:published"}),
            occurrence_id="statement-1",
            week_index=0,
            details=(("claim_id", "covered-economic-report"), ("statement_kind", "claim")),
        )
        with self.assertRaises(InvalidEvent):
            apply_event(state, followup)

    def test_endorsement_requires_active_target_and_is_recorded(self):
        result = apply_event(self.state, endorse("alice", "carol"))
        self.assertIn("endorsed:alice:carol", result.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, endorse("alice", "bob"))

    def test_event_cannot_create_contradictory_status(self):
        bad = EventTemplate(
            event_type=EventType.ENDORSEMENT,
            actors=("alice",),
            targets=("carol",),
            requires=frozenset({"status:alice:active"}),
            adds=frozenset({"status:alice:withdrawn"}),
        )
        with self.assertRaises(InvalidEvent):
            apply_event(self.state, bad)

    def test_state_requires_one_status_per_candidate(self):
        with self.assertRaises(ValueError):
            CampaignState(facts=frozenset({"status:alice:active", "status:alice:standby"}))

    def test_rejects_malformed_reserved_status_facts(self):
        for fact in ("status:alice", "status:alice:bogus:extra", "status::active"):
            with self.subTest(fact=fact), self.assertRaises(ValueError):
                CampaignState(facts=frozenset({fact, "status:bob:active"}))

    def test_candidate_ids_cannot_contain_reserved_fact_delimiter(self):
        with self.assertRaises(ValueError):
            CampaignState.initial({"alice:extra": "active"})

    def test_allows_unrecognized_non_reserved_facts(self):
        state = CampaignState.initial({"alice": "active"}, facts={"calendar_phase:final_stretch"})
        self.assertIn("calendar_phase:final_stretch", state.facts)

    def test_self_endorsement_is_rejected_by_both_helpers_and_state(self):
        for helper in (endorse, withdraw_with_endorsement):
            with self.assertRaises(ValueError):
                helper("alice", "alice")
        with self.assertRaises(ValueError):
            CampaignState.initial({"alice": "active"}, {"endorsed:alice:alice"})

    def test_withdrawn_politician_can_endorse_and_face_inquiry(self):
        withdrawn = apply_event(self.state, withdraw("alice"))
        endorsed = apply_event(withdrawn, endorse("alice", "carol"))
        investigated = apply_event(endorsed, open_inquiry("alice"))
        self.assertIn("endorsed:alice:carol", investigated.facts)
        self.assertIn("inquiry_open:alice", investigated.facts)
        with self.assertRaises(InvalidEvent):
            apply_event(withdrawn, endorse("unknown", "carol"))

    def test_events_cannot_remove_or_silently_add_roster_members(self):
        for event in (
            EventTemplate(EventType.STATEMENT, actors=("alice",), deletes=frozenset({"status:alice:active"}),
                          week_index=0, details=(("claim_id", "erase-status"), ("statement_kind", "claim"))),
            EventTemplate(EventType.STATEMENT, actors=("alice",), adds=frozenset({"status:unknown:active"}),
                          week_index=0, details=(("claim_id", "insert-status"), ("statement_kind", "claim"))),
        ):
            with self.assertRaises(InvalidEvent):
                apply_event(self.state, event)
        self.assertEqual(self.state.status("alice"), "active")

    def test_substitution_requires_explicit_scenario_basis(self):
        with self.assertRaisesRegex(ValueError, "scenario_basis"):
            disqualify("alice", "bob")

    def test_registered_constructor_keeps_identity_and_rejects_unknown_types(self):
        from scripts.trajectories.ontology import build_event
        first = build_event("debate", actors=("alice",), occurrence_id="one", generation_key="same-event",
                            week_index=0, details={"debate_id": "fixture-1"})
        after = apply_event(self.state, first)
        with self.assertRaises(InvalidEvent):
            apply_event(after, build_event("debate", actors=("alice",), occurrence_id="two", generation_key="same-event",
                                           week_index=0, details={"debate_id": "fixture-1"}))
        with self.assertRaises(ValueError):
            build_event("unknown")

    def test_typed_schema_supports_multiple_debate_participants(self):
        from scripts.trajectories.ontology import build_event
        event = build_event("debate", actors=["alice", "carol"], occurrence_id="debate-1",
                            week_index=0, details={"debate_id": "fixture-1"})
        self.assertEqual(event.actors, ("alice", "carol"))
        self.assertEqual(event.requires, frozenset({"status:alice:active", "status:carol:active"}))
        after = apply_event(self.state, event)
        self.assertEqual(after.facts, self.state.facts)
        self.assertIn("debate-1", after.occurrence_ids)
        with self.assertRaises(InvalidEvent):
            apply_event(CampaignState.initial({"alice": "active", "bob": "standby"}), event)

    def test_campaign_interview_is_a_unique_multi_candidate_fixture(self):
        from scripts.trajectories.ontology import build_event
        event = build_event(
            "campaign_interview", actors=("alice", "carol"), occurrence_id="interview-1",
            week_index=0,
            details={
                "interview_id": "elysee-2022-france2-2022-03-31",
                "program_id": "elysee-2022-france2", "medium": "television",
            },
        )
        self.assertEqual(event.actors, ("alice", "carol"))
        after = apply_event(self.state, event)
        self.assertEqual(after.facts, self.state.facts)
        duplicate = build_event(
            "campaign_interview", actors=("alice",), occurrence_id="interview-2",
            week_index=1,
            details={
                "interview_id": "elysee-2022-france2-2022-03-31",
                "program_id": "elysee-2022-france2",
            },
        )
        with self.assertRaisesRegex(InvalidEvent, "Conflicting structured event"):
            apply_event(after, duplicate)
        with self.assertRaises(ValueError):
            build_event(
                "campaign_interview", actors=("alice",), week_index=0,
                details={
                    "interview_id": "radio-interview", "program_id": "radio-show",
                    "medium": "newspaper",
                },
            )

    def test_generic_event_can_name_multiple_targets(self):
        from scripts.trajectories.ontology import build_event
        event = build_event(
            "proposal", actors=("alice",), targets=["schools", "health-service"], week_index=0,
            details={
                "policy_area_id": "education", "instrument_id": "grant",
                "measure_id": "school-funding", "scope_id": "national",
                "effective_period": "2028", "value": 18, "unit": "percent",
            },
        )
        self.assertEqual(event.targets, ("schools", "health-service"))
        self.assertTrue(event.subject_id.startswith("policy:"))

    def test_factory_rejects_participant_shape_that_conflicts_with_event_type(self):
        from scripts.trajectories.ontology import build_event
        with self.assertRaisesRegex(ValueError, "between 1 and 1 actors"):
            build_event("withdrawal", actors=("alice", "carol"))
        with self.assertRaisesRegex(ValueError, "between 0 and 0 targets"):
            build_event("withdrawal", actors=("alice",), targets=("campaign",))
        with self.assertRaises(TypeError):
            build_event("withdrawal", actors="alice")

    def test_generation_key_catches_aliases_but_distinct_ids_can_repeat_a_type(self):
        """Identity keys and typed subject signatures catch duplicate occurrences."""
        from scripts.trajectories.ontology import build_event
        first = build_event("debate", actors=("alice",), occurrence_id="debate-one", generation_key="debate-alice-march",
                            week_index=0, details={"debate_id": "fixture-march"})
        after = apply_event(self.state, first)
        alias = build_event("debate", actors=("alice",), occurrence_id="rendering-two", generation_key="debate-alice-march",
                            week_index=0, details={"debate_id": "fixture-march"})
        with self.assertRaisesRegex(InvalidEvent, "Duplicate generation key"):
            apply_event(after, alias)

        # A new week and fixture identify a genuine later debate.
        recurrence = build_event("debate", actors=("alice",), occurrence_id="debate-later", generation_key="debate-later-key",
                                 week_index=1, details={"debate_id": "fixture-april"})
        self.assertIn("debate-later", apply_event(after, recurrence).occurrence_ids)

    def test_repeatable_proposal_subjects_can_have_separate_same_week_occurrences(self):
        base = {
            "policy_area_id": "taxation", "instrument_id": "tax-rate",
            "measure_id": "corporate-rate", "scope_id": "national",
            "effective_period": "2028", "value": 18, "unit": "percent",
        }
        first = build_event("proposal", actors=("alice",), week_index=4, occurrence_id="proposal-a",
                            generation_key="generator-a:slot-1", details=base)
        paraphrase_details = dict(base, policy_area_id="Taxation", unit="Percent", value=18.0)
        paraphrase = build_event("proposal", actors=("alice",), week_index=4, occurrence_id="proposal-b",
                                 generation_key="generator-b:slot-9", details=paraphrase_details)
        after = apply_event(self.state, first)
        self.assertIn("proposal-b", apply_event(after, paraphrase).occurrence_ids)

        changed = dict(base, value=20)
        conflict = build_event("proposal", actors=("alice",), week_index=4, occurrence_id="proposal-c",
                               generation_key="generator-c:slot-2", details=changed)
        self.assertIn("proposal-c", apply_event(after, conflict).occurrence_ids)

        later = build_event("proposal", actors=("alice",), week_index=5, occurrence_id="proposal-later",
                            generation_key="generator-a:slot-2", details=base)
        self.assertIn("proposal-later", apply_event(after, later).occurrence_ids)

        # Explicit revision ancestry is checked by the full-state application API.
        later_change = build_event("proposal", actors=("alice",), week_index=5, occurrence_id="proposal-revision",
                                   generation_key="generator-a:slot-3", details=dict(base, value=20))
        self.assertIn("proposal-revision", apply_event(after, later_change).occurrence_ids)

    def test_context_updates_share_a_subject_without_being_the_same_occurrence(self):
        details = {
            "indicator_id": "electricity-price", "value": 112.4, "unit": "eur-per-mwh",
            "geography_id": "france", "reference_period": "2026-10",
        }
        first = build_event("context:economy", week_index=6, occurrence_id="price-a",
                            generation_key="source-a", details=details)
        same_measure = build_event(
            "context:economy", week_index=6, occurrence_id="price-b", generation_key="source-b",
            details=dict(details, indicator_id="ELECTRICITY-PRICE", geography_id="France"),
        )
        after = apply_event(self.state, first)
        self.assertIn("price-b", apply_event(after, same_measure).occurrence_ids)
        changed = build_event("context:economy", week_index=6, occurrence_id="price-c",
                              generation_key="source-c", details=dict(details, value=118.0))
        self.assertIn("price-c", apply_event(after, changed).occurrence_ids)

    def test_detailed_type_rejects_missing_or_unregistered_payload_fields(self):
        with self.assertRaisesRegex(ValueError, "structured details"):
            build_event("proposal", actors=("alice",), week_index=0, details={})
        with self.assertRaisesRegex(ValueError, "Unknown detail"):
            build_event("proposal", actors=("alice",), week_index=0,
                        details={"policy_area_id": "tax", "unexpected": "free prose"})
        with self.assertRaisesRegex(ValueError, "Unregistered event type"):
            EventTemplate("unregistered_type")

    def test_gaffe_is_a_typed_statement_with_a_required_subtype(self):
        gaffe = build_event(
            "statement", actors=("alice",), occurrence_id="gaffe-1",
            generation_key="gaffe-slot", details={
                "claim_id": "airport-remark", "statement_kind": "gaffe",
                "gaffe_kind": "contradiction",
            },
        )
        self.assertEqual(dict(gaffe.details)["statement_kind"], "gaffe")
        with self.assertRaisesRegex(ValueError, "gaffe_kind"):
            build_event("statement", actors=("alice",), details={
                "claim_id": "airport-remark", "statement_kind": "gaffe",
            })
        with self.assertRaisesRegex(ValueError, "must be one of"):
            build_event("statement", actors=("alice",), details={
                "claim_id": "airport-remark", "statement_kind": "gaffe",
                "gaffe_kind": "vibes",
            })


if __name__ == "__main__":
    unittest.main()
