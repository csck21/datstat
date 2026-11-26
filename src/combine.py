"""Write the table the predictor trains on and displays."""

from __future__ import annotations

import pandas as pd

from src.config import COMBINED_BOX_SCORES_CSV, COMBINED_BOX_SCORES_PARQUET, PROCESSED_DIR, TODAYS_GAMES_CSV
from src.schema import combine_history_and_live


def save_predictor_table(history: pd.DataFrame, live: pd.DataFrame) -> pd.DataFrame:
    combined = combine_history_and_live(history, live)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    combined.to_csv(COMBINED_BOX_SCORES_CSV, index=False)
    try:
        combined.to_parquet(COMBINED_BOX_SCORES_PARQUET, index=False)
    except Exception:
        pass
    return combined


def save_todays_games(scoreboard: pd.DataFrame) -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    scoreboard.to_csv(TODAYS_GAMES_CSV, index=False)
