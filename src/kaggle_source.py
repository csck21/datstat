"""Locate or download the Eoin Moore historical NBA box-score dump."""

from __future__ import annotations

import zipfile
from pathlib import Path

from src.config import KAGGLE_DATASET, PLAYER_STATS_FILENAMES, RAW_DIR


def find_player_statistics_csv(raw_dir: Path = RAW_DIR) -> Path:
    if not raw_dir.exists():
        raise FileNotFoundError(
            f"No raw data folder at {raw_dir}. Put the Kaggle CSVs there."
        )
    matches: list[Path] = []
    for path in raw_dir.rglob("*"):
        if path.is_file() and path.name in PLAYER_STATS_FILENAMES:
            matches.append(path)
    if not matches:
        raise FileNotFoundError(
            "Could not find PlayerStatistics.csv under data/raw.\n"
            "Download https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores\n"
            "and unzip it into data/raw, or run: python -m src.prepare --download"
        )
    matches.sort(key=lambda p: p.stat().st_size, reverse=True)
    return matches[0]


def download_kaggle_dataset(raw_dir: Path = RAW_DIR) -> None:
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi
    except ImportError as exc:
        raise RuntimeError(
            "kaggle package is missing. pip install -r requirements.txt"
        ) from exc

    raw_dir.mkdir(parents=True, exist_ok=True)
    api = KaggleApi()
    api.authenticate()
    api.dataset_download_files(KAGGLE_DATASET, path=str(raw_dir), unzip=True)
    _unzip_leftover_archives(raw_dir)


def _unzip_leftover_archives(raw_dir: Path) -> None:
    for zip_path in raw_dir.glob("*.zip"):
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(raw_dir)
