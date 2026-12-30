"""piz-marquee web service: serves the kiosk board, the admin panel and the JSON API."""
import copy
import datetime as dt
import functools
import glob
import hashlib
import hmac
import io
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from flask import Flask, Response, abort, jsonify, redirect, request, send_file, send_from_directory
from werkzeug.security import check_password_hash

import scroll_sources
import sources
import unicorn_sources
from last_good import LastGood
from textfmt import fit

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
CONFIG = Path(os.environ.get("MARQUEE_CONFIG", ROOT / "config"))
STATIC = BASE / "static"
PASSWORD_FILE = CONFIG / ".admin_password"
TOKENS_FILE = CONFIG / ".api_tokens"
MAINT = os.environ.get("MARQUEE_MAINT", "/usr/local/sbin/pi-marquee-maint")
DEVICE = os.environ.get("MARQUEE_DEVICE", "board")       # board (7" screen) | scroll (Scroll Bot) | unicorn (Unicorn HAT HD)
LED_SHM = os.environ.get("MARQUEE_LEDS", "/dev/shm/pi-marquee-unicorn.leds")
VERSION = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else "dev"

log = logging.getLogger("pi-marquee")
app = Flask(__name__, static_folder=None)

DEFAULT_SETTINGS = {
    "playlist": "home",
    "display": {
        "cols": 16, "rows": 6, "theme": "classic",
        "flip_ms": 150, "char_delay": 25, "hold_seconds": 8, "speed": "quick",
        "sound": False, "show_errors": False,
        # Scroll Bot only
        "scroll_speed": 20, "fun_every": 3, "rotate": 0, "message_repeat_minutes": 3,
        # Unicorn HAT HD only
    },
    "screen": {"brightness": 80, "off_at": None, "on_at": None},
    "refresh_seconds": 15,
}

# How flaps spin to a new character. Real Solari drums pass every letter in
# between; "max_spin" limits that to the last N letters before the target.
SPEEDS = {
    # cascadeMax caps the left-to-right stagger between cells (ms)
    "realistic": {"drumMin": 35, "drumMax": 160, "maxSpin": 0,  "cascadeMax": 200},
    "quick":     {"drumMin": 22, "drumMax": 70,  "maxSpin": 12, "cascadeMax": 12},
    "snappy":    {"drumMin": 15, "drumMax": 35,  "maxSpin": 5,  "cascadeMax": 5},
}

THEMES = ["classic", "mint", "ocean", "purple", "amber", "rose", "fog", "sage", "lavender"]


# ── config files ─────────────────────────────────────────

def _deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def read_yaml(path, default=None):
    try:
        with open(path) as f:
            return yaml.safe_load(f) or (default if default is not None else {})
    except FileNotFoundError:
        return default if default is not None else {}


def write_text_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, str(path) + ".bak")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def load_settings():
    return _deep_merge(DEFAULT_SETTINGS, read_yaml(CONFIG / "settings.yaml"))


def save_settings(s):
    header = ("# piz-marquee settings. The admin page rewrites this file when you use\n"
              "# its quick controls, so comments here are not preserved.\n")
    write_text_atomic(CONFIG / "settings.yaml", header + yaml.safe_dump(s, sort_keys=False))


SAFE_NAME = re.compile(r"^(settings\.yaml|sources\.yaml|drawings\.yaml|playlists/[a-z0-9][a-z0-9_-]{0,40}\.yaml)$")


def config_path(name):
    if not SAFE_NAME.match(name or ""):
        abort(400, "invalid config file name")
    return CONFIG / name


def list_playlists():
    return sorted(Path(p).stem for p in glob.glob(str(CONFIG / "playlists" / "*.yaml")))


def device_module():
    return {"scroll": scroll_sources, "unicorn": unicorn_sources}.get(DEVICE)


def page_types():
    if DEVICE == "scroll":
        return scroll_sources.SCROLL_SOURCES
    if DEVICE == "unicorn":
        return unicorn_sources.UNICORN_SOURCES
    return sources.SOURCES


DRAWING_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,30}$")
#: what a drawing is on each LED device: how many rows, and what one row looks like
DRAWING_ROWS = {"scroll": (7, re.compile(r"[#+.]{17}")), "unicorn": (16, re.compile(r"[0-9a-f]{96}"))}


def drawing_ok(rows):
    count, row = DRAWING_ROWS.get(DEVICE, (0, None))
    return bool(count) and isinstance(rows, list) and len(rows) == count and all(
        isinstance(r, str) and row.fullmatch(r) for r in rows)


