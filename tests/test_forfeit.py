import unittest
from engine.standings import Match, compute_standings
from engine.model import simulate

TEAMS = ["A", "B", "C", "D"]   # SYNTHETISCHE testdata

class TestForfeit(unittest.TestCase):
    def test_both_forfeit_counts_as_loss_for_both(self):
        ms = [Match("A", "B", None, None, "gespeeld", "both"), Match("C", "D", 2, 0)]
        s = {r["team"]: r for r in compute_standings(TEAMS, ms)}
        self.assertEqual((s["A"]["played"], s["A"]["losses"], s["A"]["goals_against"], s["A"]["points"]), (1, 1, 5, 0))
        self.assertEqual((s["B"]["played"], s["B"]["losses"], s["B"]["goals_against"]), (1, 1, 5))
    def test_one_sided_forfeit_uses_given_score(self):
        s = {r["team"]: r for r in compute_standings(TEAMS, [Match("A", "B", 5, 0, "gespeeld", "one")])}
        self.assertEqual((s["A"]["points"], s["A"]["goals_for"], s["B"]["goals_against"]), (3, 5, 5))
    def test_forfeits_ignored_for_strength_and_counted_in_simulation_base(self):
        ms = [Match("A", "B", None, None, "gespeeld", "both"), Match("C", "D", 1, 0), Match("A", "C"), Match("B", "D")]
        r = simulate(TEAMS, ms, n_sim=300, seed=2)
        self.assertEqual(r["teams"]["A"]["matches_played"], 0)      # forfait telt niet als gespeelde wedstrijd voor sterkte

if __name__ == "__main__":
    unittest.main()
