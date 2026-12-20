import json, pathlib, unittest
from pipeline.parse import parse_calendar, parse_ranking
from engine.standings import Match, compute_standings

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = {  # echte API-antwoorden uit de verkenning (data/discovery2)
    "calendar_pulle_u17b.json": "data/discovery2/pulle_u17/gql_011_GetTeamCalendar.json",
    "ranking_pulle_u17b.json": "data/discovery2/pulle_u17/gql_007_getSeriesAndRankingsQuery.json",
    "calendar_pulderbos_u17.json": "data/discovery2/pulderbos/gql_011_GetTeamCalendar.json",
}
def load(n): return json.loads((ROOT / FILES[n]).read_text())["data"]

class TestRealData(unittest.TestCase):
    def test_calendar_matches_official_ranking_for_pulle(self):
        ms, w = parse_calendar(load("calendar_pulle_u17b.json"))
        self.assertEqual(w, [])
        series = parse_ranking(load("ranking_pulle_u17b.json"))[0]
        official = {r["team_id"]: r for r in series["official"]}
        mine = [m for m in ms if m["series_id"] == series["id"]]     # beker/vriendschappelijk uitsluiten
        self.assertEqual(len(mine), 14)
        T = "383497"
        mm = [Match(m["home"]["id"], m["away"]["id"], m["home_goals"], m["away_goals"], "gespeeld") for m in mine]
        row = {r["team"]: r for r in compute_standings([T] + [x for x in official if x != T], mm)}[T]
        o = official[T]
        self.assertEqual((row["points"], row["played"], row["wins"], row["draws"], row["losses"], row["goals_for"], row["goals_against"]),
                         (o["points"], o["played"], o["won"], o["drawn"], o["lost"], o["gf"], o["ga"]))
    def test_other_series_would_break_the_table(self):
        ms, _ = parse_calendar(load("calendar_pulle_u17b.json"))
        self.assertEqual(len(ms), 15)       # inclusief wedstrijd uit andere reeks
        self.assertEqual({m["series_id"] for m in ms}, {"CHP_135871", "FRN_882"})
    def test_planned_has_no_score(self):
        ms, _ = parse_calendar(load("calendar_pulderbos_u17.json"))
        self.assertTrue(all(m["status"] == "gepland" and m["home_goals"] is None for m in ms))
    def test_ranking_without_table(self):
        d = {"teamSeriesAndRankings": {"series": [{"name": "X", "serieId": "S1"}], "rankings": None}}
        s = parse_ranking(d)
        self.assertEqual(s[0]["official"], None)
    def test_shared_position_preserved(self):
        rows = parse_ranking(load("ranking_pulle_u17b.json"))[0]["official"]
        self.assertEqual([r["position"] for r in rows], [1, 2, 2, 4, 5, 6, 7, 8])

if __name__ == "__main__":
    unittest.main()
