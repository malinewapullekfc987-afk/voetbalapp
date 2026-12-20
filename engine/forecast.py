"""Wedstrijdkansen en sterkte-export (bovenop engine.model)."""
from .model import team_strengths


def outcome_probs(lam_h, lam_a, kmax=15):
    """Kans op thuiswinst / gelijk / uitwinst (onafhankelijke Poisson)."""
    from math import exp, factorial
    ph = [exp(-lam_h) * lam_h ** k / factorial(k) for k in range(kmax + 1)]
    pa = [exp(-lam_a) * lam_a ** k / factorial(k) for k in range(kmax + 1)]
    home = draw = away = 0.0
    for i, a in enumerate(ph):
        for j, b in enumerate(pa):
            if i > j: home += a * b
            elif i == j: draw += a * b
            else: away += a * b
    tot = home + draw + away
    return home / tot, draw / tot, away / tot

def strengths_export(teams, matches, **kw):
    """Sterktes + verwachte doelpunten per resterende wedstrijd (voor export naar de app)."""
    played = [m for m in matches if m.played]
    avg_h, avg_a, atk, dfn, games = team_strengths(teams, played, **kw)
    return avg_h, avg_a, atk, dfn, games
