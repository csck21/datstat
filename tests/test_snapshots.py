from datetime import date, datetime

from pipeline import quality, transform as t
from pipeline.extract import extract_injuries, extract_roster
from pipeline.load import snapshot_injuries, snapshot_odds, snapshot_rosters, PlayerResolver
from pipeline.snapshots import snapshot_day
from pipeline.teams import NBA_TEAMS

DAY = date(2026, 11, 14)
TS = datetime(2026, 11, 14, 15, 0)


def board(details="NY -3.5", total=224.5, state="pre", home_ml="-150", away_ml="+130"):
    return {"events": [{"status": {"type": {"state": state}}, "competitions": [{
        "competitors": [{"homeAway": "home", "team": {"abbreviation": "NY"}},
                        {"homeAway": "away", "team": {"abbreviation": "BOS"}}],
        "odds": [{"provider": {"name": "ESPN BET"}, "details": details, "overUnder": total,
                  "homeTeamOdds": {"moneyLine": home_ml}, "awayTeamOdds": {"moneyLine": away_ml}}]}]}]}


def test_fav_spread_parsing():
    assert t.parse_fav_spread("GS -4.5") == ("GSW", 4.5)
    assert t.parse_fav_spread("EVEN") == (None, 0.0)
    assert t.parse_fav_spread("garbage") == (None, None)


def test_odds_home_favorite_is_negative_spread():
    r = t.parse_odds(board(), DAY, TS)[0]
    assert r["game_id"] == "20261114_BOS_NYK"          # ESPN 'NY' normalized, alphabetical key
    assert r["home_spread"] == -3.5 and r["total"] == 224.5
    assert (r["home_ml"], r["away_ml"]) == (-150, 130)


def test_odds_away_favorite_is_positive_home_spread():
    assert t.parse_odds(board(details="BOS -2"), DAY, TS)[0]["home_spread"] == 2.0


def test_finished_games_are_not_odds_snapshots():
    assert t.parse_odds(board(state="post"), DAY, TS) == []


def test_odds_snapshot_only_stores_changes(con):
    assert snapshot_odds(con, t.parse_odds(board(), DAY, TS)) == 1
    assert snapshot_odds(con, t.parse_odds(board(), DAY, datetime(2026, 11, 14, 16, 0))) == 0   # unchanged -> nothing new
    assert snapshot_odds(con, t.parse_odds(board(details="NY -4.5"), DAY, datetime(2026, 11, 14, 17, 0))) == 1
    rows = con.execute("SELECT home_spread FROM fact_game_odds_snapshot ORDER BY snapshot_ts").fetchall()
    assert rows == [(-3.5,), (-4.5,)]                    # the line movement history


def test_roster_parses_flat_and_grouped():
    flat = {"athletes": [{"id": 1, "displayName": "Jalen Brunson", "position": {"abbreviation": "PG"}, "jersey": "11"}]}
    grouped = {"athletes": [{"position": "guards", "items": flat["athletes"]}]}
    assert t.parse_roster(flat, "NYK") == t.parse_roster(grouped, "NYK")
    assert t.parse_roster(flat, "NYK")[0]["name"] == "Jalen Brunson"


def test_injury_classification():
    assert t.classify_injury("Out", None) == "Injured"
    assert t.classify_injury("Day-To-Day", None) == "Questionable"
    assert t.classify_injury("Probable", None) == "Active"


def _injury_payload():
    return {"injuries": [{"abbreviation": "NY", "injuries": [
        {"athlete": {"id": 1, "displayName": "Jalen Brunson"}, "status": "Day-To-Day",
         "details": {"type": "Ankle", "detail": "Sprain"}}]}]}


def test_snapshots_are_idempotent_and_link_players(con):
    res = PlayerResolver(con)
    roster = t.parse_roster({"athletes": [{"id": 1, "displayName": "Jalen Brunson"}]}, "NYK")
    for _ in range(2):
        snapshot_rosters(con, DAY, roster, res)
        snapshot_injuries(con, DAY, t.parse_injuries(_injury_payload()), res)
    assert con.execute("SELECT COUNT(*) FROM fact_roster_snapshot").fetchone()[0] == 1
    team, avail = con.execute("SELECT team, availability FROM fact_injury_snapshot").fetchone()
    assert (team, avail) == ("NYK", "Questionable")
    assert con.execute("SELECT COUNT(*) FROM dim_player").fetchone()[0] == 1   # same person, one key


def test_snapshot_day_isolates_failures_and_saves_raw(con, tmp_path):
    def fetch(url, params=None):
        if url.endswith("/teams/ny/roster"):
            return {"athletes": [{"id": 1, "displayName": "Jalen Brunson"}]}
        if url.endswith("/injuries"):
            return _injury_payload()
        return None                                      # every other team 'fails'
    out = snapshot_day(con, DAY, "r1", raw_dir=tmp_path, fetch=fetch)
    assert out["rosters"] == 1 and out["teams_missing"] == len(NBA_TEAMS) - 1 and out["injuries"] == 1
    assert (tmp_path / "rosters" / "20261114" / "NYK.json").exists()
    # replay offline from what was saved
    out2 = snapshot_day(con, DAY, "r2", raw_dir=tmp_path, from_raw=True)
    assert out2["rosters"] == 1


def test_csv_vs_espn_check_flags_disagreement(con):
    con.execute("INSERT INTO fact_game (game_id, game_date, team_a, team_b, home_team, score_a, score_b, state, source) "
                "VALUES ('20261102_BOS_NYK', '2026-11-02', 'BOS', 'NYK', 'NYK', 100, 110, 'post', 'espn')")
    con.execute("INSERT INTO stg_csv_team_game VALUES ('20261102_BOS_NYK', 'BOS', 100), ('20261102_BOS_NYK', 'NYK', 105)")
    r = {c.name: c for c in quality.run_checks(con, as_of=date(2026, 11, 3))}["csv_vs_espn_scores"]
    assert r.status == "WARN" and r.observed == 0.5
