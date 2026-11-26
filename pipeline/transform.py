"""Pure functions: raw ESPN JSON -> flat row dicts. No network, no database, easy to unit test."""
import re
from datetime import date, datetime, timezone

from .teams import NAME_TO_ABBR, game_id_for, norm_name, norm_team


def _int(v, default=0):
    try:
        return int(round(float(str(v).replace("+", ""))))
    except (TypeError, ValueError):
        return default


def _split(v):
    """'9-17' -> (9, 17)"""
    try:
        made, att = str(v).split("-")
        return int(made), int(att)
    except Exception:
        return 0, 0


def parse_scoreboard(payload: dict, day: date) -> list[dict]:
    games = []
    for ev in payload.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors", [])
        home_c = next((c for c in comps if c.get("homeAway") == "home"), None)
        away_c = next((c for c in comps if c.get("homeAway") == "away"), None)
        if not home_c or not away_c:
            continue
        home = norm_team((home_c.get("team") or {}).get("abbreviation"))
        away = norm_team((away_c.get("team") or {}).get("abbreviation"))
        state = (ev.get("status") or {}).get("type", {}).get("state", "pre")
        scores = {home: _int(home_c.get("score")), away: _int(away_c.get("score"))}
        a, b = sorted([home, away])
        games.append({
            "game_id": game_id_for(day, home, away),
            "game_date": day,
            "team_a": a, "team_b": b, "home_team": home,
            "score_a": None if state == "pre" else scores[a],
            "score_b": None if state == "pre" else scores[b],
            "state": state,
            "espn_event_id": str(ev.get("id")),
            "source": "espn",
        })
    return games


def parse_summary(payload: dict, day: date) -> tuple[str | None, list[dict]]:
    """Box score -> (game_id, one row per player listed in the box score, DNPs included)."""
    comp = (payload.get("header", {}).get("competitions") or [{}])[0]
    team_by_id = {}
    for c in comp.get("competitors", []):
        t = c.get("team") or {}
        team_by_id[str(c.get("id") or t.get("id"))] = norm_team(t.get("abbreviation"))
    teams = [t for t in team_by_id.values() if t]
    if len(teams) < 2:
        return None, []
    game_id = game_id_for(day, teams[0], teams[1])

    rows = []
    for t in payload.get("boxscore", {}).get("players", []):
        tm = t.get("team") or {}
        team = norm_team(tm.get("abbreviation")) or team_by_id.get(str(tm.get("id")), "")
        opp = next((x for x in teams if x != team), None)
        groups = t.get("statistics") or []
        if not groups or not team:
            continue
        g = groups[0]
        labels = g.get("labels") or g.get("names") or []
        for a in g.get("athletes", []):
            ath = a.get("athlete") or {}
            stats = a.get("stats") or []
            row = dict(zip(labels, stats))
            dnp = bool(a.get("didNotPlay")) or not stats
            fgm, fga = _split(row.get("FG"))
            fg3m, fg3a = _split(row.get("3PT"))
            ftm, fta = _split(row.get("FT"))
            name = ath.get("displayName") or ath.get("shortName") or "Unknown"
            rows.append({
                "game_id": game_id, "espn_id": str(ath.get("id", "")), "name": name, "name_key": norm_name(name),
                "team": team, "opponent": opp,
                "minutes": float(_int(row.get("MIN"))), "pts": _int(row.get("PTS")), "reb": _int(row.get("REB")),
                "ast": _int(row.get("AST")), "stl": _int(row.get("STL")), "blk": _int(row.get("BLK")),
                "tov": _int(row.get("TO")), "fgm": fgm, "fga": fga, "fg3m": fg3m, "fg3a": fg3a,
                "ftm": ftm, "fta": fta, "plus_minus": _int(row.get("+/-")) if row.get("+/-") not in (None, "") else None,
                "starter": bool(a.get("starter")), "dnp": dnp, "source": "espn",
            })
    return game_id, rows


