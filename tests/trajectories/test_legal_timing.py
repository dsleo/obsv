from pathlib import Path
import tempfile
import unittest

from scripts.trajectories import historical_ensemble, runoff_ensemble
from scripts.trajectories.scheduled_sequences import MIN_WEEKS


class LegalTimingTest(unittest.TestCase):
    def test_campaign_affairs_are_single_and_slow(self):
        """Checked on the simulation itself: the published files do not say whom a case concerns."""
        stages_seen = set()
        for year in ("2017", "2022", "2027"):
            with tempfile.TemporaryDirectory() as directory:
                if year == "2027":
                    inputs = runoff_ensemble.prepare_inputs(runoff_ensemble.load_inputs()[0], Path(directory))
                else:
                    inputs = historical_ensemble.prepare(historical_ensemble.load_inputs(year), Path(directory))
                for seed in range(40):
                    matters: dict[str, dict[str, int]] = {}
                    for event in runoff_ensemble.simulate(seed, inputs, False)[1]["eventPath"]:
                        kind = event["eventType"]
                        if kind not in ("judicial_matter_opened", *MIN_WEEKS):
                            continue
                        seen = matters.setdefault(event["actors"][0], {})
                        self.assertNotIn(kind, seen, f"{year} seed {seed}: repeated stage")
                        seen[kind] = event["weekIndex"]
                    for stages in matters.values():
                        stages_seen |= set(stages)
                        if "decision_issued" in stages:
                            self.assertGreaterEqual(stages["decision_issued"] - stages["judicial_matter_opened"],
                                                    MIN_WEEKS["decision_issued"])
                        if "charge_issued" in stages:
                            self.assertGreaterEqual(stages["charge_issued"] - stages["investigation_opened"],
                                                    MIN_WEEKS["charge_issued"])
        self.assertLessEqual({"judicial_matter_opened", "investigation_opened", "charge_issued", "decision_issued"}, stages_seen)


if __name__ == "__main__":
    unittest.main()
