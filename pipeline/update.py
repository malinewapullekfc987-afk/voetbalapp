"""Hoofdpijplijn: ophalen -> controleren tegen officiële stand -> model -> opslaan -> evalueren -> melden."""
import datetime as dt, json, os, pathlib, re, sys, zlib
from engine import forecast, model
from engine.standings import FORFEIT_BOTH_AGAINST, Match, compute_standings
from pipeline import evaluate, notify
from pipeline.parse import parse_calendar, parse_ranking

ROOT = pathlib.Path(__file__).resolve().parent.parent
def sc(o, home):
    if o.forfeit == "both":
        return (0, FORFEIT_BOTH_AGAINST)
    return (o.home_goals, o.away_goals) if home else (o.away_goals, o.home_goals)

TIEBREAK = ("points", "wins", "goal_diff", "goals_for")
TIEBREAK_NOTE = ("Gelijke stand wordt hier beslist op wins, doelsaldo en doelpunten voor. "
                 "De officiële regels per reeks zijn NIET gecontroleerd; de officiële stand van Voetbal Vlaanderen blijft leidend.")

def now_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()

def age_group(name):
    m = re.search(r"(?<![A-Za-z])U ?([0-9]{1,2})(?![0-9])", name or "", re.I)
    if m:
        return f"U{int(m.group(1))}"
    return "Senioren" if re.search(r"eerste|reserve|elftal", name or "", re.I) else None

def sim_status(m):
    if m["status"] in ("gespeeld", "gepland", "uitgesteld"):
        return m["status"]
    if m["status"] == "forfait_niet_geteld":
        return "afgelast"
    raw = (m.get("raw_state") or "").lower()
    return "afgelast" if ("cancel" in raw or "afgelast" in raw) else "uitgesteld"

def collect(client, cfg, errors):
    seeds, club_teams = {}, {}
    for c in cfg["clubs"]:
        try:
            teams = client.club_teams(c["id"])["clubTeams"]
        except Exception as e:
            errors.append(f"ploegenlijst club {c['id']}: {e}"); continue
        club_teams[c["id"]] = teams
        for t in teams:
            seeds[str(t["id"])] = {"name": t["name"], "club_id": c["id"], "club_name": c["name"]}
    for tid in cfg.get("extra_team_ids", []):
        seeds.setdefault(str(tid), {"name": f"Ploeg {tid}", "club_id": None, "club_name": None})
    cals, warns = {}, []
    def cal(tid):
        if tid not in cals:
            try:
                ms, w = parse_calendar(client.calendar(tid)); cals[tid] = ms; warns.extend(w)
            except Exception as e:
                cals[tid] = None; errors.append(f"kalender ploeg {tid}: {e}")
        return cals[tid]
    series = {}
    for tid in seeds:
        try:
            for s in parse_ranking(client.ranking(tid)):
                d = series.setdefault(s["id"], {"id": s["id"], "name": s["name"], "official": None, "seed_teams": []})
                d["seed_teams"].append(tid)
                if s["official"] and not d["official"]:
                    d["official"] = s["official"]
        except Exception as e:
            errors.append(f"stand ploeg {tid}: {e}")
        cal(tid)
    for sid, s in series.items():                       # alle deelnemers van elke reeks
        parts = {r["team_id"] for r in s["official"]} if s["official"] else set()
        for t in s["seed_teams"]:
            for m in cals.get(t) or []:
                if m["series_id"] == sid:
                    parts |= {m["home"]["id"], m["away"]["id"]}
        s["participants"] = parts
        for p in parts:
            cal(p)
    return seeds, club_teams, series, cals, warns

def series_matches(sid, cals):
    by = {}
    for ms in cals.values():
        for m in ms or []:
            if m["series_id"] == sid:
                by[m["id"]] = m
    return sorted(by.values(), key=lambda m: (m["start"] or "", m["id"]))

