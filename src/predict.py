"""Leakage-safe projection math: minutes x rate, EWMA form, shrinkage, opponent factor."""
from __future__ import annotations

import pandas as pd

STATS = ["pts", "reb", "ast"]


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["game_date"] = pd.to_datetime(df["game_date"], errors="coerce")
    df["minutes"] = pd.to_numeric(df["minutes"], errors="coerce")
    df = df.dropna(subset=["game_date", "minutes"])
    df = df[df["minutes"] > 0]
    return df.sort_values(["person_id", "game_date"]).reset_index(drop=True)


def add_opponents(df: pd.DataFrame):
    """Find each game's opponent (the other team in the same game_id)
    and build a team-game table of points allowed."""
    tg = df.groupby(["game_id", "team_abbreviation"], as_index=False)["pts"].sum()
    pairs = tg.merge(tg, on="game_id", suffixes=("", "_opp"))
    pairs = pairs[pairs["team_abbreviation"] != pairs["team_abbreviation_opp"]]
    pairs = pairs.rename(columns={"team_abbreviation_opp": "opponent", "pts_opp": "pts_allowed"})
    pairs = pairs.drop_duplicates(["game_id", "team_abbreviation"])

    df = df.merge(
        pairs[["game_id", "team_abbreviation", "opponent"]],
        on=["game_id", "team_abbreviation"],
        how="left",
    )
    dates = df[["game_id", "game_date"]].drop_duplicates("game_id")
    team_games = pairs.merge(dates, on="game_id")[
        ["game_id", "game_date", "team_abbreviation", "pts_allowed"]
    ]
    return df, team_games


def opp_factors(team_games: pd.DataFrame, last: int = 20, k: int = 10) -> dict:
    """OppFactor = (recent points allowed / league avg), shrunk toward 1.0."""
    tg = team_games.sort_values("game_date")
    league = tg["pts_allowed"].mean()
    out = {}
    for team, grp in tg.groupby("team_abbreviation"):
        recent = grp.tail(last)
        n = len(recent)
        raw = recent["pts_allowed"].mean() / league
        w = n / (n + k)
        out[team] = 1 + w * (raw - 1)
    return out


def project_next(p, opponent, factors, alpha=0.2, k=15, beta=0.3, k2=15) -> dict:
    """Projection for a player's NEXT game, from his full history."""
    p = p.sort_values("game_date")
    n = min(len(p), 20)
    w = n / (n + k)                                   # shrinkage weight
    min_hat = p["minutes"].ewm(alpha=alpha).mean().iloc[-1]
    season = p.tail(82)

    res = {"minutes": min_hat}
    for s in STATS:
        recent = (p[s] / p["minutes"]).ewm(alpha=alpha).mean().iloc[-1]
        longterm = season[s].sum() / season["minutes"].sum()
        rate = w * recent + (1 - w) * longterm
        base = min_hat * rate

        opp_f = factors.get(opponent, 1.0) if s == "pts" else 1.0

        vs = p[p["opponent"] == opponent]
        m = len(vs)
        if m and base > 0:
            vs_hat = (m * vs[s].mean() + k2 * base) / (m + k2)
            ratio = vs_hat / base
        else:
            ratio = 1.0

        res[s] = {
            "rate_per_min": rate,
            "baseline": base,
            "opp_factor": opp_f,
            "vs_games": m,
            "vs_ratio": ratio,
            "pred": base * opp_f * ratio ** beta,
            "last10": p[s].tail(10).mean(),
        }
    return res


def backtest(df: pd.DataFrame, alpha=0.2, k=15, test_days=365) -> pd.DataFrame:
    """For every game, predict using ONLY earlier games (shift(1)), then compare
    against the 'last 10 games average' baseline. Opponent terms are left out here."""
    df = df.sort_values(["person_id", "game_date"]).copy()
    g = df.groupby("person_id", sort=False)

    n = g.cumcount().clip(upper=20)
    w = n / (n + k)
    min_hat = g["minutes"].transform(lambda x: x.shift(1).ewm(alpha=alpha).mean())
    min_sum = g["minutes"].transform(lambda x: x.shift(1).rolling(82, min_periods=1).sum())

    out = df[["person_id", "player_name", "game_date"]].copy()
    out["games_before"] = g.cumcount()
    for s in STATS:
        df["_pm"] = df[s] / df["minutes"]
        recent = df.groupby("person_id", sort=False)["_pm"].transform(
            lambda x: x.shift(1).ewm(alpha=alpha).mean()
        )
        stat_sum = g[s].transform(lambda x: x.shift(1).rolling(82, min_periods=1).sum())
        rate = w * recent + (1 - w) * (stat_sum / min_sum)
        out[f"{s}_actual"] = df[s]
        out[f"{s}_model"] = min_hat * rate
        out[f"{s}_base10"] = g[s].transform(lambda x: x.shift(1).rolling(10, min_periods=5).mean())

    out = out[out["games_before"] >= 20].dropna()
    cutoff = out["game_date"].max() - pd.Timedelta(days=test_days)
    return out[out["game_date"] >= cutoff]