"""Upload DATSTAT! data to MotherDuck so the hosted app can read it.

Usage (PowerShell):
    $env:MOTHERDUCK_TOKEN = "<your token>"   # or put it in .env
    python -m scripts.push_to_motherduck

What it uploads into the `datstat` MotherDuck database:
  - player_box_scores   (the table the API reads)
  - current_players, todays_games
  - every table in the local warehouse (data/datstat.duckdb)

Safe to re-run: each table is replaced with the latest local copy.
"""
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
WAREHOUSE = Path(os.environ.get("DATSTAT_DB", ROOT / "data" / "datstat.duckdb"))
TARGET = os.environ.get("DATSTAT_MD_DB", "md:datstat")

# table name -> candidate local files, first one that exists wins
FILES = {
    "player_box_scores": [PROCESSED / "player_box_scores.parquet", PROCESSED / "player_box_scores.csv"],
    "current_players": [PROCESSED / "current_players.csv"],
    "todays_games": [PROCESSED / "todays_games.csv"],
}


def reader(path: Path) -> str:
    p = str(path).replace("\\", "/").replace("'", "''")
    return f"read_parquet('{p}')" if path.suffix == ".parquet" else f"read_csv_auto('{p}')"


def main() -> int:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    if TARGET.startswith("md:"):
        if not os.environ.get("MOTHERDUCK_TOKEN"):
            print("MOTHERDUCK_TOKEN is not set. Add it to .env or your environment first.")
            return 1
        con = duckdb.connect("md:")
        db = TARGET[3:] or "datstat"
        con.execute(f"CREATE DATABASE IF NOT EXISTS {db}")
        con.execute(f"USE {db}")
    else:  # local file target, handy for testing
        con = duckdb.connect(TARGET)

    for table, candidates in FILES.items():
        src = next((c for c in candidates if c.exists()), None)
        if src is None:
            print(f"skip {table}: no local file found")
            continue
        con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM {reader(src)}")
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"uploaded {table:<20} {n:>8} rows  (from {src.name})")

    if WAREHOUSE.exists():
        w = str(WAREHOUSE).replace("\\", "/").replace("'", "''")
        con.execute(f"ATTACH '{w}' AS local_wh (READ_ONLY)")
        tables = [r[0] for r in con.execute(
            "SELECT table_name FROM duckdb_tables() WHERE database_name = 'local_wh'").fetchall()]
        for t in tables:
            con.execute(f"CREATE OR REPLACE TABLE {t} AS SELECT * FROM local_wh.main.{t}")
            n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            print(f"uploaded {t:<20} {n:>8} rows  (from warehouse)")
        con.execute("DETACH local_wh")
    else:
        print(f"skip warehouse: {WAREHOUSE.name} not found")

    con.close()
    print(f"Done. Data is in {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
