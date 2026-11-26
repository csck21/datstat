import argparse
import logging
import sys
from datetime import date, datetime, timedelta

from . import quality
from .config import DB_PATH, RAW_DIR
from .db import connect
from .extract import ESPN_SLUG, extract_injuries, extract_roster, extract_scoreboard, extract_summary, read_raw  # noqa: F401
from .ingest import ingest_range, new_run_id
from .snapshots import snapshot_day
from .load import backfill_csv


def _d(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m pipeline", description="DATSTAT data pipeline")
    p.add_argument("--db", default=str(DB_PATH))
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create the schema")
    b = sub.add_parser("backfill-csv", help="load historical box scores from a CSV")
    b.add_argument("--csv", required=True)
    i = sub.add_parser("ingest", help="pull ESPN scoreboards + box scores for a date range")
    i.add_argument("--start", type=_d, required=True)
    i.add_argument("--end", type=_d, default=date.today())
    i.add_argument("--from-raw", action="store_true", help="replay saved raw files, no network")
    i.add_argument("--sleep", type=float, default=0.4, help="seconds between ESPN requests (be polite)")
    i.add_argument("--force", action="store_true", help="re-download days even if a raw file exists (default: resume)")
    sub.add_parser("snapshot", help="snapshot today's rosters + injuries")
    sub.add_parser("probe", help="fetch ONE of each ESPN endpoint, save raw, and print what the parsers understood")
    c = sub.add_parser("check", help="run data quality checks")
    c.add_argument("--max-age-days", type=int, default=3)
    sub.add_parser("daily", help="ingest yesterday + today, then run quality checks (what a scheduler would run)")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    con = connect(args.db)

    if args.cmd == "init":
        print(f"schema ready at {args.db}")
        return 0
    if args.cmd == "backfill-csv":
        print(backfill_csv(con, args.csv))
        return _check(con, 3)
    if args.cmd == "ingest":
        print(ingest_range(con, args.start, args.end, RAW_DIR, from_raw=args.from_raw, sleep=args.sleep, force_all=args.force))
        return _check(con, 3)
    if args.cmd == "snapshot":
        print(snapshot_day(con, date.today(), new_run_id(), RAW_DIR))
        return 0
    if args.cmd == "probe":
        return probe()
    if args.cmd == "check":
        return _check(con, args.max_age_days)
    if args.cmd == "daily":
        today = date.today()
        rid = new_run_id()
        print(ingest_range(con, today - timedelta(days=1), today, RAW_DIR, run_id=rid, sleep=0.4))
        print(snapshot_day(con, today, rid, RAW_DIR))
        return _check(con, 3)
    return 2


def probe() -> int:
    """Run this first on a machine that can reach ESPN. It tells you whether the parsers match ESPN's real response shapes."""
    from . import transform as t
    from .extract import fetch_json
    from .config import ESPN_BASE
    today, bad = date.today(), 0

    def report(name, fn):
        nonlocal bad
        try:
            res = fn()
            print(f"[{'OK' if res else 'EMPTY'}] {name}: {res if isinstance(res, int) else ''}")
            bad += 0 if res else 1
        except Exception as e:
            bad += 1
            print(f"[FAIL] {name}: {type(e).__name__}: {e}")

    day = today
    sb = extract_scoreboard(day, RAW_DIR, force=True)
    report("scoreboard -> games", lambda: len(t.parse_scoreboard(read_raw(sb), day)) if sb else 0)
    report("scoreboard -> odds", lambda: len(t.parse_odds(read_raw(sb), day, datetime.utcnow())) if sb else 0)
    games = t.parse_scoreboard(read_raw(sb), day) if sb else []
    done = next((g for g in games if g["state"] == "post"), None)
    if done:
        sm = extract_summary(done["espn_event_id"], RAW_DIR, force=True)
        report("summary -> player rows", lambda: len(t.parse_summary(read_raw(sm), day)[1]) if sm else 0)
    else:
        print("[SKIP] summary: no finished game on today's scoreboard; re-run with a game day")
    ro = extract_roster("NYK", today, RAW_DIR, force=True)
    report("roster NYK -> players", lambda: len(t.parse_roster(read_raw(ro), "NYK")) if ro else 0)
    inj = extract_injuries(today, RAW_DIR, force=True)
    report("injuries -> rows", lambda: len(t.parse_injuries(read_raw(inj))) if inj else 0)
    print(f"raw files saved under {RAW_DIR}. Anything EMPTY/FAIL: open that raw file and send it to me so the parser can be fixed.")
    return 1 if bad else 0


def _check(con, max_age) -> int:
    results = quality.run_checks(con, max_age_days=max_age)
    quality.persist(con, new_run_id(), results)
    print(quality.format_report(results))
    return 1 if quality.has_failures(results) else 0


if __name__ == "__main__":
    sys.exit(main())