# --------------------------------------------------------------------------------------
# Odds, rosters, injuries
# --------------------------------------------------------------------------------------
def parse_ts(iso: str) -> datetime:
    """ISO string (with or without offset) -> naive UTC datetime."""
    dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def parse_fav_spread(details):
    """'LAL -3.5' -> ('LAL', 3.5);  'EVEN' -> (None, 0.0);  unparseable -> (None, None)"""
    if not details:
        return None, None
    s = str(details).strip().upper()
    if s in ("EVEN", "PK", "PICK", "PICK'EM"):
        return None, 0.0
    m = re.match(r"([A-Z]{2,4})\s*([+-]?\d+(?:\.\d+)?)", s)
    if not m:
        return None, None
    return norm_team(m.group(1)), abs(float(m.group(2)))


def parse_ml(odds: dict, side: str):
    """American moneyline for 'home' / 'away'. ESPN has used two shapes; try both."""
    v = (odds.get(f"{side}TeamOdds") or {}).get("moneyLine")
    if v is None:
        blk = (odds.get("moneyline") or {}).get(side) or {}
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
    except ValueError:
        return None


def parse_odds(payload: dict, day: date, snapshot_ts: datetime) -> list[dict]:
    """Odds for games that have not finished at fetch time (finished games would be closing lines, not a live snapshot)."""
    rows = []
    for ev in payload.get("events", []):
        state = (ev.get("status") or {}).get("type", {}).get("state", "pre")
        if state not in ("pre", "in"):
            continue
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors", [])
        home_c = next((c for c in comps if c.get("homeAway") == "home"), None)
        away_c = next((c for c in comps if c.get("homeAway") == "away"), None)
        odds_list = comp.get("odds") or []
        if not (home_c and away_c and odds_list):
            continue
        o = odds_list[0]
        home = norm_team((home_c.get("team") or {}).get("abbreviation"))
        away = norm_team((away_c.get("team") or {}).get("abbreviation"))
        fav, mag = parse_fav_spread(o.get("details"))
        if mag is None or (fav is not None and fav not in (home, away)):
            home_spread = None
        else:
            home_spread = 0.0 if fav is None else (-mag if fav == home else mag)
        try:
            total = float(o["overUnder"]) if o.get("overUnder") is not None else None
        except (TypeError, ValueError):
            total = None
        rows.append({"snapshot_ts": snapshot_ts, "game_id": game_id_for(day, home, away),
                     "provider": (o.get("provider") or {}).get("name"), "details": o.get("details"),
                     "home_spread": home_spread, "total": total,
                     "home_ml": parse_ml(o, "home"), "away_ml": parse_ml(o, "away")})
    return rows


def parse_roster(payload: dict, team: str) -> list[dict]:
    flat = []
    for a in payload.get("athletes", []) or []:
        if isinstance(a, dict) and "items" in a:        # grouped by position
            flat.extend(a["items"])
        else:
            flat.append(a)
    rows = []
    for a in flat:
        name = a.get("displayName") or a.get("fullName")
        if name:
            rows.append({"team": team, "espn_id": str(a.get("id", "")), "name": name,
                         "position": (a.get("position") or {}).get("abbreviation", ""),
                         "jersey": str(a.get("jersey", ""))})
    return rows


def classify_injury(status, fantasy) -> str:
    """-> 'Injured' | 'Questionable' | 'Active'"""
    s = f"{status or ''} {fantasy or ''}".lower()
    if "probable" in s:
        return "Active"
    if "out" in s or "suspen" in s or "ofs" in s:
        return "Injured"
    return "Questionable"          # day-to-day, questionable, doubtful, game-time decision, ...


def parse_injuries(payload: dict) -> list[dict]:
    rows = []
    for team in payload.get("injuries", []) or []:
        abbr = norm_team(team.get("abbreviation")) or NAME_TO_ABBR.get(str(team.get("displayName", "")).lower())
        for inj in team.get("injuries", []) or []:
            ath = inj.get("athlete") or {}
            name = ath.get("displayName")
            if not name:
                continue
            det = inj.get("details") or {}
            fant = det.get("fantasyStatus") or {}
            status = inj.get("status")
            detail = " ".join(x for x in [det.get("type"), det.get("detail")] if x).strip() or (inj.get("shortComment") or "")
            rows.append({"team": abbr or None, "espn_id": str(ath.get("id", "")), "name": name, "status": status or "",
                         "availability": classify_injury(status, fant.get("abbreviation") or fant.get("description")),
                         "detail": detail[:200]})
    return rows
