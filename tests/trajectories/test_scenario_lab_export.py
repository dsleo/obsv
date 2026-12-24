import json
from pathlib import Path
import unittest
from scripts.trajectories.export_scenario_lab import scenario_metadata, verify_weekly


ROOT=Path(__file__).resolve().parents[2]


class ScenarioLabExportTests(unittest.TestCase):
    def test_seed_and_gain_are_recorded_or_explicitly_missing(self):
        self.assertEqual(scenario_metadata({'impactGain': .5}, {'seed': 2027}), {'seed': 2027, 'impactGain': .5})
        self.assertEqual(scenario_metadata({}, {}), {'seed': None, 'impactGain': None})

    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/'src/data/scenario-lab-2027.json').read_text())

    def test_missing_responses_suppress_selected_shares_from_first_missing_week(self):
        self.assertFalse(self.data['releaseReady'])
        for name in ('half','full'):
            case=self.data['cases'][name]
            missing=[event for event in case['events'] if event['status']=='unavailable']
            self.assertEqual(len(missing),case['unavailableCount'])
            first=min((event['week'] for event in missing),default=None)
            self.assertEqual(case['firstUnavailableWeek'],first)
            for week in case['weeks']:
                self.assertEqual(week['selectedShares'] is None,first is not None and week['week']>=first)
                self.assertIsInstance(week['zeroShares'],dict)

    def test_zero_reach_means_unexposed_not_evidence_of_a_zero_response(self):
        case=self.data['cases']['none']
        self.assertEqual(case['assumedReach'],0)
        self.assertEqual(case['unavailableCount'],0)
        self.assertTrue(any(event['status']=='not_exposed' for event in case['events']))
        self.assertTrue(all(week['selectedShares'] is not None for week in case['weeks']))
        for week in case['weeks']:
            for choice,value in week['zeroShares'].items():
                self.assertAlmostEqual(week['selectedShares'][choice],value,places=8)

    def test_all_reach_cases_keep_the_same_event_path_and_no_persona_records(self):
        cases=self.data['cases']
        reference=[event['id'] for event in cases['none']['events']]
        for name in ('half','full'):
            self.assertEqual([event['id'] for event in cases[name]['events']],reference)
        serialized=json.dumps(self.data)
        for private_key in ('initialStates','statesBefore','conditionalResponses','personaIds'):
            self.assertNotIn(private_key,serialized)

    def test_weekly_projection_rejects_mismatched_event_inventory_or_state(self):
        row={'weekIndex':0,'occurrenceId':'event','sharesAfter':{'a':1.0}}
        record={'baseline':{'shares':{'a':1.0}},'eventTrace':[row],
                'weekly':[{'weekIndex':0,'sharesBefore':{'a':1.0},'sharesAfter':{'a':1.0},'eventOccurrenceIds':['event']}]}
        verify_weekly(record)
        record['weekly'][0]['eventOccurrenceIds']=[]
        with self.assertRaisesRegex(ValueError,'inventory'):verify_weekly(record)
        record['weekly'][0]['eventOccurrenceIds']=['event']
        record['weekly'][0]['sharesAfter']={'a':.5}
        with self.assertRaisesRegex(ValueError,'weekly end'):verify_weekly(record)


if __name__=='__main__':unittest.main()
