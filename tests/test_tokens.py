"""Machine tokens: a token opens only the routes of its scopes; the admin login still opens all."""
import base64
import hashlib
import importlib
import os
import sys
from pathlib import Path

from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parent.parent


def server(tmp_path):
    os.environ["MARQUEE_CONFIG"] = str(tmp_path)
    (tmp_path / ".admin_password").write_text(generate_password_hash("pw"))
    (tmp_path / ".api_tokens").write_text(
        f"switchyard message,play {hashlib.sha256(b'tok-msg').hexdigest()}\n"
        f"labman status {hashlib.sha256(b'tok-status').hexdigest()}\n"
        f"ha control {hashlib.sha256(b'tok-ctl').hexdigest()}\n"
    )
    sys.path.insert(0, str(ROOT / "app"))
    import server as s
    s = importlib.reload(s)
    s.system_status = lambda: {"ok": True}  # reads /proc and os.uname: Linux only
    return s.app.test_client()


def bearer(t):
    return {"Authorization": f"Bearer {t}", "X-Forwarded-For": "192.168.1.10"}


def test_scopes(tmp_path):
    c = server(tmp_path)
    env = {"REMOTE_ADDR": "192.168.1.10"}
    assert c.get("/api/status", headers=bearer("tok-status"), environ_base=env).status_code == 200
    assert c.get("/api/status", headers=bearer("tok-msg"), environ_base=env).status_code == 401
    assert c.post("/api/play", json={"name": "nope"}, headers=bearer("tok-status"), environ_base=env).status_code == 401
    assert c.post("/api/play", json={"name": "nope"}, headers=bearer("tok-msg"), environ_base=env).status_code == 400  # past auth
    assert c.post("/api/play", json={"name": "nope"}, headers=bearer("wrong"), environ_base=env).status_code == 401
    assert c.get("/api/config", headers=bearer("tok-msg"), environ_base=env).status_code == 401  # no scope covers config
    admin = {"Authorization": "Basic " + base64.b64encode(b"admin:pw").decode()}
    assert c.get("/api/config", headers=admin, environ_base=env).status_code == 200


def test_control_scope(tmp_path):
    c = server(tmp_path)
    env = {"REMOTE_ADDR": "192.168.1.10"}
    h = bearer("tok-ctl")
    assert c.patch("/api/settings", json={"brightness": 10}, headers=h, environ_base=env).status_code == 403
    assert c.post("/api/action", json={"action": "reboot"}, headers=h, environ_base=env).status_code == 403
    assert c.post("/api/action", json={"action": "refresh-data"}, headers=h, environ_base=env).status_code == 200
    assert c.patch("/api/settings", json={"playlist": "nope"}, headers=h, environ_base=env).status_code == 400  # past auth
    assert c.post("/api/action", json={"action": "refresh-data"}, headers=bearer("tok-msg"), environ_base=env).status_code == 401


def test_cross_site_refused(tmp_path):
    c = server(tmp_path)
    login = {"Authorization": "Basic " + base64.b64encode(b"admin:pw").decode()}
    env = {"REMOTE_ADDR": "192.168.1.10"}
    evil = c.post("/api/play", json={"name": "nope"}, headers={**login, "Origin": "http://evil.example"}, environ_base=env)
    assert evil.status_code == 403
    same = c.post("/api/play", json={"name": "nope"}, headers={**login, "Origin": "http://localhost"}, environ_base=env)
    assert same.status_code == 400  # past the check


def test_pause_after_wrong_passwords(tmp_path, monkeypatch):
    c = server(tmp_path)
    import server as s
    env = {"REMOTE_ADDR": "192.168.1.10"}

    def status(password, env=env):
        login = {"Authorization": "Basic " + base64.b64encode(f"admin:{password}".encode()).decode()}
        return c.get("/admin", headers=login, environ_base=env).status_code

    assert [status("old") for _ in range(15)] == [401] * 15     # one stale password isn't guessing
    assert [status(f"guess{i}") for i in range(9)] == [401] * 9
    assert status("pw") == 429                                  # even the right one waits
    assert c.get("/admin", environ_base=env).status_code == 401
    assert c.get("/api/status", headers=bearer("tok-status"), environ_base=env).status_code == 200  # tokens carry on
    assert c.get("/board", environ_base={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200            # so does the kiosk
    assert status("pw", {"REMOTE_ADDR": "192.168.1.11"}) == 200  # nobody else is locked out
    now = s.time.monotonic()
    monkeypatch.setattr(s.time, "monotonic", lambda: now + 61)
    assert status("pw") == 200
