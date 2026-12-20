"""Meldingen via ntfy.sh (gratis, geen account). Vier aparte kanalen = vier aparte instellingen."""
import json, os, urllib.request

CATEGORIES = {"uitslagen": "Nieuwe wedstrijduitslagen", "voorspelling": "Veranderingen in de voorspelde eindstand",
              "herinnering": "Herinneringen voor komende wedstrijden", "programma": "Belangrijke wijzigingen in het programma"}

def topics(base):
    return {k: f"{base}-{k}" for k in CATEGORIES} if base else {}

def send(base, category, title, message, dry=False):
    if not base:
        return False
    body = json.dumps({"topic": f"{base}-{category}", "title": title, "message": message}).encode("utf-8")
    if dry:
        return True
    try:
        req = urllib.request.Request("https://ntfy.sh/", data=body, method="POST", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).read()
        return True
    except Exception:
        return False

def detect_events(prev, tracked_matches, tracked_pred, now_iso, remind_hours=26):
    """prev = vorige toestand (of None bij eerste run). Geeft (events, nieuwe_toestand)."""
    import datetime as dt
    st = {"results": {}, "start": {}, "status": {}, "pred": {}, "reminded": list((prev or {}).get("reminded", [])), "initialized": True}
    ev = []
    first = prev is None or not prev.get("initialized")
    now = dt.datetime.fromisoformat(now_iso)
    for m in tracked_matches:
        mid = m["id"]; label = f'{m["home_name"]} - {m["away_name"]}'
        if m["status"] == "gespeeld":
            st["results"][mid] = [m["home_goals"], m["away_goals"]]
            old = (prev or {}).get("results", {}).get(mid)
            if not first:
                if old is None:
                    ev.append(("uitslagen", "Nieuwe uitslag", f'{label}: {m["home_goals"]}-{m["away_goals"]}'))
                elif old != st["results"][mid]:
                    ev.append(("uitslagen", "Uitslag gecorrigeerd", f'{label}: was {old[0]}-{old[1]}, nu {m["home_goals"]}-{m["away_goals"]}'))
        st["start"][mid] = m["start"]; st["status"][mid] = m["status"]
        if not first and m["status"] != "gespeeld":
            os_, ost = prev["start"].get(mid), prev["status"].get(mid)
            if os_ is not None and os_ != m["start"]:
                ev.append(("programma", "Wedstrijd verplaatst", f'{label}: nieuwe datum {m["start"]}'))
            elif ost is not None and ost != m["status"]:
                ev.append(("programma", "Status gewijzigd", f'{label}: {ost} -> {m["status"]} ({m.get("raw_state")})'))
        if m["status"] == "gepland" and m["start"] and mid not in st["reminded"]:
            try:
                s = dt.datetime.fromisoformat(m["start"].replace("Z", "+00:00"))
                if s.tzinfo is None:
                    s = s.replace(tzinfo=dt.timezone.utc)
                delta = (s - now).total_seconds() / 3600
                if 0 < delta <= remind_hours and not first:
                    ev.append(("herinnering", "Wedstrijd binnenkort", f'{label} om {m["start"]}'))
                    st["reminded"].append(mid)
            except ValueError:
                pass
    for tid, p in tracked_pred.items():
        st["pred"][tid] = p["exp_pos"]
        old = (prev or {}).get("pred", {}).get(tid)
        if not first and old is not None and abs(old - p["exp_pos"]) >= 1.0:
            ev.append(("voorspelling", "Voorspelde eindstand gewijzigd", f'{p["name"]}: verwachte plaats {old:.1f} -> {p["exp_pos"]:.1f}'))
    st["reminded"] = st["reminded"][-500:]
    return ev, st
