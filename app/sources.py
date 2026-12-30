"""Page sources. Each source turns one playlist entry into zero or more pages.

A page is a list of raw lines (markup still applied later by textfmt.fit).
A source returns [] when it has nothing worth showing; the page is skipped.
"""
import datetime as dt
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

import ical
from textfmt import human_bytes, human_duration, paginate, wrap

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

WMO = {
    0: "CLEAR", 1: "MOSTLY CLEAR", 2: "PARTLY CLOUDY", 3: "OVERCAST",
    45: "FOG", 48: "FREEZING FOG", 51: "LIGHT DRIZZLE", 53: "DRIZZLE",
    55: "HEAVY DRIZZLE", 56: "FREEZING DRIZZLE", 57: "FREEZING DRIZZLE",
    61: "LIGHT RAIN", 63: "RAIN", 65: "HEAVY RAIN", 66: "FREEZING RAIN",
    67: "FREEZING RAIN", 71: "LIGHT SNOW", 73: "SNOW", 75: "HEAVY SNOW",
    77: "SNOW GRAINS", 80: "SHOWERS", 81: "SHOWERS", 82: "HEAVY SHOWERS",
    85: "SNOW SHOWERS", 86: "SNOW SHOWERS", 95: "THUNDERSTORM",
    96: "THUNDER + HAIL", 99: "THUNDER + HAIL",
}


class SourceError(Exception):
    pass


