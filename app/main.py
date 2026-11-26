import sys
import os
import re
import json
import math
import time
import traceback
import unicodedata
from pathlib import Path
from datetime import date, timedelta, datetime
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd
import requests
from fastapi import FastAPI, Query
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

# Resolve project root (this file lives in <root>/app/main.py)
ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

# Your ML predictor (optional, blended into the formula when it works)
PREDICT_IMPORT_ERROR = None
try:
    from src.predict import prepare, add_opponents, opp_factors, project_next
    HAS_PREDICT_SRC = True
except Exception as e:
    PREDICT_IMPORT_ERROR = str(e)
    print(f"Notice: src.predict module import issue ({e}). Projections will use the formula only.")
    HAS_PREDICT_SRC = False

# Optional: real player-prop lines from https://the-odds-api.com  (set ODDS_API_KEY in your environment)
ODDS_API_KEY = os.environ.get("ODDS_API_KEY", "").strip()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===================================================================
# Teams
# ===================================================================
NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]
TEAM_ALIASES = {
    "GS": "GSW", "NY": "NYK", "NO": "NOP", "SA": "SAS", "UTAH": "UTA",
    "WSH": "WAS", "PHO": "PHX", "BRK": "BKN", "CHO": "CHA", "NOH": "NOP",
}
ESPN_SLUG = {"GSW": "gs", "NYK": "ny", "NOP": "no", "SAS": "sa", "UTA": "utah", "WAS": "wsh"}


def norm_team(t) -> str:
    t = str(t or "").strip().upper()
    return TEAM_ALIASES.get(t, t)


TEAM_NAMES = {
    "ATL": ("Atlanta", "Hawks"), "BOS": ("Boston", "Celtics"), "BKN": ("Brooklyn", "Nets"),
    "CHA": ("Charlotte", "Hornets"), "CHI": ("Chicago", "Bulls"), "CLE": ("Cleveland", "Cavaliers"),
    "DAL": ("Dallas", "Mavericks"), "DEN": ("Denver", "Nuggets"), "DET": ("Detroit", "Pistons"),
    "GSW": ("Golden State", "Warriors"), "HOU": ("Houston", "Rockets"), "IND": ("Indiana", "Pacers"),
    "LAC": ("LA", "Clippers"), "LAL": ("Los Angeles", "Lakers"), "MEM": ("Memphis", "Grizzlies"),
    "MIA": ("Miami", "Heat"), "MIL": ("Milwaukee", "Bucks"), "MIN": ("Minnesota", "Timberwolves"),
    "NOP": ("New Orleans", "Pelicans"), "NYK": ("New York", "Knicks"), "OKC": ("Oklahoma City", "Thunder"),
    "ORL": ("Orlando", "Magic"), "PHI": ("Philadelphia", "76ers"), "PHX": ("Phoenix", "Suns"),
    "POR": ("Portland", "Trail Blazers"), "SAC": ("Sacramento", "Kings"), "SAS": ("San Antonio", "Spurs"),
    "TOR": ("Toronto", "Raptors"), "UTA": ("Utah", "Jazz"), "WAS": ("Washington", "Wizards"),
}
NAME_TO_ABBR = {}
for _ab, (_city, _nick) in TEAM_NAMES.items():
    NAME_TO_ABBR[f"{_city} {_nick}".lower()] = _ab
    NAME_TO_ABBR[_nick.lower()] = _ab
    if _city.lower() not in ("la", "los angeles"):
        NAME_TO_ABBR[_city.lower()] = _ab
NAME_TO_ABBR.update({"la clippers": "LAC", "los angeles clippers": "LAC", "blazers": "POR", "sixers": "PHI"})


def _resolve(d: pd.DataFrame, abbr_cols, city_cols, nick_cols, matchup=None) -> pd.Series:
    """Find a team (as an NBA abbreviation) per row from whatever columns the dataset has."""
    team = pd.Series(np.nan, index=d.index, dtype=object)

    def fill(s):
        nonlocal team
        team = team.where(team.notna(), s)

    for c in abbr_cols:
        if c in d.columns:
            s = d[c].astype(str).str.strip().str.upper().map(norm_team)
            fill(s.where(s.isin(NBA_TEAMS)))
    city = next((c for c in city_cols if c in d.columns), None)
    nick = next((c for c in nick_cols if c in d.columns), None)
    if nick:
        s = d[nick].astype(str).str.strip().str.lower().map(NAME_TO_ABBR)
        if city:
            full = (d[city].astype(str).str.strip() + " " + d[nick].astype(str).str.strip()).str.lower()
            s = s.fillna(full.map(NAME_TO_ABBR))
        fill(s)
    if matchup and "matchup" in d.columns:
        m = d["matchup"].astype(str)
        s = m.str[:3] if matchup == "first" else m.str.extract(r"([A-Za-z]{2,4})\s*$")[0]
        s = s.astype(str).str.upper().map(norm_team)
        fill(s.where(s.isin(NBA_TEAMS)))
    return team.fillna("")


def resolve_team_column(d):
    return _resolve(d, ["team_abbreviation", "team_tricode", "tricode", "team_abbr", "teamabbreviation",
                        "playerteamabbreviation", "team"],
                    ["playerteamcity", "team_city", "teamcity"],
                    ["playerteamname", "team_name", "teamname", "team_nickname", "team"], matchup="first")


def resolve_opp_column(d):
    return _resolve(d, ["opponent", "opponent_abbreviation", "opponentteamabbreviation", "opp", "opp_abbreviation"],
                    ["opponentteamcity", "opponent_city"],
                    ["opponentteamname", "opponent_name", "opponent"], matchup="last")


# ===================================================================
# Safe helpers
# ===================================================================
def f(v, default=0.0) -> float:
    try:
        x = float(v)
        return default if (math.isnan(x) or math.isinf(x)) else x
    except Exception:
        return default


def i(v, default=0) -> int:
    return int(round(f(v, default)))


def parse_minutes(v) -> float:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return 0.0
    if isinstance(v, (int, float, np.number)):
        return float(v)
    s = str(v).strip()
    m = re.match(r"PT(\d+)M([\d.]+)S", s)
    if m:
        return int(m.group(1)) + float(m.group(2)) / 60
    if ":" in s:
        a, b = s.split(":")[:2]
        return f(a) + f(b) / 60
    return f(s)


def norm_name(n) -> str:
    n = unicodedata.normalize("NFKD", str(n)).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"[.'’]", "", n)
    n = n.replace("-", " ")
    n = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", n)
    return re.sub(r"\s+", " ", n).strip()


def phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# Tiny TTL cache for outside HTTP calls
_HTTP_CACHE = {}
UA = {"User-Agent": "Mozilla/5.0 (DATSTAT)"}


def cached_get(url, ttl=30, headers=None, params=None, timeout=8):
    key = url + "?" + json.dumps(params or {}, sort_keys=True)
    hit = _HTTP_CACHE.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        res = requests.get(url, headers=headers or UA, params=params, timeout=timeout)
        if res.status_code != 200:
            return None
        data = res.json()
        _HTTP_CACHE[key] = (time.time(), data)
        return data
    except Exception as e:
        print(f"HTTP error {url}: {e}")
        return None


# ===================================================================
# Load box-score data
# ===================================================================
DATA_DIR = ROOT / "data" / "processed"
CSV_FILES = [
    DATA_DIR / "player_box_scores.csv",
    DATA_DIR / "current_player_box_scores.csv",
    DATA_DIR / "current_players.csv",
    ROOT / "data" / "raw" / "PlayerStatistics.csv",
]
COLUMN_ALIASES = {
    "player_id": "person_id", "personid": "person_id",
    "playername": "player_name", "gamedate": "game_date",
    "min": "minutes", "teamtricode": "team_abbreviation",
}

factors = {}
MODEL_INIT_ERROR = None

# Cloud first: when MOTHERDUCK_TOKEN is set (e.g. on the hosted server), read the
# box scores from MotherDuck. Otherwise fall back to the local CSVs for offline dev.
MOTHERDUCK_DB = os.environ.get("DATSTAT_MD_DB", "md:datstat")


def load_from_motherduck():
    if not os.environ.get("MOTHERDUCK_TOKEN"):
        return pd.DataFrame(), None
    try:
        import duckdb
        con = duckdb.connect(MOTHERDUCK_DB, read_only=not MOTHERDUCK_DB.startswith("md:"))
        try:
            d = con.execute("SELECT * FROM player_box_scores").df()
        finally:
            con.close()
        print(f"Successfully loaded dataset from MotherDuck ({len(d)} rows)")
        return d, "motherduck:player_box_scores"
    except Exception as e:
        print(f"Could not load from MotherDuck ({e}); falling back to local CSVs.")
        return pd.DataFrame(), None


df, DATASET_NAME = load_from_motherduck()

