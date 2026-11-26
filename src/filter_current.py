"""Trim the Kaggle history to current players in the modern era."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.config import (
    DROP_ZERO_MINUTE_GAMES,
    FILTERED_BOX_SCORES_CSV,
    FILTERED_BOX_SCORES_PARQUET,
    INCLUDE_ALLSTAR,
    INCLUDE_PLAYOFFS,
    INCLUDE_PRESEASON,
    MIN_SEASON_START_YEAR,
    PROCESSED_DIR,
)


def load_player_statistics(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, low_memory=False)


def _game_dates(frame: pd.DataFrame) -> pd.Series:
    dates = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")
    for col in ("gameDate", "gameDateTimeEst", "game_date"):
        if col in frame.columns:
            parsed = pd.to_datetime(frame[col], errors="coerce").dt.tz_localize(None)
            dates = dates.fillna(parsed)
    return dates


def _season_start_year(dates: pd.Series) -> pd.Series:
    """NBA seasons start in the fall: Jan 2024 belongs to the 2023-24 season (start year 2023)."""
    return dates.dt.year.where(dates.dt.month >= 7, dates.dt.year - 1)


def _allowed_types() -> set[str]:
    allowed = {"regular season"}
    if INCLUDE_PLAYOFFS:
        allowed |= {"playoffs", "play-in tournament"}
    if INCLUDE_PRESEASON:
        allowed.add("preseason")
    if INCLUDE_ALLSTAR:
        allowed.add("all-star")
    return allowed


def filter_to_current_players(
    box_scores: pd.DataFrame,
    current: pd.DataFrame,
    min_season_start_year: int = MIN_SEASON_START_YEAR,
) -> pd.DataFrame:
    df = box_scores.copy()
    ids = set(pd.to_numeric(current["person_id"], errors="coerce").dropna().astype("int64"))
    pid = pd.to_numeric(df["personId"], errors="coerce")
    keep = pid.isin(ids)

    dates = _game_dates(df)
    keep &= _season_start_year(dates) >= min_season_start_year

    if "gameType" in df.columns:
        keep &= df["gameType"].astype(str).str.strip().str.lower().isin(_allowed_types())

    if DROP_ZERO_MINUTE_GAMES and "numMinutes" in df.columns:
        keep &= pd.to_numeric(df["numMinutes"], errors="coerce").fillna(0) > 0

    return df.loc[keep].reset_index(drop=True)


def save_filtered_box_scores(filtered: pd.DataFrame) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    filtered.to_csv(FILTERED_BOX_SCORES_CSV, index=False)
    try:
        filtered.to_parquet(FILTERED_BOX_SCORES_PARQUET, index=False)
    except Exception:
        pass