class _NoPostRedirect(urllib.request.HTTPRedirectHandler):
    """urllib turns a redirected POST into a bodiless GET, which servers then
    reject with confusing errors (e.g. Unraid's CSRF block). Fail clearly instead."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.data is not None:
            raise SourceError(f"{urllib.parse.urlsplit(req.full_url).netloc} redirects to "
                              f"{newurl.split('/graphql')[0]} - put that address in sources.yaml")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Context:
    """Shared state for one resolve pass: config, board size, HTTP cache."""

    def __init__(self, sources_cfg, cols, rows, cache, now=None, drawings=None):
        self.cfg = sources_cfg or {}
        self.drawings = drawings or {}
        self.cols = cols
        self.rows = rows
        self.cache = cache          # dict shared across passes: key -> (expires, value)
        self.now = now or dt.datetime.now()

    def section(self, name):
        sec = self.cfg.get(name) or {}
        if not isinstance(sec, dict):
            raise SourceError(f"sources.yaml: '{name}' must be a mapping")
        return sec

    def http(self, url, ttl, headers=None, data=None, verify=True, error_body=False):
        key = json.dumps([url, data, sorted((headers or {}).items())], default=str)
        hit = self.cache.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        body = None
        hdrs = {"User-Agent": "piz-marquee/1.0", "Accept": "application/json"}
        hdrs.update(headers or {})
        if data is not None:
            body = json.dumps(data).encode()
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=hdrs)
        opener = urllib.request.build_opener(_NoPostRedirect)
        ctx = None
        if str(verify).lower() in ("false", "no", "0"):
            # Applies even to an http:// URL, because the server may redirect to https.
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        try:
            if ctx is not None:
                opener = urllib.request.build_opener(_NoPostRedirect, urllib.request.HTTPSHandler(context=ctx))
            with opener.open(req, timeout=8) as r:
                raw = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if error_body:              # GraphQL puts the real reason in a 400 body
                try:
                    return json.loads(e.read().decode("utf-8", "replace"))
                except ValueError:
                    pass
            raise SourceError(f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}")
        except Exception as e:  # network, DNS, timeout
            hint = ""
            if "CERTIFICATE_VERIFY_FAILED" in str(e):
                hint = " (self-signed cert: use the https:// URL and set verify_ssl: false)"
            raise SourceError(str(e) + hint if isinstance(e, SourceError) else f"{urllib.parse.urlsplit(url).netloc}: {e}{hint}")
        ctype_json = raw[:1] in "{["
        value = json.loads(raw) if ctype_json else raw
        self.cache[key] = (time.time() + ttl, value)
        return value


# ── helpers ──────────────────────────────────────────────

def _fmt_tokens(ctx):
    n = ctx.now
    return {
        "time": n.strftime("%H:%M"),
        "date": n.strftime("%d %b").lstrip("0"),
        "day": str(n.day),
        "weekday": n.strftime("%A"),
        "wd": n.strftime("%a"),
        "month": n.strftime("%B"),
        "mon": n.strftime("%b"),
        "year": str(n.year),
    }


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def _subst(line, ctx):
    try:
        return str(line).format_map(_Safe(_fmt_tokens(ctx)))
    except (ValueError, IndexError):
        return str(line)


def _parse_date(value, today, recurring_ok=True):
    """'2026-12-25' -> that date. '12-25' -> next occurrence (today included)."""
    s = str(value).strip()
    parts = s.split("-")
    if len(parts) == 3:
        return dt.date(int(parts[0]), int(parts[1]), int(parts[2])), True
    if len(parts) == 2 and recurring_ok:
        m, d = int(parts[0]), int(parts[1])
        try:
            nxt = dt.date(today.year, m, d)
        except ValueError:          # 29 Feb in a non-leap year
            nxt = dt.date(today.year, 3, 1)
        if nxt < today:
            try:
                nxt = dt.date(today.year + 1, m, d)
            except ValueError:
                nxt = dt.date(today.year + 1, 3, 1)
        return nxt, False
    raise SourceError(f"bad date '{value}' (use YYYY-MM-DD or MM-DD)")


def _days_phrase(n):
    if n == 0:
        return "TODAY!"
    if n == 1:
        return "TOMORROW"
    return f"{n} DAYS"


def _row(label, n, cols):
    """'NAME|10 DAYS', shortened to 'NAME|10D' when the board is too narrow."""
    phrase = _days_phrase(n)
    if len(str(label)) + len(phrase) + 1 > cols:
        phrase = {0: "TODAY", 1: "TMRW"}.get(n, f"{n}D")
    return f"{label}|{phrase}"


# ── sources ──────────────────────────────────────────────

def src_text(entry, ctx):
    if entry.get("wrap"):
        lines = wrap(_subst(entry["wrap"], ctx), ctx.cols)
        header = entry.get("header")
        return paginate(header, lines, ctx.rows)
    return [[_subst(l, ctx) for l in entry.get("lines", [])]]


def src_clock(entry, ctx):
    fmt = entry.get("lines") or ["^{weekday}", "^{day} {month}", "", "^{time}"]
    return [[_subst(l, ctx) for l in fmt]]


def src_weather(entry, ctx):
    sec = ctx.section("weather")
    loc = {**sec, **(entry.get("location") or {})}
    if "lat" not in loc or "lon" not in loc:
        raise SourceError("weather: set lat and lon in sources.yaml")
    name = loc.get("name", "WEATHER")
    units = (loc.get("units") or "metric").lower()
    q = {
        "latitude": loc["lat"], "longitude": loc["lon"], "timezone": "auto",
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max,sunrise,sunset",
        "forecast_days": 2,
        "wind_speed_unit": "mph" if units == "imperial" or loc.get("wind_mph", True) else "kmh",
    }
    if units == "imperial":
        q["temperature_unit"] = "fahrenheit"
    base = sec.get("api_url", "https://api.open-meteo.com/v1/forecast")
    url = base + "?" + urllib.parse.urlencode(q)
    data = ctx.http(url, ttl=int(sec.get("refresh_minutes", 15)) * 60)
    cur, daily = data["current"], data["daily"]
    t = lambda v: f"{round(v)}°"
    today = [
        f"{name}|{t(cur['temperature_2m'])}",
        WMO.get(cur["weather_code"], ""),
        f"FEELS|{t(cur['apparent_temperature'])}",
        f"HI {t(daily['temperature_2m_max'][0])}|LO {t(daily['temperature_2m_min'][0])}",
        f"RAIN {daily['precipitation_probability_max'][0] or 0}%|WIND {round(cur['wind_speed_10m'])}",
    ]
    sunset = daily.get("sunset", [None])[0]
    if sunset and ctx.rows >= 6:
        today.append(f"SUNSET|{sunset[-5:]}")
    tomorrow = [
        "^TOMORROW",
        "^" + WMO.get(daily["weather_code"][1], ""),
        "",
        f"HI {t(daily['temperature_2m_max'][1])}|LO {t(daily['temperature_2m_min'][1])}",
        f"RAIN|{daily['precipitation_probability_max'][1] or 0}%",
    ]
    show = entry.get("show", "both")
    pages = []
    if show in ("today", "both"):
        pages.append(today)
    if show in ("tomorrow", "both"):
        pages.append(tomorrow)
    return pages


def src_homeassistant(entry, ctx):
    sec = ctx.section("homeassistant")
    url, token = sec.get("url"), sec.get("token")
    if not url or not token:
        raise SourceError("homeassistant: set url and token in sources.yaml")
    # Either `lines:` (one template per board line) or `template:` (one block,
    # handy for loops; each output line becomes a board line).
    template = entry.get("template") or "\n".join(str(l) for l in entry.get("lines") or [])
    if not template.strip():
        return []
    out = ctx.http(
        url.rstrip("/") + "/api/template",
        ttl=int(sec.get("refresh_seconds", 30)),
        headers={"Authorization": f"Bearer {token}"},
        data={"template": template},
        verify=sec.get("verify_ssl", True),
    )
    rendered = [l.strip() for l in str(out).strip("\n").split("\n")]
    if entry.get("skip_if_empty") and not any(l.strip(" ^>|@") for l in rendered[1:]):
        return []
    # Drop lines that rendered to nothing when asked (handy with {% if %} blocks)
    if entry.get("drop_blank"):
        rendered = [l for l in rendered if l.strip(" ^>|@")]
    return paginate(None, rendered, ctx.rows) if len(rendered) > ctx.rows else [rendered]


def src_birthdays(entry, ctx):
    fam = ctx.section("family")
    within = int(entry.get("within_days", 30))
    today = ctx.now.date()
    rows = []
    for b in fam.get("birthdays") or []:
        raw = str(b["date"])
        parts = raw.split("-")
        born_year = int(parts[0]) if len(parts) == 3 else None
        md = "-".join(parts[-2:])
        nxt, _ = _parse_date(md, today)
        days = (nxt - today).days
        if days <= within:
            label = b["name"]
            if born_year:
                label += f" {nxt.year - born_year}"
            rows.append((days, _row(label, days, ctx.cols)))
    if not rows:
        return []
    rows.sort()
    return paginate(entry.get("header", "^BIRTHDAYS"), [r[1] for r in rows], ctx.rows)


def src_countdown(entry, ctx):
    fam = ctx.section("family")
    today = ctx.now.date()
    items = entry.get("events") or fam.get("countdowns") or []
    rows = []
    for ev in items:
        when, _ = _parse_date(ev["date"], today)
        days = (when - today).days
        if 0 <= days <= int(entry.get("within_days", 400)):
            rows.append((days, _row(ev["name"], days, ctx.cols)))
    if not rows:
        return []
    rows.sort()
    return paginate(entry.get("header", "^COUNTDOWN"), [r[1] for r in rows], ctx.rows)


def src_bins(entry, ctx):
    fam = ctx.section("family")
    bins = fam.get("bins") or []
    if not bins:
        raise SourceError("bins: add family.bins in sources.yaml")
    today = ctx.now.date()
    nxt = {}
    for b in bins:
        first = dt.date.fromisoformat(str(b["first"]))
        step = int(b.get("every_weeks", 1)) * 7
        d = first
        if d < today:
            d = first + dt.timedelta(days=((today - first).days + step - 1) // step * step)
        nxt.setdefault(d, []).append(b["name"])
    soonest = min(nxt)
    days = (soonest - today).days
    show_within = entry.get("within_days")
    if show_within is not None and days > int(show_within):
        return []
    if days == 0:
        when = "TODAY"
    elif days == 1:
        when = "TOMORROW"
    else:
        when = soonest.strftime("%A")
    names = nxt[soonest]
    lines = ["^BINS " + when, ""] + ["^" + n for n in names]
    if days == 1 and ctx.now.hour >= 17:
        lines += ["", "^PUT THEM OUT!"]
    return [lines]


def src_weekday(entry, ctx):
    day = DAYS[ctx.now.weekday()]
    which = entry.get("day", "today")
    if which == "tomorrow":
        day = DAYS[(ctx.now.weekday() + 1) % 7]
    lines = (entry.get("days") or {}).get(day) or []
    if not lines:
        return []
    header = entry.get("header")
    if header:
        header = _subst(header, ctx).replace("{DAY}", day.upper())
    return paginate(header, [_subst(l, ctx) for l in lines], ctx.rows)


# ── Unraid (GraphQL API, Unraid 7.2+ / Connect plugin) ───
# The schema has changed between Unraid releases, so every piece except the
# array state is fetched on its own and simply left out if this server lacks it.

_Q_STATE = "{ array { state } }"
_Q_CAPACITY = ["{ array { capacity { kilobytes { free used total } } } }"]
_Q_OS = ["{ info { os { hostname uptime } } }", "{ info { os { hostname } } }"]
_Q_METRICS = ["{ metrics { cpu { percentTotal } memory { percentTotal } } }"]
_Q_DOCKER = ["{ docker { containers { names state status } } }",
             "{ dockerContainers { names state status } }"]


def _gql_errors(res):
    errs = res.get("errors") if isinstance(res, dict) else None
    if not errs:
        return None
    return "; ".join(str(e.get("message", e)) for e in errs)[:200]


def _gql(ctx, query):
    """Run one query. Returns (data, error_text)."""
    sec = ctx.section("unraid")
    url, key = sec.get("url"), sec.get("api_key")
    if not url or not key:
        raise SourceError("unraid: set url and api_key in sources.yaml")
    res = ctx.http(url.rstrip("/") + "/graphql", ttl=int(sec.get("refresh_seconds", 60)),
                   headers={"x-api-key": key, "apollo-require-preflight": "true"},
                   data={"query": query},
                   verify=sec.get("verify_ssl", True), error_body=True)
    if not isinstance(res, dict):
        return None, f"unexpected reply: {str(res)[:120]}"
    err = _gql_errors(res)
    if err or not res.get("data"):
        return None, err or "empty reply"
    return res["data"], None


def _first(ctx, queries):
    last = None
    for q in queries:
        data, err = _gql(ctx, q)
        if data is not None:
            return data, None
        last = err
    return None, last


def _uptime_seconds(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        boot = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if boot.tzinfo is None:
            boot = boot.replace(tzinfo=dt.timezone.utc)
        return (dt.datetime.now(dt.timezone.utc) - boot).total_seconds()
    except ValueError:
        return None


def _containers(ctx):
    data, err = _first(ctx, _Q_DOCKER)
    if data is None:
        raise SourceError(f"unraid docker query failed: {err}")
    items = (data.get("docker") or {}).get("containers") if "docker" in data else data.get("dockerContainers")
    out = []
    for c in items or []:
        names = c.get("names") or ["?"]
        name = (names[0] if isinstance(names, list) else str(names)).lstrip("/")
        out.append({"name": name, "running": str(c.get("state", "")).upper() == "RUNNING",
                    "status": c.get("status") or ""})
    return out


def src_unraid(entry, ctx):
    data, err = _gql(ctx, _Q_STATE)
    if data is None:
        raise SourceError(f"unraid query failed: {err}")
    state = (data.get("array") or {}).get("state", "?")

    os_, _ = _first(ctx, _Q_OS)
    os_ = ((os_ or {}).get("info") or {}).get("os") or {}
    name = entry.get("title") or os_.get("hostname") or "UNRAID"
    lines = [f"^{name}", f"ARRAY|{state}"]

    cap, _ = _first(ctx, _Q_CAPACITY)
    kb = (((cap or {}).get("array") or {}).get("capacity") or {}).get("kilobytes") or {}
    try:
        total, used, free = (float(kb[k]) * 1000 for k in ("total", "used", "free"))
        if total:
            lines.append(f"USED|{round(used / total * 100)}%")
            lines.append(f"FREE|{human_bytes(free)}")
    except (KeyError, TypeError, ValueError):
        pass

    up = _uptime_seconds(os_.get("uptime"))
    if up is not None:
        lines.append(f"UP|{human_duration(up)}")

    met, _ = _first(ctx, _Q_METRICS)
    met = (met or {}).get("metrics") or {}
    cpu = (met.get("cpu") or {}).get("percentTotal")
    mem = (met.get("memory") or {}).get("percentTotal")
    if cpu is not None:
        lines.append(f"CPU|{round(float(cpu))}%")
    if mem is not None:
        lines.append(f"RAM|{round(float(mem))}%")

    if entry.get("include_docker", True):
        try:
            cs = _containers(ctx)
            lines.append(f"DOCKERS|{sum(c['running'] for c in cs)}/{len(cs)}")
        except SourceError:
            pass
    # Header + the most useful rows that fit
    return [lines[:ctx.rows]]


def src_docker(entry, ctx):
    cs = _containers(ctx)
    only = [o.lower() for o in entry.get("only") or []]
    ignore = [o.lower() for o in entry.get("ignore") or []]
    if only:
        cs = [c for c in cs if c["name"].lower() in only]
    cs = [c for c in cs if c["name"].lower() not in ignore]
    mode = entry.get("mode", "problems")       # problems | all | running
    if mode == "problems":
        down = [c for c in cs if not c["running"]]
        if not down:
            if entry.get("quiet_when_ok"):
                return []
            return [["^DOCKERS", "", f"^ALL {len(cs)} RUNNING", "", "^:)"]]
        rows = [f"{c['name']}|DOWN" for c in sorted(down, key=lambda c: c["name"])]
        return paginate("^DOCKERS DOWN", rows, ctx.rows)
    if mode == "running":
        cs = [c for c in cs if c["running"]]
    rows = [f"{c['name']}|{'UP' if c['running'] else 'DOWN'}" for c in sorted(cs, key=lambda c: c["name"])]
    return paginate(entry.get("header", "^DOCKERS"), rows, ctx.rows)


def src_plex(entry, ctx):
    sec = ctx.section("tautulli")
    url, key = sec.get("url"), sec.get("api_key")
    if not url or not key:
        raise SourceError("plex: set tautulli url and api_key in sources.yaml")
    q = urllib.parse.urlencode({"apikey": key, "cmd": "get_activity"})
    res = ctx.http(url.rstrip("/") + "/api/v2?" + q, ttl=int(sec.get("refresh_seconds", 30)))
    data = (res.get("response") or {}).get("data") or {}
    sessions = data.get("sessions") or []
    if not sessions:
        return [] if entry.get("skip_if_idle", True) else [["^PLEX", "", "^NOTHING PLAYING"]]
    rows = []
    for s in sessions:
        who = s.get("friendly_name") or s.get("user") or "?"
        title = s.get("grandparent_title") or s.get("title") or s.get("full_title") or "?"
        rows.append(f"{who}|{title}" if entry.get("show_user", True) else title)
    return paginate("^NOW ON PLEX", rows, ctx.rows)



# ── Jellyfin ─────────────────────────────────────────────

def jellyfin_playing(ctx):
    """[(who, title)] for everything playing now; a series shows its own name."""
    sec = ctx.section("jellyfin")
    url, key = sec.get("url"), sec.get("api_key")
    if not url or not key:
        raise SourceError("jellyfin: set url and api_key in sources.yaml")
    res = ctx.http(url.rstrip("/") + "/Sessions?activeWithinSeconds=120", ttl=int(sec.get("refresh_seconds", 30)),
                   headers={"Authorization": f'MediaBrowser Token="{key}"'}, verify=sec.get("verify_ssl", True))
    if not isinstance(res, list):
        raise SourceError("jellyfin: unexpected reply")
    return [(s.get("UserName") or "?", s["NowPlayingItem"].get("SeriesName") or s["NowPlayingItem"].get("Name") or "?")
            for s in res if s.get("NowPlayingItem")]


def src_jellyfin(entry, ctx):
    playing = jellyfin_playing(ctx)
    if not playing:
        return [] if entry.get("skip_if_idle", True) else [["^JELLYFIN", "", "^NOTHING PLAYING"]]
    rows = [f"{who}|{title}" if entry.get("show_user", True) else title for who, title in playing]
    return paginate("^NOW ON JELLYFIN" if ctx.cols >= 15 else "^JELLYFIN", rows, ctx.rows)


# ── air quality and pollen (Open-Meteo, no key) ──────────

#: the European air quality index: up to and including this number, its name
AIR_BANDS = ((20, "GOOD"), (40, "FAIR"), (60, "MODERATE"), (80, "POOR"), (100, "VERY POOR"), (float("inf"), "EXTREMELY POOR"))
LEVELS = ("NONE", "LOW", "MODERATE", "HIGH", "VERY HIGH")
_GRASS, _TREE = (1, 30, 50, 150), (1, 40, 81, 201)      # grains per cubic metre where each level starts
POLLEN = {"grass": _GRASS, "birch": _TREE, "alder": _TREE, "olive": _TREE, "mugwort": _GRASS, "ragweed": _GRASS}


def _air_quality(ctx, entry, **q):
    loc = {**ctx.section("weather"), **(entry.get("location") or {})}
    if "lat" not in loc or "lon" not in loc:
        raise SourceError("air quality: set lat and lon under weather in sources.yaml")
    q = {"latitude": loc["lat"], "longitude": loc["lon"], "timezone": "auto", **q}
    return ctx.http("https://air-quality-api.open-meteo.com/v1/air-quality?" + urllib.parse.urlencode(q), ttl=1800)


def air_now(entry, ctx):
    """(index, its name, PM2.5) now, or None when the page's ``over:`` says it isn't worth showing."""
    cur = _air_quality(ctx, entry, current="european_aqi,pm2_5").get("current") or {}
    aqi = cur.get("european_aqi")
    if aqi is None or aqi <= float(entry.get("over", -1)):
        return None
    return round(aqi), next(name for top, name in AIR_BANDS if aqi <= top), cur.get("pm2_5")


def src_air(entry, ctx):
    air = air_now(entry, ctx)
    if not air:
        return []
    aqi, name, pm = air
    return [["^AIR QUALITY", "", "^" + name, "", f"INDEX|{aqi}"] + ([f"PM2.5|{round(pm)}"] if pm is not None else [])]


def pollen_today(entry, ctx):
    """[(plant, level name, level 1-4)] at today's peak, worst first. ``min:`` hides lower levels."""
    hourly = _air_quality(ctx, entry, hourly=",".join(f"{p}_pollen" for p in POLLEN), forecast_days=1).get("hourly") or {}
    least = str(entry.get("min", "low")).upper()
    if least not in LEVELS[1:]:
        raise SourceError("pollen: min must be low, moderate, high or very high")
    out = []
    for plant, starts in POLLEN.items():
        peak = max((v for v in hourly.get(f"{plant}_pollen") or [] if v is not None), default=0)
        level = sum(peak >= s for s in starts)
        if level >= LEVELS.index(least):
            out.append((plant.upper(), LEVELS[level], level))
    return sorted(out, key=lambda p: -p[2])


