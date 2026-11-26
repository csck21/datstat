from pathlib import Path

import duckdb

from .config import DB_PATH
from .teams import TEAM_NAMES

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(path=DB_PATH) -> duckdb.DuckDBPyConnection:
    """Open (and initialise) the warehouse. Use ':memory:' in tests."""
    if str(path) != ":memory:" and not str(path).startswith("md:"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    init_schema(con)
    return con


def init_schema(con) -> None:
    con.execute(SCHEMA_PATH.read_text())
    con.executemany(
        "INSERT OR REPLACE INTO dim_team (team_abbr, city, nickname) VALUES (?, ?, ?)",
        [(abbr, city, nick) for abbr, (city, nick) in TEAM_NAMES.items()],
    )