def load_drawings():
    data = read_yaml(CONFIG / "drawings.yaml")
    return data if isinstance(data, dict) else {}


def validate(name, text):
    """Return (parsed, error_message)."""
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as e:
        return None, f"YAML error: {e}"
    if not isinstance(data, dict):
        return None, "top level must be a mapping (key: value)"
    if name.startswith("playlists/"):
        pages = data.get("pages")
        if not isinstance(pages, list) or not pages:
            return None, "a playlist needs a non-empty 'pages:' list"
        types = page_types()
        for i, p in enumerate(pages, 1):
            if not isinstance(p, dict) or p.get("type") not in types:
                return None, (f"page {i}: 'type' must be one of " + ", ".join(sorted(types)))
    if name == "drawings.yaml":
        for k, rows in data.items():
            if not DRAWING_NAME.match(str(k)) or not drawing_ok(rows):
                return None, f"drawing '{k}' isn't one made for this device"
    if name == "settings.yaml":
        d = data.get("display") or {}
        if not isinstance(d, dict) or not isinstance(data.get("screen") or {}, dict):
            return None, "display and screen must be mappings"
        for k in ("cols", "rows"):
            if k in d and not (isinstance(d[k], int) and 4 <= d[k] <= 40):
                return None, f"display.{k} must be a whole number from 4 to 40"
    return data, None


# ── resolver: playlist -> board pages ────────────────────

