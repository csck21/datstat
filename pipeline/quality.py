"""
Data quality checks, mapped to the four things that matter for a data product:
  timeliness   -> freshness
  completeness -> null rates on core columns, row counts
  accuracy     -> reconciliation of summed player points against the official final score; value ranges
  validity     -> referential integrity (no orphan rows)
Every run is persisted to dq_results so quality can be tracked over time. Errors fail the run; warnings don't.
"""
from dataclasses import dataclass
from datetime import date


@dataclass
class CheckResult:
    name: str
    table: str
    status: str          # PASS | WARN | FAIL
    observed: float | None
    threshold: float | None
    detail: str = ""
    severity: str = "error"


def _status(ok: bool, severity: str) -> str:
    return "PASS" if ok else ("FAIL" if severity == "error" else "WARN")


def _scalar(con, sql, params=None):
    return con.execute(sql, params or []).fetchone()[0]


def run_checks(con, as_of: date | None = None, max_age_days: int = 3, null_threshold: float = 0.01) -> list[CheckResult]:
    as_of = as_of or date.today()
    out: list[CheckResult] = []

    # ---- completeness: is there data at all?
    n_games, n_rows = _scalar(con, "SELECT COUNT(*) FROM fact_game"), _scalar(con, "SELECT COUNT(*) FROM fact_player_game")
    out.append(CheckResult("row_counts", "fact_*", _status(n_games > 0 and n_rows > 0, "error"), float(n_rows), 1.0,
                           f"{n_games} games, {n_rows} player rows"))

    # ---- timeliness
    last = _scalar(con, "SELECT MAX(game_date) FROM fact_game WHERE state = 'post'")
    if last is None:
        out.append(CheckResult("freshness", "fact_game", "WARN", None, float(max_age_days), "no completed games loaded", "warn"))
    else:
        age = (as_of - last).days
        out.append(CheckResult("freshness", "fact_game", _status(age <= max_age_days, "warn"), float(age), float(max_age_days),
                               f"latest completed game {last} ({age} days old; offseason is expected to warn)", "warn"))

    # ---- completeness: null rates on core columns
    if n_rows:
        for col in ("team", "minutes", "pts", "reb", "ast"):
            rate = _scalar(con, f"SELECT COUNT(*) FILTER (WHERE {col} IS NULL) * 1.0 / COUNT(*) FROM fact_player_game")
            out.append(CheckResult(f"null_rate_{col}", "fact_player_game", _status(rate <= null_threshold, "error"),
                                   float(rate), null_threshold, f"{rate:.2%} null"))

    # ---- validity: referential integrity
    ri = {
        "orphan_player_game_to_game": ("fact_player_game", "SELECT COUNT(*) FROM fact_player_game f WHERE NOT EXISTS (SELECT 1 FROM fact_game g WHERE g.game_id = f.game_id)"),
        "orphan_player_game_to_player": ("fact_player_game", "SELECT COUNT(*) FROM fact_player_game f WHERE NOT EXISTS (SELECT 1 FROM dim_player p WHERE p.player_key = f.player_key)"),
        "orphan_player_game_to_team": ("fact_player_game", "SELECT COUNT(*) FROM fact_player_game f WHERE NOT EXISTS (SELECT 1 FROM dim_team t WHERE t.team_abbr = f.team)"),
        "orphan_game_to_team": ("fact_game", "SELECT COUNT(*) FROM fact_game g WHERE NOT EXISTS (SELECT 1 FROM dim_team t WHERE t.team_abbr = g.team_a) OR NOT EXISTS (SELECT 1 FROM dim_team t WHERE t.team_abbr = g.team_b)"),
    }
    for name, (table, sql) in ri.items():
        n = _scalar(con, sql)
        out.append(CheckResult(name, table, _status(n == 0, "error"), float(n), 0.0, f"{n} orphan rows"))

    # ---- accuracy: value ranges
    bad = _scalar(con, """SELECT COUNT(*) FROM fact_player_game
                          WHERE minutes < 0 OR minutes > 70 OR pts < 0 OR pts > 100
                             OR fgm > fga OR fg3m > fg3a OR ftm > fta OR fg3m > fgm""")
    out.append(CheckResult("value_ranges", "fact_player_game", _status(bad == 0, "error"), float(bad), 0.0,
                           f"{bad} rows with impossible values (minutes, points, made > attempted)"))

    # ---- accuracy: player points must add up to the official final score
    mismatch = _scalar(con, """
        WITH s AS (SELECT game_id, team, SUM(pts) AS pts FROM fact_player_game WHERE source = 'espn' GROUP BY 1, 2)
        SELECT COUNT(*) FROM s JOIN fact_game g USING (game_id)
        WHERE g.source = 'espn' AND g.state = 'post'
          AND s.pts <> CASE WHEN s.team = g.team_a THEN g.score_a ELSE g.score_b END""")
    checked = _scalar(con, """
        SELECT COUNT(*) FROM (SELECT DISTINCT game_id, team FROM fact_player_game WHERE source = 'espn') s
        JOIN fact_game g USING (game_id) WHERE g.source = 'espn' AND g.state = 'post'""")
    out.append(CheckResult("score_reconciliation", "fact_player_game", _status(mismatch == 0, "error"), float(mismatch), 0.0,
                           f"{mismatch} of {checked} team-games where summed player points != official final score"))

    # ---- accuracy: the CSV against ESPN's official scores (the whole point of having a second source)
    comp = con.execute("""
        SELECT COUNT(*) AS n,
               COUNT(*) FILTER (WHERE ABS(c.pts - CASE WHEN c.team = g.team_a THEN g.score_a ELSE g.score_b END) > 0) AS off
        FROM stg_csv_team_game c JOIN fact_game g USING (game_id)
        WHERE g.source = 'espn' AND g.state = 'post'""").fetchone()
    if comp[0]:
        rate = comp[1] / comp[0]
        out.append(CheckResult("csv_vs_espn_scores", "stg_csv_team_game", _status(rate <= 0.02, "warn"), float(rate), 0.02,
                               f"{comp[1]} of {comp[0]} team-games where CSV points differ from ESPN's official score", "warn"))

    # ---- snapshots: coverage and sanity
    last_roster = _scalar(con, "SELECT MAX(snapshot_date) FROM fact_roster_snapshot")
    if last_roster is not None:
        teams = _scalar(con, "SELECT COUNT(DISTINCT team) FROM fact_roster_snapshot WHERE snapshot_date = ?", [last_roster])
        out.append(CheckResult("roster_snapshot_coverage", "fact_roster_snapshot", _status(teams == 30, "warn"), float(teams), 30.0,
                               f"{teams}/30 teams in the {last_roster} snapshot", "warn"))
        age = (as_of - last_roster).days
        out.append(CheckResult("roster_snapshot_freshness", "fact_roster_snapshot", _status(age <= max_age_days, "warn"), float(age),
                               float(max_age_days), f"latest roster snapshot {last_roster} ({age} days old)", "warn"))
    bad_inj = _scalar(con, "SELECT COUNT(*) FROM fact_injury_snapshot WHERE availability NOT IN ('Active', 'Questionable', 'Injured')")
    n_inj = _scalar(con, "SELECT COUNT(*) FROM fact_injury_snapshot")
    if n_inj:
        out.append(CheckResult("injury_availability_values", "fact_injury_snapshot", _status(bad_inj == 0, "error"), float(bad_inj), 0.0,
                               f"{bad_inj} rows with an unknown availability class"))
    n_odds = _scalar(con, "SELECT COUNT(*) FROM fact_game_odds_snapshot")
    if n_odds:
        bad_odds = _scalar(con, """SELECT COUNT(*) FROM fact_game_odds_snapshot
                                   WHERE ABS(home_spread) > 30 OR total < 150 OR total > 300""")
        out.append(CheckResult("odds_value_ranges", "fact_game_odds_snapshot", _status(bad_odds == 0, "warn"), float(bad_odds), 0.0,
                               f"{bad_odds} of {n_odds} odds rows outside plausible ranges (|spread|<=30, total 150-300)", "warn"))
    return out


def persist(con, run_id: str, results: list[CheckResult]) -> None:
    con.executemany(
        "INSERT INTO dq_results (run_id, check_name, table_name, severity, status, observed, threshold, detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [(run_id, r.name, r.table, r.severity, r.status, r.observed, r.threshold, r.detail) for r in results],
    )


def has_failures(results: list[CheckResult]) -> bool:
    return any(r.status == "FAIL" for r in results)


def format_report(results: list[CheckResult]) -> str:
    icon = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL"}
    lines = [f"{icon[r.status]}  {r.name:<32} {r.detail}" for r in results]
    fails = sum(r.status == "FAIL" for r in results)
    warns = sum(r.status == "WARN" for r in results)
    lines.append(f"\n{len(results)} checks: {len(results) - fails - warns} passed, {warns} warnings, {fails} failed")
    return "\n".join(lines)
