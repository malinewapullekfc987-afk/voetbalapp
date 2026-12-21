"""Poisson-model + Monte Carlo voor verwachte eindstand.

Methode (kort):
- Aanvals-/verdedigingssterkte per ploeg uit gespeelde wedstrijden, met recentheidsgewicht
  en krimp ("shrinkage") naar het competitiegemiddelde bij weinig wedstrijden.
- Verwachte doelpunten: thuis = gem_thuis * aanval_thuis * verdediging_uit * ... (standaard Dixon-Coles-achtig, zonder correlatiecorrectie).
- Resterende wedstrijden worden n keer gesimuleerd; stand per simulatie via compute_standings-regels.
- Scenario's = percentielen van de gesimuleerde eindpunten (P90 / P50 / P10), geen verzonnen opslagen.
"""
import numpy as np
from .standings import Match, SUPPORTED_KEYS, FORFEIT_BOTH_AGAINST

MODEL_VERSION = "poisson-mc-0.1"

def team_strengths(teams, played, shrink=6.0, half_life_matches=10.0):
    """Geeft (avg_home, avg_away, attack, defense, n_games). Recentere wedstrijden wegen zwaarder."""
    played = [m for m in played if not getattr(m, "forfeit", None)]   # forfaitscores zeggen niets over sterkte
    n = len(played)
    avg_home = np.mean([m.home_goals for m in played]) if n else 1.5
    avg_away = np.mean([m.away_goals for m in played]) if n else 1.2
    avg_goals = (avg_home + avg_away) / 2
    atk_num = {t: 0.0 for t in teams}; atk_den = {t: 0.0 for t in teams}
    def_num = {t: 0.0 for t in teams}; def_den = {t: 0.0 for t in teams}
    games = {t: 0 for t in teams}
    for idx, m in enumerate(played):          # played staat in chronologische volgorde
        w = 0.5 ** ((n - 1 - idx) / half_life_matches) if n > 1 else 1.0
        atk_num[m.home] += w * m.home_goals; atk_den[m.home] += w
        atk_num[m.away] += w * m.away_goals; atk_den[m.away] += w
        def_num[m.home] += w * m.away_goals; def_den[m.home] += w
        def_num[m.away] += w * m.home_goals; def_den[m.away] += w
        games[m.home] += 1; games[m.away] += 1
    atk, dfn = {}, {}
    for t in teams:
        atk[t] = (atk_num[t] + shrink * avg_goals * 0.5) / (atk_den[t] + shrink * 0.5) / avg_goals if atk_den[t] + shrink else 1.0
        dfn[t] = (def_num[t] + shrink * avg_goals * 0.5) / (def_den[t] + shrink * 0.5) / avg_goals
    return avg_home, avg_away, atk, dfn, games

def _rank_matrix(points, gf, ga, wins, tiebreak):
    """points, gf, ga, wins: arrays (n_sim, n_teams). Geeft posities (1 = eerste), (n_sim, n_teams)."""
    cols = {"points": points, "wins": wins, "goal_diff": gf - ga, "goals_for": gf}
    n_sim, n_t = points.shape
    key = np.zeros((n_sim, n_t))
    scale = 1.0
    for k in reversed(tiebreak):               # laagste prioriteit eerst opbouwen
        v = cols[k].astype(float)
        v = v - v.min()
        key += v * scale
        scale *= (v.max() + 1)
    # resterende gelijkstanden: kleine willekeurige ruis (eerlijk, niet systematisch)
    key += np.random.random(key.shape) * 0.5
    order = np.argsort(-key, axis=1)
    pos = np.empty_like(order)
    rows = np.arange(n_sim)[:, None]
    pos[rows, order] = np.arange(1, n_t + 1)[None, :]
    return pos

