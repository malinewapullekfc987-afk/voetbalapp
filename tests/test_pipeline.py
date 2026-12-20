"""Pijplijntest met SYNTHETISCHE API-antwoorden (nep-ploegen, alleen voor tests)."""
import datetime as dt, itertools, json, pathlib, tempfile, unittest
from pipeline import update, evaluate, notify

T = {"11": "Test FC", "12": "Voorbeeld United", "13": "Sample City", "14": "Demo Rovers"}
STRENGTH = {"11": 3, "12": 2, "13": 1, "14": 0}

class Stub:
    def __init__(self, n_played):
        pairs = list(itertools.permutations(T, 2)); self.ms = []
        for i, (h, a) in enumerate(pairs):
            played = i < n_played
            hg = max(0, STRENGTH[h] - STRENGTH[a] + 1) if played else None
            ag = max(0, STRENGTH[a] - STRENGTH[h]) if played else None
            self.ms.append({"id": f"m{i}", "startTime": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=(i - n_played) + 2)).replace(microsecond=0).isoformat(), "state": "finished" if played else "planned",
                "series": {"id": "CHP_T", "name": "Testreeks U17"}, "ageGroup": "U17",
                "homeTeam": {"id": h, "name": T[h], "clubId": "1898"}, "awayTeam": {"id": a, "name": T[a], "clubId": "1898"},
                "outcome": {"homeTeamGoals": hg, "awayTeamGoals": ag}})
    def club_teams(self, cid):
        return {"clubTeams": [{"id": "11", "clubId": "1898", "name": "U17 A"}]} if cid == "1898" else {"clubTeams": []}
    def calendar(self, tid):
        return {"teamCalendar": [m for m in self.ms if tid in (m["homeTeam"]["id"], m["awayTeam"]["id"])]}
    def ranking(self, tid):
        from engine.standings import Match, compute_standings
        ms = [Match(m["homeTeam"]["id"], m["awayTeam"]["id"], m["outcome"]["homeTeamGoals"], m["outcome"]["awayTeamGoals"],
                    "gespeeld" if m["state"] == "finished" else "gepland") for m in self.ms]
        rows = [{"teamId": r["team"], "name": T[r["team"]], "clubId": "1898", "position": r["position"], "points": r["points"],
                 "matchesPlayed": r["played"], "matchesWon": r["wins"], "matchesDrawn": r["draws"], "matchesLost": r["losses"],
                 "goalsFor": r["goals_for"], "goalsAgainst": r["goals_against"], "goalDifference": r["goal_diff"]}
                for r in compute_standings(list(T), ms)]
        return {"teamSeriesAndRankings": {"series": [{"name": "Testreeks U17", "serieId": "CHP_T"}],
                "rankings": [{"id": "CHP_T", "name": "Testreeks U17", "visibility": True,
                              "rankings": [{"type": "generalRanking", "teams": rows}]}]}}

class TestPipeline(unittest.TestCase):
    def test_full_run_and_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            b = update.run(Stub(6), out_root=d, n_sim=500, ntfy_base="test", dry_notify=True)
            s = b["CHP_T"]
            self.assertEqual(s["check"]["status"], "ok")
            self.assertEqual(s["n_played"], 6); self.assertEqual(s["n_remaining"], 6)
            for t, p in s["predictions"].items():
                self.assertAlmostEqual(sum(p["position_probabilities"].values()), 1.0, places=6)
            data = pathlib.Path(d) / "docs" / "data"
            for f in ("index.json", "teams.json", "meta.json", "accuracy.json", "series/CHP_T.json", "team/11.json"):
                self.assertTrue((data / f).exists(), f)
            log = pathlib.Path(d) / "data" / "predictions" / "matches.jsonl"
            first = log.read_text()
            update.run(Stub(6), out_root=d, n_sim=500, dry_notify=True)
            self.assertEqual(log.read_text(), first)            # voorspellingen blijven ongewijzigd
    def test_new_result_event_and_evaluation(self):
        with tempfile.TemporaryDirectory() as d:
            update.run(Stub(6), out_root=d, n_sim=300, dry_notify=True)   # eerste run: geen meldingen
            ev0 = json.loads((pathlib.Path(d) / "docs/data/events.json").read_text())
            self.assertEqual(ev0, [])
            update.run(Stub(8), out_root=d, n_sim=300, dry_notify=True)
            ev = json.loads((pathlib.Path(d) / "docs/data/events.json").read_text())
            self.assertTrue(any(e["category"] == "uitslagen" for e in ev))
    def test_mismatch_detected(self):
        class Bad(Stub):
            def ranking(self, tid):
                r = super().ranking(tid)
                r["teamSeriesAndRankings"]["rankings"][0]["rankings"][0]["teams"][0]["points"] += 1
                return r
        with tempfile.TemporaryDirectory() as d:
            b = update.run(Bad(6), out_root=d, n_sim=200, dry_notify=True)
            self.assertEqual(b["CHP_T"]["check"]["status"], "afwijkend")

class TestEvaluate(unittest.TestCase):
    def test_metrics(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "l.jsonl"
            n = evaluate.log_forecasts(p, [{"match_id": "a", "p": [0.6, 0.2, 0.2]}, {"match_id": "b", "p": [0.2, 0.2, 0.6]}], "t", "v")
            self.assertEqual(n, 2)
            self.assertEqual(evaluate.log_forecasts(p, [{"match_id": "a", "p": [0.1, 0.1, 0.8]}], "t2", "v"), 0)
            ms = {"a": {"status": "gespeeld", "home_goals": 2, "away_goals": 0, "start": "2027-01-01"},
                  "b": {"status": "gespeeld", "home_goals": 2, "away_goals": 0, "start": "2027-01-02"}}
            r = evaluate.evaluate(p, ms)
            self.assertEqual(r["n_evaluated"], 2); self.assertAlmostEqual(r["accuracy"], 0.5)

class TestNotify(unittest.TestCase):
    def test_first_run_silent(self):
        ev, st = notify.detect_events(None, [{"id": "1", "home_name": "A", "away_name": "B", "start": "2027-01-01T10:00:00Z",
                                              "status": "gespeeld", "home_goals": 1, "away_goals": 0}], {}, "2027-01-02T00:00:00+00:00")
        self.assertEqual(ev, []); self.assertTrue(st["initialized"])

if __name__ == "__main__":
    unittest.main()
