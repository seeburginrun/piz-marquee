"""Jellyfin, air quality, pollen, iCal and drawings; putting a backup back; one message to every Pi."""
import base64
import datetime as dt
import importlib
import io
import json
import os
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import yaml
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import scroll_sources  # noqa: E402
import sources  # noqa: E402
import unicorn_sources  # noqa: E402
import unicorn_visuals  # noqa: E402
import visuals  # noqa: E402

ENV = {"REMOTE_ADDR": "192.168.1.10"}
AUTH = {"Authorization": "Basic " + base64.b64encode(b"admin:pw").decode()}


def ctx(reply, now=None, **cfg):
    c = sources.Context({"weather": {"lat": 1, "lon": 2}, **cfg}, 16, 6, {}, now=now)
    c.asked = []
    c.http = lambda url, ttl, headers=None, **kw: (c.asked.append((url, headers)) or reply)
    return c


def test_jellyfin():
    c = ctx([{"UserName": "Sam", "NowPlayingItem": {"Name": "Sleepytime", "SeriesName": "Bluey"}}, {"UserName": "Idle"}],
            jellyfin={"url": "http://jf:8096/", "api_key": "k"})
    assert sources.src_jellyfin({}, c) == [["^NOW ON JELLYFIN", "Sam|Bluey"]]
    assert c.asked[0][0].startswith("http://jf:8096/Sessions") and "k" not in c.asked[0][0]
    assert scroll_sources.s_jellyfin({}, c)[-1]["text"] == "BLUEY" and unicorn_sources.u_jellyfin({}, c)
    assert sources.src_jellyfin({}, ctx([], jellyfin={"url": "http://jf", "api_key": "k"})) == []


def test_air_and_pollen():
    air = ctx({"current": {"european_aqi": 61, "pm2_5": 22.4}})
    assert sources.src_air({}, air) == [["^AIR QUALITY", "", "^POOR", "", "INDEX|61", "PM2.5|22"]]
    assert sources.src_air({"over": 80}, air) == [] == scroll_sources.s_air({"over": 80}, air)
    assert unicorn_sources.u_air({}, air)[0]["color"] == "orange"
    assert sources.src_air({}, ctx({"current": {"european_aqi": None}})) == []
    pollen = ctx({"hourly": {"grass_pollen": [0, 49.9, None], "birch_pollen": [201], "olive_pollen": [None]}})
    assert sources.src_pollen({}, pollen) == [["^POLLEN TODAY", "BIRCH|VERY HIGH", "GRASS|MODERATE"]]
    assert sources.src_pollen({"min": "high"}, pollen) == [["^POLLEN TODAY", "BIRCH|VERY HIGH"]]
    assert unicorn_sources.u_pollen({}, pollen)[0]["color"] == "red" and scroll_sources.s_pollen({}, pollen)
    assert sources.src_pollen({}, ctx({"hourly": {}})) == []
    with pytest.raises(sources.SourceError):
        sources.src_pollen({"min": "lots"}, pollen)


def test_ical_calendar_page():
    text = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:1\nDTSTART;VALUE=DATE:20261126\nDTEND;VALUE=DATE:20261129\nSUMMARY:Half term\nEND:VEVENT\n"
            "BEGIN:VEVENT\nUID:2\nDTSTART:20261127T093000\nSUMMARY:Dentist\nEND:VEVENT\nEND:VCALENDAR\n")
    c = ctx(text, now=dt.datetime(2026, 11, 27, 8, 0), ical={"urls": ["webcal://cal/x.ics"]})
    assert sources.src_calendar({}, c) == [["^TODAY", "HALF TERM|ALL DAY", "DENTIST|09:30"], ["^TOMORROW", "HALF TERM|ALL DAY"]]
    assert c.asked[0][0] == "https://cal/x.ics"
    with pytest.raises(sources.SourceError):
        sources.src_calendar({}, ctx("<html>", ical={"urls": ["https://x"]}))
    with pytest.raises(sources.SourceError):
        sources.src_calendar({}, ctx(text))                   # neither iCal nor Home Assistant set up


@pytest.fixture
def pi(tmp_path, monkeypatch):
    def start(device):
        monkeypatch.setenv("MARQUEE_CONFIG", str(tmp_path))
        monkeypatch.setenv("MARQUEE_DEVICE", device)
        (tmp_path / ".admin_password").write_text(generate_password_hash("pw"))
        import server
        s = importlib.reload(server)
        s.app.config["TESTING"] = True

        def call(method, url, **kw):
            return s.app.test_client().open(url, method=method, headers=AUTH, environ_base=ENV, **kw)
        return s, call, tmp_path
    yield start
    os.environ.pop("MARQUEE_DEVICE", None)


MOUTH = ["#+..............." for _ in range(7)]


