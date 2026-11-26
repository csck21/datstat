import pandas as pd

from src.live_nba import current_nba_season
from src.schema import combine_history_and_live, to_unified


def test_kaggle_maps_to_unified_and_live_wins_duplicates():
    kaggle = pd.DataFrame(
        {
            "personId": [2544, 2544],
            "firstName": ["LeBron", "LeBron"],
            "lastName": ["James", "James"],
            "gameId": ["0022400001", "0022400002"],
            "gameDate": ["2024-10-22", "2024-10-24"],
            "teamTricode": ["LAL", "LAL"],
            "opponentTeamTricode": ["MIN", "PHX"],
            "numMinutes": [35.0, 33.0],
            "points": [20, 28],
            "reboundsTotal": [8, 7],
            "assists": [8, 9],
        }
    )
    live = pd.DataFrame(
        {
            "PLAYER_ID": [2544],
            "PLAYER_NAME": ["LeBron James"],
            "GAME_ID": ["0022400002"],
            "GAME_DATE": ["2024-10-24"],
            "TEAM_ABBREVIATION": ["LAL"],
            "MATCHUP": ["LAL @ PHX"],
            "MIN": 36,
            "PTS": 31,
            "REB": 10,
            "AST": 11,
        }
    )

    history = to_unified(kaggle, "kaggle")
    live_u = to_unified(live, "nba_api")
    combined = combine_history_and_live(history, live_u)

    assert len(combined) == 2
    newer = combined.loc[combined["game_id"] == "0022400002"].iloc[0]
    older = combined.loc[combined["game_id"] == "0022400001"].iloc[0]
    assert newer["source"] == "nba_api"
    assert newer["pts"] == 31
    assert older["source"] == "kaggle"
    assert older["pts"] == 20


def test_season_label_turns_over_in_october():
    from datetime import date

    assert current_nba_season(date(2026, 10, 18)) == "2026-27"
    assert current_nba_season(date(2026, 4, 12)) == "2025-26"


def test_kaggle_team_names_map_to_abbreviations():
    """Kaggle has team city/nickname, not tricodes. They must still produce a team and matchup."""
    kaggle = pd.DataFrame(
        {
            "personId": [2544, 2544],
            "firstName": ["LeBron", "LeBron"],
            "lastName": ["James", "James"],
            "gameId": [22600001, 22600002],
            "gameDate": ["2026-10-22", "2026-10-24"],
            "playerteamCity": ["Los Angeles", "Los Angeles"],
            "playerteamName": ["Lakers", "Lakers"],
            "opponentteamCity": ["LA", "Portland"],
            "opponentteamName": ["Clippers", "Trail Blazers"],
            "home": [1, 0],
            "numMinutes": [35.0, 33.0],
            "points": [20, 28],
        }
    )
    u = to_unified(kaggle, "kaggle")
    assert list(u["team_abbreviation"]) == ["LAL", "LAL"]
    assert list(u["matchup"]) == ["LAL vs. LAC", "LAL @ POR"]