for path in ([] if not df.empty else CSV_FILES):
    if path.exists():
        try:
            temp_df = pd.read_csv(path)
            if not temp_df.empty:
                df = temp_df
                DATASET_NAME = path.name
                print(f"Successfully loaded dataset from {path.name} ({len(df)} rows)")
                break
        except Exception as e:
            print(f"Could not read {path.name}: {e}")

if not df.empty:
    df.columns = [str(c).strip().lower() for c in df.columns]
    for old, new in COLUMN_ALIASES.items():
        if old in df.columns and new not in df.columns:
            df = df.rename(columns={old: new})
    if "game_date" in df.columns:
        df["game_date"] = pd.to_datetime(df["game_date"], errors="coerce")
    if "person_id" in df.columns:
        df["person_id"] = pd.to_numeric(df["person_id"], errors="coerce")
        df = df.dropna(subset=["person_id"]).copy()
        df["person_id"] = df["person_id"].astype("int64")
    if "minutes" in df.columns and not pd.api.types.is_numeric_dtype(df["minutes"]):
        df["minutes"] = df["minutes"].map(parse_minutes)

    df["team_abbreviation"] = resolve_team_column(df)
    df["_opp"] = resolve_opp_column(df)          # opponent abbreviation, whatever the source columns look like

    if HAS_PREDICT_SRC:
        try:
            keep_opp = df["_opp"].copy()
            df, team_games = add_opponents(prepare(df))
            if "_opp" not in df.columns:
                df["_opp"] = keep_opp.reindex(df.index).fillna("") if len(keep_opp) == len(df) else resolve_opp_column(df)
            factors = opp_factors(team_games)
            if factors:
                print(f"ML predictor ready ({len(factors)} opponent factors).")
            else:
                MODEL_INIT_ERROR = "opp_factors() returned nothing"
                print("Warning: opp_factors() returned nothing, ML predictor is not active.")
        except Exception as e:
            MODEL_INIT_ERROR = f"{type(e).__name__}: {e}"
            print(f"Error initializing prepare/add_opponents: {e}")
            traceback.print_exc()
    if "_opp" in df.columns:
        df["_opp"] = df["_opp"].fillna("").astype(str).map(norm_team)

LATEST = pd.DataFrame()
NAME_INDEX = {}
RECENT = pd.DataFrame()
if not df.empty and {"person_id", "game_date", "player_name"}.issubset(df.columns):
    df = df.sort_values("game_date")
    LATEST = df.groupby("person_id").tail(1)
    for _, r in LATEST.iterrows():
        NAME_INDEX[norm_name(r["player_name"])] = str(int(r["person_id"]))
    _last10 = df.groupby("person_id").tail(10)
    _cols = [c for c in ["minutes", "pts", "reb", "ast"] if c in _last10.columns]
    RECENT = _last10.groupby("person_id")[_cols].mean()


# ===================================================================
# Team profiles: how each defense is playing, and whether a team is heating up
# ===================================================================
def compute_team_profiles():
    need = {"pts", "reb", "ast", "_opp", "team_abbreviation", "game_date"}
    if df.empty or not need.issubset(df.columns):
        return {}
    d = df[df["_opp"] != ""]
    g = (d.groupby(["team_abbreviation", "game_date"])
          .agg(pts=("pts", "sum"), reb=("reb", "sum"), ast=("ast", "sum"), opp=("_opp", "first"))
          .reset_index())
    g = g[g["team_abbreviation"].isin(NBA_TEAMS)]
    og = g.drop(columns=["opp"]).rename(columns={"team_abbreviation": "opp", "pts": "a_pts", "reb": "a_reb", "ast": "a_ast"})
    og = og[["opp", "game_date", "a_pts", "a_reb", "a_ast"]]
    m = g.merge(og, on=["opp", "game_date"], how="inner").sort_values(["team_abbreviation", "game_date"])
    if m.empty:
        return {}
    m = m[m["game_date"] >= m["game_date"].max() - pd.Timedelta(days=400)]
    m["net"] = m["pts"] - m["a_pts"]
    m["env"] = m["pts"] + m["a_pts"]

    season = m.groupby("team_abbreviation").tail(30)
    recent = m.groupby("team_abbreviation").tail(8)
    league = season[["a_pts", "a_reb", "a_ast"]].mean()
    rank_src = season.groupby("team_abbreviation")["a_pts"].mean().sort_values()   # lowest allowed = best defense
    rank = {t: r + 1 for r, t in enumerate(rank_src.index)}

    out = {}
    for t, s_t in season.groupby("team_abbreviation"):
        r_t = recent[recent["team_abbreviation"] == t]
        mult = {}
        for st in ("pts", "reb", "ast"):
            blended = 0.6 * f(r_t[f"a_{st}"].mean()) + 0.4 * f(s_t[f"a_{st}"].mean())
            mult[st] = round(float(np.clip(blended / league[f"a_{st}"], 0.88, 1.12)), 3) if league[f"a_{st}"] else 1.0
        t_all = m[m["team_abbreviation"] == t]
        env5, env_s = f(t_all.tail(5)["env"].mean()), f(s_t["env"].mean())
        pace_trend = env5 / env_s if env_s else 1.0
        last10 = t_all.tail(10)
        wins, n10 = int((last10["net"] > 0).sum()), len(last10)
        net5 = f(t_all.tail(5)["net"].mean())
        heat = "hot" if (wins >= 7 or net5 >= 6) else ("cold" if (wins <= 3 or net5 <= -6) else "steady")
        out[t] = {
            "def": mult,
            "heat_mult": round(float(np.clip(1 + 0.3 * (pace_trend - 1), 0.97, 1.03)), 3),
            "heat": heat,
            "record_l10": f"{wins}-{n10 - wins}",
            "net5": round(net5, 1),
            "allowed_pts": round(f(s_t["a_pts"].mean()), 1),
            "def_rank": rank.get(t),
        }
    return out


TEAM_PROFILES = {}
try:
    TEAM_PROFILES = compute_team_profiles()
    print(f"Team profiles built for {len(TEAM_PROFILES)} teams.")
except Exception as e:
    print(f"Team profile error: {e}")
    traceback.print_exc()


# ===================================================================
# ESPN: scoreboard (+ market odds), box score, rosters, injuries
# ===================================================================
ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"


def parse_fav_spread(details):
    """'LAL -3.5' -> ('LAL', 3.5);  'EVEN' -> (None, 0.0)"""
    if not details:
        return None, None
    s = str(details).strip().upper()
    if s in ("EVEN", "PK", "PICK", "PICK'EM"):
        return None, 0.0
    m = re.match(r"([A-Z]{2,4})\s*([+-]?\d+(?:\.\d+)?)", s)
    if not m:
        return None, None
    return norm_team(m.group(1)), abs(float(m.group(2)))


def _parse_ml(o, side):
    """American moneyline for 'home' / 'away' from ESPN's odds blob (handles both known shapes)."""
    v = (o.get(f"{side}TeamOdds") or {}).get("moneyLine")
    if v is None:
        blk = (o.get("moneyline") or {}).get(side) or {}
        for k in ("close", "open"):
            v = (blk.get(k) or {}).get("odds")
            if v is not None:
                break
    if v is None:
        return None
    if str(v).strip().upper() == "EVEN":
        return 100
    try:
        return int(float(str(v).replace("+", "")))
    except Exception:
        return None


def fetch_espn_scoreboard(date_str: str):
    data = cached_get(f"{ESPN_BASE}/scoreboard", ttl=8, params={"dates": date_str}, timeout=6)
    if not data:
        return []
    games = []
    for ev in data.get("events", []):
        status_type = ev.get("status", {}).get("type", {})
        comp = (ev.get("competitions") or [{}])[0]
        competitors = comp.get("competitors", [])
        if len(competitors) < 2:
            continue
        away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
        home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
        away = norm_team(away_c.get("team", {}).get("abbreviation", "???"))
        home = norm_team(home_c.get("team", {}).get("abbreviation", "???"))

        odds = None
        olist = comp.get("odds") or []
        if olist:
            o = olist[0]
            fav, mag = parse_fav_spread(o.get("details"))
            home_spread = None
            if mag is not None:
                home_spread = 0.0 if fav is None else (-mag if fav == home else mag)
            odds = {"details": o.get("details"), "total": o.get("overUnder"),
                    "home_spread": home_spread, "provider": (o.get("provider") or {}).get("name"),
                    "home_ml": _parse_ml(o, "home"), "away_ml": _parse_ml(o, "away")}
        games.append({
            "id": str(ev.get("id")),
            "away_team": away, "home_team": home,
            "status": status_type.get("shortDetail", status_type.get("detail", "TBA")),
            "state": status_type.get("state", "pre"),
            "start": ev.get("date"),
            "away_score": i(away_c.get("score")), "home_score": i(home_c.get("score")),
            "odds": odds,
        })
    return games


