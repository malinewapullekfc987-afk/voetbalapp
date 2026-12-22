"""Verkenning: welke Belgische competities geeft TheSportsDB gratis (testsleutel 123)? Maakt geen app-gegevens."""
import json, pathlib, urllib.request

BASE = 'https://www.thesportsdb.com/api/v1/json/123/'
OUT = pathlib.Path('data/probe')
OUT.mkdir(parents=True, exist_ok=True)
res = {}

def get(name, path):
    try:
        req = urllib.request.Request(BASE + path, headers={'User-Agent': 'voetbalapp-probe'})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode('utf-8')
        res[name] = {'status': 200, 'bytes': len(body)}
        (OUT / (name + '.json')).write_text(body[:200000])
        return json.loads(body)
    except Exception as e:
        res[name] = {'error': str(e)}
        return None

leagues = get('leagues_belgium', 'search_all_leagues.php?c=Belgium&s=Soccer') or {}
items = leagues.get('countries') or leagues.get('leagues') or []
res['leagues_found'] = [[l.get('idLeague'), l.get('strLeague')] for l in items]
for l in items[:3]:
    lid = l['idLeague']
    for season in ['2026-2027', '2025-2026']:
        get('table_' + lid + '_' + season, 'lookuptable.php?l=' + lid + '&s=' + season)
        get('events_' + lid + '_' + season, 'eventsseason.php?id=' + lid + '&s=' + season)
(OUT / 'summary.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
print(json.dumps(res, indent=1, ensure_ascii=False)[:3000])
