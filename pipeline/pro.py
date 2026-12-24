"""Profcompetities via football-data.org (gratis plan, 12 competities). Vereist het geheim FD_TOKEN.

LET OP: de vorm van de API-antwoorden is afgeleid uit de documentatie en nog NIET met een echte sleutel
getest. Gebruik daarom de ruwe antwoorden (data/state/probe_pro) om dit na de eerste echte run te controleren."""
import datetime as dt, json, os, pathlib, time, urllib.error, urllib.request
from pipeline import evaluate, update
from engine import model

BASE = 'https://api.football-data.org/v4/'
ATTRIBUTION = 'Football data provided by the Football-Data.org API'
STAGES = ('REGULAR_SEASON', 'LEAGUE_STAGE')
# (code, soort): 'competitie' = volledige competitie, 'beker' = toernooiformat zonder eindstandvoorspelling
COMPETITIONS = [('PL', 'competitie'), ('ELC', 'competitie'), ('BL1', 'competitie'), ('SA', 'competitie'),
                ('PD', 'competitie'), ('FL1', 'competitie'), ('DED', 'competitie'), ('PPL', 'competitie'),
                ('BSA', 'competitie'), ('CL', 'beker')]
NAMES = {'PL': 'Premier League', 'ELC': 'Championship', 'BL1': 'Bundesliga', 'SA': 'Serie A', 'PD': 'Primera Division',
         'FL1': 'Ligue 1', 'DED': 'Eredivisie', 'PPL': 'Primeira Liga', 'BSA': 'Serie A (Brazilie)', 'CL': 'Champions League'}


class FDClient:
    def __init__(self, token, pause=6.5):
        self.token, self.pause = token, pause

    def get(self, path):
        last = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(BASE + path, headers={'X-Auth-Token': self.token, 'User-Agent': 'voetbalapp'})
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode('utf-8'))
                self.save(path, data)
                time.sleep(self.pause)
                return data
            except urllib.error.HTTPError as e:
                last = e
                time.sleep(65 if e.code == 429 else 5 * (attempt + 1))
            except Exception as e:
                last = e
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f'{path} mislukt: {last}')

    def save(self, path, data):
        """Bewaart per antwoord eenmalig een steekproef, om de vorm van de API te kunnen controleren."""
        try:
            d = update.ROOT / "data" / "state" / "probe_pro"
            d.mkdir(parents=True, exist_ok=True)
            f = d / (path.replace("/", "_") + ".json")
            if not f.exists():
                f.write_text(json.dumps(data)[:300000])
        except Exception:
            pass

    def standings(self, code):
        return self.get(f'competitions/{code}/standings')

    def matches(self, code):
        return self.get(f'competitions/{code}/matches')


def tid(x):
    return 'fd-' + str(x)


def parse_standings(data):
    """Geeft officiële rijen in hetzelfde formaat als de amateurstanden."""
    tables = [s for s in (data or {}).get('standings') or [] if s.get('type') == 'TOTAL']
    pick = next((s for s in tables if s.get('stage') in STAGES), tables[0] if tables else None)
    rows = []
    for r in (pick or {}).get('table') or []:
        t = r['team']
        rows.append({'team_id': tid(t['id']), 'name': t.get('name') or t.get('shortName'), 'club_id': None,
                     'position': r['position'], 'points': r['points'], 'played': r['playedGames'], 'won': r['won'],
                     'drawn': r['draw'], 'lost': r['lost'], 'gf': r['goalsFor'], 'ga': r['goalsAgainst'],
                     'gd': r.get('goalDifference')})
    return rows


STATUS = {'FINISHED': 'gespeeld', 'AWARDED': 'gespeeld', 'SCHEDULED': 'gepland', 'TIMED': 'gepland',
          'POSTPONED': 'uitgesteld', 'SUSPENDED': 'uitgesteld', 'CANCELLED': 'forfait_niet_geteld'}


def parse_matches(code, comp_name, data):
    out = []
    for m in (data or {}).get('matches') or []:
        if m.get('stage') and m['stage'] not in STAGES:
            continue
        raw = m.get('status')
        status = STATUS.get(raw, 'onbekend')
        ft = ((m.get('score') or {}).get('fullTime')) or {}
        hg, ag = ft.get('home'), ft.get('away')
        if status == 'gespeeld' and (hg is None or ag is None):
            status = 'onbekend'
        h, a = m['homeTeam'], m['awayTeam']
        if h.get('id') is None or a.get('id') is None:
            continue
        out.append({'id': 'fd-' + str(m['id']), 'start': m.get('utcDate'), 'series_id': 'FD_' + code, 'series_name': comp_name,
                    'home': {'id': tid(h['id']), 'name': h.get('name'), 'club_id': None},
                    'away': {'id': tid(a['id']), 'name': a.get('name'), 'club_id': None},
                    'status': status, 'raw_state': raw,
                    'home_goals': hg if status == 'gespeeld' else None, 'away_goals': ag if status == 'gespeeld' else None,
                    'forfeit': None, 'age_group': None, 'outcome_raw': None})
    out.sort(key=lambda x: (x['start'] or '', x['id']))
    return out


def build_competition(code, kind, std, mt, ts, n_sim):
    comp = (mt or {}).get('competition') or (std or {}).get('competition') or {}
    name = comp.get('name') or NAMES.get(code, code)
    country = ((comp.get('area') or {}).get('name')) or ((std or {}).get('area') or {}).get('name') or ''
    rows = parse_standings(std)
    ms = parse_matches(code, name, mt)
    parts = {r['team_id'] for r in rows}
    for m in ms:
        parts |= {m['home']['id'], m['away']['id']}
    b = update.build_series('FD_' + code, {'name': name, 'official': rows or None, 'participants': parts}, ms, {}, n_sim, ts)
    b['kind'] = kind
    b['country'] = country
    b['source'] = {'name': 'football-data.org (gratis plan, niet-officieel)', 'official': False}
    b['attribution'] = ATTRIBUTION
    return b


