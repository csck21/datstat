import json
from datetime import date
from pathlib import Path

import pytest

from pipeline.db import connect

FIX = Path(__file__).parent / "fixtures"
DAY = date(2026, 11, 2)


def load_fixture(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture
def con():
    c = connect(":memory:")
    yield c
    c.close()


@pytest.fixture
def scoreboard():
    return load_fixture("espn_scoreboard_20261102.json")


@pytest.fixture
def summary():
    return load_fixture("espn_summary_401.json")


@pytest.fixture
def fake_fetch(scoreboard, summary):
    """Stands in for the network: returns fixtures keyed by URL, and records the calls made."""
    calls = []

    def fetch(url, params=None):
        calls.append(url)
        if url.endswith("/scoreboard"):
            return scoreboard
        if url.endswith("/summary"):
            return summary
        return None

    fetch.calls = calls
    return fetch
