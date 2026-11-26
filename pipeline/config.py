import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("DATSTAT_DB", ROOT / "data" / "datstat.duckdb"))
RAW_DIR = Path(os.environ.get("DATSTAT_RAW_DIR", ROOT / "data" / "raw" / "espn"))
ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
USER_AGENT = {"User-Agent": "Mozilla/5.0 (DATSTAT pipeline)"}