def build_series(sid, s, ms, seeds, n_sim, run_ts):
    names, clubs = {}, {}
    for r in s["official"] or []:
        names[r["team_id"]] = r["name"]; clubs[r["team_id"]] = r["club_id"]
    for m in ms:
        for side in ("home", "away"):
            names.setdefault(m[side]["id"], m[side]["name"]); clubs.setdefault(m[side]["id"], m[side]["club_id"])
    ids = sorted(set(names) | s["participants"])
    objs = [Match(m["home"]["id"], m["away"]["id"], m["home_goals"], m["away_goals"], sim_status(m), m.get("forfeit")) for m in ms]
    own = compute_standings(ids, objs, TIEBREAK)
    for r in own:
        r["name"] = names.get(r["team"]); r["team_id"] = r.pop("team")
    # controle tegen officiële stand
    check = {"status": "geen_officiele_stand", "mismatches": []}
    if s["official"] and all(o["points"] is None for o in s["official"]):
        check["status"] = "geen_klassement"      # reeks zonder punten/klassement in de officiële bron
    elif s["official"]:
        check["status"] = "ok"
        mine = {r["team_id"]: r for r in own}
        for o in s["official"]:
            r = mine.get(o["team_id"])
            pairs = [("points", "points"), ("played", "played"), ("wins", "won"), ("draws", "drawn"), ("losses", "lost"),
                     ("goals_for", "gf"), ("goals_against", "ga")]
            diff = {a: (r[a] if r else None, o[b]) for a, b in pairs if (r[a] if r else None) != o[b]}
            if diff:
                check["mismatches"].append({"team_id": o["team_id"], "name": o["name"], "verschil": diff})
        if check["mismatches"]:
            check["status"] = "afwijkend"
    played = [m for m, o in zip(ms, objs) if o.played]
    remaining = [(m, o) for m, o in zip(ms, objs) if not o.played and o.status in ("gepland", "uitgesteld")]
    seed = zlib.crc32(f"{sid}-{run_ts[:10]}".encode())
    sim = model.simulate(ids, objs, n_sim=n_sim, tiebreak=TIEBREAK, seed=seed)
    avg_h, avg_a, atk, dfn, games = forecast.strengths_export(ids, objs)
    rating = {t: atk[t] / dfn[t] for t in ids}
    forecasts = {}
    for m, o in remaining:
        lh = avg_h * atk[o.home] * dfn[o.away]; la = avg_a * atk[o.away] * dfn[o.home]
        ph, pd, pa = forecast.outcome_probs(lh, la)
        forecasts[m["id"]] = {"lam_h": lh, "lam_a": la, "p": [ph, pd, pa]}
    diff = {}
    for t in ids:
        opp = [rating[o.away if o.home == t else o.home] for m, o in remaining if t in (o.home, o.away)]
        diff[t] = {"avg_opponent_rating": (sum(opp) / len(opp)) if opp else None, "n_remaining": len(opp)}
    ranked = sorted([t for t in ids if diff[t]["avg_opponent_rating"] is not None], key=lambda t: -diff[t]["avg_opponent_rating"])
    for i, t in enumerate(ranked, 1):
        diff[t]["difficulty_rank"] = i
    stats = {}
    for t in ids:
        mine = [(m, o) for m, o in zip(ms, objs) if o.played and t in (o.home, o.away)]
        res = []
        for m, o in mine:
            gf, ga = sc(o, o.home == t)
            res.append("W" if gf > ga else ("L" if gf < ga else "D"))
        def ppg(home):
            rr = [sc(o, home) for m, o in mine if (o.home == t) == home]
            pts = sum(3 if a > b else (1 if a == b else 0) for a, b in rr)
            return {"n": len(rr), "ppg": pts / len(rr) if rr else None}
        stats[t] = {"form": res[-5:], "home": ppg(True), "away": ppg(False), "rating": rating[t]}
    unknown = sorted({m["raw_state"] for m in ms if m["status"] == "onbekend"})
    kind = "beker" if re.match(r"^(BvA|Beker)", s["name"] or "", re.I) else "competitie"
    warnings = [f"onbekende wedstrijdstatus: {u}" for u in unknown]
    if not played:
        warnings.append("nog geen gespeelde wedstrijden in deze reeks: voorspelling is niet onderbouwd door resultaten")
    return {
        "id": sid, "name": s["name"], "kind": kind, "updated_at": run_ts,
        "source": {"name": "Voetbal Vlaanderen (officiële GraphQL-gegevens van voetbalvlaanderen.be)", "official": True},
        "teams": {t: {"name": names.get(t), "club_id": clubs.get(t), "tracked": t in seeds} for t in ids},
        "official": s["official"], "own": own, "check": check,
        "matches": ms, "n_played": len(played), "n_remaining": len(remaining),
        "tiebreak": {"rules": list(TIEBREAK), "verified": False, "note": TIEBREAK_NOTE},
        "model": {"version": model.MODEL_VERSION, "avg_h": avg_h, "avg_a": avg_a,
                  "atk": atk, "dfn": dfn, "games": games},
        "predictions": sim["teams"], "n_simulations": sim["n_simulations"],
        "forecasts": forecasts, "difficulty": diff, "stats": stats, "warnings": warnings,
    }

