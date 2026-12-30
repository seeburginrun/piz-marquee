"""Scroll Bot page types: each playlist entry becomes a list of visual steps.

Data comes from the same places as the piz-marquee (sources.py); only the output
differs. A step is a small dict the driver and the admin preview both play, e.g.
{"v": "icon", "icon": "rain", "text": "12°", "secs": 3} or {"v": "scroll", "text": "HELLO"}.
An entry with nothing to say returns [] and is skipped.
"""
import datetime as dt
import re
import urllib.parse

import sources
from sources import DAYS, SourceError, _parse_date, _subst, _containers, _gql, _first, _Q_OS
from textfmt import clean

DAY3 = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def _scroll(text):
    # "·" is the Scroll Bot's separator dot; keep it through the character clean-up
    parts = [re.sub(r"\s+", " ", clean(p)).strip() for p in str(text).split("·")]
    text = " · ".join(p for p in parts if p)
    return [{"v": "scroll", "text": text}] if text else []


def _anim(name):
    return [{"v": "anim", "name": name}]


def _weather_icon(code):
    if code in (0, 1):
        return "sun"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "storm"
    if code >= 51:
        return "rain"
    return "cloud"


# ── page types ───────────────────────────────────────────

def s_clock(entry, ctx):
    return [{"v": "clock", "secs": float(entry.get("secs", 4))}]


def s_text(entry, ctx):
    steps = []
    if entry.get("anim"):
        steps += _anim(entry["anim"])
    if entry.get("talk"):
        steps.append({"v": "wave", "secs": 2})
    return steps + _scroll(_subst(entry.get("text", ""), ctx))


def s_big(entry, ctx):
    return [{"v": "big", "text": clean(_subst(entry.get("text", ""), ctx))[:4], "secs": float(entry.get("secs", 3))}]


def s_animation(entry, ctx):
    name = entry.get("name", "smile")
    if name not in ("teeth", "smile", "frown", "surprised", "tongue", "yawn", "wave", "talk",
                    "equaliser", "music", "heartbeat", "rain", "plasma"):
        raise SourceError(f"animation: unknown name '{name}'")
    return _anim(name)


def s_weather(entry, ctx):
    sec = ctx.section("weather")
    loc = {**sec, **(entry.get("location") or {})}
    if "lat" not in loc or "lon" not in loc:
        raise SourceError("weather: set lat and lon in sources.yaml")
    units = (loc.get("units") or "metric").lower()
    q = {
        "latitude": loc["lat"], "longitude": loc["lon"], "timezone": "auto",
        "current": "temperature_2m,weather_code",
        "hourly": "temperature_2m,precipitation_probability",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": 2,
    }
    if units == "imperial":
        q["temperature_unit"] = "fahrenheit"
    url = sec.get("api_url", "https://api.open-meteo.com/v1/forecast") + "?" + urllib.parse.urlencode(q)
    data = ctx.http(url, ttl=int(sec.get("refresh_minutes", 15)) * 60)
    cur, daily, hourly = data["current"], data["daily"], data.get("hourly") or {}
    show = entry.get("show", "now")
    steps = []
    if show == "tomorrow":
        code = daily["weather_code"][1]
        steps.append({"v": "icon", "icon": _weather_icon(code), "text": f"{round(daily['temperature_2m_max'][1])}°", "secs": 3})
        steps += _scroll(f"TOMORROW {sources.WMO.get(code, '')}")
        rain = daily["precipitation_probability_max"][1] or 0
    else:
        code = cur["weather_code"]
        steps.append({"v": "icon", "icon": _weather_icon(code), "text": f"{round(cur['temperature_2m'])}°", "secs": 3})
        if entry.get("describe", False):
            steps += _scroll(sources.WMO.get(code, ""))
        rain = daily["precipitation_probability_max"][0] or 0
    if entry.get("rain", True) and rain >= int(entry.get("rain_over", 50)):
        steps.append({"v": "rain", "secs": 3, "k": round(min(0.95, rain / 100), 2)})
        if entry.get("say_rain", True):
            steps += _scroll(f"RAIN {rain}%")
    if entry.get("graph", True) and show != "tomorrow" and hourly.get("time"):
        now_key = ctx.now.strftime("%Y-%m-%dT%H:00")
        times = hourly["time"]
        i = times.index(now_key) if now_key in times else 0
        temps = [t for t in hourly["temperature_2m"][i:i + 17] if t is not None]
        if len(temps) >= 4:
            steps.append({"v": "graph", "values": temps, "secs": 2.5})
    return steps


