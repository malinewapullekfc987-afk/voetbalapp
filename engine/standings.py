"""Competitiestand berekenen uit gespeelde wedstrijden, met instelbare tiebreak-regels."""
from dataclasses import dataclass

SUPPORTED_KEYS = ("points", "wins", "goal_diff", "goals_for")

@dataclass
class Match:
    home: str
    away: str
    home_goals: int | None = None
    away_goals: int | None = None
    status: str = "gespeeld"   # alleen 'gespeeld' telt mee

    @property
    def played(self):
        return self.status == "gespeeld" and self.home_goals is not None and self.away_goals is not None

def compute_standings(teams, matches, tiebreak=("points", "wins", "goal_diff", "goals_for")):
    for k in tiebreak:
        if k not in SUPPORTED_KEYS:
            raise NotImplementedError(f"Tiebreak-regel '{k}' is nog niet ondersteund")
    t = {n: dict(team=n, played=0, wins=0, draws=0, losses=0, goals_for=0, goals_against=0, points=0) for n in teams}
    for m in matches:
        if not m.played:
            continue
        h, a = t[m.home], t[m.away]
        for x, gf, ga in ((h, m.home_goals, m.away_goals), (a, m.away_goals, m.home_goals)):
            x["played"] += 1; x["goals_for"] += gf; x["goals_against"] += ga
        if m.home_goals > m.away_goals:
            h["wins"] += 1; h["points"] += 3; a["losses"] += 1
        elif m.home_goals < m.away_goals:
            a["wins"] += 1; a["points"] += 3; h["losses"] += 1
        else:
            h["draws"] += 1; a["draws"] += 1; h["points"] += 1; a["points"] += 1
    rows = list(t.values())
    for r in rows:
        r["goal_diff"] = r["goals_for"] - r["goals_against"]
    rows.sort(key=lambda r: tuple(-r[k] for k in tiebreak) + (r["team"],))
    for i, r in enumerate(rows, 1):
        r["position"] = i
    return rows
