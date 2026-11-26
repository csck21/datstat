"""Move the local warehouse between DuckDB versions without losing data.

MotherDuck only supports certain DuckDB versions, and a .duckdb file written by a
newer DuckDB can't be opened by an older one. So:

  1. On the NEWER DuckDB (before downgrading):
       python -m scripts.export_warehouse
     -> writes every table to data/warehouse_export/ as Parquet

  2. Install the MotherDuck-supported version:
       python -m pip install -r requirements.txt

  3. On the OLDER DuckDB:
       python -m scripts.export_warehouse --rebuild
     -> renames the old file to datstat_backup_<version>.duckdb and rebuilds
        data/datstat.duckdb from the export
"""
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "datstat.duckdb"
EXPORT_DIR = ROOT / "data" / "warehouse_export"


def q(p: Path) -> str:
    return str(p).replace("\\", "/").replace("'", "''")


def export() -> int:
    if not DB.exists():
        print(f"No warehouse at {DB}")
        return 1
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    con.execute(f"EXPORT DATABASE '{q(EXPORT_DIR)}' (FORMAT parquet)")
    con.close()
    print(f"Exported warehouse (DuckDB {duckdb.__version__}) to {EXPORT_DIR}")
    return 0


def rebuild() -> int:
    if not (EXPORT_DIR / "schema.sql").exists():
        print("No export found. Run `python -m scripts.export_warehouse` on the newer DuckDB first.")
        return 1
    if DB.exists():
        try:
            duckdb.connect(str(DB), read_only=True).close()
            print(f"{DB.name} already opens with DuckDB {duckdb.__version__}; nothing to rebuild.")
            return 0
        except Exception:
            backup = DB.with_name("datstat_backup_newer_duckdb.duckdb")
            DB.rename(backup)
            print(f"Old warehouse kept as {backup.name}")
    con = duckdb.connect(str(DB))
    con.execute(f"IMPORT DATABASE '{q(EXPORT_DIR)}'")
    tables = con.execute("SELECT table_name FROM duckdb_tables() ORDER BY 1").fetchall()
    con.close()
    print(f"Rebuilt {DB.name} with DuckDB {duckdb.__version__}: {len(tables)} tables")
    return 0


if __name__ == "__main__":
    sys.exit(rebuild() if "--rebuild" in sys.argv else export())
