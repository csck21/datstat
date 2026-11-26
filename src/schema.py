"""One box-score table for history (Kaggle) and daily live games (nba_api)."""

from __future__ import annotations

import pandas as pd

from pipeline.teams import NAME_TO_ABBR

UNIFIED_COLUMNS = [
    "person_id",
    "player_name",
    "game_id",
    "game_date",
    "team_abbreviation",
    "matchup",
    "minutes",
    "pts",
    "reb",
    "ast",
    "stl",
    "blk",
    "tov",
    "fgm",
    "fga",
    "fg3m",
    "fg3a",
    "ftm",
    "fta",
    "plus_minus",
    "source",
]


def _col(frame: pd.DataFrame, *names: str) -> str | None:
    for name in names:
        if name in frame.columns:
            return name
    return None


def _numeric(frame: pd.DataFrame, *names: str) -> pd.Series:
    name = _col(frame, *names)
    if name is None:
        return pd.Series(pd.NA, index=frame.index)
    return pd.to_numeric(frame[name], errors="coerce")


def _text(frame: pd.DataFrame, *names: str) -> pd.Series:
    name = _col(frame, *names)
    if name is None:
        return pd.Series(pd.NA, index=frame.index)
    return frame[name]


def _player_name(frame: pd.DataFrame) -> pd.Series:
    full = _col(frame, "player_name", "fullName", "PLAYER_NAME", "full_name")
    if full:
        return frame[full].astype(str)
    first = _col(frame, "firstName", "first_name", "PLAYER_FIRST_NAME")
    last = _col(frame, "lastName", "last_name", "PLAYER_LAST_NAME")
    if first and last:
        return (frame[first].fillna("").astype(str) + " " + frame[last].fillna("").astype(str)).str.strip()
    return pd.Series(pd.NA, index=frame.index)


def _team(frame: pd.DataFrame, abbr_names: tuple, city_name: str, nick_name: str) -> pd.Series:
    """Team abbreviation: use a tricode column if present, else map Kaggle's city + nickname ('Los Angeles', 'Lakers')."""
    col = _col(frame, *abbr_names)
    if col:
        return frame[col]
    nick = _col(frame, nick_name)
    if nick is None:
        return pd.Series(pd.NA, index=frame.index)
    by_nick = frame[nick].astype(str).str.strip().str.lower().map(NAME_TO_ABBR)
    city = _col(frame, city_name)
    if city is None:
        return by_nick
    full = (frame[city].astype(str).str.strip() + " " + frame[nick].astype(str).str.strip()).str.lower()
    return full.map(NAME_TO_ABBR).fillna(by_nick)


def _matchup(frame: pd.DataFrame, team: pd.Series, opp: pd.Series) -> pd.Series:
    """Use existing matchup text (nba_api) if present, else build 'LAL vs. DEN' (home) / 'LAL @ DEN' (away)."""
    existing = _col(frame, "matchup", "MATCHUP")
    if existing:
        return frame[existing].astype(str)
    home = _col(frame, "home", "isHome", "HOME")
    if home:
        at_home = frame[home].astype(str).str.lower().isin(("1", "1.0", "true", "home", "t", "yes"))
    else:
        at_home = pd.Series(True, index=frame.index)
    sep = pd.Series(" vs. ", index=frame.index).where(at_home, " @ ")
    built = team.astype(str) + sep + opp.astype(str)
    return built.where(team.notna() & opp.notna(), pd.NA)


def _minutes(frame: pd.DataFrame) -> pd.Series:
    name = _col(frame, "numMinutes", "minutes", "MIN", "min")
    if name is None:
        return pd.Series(pd.NA, index=frame.index)
    series = frame[name]
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    as_str = series.astype(str)
    has_colon = as_str.str.contains(":", regex=False)
    minutes = pd.to_numeric(as_str.str.split(":", n=1).str[0], errors="coerce")
    seconds = pd.to_numeric(as_str.str.split(":", n=1).str[1], errors="coerce").fillna(0)
    numeric = pd.to_numeric(series, errors="coerce")
    return numeric.where(~has_colon, minutes + seconds / 60)


def to_unified(frame: pd.DataFrame, source: str) -> pd.DataFrame:
    team = _team(frame, ("team_abbreviation", "teamTricode", "TEAM_ABBREVIATION"), "playerteamCity", "playerteamName")
    opp = _team(frame, ("opponentTeamTricode", "opponent_team_abbreviation"), "opponentteamCity", "opponentteamName")
    out = pd.DataFrame(
        {
            "person_id": _numeric(frame, "person_id", "personId", "PERSON_ID", "PLAYER_ID"),
            "player_name": _player_name(frame),
            "game_id": _text(frame, "game_id", "gameId", "GAME_ID").astype(str).str.replace(r"\.0$", "", regex=True),
            "game_date": pd.to_datetime(_text(frame, "game_date", "gameDate", "GAME_DATE"), errors="coerce"),
            "team_abbreviation": team,
            "matchup": _matchup(frame, team, opp),
            "minutes": _minutes(frame),
            "pts": _numeric(frame, "pts", "points", "PTS"),
            "reb": _numeric(frame, "reb", "reboundsTotal", "REB"),
            "ast": _numeric(frame, "ast", "assists", "AST"),
            "stl": _numeric(frame, "stl", "steals", "STL"),
            "blk": _numeric(frame, "blk", "blocks", "BLK"),
            "tov": _numeric(frame, "tov", "turnovers", "TOV", "TO"),
            "fgm": _numeric(frame, "fgm", "fieldGoalsMade", "FGM"),
            "fga": _numeric(frame, "fga", "fieldGoalsAttempted", "FGA"),
            "fg3m": _numeric(frame, "fg3m", "threePointersMade", "FG3M"),
            "fg3a": _numeric(frame, "fg3a", "threePointersAttempted", "FG3A"),
            "ftm": _numeric(frame, "ftm", "freeThrowsMade", "FTM"),
            "fta": _numeric(frame, "fta", "freeThrowsAttempted", "FTA"),
            "plus_minus": _numeric(frame, "plus_minus", "plusMinusPoints", "PLUS_MINUS"),
            "source": source,
        }
    )
    out = out.dropna(subset=["person_id"]).copy()
    out["person_id"] = out["person_id"].astype("int64")
    return out[UNIFIED_COLUMNS]


def combine_history_and_live(history: pd.DataFrame, live: pd.DataFrame) -> pd.DataFrame:
    """Stack Kaggle history with nba_api live rows. Live wins on the same player-game."""
    parts = [part for part in (history, live) if part is not None and not part.empty]
    if not parts:
        return pd.DataFrame(columns=UNIFIED_COLUMNS)
    stacked = pd.concat(parts, ignore_index=True)
    stacked["_rank"] = stacked["source"].map({"kaggle": 0, "nba_api": 1}).fillna(0)
    stacked = stacked.sort_values(["person_id", "game_id", "_rank"])
    stacked = stacked.drop_duplicates(subset=["person_id", "game_id"], keep="last")
    stacked = stacked.drop(columns="_rank")
    return stacked.sort_values(["game_date", "person_id"], na_position="last").reset_index(drop=True)