def src_pollen(entry, ctx):
    rows = [f"{plant}|{name if len(plant) + len(name) < ctx.cols else name.replace('VERY HIGH', 'V HIGH')}"
            for plant, name, _ in pollen_today(entry, ctx)]
    return paginate("^POLLEN TODAY", rows, ctx.rows) if rows else []


# ── drawings (made on the admin page of an LED device) ───

def drawing_step(entry, ctx):
    name = str(entry.get("name", ""))
    if name not in ctx.drawings:
        raise SourceError(f"drawing: no drawing called '{name}'")
    step = {"v": "drawing", "rows": ctx.drawings[name], "secs": float(entry.get("secs", 5))}
    if entry.get("text"):
        step["text"] = _subst(entry["text"], ctx)
    return step


def ical_events(ctx, days):
    """The same as calendar_events, from the iCal addresses in sources.yaml."""
    sec = ctx.section("ical")
    urls = sec.get("urls") or []
    urls = [urls] if isinstance(urls, str) else urls
    today = ctx.now.date()
    start = dt.datetime.combine(today, dt.time()).astimezone()
    end = dt.datetime.combine(today + dt.timedelta(days=days), dt.time()).astimezone()
    out = []
    for url in urls:
        text = ctx.http(re.sub(r"^webcals?://", "https://", str(url)), ttl=max(5, int(sec.get("refresh_minutes", 30))) * 60,
                        headers={"Accept": "text/calendar"})
        try:
            found = ical.between(str(text), start, end)
        except ValueError as e:
            raise SourceError(f"ical: {e}")
        for begin, finish, all_day, summary in found:
            first = max(0, (begin.date() - today).days)
            last = (finish - dt.timedelta(microseconds=1)).date() if finish > begin else begin.date()
            for day in range(first, min(days - 1, (last - today).days) + 1):       # a long event shows on each of its days
                timed = not all_day and today + dt.timedelta(days=day) == begin.date()
                out.append((day, begin.strftime("%H:%M") if timed else "", summary))
    return out


