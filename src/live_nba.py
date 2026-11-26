"""Daily nba_api pulls: current roster season logs plus today's scoreboard."""

from __future__ import annotations

from datetime import date

import pandas as pd
from nba_api.stats.endpoints import leaguegamelog, scoreboardv2

from src.config import INCLUDE_PLAYOFFS
from src.schema import to_unified

SEASON_TYPES = ("Regular Season", "Playoffs")


def current_nba_season(today: date | None = None) -> str:
    """NBA season label, e.g. 2026-27. Season turns over in October."""
    today = today or date.today()
    start_year = today.year if today.month >= 10 else today.year - 1
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def fetch_season_player_games(
    season: str | None = None,
    timeout: int = 45,
) -> pd.DataFrame:
    """All player box scores for the current season. nba_api updates this daily."""
    season = season or current_nba_season()
    frames: list[pd.DataFrame] = []
    types = SEASON_TYPES if INCLUDE_PLAYOFFS else ("Regular Season",)
    for season_type in types:
        endpoint = leaguegamelog.LeagueGameLog(
            season=season,
            season_type_all_star=season_type,
            player_or_team_abbreviation="P",
            timeout=timeout,
        )
        frame = endpoint.get_data_frames()[0]
        if frame is not None and not frame.empty:
            frames.append(frame)
    if not frames:
        empty = to_unified(pd.DataFrame(), "nba_api")
        return empty
    live = to_unified(pd.concat(frames, ignore_index=True), "nba_api")
    live = live.loc[live["minutes"].fillna(0) > 0].copy()
    return live.reset_index(drop=True)


def fetch_todays_scoreboard(game_date: date | None = None, timeout: int = 30) -> pd.DataFrame:
    """Tonight's slate from nba_api, for the predictor display."""
    game_date = game_date or date.today()
    endpoint = scoreboardv2.ScoreboardV2(
        game_date=game_date.strftime("%Y-%m-%d"),
        timeout=timeout,
    )
    frames = endpoint.get_data_frames()
    if not frames:
        return pd.DataFrame()
    # Header is usually the first frame: GAME_ID, HOME/AWAY names, status.
    header = frames[0]
    header = header.copy()
    header["game_date"] = pd.to_datetime(game_date)
    return header