class Board:
    def __init__(self):
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.cache = {}
        self.pages = []
        self.version = ""
        self.reload_token = int(time.time())
        self.message = None             # {"lines": [...], "until": epoch}
        self.status = {}                # source type -> {ok, at, error}
        self.last_resolve = 0
        self.schedule_state = None
        self.now = {}                   # Scroll Bot: what the driver is showing
        self.play = None                # Scroll Bot / Unicorn: on-demand animation {"id", "name"}
        self.config = None              # the id of the settings the pages were made with
        self.last_good = LastGood(CONFIG, DEVICE)
        self.undone = None              # {"at", "files"} after going back to the last working settings

    def resolve(self, playlist_data=None, settings=None):
        settings = settings or load_settings()
        disp = settings["display"]
        cols, rows = disp["cols"], disp["rows"]
        if playlist_data is None:
            playlist_data = read_yaml(CONFIG / "playlists" / f"{settings['playlist']}.yaml")
        ctx = sources.Context(read_yaml(CONFIG / "sources.yaml"), cols, rows, self.cache, drawings=load_drawings())
        if DEVICE in ("scroll", "unicorn"):
            return self.resolve_scroll(playlist_data, ctx)
        out = []
        for entry in playlist_data.get("pages") or []:
            kind = entry.get("type")
            fn = sources.SOURCES.get(kind)
            if not fn or not sources.active_now(entry, ctx.now):
                continue
            hold = entry.get("hold", disp["hold_seconds"])
            try:
                pages = fn(entry, ctx)
                self.status[kind] = {"ok": True, "at": time.time(), "error": None}
            except Exception as e:      # one broken source never blanks the board
                msg = str(e) if isinstance(e, sources.SourceError) else f"{type(e).__name__}: {e}"
                log.warning("source %s failed: %s", kind, msg)
                self.status[kind] = {"ok": False, "at": time.time(), "error": msg}
                pages = [["^" + kind, "", "^UNAVAILABLE"]] if disp.get("show_errors") else []
            for p in pages:
                lines = [fit(l, cols) for l in p][:rows]
                if any(l.strip(" @") for l in lines):
                    out.append({"lines": lines, "hold": hold})
        return out

    def resolve_scroll(self, playlist_data, ctx):
        items = []
        mod, table = device_module(), page_types()
        for n, entry in enumerate(playlist_data.get("pages") or []):
            kind = entry.get("type")
            fn = table.get(kind)
            if not fn or not sources.active_now(entry, ctx.now):
                continue
            try:
                steps = fn(entry, ctx)
                self.status[kind] = {"ok": True, "at": time.time(), "error": None}
            except Exception as e:      # one broken source never stops the bot
                msg = str(e) if isinstance(e, sources.SourceError) else f"{type(e).__name__}: {e}"
                log.warning("source %s failed: %s", kind, msg)
                self.status[kind] = {"ok": False, "at": time.time(), "error": msg}
                steps = []
            if steps:
                when = (entry.get("when") or {}).get("hours")
                items.append({"n": n, "kind": kind, "steps": steps, "when": when,
                              "name": entry.get("label") or mod.NAMES.get(kind, kind)
                              + (f": {entry.get('name', '')}" if kind in ("animation", "effect", "drawing") else "")})
        return items

    def refresh(self):
        settings = load_settings()
        pages = self.resolve(settings=settings)
        with self.lock:
            self.pages = pages
            if self.message and self.message["until"] < time.time():
                self.message = None
            payload = self.payload(settings, include_version=False)
            self.version = hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
            self.last_resolve = time.time()

    def payload(self, settings=None, include_version=True):
        settings = settings or load_settings()
        d = settings["display"]
        if DEVICE == "scroll":
            body = {
                "device": "scroll", "items": self.pages, "message": self.message, "play": self.play,
                "playlist": settings["playlist"], "screen": settings["screen"],
                "display": {k: d[k] for k in ("scroll_speed", "fun_every", "rotate", "message_repeat_minutes")},
            }
            if include_version:
                body["version"] = self.version
                body["now"] = self.now
            return body
        if DEVICE == "unicorn":
            keys = ("scroll_speed", "rotate", "message_repeat_minutes")
            body = {
                "device": "unicorn", "items": self.pages, "message": self.message, "play": self.play,
                "playlist": settings["playlist"], "screen": settings["screen"],
                "display": {k: d[k] for k in keys},
            }
            if include_version:
                body["version"] = self.version
                body["now"] = self.now
            return body
        theme = d.get("theme", "classic")
        body = {
            "display": {
                "cols": d["cols"], "rows": d["rows"], "theme": theme,
                "flipMs": d["flip_ms"], "charDelay": d["char_delay"], "sound": bool(d["sound"]),
                "speed": d.get("speed", "quick"),
                **SPEEDS.get(d.get("speed", "quick"), SPEEDS["quick"]),
            },
            "pages": self.pages,
            "message": self.message,
            "reload": self.reload_token,
            "playlist": settings["playlist"],
        }
        if include_version:
            body["version"] = self.version
        return body

    def loop(self):
        while True:
            self.wake.wait(timeout=self.tick())
            self.wake.clear()

    def tick(self):
        """Refresh once. Returns the seconds to wait before the next time."""
        rev, ok, interval = None, False, 15
        try:
            rev = LastGood.rev(self.last_good.files())
            self.refresh()
            self.config = rev
            self.apply_schedule()
            interval = max(5, int(load_settings().get("refresh_seconds", 15)))
            ok = True
        except Exception:
            log.exception("refresh failed")
        try:
            self.check_display(rev, ok)
        except Exception:
            log.exception("couldn't check the display")
        return min(interval, 15) if self.last_good.trial else interval

    def check_display(self, rev, ok):
        result = self.last_good.check(rev, ok, time.monotonic())
        if result == "saved":
            self.undone = None
        elif result == "undo":
            files = self.last_good.restore()
            self.undone = {"at": time.time(), "files": files}
            log.warning("the display stopped after a change: went back to the last working %s", ", ".join(files))
            self.cache.clear()
            self.schedule_state = None
            _run(["sudo", "-n", MAINT, "restart-kiosk"], timeout=60)
            self.wake.set()

    def apply_schedule(self):
        if DEVICE in ("scroll", "unicorn"):
            return                      # these drivers handle their own schedule
        scr = load_settings()["screen"]
        off_at, on_at = scr.get("off_at"), scr.get("on_at")
        if not off_at or not on_at:
            return
        now = dt.datetime.now().time()
        off_t, on_t = dt.time.fromisoformat(str(off_at)), dt.time.fromisoformat(str(on_at))
        is_off = (off_t <= now < on_t) if off_t < on_t else (now >= off_t or now < on_t)
        if is_off != self.schedule_state:     # act only on transitions; manual overrides stick
            self.schedule_state = is_off
            Backlight.power(not is_off, scr.get("brightness", 80))


BOARD = Board()


# ── backlight (official 7" displays expose /sys/class/backlight) ──

