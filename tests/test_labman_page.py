"""The labman page type: open problems from labman's read-only summary, in each mode."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import scroll_sources  # noqa: E402
import sources  # noqa: E402
import unicorn_sources  # noqa: E402


class Ctx:
    rows, cols = 6, 16

    def __init__(self, summary, cfg=None):
        self.summary, self.cfg, self.calls = summary, cfg or {"url": "http://lab:8700", "token": "t"}, []

    def section(self, name):
        return self.cfg if name == "labman" else {}

    def http(self, url, ttl, headers=None, **kw):
        self.calls.append((url, headers))
        return self.summary


BAD = {"state": "critical", "headline": "1 urgent · 2 worth a look", "critical": 1, "warning": 2,
       "attention": [{"title": "Vault job photos failed last night", "severity": "critical"},
                     {"title": "Disk 3 is hot", "severity": "warning"}]}
WARN = {**BAD, "state": "warning", "critical": 0, "attention": BAD["attention"][1:]}


def test_board_lists_counts_and_titles():
    c = Ctx(BAD)
    pages = sources.src_labman({}, c)
    body = [line for page in pages for line in page]
    assert body[0] == "^LABMAN" and "URGENT|1" in body
    assert " ".join(l for l in body if "|" not in l and not l.startswith("^")) == "VAULT JOB PHOTOS FAILED LAST NIGHT"
    assert "DISK 3 IS HOT" not in body  # only critical problems by default
    assert sources.src_labman({}, Ctx(WARN)) == []  # warnings alone stay quiet
    assert "DISK 3 IS HOT" in [l for p in sources.src_labman({"only": "warning"}, Ctx(WARN)) for l in p]
    assert c.calls == [("http://lab:8700/unraid/summary.json", {"Authorization": "Bearer t"})]
    assert sources.src_labman({}, Ctx({"state": "ok"})) == []  # quiet when all is well


def test_scroll_and_unicorn_moods():
    steps = scroll_sources.s_labman({}, Ctx(BAD))
    assert steps[0] == {"v": "anim", "name": "surprised"} or "surprised" in str(steps[0])
    assert unicorn_sources.u_labman({}, Ctx(WARN)) == []
    u = unicorn_sources.u_labman({"only": "warning"}, Ctx(WARN))
    assert u[0] == {"v": "alert", "color": "orange", "secs": 2}
    assert "VAULT JOB PHOTOS" in str(unicorn_sources.u_labman({}, Ctx(BAD)))
    assert unicorn_sources.u_labman({"quiet_when_ok": False}, Ctx({"state": "ok"}))


def test_needs_url_and_token():
    try:
        sources.labman_summary(Ctx(BAD, cfg={"url": ""}))
    except sources.SourceError as e:
        assert "labman: set url and token" in str(e)
    else:
        raise AssertionError("no error")