def _player_row(a: dict, labels: list) -> dict:
    ath = a.get("athlete", {}) or {}
    stats = a.get("stats", []) or []
    row = dict(zip(labels, stats))
    name = ath.get("displayName") or ath.get("shortName") or "Unknown"
    key = norm_name(name)
    dnp = bool(a.get("didNotPlay")) or not stats
    return {
        "id": NAME_INDEX.get(key, ""), "espn_id": str(ath.get("id", "")), "key": key, "name": name,
        "pos": (ath.get("position") or {}).get("abbreviation", ""),
        "starter": bool(a.get("starter")), "dnp": dnp, "reason": a.get("reason", "") if dnp else "",
        "min": i(row.get("MIN")), "pts": i(row.get("PTS")), "reb": i(row.get("REB")), "ast": i(row.get("AST")),
        "stl": i(row.get("STL")), "blk": i(row.get("BLK")), "tov": i(row.get("TO")),
        "oreb": i(row.get("OREB")), "dreb": i(row.get("DREB")), "pf": i(row.get("PF")),
        "fg": row.get("FG", "0-0").replace("-", "/"), "fg3": row.get("3PT", "0-0").replace("-", "/"),
        "ft": row.get("FT", "0-0").replace("-", "/"), "pm": row.get("+/-", ""),
    }


def fetch_espn_summary(game_id: str, ttl=8):
    return cached_get(f"{ESPN_BASE}/summary", ttl=ttl, params={"event": game_id})


def fetch_espn_boxscore(game_id: str):
    data = fetch_espn_summary(game_id, ttl=6)
    if not data:
        return None
    comp = (data.get("header", {}).get("competitions") or [{}])[0]
    status_type = comp.get("status", {}).get("type", {})
    by_id = {}
    for c in comp.get("competitors", []):
        by_id[str(c.get("id") or c.get("team", {}).get("id"))] = {"side": c.get("homeAway"), "score": i(c.get("score"))}
    teams = []
    for idx, t in enumerate(data.get("boxscore", {}).get("players", [])):
        team = t.get("team", {}) or {}
        info = by_id.get(str(team.get("id")), {})
        groups = t.get("statistics", []) or []
        if not groups:
            continue
        g = groups[0]
        labels = g.get("labels") or g.get("names") or []
        players = [_player_row(a, labels) for a in g.get("athletes", [])]
        players.sort(key=lambda p: (p["dnp"], not p["starter"], -p["min"]))
        totals = dict(zip(labels, g.get("totals", []) or []))
        teams.append({
            "abbr": norm_team(team.get("abbreviation")),
            "side": info.get("side") or ("away" if idx == 0 else "home"),
            "score": info.get("score", 0), "players": players,
            "totals": {"pts": i(totals.get("PTS")), "reb": i(totals.get("REB")), "ast": i(totals.get("AST")),
                       "fg": str(totals.get("FG", "")).replace("-", "/"),
                       "fg3": str(totals.get("3PT", "")).replace("-", "/"),
                       "ft": str(totals.get("FT", "")).replace("-", "/")},
        })
    teams.sort(key=lambda t: 0 if t["side"] == "away" else 1)
    return {"source": "espn", "available": any(t["players"] for t in teams),
            "state": status_type.get("state", "pre"),
            "status": status_type.get("shortDetail", status_type.get("detail", "")), "teams": teams}


def fetch_espn_roster(team: str):
    """Current roster from ESPN (includes new signings and trades)."""
    slug = ESPN_SLUG.get(team, team.lower())
    data = cached_get(f"{ESPN_BASE}/teams/{slug}/roster", ttl=6 * 3600)
    if not data:
        return []
    raw = data.get("athletes", []) or []
    flat = []
    for a in raw:
        if isinstance(a, dict) and "items" in a:
            flat.extend(a["items"])
        else:
            flat.append(a)
    out = []
    for a in flat:
        name = a.get("displayName") or a.get("fullName")
        if name:
            out.append({"name": name, "espn_id": str(a.get("id", "")),
                        "pos": (a.get("position") or {}).get("abbreviation", ""),
                        "jersey": a.get("jersey", "")})
    return out


def classify_injury(status, fantasy):
    """-> 'Injured' | 'Questionable' | 'Active'"""
    s = f"{status or ''} {fantasy or ''}".lower()
    if "probable" in s:
        return "Active"
    if "out" in s or "suspen" in s or "ofs" in s:
        return "Injured"
    return "Questionable"   # day-to-day, questionable, doubtful, GTD ...


def fetch_injuries():
    """norm_name -> {label, status, detail}. Empty dict if the feed is unreachable."""
    data = cached_get(f"{ESPN_BASE}/injuries", ttl=600)
    out = {}
    if not data:
        return out
    for team in data.get("injuries", []):
        for inj in team.get("injuries", []):
            ath = inj.get("athlete", {}) or {}
            name = ath.get("displayName")
            if not name:
                continue
            det = inj.get("details", {}) or {}
            fant = det.get("fantasyStatus", {}) or {}
            status = inj.get("status")
            label = classify_injury(status, fant.get("abbreviation") or fant.get("description"))
            detail = " ".join(x for x in [det.get("type"), det.get("detail")] if x).strip() or (inj.get("shortComment") or "")
            out[norm_name(name)] = {"label": label, "status": status or "", "detail": detail[:120]}
    return out


# ===================================================================
# Rosters (ESPN current roster + injury status, joined to your dataset)
# ===================================================================
def _roster_player(pid, name, team, pos, espn_id, key, inj):
    rec = RECENT.loc[int(pid)] if (pid and not RECENT.empty and int(pid) in RECENT.index) else None
    status = inj.get(key)
    return {
        "id": str(pid) if pid else "", "espn_id": espn_id, "key": key, "name": name, "team": team,
        "position": pos, "in_dataset": bool(pid),
        "min": round(f(rec["minutes"]), 1) if rec is not None and "minutes" in rec else 0.0,
        "ppg": round(f(rec["pts"]), 1) if rec is not None and "pts" in rec else 0.0,
        "rpg": round(f(rec["reb"]), 1) if rec is not None and "reb" in rec else 0.0,
        "apg": round(f(rec["ast"]), 1) if rec is not None and "ast" in rec else 0.0,
        "status": status["label"] if status else "Active",
        "status_detail": (f"{status['status']}: {status['detail']}".strip(": ") if status else ""),
    }


def get_roster_players(team: str):
    team = norm_team(team)
    inj = fetch_injuries()
    espn = fetch_espn_roster(team)
    players, source = [], "none"
    if espn:
        source = "espn"
        for a in espn:
            key = norm_name(a["name"])
            players.append(_roster_player(NAME_INDEX.get(key, ""), a["name"], team, a["pos"], a["espn_id"], key, inj))
    elif not LATEST.empty:
        source = "dataset"
        cutoff = df["game_date"].max() - pd.Timedelta(days=150)
        cur = LATEST[(LATEST["team_abbreviation"] == team) & (LATEST["game_date"] >= cutoff)]
        for _, row in cur.iterrows():
            name = row.get("player_name", "Unknown")
            players.append(_roster_player(int(row["person_id"]), name, team, "", "", norm_name(name), inj))
    players.sort(key=lambda p: (not p["in_dataset"], -p["min"], p["name"]))
    return players, source, bool(inj)


# ===================================================================
# Who is on the court right now (live games only) - ESPN only
# ===================================================================
def espn_oncourt(game_id: str):
    """Rebuild the lineup from starters + substitution plays."""
    data = fetch_espn_summary(game_id, ttl=6)
    if not data:
        return None
    team_of, name_to_id, id_to_name, on = {}, {}, {}, {}
    for t in data.get("boxscore", {}).get("players", []):
        abbr = norm_team((t.get("team") or {}).get("abbreviation"))
        on.setdefault(abbr, set())
        for g in t.get("statistics", [])[:1]:
            for a in g.get("athletes", []):
                ath = a.get("athlete", {}) or {}
                eid, nm = str(ath.get("id", "")), ath.get("displayName", "")
                team_of[eid] = abbr
                name_to_id[norm_name(nm)] = eid
                id_to_name[eid] = norm_name(nm)
                if a.get("starter"):
                    on[abbr].add(eid)
    pat = re.compile(r"^(.*?)\s+enters the game for\s+(.*?)\.?$", re.I)
    for p in data.get("plays", []) or []:
        m = pat.match(str(p.get("text", "")).strip())
        if not m:
            continue
        pin, pout = name_to_id.get(norm_name(m.group(1))), name_to_id.get(norm_name(m.group(2)))
        team = team_of.get(pin) or team_of.get(pout)
        if team:
            if pout:
                on[team].discard(pout)
            if pin:
                on[team].add(pin)
    if not on or any(len(v) != 5 for v in on.values()):
        return None
    ids = [e for v in on.values() for e in v]
    return {"available": True, "source": "espn", "ids": [], "espn_ids": ids,
            "names": [id_to_name.get(e, "") for e in ids], "counts": {k: len(v) for k, v in on.items()}}