def simulate(teams, matches, n_sim=10000, tiebreak=("points", "wins", "goal_diff", "goals_for"), seed=None, **kw):
    for k in tiebreak:
        if k not in SUPPORTED_KEYS:
            raise NotImplementedError(f"Tiebreak-regel '{k}' is nog niet ondersteund")
    rng = np.random.default_rng(seed)
    if seed is not None:
        np.random.seed(seed)
    played = [m for m in matches if m.played]
    remaining = [m for m in matches if not m.played and m.status in ("gepland", "uitgesteld")]
    idx = {t: i for i, t in enumerate(teams)}
    nt = len(teams)
    base = np.zeros((4, nt))  # points, gf, ga, wins
    for m in played:
        h, a = idx[m.home], idx[m.away]
        if getattr(m, "forfeit", None) == "both":
            base[2, h] += FORFEIT_BOTH_AGAINST; base[2, a] += FORFEIT_BOTH_AGAINST
            continue
        base[1, h] += m.home_goals; base[2, h] += m.away_goals
        base[1, a] += m.away_goals; base[2, a] += m.home_goals
        if m.home_goals > m.away_goals: base[0, h] += 3; base[3, h] += 1
        elif m.home_goals < m.away_goals: base[0, a] += 3; base[3, a] += 1
        else: base[0, h] += 1; base[0, a] += 1
    avg_h, avg_a, atk, dfn, games = team_strengths(teams, played, **kw)
    points = np.tile(base[0], (n_sim, 1)); gf = np.tile(base[1], (n_sim, 1))
    ga = np.tile(base[2], (n_sim, 1)); wins = np.tile(base[3], (n_sim, 1))
    for m in remaining:
        h, a = idx[m.home], idx[m.away]
        lam_h = avg_h * atk[m.home] * dfn[m.away]
        lam_a = avg_a * atk[m.away] * dfn[m.home]
        gh = rng.poisson(lam_h, n_sim); gaw = rng.poisson(lam_a, n_sim)
        gf[:, h] += gh; ga[:, h] += gaw; gf[:, a] += gaw; ga[:, a] += gh
        hw, aw = gh > gaw, gh < gaw
        points[:, h] += 3 * hw + (gh == gaw); points[:, a] += 3 * aw + (gh == gaw)
        wins[:, h] += hw; wins[:, a] += aw
    pos = _rank_matrix(points, gf, ga, wins, tiebreak)
    out = {"model_version": MODEL_VERSION, "n_simulations": n_sim, "teams": {}}
    for t in teams:
        i = idx[t]
        p = np.array([(pos[:, i] == k).mean() for k in range(1, nt + 1)])
        pts = points[:, i]
        med_pos = int(np.median(pos[:, i]))
        within1 = float(np.mean(np.abs(pos[:, i] - med_pos) <= 1))
        remaining_n = sum(1 for m in remaining if t in (m.home, m.away))
        reasons = []
        if games[t] < 8: reasons.append(f"slechts {games[t]} gespeelde wedstrijden als basis")
        if remaining_n > games[t]: reasons.append("meer wedstrijden te gaan dan al gespeeld")
        if within1 < 0.5: reasons.append("eindpositie zeer wisselend over de simulaties")
        level = "laag" if reasons and (games[t] < 8 or within1 < 0.5) else ("hoog" if within1 >= 0.75 and games[t] >= 12 else "gemiddeld")
        out["teams"][t] = {
            "position_probabilities": {str(k + 1): float(p[k]) for k in range(nt)},
            "expected_points": float(pts.mean()),
            "expected_position": float((pos[:, i]).mean()),
            "scenarios_points": {"optimistisch": float(np.percentile(pts, 90)),
                                 "realistisch": float(np.percentile(pts, 50)),
                                 "pessimistisch": float(np.percentile(pts, 10))},
            "prob_top": float(np.mean(pos[:, i] <= med_pos)),
            "confidence_pct": round(within1 * 100, 1),
            "confidence_level": level,
            "confidence_reasons": reasons,
            "matches_played": games[t], "matches_remaining": remaining_n,
        }
    return out
