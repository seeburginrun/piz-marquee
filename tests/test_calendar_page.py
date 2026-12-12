"""The calendar page type: Home Assistant calendars, today and tomorrow, in each mode."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import scroll_sources  # noqa: E402
import sources  # noqa: E402
import unicorn_sources  # noqa: E402

NOW = dt.datetime(2026, 11, 27, 8, 0)
EVENTS = {
    "calendar.family": [
        {"summary": "Dentist", "start": {"dateTime": "2026-11-27T09:30:00+00:00"}},
        {"summary": "Swimming", "start": {"dateTime": "2026-11-28T17:00:00+00:00"}},
        {"summary": "Too late", "start": {"date": "2026-11-29"}},
    ],
    "calendar.bins": [{"summary": "Green bin", "start": {"date": "2026-11-27"}}],
}


class Ctx:
    rows, cols, now = 6, 16, NOW

    def __init__(self):
        self.urls = []

    def section(self, name):
        return {"url": "http://ha:8123", "token": "t"} if name == "homeassistant" else {}

    def http(self, url, ttl, headers=None, **kw):
        self.urls.append(url)
        return EVENTS[url.split("/api/calendars/")[1].split("?")[0]]


ENTRY = {"calendars": ["calendar.family", "calendar.bins"]}


def test_board_pages_by_day():
    c = Ctx()
    pages = sources.src_calendar(ENTRY, c)
    assert pages == [["^TODAY", "GREEN BIN|ALL DAY", "DENTIST|09:30"], ["^TOMORROW", "SWIMMING|17:00"]]
    assert all("start=2026-11-27" in u for u in c.urls)


def test_scroll_and_unicorn():
    steps = scroll_sources.s_calendar(ENTRY, Ctx())
    assert "TODAY GREEN BIN, 09:30 DENTIST - TOMORROW 17:00 SWIMMING" in str(steps)
    u = unicorn_sources.u_calendar({**ENTRY, "color": "green"}, Ctx())
    assert u[0]["color"] == "green" and "TOMORROW 17:00 SWIMMING" in u[0]["text"]