# ===================================================================
# Dataset fallbacks (when ESPN has nothing for a date)
# ===================================================================
def find_slate(target: date, max_days: int = 7):
    """Nearest date with NBA games: looks ahead for today/future dates, back for past ones.
    Returns (date_found, games). Off days (Thanksgiving, All-Star break) show the next real slate."""
    step = -1 if target < date.today() else 1
    for k in range(max_days + 1):
        d = target + timedelta(days=step * k)
        games = fetch_espn_scoreboard(d.strftime("%Y%m%d"))
        if games:
            return d, games
    return target, []


def _parse_ymd(s: str) -> date:
    s = s.replace("-", "")
    try:
        return datetime.strptime(s, "%Y%m%d").date()
    except Exception:
        return date.today()


def get_csv_fallback_schedule():
    if df.empty or "team_abbreviation" not in df.columns or "game_date" not in df.columns:
        return []
    latest_date = df["game_date"].max()
    latest_df = df[df["game_date"] == latest_date]
    team_scores = latest_df.groupby("team_abbreviation")["pts"].sum().to_dict() if "pts" in df.columns else {}
    if "_opp" not in latest_df.columns:
        return []
    cols = ["team_abbreviation", "_opp"] + (["matchup"] if "matchup" in latest_df.columns else [])
    pairs = latest_df[cols].drop_duplicates()
    seen, games = set(), []
    for idx, row in pairs.iterrows():
        t, o = str(row["team_abbreviation"]), str(row["_opp"])
        key = tuple(sorted([t, o]))
        if key in seen or len(t) < 2 or len(o) < 2:
            continue
        seen.add(key)
        is_away = "@" in str(row.get("matchup", ""))
        away, home = (t, o) if is_away else (o, t)
        games.append({
            "id": f"csv_{idx}", "away_team": away, "home_team": home, "status": "Final (dataset)", "state": "post",
            "start": None, "away_score": int(team_scores.get(away, 0)), "home_score": int(team_scores.get(home, 0)),
            "fallback": True, "game_date": latest_date.strftime("%b %d, %Y"), "odds": None,
        })
    return games[:8]


def csv_boxscore(away: str, home: str):
    if df.empty or "game_date" not in df.columns:
        return None
    day = df["game_date"].max()
    sub = df[(df["game_date"] == day) & (df["team_abbreviation"].isin([away, home]))]
    if sub.empty:
        return None
    teams = []
    for side, abbr in (("away", away), ("home", home)):
        rows = sub[sub["team_abbreviation"] == abbr]
        if "minutes" in rows.columns:
            rows = rows.sort_values("minutes", ascending=False)
        players = []
        for _, r in rows.iterrows():
            name = r.get("player_name", "Player")
            players.append({
                "id": str(int(r["person_id"])), "espn_id": "", "key": norm_name(name), "name": name,
                "pos": "", "starter": False, "dnp": False, "reason": "",
                "min": i(r.get("minutes")), "pts": i(r.get("pts")), "reb": i(r.get("reb")), "ast": i(r.get("ast")),
                "stl": i(r.get("stl")), "blk": i(r.get("blk")), "tov": i(r.get("tov")),
                "fg": f"{i(r.get('fgm'))}/{i(r.get('fga'))}", "fg3": f"{i(r.get('fg3m'))}/{i(r.get('fg3a'))}",
                "ft": f"{i(r.get('ftm'))}/{i(r.get('fta'))}",
                "pm": str(i(r.get("plus_minus"))) if "plus_minus" in rows.columns else "",
            })
        teams.append({"abbr": abbr, "side": side, "score": sum(p["pts"] for p in players), "players": players,
                      "totals": {"pts": sum(p["pts"] for p in players), "reb": sum(p["reb"] for p in players),
                                 "ast": sum(p["ast"] for p in players), "fg": "", "fg3": "", "ft": ""}})
    return {"source": "dataset", "available": True, "state": "post",
            "status": f"Final (dataset, {day.strftime('%b %d, %Y')})", "teams": teams}


# ===================================================================
# PROJECTION ENGINE
#   1. recent form:      last-10 average (their performance)
#   2. vs this team:     average of their last 5 games vs THIS opponent, weighted by sample size
#                        w = min(0.5, n / (n + 4))   (so Brunson vs TOR != Brunson vs SAS)
#   3. opponent defense: how many pts / reb / ast that team allows vs the league (recent-weighted,
#                        so a defense that's heating up counts more), clipped to +-12%
#   4. opponent heat:    is their recent game environment faster/slower than their season (+-3%)
#   5. your ML model:    blended 50/50 with the formula when src.predict is running
# ===================================================================
STATS = ["pts", "reb", "ast"]
H2H_GAMES = 5
ML_WEIGHT = 0.5
STD_FLOOR = {"pts": 3.0, "reb": 1.2, "ast": 1.0}


def _mean(d: pd.DataFrame, c: str) -> float:
    if c not in d.columns or d.empty:
        return 0.0
    return f(pd.to_numeric(d[c], errors="coerce").mean())


@lru_cache(maxsize=4096)
def build_projection(pid: int, opponent: str):
    if df.empty:
        return None
    pdf = df[df["person_id"] == pid].sort_values("game_date")
    if pdf.empty:
        return None
    l10, l15 = pdf.tail(10), pdf.tail(15)
    h2h = pdf[pdf["_opp"] == opponent].tail(H2H_GAMES) if "_opp" in pdf.columns else pdf.iloc[0:0]
    n = len(h2h)
    w = min(0.5, n / (n + 4.0)) if n else 0.0
    prof = TEAM_PROFILES.get(opponent)
    heat = prof["heat_mult"] if prof else 1.0

    ml, ml_error = None, None
    if HAS_PREDICT_SRC and factors:
        try:
            ml = project_next(pdf, opponent, factors, alpha=0.2, k=15, beta=0.3)
        except Exception as e:
            ml_error = f"{type(e).__name__}: {e}"
            print(f"project_next failed for {pid} vs {opponent}: {ml_error}")
    else:
        ml_error = MODEL_INIT_ERROR or PREDICT_IMPORT_ERROR or "ML predictor not loaded"

    proj, std = {}, {}
    for st in STATS:
        l10m = _mean(l10, st)
        h2hm = _mean(h2h, st) if n else None
        defm = prof["def"][st] if prof else 1.0
        formula = (l10m * (1 - w) * defm + (h2hm * w if n else 0.0)) * heat
        mlv = f(ml[st]["pred"]) if ml else None
        final = formula if mlv is None else ML_WEIGHT * mlv + (1 - ML_WEIGHT) * formula
        proj[st] = {"pred": round(final, 1), "last10": round(l10m, 1),
                    "vs": round(h2hm, 1) if h2hm is not None else None,
                    "formula": round(formula, 1), "ml": round(mlv, 1) if mlv is not None else None,
                    "def_mult": round(defm, 3)}
        s = f(pd.to_numeric(l15[st], errors="coerce").std()) if st in l15.columns else 0.0
        std[st] = max(STD_FLOOR[st], s)

    min_l10 = _mean(l10, "minutes")
    min_ml = f(ml["minutes"]) if ml else None
    minutes = min_l10 if min_ml is None else 0.5 * min_ml + 0.5 * min_l10
    proj["minutes"] = round(minutes, 1)

    return {
        "projections": proj, "std": std,
        "source": "blend" if ml else "formula", "model_error": ml_error if not ml else None,
        "breakdown": {
            "h2h_games": n, "h2h_weight": round(w, 2),
            "def_mult": {st: proj[st]["def_mult"] for st in STATS},
            "heat_mult": heat, "ml_weight": ML_WEIGHT if ml else 0.0, "ml_available": bool(ml),
            "opp": ({"abbr": opponent, **prof} if prof else None),
        },
    }


def _game_rows(g: pd.DataFrame):
    rows = []
    for _, r in g.sort_values("game_date", ascending=False).iterrows():
        if "wl" in g.columns and pd.notnull(r.get("wl")):
            win = str(r.get("wl")).upper().startswith("W")
        elif "plus_minus" in g.columns and pd.notnull(r.get("plus_minus")):
            win = f(r.get("plus_minus")) > 0
        else:
            win = None
        opp = str(r.get("_opp", "") or "")
        mu = str(r.get("matchup", "") or "")
        rows.append({
            "date": r["game_date"].strftime("%b %d, %Y") if pd.notnull(r.get("game_date")) else "N/A",
            "short": r["game_date"].strftime("%m/%d") if pd.notnull(r.get("game_date")) else "",
            "matchup": mu or (f"vs {opp}" if opp else ""),
            "opp": opp, "home": ("@" not in mu) if mu else None, "win": win,
            "min": i(r.get("minutes")), "pts": i(r.get("pts")), "reb": i(r.get("reb")), "ast": i(r.get("ast")),
            "fg": f"{i(r.get('fgm'))}/{i(r.get('fga'))}", "fg3": f"{i(r.get('fg3m'))}/{i(r.get('fg3a'))}",
            "ft": f"{i(r.get('ftm'))}/{i(r.get('fta'))}",
        })
    return rows


