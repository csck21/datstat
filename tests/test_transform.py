from datetime import date

from pipeline.teams import game_id_for, norm_name
from pipeline.transform import parse_scoreboard, parse_summary

DAY = date(2026, 11, 2)


def test_game_id_is_orientation_independent():
    assert game_id_for(DAY, "LAL", "UTA") == game_id_for(DAY, "UTAH", "LAL") == "20261102_LAL_UTA"


def test_norm_name_matches_across_sources():
    assert norm_name("Luka Dončić") == norm_name("Luka Doncic") == "luka doncic"
    assert norm_name("Jimmy Butler III") == "jimmy butler"


def test_scoreboard_normalizes_teams_scores_and_state(scoreboard):
    g = {x["espn_event_id"]: x for x in parse_scoreboard(scoreboard, DAY)}
    final, upcoming = g["401"], g["402"]
    assert (final["team_a"], final["team_b"], final["home_team"]) == ("LAL", "UTA", "UTA")   # UTAH -> UTA
    assert (final["score_a"], final["score_b"], final["state"]) == (100, 90, "post")
    assert (upcoming["team_a"], upcoming["team_b"]) == ("GSW", "NYK")                        # GS / NY aliases
    assert upcoming["score_a"] is None and upcoming["state"] == "pre"                          # no fake 0-0 score


def test_summary_splits_shooting_and_flags_dnp(summary):
    game_id, rows = parse_summary(summary, DAY)
    assert game_id == "20261102_LAL_UTA"
    by = {r["name"]: r for r in rows}
    lebron = by["LeBron James"]
    assert (lebron["fgm"], lebron["fga"], lebron["fg3m"], lebron["fg3a"]) == (15, 25, 3, 8)
    assert lebron["plus_minus"] == 10 and lebron["team"] == "LAL" and lebron["opponent"] == "UTA"
    assert by["Bench Guy"]["dnp"] is True and by["Bench Guy"]["pts"] == 0
    assert by["Lauri Markkanen"]["team"] == "UTA"
