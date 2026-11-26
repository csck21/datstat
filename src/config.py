from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

# Kaggle: https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores
KAGGLE_DATASET = "eoinamoore/historical-nba-data-and-player-box-scores"
PLAYER_STATS_FILENAMES = (
    "PlayerStatistics.csv",
    "playerstatistics.csv",
    "player_box_scores.csv",
)

# Keep recent basketball only. Current players still have older seasons
# dropped so the model is not trained on a different era.
MIN_SEASON_START_YEAR = 2018
INCLUDE_PLAYOFFS = True
INCLUDE_PRESEASON = False
INCLUDE_ALLSTAR = False
DROP_ZERO_MINUTE_GAMES = True

CURRENT_PLAYERS_CSV = PROCESSED_DIR / "current_players.csv"
FILTERED_BOX_SCORES_CSV = PROCESSED_DIR / "current_player_box_scores.csv"
FILTERED_BOX_SCORES_PARQUET = PROCESSED_DIR / "current_player_box_scores.parquet"
COMBINED_BOX_SCORES_CSV = PROCESSED_DIR / "player_box_scores.csv"
COMBINED_BOX_SCORES_PARQUET = PROCESSED_DIR / "player_box_scores.parquet"
TODAYS_GAMES_CSV = PROCESSED_DIR / "todays_games.csv"