# ===================================================================
# MARKET (player props from The Odds API) + our own line-movement history
# ===================================================================
MARKET_FILE = ROOT / "data" / "market_history.json"
MARKET_HISTORY = {}
try:
    if MARKET_FILE.exists():
        MARKET_HISTORY = json.loads(MARKET_FILE.read_text())
except Exception:
    MARKET_HISTORY = {}


def record_line(pid, stat, line):
    key = f"{pid}|{stat}|{date.today().isoformat()}"     # one history per player/stat/day
    hist = MARKET_HISTORY.setdefault(key, [])
    now = datetime.utcnow().isoformat(timespec="seconds")
    if not hist or hist[-1]["line"] != line:
        hist.append({"t": now, "line": line})
        try:
            MARKET_FILE.parent.mkdir(parents=True, exist_ok=True)
            MARKET_FILE.write_text(json.dumps(MARKET_HISTORY))
        except Exception:
            pass
    return hist[-40:]


def american_to_prob(a):
    a = f(a, None)
    if a is None:
        return None
    return 100 / (a + 100) if a > 0 else (-a) / (-a + 100)


def odds_get(path, params, ttl):
    return cached_get(f"https://api.the-odds-api.com/v4{path}", ttl=ttl, params={**params, "apiKey": ODDS_API_KEY})


def find_odds_event(team, opp):
    events = odds_get("/sports/basketball_nba/events", {}, 300) or []
    want = {team, opp}
    for ev in events:
        a = NAME_TO_ABBR.get(str(ev.get("away_team", "")).lower())
        h = NAME_TO_ABBR.get(str(ev.get("home_team", "")).lower())
        if {a, h} == want:
            return ev
    return None


@lru_cache(maxsize=1)
def _empty():
    return None


def get_market(pid: int, opponent: str):
    row = LATEST[LATEST["person_id"] == pid] if not LATEST.empty else pd.DataFrame()
    if row.empty:
        return {"available": False, "reason": "unknown_player"}
    name, team = str(row.iloc[0]["player_name"]), str(row.iloc[0]["team_abbreviation"])
    if not ODDS_API_KEY:
        return {"available": False, "reason": "no_api_key"}
    ev = find_odds_event(team, opponent)
    if not ev:
        return {"available": False, "reason": "no_event"}
    props = odds_get(f"/sports/basketball_nba/events/{ev['id']}/odds",
                     {"regions": "us", "markets": "player_points,player_rebounds,player_assists", "oddsFormat": "american"}, 120)
    if not props:
        return {"available": False, "reason": "no_props"}
    pr = build_projection(pid, opponent)
    key = norm_name(name)
    lines = {}
    for stat, mk in (("pts", "player_points"), ("reb", "player_rebounds"), ("ast", "player_assists")):
        entries = []
        for bk in props.get("bookmakers", []):
            for m in bk.get("markets", []):
                if m.get("key") != mk:
                    continue
                outs = m.get("outcomes", [])
                over = next((o for o in outs if o.get("name") == "Over" and norm_name(o.get("description", "")) == key), None)
                under = next((o for o in outs if o.get("name") == "Under" and norm_name(o.get("description", "")) == key), None)
                if over and over.get("point") is not None:
                    entries.append({"book": bk.get("title"), "line": over["point"], "over": over.get("price"),
                                    "under": under.get("price") if under else None})
        if not entries:
            continue
        cons = float(np.median([e["line"] for e in entries]))
        pick = min(entries, key=lambda e: abs(e["line"] - cons))
        po, pu = american_to_prob(pick["over"]), american_to_prob(pick["under"])
        p_over = (po / (po + pu)) if (po and pu) else po
        hist = record_line(pid, stat, cons)
        item = {"line": cons, "over": pick["over"], "under": pick["under"], "book": pick["book"],
                "p_over": round(p_over, 3) if p_over is not None else None,
                "books": sorted(entries, key=lambda e: e["line"])[:6], "history": hist,
                "open": hist[0]["line"], "move": round(cons - hist[0]["line"], 1)}
        if pr:
            sd = pr["std"][stat]
            mp = 1 - phi((cons - pr["projections"][stat]["pred"]) / sd) if sd else None
            item["model_p_over"] = round(mp, 3) if mp is not None else None
            item["edge"] = round(mp - p_over, 3) if (mp is not None and p_over is not None) else None
        lines[stat] = item
    return {"available": bool(lines), "reason": None if lines else "player_not_listed", "provider": "the-odds-api",
            "event": {"away": ev.get("away_team"), "home": ev.get("home_team"), "start": ev.get("commence_time")},
            "lines": lines}


# ===================================================================
# GAME SIMULATION (Monte Carlo)
#   every player: projected pts/reb/ast (formula + ML + opponent) scaled so minutes total 240,
#   shared game-pace noise, team-level hot/cold noise, per-player noise from their own game-to-game spread,
#   availability (Questionable plays ~70% of sims, Injured sits). Ties go to overtime.
# ===================================================================
def _sim_rows(team, opp):
    players, source, _ = get_roster_players(team)
    rows = []
    for p in players:
        if not p["id"] or p["status"] == "Injured" or p["min"] < 8:
            continue
        pr = build_projection(int(p["id"]), opp)
        if pr:
            rows.append((p, pr))
    return rows


LEAGUE_TOTAL = 224.0
try:
    if not df.empty and {"pts", "team_abbreviation", "game_date"}.issubset(df.columns):
        _tg = df.groupby(["team_abbreviation", "game_date"])["pts"].sum()
        _tg = _tg[_tg.index.get_level_values(1) >= df["game_date"].max() - pd.Timedelta(days=400)]
        _v = 2 * float(_tg.mean())
        if 195 <= _v <= 250:
            LEAGUE_TOTAL = round(_v, 1)
except Exception:
    pass

# Calibration constants (real NBA game margins have a standard deviation of ~12 points)
HCA = 2.5               # home-court advantage, points
MARGIN_SD = 12.0
TOTAL_SD = 16.0
MAX_MEAN_MARGIN = 17.0  # nobody is a bigger favorite than this on average -> win prob never below ~8%
MODEL_MARGIN_TRUST = 0.5  # raw player-sum margins are noisy, shrink them hard
MODEL_VS_MARKET = 0.35    # when a spread exists, 35% model / 65% market


def simulate_game(away: str, home: str, n: int = 3000, home_spread: Optional[float] = None, total: Optional[float] = None):
    """
    1. simulate every player (projection + minutes + availability + noise) -> raw team scores
    2. CALIBRATE: shrink the raw margin toward even (+ home court), blend with the market spread if we have it,
       and re-draw the spread of outcomes at real-NBA volatility (~12 pts). Same for the total.
    3. rescale player points so they add up to the calibrated team scores
    """
    rng = np.random.default_rng()
    away, home = norm_team(away), norm_team(home)
    sides = {"away": _sim_rows(away, home), "home": _sim_rows(home, away)}
    if not sides["away"] or not sides["home"]:
        return {"error": "Not enough player data for one of the teams to simulate this game."}

    g_game = rng.normal(1, 0.04, (n, 1))
    results, played = {}, {}
    for side in ("away", "home"):
        rows = sides[side]
        k = len(rows)
        mins = np.array([r[1]["projections"]["minutes"] for r in rows])
        ap = np.array([1.0 if r[0]["status"] == "Active" else 0.7 for r in rows])
        avail = rng.random((n, k)) < ap
        tot = (avail * mins).sum(axis=1, keepdims=True)
        scale = np.clip(240.0 / np.maximum(tot, 1.0), 0.85, 1.15)
        g_team = rng.normal(1, 0.05, (n, 1))
        vals = {}
        for st in STATS:
            mu = np.array([r[1]["projections"][st]["pred"] for r in rows])
            sd = np.array([r[1]["std"][st] for r in rows])
            noise = rng.normal(0, 1, (n, k)) * (0.4 * sd)
            vals[st] = np.maximum(0, mu * scale * g_game * g_team + noise) * avail
        results[side], played[side] = vals, avail

    a_raw = results["away"]["pts"].sum(axis=1)
    h_raw = results["home"]["pts"].sum(axis=1)
    raw_margin, raw_total = h_raw - a_raw, h_raw + a_raw
    rm, rs = float(raw_margin.mean()), max(float(raw_margin.std()), 1e-6)
    rt, ts = float(raw_total.mean()), max(float(raw_total.std()), 1e-6)

    model_m = MODEL_MARGIN_TRUST * rm + HCA
    market_used = home_spread is not None
    mean_m = (MODEL_VS_MARKET * model_m + (1 - MODEL_VS_MARKET) * (-home_spread)) if market_used else model_m
    mean_m = float(np.clip(mean_m, -MAX_MEAN_MARGIN, MAX_MEAN_MARGIN))
    model_t = 0.5 * rt + 0.5 * LEAGUE_TOTAL
    mean_t = (0.4 * model_t + 0.6 * total) if total is not None else model_t
    mean_t = float(np.clip(mean_t, LEAGUE_TOTAL - 22, LEAGUE_TOTAL + 22))

    margin = np.round(mean_m + (raw_margin - rm) / rs * MARGIN_SD)
    totals = np.round(mean_t + (raw_total - rt) / ts * TOTAL_SD)
    margin = np.where(margin == 0, rng.choice([-1, 1], n), margin)      # ties -> overtime coin flip
    h_pts, a_pts = (totals + margin) / 2, (totals - margin) / 2

    for side, tgt, raw in (("away", float(a_pts.mean()), float(a_raw.mean())), ("home", float(h_pts.mean()), float(h_raw.mean()))):
        if raw > 0:
            results[side]["pts"] = results[side]["pts"] * (tgt / raw)

    def q(x, p):
        return round(float(np.percentile(x, p)), 1)

    edges = list(range(-30, 31, 3))
    hist, _e = np.histogram(np.clip(margin, -29.9, 29.9), bins=edges)
    out = {
        "n": n, "away": {"abbr": away, "mean": q(a_pts, 50), "p10": q(a_pts, 10), "p90": q(a_pts, 90)},
        "home": {"abbr": home, "mean": q(h_pts, 50), "p10": q(h_pts, 10), "p90": q(h_pts, 90)},
        "win_prob": {"away": round(float((margin < 0).mean()), 3), "home": round(float((margin > 0).mean()), 3)},
        "margin": {"mean": round(float(margin.mean()), 1), "std": round(float(margin.std()), 1)},
        "total": {"mean": round(float(totals.mean()), 1), "p10": q(totals, 10), "p90": q(totals, 90)},
        "hist": {"edges": edges, "probs": [round(float(x) / n, 4) for x in hist]},
        "calibration": {"raw_margin": round(rm, 1), "final_margin": round(mean_m, 1), "market_used": market_used, "margin_sd": MARGIN_SD},
        "market": None, "players": {},
    }
    if home_spread is not None or total is not None:
        mk = {"home_spread": home_spread, "total": total}
        if home_spread is not None:
            mk["home_cover"] = round(float((margin + home_spread > 0).mean()), 3)
        if total is not None:
            mk["over"] = round(float((totals > total).mean()), 3)
        out["market"] = mk
    for side in ("away", "home"):
        lst = []
        for j, (p, pr) in enumerate(sides[side]):
            m = played[side][:, j]
            if m.sum() == 0:
                continue
            d = {"id": p["id"], "name": p["name"], "status": p["status"], "play_prob": round(float(m.mean()), 2)}
            for st in STATS:
                v = results[side][st][:, j][m]
                d[st] = round(float(v.mean()), 1)
                d[f"{st}_p10"], d[f"{st}_p90"] = q(v, 10), q(v, 90)
            lst.append(d)
        lst.sort(key=lambda x: -x["pts"])
        out["players"][side] = lst[:10]
    return out


