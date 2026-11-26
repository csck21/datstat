"""One command to bring DATSTAT! up to date:

  1. pull ESPN box scores into the warehouse (from the last loaded day, or --start)
  2. rebuild the predictor table (Kaggle history + this season's ESPN games)
  3. upload everything to MotherDuck (skipped with --no-push)

    python -m scripts.refresh                     # catch up since the last run
    python -m scripts.refresh --start 2026-10-20  # first time: load the whole season
"""
import argparse
import sys
from datetime import date, timedelta

import duckdb

from pipeline.config import DB_PATH
from pipeline.cli import main as pipeline_main
from scripts import push_to_motherduck, rebuild_predictor_table


def last_loaded_day():
    if not DB_PATH.exists():
        return None
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        d = con.execute("SELECT max(game_date) FROM fact_game WHERE source = 'espn' AND state = 'post'").fetchone()[0]
    finally:
        con.close()
    return d


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", help="first day to pull from ESPN, YYYY-MM-DD")
    p.add_argument("--no-push", action="store_true", help="don't upload to MotherDuck")
    args = p.parse_args()

    if args.start:
        start = date.fromisoformat(args.start)
    else:
        last = last_loaded_day()
        if last is None:
            print("Nothing loaded from ESPN yet. Run once with --start, e.g. --start 2026-10-20")
            return 1
        start = last - timedelta(days=1)          # re-pull the last day in case scores were still updating

    print(f"1/3  Pulling ESPN box scores {start} -> {date.today()} ...")
    pipeline_main(["ingest", "--start", start.isoformat(), "--end", date.today().isoformat()])

    print("2/3  Rebuilding the predictor table ...")
    if rebuild_predictor_table.main() != 0:
        return 1

    if args.no_push:
        print("3/3  Skipped MotherDuck upload (--no-push)")
        return 0
    print("3/3  Uploading to MotherDuck ...")
    return push_to_motherduck.main()


if __name__ == "__main__":
    sys.exit(main())
