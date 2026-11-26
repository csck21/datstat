"""Current NBA roster via nba_api."""

from __future__ import annotations

import time

import pandas as pd
from nba_api.stats.endpoints import commonallplayers
from nba_api.stats.static import players as static_players

from src.config import CURRENT_PLAYERS_CSV, PROCESSED_DIR


def fetch_current_players(timeout: int = 30) -> pd.DataFrame:
    """Players on a roster this season, with a static-active fallback."""
    try:
        endpoint = commonallplayers.CommonAllPlayers(
            is_only_current_season=1,
            timeout=timeout,
        )
        frame = endpoint.get_data_frames()[0]
        frame = _normalize_commonallplayers(frame)
        if frame.empty:
            raise ValueError("CommonAllPlayers returned no current-season rows")
        return frame
    except Exception:
        time.sleep(0.6)
        return _active_players_from_static()


def _normalize_commonallplayers(frame: pd.DataFrame) -> pd.DataFrame:
    rename = {
        "PERSON_ID": "person_id",
        "DISPLAY_FIRST_LAST": "full_name",
        "DISPLAY_LAST_COMMA_FIRST": "last_comma_first",
        "ROSTERSTATUS": "roster_status",
        "FROM_YEAR": "from_year",
        "TO_YEAR": "to_year",
        "PLAYERCODE": "player_code",
        "TEAM_ID": "team_id",
        "TEAM_CITY": "team_city",
        "TEAM_NAME": "team_name",
        "TEAM_ABBREVIATION": "team_abbreviation",
        "GAMES_PLAYED_FLAG": "games_played_flag",
    }
    out = frame.rename(columns=rename)
    needed = ["person_id", "full_name"]
    missing = [c for c in needed if c not in out.columns]
    if missing:
        raise ValueError(f"Unexpected CommonAllPlayers columns, missing {missing}")
    out["person_id"] = pd.to_numeric(out["person_id"], errors="coerce")
    out = out.dropna(subset=["person_id"]).copy()
    out["person_id"] = out["person_id"].astype("int64")
    if "roster_status" in out.columns:
        status = pd.to_numeric(out["roster_status"], errors="coerce")
        # 1 = currently on a roster. Keep unknown statuses rather than drop everyone.
        if status.notna().any():
            out = out.loc[status.fillna(1).eq(1)].copy()
    return out.reset_index(drop=True)


def _active_players_from_static() -> pd.DataFrame:
    rows = static_players.get_active_players()
    if not rows:
        raise RuntimeError("nba_api static players list was empty")
    return pd.DataFrame(
        {
            "person_id": [int(r["id"]) for r in rows],
            "full_name": [r["full_name"] for r in rows],
            "from_year": None,
            "to_year": None,
            "team_id": None,
            "team_abbreviation": None,
        }
    )


def save_current_players(frame: pd.DataFrame) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(CURRENT_PLAYERS_CSV, index=False)
