# Data dictionary

## dim_team
| Column | Type | Description |
|---|---|---|
| team_abbr | VARCHAR (PK) | NBA-style abbreviation (GSW, NYK, NOP, SAS, UTA, WAS, ...) |
| city, nickname | VARCHAR | e.g. `Los Angeles`, `Lakers` |

## dim_player
| Column | Type | Description |
|---|---|---|
| player_key | BIGINT (PK) | Internal surrogate key |
| full_name | VARCHAR | Name as first seen |
| name_key | VARCHAR | Normalized name (ASCII, lowercase, no suffix) used to match players across sources |

## player_xref
Maps source-specific ids to `player_key`. One player can have several rows.
| Column | Description |
|---|---|
| source (PK) | `nba_person_id` or `espn` |
| source_id (PK) | The id in that source |
| player_key | Internal player |

## fact_game
One row per game. Grain: game.
| Column | Type | Description |
|---|---|---|
| game_id | VARCHAR (PK) | `YYYYMMDD_<teamA>_<teamB>`, teams alphabetical |
| game_date | DATE | Eastern-time date of the game |
| team_a, team_b | VARCHAR | The two teams; `team_a` sorts first |
| home_team | VARCHAR | Home team, NULL if the source does not say |
| score_a, score_b | INTEGER | Final or current score of team_a / team_b; NULL before tip-off |
| state | VARCHAR | `pre`, `in`, or `post` |
| espn_event_id | VARCHAR | ESPN's id, when sourced from ESPN |
| source | VARCHAR | `espn` (official) or `csv_derived` (sum of player points) |

## fact_player_game
One row per player per game, including DNPs from ESPN. Grain: player-game.
| Column | Type | Description |
|---|---|---|
| game_id, player_key | PK | |
| team, opponent | VARCHAR | Abbreviations |
| minutes | DOUBLE | Minutes played |
| pts, reb, ast, stl, blk, tov | INTEGER | Counting stats |
| fgm, fga, fg3m, fg3a, ftm, fta | INTEGER | Made / attempted |
| plus_minus | INTEGER | NULL if unknown |
| starter, dnp | BOOLEAN | NULL for CSV rows (not recorded) |
| source | VARCHAR | `espn` or `csv` |

## fact_roster_snapshot
Grain: team x player x day. Current roster as ESPN reported it that day. PK (snapshot_date, team, player_key).

## fact_injury_snapshot
Grain: player x day. `status` is ESPN's own text; `availability` is our class (Active / Questionable / Injured). PK (snapshot_date, player_key).

## fact_game_odds_snapshot
Grain: game x moment the odds changed. `home_spread` is negative when the home team is favored. Rows are inserted only when
spread, total or moneylines differ from the latest row for that game, so it reads as line movement. PK (game_id, snapshot_ts).

## stg_csv_team_game
CSV-derived team points per game, kept so the CSV can be checked against ESPN's official score after ESPN replaces the row.

## Operational
- **ingest_log**: one row per scoreboard / box-score step per run, with status and row counts
- **dq_results**: every quality check from every run, with observed value, threshold, and status
