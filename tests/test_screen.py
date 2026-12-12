"""screen-off / screen-on on every device: the LED boards keep screen.off in settings (their
drivers sleep on it); the Picade goes through pi-marquee-maint; a control token may use them."""
import hashlib
import importlib
import os
import subprocess
import sys
from pathlib import Path

import yaml
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parent.parent
ENV = {"REMOTE_ADDR": "192.168.1.10"}
CTL = {"Authorization": "Bearer tok-ctl"}


def server(tmp_path, monkeypatch, device):
    monkeypatch.setenv("MARQUEE_CONFIG", str(tmp_path))
    monkeypatch.setenv("MARQUEE_DEVICE", device)
    (tmp_path / ".admin_password").write_text(generate_password_hash("pw"))
    (tmp_path / ".api_tokens").write_text(f"ha control {hashlib.sha256(b'tok-ctl').hexdigest()}\n")
    sys.path.insert(0, str(ROOT / "app"))
    import server as s
    return importlib.reload(s)


def test_led_board_keeps_screen_off_in_settings(tmp_path, monkeypatch):
    s = server(tmp_path, monkeypatch, "scroll")
    c = s.app.test_client()
    r = c.post("/api/action", json={"action": "screen-off"}, headers=CTL, environ_base=ENV)
    assert r.status_code == 200 and r.get_json()["ok"]
    assert yaml.safe_load((tmp_path / "settings.yaml").read_text())["screen"]["off"] is True
    assert s.BOARD.payload()["screen"]["off"] is True          # what the LED driver reads
    c.post("/api/action", json={"action": "screen-on"}, headers=CTL, environ_base=ENV)
    assert yaml.safe_load((tmp_path / "settings.yaml").read_text())["screen"]["off"] is False


def test_picade_screen_goes_through_fb_maint(tmp_path, monkeypatch):
    s = server(tmp_path, monkeypatch, "picade")
    calls = []
    monkeypatch.setattr(s.subprocess, "run", lambda cmd, **kw: calls.append(cmd)
                        or subprocess.CompletedProcess(cmd, 0, "Screen off.", ""))
    r = s.app.test_client().post("/api/action", json={"action": "screen-off"}, headers=CTL, environ_base=ENV)
    assert r.get_json() == {"ok": True, "output": "Screen off."}
    assert calls == [["sudo", "-n", s.MAINT, "screen-off"]]


def teardown_module():
    os.environ.pop("MARQUEE_DEVICE", None)
