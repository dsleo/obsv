import unittest
from scripts.trajectories.historical_ensemble import RuleCells, load_inputs


class RuleCellsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = load_inputs("2022")
        cls.cells = RuleCells(cls.inputs["config"]["candidatePositions"])
        cls.states = {"electorate": cls.inputs["lineups"][0]["shares"]}

    def apply(self, *cell_ids):
        return self.cells.respond(list(cell_ids), self.states)["electorate"]

    def test_events_move_the_named_candidate_and_keep_a_simplex(self):
        before = self.states["electorate"]
        visit = self.apply("campaign_visit|marine-le-pen")
        trouble = self.apply("investigation_opened|marine-le-pen|extreme")
        self.assertGreater(visit["marine-le-pen"], before["marine-le-pen"])
        self.assertLess(trouble["marine-le-pen"], before["marine-le-pen"])
        for after in (visit, trouble, self.apply("context:security|"), self.apply("context:economy|high")):
            self.assertAlmostEqual(sum(after.values()), 1)
            self.assertTrue(all(value >= 0 for value in after.values()))

    def test_nobody_outside_the_ballot_moves_votes(self):
        for candidate, value in self.apply("proposal|le-pen").items():
            self.assertAlmostEqual(value, self.states["electorate"][candidate])


if __name__ == "__main__":
    unittest.main()
