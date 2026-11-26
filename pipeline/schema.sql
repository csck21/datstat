-- DATSTAT warehouse schema (DuckDB).
--
-- Design notes
--  * Natural game key: game_id = YYYYMMDD_<teamA>_<teamB> with the two teams in alphabetical order, so ESPN rows and
--    CSV-backfilled rows for the same game land on the same key regardless of which side is "home".
--  * Players come from different sources with different ids, so identity is modeled with a bridge table
--    (player_xref) instead of nullable id columns on dim_player.
--  * Foreign keys are NOT declared in DDL (DuckDB restricts updates/deletes on FK-linked tables). Referential
--    integrity is enforced by the quality checks in pipeline/quality.py and run after every load.
--  * No secondary indexes: DuckDB is columnar and this data is small. Add one only when a query pattern needs it.

CREATE TABLE IF NOT EXISTS dim_team (
    team_abbr  VARCHAR PRIMARY KEY,
    city       VARCHAR NOT NULL,
    nickname   VARCHAR NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS player_key_seq START 1;

CREATE TABLE IF NOT EXISTS dim_player (
    player_key  BIGINT PRIMARY KEY DEFAULT nextval('player_key_seq'),
    full_name   VARCHAR NOT NULL,
    name_key    VARCHAR NOT NULL            -- normalized name used for cross-source matching
);

CREATE TABLE IF NOT EXISTS player_xref (
    source      VARCHAR NOT NULL,           -- 'nba_person_id' | 'espn'
    source_id   VARCHAR NOT NULL,
    player_key  BIGINT  NOT NULL,
    PRIMARY KEY (source, source_id)
);

CREATE TABLE IF NOT EXISTS fact_game (
    game_id        VARCHAR PRIMARY KEY,
    game_date      DATE    NOT NULL,
    team_a         VARCHAR NOT NULL,        -- alphabetically first team
    team_b         VARCHAR NOT NULL,
    home_team      VARCHAR,                 -- NULL when the source does not say
    score_a        INTEGER,                 -- score of team_a (NULL before tip-off)
    score_b        INTEGER,
    state          VARCHAR NOT NULL,        -- pre | in | post
    espn_event_id  VARCHAR,
    source         VARCHAR NOT NULL,        -- 'espn' (official) | 'csv_derived' (summed from player rows)
    loaded_at      TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS fact_player_game (
    game_id     VARCHAR NOT NULL,
    player_key  BIGINT  NOT NULL,
    team        VARCHAR NOT NULL,
    opponent    VARCHAR,
    minutes     DOUBLE,
    pts INTEGER, reb INTEGER, ast INTEGER, stl INTEGER, blk INTEGER, tov INTEGER,
    fgm INTEGER, fga INTEGER, fg3m INTEGER, fg3a INTEGER, ftm INTEGER, fta INTEGER,
    plus_minus  INTEGER,
    starter     BOOLEAN,
    dnp         BOOLEAN,
    source      VARCHAR NOT NULL,           -- 'espn' | 'csv'
    loaded_at   TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (game_id, player_key)
);

-- Operational tables
CREATE TABLE IF NOT EXISTS ingest_log (
    run_id     VARCHAR,
    step       VARCHAR,
    day        DATE,
    status     VARCHAR,
    rows_loaded INTEGER,
    detail     VARCHAR,
    logged_at  TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS dq_results (
    run_id     VARCHAR,
    check_name VARCHAR,
    table_name VARCHAR,
    severity   VARCHAR,
    status     VARCHAR,                     -- PASS | WARN | FAIL
    observed   DOUBLE,
    threshold  DOUBLE,
    detail     VARCHAR,
    checked_at TIMESTAMP DEFAULT current_timestamp
);

-- ---------------------------------------------------------------------------------------------
-- Daily snapshots. ESPN only exposes the CURRENT roster / injury list / odds, so history exists
-- only because we save it every day. Grain is noted per table.
-- ---------------------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS fact_roster_snapshot (      -- grain: team x player x day
    snapshot_date DATE    NOT NULL,
    team          VARCHAR NOT NULL,
    player_key    BIGINT  NOT NULL,
    espn_id       VARCHAR,
    position      VARCHAR,
    jersey        VARCHAR,
    PRIMARY KEY (snapshot_date, team, player_key)
);

CREATE TABLE IF NOT EXISTS fact_injury_snapshot (      -- grain: player x day (latest report that day)
    snapshot_date DATE   NOT NULL,
    player_key    BIGINT NOT NULL,
    team          VARCHAR,
    status        VARCHAR,                             -- ESPN's own text, e.g. 'Day-To-Day'
    availability  VARCHAR NOT NULL,                    -- our classification: Active | Questionable | Injured
    detail        VARCHAR,
    PRIMARY KEY (snapshot_date, player_key)
);

CREATE TABLE IF NOT EXISTS fact_game_odds_snapshot (   -- grain: game x moment the odds CHANGED
    snapshot_ts  TIMESTAMP NOT NULL,                   -- when we fetched it (UTC)
    game_id      VARCHAR   NOT NULL,
    provider     VARCHAR,
    details      VARCHAR,                              -- ESPN's text, e.g. 'NY -3.5'
    home_spread  DOUBLE,                               -- negative = home favored
    total        DOUBLE,
    home_ml      INTEGER,
    away_ml      INTEGER,
    PRIMARY KEY (game_id, snapshot_ts)
);

-- Per-team points summed from the CSV, kept so the CSV can be audited against ESPN's official scores
-- even after the official row replaces the CSV-derived game.
CREATE TABLE IF NOT EXISTS stg_csv_team_game (
    game_id VARCHAR NOT NULL,
    team    VARCHAR NOT NULL,
    pts     INTEGER,
    PRIMARY KEY (game_id, team)
);