def run(client, out_root=ROOT, n_sim=None, ntfy_base=None, dry_notify=False):
    n_sim = n_sim or int(os.environ.get("N_SIM", 10000))
    cfg = json.loads((ROOT / "config" / "clubs.json").read_text())
    data = pathlib.Path(out_root) / "docs" / "data"; state_dir = pathlib.Path(out_root) / "data" / "state"
    pred_dir = pathlib.Path(out_root) / "data" / "predictions"
    for d in (data / "series", data / "team", state_dir, pred_dir / "final"):
        d.mkdir(parents=True, exist_ok=True)
    errors, ts = [], now_iso()
    seeds, club_teams, series, cals, warns = collect(client, cfg, errors)
    if not seeds:
        raise SystemExit("Geen enkele ploeg opgehaald: bestaande gegevens blijven ongewijzigd. Fouten: " + "; ".join(errors))
    built, all_matches, tracked_pred, search = {}, {}, {}, {}
    for sid, s in series.items():
        ms = series_matches(sid, cals)
        if not ms and not s["official"]:
            continue
        b = build_series(sid, s, ms, seeds, n_sim, ts)
        built[sid] = b
        (data / "series" / f"{sid}.json").write_text(json.dumps(b, ensure_ascii=False, separators=(",", ":")))
        for m in ms:
            all_matches[m["id"]] = m
        for t, info in b["teams"].items():
            e = search.setdefault(t, {"id": t, "name": info["name"], "club_id": info["club_id"], "series": [], "tracked": info["tracked"]})
            e["series"].append(sid)
        for t, p in b["predictions"].items():
            if t in seeds:
                tracked_pred[f"{sid}:{t}"] = {"exp_pos": p["expected_position"], "name": f'{b["teams"][t]["name"]}'}
    # per gevolgde ploeg: alle wedstrijden (ook beker/vriendschappelijk)
    index_clubs = []
    for c in cfg["clubs"]:
        tl = []
        for t in club_teams.get(c["id"], []):
            tid = str(t["id"]); ms = cals.get(tid) or []
            sids = [sid for sid, b in built.items() if tid in b["teams"]]
            (data / "team" / f"{tid}.json").write_text(json.dumps({"id": tid, "name": t["name"], "club_id": c["id"], "club_name": c["name"],
                "age_group": age_group(t["name"]), "series": sids, "matches": ms, "updated_at": ts}, ensure_ascii=False, separators=(",", ":")))
            tl.append({"id": tid, "name": t["name"], "age_group": age_group(t["name"]), "series": sids,
                       "n_matches": len(ms), "has_table": any(built[s]["official"] for s in sids)})
        index_clubs.append({"id": c["id"], "name": c["name"], "slug": c["slug"], "teams": tl})
    # onveranderlijke voorspellingen + evaluatie
    cand, now = [], dt.datetime.fromisoformat(ts)
    for sid, b in built.items():
        for m in b["matches"]:
            f = b["forecasts"].get(m["id"])
            if f and m["status"] == "gepland" and m["start"]:
                try:
                    s0 = dt.datetime.fromisoformat(m["start"].replace("Z", "+00:00"))
                    s0 = s0 if s0.tzinfo else s0.replace(tzinfo=dt.timezone.utc)
                except ValueError:
                    continue
                if 0 < (s0 - now).total_seconds() <= 14 * 86400:
                    cand.append({"match_id": m["id"], "series_id": sid, "start": m["start"], "home": b["teams"][m["home"]["id"]]["name"],
                                 "away": b["teams"][m["away"]["id"]]["name"], "p": f["p"], "lam": [f["lam_h"], f["lam_a"]]})
    evaluate.log_forecasts(pred_dir / "matches.jsonl", cand, ts, model.MODEL_VERSION)
    acc = evaluate.evaluate(pred_dir / "matches.jsonl", all_matches)
    (data / "accuracy.json").write_text(json.dumps(acc, ensure_ascii=False))
    snap = pred_dir / "final" / f"{ts[:10]}.json"
    if not snap.exists():
        snap.write_text(json.dumps({"created_at": ts, "model": model.MODEL_VERSION, "n_simulations": n_sim, "teams": {
            f"{sid}:{t}": {"name": b["teams"][t]["name"], "series": b["name"], "expected_position": p["expected_position"],
                           "expected_points": p["expected_points"], "position_probabilities": p["position_probabilities"]}
            for sid, b in built.items() for t, p in b["predictions"].items() if t in seeds}}, ensure_ascii=False))
    hist = {}
    for f in sorted((pred_dir / "final").glob("*.json")):
        j = json.loads(f.read_text())
        for k, v in j["teams"].items():
            hist.setdefault(k, []).append([f.stem, round(v["expected_position"], 2), round(v["expected_points"], 2)])
    (data / "prediction_history.json").write_text(json.dumps(hist))
    # meldingen
    sp = state_dir / "state.json"; prev = json.loads(sp.read_text()) if sp.exists() else None
    tm = []
    for tid, tt in ((str(t["id"]), t) for ts_ in club_teams.values() for t in ts_):
        for m in cals.get(tid) or []:
            tm.append({"id": m["id"], "start": m["start"], "status": m["status"], "raw_state": m["raw_state"],
                       "home_goals": m["home_goals"], "away_goals": m["away_goals"],
                       "home_name": m["home"]["name"], "away_name": m["away"]["name"]})
    uniq = {m["id"]: m for m in tm}
    events, newstate = notify.detect_events(prev, list(uniq.values()), tracked_pred, ts)
    sent = 0
    for cat, title, msg in events[:20]:
        sent += bool(notify.send(ntfy_base, cat, title, msg, dry=dry_notify))
    sp.write_text(json.dumps(newstate))
    evp = data / "events.json"; old = json.loads(evp.read_text()) if evp.exists() else []
    evp.write_text(json.dumps(([{"at": ts, "category": c, "title": t, "message": m} for c, t, m in events] + old)[:100], ensure_ascii=False))
    (data / "index.json").write_text(json.dumps({"updated_at": ts, "clubs": index_clubs,
        "series": [{"id": sid, "name": b["name"], "n_teams": len(b["teams"]), "n_played": b["n_played"], "n_remaining": b["n_remaining"],
                    "check": b["check"]["status"]} for sid, b in built.items()]}, ensure_ascii=False))
    (data / "teams.json").write_text(json.dumps(list(search.values()), ensure_ascii=False, separators=(",", ":")))
    (data / "meta.json").write_text(json.dumps({"updated_at": ts, "n_simulations": n_sim, "model_version": model.MODEL_VERSION,
        "source": "Voetbal Vlaanderen (officieel)", "errors": errors, "warnings": warns[:50],
        "ntfy": {k: v for k, v in notify.topics(ntfy_base).items()}, "ntfy_categories": notify.CATEGORIES,
        "tiebreak_note": TIEBREAK_NOTE}, ensure_ascii=False))
    print(f"klaar: {len(built)} reeksen, {len(search)} ploegen, {len(errors)} fouten, {len(events)} meldingen ({sent} verstuurd)")
    return built

if __name__ == "__main__":
    from scraper import vv
    run(vv.Client(), ntfy_base=os.environ.get("NTFY_BASE") or None)
