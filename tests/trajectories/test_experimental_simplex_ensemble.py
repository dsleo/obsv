import copy
import sys
import time
import unittest
from scripts.trajectories.experimental_simplex_ensemble import ExperimentalSimplexEnsembleResponder
from scripts.trajectories.persona_panel import PersonaPanel, PanelResponseUnavailable, ObsvNodeBridge


class FakeBridge:
    def __init__(self, outputs, *, repeated_id=False, changed_config=False, changed_request=False):
        self.outputs=outputs; self.calls=0; self.last_provenance=None
        self.repeated_id=repeated_id; self.changed_config=changed_config; self.changed_request=changed_request
    def __call__(self, event, states):
        self.calls+=1
        self.last_provenance={'diagnosticPromptVariant':'simplex_transfer_exploratory','diagnosticArmOrder':'constructed_baseline','model':'m',
            'promptSha256':'p', 'codeVersion':'changed' if self.changed_config and self.calls==3 else 'c',
            'diagnostics':[{'responseId':'same' if self.repeated_id else str(self.calls),'resolvedModel':'m','promptSha256':'p','requestSha256':'changed' if self.changed_request and self.calls==3 else 'request'}]}
        output=self.outputs[self.calls-1]
        if isinstance(output,Exception): raise output
        return copy.deepcopy(output)


class ExperimentalEnsembleTests(unittest.TestCase):
    def setUp(self):
        self.states={'p':{'a':.4,'b':.4,'other':.2}}
        self.samples=[{'p':{'a':.3,'b':.5,'other':.2}}, {'p':{'a':.5,'b':.3,'other':.2}}, copy.deepcopy(self.states)]

    def test_three_distinct_calls_are_averaged_and_provenance_retained(self):
        bridge=FakeBridge(self.samples); responder=ExperimentalSimplexEnsembleResponder(bridge)
        result=responder({'id':'event'},self.states)
        self.assertAlmostEqual(result['p']['a'],.4)
        self.assertEqual(bridge.calls,3)
        self.assertEqual(len(responder.last_provenance['members']),3)
        self.assertFalse(responder.last_provenance['releaseReady'])

    def test_failures_duplicate_responses_and_config_changes_do_not_update_panel(self):
        for mode in ('failure','duplicate','config','request','invalid'):
            samples=copy.deepcopy(self.samples)
            if mode=='failure': samples[1]=RuntimeError('provider unavailable')
            if mode=='invalid': samples[1]['p']['other']=.1
            bridge=FakeBridge(samples,repeated_id=mode=='duplicate',changed_config=mode=='config',changed_request=mode=='request')
            responder=ExperimentalSimplexEnsembleResponder(bridge)
            panel=PersonaPanel.create(self.states,{'p':1},('a','b','other'),weight_basis='fixture')
            before=panel.fingerprint()
            with self.subTest(mode=mode),self.assertRaises(PanelResponseUnavailable):
                panel.apply_event({'id':'event'},{'p':1},responder)
            self.assertEqual(panel.fingerprint(),before)
            self.assertIsNone(responder.last_provenance)
            if mode in ('failure','duplicate','invalid'): self.assertEqual(bridge.calls,2)

    def test_provider_failure_at_each_member_position_is_atomic(self):
        for failure_at in (1, 2, 3):
            for error in (TimeoutError('deadline exceeded'), PanelResponseUnavailable('provider attempt budget exhausted')):
                samples=copy.deepcopy(self.samples)
                samples[failure_at-1]=error
                bridge=FakeBridge(samples)
                responder=ExperimentalSimplexEnsembleResponder(bridge)
                panel=PersonaPanel.create(self.states,{'p':1},('a','b','other'),weight_basis='fixture')
                before=panel.fingerprint()
                with self.subTest(failure_at=failure_at,error=type(error).__name__),self.assertRaises(PanelResponseUnavailable):
                    panel.apply_event({'id':'event'},{'p':1},responder)
                self.assertEqual(bridge.calls,failure_at)
                self.assertEqual(panel.fingerprint(),before)
                self.assertIsNone(responder.last_provenance)

    def test_real_bridge_deadline_on_second_member_leaves_panel_unchanged(self):
        fake = ("import json,sys,time\n"
                "for i,line in enumerate(sys.stdin):\n"
                " if i: time.sleep(30)\n"
                " r=json.loads(line); s=r['currentStates']; "
                "print(json.dumps({'ok':True,'codeVersion':'c','result':{'responses':s,'baselines':s,"
                "'diagnosticPromptVariant':'simplex_transfer_exploratory','diagnosticArmOrder':'constructed_baseline',"
                "'diagnostics':[{'resolvedModel':'m','promptSha256':'p','requestSha256':'r','responseId':'1'}]}}),flush=True)\n")
        bridge=ObsvNodeBridge(persona_index='fixture',command=[sys.executable,'-u','-c',fake],deadline_seconds=.4,max_provider_attempts=3)
        panel=PersonaPanel.create(self.states,{'p':1},('a','b','other'),weight_basis='fixture')
        before=panel.fingerprint();started=time.monotonic()
        try:
            with self.assertRaisesRegex(PanelResponseUnavailable,'deadline exceeded'):
                panel.apply_event({'id':'event'},{'p':1},ExperimentalSimplexEnsembleResponder(bridge))
            self.assertLess(time.monotonic()-started,2)
            self.assertIsNotNone(bridge.process.poll())
            self.assertEqual(panel.fingerprint(),before)
        finally:
            bridge.close()

    def test_unconfigured_bridge_is_bounded_before_any_provider_call(self):
        # Defaults of an unconfigured ObsvNodeBridge: 1000 attempts, 300-second deadline.
        bridge=FakeBridge(self.samples)
        bridge.max_provider_attempts=1000
        bridge.deadline=time.monotonic()+300
        responder=ExperimentalSimplexEnsembleResponder(bridge)
        with self.assertRaises(PanelResponseUnavailable):responder({'id':'event'},self.states)
        self.assertEqual(bridge.calls,0)

    def test_invalid_input_never_calls_provider(self):
        bridge=FakeBridge(self.samples); responder=ExperimentalSimplexEnsembleResponder(bridge)
        with self.assertRaises(PanelResponseUnavailable):responder({}, {})
        self.assertEqual(bridge.calls,0)


if __name__=='__main__':unittest.main()
