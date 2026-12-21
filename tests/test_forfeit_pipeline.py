"""Pijplijn met een wedstrijd waarin beide ploegen forfait gaven (SYNTHETISCHE testdata)."""
import tempfile, unittest
from engine.standings import Match, compute_standings
from pipeline import update
from test_pipeline import Stub, T


class ForfeitStub(Stub):
    def __init__(self, n):
        super().__init__(n)
        self.ms[0]["state"] = "forfeitByBothTeams"
        self.ms[0]["outcome"] = {"homeTeamGoals": None, "awayTeamGoals": None}

    def ranking(self, tid):
        ms = []
        for i, m in enumerate(self.ms):
            h, a = m["homeTeam"]["id"], m["awayTeam"]["id"]
            if i == 0:
                ms.append(Match(h, a, None, None, "gespeeld", "both"))
            else:
                ms.append(Match(h, a, m["outcome"]["homeTeamGoals"], m["outcome"]["awayTeamGoals"],
                                "gespeeld" if m["state"] == "finished" else "gepland"))
        rows = [{"teamId": r["team"], "name": T[r["team"]], "clubId": "1898", "position": r["position"], "points": r["points"],
                 "matchesPlayed": r["played"], "matchesWon": r["wins"], "matchesDrawn": r["draws"], "matchesLost": r["losses"],
                 "goalsFor": r["goals_for"], "goalsAgainst": r["goals_against"], "goalDifference": r["goal_diff"]}
                for r in compute_standings(list(T), ms)]
        return {"teamSeriesAndRankings": {"series": [{"name": "Testreeks U17", "serieId": "CHP_T"}],
                "rankings": [{"id": "CHP_T", "name": "Testreeks U17", "visibility": True,
                              "rankings": [{"type": "generalRanking", "teams": rows}]}]}}


class TestForfeitPipeline(unittest.TestCase):
    def test_run_does_not_crash_and_matches_official_table(self):
        with tempfile.TemporaryDirectory() as d:
            b = update.run(ForfeitStub(6), out_root=d, n_sim=200, dry_notify=True)["CHP_T"]
            self.assertEqual(b["check"]["status"], "ok")
            first = b["matches"][0]
            self.assertEqual(first["forfeit"], "both")
            self.assertEqual(b["stats"][first["home"]["id"]]["form"][0], "L")


if __name__ == "__main__":
    unittest.main()
