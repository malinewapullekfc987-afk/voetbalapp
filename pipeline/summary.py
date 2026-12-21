"""Maakt docs/data/home.json: compacte gegevens voor het startscherm (dashboards, uitslagen, programma)."""
import datetime as dt, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

def _t(s):
    try:
        x = dt.datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        return x if x.tzinfo else x.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None

def build(data_dir):
    d = pathlib.Path(data_dir)
    idx = json.loads((d / "index.json").read_text())
    now = dt.datetime.now(dt.timezone.utc)
    series = {}
    def S(sid):
        if sid not in series:
            series[sid] = json.loads((d / "series" / f"{sid}.json").read_text())
        return series[sid]
    clubs, recent, upcoming, preds = [], {}, {}, []
    for c in idx["clubs"]:
        tl = []
        for t in c["teams"]:
            tf = json.loads((d / "team" / f"{t['id']}.json").read_text())
            ms = tf["matches"]
            ser = []
            for sid in t["series"]:
                b = S(sid); tid = t["id"]
                off = next((r for r in (b["official"] or []) if r["team_id"] == tid), None)
                own = next((r for r in b["own"] if r["team_id"] == tid), None)
                has_table = bool(off and off.get("points") is not None)
                p = b["predictions"].get(tid)
                e = {"id": sid, "name": b["name"], "has_table": has_table, "check": b["check"]["status"],
                     "position": off["position"] if has_table else None,
                     "points": off["points"] if has_table else None, "played": off["played"] if off else (own["played"] if own else 0),
                     "kind": b.get("kind", "competitie"), "n_teams": len(b["teams"]), "form": b["stats"].get(tid, {}).get("form", []),
                     "n_remaining": b["difficulty"].get(tid, {}).get("n_remaining", 0), "n_played_series": b["n_played"]}
                if p and has_table and b["n_played"] and b.get("kind") != "beker":
                    e.update(exp_pos=p["expected_position"], exp_pts=p["expected_points"],
                             p_first=p["position_probabilities"].get("1"), confidence=p["confidence_level"],
                             confidence_pct=p["confidence_pct"])
                    preds.append({"team_id": tid, "team": f"{c['name']} {t['name']}", "series_id": sid, "series": b["name"],
                                  "exp_pos": p["expected_position"], "exp_pts": p["expected_points"],
                                  "p_first": p["position_probabilities"].get("1"), "confidence": p["confidence_level"],
                                  "n_remaining": e["n_remaining"]})
                ser.append(e)
            fin = sorted([m for m in ms if m["status"] == "gespeeld"], key=lambda m: m["start"] or "")
            nxt = sorted([m for m in ms if m["status"] in ("gepland", "uitgesteld") and (_t(m["start"]) is None or _t(m["start"]) >= now - dt.timedelta(hours=3))],
                         key=lambda m: m["start"] or "9")
            slim = lambda m: {"id": m["id"], "start": m["start"], "home": m["home"]["name"], "away": m["away"]["name"],
                              "home_id": m["home"]["id"], "away_id": m["away"]["id"], "hg": m["home_goals"], "ag": m["away_goals"],
                              "status": m["status"], "series": m["series_name"]}
            for m in fin[-5:]:
                recent.setdefault(m["id"], dict(slim(m), team_id=t["id"], team=f"{t['name']}", club=c["slug"]))
            for m in nxt[:3]:
                upcoming.setdefault(m["id"], dict(slim(m), team_id=t["id"], team=f"{t['name']}", club=c["slug"]))
            tl.append({"id": t["id"], "name": t["name"], "age_group": t["age_group"], "series": ser,
                       "last": slim(fin[-1]) if fin else None, "next": slim(nxt[0]) if nxt else None})
        clubs.append({"id": c["id"], "name": c["name"], "slug": c["slug"], "teams": tl})
    preds.sort(key=lambda x: -(x["p_first"] or 0))
    return {"updated_at": idx["updated_at"], "clubs": clubs,
            "recent": sorted(recent.values(), key=lambda m: m["start"] or "", reverse=True)[:20],
            "upcoming": sorted(upcoming.values(), key=lambda m: m["start"] or "9")[:20],
            "predictions": preds}

def main(data_dir=None):
    d = pathlib.Path(data_dir or ROOT / "docs" / "data")
    (d / "home.json").write_text(json.dumps(build(d), ensure_ascii=False, separators=(",", ":")))
    print("home.json geschreven")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
