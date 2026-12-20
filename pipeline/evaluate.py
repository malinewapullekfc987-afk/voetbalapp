"""Bevroren wedstrijdvoorspellingen bewaren en achteraf toetsen aan officiële uitslagen."""
import json, math, pathlib

def read_jsonl(path):
    p = pathlib.Path(path)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]

def log_forecasts(path, candidates, now_iso, model_version):
    """Voegt alleen NIEUWE wedstrijden toe. Bestaande regels worden nooit aangepast."""
    p = pathlib.Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    known = {r["match_id"] for r in read_jsonl(p)}
    new = [dict(c, logged_at=now_iso, model=model_version) for c in candidates if c["match_id"] not in known]
    if new:
        with p.open("a") as f:
            for r in new:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(new)

def _outcome(m):
    return "H" if m["home_goals"] > m["away_goals"] else ("A" if m["home_goals"] < m["away_goals"] else "D")

def evaluate(path, matches_by_id):
    rows, corrected = [], 0
    for r in read_jsonl(path):
        m = matches_by_id.get(r["match_id"])
        if not m or m["status"] != "gespeeld":
            continue
        act = _outcome(m); p = dict(zip("HDA", r["p"]))
        pick = max(p, key=p.get)
        brier = sum((p[k] - (1.0 if k == act else 0.0)) ** 2 for k in "HDA")
        rows.append({"match_id": r["match_id"], "start": m["start"], "series_id": r.get("series_id"),
                     "home": r.get("home"), "away": r.get("away"), "p": r["p"], "actual": act, "pick": pick,
                     "hit": pick == act, "brier": brier, "logloss": -math.log(max(p[act], 1e-9))})
    n = len(rows)
    out = {"n_evaluated": n, "n_logged": len(read_jsonl(path))}
    if n:
        out.update(accuracy=sum(r["hit"] for r in rows) / n, brier=sum(r["brier"] for r in rows) / n,
                   logloss=sum(r["logloss"] for r in rows) / n,
                   baseline_brier_uniform=2 / 3)
        months = {}
        for r in rows:
            k = (r["start"] or "")[:7]
            d = months.setdefault(k, {"n": 0, "hits": 0, "brier": 0.0}); d["n"] += 1; d["hits"] += r["hit"]; d["brier"] += r["brier"]
        out["by_month"] = [{"month": k, "n": v["n"], "accuracy": v["hits"] / v["n"], "brier": v["brier"] / v["n"]} for k, v in sorted(months.items())]
        bins = [[0, 0] for _ in range(10)]
        for r in rows:
            for k, pr in zip("HDA", r["p"]):
                b = min(9, int(pr * 10)); bins[b][0] += 1; bins[b][1] += (k == r["actual"])
        out["calibration"] = [{"bin": f"{i*10}-{i*10+10}%", "n": a, "observed": (h / a if a else None)} for i, (a, h) in enumerate(bins)]
        out["recent"] = rows[-30:]
    return out
