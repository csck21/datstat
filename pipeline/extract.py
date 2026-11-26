"""
Extraction: call the API, retry politely, and store the payload EXACTLY as received (plus lineage metadata)
before anything is parsed. Raw-first means a parsing bug never costs you data: fix the parser, replay from disk.
"""
import json
import logging
import time
from datetime import date, datetime, timezone
from pathlib import Path

import requests

from .config import ESPN_BASE, RAW_DIR, USER_AGENT
from .teams import NBA_TEAMS  # noqa: F401

log = logging.getLogger("pipeline.extract")
RETRY_STATUS = {429, 500, 502, 503, 504}


def fetch_json(url, params=None, retries=3, backoff=1.5, timeout=10):
    """GET with exponential backoff. Returns parsed JSON, or None if it ultimately fails."""
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=USER_AGENT, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code not in RETRY_STATUS:
                log.warning("GET %s -> HTTP %s (not retrying)", url, r.status_code)
                return None
            log.warning("GET %s -> HTTP %s (attempt %d/%d)", url, r.status_code, attempt + 1, retries)
        except (requests.RequestException, ValueError) as e:
            log.warning("GET %s failed: %s (attempt %d/%d)", url, e, attempt + 1, retries)
        time.sleep(backoff ** attempt)
    return None


def _save(path: Path, url, params, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    envelope = {"fetched_at": datetime.now(timezone.utc).isoformat(), "url": url, "params": params, "payload": payload}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(envelope))
    tmp.replace(path)                      # atomic: a crash never leaves a half-written raw file


def read_envelope(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def read_raw(path: Path) -> dict:
    return read_envelope(path)["payload"]


def polite(fetch, delay: float):
    """Wrap a fetch function so we never hammer someone else's API."""
    if not delay:
        return fetch

    def slow(url, params=None):
        time.sleep(delay)
        return fetch(url, params)
    return slow


# ESPN's team path segment is usually the lowercase abbreviation, with a few exceptions.
ESPN_SLUG = {"GSW": "gs", "NYK": "ny", "NOP": "no", "SAS": "sa", "UTA": "utah", "WAS": "wsh"}


def extract_scoreboard(day: date, raw_dir=RAW_DIR, force=False, fetch=fetch_json):
    path = Path(raw_dir) / "scoreboard" / f"{day:%Y%m%d}.json"
    if path.exists() and not force:
        return path
    url, params = f"{ESPN_BASE}/scoreboard", {"dates": f"{day:%Y%m%d}"}
    payload = fetch(url, params)
    if payload is None:
        return path if path.exists() else None
    _save(path, url, params, payload)
    return path


def extract_summary(event_id: str, raw_dir=RAW_DIR, force=False, fetch=fetch_json):
    path = Path(raw_dir) / "summary" / f"{event_id}.json"
    if path.exists() and not force:        # a finished game's box score does not change
        return path
    url, params = f"{ESPN_BASE}/summary", {"event": event_id}
    payload = fetch(url, params)
    if payload is None:
        return path if path.exists() else None
    _save(path, url, params, payload)
    return path


def extract_injuries(day: date, raw_dir=RAW_DIR, force=True, fetch=fetch_json):
    """League-wide injury report. Dated file: one per day, re-fetching the same day overwrites it."""
    path = Path(raw_dir) / "injuries" / f"{day:%Y%m%d}.json"
    if path.exists() and not force:
        return path
    url = f"{ESPN_BASE}/injuries"
    payload = fetch(url, None)
    if payload is None:
        return path if path.exists() else None
    _save(path, url, None, payload)
    return path


def extract_roster(team: str, day: date, raw_dir=RAW_DIR, force=True, fetch=fetch_json):
    path = Path(raw_dir) / "rosters" / f"{day:%Y%m%d}" / f"{team}.json"
    if path.exists() and not force:
        return path
    url = f"{ESPN_BASE}/teams/{ESPN_SLUG.get(team, team.lower())}/roster"
    payload = fetch(url, None)
    if payload is None:
        return path if path.exists() else None
    _save(path, url, None, payload)
    return path