# ===================================================================
# FORM (Hollinger Game Score) + DAILY POWER SCORE
#   form  = 0.7*(avg of last 10) + 0.3*(avg of last 3)  -> 0-99
#   daily = 0.5*form + 0.5*(today's projected production vs TONIGHT's opponent) -> changes every slate
# ===================================================================
GS_CEILING = 32.0


def _col(d, name):
    return pd.to_numeric(d[name], errors="coerce").fillna(0) if name in d.columns else 0


def compute_form():
    if df.empty or "pts" not in df.columns or "game_date" not in df.columns:
        return {}
    end = df["game_date"].max()
    win = df[df["game_date"] >= end - pd.Timedelta(days=60)]
    g = win.groupby("person_id").tail(10).copy()
    if g.empty:
        return {}
    reb_term = (0.7 * _col(g, "oreb") + 0.3 * _col(g, "dreb")) if ("oreb" in g.columns and "dreb" in g.columns) else 0.5 * _col(g, "reb")
    g["gs"] = (_col(g, "pts") + 0.4 * _col(g, "fgm") - 0.7 * _col(g, "fga") - 0.4 * (_col(g, "fta") - _col(g, "ftm"))
               + reb_term + _col(g, "stl") + 0.7 * _col(g, "ast") + 0.7 * _col(g, "blk") - 0.4 * _col(g, "pf") - _col(g, "tov"))
    out = {}
    for pid, p in g.groupby("person_id"):
        p = p.sort_values("game_date")
        if len(p) < 5 or p["game_date"].max() < end - pd.Timedelta(days=14):
            continue
        if "minutes" in p.columns and f(p["minutes"].mean()) < 15:
            continue
        gs10, gs3 = float(p["gs"].mean()), float(p["gs"].tail(3).mean())
        delta = gs3 - gs10
        out[int(pid)] = {
            "form": max(0.0, min(99.0, (0.7 * gs10 + 0.3 * gs3) / GS_CEILING * 100)),
            "trend": "up" if delta > 3 else ("down" if delta < -3 else "flat"),
            "ppg": round(f(p["pts"].mean()), 1),
        }
    return out


FORM = {}
try:
    FORM = compute_form()
except Exception as e:
    print(f"Form error: {e}")

_POWER_CACHE = {}


def power_for_date(date_str: str, limit: int):
    cache_key = (date_str, limit)
    hit = _POWER_CACHE.get(cache_key)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    found, games = find_slate(_parse_ymd(date_str))
    fallback = False
    if games:
        date_str = found.strftime("%Y%m%d")
    else:
        games, fallback = get_csv_fallback_schedule(), True
    matchups = {}
    for g in games:
        matchups[g["away_team"]] = (g["home_team"], False)
        matchups[g["home_team"]] = (g["away_team"], True)
    cands = []
    for team, (opp, is_home) in matchups.items():
        players, _src, _ok = get_roster_players(team)
        for p in players:
            if not p["id"] or p["status"] == "Injured" or p["min"] < 18:
                continue
            fm = FORM.get(int(p["id"]))
            pr = build_projection(int(p["id"]), opp)
            if not fm or not pr:
                continue
            pj = pr["projections"]
            value = pj["pts"]["pred"] + 1.2 * pj["reb"]["pred"] + 1.5 * pj["ast"]["pred"]
            power = 0.5 * fm["form"] + 0.5 * max(0.0, min(99.0, value / 60 * 100))
            if p["status"] == "Questionable":
                power *= 0.9
            cands.append({
                "id": p["id"], "name": p["name"], "team": team, "opp": opp, "home": is_home,
                "power": round(power, 1), "trend": fm["trend"], "status": p["status"],
                "proj": {"pts": pj["pts"]["pred"], "reb": pj["reb"]["pred"], "ast": pj["ast"]["pred"]},
                "ppg": fm["ppg"],
            })
    cands.sort(key=lambda x: -x["power"])
    result = {"date": date_str, "games": len(games), "fallback": fallback, "players": cands[:limit]}
    _POWER_CACHE[cache_key] = (time.time(), result)
    return result


# ===================================================================
# API ENDPOINTS
# ===================================================================
@app.get("/", include_in_schema=False)
def root():
    """The API has no home page; send visitors to the interactive docs instead of a 404."""
    return RedirectResponse(url="/docs")


@app.get("/api/health")
def health():
    """Open http://localhost:8000/api/health to see what's wired up."""
    inj = fetch_injuries()
    return {
        "dataset": DATASET_NAME, "rows": int(len(df)),
        "latest_game_date": df["game_date"].max().strftime("%Y-%m-%d") if not df.empty and "game_date" in df.columns else None,
        "players_indexed": len(NAME_INDEX),
        "ml_predictor_live": bool(HAS_PREDICT_SRC and factors),
        "opponent_factors": len(factors),
        "predict_import_error": PREDICT_IMPORT_ERROR, "model_init_error": MODEL_INIT_ERROR,
        "team_profiles": len(TEAM_PROFILES),
        "opponent_column_found": bool(not df.empty and (df["_opp"] != "").mean() > 0.5) if "_opp" in df.columns else False,
        "market_api_key_set": bool(ODDS_API_KEY),
        "injury_feed_players": len(inj),
        "columns": list(df.columns)[:80],
        "teams_found": sorted(df["team_abbreviation"].replace("", np.nan).dropna().unique().tolist()) if "team_abbreviation" in df.columns else [],
        "players_without_team": int((LATEST["team_abbreviation"] == "").sum()) if not LATEST.empty else None,
    }


@app.get("/api/schedule")
def get_schedule(day: str = "today", custom_date: Optional[str] = None):
    if custom_date:
        try:
            target = datetime.strptime(custom_date, "%Y-%m-%d").date()
        except Exception:
            target = date.today()
    else:
        target = date.today()
        if day == "yesterday":
            target -= timedelta(days=1)
        elif day == "tomorrow":
            target += timedelta(days=1)
    found, games = find_slate(target)
    for g in games:
        g["date"] = found.isoformat()
        if found != target:
            g["shifted_from"] = target.isoformat()
    return games or get_csv_fallback_schedule()