def s_bins(entry, ctx):
    fam = ctx.section("family")
    bins = fam.get("bins") or []
    if not bins:
        raise SourceError("bins: add family.bins in sources.yaml")
    today = ctx.now.date()
    nxt = {}
    for b in bins:
        first = dt.date.fromisoformat(str(b["first"]))
        step = int(b.get("every_weeks", 1)) * 7
        d = first if first >= today else first + dt.timedelta(days=((today - first).days + step - 1) // step * step)
        nxt.setdefault(d, []).append(b["name"])
    soonest = min(nxt)
    days = (soonest - today).days
    if days > int(entry.get("within_days", 1)):
        return []
    when = "TODAY" if days == 0 else "TOMORROW" if days == 1 else soonest.strftime("%A")
    return ([{"v": "icon", "icon": "bin", "text": DAY3[soonest.weekday()], "secs": 3}]
            + _scroll(f"{when}: {' + '.join(nxt[soonest])}"))


def s_countdown(entry, ctx):
    today = ctx.now.date()
    events = entry.get("events") or ctx.section("family").get("countdowns") or []
    found = []
    for ev in events:
        when, _ = _parse_date(ev["date"], today)
        days = (when - today).days
        if 0 <= days <= int(entry.get("within_days", 60)):
            found.append((days, ev["name"]))
    if not found:
        return []
    found.sort()
    steps = []
    for days, name in found[: int(entry.get("max", 1))]:
        if days == 0:
            steps += _anim("teeth") + _scroll(f"IT'S {name}!")
        else:
            steps.append({"v": "big", "text": f"{days}D" if days < 100 else str(days), "secs": 2.5})
            steps += _scroll(f"TO {name}")
    return steps


def s_birthdays(entry, ctx):
    today = ctx.now.date()
    steps = []
    for b in ctx.section("family").get("birthdays") or []:
        parts = str(b["date"]).split("-")
        born = int(parts[0]) if len(parts) == 3 else None
        when, _ = _parse_date("-".join(parts[-2:]), today)
        days = (when - today).days
        if days > int(entry.get("within_days", 14)):
            continue
        age = f" {when.year - born}" if born else ""
        if days == 0:
            steps += _anim("surprised") + [{"v": "wave", "secs": 2}] + _scroll(f"HAPPY BIRTHDAY {b['name']}!") + _anim("teeth")
        else:
            steps += [{"v": "big", "text": f"{days}D", "secs": 2}] + _scroll(f"{b['name']}{age} IN {days} DAY{'S' if days > 1 else ''}")
    return steps


def s_weekday(entry, ctx):
    which = entry.get("day", "today")
    day = DAYS[(ctx.now.weekday() + (1 if which == "tomorrow" else 0)) % 7]
    items = (entry.get("days") or {}).get(day) or []
    if isinstance(items, str):
        items = [items]
    if not items:
        return []
    prefix = "TOMORROW: " if which == "tomorrow" else ""
    return _scroll(prefix + " · ".join(_subst(i, ctx) for i in items))


def s_docker(entry, ctx):
    cs = _containers(ctx)
    only = [o.lower() for o in entry.get("only") or []]
    ignore = [o.lower() for o in entry.get("ignore") or []]
    if only:
        cs = [c for c in cs if c["name"].lower() in only]
    cs = [c for c in cs if c["name"].lower() not in ignore]
    down = sorted(c["name"] for c in cs if not c["running"])
    if down:
        return _anim("frown") + _scroll(f"{', '.join(down)} DOWN")
    if entry.get("quiet_when_ok", True):
        return []
    return _anim("smile") + _scroll(f"ALL {len(cs)} RUNNING")


def s_unraid(entry, ctx):
    data, err = _gql(ctx, "{ array { state } }")
    if data is None:
        return _anim("frown") + _scroll("UNRAID NOT ANSWERING")
    state = str((data.get("array") or {}).get("state", "?")).upper()
    if state != "STARTED":
        return _anim("frown") + _scroll(f"ARRAY {state}")
    steps = [{"v": "heart", "secs": float(entry.get("secs", 3.5))}]
    if entry.get("detail"):
        osd, _ = _first(ctx, _Q_OS)
        name = (((osd or {}).get("info") or {}).get("os") or {}).get("hostname") or "UNRAID"
        steps += _scroll(f"{name} OK")
    return steps


def s_plex(entry, ctx):
    sec = ctx.section("tautulli")
    url, key = sec.get("url"), sec.get("api_key")
    if not url or not key:
        raise SourceError("plex: set tautulli url and api_key in sources.yaml")
    q = urllib.parse.urlencode({"apikey": key, "cmd": "get_activity"})
    res = ctx.http(url.rstrip("/") + "/api/v2?" + q, ttl=int(sec.get("refresh_seconds", 30)))
    sessions = ((res.get("response") or {}).get("data") or {}).get("sessions") or []
    if not sessions:
        return []
    titles = []
    for s in sessions:
        t = s.get("grandparent_title") or s.get("title") or "?"
        if t not in titles:
            titles.append(t)
    return [{"v": "eq", "secs": 3}] + _scroll(" · ".join(titles))


def s_homeassistant(entry, ctx):
    """Scroll an HA template; `mood:` picks an animation from HA state first,
    e.g. mood: "{{ 'frown' if states('sensor.indoor') | float(20) < 17 else '' }}"."""
    sec = ctx.section("homeassistant")
    url, token = sec.get("url"), sec.get("token")
    if not url or not token:
        raise SourceError("homeassistant: set url and token in sources.yaml")
    text_t = entry.get("template") or " ".join(str(l) for l in entry.get("lines") or [])
    mood_t = entry.get("mood", "")
    sep = "\n@@MOOD@@\n"
    out = str(ctx.http(url.rstrip("/") + "/api/template", ttl=int(sec.get("refresh_seconds", 30)),
                       headers={"Authorization": f"Bearer {token}"},
                       data={"template": f"{text_t}{sep}{mood_t}"}, verify=sec.get("verify_ssl", True)))
    text, _, mood = out.partition("@@MOOD@@")
    text, mood = " ".join(text.split()), mood.strip().lower()
    steps = _anim(mood) if mood in ("teeth", "smile", "frown", "surprised", "tongue", "yawn") else []
    if not text and entry.get("skip_if_empty", True):
        return steps
    return steps + _scroll(text)



def s_labman(entry, ctx):
    """Surprise for urgent problems (and a frown for warnings with ``only: warning``)."""
    s = sources.labman_summary(ctx)
    show, problems = sources.labman_alert(entry, s)
    if not show:
        return [] if entry.get("quiet_when_ok", True) else _anim("smile") + _scroll("LAB OK")
    face = "surprised" if s["state"] == "critical" else "frown"
    first = f": {problems[0].get('title', '')}" if problems else ""
    return _anim(face) + _scroll((str(s.get("headline", "")) + first).upper())



def s_calendar(entry, ctx):
    """Today's (and tomorrow's) events as one scrolling line: "TODAY 09:00 DENTIST, ..."."""
    events = sources.calendar_events(entry, ctx)
    if not events:
        return []
    today = ctx.now.date()
    parts = []
    for d in sorted({e[0] for e in events}):
        items = ", ".join(f"{t} {s}".strip() for day, t, s in events if day == d)
        parts.append(f"{sources.day_name(d, today)} {items}")
    return _anim(entry.get("anim", "smile")) + _scroll(" - ".join(parts).upper())


def s_jellyfin(entry, ctx):
    titles = list(dict.fromkeys(title for _, title in sources.jellyfin_playing(ctx)))
    return [{"v": "eq", "secs": 3}] + _scroll(" · ".join(titles)) if titles else []


def s_air(entry, ctx):
    air = sources.air_now(entry, ctx)
    if not air:
        return []
    return _anim("smile" if air[0] <= 40 else "frown") + _scroll(f"AIR {air[1]} {air[0]}")


def s_pollen(entry, ctx):
    found = sources.pollen_today(entry, ctx)
    return _scroll("POLLEN: " + ", ".join(f"{plant} {name}" for plant, name, _ in found)) if found else []


def s_drawing(entry, ctx):
    """Your own drawing on the whole mouth, or its left 7 columns as an icon with ``text``."""
    step = sources.drawing_step(entry, ctx)
    if "text" in step:
        step["text"] = clean(step["text"])[:4]
    return [step]


SCROLL_SOURCES = {
    "clock": s_clock, "text": s_text, "big": s_big, "animation": s_animation,
    "weather": s_weather, "bins": s_bins, "countdown": s_countdown, "birthdays": s_birthdays,
    "weekday": s_weekday, "docker": s_docker, "unraid": s_unraid, "plex": s_plex,
    "homeassistant": s_homeassistant, "labman": s_labman,
    "calendar": s_calendar, "jellyfin": s_jellyfin, "air": s_air, "pollen": s_pollen, "drawing": s_drawing,
}

NAMES = {
    "clock": "Clock", "text": "Text", "big": "Big text", "animation": "Animation", "weather": "Weather",
    "bins": "Bins", "countdown": "Countdown", "birthdays": "Birthdays", "weekday": "Today",
    "docker": "Containers", "unraid": "Unraid", "plex": "Plex", "homeassistant": "Home Assistant",
    "labman": "labman", "calendar": "Calendar",
    "jellyfin": "Jellyfin", "air": "Air quality", "pollen": "Pollen", "drawing": "Drawing",
}


def message_steps(text):
    return [{"v": "flash"}, {"v": "anim", "name": "surprised"}, {"v": "wave", "secs": 2.5}] + _scroll(text)
