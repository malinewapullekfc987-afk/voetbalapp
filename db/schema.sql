-- Voetbalapp database (SQLite). Alleen echte gegevens; elke rij heeft een bron.
CREATE TABLE IF NOT EXISTS clubs (
  id INTEGER PRIMARY KEY,
  vv_club_id INTEGER UNIQUE,          -- id op voetbalvlaanderen.be
  name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS competitions (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  season TEXT NOT NULL,               -- bv. 2026-2027
  age_category TEXT,                  -- bv. U17
  tiebreak_rules TEXT NOT NULL DEFAULT 'points,wins,goal_diff,goals_for',
  rules_verified INTEGER NOT NULL DEFAULT 0  -- 1 = regels gecontroleerd in officieel reglement
);
CREATE TABLE IF NOT EXISTS teams (
  id INTEGER PRIMARY KEY,
  vv_team_id INTEGER,
  club_id INTEGER REFERENCES clubs(id),
  competition_id INTEGER REFERENCES competitions(id),
  name TEXT NOT NULL,
  UNIQUE (vv_team_id, competition_id)
);
CREATE TABLE IF NOT EXISTS matches (
  id INTEGER PRIMARY KEY,
  competition_id INTEGER NOT NULL REFERENCES competitions(id),
  home_team_id INTEGER NOT NULL REFERENCES teams(id),
  away_team_id INTEGER NOT NULL REFERENCES teams(id),
  match_date TEXT,                    -- ISO 8601
  status TEXT NOT NULL CHECK (status IN ('gepland','gespeeld','uitgesteld','afgelast')),
  home_goals INTEGER, away_goals INTEGER,
  corrected INTEGER NOT NULL DEFAULT 0,  -- 1 = officiële uitslag werd gecorrigeerd
  source TEXT NOT NULL,
  is_official INTEGER NOT NULL,
  fetched_at TEXT NOT NULL,
  CHECK (status <> 'gespeeld' OR (home_goals IS NOT NULL AND away_goals IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS predictions (    -- bevroren: nooit UPDATE'n
  id INTEGER PRIMARY KEY,
  team_id INTEGER NOT NULL REFERENCES teams(id),
  created_at TEXT NOT NULL,
  model_version TEXT NOT NULL,
  n_simulations INTEGER NOT NULL,
  payload_json TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS predictions_no_update BEFORE UPDATE ON predictions
BEGIN SELECT RAISE(ABORT, 'voorspellingen zijn onveranderlijk'); END;