@app.get("/api/game-details/{game_id}")
def get_game_details(game_id: str, away: str = "", home: str = ""):
    away, home = norm_team(away), norm_team(home)
    if not game_id.startswith("csv_"):
        result = fetch_espn_boxscore(game_id)
        if result:
            return result
    result = csv_boxscore(away, home) if away and home else None
    return result or {"source": "none", "available": False, "state": "pre", "status": "", "teams": []}


@app.get("/api/oncourt")
def get_oncourt(away: str, home: str, game_id: str = ""):
    away, home = norm_team(away), norm_team(home)
    res = espn_oncourt(game_id) if game_id and not game_id.startswith("csv_") else None
    return res or {"available": False, "ids": [], "espn_ids": [], "names": []}


@app.get("/api/teams")
def get_teams():
    if df.empty or "team_abbreviation" not in df.columns:
        return NBA_TEAMS
    have = set(df["team_abbreviation"].dropna().unique().tolist())
    return [t for t in NBA_TEAMS if t in have] or NBA_TEAMS


@app.get("/api/roster/{team}")
def get_roster(team: str):
    players, source, inj_ok = get_roster_players(team)
    return {"team": norm_team(team), "source": source, "injuries_ok": inj_ok, "players": players}


@app.get("/api/search")
def search_players(q: str = Query("", min_length=1)):
    if LATEST.empty or not q:
        return []
    matched = LATEST[LATEST["player_name"].astype(str).str.contains(q.strip(), case=False, na=False, regex=False)]
    matched = matched.sort_values("game_date", ascending=False).head(8)
    return [{"id": str(int(r["person_id"])), "name": r["player_name"], "team": r["team_abbreviation"], "position": "Player"}
            for _, r in matched.iterrows()]


@app.get("/api/player-stats")
def get_player_stats(person_id: str, opponent: str):
    if df.empty:
        return {"error": "Dataset empty"}
    opponent = norm_team(opponent)
    try:
        pid = int(float(person_id))
    except Exception:
        return {"error": "Invalid player ID"}
    pdf = df[df["person_id"] == pid].sort_values("game_date")
    if pdf.empty:
        return {"error": "No records found for player"}
    pr = build_projection(pid, opponent)
    last = pdf.iloc[-1]
    vs = pdf[pdf["_opp"] == opponent].tail(H2H_GAMES) if "_opp" in pdf.columns else pdf.iloc[0:0]
    return {
        "id": str(pid), "name": last.get("player_name", "Player"), "team": last.get("team_abbreviation", ""),
        "position": str(last["position"]) if "position" in pdf.columns and pd.notnull(last.get("position")) else "",
        "opponent": opponent,
        "projections": pr["projections"], "breakdown": pr["breakdown"], "std": pr["std"],
        "source": pr["source"], "model_error": pr["model_error"],
        "last_game_date": last["game_date"].strftime("%b %d, %Y") if pd.notnull(last.get("game_date")) else None,
        "recentGames": _game_rows(pdf.tail(10)),
        "vsGames": _game_rows(vs),
    }


@app.get("/api/player-summary")
def get_player_summary(person_id: str):
    """Recent averages with no opponent picked: last 5, last 10 and this season, plus the game log."""
    if df.empty:
        return {"error": "Dataset empty"}
    try:
        pid = int(float(person_id))
    except Exception:
        return {"error": "Invalid player ID"}
    pdf = df[df["person_id"] == pid].sort_values("game_date")
    if pdf.empty:
        return {"error": "No records found for player"}

    def avg(g: pd.DataFrame, label: str):
        def pct(m, a):
            made, att = g[m].sum() if m in g else 0, g[a].sum() if a in g else 0
            return float(round(100 * made / att, 1)) if att else None
        out = {"label": label, "games": int(len(g))}
        for c in ("minutes", "pts", "reb", "ast", "stl", "blk", "tov"):
            out["min" if c == "minutes" else c] = round(float(g[c].mean()), 1) if c in g and len(g) else 0.0
        out.update({"fg_pct": pct("fgm", "fga"), "fg3_pct": pct("fg3m", "fg3a"), "ft_pct": pct("ftm", "fta")})
        return out

    last_date = pdf["game_date"].max()
    season_start = date(last_date.year if last_date.month >= 7 else last_date.year - 1, 7, 1)
    season = pdf[pdf["game_date"].dt.date >= season_start]
    label = f"{season_start.year}-{str(season_start.year + 1)[-2:]} season"
    last = pdf.iloc[-1]
    return {
        "id": str(pid), "name": last.get("player_name", "Player"), "team": last.get("team_abbreviation", ""),
        "last_game_date": last_date.strftime("%b %d, %Y") if pd.notnull(last_date) else None,
        "averages": [avg(pdf.tail(5), "Last 5"), avg(pdf.tail(10), "Last 10"), avg(season, label)],
        "recentGames": _game_rows(pdf.tail(10)),
    }


@app.get("/api/market")
def market(person_id: str, opponent: str):
    try:
        return get_market(int(float(person_id)), norm_team(opponent))
    except Exception as e:
        traceback.print_exc()
        return {"available": False, "reason": f"error: {e}"}


@app.get("/api/simulate")
def simulate(away: str, home: str, n: int = 3000, home_spread: Optional[float] = None, total: Optional[float] = None):
    try:
        return simulate_game(away, home, max(500, min(n, 10000)), home_spread, total)
    except Exception as e:
        traceback.print_exc()
        return {"error": f"Simulation failed: {e}"}


@app.get("/api/power-scores")
def get_power_scores(date: Optional[str] = None, limit: int = 12):
    d = (date or datetime.now().strftime("%Y-%m-%d")).replace("-", "")
    return power_for_date(d, max(1, min(limit, 30)))


# ===================================================================
# DAILY LEADERS: who actually played best on a given day (real box scores)
# ===================================================================
def _made_att(v):
    try:
        m, a = str(v).replace("-", "/").split("/")
        return int(float(m)), int(float(a))
    except Exception:
        return 0, 0


def game_score(p: dict) -> float:
    """John Hollinger's Game Score: one number for how good a box-score line was (~10 average, 40+ is elite)."""
    fgm, fga = (p["fgm"], p["fga"]) if "fgm" in p else _made_att(p.get("fg"))
    ftm, fta = (p["ftm"], p["fta"]) if "ftm" in p else _made_att(p.get("ft"))
    oreb, dreb = p.get("oreb", 0), p.get("dreb", 0)
    boards = 0.7 * oreb + 0.3 * dreb if (oreb or dreb) else 0.4 * p.get("reb", 0)
    return round(p["pts"] + 0.4 * fgm - 0.7 * fga - 0.4 * (fta - ftm) + boards + p.get("stl", 0)
                 + 0.7 * p.get("ast", 0) + 0.7 * p.get("blk", 0) - 0.4 * p.get("pf", 0) - p.get("tov", 0), 1)


def _leaders_from_espn(games):
    rows, started = [], 0
    for g in games:
        if g.get("state") not in ("in", "post"):
            continue
        started += 1
        box = fetch_espn_boxscore(g["id"])
        if not box:
            continue
        abbrs = [t["abbr"] for t in box["teams"]]
        for t in box["teams"]:
            opp = next((a for a in abbrs if a != t["abbr"]), "")
            for p in t["players"]:
                if p["dnp"] or p["min"] <= 0:
                    continue
                rows.append({**p, "team": t["abbr"], "opp": opp, "home": t["side"] == "home",
                             "live": box["state"] == "in", "game_status": box["status"]})
    return rows, started


def _leaders_from_dataset(day: date):
    if df.empty or "game_date" not in df.columns:
        return []
    d = df[df["game_date"].dt.date == day]
    rows = []
    for _, r in d.iterrows():
        m = f(r.get("minutes"))
        if m <= 0:
            continue
        rows.append({
            "id": str(int(r["person_id"])), "name": r.get("player_name", ""), "team": r.get("team_abbreviation", ""),
            "opp": r.get("_opp", ""), "home": "@" not in str(r.get("matchup", "")), "live": False,
            "game_status": "Final", "min": i(m), "pts": i(r.get("pts")), "reb": i(r.get("reb")),
            "ast": i(r.get("ast")), "stl": i(r.get("stl")), "blk": i(r.get("blk")), "tov": i(r.get("tov")),
            "fgm": i(r.get("fgm")), "fga": i(r.get("fga")), "ftm": i(r.get("ftm")), "fta": i(r.get("fta")),
            "fg": f"{i(r.get('fgm'))}/{i(r.get('fga'))}", "fg3": f"{i(r.get('fg3m'))}/{i(r.get('fg3a'))}",
            "ft": f"{i(r.get('ftm'))}/{i(r.get('fta'))}", "pm": str(i(r.get("plus_minus"))),
        })
    return rows


_LEADERS_CACHE = {}


