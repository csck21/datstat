import pandas as pd

from pipeline.ingest import ingest_range
from src.espn_season import build_name_index, espn_player_games, merge_history_and_espn
from tests.conftest import DAY


def test_espn_rows_get_nba_ids_by_name_and_replace_same_day_history(con, tmp_path, fake_fetch):
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)
    roster = pd.DataFrame({"full_name": ["LeBron James", "Austin Reaves", "Lauri Markkanen", "Keyonte George"],
                           "person_id": [2544, 1630559, 1628374, 1641718]})
    espn, unmatched = espn_player_games(con, build_name_index((roster, "full_name", "person_id")))

    assert unmatched == ["Rui Hachimura"]                      # not on the roster: reported, not guessed
    assert len(espn) == 4                                      # DNP "Bench Guy" excluded
    lebron = espn.loc[espn["person_id"] == 2544].iloc[0]
    assert (lebron["team_abbreviation"], lebron["pts"], lebron["source"]) == ("LAL", 40, "espn")
    assert lebron["matchup"] in ("LAL vs. UTA", "LAL @ UTA")

    history = pd.DataFrame({"person_id": [2544, 2544], "game_date": pd.to_datetime(["2026-05-01", DAY]),
                            "pts": [20, 99], "source": ["kaggle", "kaggle"]})
    merged = merge_history_and_espn(history, espn)
    same_day = merged.loc[(merged["person_id"] == 2544) & (merged["game_date"] == pd.Timestamp(DAY))]
    assert list(same_day["source"]) == ["espn"] and same_day["pts"].iloc[0] == 40
    assert (merged["pts"] == 20).any()                          # older history kept
