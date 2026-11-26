"""Build the predictor table: Kaggle history + daily nba_api games."""

from __future__ import annotations

import argparse

import pandas as pd

from src.combine import save_predictor_table, save_todays_games
from src.config import COMBINED_BOX_SCORES_CSV, CURRENT_PLAYERS_CSV, MIN_SEASON_START_YEAR
from src.current_players import fetch_current_players, save_current_players
from src.filter_current import (
    filter_to_current_players,
    load_player_statistics,
    save_filtered_box_scores,
)
from src.kaggle_source import download_kaggle_dataset, find_player_statistics_csv
from src.live_nba import current_nba_season, fetch_season_player_games, fetch_todays_scoreboard
from src.schema import to_unified


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download the Kaggle dataset (needs %USERPROFILE%\\.kaggle\\kaggle.json)",
    )
    parser.add_argument(
        "--min-season",
        type=int,
        default=MIN_SEASON_START_YEAR,
        help="Keep Kaggle games from this season-start year onward (default: 2018)",
    )
    parser.add_argument(
        "--live-only",
        action="store_true",
        help="Skip Kaggle and only refresh nba_api (daily in-season update)",
    )
    args = parser.parse_args()

    print("Fetching current NBA roster from nba_api...")
    current = fetch_current_players()
    save_current_players(current)
    print(f"  {len(current)} current players -> {CURRENT_PLAYERS_CSV}")

    history = pd.DataFrame()
    if not args.live_only:
        if args.download:
            print("Downloading Kaggle historical box scores...")
            download_kaggle_dataset()
        try:
            stats_path = find_player_statistics_csv()
        except FileNotFoundError as exc:
            print(f"Kaggle history not found yet: {exc}")
            print("Continuing with nba_api live games only.")
        else:
            print(f"Loading Kaggle history from {stats_path} ...")
            box_scores = load_player_statistics(stats_path)
            print(f"  {len(box_scores):,} raw Kaggle rows")
            filtered = filter_to_current_players(
                box_scores,
                current,
                min_season_start_year=args.min_season,
            )
            save_filtered_box_scores(filtered)
            history = to_unified(filtered, "kaggle")
            print(f"  {len(history):,} current-player Kaggle rows after filters")

    season = current_nba_season()
    print(f"Fetching {season} player games from nba_api (updates daily)...")
    live = fetch_season_player_games(season=season)
    if not live.empty:
        live_ids = set(current["person_id"])
        live = live.loc[live["person_id"].isin(live_ids)].copy()
    print(f"  {len(live):,} live nba_api rows this season")

    print("Fetching today's scoreboard from nba_api...")
    try:
        scoreboard = fetch_todays_scoreboard()
        save_todays_games(scoreboard)
        print(f"  {len(scoreboard):,} scoreboard rows")
    except Exception as exc:
        print(f"  Scoreboard unavailable right now: {exc}")

    combined = save_predictor_table(history, live)
    live_count = int((combined["source"] == "nba_api").sum()) if not combined.empty else 0
    kaggle_count = int((combined["source"] == "kaggle").sum()) if not combined.empty else 0
    print(
        f"Predictor table: {len(combined):,} games "
        f"({kaggle_count:,} Kaggle history, {live_count:,} nba_api live) -> {COMBINED_BOX_SCORES_CSV}"
    )


if __name__ == "__main__":
    main()
