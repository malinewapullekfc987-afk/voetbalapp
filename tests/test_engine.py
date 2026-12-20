import unittest, itertools, random
from engine.standings import Match, compute_standings
from engine.model import simulate

TEAMS = ["A", "B", "C", "D"]   # SYNTHETISCHE testdata, nooit in de app

class TestStandings(unittest.TestCase):
    def test_points_and_order(self):
        ms = [Match("A","B",2,0), Match("C","D",1,1), Match("B","C",0,3)]
        s = compute_standings(TEAMS, ms)
        self.assertEqual([r["team"] for r in s], ["C","A","D","B"])
        self.assertEqual(s[0]["points"], 4); self.assertEqual(s[1]["points"], 3)
    def test_postponed_not_counted(self):
        ms = [Match("A","B",None,None,"uitgesteld"), Match("A","C",1,0)]
        s = {r["team"]: r for r in compute_standings(TEAMS, ms)}
        self.assertEqual(s["A"]["played"], 1); self.assertEqual(s["B"]["played"], 0)
    def test_tiebreak_goal_diff(self):
        ms = [Match("A","B",5,0), Match("C","D",1,0)]
        s = compute_standings(TEAMS, ms)
        self.assertEqual(s[0]["team"], "A")
    def test_unknown_rule_raises(self):
        with self.assertRaises(NotImplementedError):
            compute_standings(TEAMS, [], tiebreak=("points","onderling"))

class TestModel(unittest.TestCase):
    def _season(self):
        random.seed(1)
        strength = {"A": 2.5, "B": 1.6, "C": 1.0, "D": 0.5}
        fixtures = [Match(h, a) for h, a in itertools.permutations(TEAMS, 2)] * 2
        random.shuffle(fixtures)
        for m in fixtures[:16]:
            m.home_goals = max(0, round(random.gauss(strength[m.home]-0.3*strength[m.away]+0.5, 1)))
            m.away_goals = max(0, round(random.gauss(strength[m.away]-0.3*strength[m.home], 1)))
            m.status = "gespeeld"
        return fixtures
    def test_probabilities_sum_to_one(self):
        r = simulate(TEAMS, self._season(), n_sim=3000, seed=7)
        for t in TEAMS:
            self.assertAlmostEqual(sum(r["teams"][t]["position_probabilities"].values()), 1.0, places=6)
        for k in ("1","2","3","4"):
            self.assertAlmostEqual(sum(r["teams"][t]["position_probabilities"][k] for t in TEAMS), 1.0, places=6)
    def test_scenarios_ordered(self):
        r = simulate(TEAMS, self._season(), n_sim=3000, seed=7)
        s = r["teams"]["A"]["scenarios_points"]
        self.assertGreaterEqual(s["optimistisch"], s["realistisch"]); self.assertGreaterEqual(s["realistisch"], s["pessimistisch"])
    def test_finished_season_is_certain(self):
        ms = [Match(h, a, 2 if h < a else 0, 0) for h, a in itertools.permutations(TEAMS, 2)]
        r = simulate(TEAMS, ms, n_sim=500, seed=1)
        self.assertEqual(r["teams"]["A"]["position_probabilities"]["1"], 1.0)
    def test_strong_team_favoured(self):
        r = simulate(TEAMS, self._season(), n_sim=4000, seed=3)
        self.assertGreater(r["teams"]["A"]["expected_points"], r["teams"]["D"]["expected_points"])

if __name__ == "__main__":
    unittest.main()
