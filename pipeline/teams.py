"""Team and player-name normalization shared by every source (ESPN, CSV, ...)."""
import re
import unicodedata
from datetime import date

import numpy as np
import pandas as pd

NBA_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]
# ESPN says GS / NY / NO / SA / UTAH / WSH; datasets say GSW / NYK / NOP / SAS / UTA / WAS.
TEAM_ALIASES = {
    "GS": "GSW", "NY": "NYK", "NO": "NOP", "SA": "SAS", "UTAH": "UTA",
    "WSH": "WAS", "PHO": "PHX", "BRK": "BKN", "CHO": "CHA", "NOH": "NOP",
}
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


def norm_team(t) -> str:
    t = str(t or "").strip().upper()
    return TEAM_ALIASES.get(t, t)


def norm_name(n) -> str:
    """'Luka Dončić' -> 'luka doncic', 'Jimmy Butler III' -> 'jimmy butler'. Used to match players across sources."""
    n = unicodedata.normalize("NFKD", str(n)).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"[.'’]", "", n).replace("-", " ")
    n = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", n)
    return re.sub(r"\s+", " ", n).strip()


def game_id_for(day: date, team_x: str, team_y: str) -> str:
    """Natural game key: date + the two teams in alphabetical order, so every source produces the same id."""
    a, b = sorted([norm_team(team_x), norm_team(team_y)])
    return f"{day:%Y%m%d}_{a}_{b}"


def _resolve(d: pd.DataFrame, abbr_cols, city_cols, nick_cols, matchup=None) -> pd.Series:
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


def resolve_team_series(d: pd.DataFrame) -> pd.Series:
    return _resolve(d, ["team_abbreviation", "team_tricode", "tricode", "team_abbr", "teamabbreviation",
                        "playerteamabbreviation", "team"],
                    ["playerteamcity", "team_city", "teamcity"],
                    ["playerteamname", "team_name", "teamname", "team_nickname", "team"], matchup="first")


def resolve_opp_series(d: pd.DataFrame) -> pd.Series:
    return _resolve(d, ["opponent", "opponent_abbreviation", "opponentteamabbreviation", "opp", "opp_abbreviation"],
                    ["opponentteamcity", "opponent_city"],
                    ["opponentteamname", "opponent_name", "opponent"], matchup="last")