def test_drawings_on_the_scroll_bot(pi):
    s, call, cfg = pi("scroll")
    (cfg / "playlists").mkdir()
    playlist = cfg / "playlists" / "home.yaml"
    playlist.write_text("# mine\npages:\n- type: clock   # keep me\n")
    assert call("PUT", "/api/drawings/rocket", json={"rows": MOUTH}).get_json()["ok"]
    for name, rows in (("rocket", MOUTH[:6]), ("rocket", ["x" * 17] * 7), ("rocket", None)):
        assert call("PUT", f"/api/drawings/{name}", json={"rows": rows}).status_code == 400
    assert call("PUT", "/api/drawings/Bad.Name", json={"rows": MOUTH}).status_code == 400
    assert call("POST", "/api/drawings/rocket/show").get_json()["ok"]
    assert s.BOARD.play["steps"][0]["rows"] == MOUTH
    assert call("POST", "/api/drawings/rocket/playlist").get_json()["playlist"] == "home"
    text = playlist.read_text()
    assert "# mine" in text and "# keep me" in text and yaml.safe_load(text)["pages"][-1] == {"type": "drawing", "name": "rocket"}
    items = s.BOARD.resolve(playlist_data={"pages": [{"type": "drawing", "name": "rocket", "text": "{day}!"}, {"type": "drawing", "name": "gone"}]})
    assert len(items) == 1 and items[0]["steps"][0]["text"].endswith("!")
    playlist.write_text("pages:\n  - type: clock\nother: 1\n")                       # adding at the end would break this one
    assert call("POST", "/api/drawings/rocket/playlist").status_code == 409 and playlist.read_text().endswith("other: 1\n")
    assert call("DELETE", "/api/drawings/rocket").get_json()["ok"] and call("GET", "/api/drawings").get_json()["drawings"] == {}


def test_drawing_frames():
    grid = visuals.drawing(MOUTH, "12")
    assert grid[0][:3] == [1.0, 0.35, 0.0] and any(grid[1][8:])
    frame, secs = next(unicorn_visuals.step_frames({"v": "drawing", "rows": ["ff0000" + "000000" * 15] * 16, "secs": 2}))
    assert frame[0][0] == (1.0, 0, 0) and frame[15][1] == (0, 0, 0) and secs == 2


def zipped(**files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, text in files.items():
            z.writestr(name.replace("__", "/") + ".yaml", text)
    return b.getvalue()


def test_restore(pi):
    s, call, cfg = pi("unicorn")
    call("PUT", "/api/config/playlists/home.yaml", json={"text": "pages:\n  - type: clock\n"})
    call("PUT", "/api/drawings/dot", json={"rows": ["0" * 96] * 16})
    backup = call("GET", "/api/backup").data
    call("PUT", "/api/config/playlists/home.yaml", json={"text": "pages:\n  - type: plex\n"})
    call("DELETE", "/api/drawings/dot")

    def restore(data):
        return call("POST", "/api/backup", data={"file": (io.BytesIO(data), "b.zip")}, content_type="multipart/form-data")
    assert restore(backup).get_json()["restored"] == ["drawings.yaml", "playlists/home.yaml"]
    assert "clock" in (cfg / "playlists" / "home.yaml").read_text() and "dot" in s.load_drawings()
    assert "plex" in (cfg / "playlists" / "home.yaml.bak").read_text()
    # a good file beside a bad one: nothing changes
    bad = zipped(playlists__home="pages:\n  - type: docker\n", playlists__board="pages:\n  - type: animation\n")
    assert restore(bad).status_code == 400 and "clock" in (cfg / "playlists" / "home.yaml").read_text()
    for data in (b"nope", zipped(), zipped(**{"..__evil": "a: 1"})):
        assert restore(data).status_code == 400
    assert not (cfg.parent / "evil.yaml").exists()
    assert s.app.test_client().post("/api/backup", environ_base=ENV).status_code == 401


def test_message_everywhere(pi):
    got = []

    class Other(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((self.path, self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            code = {"/moved/api/message": 302, "/shut/api/message": 401}.get(self.path, 200)
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "/stolen")
            self.end_headers()

        def log_message(self, *a):
            pass
    web = HTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    s, call, cfg = pi("board")
    base = f"http://127.0.0.1:{web.server_port}"
    (cfg / "sources.yaml").write_text(yaml.safe_dump({"displays": [
        {"name": "KITCHEN", "url": base, "token": "t1"}, {"name": "HALL", "url": base + "/moved", "token": "t2"},
        {"name": "DEN", "url": base + "/shut", "token": "t3"}, {"name": "NO TOKEN", "url": base}]}))
    assert call("GET", "/api/config").get_json()["displays"] == ["KITCHEN", "HALL", "DEN"]
    r = call("POST", "/api/message", json={"text": "tea", "minutes": 5}).get_json()
    assert r["others"] == [] and got == []
    r = call("POST", "/api/message", json={"text": "tea", "minutes": 5, "everywhere": True}).get_json()
    assert [o["ok"] for o in r["others"]] == [True, False, False] and "allowed" in r["others"][2]["error"]
    assert ("/api/message", "Bearer t1", {"text": "tea", "minutes": 5}) in got and len(got) == 3      # the redirect wasn't followed
    web.shutdown()
