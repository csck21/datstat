"""Daily snapshots of things ESPN only exposes as 'current': rosters and injuries. (Odds ride along with the scoreboard.)"""
import logging
from datetime import date
from pathlib import Path

from .config import RAW_DIR
from .extract import extract_injuries, extract_roster, fetch_json, read_raw
from .load import PlayerResolver, snapshot_injuries, snapshot_rosters
from .teams import NBA_TEAMS
from .transform import parse_injuries, parse_roster

log = logging.getLogger("pipeline.snapshots")


def _log(con, run_id, step, day, status, rows, detail=""):
    con.execute("INSERT INTO ingest_log (run_id, step, day, status, rows_loaded, detail) VALUES (?, ?, ?, ?, ?, ?)",
                [run_id, step, day, status, rows, detail[:500]])


def snapshot_day(con, day: date, run_id: str, raw_dir=RAW_DIR, fetch=fetch_json, from_raw=False) -> dict:
    """Rosters first (injuries use them to fill in a missing team), then injuries. Each team/step fails independently."""
    resolver = PlayerResolver(con)
    out = {"rosters": 0, "teams_missing": 0, "injuries": 0}
    for team in sorted(NBA_TEAMS):
        try:
            path = (Path(raw_dir) / "rosters" / f"{day:%Y%m%d}" / f"{team}.json") if from_raw \
                else extract_roster(team, day, raw_dir, force=True, fetch=fetch)
            if path is None or not Path(path).exists():
                out["teams_missing"] += 1
                _log(con, run_id, "roster", day, "SKIPPED", 0, team)
                continue
            n = snapshot_rosters(con, day, parse_roster(read_raw(path), team), resolver)
            out["rosters"] += n
            _log(con, run_id, "roster", day, "OK", n, team)
        except Exception as e:
            out["teams_missing"] += 1
            _log(con, run_id, "roster", day, "ERROR", 0, f"{team}: {type(e).__name__}: {e}")
    try:
        path = (Path(raw_dir) / "injuries" / f"{day:%Y%m%d}.json") if from_raw \
            else extract_injuries(day, raw_dir, force=True, fetch=fetch)
        if path is None or not Path(path).exists():
            _log(con, run_id, "injuries", day, "SKIPPED", 0, "no data")
        else:
            out["injuries"] = snapshot_injuries(con, day, parse_injuries(read_raw(path)), resolver)
            _log(con, run_id, "injuries", day, "OK", out["injuries"])
    except Exception as e:
        _log(con, run_id, "injuries", day, "ERROR", 0, f"{type(e).__name__}: {e}")
    return out