def calendar_events(entry, ctx):
    """[(day offset, "HH:MM" or "", summary)], today onwards for ``days`` days (default 2: today and
    tomorrow), in order: Home Assistant's calendars (``calendars:``, entity ids) and every address
    under ``ical`` in sources.yaml (``ical: false`` on a page leaves those out)."""
    use_ical = bool(ctx.section("ical").get("urls")) and entry.get("ical", True)
    if use_ical:
        found = ical_events(ctx, max(1, min(14, int(entry.get("days", 2)))))
        return sorted(found + (_ha_events(entry, ctx) if entry.get("calendars") else []))
    return _ha_events(entry, ctx)


def _ha_events(entry, ctx):
    sec = ctx.section("homeassistant")
    url, token = sec.get("url"), sec.get("token")
    if not url or not token:
        raise SourceError("calendar: set ical urls, or homeassistant url and token, in sources.yaml")
    cals = entry.get("calendars") or []
    if isinstance(cals, str):
        cals = [cals]
    if not cals:
        raise SourceError("calendar: list calendars (Home Assistant entity ids)")
    days = max(1, min(14, int(entry.get("days", 2))))
    today = ctx.now.date()
    start = dt.datetime.combine(today, dt.time()).astimezone()
    end = start + dt.timedelta(days=days)
    q = urllib.parse.urlencode({"start": start.isoformat(), "end": end.isoformat()})
    out = []
    for cal in cals:
        res = ctx.http(f"{url.rstrip('/')}/api/calendars/{urllib.parse.quote(str(cal))}?{q}",
                       ttl=int(sec.get("calendar_refresh_seconds", 300)),
                       headers={"Authorization": f"Bearer {token}"}, verify=sec.get("verify_ssl", True))
        for ev in res if isinstance(res, list) else []:
            st = ev.get("start") or {}
            if st.get("dateTime"):
                when = dt.datetime.fromisoformat(st["dateTime"]).astimezone()
                day, hhmm = (when.date() - today).days, when.strftime("%H:%M")
            elif st.get("date"):
                day, hhmm = (dt.date.fromisoformat(st["date"]) - today).days, ""
            else:
                continue
            if 0 <= day < days:
                out.append((day, hhmm, str(ev.get("summary") or "").strip()))
    return sorted(out)


