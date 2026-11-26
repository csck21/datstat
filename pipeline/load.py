"""Loading: player identity resolution, idempotent upserts, and CSV backfill."""
import logging

import numpy as np
import pandas as pd

from .teams import NBA_TEAMS, game_id_for, norm_name, resolve_opp_series, resolve_team_series  # noqa: F401

log = logging.getLogger("pipeline.load")

GAME_COLS = ["game_id", "game_date", "team_a", "team_b", "home_team", "score_a", "score_b",
             "state", "espn_event_id", "source"]
PG_COLS = ["game_id", "player_key", "team", "opponent", "minutes", "pts", "reb", "ast", "stl", "blk", "tov",
           "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "plus_minus", "starter", "dnp", "source"]
PG_INT = ["pts", "reb", "ast", "stl", "blk", "tov", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "plus_minus"]


class PlayerResolver:
    """
    Maps (source id | name) -> one internal player_key.
    Order: known source id -> normalized-name match -> create a new player. Missing source ids are recorded in
    player_xref so later loads match on id. Limitation: two different players with the same normalized name merge.
    """

    def __init__(self, con):
        self.con = con
        self.by_name, self.xref = {}, {}
        for key, name_key in con.execute("SELECT player_key, name_key FROM dim_player").fetchall():
            self.by_name.setdefault(name_key, key)
        for source, sid, key in con.execute("SELECT source, source_id, player_key FROM player_xref").fetchall():
            self.xref[(source, sid)] = key

    def resolve(self, name, nba_person_id=None, espn_id=None) -> int:
        ids = []
        if nba_person_id not in (None, "") and not pd.isna(nba_person_id):
            ids.append(("nba_person_id", str(int(float(nba_person_id)))))
        if espn_id:
            ids.append(("espn", str(espn_id)))
        key = next((self.xref[i] for i in ids if i in self.xref), None)
        nk = norm_name(name)
        if key is None:
            key = self.by_name.get(nk)
        if key is None:
            key = self.con.execute(
                "INSERT INTO dim_player (full_name, name_key) VALUES (?, ?) RETURNING player_key", [str(name), nk]
            ).fetchone()[0]
        self.by_name.setdefault(nk, key)
        for i in ids:
            if i not in self.xref:
                self.con.execute("INSERT INTO player_xref (source, source_id, player_key) VALUES (?, ?, ?)", [*i, key])
                self.xref[i] = key
        return key


def _ints(df, cols):
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").round().astype("Int64")
    return df


def upsert_games(con, rows) -> int:
    if not rows:
        return 0
    df = _ints(pd.DataFrame(rows)[GAME_COLS].copy(), ["score_a", "score_b"])
    df["game_date"] = pd.to_datetime(df["game_date"]).dt.date
    con.register("_games_in", df)
    cols = ", ".join(GAME_COLS)
    # A derived (csv) game never overwrites an official ESPN row.
    con.execute(f"""
        INSERT OR REPLACE INTO fact_game ({cols})
        SELECT {cols} FROM _games_in
        WHERE NOT (source = 'csv_derived' AND game_id IN (SELECT game_id FROM fact_game WHERE source = 'espn'))
    """)
    con.unregister("_games_in")
    return len(df)


def upsert_player_games(con, rows) -> int:
    if not rows:
        return 0
    df = pd.DataFrame(rows)[PG_COLS].copy()
    df = _ints(df, PG_INT)
    df["minutes"] = pd.to_numeric(df["minutes"], errors="coerce")
    for c in ("starter", "dnp"):
        df[c] = df[c].astype("boolean")
    dupes = int(df.duplicated(["game_id", "player_key"]).sum())
    if dupes:
        log.warning("dropping %d duplicate (game, player) rows from the batch", dupes)
        df = df.drop_duplicates(["game_id", "player_key"], keep="last")
    con.register("_pg_in", df)
    cols = ", ".join(PG_COLS)
    con.execute(f"""
        INSERT OR REPLACE INTO fact_player_game ({cols})
        SELECT {cols} FROM _pg_in
        WHERE NOT (source = 'csv' AND (game_id, player_key) IN
                   (SELECT game_id, player_key FROM fact_player_game WHERE source = 'espn'))
    """)
    con.unregister("_pg_in")
    return len(df)


def load_espn_player_rows(con, rows, resolver: PlayerResolver) -> int:
    for r in rows:
        r["player_key"] = resolver.resolve(r["name"], espn_id=r["espn_id"])
    return upsert_player_games(con, rows)


# --------------------------------------------------------------------------------------
# CSV backfill: historical box scores (e.g. data/processed/player_box_scores.csv)
# --------------------------------------------------------------------------------------
CSV_ALIASES = {"player_id": "person_id", "personid": "person_id", "playername": "player_name",
               "gamedate": "game_date", "min": "minutes", "teamtricode": "team_abbreviation"}
REQUIRED = ["person_id", "player_name", "game_date", "pts"]


def _minutes(v) -> float:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return np.nan
    if isinstance(v, (int, float, np.number)):
        return float(v)
    s = str(v).strip()
    if ":" in s:
        a, b = s.split(":")[:2]
        return float(a) + float(b) / 60
    try:
        return float(s)
    except ValueError:
        return np.nan


def backfill_csv(con, source) -> dict:
    df = source.copy() if isinstance(source, pd.DataFrame) else pd.read_csv(source)
    df.columns = [str(c).strip().lower() for c in df.columns]
    for old, new in CSV_ALIASES.items():
        if old in df.columns and new not in df.columns:
            df = df.rename(columns={old: new})
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {missing}")
    n_in = len(df)

    df["game_date"] = pd.to_datetime(df["game_date"], errors="coerce")
    df["person_id"] = pd.to_numeric(df["person_id"], errors="coerce")
    df["team"], df["opp"] = resolve_team_series(df), resolve_opp_series(df)
    ok = df["game_date"].notna() & df["person_id"].notna() & df["team"].isin(NBA_TEAMS) & df["opp"].isin(NBA_TEAMS)
    df = df[ok].copy()
    dropped = n_in - len(df)
    if df.empty:
        return {"rows_in": n_in, "rows_loaded": 0, "games": 0, "dropped": dropped}

    df["person_id"] = df["person_id"].astype("int64")
    if "minutes" in df.columns and not pd.api.types.is_numeric_dtype(df["minutes"]):
        df["minutes"] = df["minutes"].map(_minutes)
    a = np.where(df["team"] < df["opp"], df["team"], df["opp"])
    b = np.where(df["team"] < df["opp"], df["opp"], df["team"])
    df["team_a"], df["team_b"] = a, b
    df["game_id"] = df["game_date"].dt.strftime("%Y%m%d") + "_" + df["team_a"] + "_" + df["team_b"]

    # which side was home?
    home = pd.Series([None] * len(df), index=df.index, dtype=object)
    if "matchup" in df.columns:
        m = df["matchup"].astype(str)
        is_away = m.str.contains("@", regex=False)
        is_home = m.str.contains("vs", case=False, regex=False) & ~is_away
        home = pd.Series(np.where(is_away, df["opp"], np.where(is_home, df["team"], None)), index=df.index, dtype=object)
    elif "home" in df.columns:
        h = df["home"].astype(str).str.lower().isin(["1", "1.0", "true", "t", "yes", "y"])
        home = pd.Series(np.where(h, df["team"], df["opp"]), index=df.index, dtype=object)
    df["home_team"] = home

    pts = pd.to_numeric(df["pts"], errors="coerce").fillna(0)
    df["pts"] = pts
    g = df.groupby("game_id", as_index=False).agg(game_date=("game_date", "first"), team_a=("team_a", "first"),
                                                  team_b=("team_b", "first"), home_team=("home_team", "first"))
    by_team = df.groupby(["game_id", "team"], as_index=False)["pts"].sum()
    g = g.merge(by_team.rename(columns={"team": "team_a", "pts": "score_a"}), on=["game_id", "team_a"], how="left")
    g = g.merge(by_team.rename(columns={"team": "team_b", "pts": "score_b"}), on=["game_id", "team_b"], how="left")
    stg = by_team.rename(columns={"pts": "pts"})[["game_id", "team", "pts"]].copy()
    stg["pts"] = stg["pts"].round().astype("Int64")
    con.register("_stg_in", stg)
    con.execute("INSERT OR REPLACE INTO stg_csv_team_game (game_id, team, pts) SELECT game_id, team, pts FROM _stg_in")
    con.unregister("_stg_in")
    g["state"], g["espn_event_id"], g["source"] = "post", None, "csv_derived"
    upsert_games(con, g.to_dict("records"))

    resolver = PlayerResolver(con)
    last_name = df.sort_values("game_date").groupby("person_id")["player_name"].last()
    keymap = {pid: resolver.resolve(name, nba_person_id=pid) for pid, name in last_name.items()}
    df["player_key"] = df["person_id"].map(keymap)

    out = pd.DataFrame({"game_id": df["game_id"], "player_key": df["player_key"], "team": df["team"],
                        "opponent": df["opp"], "source": "csv"})
    for c in ["minutes"] + PG_INT:
        out[c] = pd.to_numeric(df[c], errors="coerce") if c in df.columns else np.nan
    out["starter"], out["dnp"] = pd.NA, pd.NA
    n = upsert_player_games(con, out.to_dict("records"))
    return {"rows_in": n_in, "rows_loaded": n, "games": len(g), "players": len(keymap), "dropped": dropped}


# --------------------------------------------------------------------------------------
# Snapshots
# --------------------------------------------------------------------------------------
def snapshot_rosters(con, day, rows, resolver: PlayerResolver) -> int:
    if not rows:
        return 0
    out = {}
    for r in rows:
        key = resolver.resolve(r["name"], espn_id=r["espn_id"])
        out[(r["team"], key)] = (day, r["team"], key, r["espn_id"], r["position"], r["jersey"])
    con.executemany("INSERT OR REPLACE INTO fact_roster_snapshot (snapshot_date, team, player_key, espn_id, position, jersey) VALUES (?, ?, ?, ?, ?, ?)",
                    list(out.values()))
    return len(out)


def snapshot_injuries(con, day, rows, resolver: PlayerResolver) -> int:
    if not rows:
        return 0
    team_of = dict(con.execute("SELECT player_key, team FROM fact_roster_snapshot WHERE snapshot_date = ?", [day]).fetchall())
    out = {}
    for r in rows:
        key = resolver.resolve(r["name"], espn_id=r["espn_id"])
        out[key] = (day, key, r["team"] or team_of.get(key), r["status"], r["availability"], r["detail"])
    con.executemany("INSERT OR REPLACE INTO fact_injury_snapshot (snapshot_date, player_key, team, status, availability, detail) VALUES (?, ?, ?, ?, ?, ?)",
                    list(out.values()))
    return len(out)


def snapshot_odds(con, rows) -> int:
    """Insert odds only when they differ from the latest snapshot for that game, so the table is a movement history, not a pile of repeats."""
    if not rows:
        return 0
    ids = sorted({r["game_id"] for r in rows})
    ph = ", ".join("?" for _ in ids)
    latest = {gid: tuple(rest) for gid, *rest in con.execute(f"""
        SELECT game_id, details, home_spread, total, home_ml, away_ml FROM fact_game_odds_snapshot
        WHERE game_id IN ({ph})
        QUALIFY ROW_NUMBER() OVER (PARTITION BY game_id ORDER BY snapshot_ts DESC) = 1""", ids).fetchall()}
    new = []
    for r in sorted(rows, key=lambda x: x["snapshot_ts"]):
        sig = (r["details"], r["home_spread"], r["total"], r["home_ml"], r["away_ml"])
        if latest.get(r["game_id"]) != sig:
            new.append((r["snapshot_ts"], r["game_id"], r["provider"], *sig))
            latest[r["game_id"]] = sig
    if new:
        con.executemany("""INSERT OR IGNORE INTO fact_game_odds_snapshot
                           (snapshot_ts, game_id, provider, details, home_spread, total, home_ml, away_ml)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", new)
    return len(new)
