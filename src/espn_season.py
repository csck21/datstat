"""This season's games, from the ESPN box scores the pipeline stores in the DuckDB warehouse.

Kaggle only covers past seasons, so recent games come from ESPN. ESPN uses its own player ids, while the app
keys everything on NBA person ids (history, headshots), so each ESPN player is matched to an NBA id by name.
"""

from __future__ import annotations

import pandas as pd

from pipeline.teams import norm_name
from src.schema import UNIFIED_COLUMNS

QUERY = """
SELECT pg.game_id, g.game_date, g.home_team, pg.team, pg.opponent, pg.minutes,
       pg.pts, pg.reb, pg.ast, pg.stl, pg.blk, pg.tov, pg.fgm, pg.fga, pg.fg3m, pg.fg3a, pg.ftm, pg.fta,
       pg.plus_minus, p.full_name,
       (SELECT min(x.source_id) FROM player_xref x
         WHERE x.player_key = pg.player_key AND x.source = 'nba_person_id') AS nba_id
FROM fact_player_game pg
JOIN fact_game g USING (game_id)
JOIN dim_player p USING (player_key)
WHERE pg.source = 'espn' AND NOT coalesce(pg.dnp, false) AND coalesce(pg.minutes, 0) > 0
"""


def build_name_index(*frames_and_cols) -> dict:
    """{normalized name: NBA person id} from (frame, name_col, id_col) triples. Earlier sources win."""
    index = {}
    for frame, name_col, id_col in frames_and_cols:
        if frame is None or frame.empty or name_col not in frame or id_col not in frame:
            continue
        for name, pid in zip(frame[name_col], frame[id_col]):
            if pd.isna(name) or pd.isna(pid):
                continue
            index.setdefault(norm_name(name), int(float(pid)))
    return index


def espn_player_games(con, name_index: dict) -> tuple[pd.DataFrame, list[str]]:
    """Unified rows for every ESPN player-game in the warehouse, plus names that couldn't be matched."""
    raw = con.execute(QUERY).df()
    if raw.empty:
        return pd.DataFrame(columns=UNIFIED_COLUMNS), []

    by_name = raw["full_name"].map(lambda n: name_index.get(norm_name(n)))
    raw["person_id"] = pd.to_numeric(raw["nba_id"], errors="coerce").fillna(by_name)
    unmatched = sorted(raw.loc[raw["person_id"].isna(), "full_name"].unique())
    raw = raw.dropna(subset=["person_id"]).copy()

    at_home = raw["home_team"] == raw["team"]
    raw["matchup"] = raw["team"] + pd.Series(" @ ", index=raw.index).where(~at_home, " vs. ") + raw["opponent"].fillna("")
    out = raw.rename(columns={"full_name": "player_name"})
    out["person_id"] = out["person_id"].astype("int64")
    out["game_date"] = pd.to_datetime(out["game_date"])
    out["team_abbreviation"] = out["team"]
    out["source"] = "espn"
    for col in UNIFIED_COLUMNS:
        if col not in out:
            out[col] = pd.NA
    return out[UNIFIED_COLUMNS].reset_index(drop=True), unmatched


def merge_history_and_espn(history: pd.DataFrame, espn: pd.DataFrame) -> pd.DataFrame:
    """ESPN wins when both sources have the same player on the same day."""
    if espn is None or espn.empty:
        return history
    h = history.copy()
    key_h = h["person_id"].astype(str) + "|" + pd.to_datetime(h["game_date"]).dt.strftime("%Y-%m-%d")
    key_e = set(espn["person_id"].astype(str) + "|" + pd.to_datetime(espn["game_date"]).dt.strftime("%Y-%m-%d"))
    h = h.loc[~key_h.isin(key_e)]
    both = pd.concat([h, espn], ignore_index=True)
    return both.sort_values(["game_date", "person_id"], na_position="last").reset_index(drop=True)