def day_name(n, today):
    return "TODAY" if n == 0 else "TOMORROW" if n == 1 else (today + dt.timedelta(days=n)).strftime("%A").upper()


def src_calendar(entry, ctx):
    """A page per day with events: TODAY, then TOMORROW (``days``), times on the right."""
    events = calendar_events(entry, ctx)
    pages = []
    for d in sorted({e[0] for e in events}):
        rows = [f"{s.upper()}|{t or 'ALL DAY'}" if entry.get("times", True) else s.upper()
                for day, t, s in events if day == d]
        title = (entry.get("title") + " " if entry.get("title") else "") + day_name(d, ctx.now.date())
        pages += paginate("^" + title.strip(), rows, ctx.rows)
    return pages


def labman_summary(ctx):
    """labman's own summary (the Unraid tile's read-only endpoint): state, counts, top problems."""
    sec = ctx.section("labman")
    url, token = sec.get("url"), sec.get("token")
    if not url or not token:
        raise SourceError("labman: set url and token in sources.yaml")
    res = ctx.http(url.rstrip("/") + "/unraid/summary.json", ttl=int(sec.get("refresh_seconds", 60)),
                   headers={"Authorization": f"Bearer {token}"}, verify=sec.get("verify_ssl", True))
    if not isinstance(res, dict) or "state" not in res:
        raise SourceError("labman: unexpected reply from /unraid/summary.json")
    return res


