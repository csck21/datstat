import pandas as pd

from src.filter_current import filter_to_current_players


def test_keeps_current_players_in_modern_regular_season_only():
    box_scores = pd.DataFrame(
        {
            "personId": [2544, 2544, 999999, 2544, 2544],
            "gameDate": [
                "2024-01-15",
                "2016-01-15",
                "2024-01-15",
                "2024-04-22",
                "2024-10-06",
            ],
            "gameType": [
                "Regular Season",
                "Regular Season",
                "Regular Season",
                "Playoffs",
                "Preseason",
            ],
            "numMinutes": [34.2, 36.0, 28.0, 38.1, 12.0],
            "points": [28, 30, 12, 26, 8],
        }
    )
    current = pd.DataFrame({"person_id": [2544], "full_name": ["LeBron James"]})

    filtered = filter_to_current_players(box_scores, current, min_season_start_year=2018)

    assert set(filtered["points"]) == {28, 26}
    assert (filtered["personId"] == 2544).all()
