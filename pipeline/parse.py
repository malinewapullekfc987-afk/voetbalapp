"""Zet ruwe API-antwoorden om naar eenvoudige, gecontroleerde structuren. Verzint niets."""

KNOWN_STATES = {"finished": "gespeeld", "planned": "gepland", "postponed": "uitgesteld"}

def parse_calendar(data):
    """data = antwoord van GetTeamCalendar ('data'-deel). Geeft (matches, warnings)."""
    out, warnings = [], []
    for m in data.get("teamCalendar") or []:
        o = m.get("outcome") or {}
        state = m.get("state")
        status = KNOWN_STATES.get(state)
        hg, ag = o.get("homeTeamGoals"), o.get("awayTeamGoals")
        if status == "gespeeld" and (hg is None or ag is None):
            warnings.append(f"wedstrijd {m.get('id')} is 'finished' zonder score; niet meegeteld")
            status = "onbekend"
        forfeit = None
        if state == "forfeitByOneTeam" and hg is not None and ag is not None:
            status, forfeit = "gespeeld", "one"
        elif state == "forfeitByBothTeams":
            status, forfeit = "gespeeld", "both"
        elif state in ("generalForfeit", "forfeitByOneTeam"):
            status = "forfait_niet_geteld"      # geen score bekend of algemeen niet-opkomen
        if status is None:
            status = "onbekend"
            warnings.append(f"onbekende status '{state}' bij wedstrijd {m.get('id')}")
        s = m.get("series") or {}
        out.append({
            "id": str(m["id"]), "start": m.get("startTime"),
            "series_id": s.get("id"), "series_name": s.get("name"),
            "home": _team(m["homeTeam"]), "away": _team(m["awayTeam"]),
            "status": status, "raw_state": state,
            "home_goals": hg if status == "gespeeld" and forfeit != "both" else None,
            "away_goals": ag if status == "gespeeld" and forfeit != "both" else None,
            "forfeit": forfeit,
            "age_group": m.get("ageGroup"),
            "outcome_raw": o if status in ("onbekend", "forfait_niet_geteld") else None,   # ruwe uitslag bewaren bij forfait e.d.
        })
    return out, warnings

def _team(t):
    return {"id": str(t["id"]), "name": t.get("name"), "club_id": str(t["clubId"]) if t.get("clubId") else None}

def parse_ranking(data):
    """Geeft lijst reeksen: {id, name, official: [rij,...] of None, series_only: bool}."""
    t = (data or {}).get("teamSeriesAndRankings") or {}
    series = {s["serieId"]: {"id": s["serieId"], "name": s["name"], "official": None} for s in t.get("series") or []}
    for r in t.get("rankings") or []:
        for rk in r.get("rankings") or []:
            if rk.get("type") != "generalRanking":
                continue
            rows = [{"team_id": str(x["teamId"]), "name": x["name"], "club_id": str(x["clubId"]),
                     "position": x["position"], "points": x["points"], "played": x["matchesPlayed"],
                     "won": x["matchesWon"], "drawn": x["matchesDrawn"], "lost": x["matchesLost"],
                     "gf": x["goalsFor"], "ga": x["goalsAgainst"], "gd": x["goalDifference"]}
                    for x in rk["teams"]]
            series.setdefault(r["id"], {"id": r["id"], "name": r["name"], "official": None})["official"] = rows
    return list(series.values())