def labman_alert(entry, s):
    """(show it?, its problems) for the labman page. ``only: critical`` (the default) stays quiet
    for warnings, so a lab with a few open warnings doesn't take over every lap."""
    only = str(entry.get("only", "critical"))
    show = s["state"] == "critical" or (only == "warning" and s["state"] == "warning")
    keep = ("critical",) if only == "critical" else ("critical", "warning")
    return show, [a for a in (s.get("attention") or []) if a.get("severity") in keep]


def src_labman(entry, ctx):
    s = labman_summary(ctx)
    show, problems = labman_alert(entry, s)
    if not show:
        return [] if entry.get("quiet_when_ok", True) else [["^LABMAN", "", "^ALL OK"]]
    rows = [f"URGENT|{s.get('critical', 0)}"]
    if entry.get("only") == "warning":
        rows.append(f"TO LOOK AT|{s.get('warning', 0)}")
    for a in problems[: int(entry.get("show", 3))]:
        rows += wrap(str(a.get("title", "")).upper(), ctx.cols)  # whole titles, over several rows
    return paginate("^LABMAN", rows, ctx.rows)


SOURCES = {
    "text": src_text,
    "clock": src_clock,
    "weather": src_weather,
    "homeassistant": src_homeassistant,
    "birthdays": src_birthdays,
    "countdown": src_countdown,
    "bins": src_bins,
    "weekday": src_weekday,
    "unraid": src_unraid,
    "docker": src_docker,
    "plex": src_plex,
    "labman": src_labman,
    "calendar": src_calendar,
    "jellyfin": src_jellyfin,
    "air": src_air,
    "pollen": src_pollen,
}


def active_now(entry, now):
    """Honour optional `when: {days: [mon, ...], hours: "06:00-09:30"}`."""
    when = entry.get("when")
    if not when:
        return True
    days = when.get("days")
    if days and DAYS[now.weekday()] not in [str(d).lower()[:3] for d in days]:
        return False
    hours = when.get("hours")
    if hours:
        start, end = (dt.time.fromisoformat(h.strip()) for h in str(hours).split("-"))
        t = now.time()
        if start <= end:
            return start <= t <= end
        return t >= start or t <= end      # spans midnight
    return True
