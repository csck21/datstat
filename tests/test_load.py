import json

import pandas as pd

from pipeline.extract import read_raw
from pipeline.ingest import ingest_day, ingest_range
from pipeline.load import PlayerResolver, backfill_csv
from tests.conftest import DAY


def counts(con):
    return tuple(con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                 for t in ("fact_game", "fact_player_game", "dim_player", "player_xref"))


def test_ingest_end_to_end_writes_raw_then_tables(con, tmp_path, fake_fetch):
    stats = ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)
    assert stats["games"] == 2 and stats["player_rows"] == 6
    assert (tmp_path / "scoreboard" / "20261102.json").exists() and (tmp_path / "summary" / "401.json").exists()
    env = json.loads((tmp_path / "summary" / "401.json").read_text())
    assert {"fetched_at", "url", "params", "payload"} <= set(env)                 # lineage stored with raw data
    assert counts(con)[:2] == (2, 6)
    # the future game has no box score and no fake score
    assert con.execute("SELECT score_a FROM fact_game WHERE state = 'pre'").fetchone()[0] is None


def test_loads_are_idempotent_and_replayable_from_raw(con, tmp_path, fake_fetch):
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)
    first = counts(con)
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)               # run again
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, from_raw=True, today=DAY)                  # replay, no network
    assert counts(con) == first


def test_ingest_survives_failed_fetch(con, tmp_path):
    stats = ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=lambda url, params=None: None, today=DAY)
    assert stats["games"] == 0
    assert con.execute("SELECT status FROM ingest_log").fetchone()[0] == "SKIPPED"


def _csv_frame():
    return pd.DataFrame({
        "person_id": [2544, 1630559, 3908809],
        "player_name": ["LeBron James", "Austin Reaves", "Lauri Markkanen"],
        "game_date": ["2026-11-01"] * 3,
        "playerteamCity": ["Los Angeles", "Los Angeles", "Utah"],
        "playerteamName": ["Lakers", "Lakers", "Jazz"],
        "matchup": ["LAL @ UTA", "LAL @ UTA", "UTA vs. LAL"],
        "minutes": ["35:30", "30:00", "32:15"], "pts": [28, 20, 25], "reb": [7, 4, 8], "ast": [8, 5, 2],
        "fgm": [10, 7, 9], "fga": [20, 14, 17],
    })


def test_csv_backfill_derives_games_scores_and_home_team(con):
    out = backfill_csv(con, _csv_frame())
    assert out["games"] == 1 and out["rows_loaded"] == 3
    g = con.execute("SELECT game_id, team_a, team_b, home_team, score_a, score_b, source FROM fact_game").fetchone()
    assert g == ("20261101_LAL_UTA", "LAL", "UTA", "UTA", 48, 25, "csv_derived")
    assert con.execute("SELECT minutes FROM fact_player_game WHERE pts = 28").fetchone()[0] == 35.5


def test_csv_backfill_drops_rows_it_cannot_place(con):
    df = _csv_frame()
    df.loc[1, ["playerteamCity", "playerteamName", "matchup"]] = ["Nowhere", "Nobodies", "???"]
    assert backfill_csv(con, df)["dropped"] == 1


def test_same_player_from_csv_and_espn_resolves_to_one_identity(con, tmp_path, fake_fetch):
    backfill_csv(con, _csv_frame())                                                          # LeBron via NBA person_id
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)               # LeBron via ESPN id
    assert con.execute("SELECT COUNT(*) FROM dim_player WHERE name_key = 'lebron james'").fetchone()[0] == 1
    sources = {r[0] for r in con.execute(
        "SELECT x.source FROM player_xref x JOIN dim_player p USING (player_key) WHERE p.name_key = 'lebron james'").fetchall()}
    assert sources == {"nba_person_id", "espn"}
    games = con.execute("""SELECT COUNT(DISTINCT game_id) FROM fact_player_game f JOIN dim_player p USING (player_key)
                           WHERE p.name_key = 'lebron james'""").fetchone()[0]
    assert games == 2                                                                         # one history, two sources


def test_csv_never_overwrites_official_espn_rows(con, tmp_path, fake_fetch):
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)
    df = _csv_frame()
    df["game_date"] = "2026-11-02"                                                           # same game as the ESPN fixture
    df["pts"] = [1, 1, 1]
    backfill_csv(con, df)
    assert con.execute("SELECT source, score_a FROM fact_game WHERE game_id = '20261102_LAL_UTA'").fetchone() == ("espn", 100)
    assert con.execute("SELECT SUM(pts) FROM fact_player_game WHERE source = 'espn' AND team = 'LAL'").fetchone()[0] == 100
