"""Verkenning: welke competities geeft football-data.org zonder sleutel (gratis)? Maakt geen app-gegevens."""
import json, pathlib, urllib.request

OUT = pathlib.Path('data/probe')
OUT.mkdir(parents=True, exist_ok=True)
res = {}
try:
    req = urllib.request.Request('https://api.football-data.org/v4/competitions', headers={'User-Agent': 'voetbalapp-probe'})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode('utf-8')
        res['status'] = r.status
        res['headers'] = {k: v for k, v in r.getheaders() if k.lower().startswith('x-')}
    (OUT / 'fd_competitions.json').write_text(body[:300000])
    data = json.loads(body)
    comps = data.get('competitions', [])
    res['count'] = len(comps)
    res['list'] = [[c.get('code'), c.get('name'), (c.get('area') or {}).get('name'), c.get('plan')] for c in comps]
except Exception as e:
    res['error'] = str(e)
(OUT / 'fd_summary.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
print(json.dumps(res, indent=1, ensure_ascii=False)[:4000])