@app.get("/api/daily-leaders")
def daily_leaders(day: Optional[str] = Query(None, alias="date"), limit: int = 50):
    target = _parse_ymd(day) if day else date.today()
    key = (target, limit)
    hit = _LEADERS_CACHE.get(key)
    if hit and time.time() < hit[0]:
        return hit[1]

    games = fetch_espn_scoreboard(target.strftime("%Y%m%d"))
    source = "espn"
    rows, started = _leaders_from_espn(games)
    if not games:
        rows, source = _leaders_from_dataset(target), "dataset"
        started = len({(r["team"], r["opp"]) for r in rows}) // 2

    for r in rows:
        r["gmsc"] = game_score(r)
    rows.sort(key=lambda r: (-r["gmsc"], -r["pts"]))
    rows = rows[:max(1, min(limit, 100))]
    for n, r in enumerate(rows, 1):
        r["rank"] = n
        r["proj_pts"] = None
        try:
            if r.get("id"):
                pr = build_projection(int(r["id"]), r["opp"])
                if pr:
                    r["proj_pts"] = round(pr["projections"]["pts"]["pred"], 1)
        except Exception:
            pass
        for k in ("key", "espn_id", "starter", "dnp", "reason", "fgm", "fga", "ftm", "fta", "oreb", "dreb", "pf"):
            r.pop(k, None)

    any_live = any(r["live"] for r in rows)
    if rows:
        status = "live" if any_live else "final"
    elif games:
        status = "upcoming"
    else:
        status = "none"
    result = {"date": target.isoformat(), "status": status, "source": source,
              "games_total": len(games), "games_started": started, "players": rows}
    ttl = 30 if (any_live or status == "upcoming") else 3600
    _LEADERS_CACHE[key] = (time.time() + ttl, result)
    return result


# ===================================================================
# MONEYLINE: simulate every game on a slate -> win probability, fair odds, edge vs the market
# ===================================================================
def prob_to_american(p):
    if p is None or p <= 0 or p >= 1:
        return None
    return int(round(-100 * p / (1 - p))) if p >= 0.5 else int(round(100 * (1 - p) / p))


_ML_CACHE = {}


@app.get("/api/moneyline")
def moneyline(date: Optional[str] = None):
    d = (date or datetime.now().strftime("%Y-%m-%d")).replace("-", "")
    cache_key = d
    hit = _ML_CACHE.get(cache_key)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    found, games = find_slate(_parse_ymd(d))
    fallback = False
    if games:
        d = found.strftime("%Y%m%d")
    else:
        games, fallback = get_csv_fallback_schedule(), True
    rows = []
    for g in games:
        odds = g.get("odds") or {}
        row = {"id": g["id"], "away_team": g["away_team"], "home_team": g["home_team"], "status": g["status"],
               "state": g["state"], "start": g.get("start"), "away_score": g["away_score"],
               "home_score": g["home_score"], "odds": g.get("odds")}
        try:
            sim = simulate_game(g["away_team"], g["home_team"], 1500, odds.get("home_spread"), odds.get("total"))
        except Exception as e:
            sim = {"error": str(e)}
        if sim.get("error"):
            row["error"] = sim["error"]
            rows.append(row)
            continue
        wp = sim["win_prob"]
        pick = g["home_team"] if wp["home"] >= wp["away"] else g["away_team"]
        top = max(wp.values())
        row.update({
            "win_prob": wp, "pick": pick,
            "confidence": "High" if top >= 0.72 else ("Medium" if top >= 0.60 else "Toss-up"),
            "proj_score": {"away": sim["away"]["mean"], "home": sim["home"]["mean"]},
            "fair_ml": {"away": prob_to_american(wp["away"]), "home": prob_to_american(wp["home"])},
            "model_spread": sim["margin"]["mean"], "model_total": sim["total"]["mean"],
            "market_sim": sim.get("market"),
        })
        pa, ph = american_to_prob(odds.get("away_ml")), american_to_prob(odds.get("home_ml"))
        if pa and ph:
            nv_home = ph / (ph + pa)
            row["market_win_prob"] = {"home": round(nv_home, 3), "away": round(1 - nv_home, 3)}
            edge_home = wp["home"] - nv_home
            row["edge"] = {"home": round(edge_home, 3), "away": round(-edge_home, 3)}
            row["value_side"] = (g["home_team"] if edge_home > 0 else g["away_team"]) if abs(edge_home) >= 0.04 else None
        rows.append(row)
    result = {"date": d, "fallback": fallback, "games": rows}
    _ML_CACHE[cache_key] = (time.time(), result)
    return result


# ===================================================================
# PLAY BY PLAY (ESPN): who shot what, how far, what kind, who assisted
# ===================================================================
def _classify_play(text: str, ptype: str, scoring: bool, score_value):
    t = f"{text} {ptype}".lower()
    tx = text.lower()
    made = (" makes " in tx) or bool(scoring and score_value)
    missed = " misses " in tx
    kind = "OTHER"
    if " blocks " in tx:
        kind = "BLK"
    elif " steals " in tx or "steal" in ptype.lower():
        kind = "STL"
    elif "turnover" in t or "bad pass" in t or "traveling" in t or "offensive foul" in t and "turnover" in t:
        kind = "TO"
    elif "free throw" in t:
        kind = "FT"
    elif "three point" in t or "3-pt" in t or "three-point" in t or "3pt" in t:
        kind = "3PT"
    elif " makes " in tx or " misses " in tx:
        kind = "2PT"
    elif "rebound" in t:
        kind = "REB"
    elif "enters the game" in t or "substitution" in t:
        kind = "SUB"
    elif "foul" in t:
        kind = "FOUL"
    elif "timeout" in t:
        kind = "TIMEOUT"
    shooter = None
    m = re.match(r"^(.*?)\s+(?:makes|misses)\s", text)
    if m:
        shooter = m.group(1).strip()
    desc = None
    m = re.search(r"(?:makes|misses)\s+(.*?)(?:\s*\(|\.?$)", text)
    if m:
        desc = m.group(1).strip().rstrip(".")
    assist = None
    m = re.search(r"\(([^()]+?)\s+assists?\)", text)
    if m:
        assist = m.group(1).strip()
    dist = None
    m = re.search(r"(\d+)-foot", text)
    if m:
        dist = int(m.group(1))
    style = None
    for w in ("dunk", "layup", "hook", "tip", "fadeaway", "pullup", "pull-up", "step back", "jumper", "bank", "floater", "alley oop"):
        if w in tx:
            style = w
            break
    actor, blocker, stealer = shooter, None, None
    mb = re.match(r"^(.*?)\s+blocks\s+(.*?)['\u2019]s\s", text)
    if mb:
        blocker, shooter, actor = mb.group(1).strip(), mb.group(2).strip(), mb.group(1).strip()
    ms = re.search(r"\(([^()]+?)\s+steals?\)", text)
    if ms:
        stealer = ms.group(1).strip()
    if kind == "REB":
        mr = re.match(r"^(.*?)\s+(?:offensive\s+|defensive\s+)?rebound", text, re.I)
        if mr:
            actor = mr.group(1).strip()
    return {"actor": actor, "blocker": blocker, "stealer": stealer,
            "kind": kind, "made": True if (made and kind in ("2PT", "3PT", "FT")) else (False if (missed and kind in ("2PT", "3PT", "FT")) else None),
            "shooter": shooter, "shot": desc, "assist": assist, "distance": dist, "style": style}


@app.get("/api/playbyplay")
def play_by_play(game_id: str, limit: int = 80):
    if game_id.startswith("csv_"):
        return {"available": False, "plays": [], "reason": "dataset_game"}
    data = fetch_espn_summary(game_id, ttl=5)
    if not data:
        return {"available": False, "plays": [], "reason": "unreachable"}
    comp = (data.get("header", {}).get("competitions") or [{}])[0]
    abbr_by_id = {}
    for c in comp.get("competitors", []):
        tm = c.get("team", {}) or {}
        abbr_by_id[str(c.get("id") or tm.get("id"))] = norm_team(tm.get("abbreviation"))
    out = []
    for p in data.get("plays", []) or []:
        text = str(p.get("text") or "").strip()
        if not text:
            continue
        ptype = str((p.get("type") or {}).get("text") or "")
        scoring = bool(p.get("scoringPlay"))
        sv = p.get("scoreValue")
        info = _classify_play(text, ptype, scoring, sv)
        parts = p.get("participants") or []
        eid = str(((parts[0] if parts else {}).get("athlete") or {}).get("id", ""))
        team = abbr_by_id.get(str((p.get("team") or {}).get("id", "")), "")
        out.append({
            "id": str(p.get("id") or p.get("sequenceNumber") or len(out)),
            "period": (p.get("period") or {}).get("displayValue") or f"Q{(p.get('period') or {}).get('number', '')}",
            "clock": (p.get("clock") or {}).get("displayValue", ""),
            "team": team, "text": text, "type": ptype,
            "scoring": scoring, "points": i(sv) if scoring else 0,
            "away_score": i(p.get("awayScore")), "home_score": i(p.get("homeScore")),
            "player_espn_id": eid, **info,
        })
    out = out[-max(1, min(limit, 400)):][::-1]          # newest first
    return {"available": bool(out), "plays": out, "reason": None if out else "no_plays_yet"}
