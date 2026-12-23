"""Test profcompetities met NAGEBOOTSTE antwoorden. De vorm is uit de documentatie afgeleid, niet met een echte sleutel bevestigd."""
import datetime as dt, json, pathlib, tempfile, unittest
from pipeline import pro

TEAMS = {1: 'Alpha FC', 2: 'Beta United', 3: 'Gamma City', 4: 'Delta Town'}
NOW = dt.datetime.now(dt.timezone.utc)


def iso(days):
    return (NOW + dt.timedelta(days=days)).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def fx_matches():
    ms, i = [], 0
    spec = [(1, 2, 'FINISHED', 3, 0, -20), (3, 4, 'FINISHED', 1, 1, -19), (1, 3, 'FINISHED', 2, 1, -10), (2, 4, 'FINISHED', 0, 2, -9),
            (4, 1, 'TIMED', None, None, 3), (2, 3, 'SCHEDULED', None, None, 4), (3, 1, 'POSTPONED', None, None, 5),
            (4, 2, 'CANCELLED', None, None, 6), (1, 4, 'IN_PLAY', None, None, 0)]
    for h, a, st, hg, ag, d in spec:
        i += 1
        ms.append({'id': 900 + i, 'utcDate': iso(d), 'status': st, 'stage': 'REGULAR_SEASON',
                   'homeTeam': {'id': h, 'name': TEAMS[h]}, 'awayTeam': {'id': a, 'name': TEAMS[a]},
                   'score': {'fullTime': {'home': hg, 'away': ag}}})
    ms.append({'id': 999, 'utcDate': iso(30), 'status': 'SCHEDULED', 'stage': 'PLAYOFFS',
               'homeTeam': {'id': 1, 'name': TEAMS[1]}, 'awayTeam': {'id': 2, 'name': TEAMS[2]}, 'score': {'fullTime': {}}})
    return {'competition': {'name': 'Testliga', 'area': {'name': 'Testland'}}, 'matches': ms}


def fx_standings():
    # Alpha 2-0-0 (+4 doelpunten verschil), Gamma 0-1-1 ... berekend uit de afgelopen wedstrijden hierboven
    rows = {1: (2, 0, 0, 5, 1), 2: (0, 0, 2, 0, 5), 3: (0, 1, 1, 2, 3), 4: (1, 1, 0, 3, 1)}
    # Delta: 1-1 gelijk tegen Gamma, 2-0 winst tegen Beta -> 1 winst 1 gelijk
    table = []
    order = sorted(rows, key=lambda t: (-(3 * rows[t][0] + rows[t][1]), -(rows[t][3] - rows[t][4])))
    for pos, t in enumerate(order, 1):
        w, d, l, gf, ga = rows[t]
        table.append({'position': pos, 'team': {'id': t, 'name': TEAMS[t]}, 'playedGames': w + d + l, 'won': w, 'draw': d, 'lost': l,
                      'points': 3 * w + d, 'goalsFor': gf, 'goalsAgainst': ga, 'goalDifference': gf - ga})
    return {'standings': [{'stage': 'REGULAR_SEASON', 'type': 'TOTAL', 'table': table}]}


class Stub:
    def __init__(self, fail=()):
        self.fail = fail
    def standings(self, code):
        if code in self.fail: raise RuntimeError('API-fout')
        return fx_standings()
    def matches(self, code):
        if code in self.fail: raise RuntimeError('API-fout')
        return fx_matches()


class TestPro(unittest.TestCase):
    def test_parse(self):
        ms = pro.parse_matches('PL', 'Testliga', fx_matches())
        self.assertEqual(len(ms), 9)                                   # playoff-wedstrijd uitgesloten
        st = {m['raw_state']: m['status'] for m in ms}
        self.assertEqual((st['FINISHED'], st['TIMED'], st['POSTPONED'], st['CANCELLED'], st['IN_PLAY']),
                         ('gespeeld', 'gepland', 'uitgesteld', 'forfait_niet_geteld', 'onbekend'))
        self.assertTrue(all(m['home_goals'] is None for m in ms if m['status'] != 'gespeeld'))
    def test_full_run_merges_with_existing_data(self):
        with tempfile.TemporaryDirectory() as d:
            data = pathlib.Path(d) / 'docs' / 'data'; (data).mkdir(parents=True)
            (data / 'teams.json').write_text(json.dumps([{'id': '11', 'name': 'Amateur FC', 'series': ['CHP_X'], 'tracked': True, 'club_id': '1'}]))
            (data / 'index.json').write_text(json.dumps({'updated_at': 'x', 'clubs': [], 'series': [{'id': 'CHP_X', 'name': 'Amateurreeks'}]}))
            built = pro.run(Stub(), out_root=d, n_sim=300)
            self.assertEqual(len(built), len(pro.COMPETITIONS))
            b = built['PL']
            self.assertEqual(b['check']['status'], 'ok')
            self.assertEqual(b['source']['official'], False)
            self.assertIn('Football-Data.org', b['attribution'])
            self.assertEqual(built['CL']['kind'], 'beker')
            teams = json.loads((data / 'teams.json').read_text())
            self.assertIn('11', [t['id'] for t in teams])              # amateurploeg blijft bestaan
            fd = [t for t in teams if t['id'] == 'fd-1'][0]
            self.assertEqual(len(fd['series']), len(pro.COMPETITIONS))  # zelfde team in meerdere competities, 1 vermelding
            self.assertIn('CHP_X', [s['id'] for s in json.loads((data / 'index.json').read_text())['series']])
            pj = json.loads((data / 'pro.json').read_text())
            self.assertTrue(pj['enabled']); self.assertEqual(pj['competitions'][0]['top'][0]['name'], 'Alpha FC')
            n1 = len([t for t in teams if t['id'].startswith('fd-')])
            pro.run(Stub(), out_root=d, n_sim=300)                       # opnieuw: geen dubbele ploegen
            teams2 = json.loads((data / 'teams.json').read_text())
            self.assertEqual(n1, len([t for t in teams2 if t['id'].startswith('fd-')]))
            self.assertTrue((data / 'accuracy.json').exists())
    def test_failing_competition_is_skipped_not_fatal(self):
        with tempfile.TemporaryDirectory() as d:
            built = pro.run(Stub(fail=('PL',)), out_root=d, n_sim=200)
            self.assertNotIn('PL', built); self.assertIn('ELC', built)
            pj = json.loads((pathlib.Path(d) / 'docs/data/pro.json').read_text())
            self.assertEqual(len(pj['errors']), 1)

if __name__ == '__main__':
    unittest.main()