class Backlight:
    @staticmethod
    def device():
        devs = sorted(glob.glob("/sys/class/backlight/*"))
        return Path(devs[0]) if devs else None

    @classmethod
    def info(cls):
        d = cls.device()
        if not d:
            return {"present": False}
        try:
            mx = int((d / "max_brightness").read_text())
            cur = int((d / "brightness").read_text())
            blp = (d / "bl_power")
            on = int(blp.read_text()) == 0 if blp.exists() else cur > 0
            return {"present": True, "name": d.name, "on": on, "percent": round(cur / mx * 100)}
        except (OSError, ValueError) as e:
            return {"present": True, "name": d.name, "error": str(e)}

    @classmethod
    def set_percent(cls, pct):
        d = cls.device()
        if not d:
            return False
        mx = int((d / "max_brightness").read_text())
        val = max(1, round(mx * max(0, min(100, int(pct))) / 100))
        (d / "brightness").write_text(str(val))
        return True

    @classmethod
    def power(cls, on, pct=80):
        d = cls.device()
        if not d:
            return False
        blp = d / "bl_power"
        try:
            if blp.exists():
                blp.write_text("0" if on else "4")
            if on:
                cls.set_percent(pct)
            elif not blp.exists():
                (d / "brightness").write_text("0")
            return True
        except OSError as e:
            log.warning("backlight: %s", e)
            return False


# ── auth ─────────────────────────────────────────────────

def is_local():
    return request.remote_addr in ("127.0.0.1", "::1")


#: after this many different wrong passwords in a minute, an address has to wait
WRONG_TRIES, WRONG_WINDOW_S = 10, 60
_wrong = {}                 # (address, hash of the wrong password) -> when; in memory only
_wrong_lock = threading.Lock()


def paused(address):
    """Whether this address has guessed too often. The same wrong password counts once, so an open
    page still sending an old password can't lock its owner out."""
    now = time.monotonic()
    with _wrong_lock:
        for key in [k for k, at in _wrong.items() if now - at >= WRONG_WINDOW_S]:
            del _wrong[key]
        return sum(a == address for a, _ in _wrong) >= WRONG_TRIES


def authorised():
    if not PASSWORD_FILE.exists():
        return True             # no password set yet; admin shows a warning
    auth = request.authorization
    if not auth or auth.username != "admin":
        return False
    if paused(request.remote_addr):
        abort(429, "Too many wrong passwords. Wait a minute, then try again.")
    password = auth.password or ""
    if check_password_hash(PASSWORD_FILE.read_text().strip(), password):
        return True
    with _wrong_lock:
        _wrong.setdefault((request.remote_addr, hash(password)), time.monotonic())
    return False


TOKEN_SCOPES = ("message", "play", "status", "control")
#: what a "control" token may do: switch playlist, and these actions (never maintenance)
CONTROL_ACTIONS = {"screen-on", "screen-off", "reload-board", "refresh-data"}