def run(client, out_root=update.ROOT, n_sim=None):
    n_sim = n_sim or int(os.environ.get('N_SIM', 10000))
    root = pathlib.Path(out_root)
    data = root / 'docs' / 'data'
    pred_dir = root / 'data' / 'predictions'
    (data / 'series').mkdir(parents=True, exist_ok=True)
    pred_dir.mkdir(parents=True, exist_ok=True)
    ts = update.now_iso()
    errors, built = [], {}
    for code, kind in COMPETITIONS:
        try:
            std = client.standings(code)
            mt = client.matches(code)
            built[code] = build_competition(code, kind, std, mt, ts, n_sim)
        except Exception as e:
            errors.append(f'{code}: {e}')
    for code, b in built.items():
        (data / 'series' / f'FD_{code}.json').write_text(json.dumps(b, ensure_ascii=False, separators=(',', ':')))
    # zoekindex en reekslijst samenvoegen met de amateurgegevens (oude profgegevens eerst verwijderen)
    tp = data / 'teams.json'
    teams = json.loads(tp.read_text()) if tp.exists() else []
    if built:
        teams = [t for t in teams if not str(t['id']).startswith('fd-')]
        by = {}
        for code in built:
            b = built[code]
            for t, info in b['teams'].items():
                e = by.setdefault(t, {'id': t, 'name': info['name'], 'club_id': None, 'series': [], 'tracked': False, 'pro': True})
                e['series'].append(b['id'])
        teams += list(by.values())
        tp.write_text(json.dumps(teams, ensure_ascii=False, separators=(',', ':')))
        ip = data / 'index.json'
        idx = json.loads(ip.read_text()) if ip.exists() else {'updated_at': ts, 'clubs': [], 'series': []}
        idx['series'] = [s for s in idx['series'] if not str(s['id']).startswith('FD_')] + [
            {'id': b['id'], 'name': b['name'], 'n_teams': len(b['teams']), 'n_played': b['n_played'],
             'n_remaining': b['n_remaining'], 'check': b['check']['status']} for b in built.values()]
        ip.write_text(json.dumps(idx, ensure_ascii=False))
    # onveranderlijke wedstrijdvoorspellingen (14 dagen vooraf) + gezamenlijke evaluatie
    now = dt.datetime.fromisoformat(ts)
    cand = []
    for b in built.values():
        for m in b['matches']:
            f = b['forecasts'].get(m['id'])
            if f and m['status'] == 'gepland' and m['start']:
                try:
                    s0 = dt.datetime.fromisoformat(m['start'].replace('Z', '+00:00'))
                    s0 = s0 if s0.tzinfo else s0.replace(tzinfo=dt.timezone.utc)
                except ValueError:
                    continue
                if 0 < (s0 - now).total_seconds() <= 14 * 86400:
                    cand.append({'match_id': m['id'], 'series_id': b['id'], 'start': m['start'],
                                 'home': b['teams'][m['home']['id']]['name'], 'away': b['teams'][m['away']['id']]['name'],
                                 'p': f['p'], 'lam': [f['lam_h'], f['lam_a']]})
    evaluate.log_forecasts(pred_dir / 'matches.jsonl', cand, ts, model.MODEL_VERSION)
    by_id = {}
    for f in (data / 'series').glob('*.json'):
        for m in json.loads(f.read_text())['matches']:
            by_id[m['id']] = m
    (data / 'accuracy.json').write_text(json.dumps(evaluate.evaluate(pred_dir / 'matches.jsonl', by_id), ensure_ascii=False))
    # samenvatting voor het startscherm
    comps = []
    for code, b in built.items():
        rows = b['official'] or [dict(r, won=r['wins']) for r in b['own'] if r['played']]
        comps.append({'id': b['id'], 'code': code, 'name': b['name'], 'country': b.get('country', ''), 'kind': b['kind'],
                      'n_teams': len(b['teams']), 'n_played': b['n_played'], 'n_remaining': b['n_remaining'],
                      'check': b['check']['status'],
                      'top': [{'team_id': r['team_id'], 'name': r['name'], 'position': r['position'], 'points': r['points'],
                               'played': r['played']} for r in sorted(rows, key=lambda r: r['position'])[:5]]})
    pp = data / 'pro.json'
    if not built and pp.exists():
        old = json.loads(pp.read_text())
        old['errors'] = errors
        pp.write_text(json.dumps(old, ensure_ascii=False))
    else:
        pp.write_text(json.dumps({'enabled': True, 'updated_at': ts, 'attribution': ATTRIBUTION, 'errors': errors,
                                  'competitions': comps}, ensure_ascii=False))
    print(f'profcompetities: {len(built)} van {len(COMPETITIONS)} gelukt, {len(errors)} fouten')
    return built


def main():
    data = update.ROOT / 'docs' / 'data'
    data.mkdir(parents=True, exist_ok=True)
    token = os.environ.get('FD_TOKEN', '').strip()
    if not token:
        pp = data / 'pro.json'
        if not pp.exists() or not json.loads(pp.read_text()).get('enabled'):
            pp.write_text(json.dumps({'enabled': False, 'message': 'Profcompetities zijn nog niet geactiveerd: er is nog geen gratis football-data.org-sleutel ingesteld.'}, ensure_ascii=False))
        print('geen FD_TOKEN: profcompetities overgeslagen')
        return
    run(FDClient(token))


if __name__ == '__main__':
    main()
