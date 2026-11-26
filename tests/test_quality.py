from datetime import date

from pipeline import quality
from pipeline.ingest import ingest_range
from tests.conftest import DAY


def run(con, **kw):
    return {r.name: r for r in quality.run_checks(con, as_of=kw.pop("as_of", DAY), **kw)}


def loaded(con, tmp_path, fake_fetch):
    ingest_range(con, DAY, DAY, raw_dir=tmp_path, fetch=fake_fetch, today=DAY)
    return con


def test_clean_data_has_no_failures(con, tmp_path, fake_fetch):
    results = quality.run_checks(loaded(con, tmp_path, fake_fetch), as_of=DAY)
    assert not quality.has_failures(results), quality.format_report(results)
    assert {r.name for r in results} >= {"freshness", "score_reconciliation", "value_ranges", "row_counts"}


def test_empty_warehouse_fails_row_count(con):
    assert run(con)["row_counts"].status == "FAIL"


def test_reconciliation_catches_wrong_points(con, tmp_path, fake_fetch):
    loaded(con, tmp_path, fake_fetch)
    con.execute("UPDATE fact_player_game SET pts = pts + 3 WHERE team = 'LAL' AND pts = 40")   # LeBron's 40 -> 43
    r = run(con)["score_reconciliation"]
    assert r.status == "FAIL" and r.observed == 1


def test_referential_integrity_catches_orphans(con, tmp_path, fake_fetch):
    loaded(con, tmp_path, fake_fetch)
    con.execute("DELETE FROM dim_player WHERE name_key = 'austin reaves'")
    con.execute("INSERT INTO fact_player_game (game_id, player_key, team, source) VALUES ('29990101_AAA_BBB', 1, 'ZZZ', 'espn')")
    res = run(con)
    assert res["orphan_player_game_to_player"].observed >= 1
    assert res["orphan_player_game_to_game"].status == "FAIL"
    assert res["orphan_player_game_to_team"].status == "FAIL"


def test_value_range_check_catches_impossible_rows(con, tmp_path, fake_fetch):
    loaded(con, tmp_path, fake_fetch)
    con.execute("UPDATE fact_player_game SET minutes = 400 WHERE pts = 25 AND team = 'LAL'")
    con.execute("UPDATE fact_player_game SET fgm = 20, fga = 10 WHERE pts = 35")
    r = run(con)["value_ranges"]
    assert r.status == "FAIL" and r.observed == 2


def test_null_rate_check_flags_missing_core_columns(con, tmp_path, fake_fetch):
    loaded(con, tmp_path, fake_fetch)
    con.execute("UPDATE fact_player_game SET reb = NULL")
    assert run(con)["null_rate_reb"].status == "FAIL"


def test_freshness_warns_but_does_not_fail(con, tmp_path, fake_fetch):
    loaded(con, tmp_path, fake_fetch)
    results = quality.run_checks(con, as_of=date(2026, 12, 25), max_age_days=3)
    f = {r.name: r for r in results}["freshness"]
    assert f.status == "WARN" and not quality.has_failures(results)


def test_results_are_persisted_for_trend_tracking(con, tmp_path, fake_fetch):
    results = quality.run_checks(loaded(con, tmp_path, fake_fetch), as_of=DAY)
    quality.persist(con, "run1", results)
    assert con.execute("SELECT COUNT(*) FROM dq_results WHERE run_id = 'run1'").fetchone()[0] == len(results)