def token_scopes():
    """Scopes of the Bearer token on this request (``config/.api_tokens``, written by
    pi-marquee-token: one ``name scope,scope sha256`` per line), or an empty set."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer ") or not TOKENS_FILE.exists():
        return set()
    digest = hashlib.sha256(header[7:].strip().encode()).hexdigest()
    for line in TOKENS_FILE.read_text().splitlines():
        parts = line.split()
        if len(parts) == 3 and hmac.compare_digest(parts[2], digest):
            return set(parts[1].split(","))
    return set()


def admin():
    """The admin login (or a local caller), as opposed to a machine token."""
    return is_local() or authorised()


def need_auth(local_ok=False, scope=None):
    """The admin login, or (for routes with a scope) a machine token allowed that scope."""
    def deco(fn):
        @functools.wraps(fn)
        def inner(*a, **kw):
            if (local_ok and is_local()) or (scope and scope in token_scopes()) or authorised():
                return fn(*a, **kw)
            return Response("Login required", 401, {"WWW-Authenticate": 'Basic realm="piz-marquee"'})
        return inner
    return deco


@app.before_request
def same_site_only():
    """Refuse a browser's cross-site POST, PUT or DELETE, so another web page can't use the admin
    login the browser remembers. Browsers send Origin on those requests; machine tokens don't."""
    origin = request.headers.get("Origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and urlsplit(origin).netloc != request.host:
        abort(403, "cross-site request refused")


# ── pages and static ─────────────────────────────────────

@app.get("/")
def root():
    return redirect("/admin")


@app.get("/board")
@need_auth(local_ok=True)
def board_page():
    return send_from_directory(STATIC, "board.html")


@app.get("/admin")
@need_auth()
def admin_page():
    page = {"scroll": "scroll-admin.html", "unicorn": "unicorn-admin.html"}.get(DEVICE, "admin.html")
    return send_from_directory(STATIC, page)


@app.get("/static/<path:name>")
@need_auth(local_ok=True)
def static_files(name):
    return send_from_directory(STATIC, name)


@app.get("/logo.svg")
def logo():
    return send_from_directory(STATIC, "logo.svg")


# ── board API ────────────────────────────────────────────

@app.get("/api/board")
@need_auth(local_ok=True)
def api_board():
    if is_local() and "shown" in request.args:      # the display itself, not an admin's preview
        BOARD.last_good.report(request.args["shown"][:40], time.monotonic())
    with BOARD.lock:
        body = BOARD.payload()
    body["config"] = BOARD.config
    body["host"] = _ip()
    return jsonify(body)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None                     # a token goes to the address you typed and nowhere else


def other_displays():
    """The other Pis in sources.yaml: ``displays: [{name, url, token}]``."""
    listed = read_yaml(CONFIG / "sources.yaml").get("displays") or []
    return [d for d in listed if isinstance(d, dict) and d.get("url") and d.get("token")] if isinstance(listed, list) else []


def tell_others(method, body=None):
    """Send a message (or clear it) on every other display. [{name, ok, error}]"""
    def tell(d):
        name, req = str(d.get("name") or d["url"]), urllib.request.Request(
            str(d["url"]).rstrip("/") + "/api/message", method=method, data=json.dumps(body).encode() if body else None,
            headers={"Authorization": f"Bearer {d['token']}", "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=5):
                return {"name": name, "ok": True}
        except urllib.error.HTTPError as e:
            why = "its token isn't allowed to send messages" if e.code == 401 else f"HTTP {e.code}"
        except (OSError, ValueError):
            why = "no answer"
        return {"name": name, "ok": False, "error": why}
    others = other_displays()
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(tell, others)) if others else []


@app.post("/api/message")
@need_auth(scope="message")
def api_message():
    body = request.get_json(force=True) or {}
    # only the admin page sends on to the others, so two displays can't pass a message back and forth
    others = tell_others("POST", {k: body[k] for k in ("text", "lines", "minutes") if k in body}) if body.get("everywhere") and admin() else []
    s = load_settings()["display"]
    minutes = max(1, min(24 * 60, int(body.get("minutes", 10))))
    if DEVICE in ("scroll", "unicorn"):
        text = " ".join(str(l).strip("^>@| ") for l in body["lines"]) if body.get("lines") else str(body.get("text", ""))
        steps = device_module().message_steps(text)
        with BOARD.lock:
            BOARD.message = {"text": text, "steps": steps, "until": time.time() + minutes * 60,
                             "id": int(time.time() * 1000)}
        BOARD.wake.set()
        return jsonify(ok=True, steps=steps, others=others)
    from textfmt import wrap
    if body.get("lines"):
        raw = [str(l) for l in body["lines"]]
    else:
        raw = ["^" + l for l in wrap(body.get("text", ""), s["cols"])]
    lines = [fit(l, s["cols"]) for l in raw][: s["rows"]]
    with BOARD.lock:
        BOARD.message = {"lines": lines, "until": time.time() + minutes * 60, "id": int(time.time() * 1000)}
    BOARD.wake.set()
    return jsonify(ok=True, lines=lines, others=others)


@app.delete("/api/message")
@need_auth(scope="message")
def api_message_clear():
    with BOARD.lock:
        BOARD.message = None
    BOARD.wake.set()
    return jsonify(ok=True, others=tell_others("DELETE") if request.args.get("everywhere") and admin() else [])


# ── Scroll Bot API ───────────────────────────────────────

def playable():
    if DEVICE == "unicorn":
        return set(__import__("unicorn_visuals").EFFECTS) | {"clock"}
    return set(__import__("visuals").ANIMATIONS)


@app.post("/api/scroll/play")
@app.post("/api/play")
@need_auth(scope="play")
def api_scroll_play():
    name = (request.get_json(force=True) or {}).get("name")
    if name not in playable():
        return jsonify(ok=False, error="unknown animation"), 400
    with BOARD.lock:
        BOARD.play = {"id": int(time.time() * 1000), "name": name}
    return jsonify(ok=True)


# ── drawings: pixel pictures for the LED devices ─────────

def drawing_name(name):
    if DEVICE not in DRAWING_ROWS:
        abort(404)
    if not DRAWING_NAME.match(name):
        abort(400, "a name is lower-case letters, numbers, - and _")
    return name


def save_drawings(data):
    write_text_atomic(CONFIG / "drawings.yaml", "# Drawings made on the admin page\n" + yaml.safe_dump(data, width=200))
    BOARD.wake.set()


@app.get("/api/drawings")
@need_auth()
def api_drawings():
    return jsonify(drawings=load_drawings())


@app.put("/api/drawings/<name>")
@need_auth()
def api_drawing_save(name):
    rows, data = (request.get_json(force=True) or {}).get("rows"), load_drawings()
    drawing_name(name)
    if not drawing_ok(rows):
        return jsonify(ok=False, error="that isn't a drawing for this device"), 400
    if name not in data and len(data) >= 100:
        return jsonify(ok=False, error="100 drawings is the limit; delete one first"), 400
    save_drawings({**data, name: rows})
    return jsonify(ok=True)


@app.delete("/api/drawings/<name>")
@need_auth()
def api_drawing_delete(name):
    data = load_drawings()
    data.pop(drawing_name(name), None)
    save_drawings(data)
    return jsonify(ok=True)


@app.post("/api/drawings/<name>/<what>")
@need_auth()
def api_drawing_use(name, what):
    """``show`` it now, or add it to the end of the active ``playlist``."""
    rows = load_drawings().get(drawing_name(name))
    if not rows or what not in ("show", "playlist"):
        abort(404)
    if what == "show":
        with BOARD.lock:
            BOARD.play = {"id": int(time.time() * 1000), "name": name, "steps": [{"v": "drawing", "rows": rows, "secs": 10}]}
        return jsonify(ok=True)
    active = load_settings()["playlist"]
    file = f"playlists/{active}.yaml"
    path = config_path(file)
    text = path.read_text() if path.exists() else ""
    m = re.search(r"^pages:[^\n]*\n(?:\s*(?:#[^\n]*)?\n)*(\s*)- ", text, re.M)       # keep the file's own indent
    new = text.rstrip("\n") + f"\n{m.group(1) if m else '  '}- type: drawing\n{m.group(1) if m else '  '}  name: \"{name}\"\n"
    before, _ = validate(file, text)
    after, err = validate(file, new)
    if err or not before or after["pages"][:-1] != before["pages"] or set(after) != set(before):
        return jsonify(ok=False, error=f"couldn't add it to '{active}': add a page with type: drawing and name: {name} by hand"), 409
    write_text_atomic(path, new)
    BOARD.wake.set()
    return jsonify(ok=True, playlist=active)


@app.post("/api/scroll/now")
@app.post("/api/now")
@need_auth(local_ok=True)
def api_scroll_now():
    """The driver reports what the bot is showing, so the admin preview can follow it."""
    body = request.get_json(force=True) or {}
    with BOARD.lock:
        BOARD.now = {**body, "at": time.time()}
    return jsonify(ok=True)


# ── Unicorn HAT HD: live LEDs ─────

@app.get("/api/unicorn/leds")
@need_auth()
def api_unicorn_leds():
    """The 16x16 RGB frame the HAT is showing, 768 bytes, row by row."""
    try:
        with open(LED_SHM, "rb") as f:
            data = f.read(768)
    except OSError:
        data = bytes(768)
    return Response(data, mimetype="application/octet-stream", headers={"Cache-Control": "no-store"})


# ── config API ───────────────────────────────────────────

@app.get("/api/config")
@need_auth()
def api_config_list():
    s = load_settings()
    return jsonify(
        files=["settings.yaml", "sources.yaml"] + [f"playlists/{p}.yaml" for p in list_playlists()],
        playlists=list_playlists(), active=s["playlist"], settings=s, themes=THEMES,
        source_types=sorted(page_types()), password_set=PASSWORD_FILE.exists(), speeds=list(SPEEDS),
        device=DEVICE, displays=[str(d.get("name") or d["url"]) for d in other_displays()],
    )


@app.get("/api/config/<path:name>")
@need_auth()
def api_config_get(name):
    p = config_path(name)
    if not p.exists():
        abort(404)
    return jsonify(name=name, text=p.read_text())


@app.put("/api/config/<path:name>")
@need_auth()
def api_config_put(name):
    p = config_path(name)
    text = (request.get_json(force=True) or {}).get("text", "")
    _, err = validate(name, text)
    if err:
        return jsonify(ok=False, error=err), 400
    write_text_atomic(p, text if text.endswith("\n") else text + "\n")
    BOARD.wake.set()
    return jsonify(ok=True)


@app.delete("/api/config/<path:name>")
@need_auth()
def api_config_delete(name):
    p = config_path(name)
    if not name.startswith("playlists/"):
        abort(400, "only playlists can be deleted")
    if Path(name).stem == load_settings()["playlist"]:
        return jsonify(ok=False, error="that playlist is active; switch first"), 400
    if p.exists():
        shutil.move(p, str(p) + ".deleted")
    return jsonify(ok=True)


@app.post("/api/preview")
@need_auth()
def api_preview():
    """Resolve playlist YAML without saving it, so the editor can show the result."""
    body = request.get_json(force=True) or {}
    name, text = body.get("name", "playlists/preview.yaml"), body.get("text", "")
    if not name.startswith("playlists/"):
        name = f"playlists/{load_settings()['playlist']}.yaml"
        text = config_path(name).read_text()
    data, err = validate(name, text)
    if err:
        return jsonify(ok=False, error=err), 400
    pages = BOARD.resolve(playlist_data=data)
    return jsonify(ok=True, pages=pages, status=BOARD.status)


@app.patch("/api/settings")
@need_auth(scope="control")
def api_settings_patch():
    body = request.get_json(force=True) or {}
    if not admin():
        if set(body) - {"playlist"}:
            return jsonify(ok=False, error="a control token may only change the playlist"), 403
    s = load_settings()
    if "playlist" in body:
        if body["playlist"] not in list_playlists():
            return jsonify(ok=False, error="no such playlist"), 400
        s["playlist"] = body["playlist"]
    d = s["display"]
    for k, lo, hi in (("cols", 4, 40), ("rows", 2, 20), ("hold_seconds", 2, 600),
                      ("flip_ms", 60, 600), ("char_delay", 0, 200)):
        if k in body:
            d[k] = max(lo, min(hi, int(body[k])))
    for k, lo, hi in (("scroll_speed", 6, 40), ("fun_every", 0, 30), ("message_repeat_minutes", 1, 60)):
        if k in body:
            d[k] = max(lo, min(hi, int(body[k])))
    if "rotate" in body:
        r = int(body["rotate"])
        allowed = (0, 90, 180, 270) if DEVICE == "unicorn" else (0, 180)
        d["rotate"] = r if r in allowed else 0
    if body.get("speed") in SPEEDS:
        d["speed"] = body["speed"]
    if "theme" in body:
        d["theme"] = body["theme"]
    for k in ("sound", "show_errors"):
        if k in body:
            d[k] = bool(body[k])
    scr = s["screen"]
    if "brightness" in body:
        scr["brightness"] = max(5, min(100, int(body["brightness"])))
        try:
            if DEVICE == "board":
                Backlight.set_percent(scr["brightness"])
        except OSError as e:
            log.warning("brightness: %s", e)
    for k in ("off_at", "on_at"):
        if k in body:
            v = body[k] or None
            if v:
                dt.time.fromisoformat(v)
            scr[k] = v
            BOARD.schedule_state = None
    save_settings(s)
    BOARD.wake.set()
    return jsonify(ok=True, settings=s)


@app.get("/api/backup")
@need_auth()
def api_backup():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in CONFIG.rglob("*.yaml"):
            z.write(p, p.relative_to(CONFIG))
    buf.seek(0)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"pi-marquee-config-{stamp}.zip")


@app.post("/api/backup")
@need_auth()
def api_restore():
    """Put a backup back. Every file is checked first, so a bad one changes nothing. The files it
    replaces stay beside it as .bak, and the password and machine tokens aren't touched."""
    up = request.files.get("file")
    if up is None or not zipfile.is_zipfile(up.stream):
        return jsonify(ok=False, error="choose a backup zip made by this page"), 400
    up.stream.seek(0)
    files = {}
    with zipfile.ZipFile(up.stream) as z:
        for m in z.infolist():
            if not SAFE_NAME.match(m.filename):
                continue                # another project's file, or a folder
            if m.file_size > 1_000_000 or len(files) >= 200:
                return jsonify(ok=False, error="that zip is too big to be a backup"), 400
            try:
                text = z.read(m).decode("utf-8")
            except UnicodeDecodeError:
                return jsonify(ok=False, error=f"{m.filename} isn't text"), 400
            err = validate(m.filename, text)[1]
            if err:
                return jsonify(ok=False, error=f"nothing changed. {m.filename}: {err}. Is it from another kind of display?"), 400
            files[m.filename] = text
    if not files:
        return jsonify(ok=False, error="that zip has no piz-marquee files in it"), 400
    for name, text in files.items():
        write_text_atomic(CONFIG / name, text)
    BOARD.cache.clear()
    BOARD.schedule_state = None
    BOARD.wake.set()
    return jsonify(ok=True, restored=sorted(files))


# ── maintenance ──────────────────────────────────────────

def _read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def _ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "unknown"


def _run(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"error: {e}"


def system_status():
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        k, v = line.split(":", 1)
        mem[k] = int(v.split()[0]) * 1024
    disk = shutil.disk_usage("/")
    temp = _read("/sys/class/thermal/thermal_zone0/temp")
    osrel = dict(l.split("=", 1) for l in _read("/etc/os-release").splitlines() if "=" in l)
    throttled = _run(["vcgencmd", "get_throttled"]) if shutil.which("vcgencmd") else "n/a"
    display_unit = {"scroll": "pi-marquee-scroll", "unicorn": "pi-marquee-unicorn"}.get(DEVICE, "pi-marquee-kiosk")
    services = {u: (_run(["systemctl", "is-active", u]).splitlines() or ["unknown"])[0][:16]
                for u in ("pi-marquee-web", display_unit, "ssh")}
    wifi = None
    for line in _read("/proc/net/wireless").splitlines()[2:]:
        parts = line.split()
        if len(parts) > 3:
            try:
                wifi = {"iface": parts[0].rstrip(":"), "dbm": int(float(parts[3].rstrip(".")))}
            except ValueError:
                pass
    return {
        "hostname": socket.gethostname(),
        "ip": _ip(),
        "model": _read("/proc/device-tree/model").replace("\x00", "") or "unknown",
        "os": osrel.get("PRETTY_NAME", "").strip('"'),
        "kernel": os.uname().release,
        "uptime": float(_read("/proc/uptime", "0").split()[0]),
        "load": os.getloadavg(),
        "cpu_temp": round(int(temp) / 1000, 1) if temp.isdigit() else None,
        "mem_total": mem.get("MemTotal"), "mem_available": mem.get("MemAvailable"),
        "disk_total": disk.total, "disk_used": disk.used,
        "throttled": throttled,
        "services": services,
        "display_unit": display_unit,
        "device": DEVICE,
        "wifi": wifi,
        "backlight": Backlight.info() if DEVICE == "board" else {"present": False},
        "app_version": VERSION,
        "last_resolve": BOARD.last_resolve,
        "sources": BOARD.status,
        "undone": BOARD.undone,
    }


@app.get("/api/status")
@need_auth(scope="status")
def api_status():
    return jsonify(system_status())


ACTIONS = {"restart-kiosk", "restart-web", "reboot", "shutdown", "update-app", "update-os"}


@app.post("/api/action")
@need_auth(scope="control")
def api_action():
    action = (request.get_json(force=True) or {}).get("action")
    if not admin() and action not in CONTROL_ACTIONS:
        return jsonify(ok=False, error="a control token may only use " + ", ".join(sorted(CONTROL_ACTIONS))), 403
    if action == "reload-board":
        BOARD.reload_token = int(time.time())
        BOARD.wake.set()
        return jsonify(ok=True, output="Board will reload within a few seconds.")
    if action in ("screen-on", "screen-off") and DEVICE in ("scroll", "unicorn"):
        s = load_settings()     # the LED driver reads screen.off and clears the LEDs while it's set
        s["screen"]["off"] = action == "screen-off"
        save_settings(s)
        BOARD.wake.set()
        return jsonify(ok=True, output="LEDs off." if s["screen"]["off"] else "LEDs on.")
    if action in ("screen-on", "screen-off"):
        ok = Backlight.power(action == "screen-on", load_settings()["screen"].get("brightness", 80))
        return jsonify(ok=ok, output="done" if ok else "no backlight device found")
    if action == "refresh-data":
        BOARD.cache.clear()
        BOARD.wake.set()
        return jsonify(ok=True, output="Cached data cleared; refreshing now.")
    if action not in ACTIONS:
        abort(400, "unknown action")
    # Privileged steps go through a single root-owned helper allowed in sudoers.
    try:
        r = subprocess.run(["sudo", "-n", MAINT, action], capture_output=True, text=True, timeout=120)
        return jsonify(ok=r.returncode == 0, output=(r.stdout + r.stderr).strip())
    except subprocess.TimeoutExpired:
        return jsonify(ok=True, output="Started; still running in the background.")
    except OSError as e:
        return jsonify(ok=False, output=str(e)), 500


@app.get("/api/logs")
@need_auth()
def api_logs():
    unit = request.args.get("unit", "web")
    if unit not in ("web", "kiosk", "update"):
        abort(400)
    out = _run(["sudo", "-n", MAINT, "logs", unit], timeout=15)
    return jsonify(unit=unit, text=out)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    threading.Thread(target=BOARD.loop, daemon=True).start()
    from waitress import serve
    port = int(os.environ.get("MARQUEE_PORT", "8080"))
    log.info("piz-marquee %s (%s) on port %s, config in %s", VERSION, DEVICE, port, CONFIG)
    serve(app, host="0.0.0.0", port=port, threads=8)


if __name__ == "__main__":
    main()
