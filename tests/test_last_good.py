"""Going back to the last settings the display worked with."""
import pytest
from test_new_pages import pi  # noqa: F401  (fixture)

import last_good


class Display:
    """A clock, the web service's checks every 15 s, and a display that asks for its pages each second."""

    def __init__(self, config):
        self.config, self.now = config, 1000.0
        self.lg = last_good.LastGood(config, "scroll")

    def set(self, name, text):
        (self.config / name).parent.mkdir(exist_ok=True)
        (self.config / name).write_text(text)

    def run(self, secs, shown, ok=True):
        """``shown(second)``: what the display reports, or None for silence. Returns the check results."""
        out = []
        for s in range(secs):
            self.now += 1
            rev = self.lg.rev(self.lg.files())
            if (says := shown(s)) is not None:
                self.lg.report(rev if says == "new" else says, self.now)
            if s % 15 == 14 and (r := self.lg.check(rev, ok, self.now)):
                out.append(r)
                if r == "undo":
                    self.lg.restore()
        return out


GOOD, BAD = "playlist: home\n", "playlist: bad\n"


@pytest.fixture
def display(tmp_path):
    d = Display(tmp_path)
    d.set("settings.yaml", GOOD)
    d.set("playlists/home.yaml", "pages:\n  - type: clock\n")
    assert d.run(120, lambda s: "new") == ["saved"]
    return d


def text(d):
    return (d.config / "settings.yaml").read_text()


@pytest.mark.parametrize("shown, ok", [
    (lambda s: None, True),                                 # gone quiet
    (lambda s: "" if s % 5 == 0 else None, True),           # restarts again and again
    (lambda s: "" if s % 40 < 3 else "new", True),          # starts, then stops on one page
    (lambda s: "old", False),                               # the web service can't use the settings
])
def test_a_change_that_stops_the_display_is_undone(display, shown, ok):
    display.set("settings.yaml", BAD)
    display.set("playlists/extra.yaml", "pages:\n  - type: clock\n")
    assert display.run(400, shown, ok) == ["undo"]          # once, even when that doesn't help
    assert text(display) == GOOD and (display.config / "settings.yaml.bak").read_text() == BAD
    assert (display.config / "playlists" / "extra.yaml").exists()


def test_a_change_that_works_is_kept(display):
    display.set("settings.yaml", BAD)
    # ten minutes on a page from before the change, a restart, then the new settings
    assert display.run(700, lambda s: "old" if s < 600 else "" if s < 610 else "new") == ["saved"]
    assert text(display) == BAD


def test_not_undone_when_the_display_was_off_already(display):
    assert display.run(120, lambda s: None) == []
    display.set("settings.yaml", BAD)
    assert display.run(600, lambda s: None) == [] and text(display) == BAD


def test_undone_after_a_power_cut(display):
    display.set("settings.yaml", BAD)
    display.lg = last_good.LastGood(display.config, "scroll")
    assert display.run(400, lambda s: "" if s % 5 == 0 else None) == ["undo"] and text(display) == GOOD


def test_the_web_service_goes_back(pi, monkeypatch):        # noqa: F811
    s, call, cfg = pi("scroll")
    (cfg / "playlists").mkdir()
    (cfg / "playlists" / "home.yaml").write_text("pages:\n  - type: clock\n")
    (cfg / "settings.yaml").write_text("playlist: home\n")
    ran, clock, lg = [], [5000.0], s.BOARD.last_good
    monkeypatch.setattr(s, "_run", lambda cmd, timeout=10: ran.append(cmd[-1]) or "")
    monkeypatch.setattr(s.time, "monotonic", lambda: clock[0])
    client = s.app.test_client()

    def display(shown, minutes):
        for _ in range(minutes * 4):
            clock[0] += 15
            s.BOARD.tick()
            client.get(f"/api/board?shown={shown() or ''}")
    display(lambda: s.BOARD.config, 2)
    assert lg.good == s.BOARD.config
    r = call("PUT", "/api/config/settings.yaml", json={"text": "playlist: home\nscreen:\n  off_at: nonsense\n"})
    assert r.status_code == 200
    # somebody else on the network can't vouch for the display
    call("GET", "/api/board?shown=" + lg.rev(lg.files()))
    display(lambda: "", 5)
    assert "nonsense" not in (cfg / "settings.yaml").read_text() and "restart-kiosk" in ran
    assert s.BOARD.undone["files"] == ["settings.yaml"]
    assert "last-good" not in str(call("GET", "/api/backup").data)
