"""Rebuild data/processed/player_box_scores.* from local files only (no nba_api calls).

History comes from the Kaggle dump in data/raw/; this season comes from the ESPN box scores in the DuckDB
warehouse (load them with `python -m pipeline ingest --start YYYY-MM-DD`). Players are matched to NBA ids
with data/processed/current_players.csv.

    python -m scripts.rebuild_predictor_table
    python -m scripts.push_to_motherduck
"""
import sys

import duckdb
import pandas as pd

from pipeline.config import DB_PATH

from src.combine import save_predictor_table
from src.config import CURRENT_PLAYERS_CSV, FILTERED_BOX_SCORES_PARQUET, MIN_SEASON_START_YEAR
from src.filter_current import filter_to_current_players, load_player_statistics, save_filtered_box_scores
from src.kaggle_source import find_player_statistics_csv
from src.espn_season import build_name_index, espn_player_games, merge_history_and_espn
from src.schema import to_unified


def main() -> int:
    if not CURRENT_PLAYERS_CSV.exists():
        print(f"Missing {CURRENT_PLAYERS_CSV}")
        return 1
    current = pd.read_csv(CURRENT_PLAYERS_CSV)

    try:
        raw_path = find_player_statistics_csv()
        print(f"Loading Kaggle history from {raw_path.name} ...")
        filtered = filter_to_current_players(load_player_statistics(raw_path), current, MIN_SEASON_START_YEAR)
        save_filtered_box_scores(filtered)
    except FileNotFoundError:
        print("Raw Kaggle CSV not found, reusing the last filtered file.")
        filtered = pd.read_parquet(FILTERED_BOX_SCORES_PARQUET)

    history = to_unified(filtered, "kaggle")

    espn = pd.DataFrame()
    if DB_PATH.exists():
        con = duckdb.connect(str(DB_PATH), read_only=True)
        try:
            names = build_name_index((current, "full_name", "person_id"), (history, "player_name", "person_id"))
            espn, unmatched = espn_player_games(con, names)
        finally:
            con.close()
        print(f"ESPN (this season): {len(espn):,} player-games"
              + (f", {len(unmatched)} players not matched to an NBA id: {', '.join(unmatched[:8])}"
                 + ("..." if len(unmatched) > 8 else "") if unmatched else ""))
    else:
        print("No warehouse yet, so no ESPN games. Run `python -m pipeline ingest --start <date>` first.")

    combined = save_predictor_table(merge_history_and_espn(history, espn), pd.DataFrame())
    teams = combined["team_abbreviation"].notna().mean()
    print(f"{len(combined):,} rows, latest game {combined['game_date'].max():%Y-%m-%d}, "
          f"team filled on {teams:.1%} of rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
