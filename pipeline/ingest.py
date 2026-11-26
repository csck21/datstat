"""Orchestrates one ingestion run: extract -> parse -> load, with per-day logging that never aborts the whole run."""
import logging
import uuid
from datetime import date, timedelta
from pathlib import Path

from .config import RAW_DIR
from .extract import extract_scoreboard, extract_summary, fetch_json, polite, read_envelope, read_raw
from .load import PlayerResolver, load_espn_player_rows, snapshot_odds, upsert_games
from .transform import parse_odds, parse_scoreboard, parse_summary, parse_ts

log = logging.getLogger("pipeline.ingest")


def new_run_id() -> str:
    return uuid.uuid4().hex[:8]


def _log(con, run_id, step, day, status, rows, detail=""):
    con.execute("INSERT INTO ingest_log (run_id, step, day, status, rows_loaded, detail) VALUES (?, ?, ?, ?, ?, ?)",
                [run_id, step, day, status, rows, detail[:500]])


def ingest_day(con, day: date, resolver: PlayerResolver, run_id: str, raw_dir=RAW_DIR,
               force=False, from_raw=False, fetch=fetch_json) -> dict:
    stats = {"games": 0, "player_rows": 0, "box_scores_missing": 0, "odds_changes": 0}
    if from_raw:
        sb_path = Path(raw_dir) / "scoreboard" / f"{day:%Y%m%d}.json"
        sb_path = sb_path if sb_path.exists() else None
    else:
        sb_path = extract_scoreboard(day, raw_dir, force=force, fetch=fetch)
    if sb_path is None:
        _log(con, run_id, "scoreboard", day, "SKIPPED", 0, "no raw file / fetch failed")
        return stats

    env = read_envelope(sb_path)
    games = parse_scoreboard(env["payload"], day)
    stats["games"] = upsert_games(con, games)
    _log(con, run_id, "scoreboard", day, "OK", stats["games"])
    try:                                              # odds: stamped with the time the file was FETCHED, so replays are stable
        n = snapshot_odds(con, parse_odds(env["payload"], day, parse_ts(env["fetched_at"])))
        stats["odds_changes"] = n
        _log(con, run_id, "odds", day, "OK", n)
    except Exception as e:
        _log(con, run_id, "odds", day, "ERROR", 0, f"{type(e).__name__}: {e}")

    for g in games:
        if g["state"] != "post":
            continue                                  # no box score until the game is final
        eid = g["espn_event_id"]
        if from_raw:
            p = Path(raw_dir) / "summary" / f"{eid}.json"
            p = p if p.exists() else None
        else:
            p = extract_summary(eid, raw_dir, force=force, fetch=fetch)
        if p is None:
            stats["box_scores_missing"] += 1
            _log(con, run_id, "box_score", day, "SKIPPED", 0, f"event {eid}")
            continue
        game_id, rows = parse_summary(read_raw(p), day)
        if game_id != g["game_id"]:
            _log(con, run_id, "box_score", day, "MISMATCH", 0, f"{game_id} != {g['game_id']}")
            continue
        n = load_espn_player_rows(con, rows, resolver)
        stats["player_rows"] += n
        _log(con, run_id, "box_score", day, "OK", n, f"event {eid}")
    return stats


def ingest_range(con, start: date, end: date, raw_dir=RAW_DIR, force_recent_days=1, from_raw=False,
                 fetch=fetch_json, run_id=None, today: date | None = None, sleep: float = 0.0, force_all: bool = False) -> dict:
    run_id = run_id or new_run_id()
    today = today or date.today()
    resolver = PlayerResolver(con)
    fetch = polite(fetch, sleep)
    total = {"run_id": run_id, "days": 0, "games": 0, "player_rows": 0, "box_scores_missing": 0, "odds_changes": 0}
    day = start
    while day <= end:
        recent = force_all or day >= today - timedelta(days=force_recent_days)   # today/yesterday can still change -> refetch
        try:
            s = ingest_day(con, day, resolver, run_id, raw_dir, force=recent, from_raw=from_raw, fetch=fetch)
            for k in ("games", "player_rows", "box_scores_missing", "odds_changes"):
                total[k] += s[k]
        except Exception as e:                        # one bad day must not kill the run
            log.exception("ingest failed for %s", day)
            _log(con, run_id, "day", day, "ERROR", 0, f"{type(e).__name__}: {e}")
        total["days"] += 1
        day += timedelta(days=1)
    return total
