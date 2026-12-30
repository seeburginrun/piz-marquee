"""Unicorn HAT HD page types: each playlist entry becomes a list of 16x16 RGB steps.

Items reuse the piz-marquee data sources and show them as colour:
weather icons, containers as coloured squares, bins in their own colour, etc.
"""
import datetime as dt
import re
import urllib.parse

import sources
from sources import DAYS, SourceError, _parse_date, _subst, _containers, _gql
from textfmt import clean

DAY3 = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def _scroll(text, color="rainbow"):
    text = re.sub(r"\s+", " ", clean(text)).strip()
    return [{"v": "scroll", "text": text, "color": color}] if text else []


def _icon_name(code, night=False):
    if code in (0, 1):
        return "clear-night" if night else "clear-day"
    if code == 2:
        return "partly-cloudy-night" if night else "partly-cloudy-day"
    if code in (45, 48):
        return "fog"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code >= 51:
        return "rain"
    return "cloudy"


def u_clock(entry, ctx):
    return [{"v": "clock", "secs": float(entry.get("secs", 6))}]


def u_effect(entry, ctx):
    name = entry.get("name", "rainbow")
    return [{"v": "effect", "name": name, "secs": float(entry.get("secs", 20))}]


def u_text(entry, ctx):
    return _scroll(_subst(entry.get("text", ""), ctx), entry.get("color", "rainbow"))


def u_weather(entry, ctx):
    sec = ctx.section("weather")
    loc = {**sec, **(entry.get("location") or {})}
    if "lat" not in loc or "lon" not in loc:
        raise SourceError("weather: set lat and lon in sources.yaml")
    q = {"latitude": loc["lat"], "longitude": loc["lon"], "timezone": "auto",
         "current": "temperature_2m,weather_code,is_day",
         "daily": "weather_code,temperature_2m_max,precipitation_probability_max", "forecast_days": 2}
    if (loc.get("units") or "metric").lower() == "imperial":
        q["temperature_unit"] = "fahrenheit"
    data = ctx.http(sec.get("api_url", "https://api.open-meteo.com/v1/forecast") + "?" + urllib.parse.urlencode(q),
                    ttl=int(sec.get("refresh_minutes", 15)) * 60)
    cur, daily = data["current"], data["daily"]
    if entry.get("show") == "tomorrow":
        steps = [{"v": "icon", "name": _icon_name(daily["weather_code"][1]), "secs": 3},
                 {"v": "temp", "value": daily["temperature_2m_max"][1], "secs": 2.5}]
        return steps + _scroll("TOMORROW", "white")
    steps = [{"v": "icon", "name": _icon_name(cur["weather_code"], night=cur.get("is_day") == 0), "secs": 4},
             {"v": "temp", "value": cur["temperature_2m"], "secs": 3}]
    rain = daily["precipitation_probability_max"][0] or 0
    if rain >= int(entry.get("rain_over", 50)):
        steps += _scroll(f"RAIN {rain}%", "blue")
    return steps


def u_docker(entry, ctx):
    cs = _containers(ctx)
    only = [o.lower() for o in entry.get("only") or []]
    ignore = [o.lower() for o in entry.get("ignore") or []]
    if only:
        cs = [c for c in cs if c["name"].lower() in only]
    cs = sorted((c for c in cs if c["name"].lower() not in ignore), key=lambda c: c["name"])
    down = [c["name"] for c in cs if not c["running"]]
    if not down and entry.get("quiet_when_ok", False):
        return []
    steps = [{"v": "dots", "items": [[c["name"], c["running"]] for c in cs], "secs": float(entry.get("secs", 4))}]
    if down:
        steps += _scroll(", ".join(down) + " DOWN", "red")
    return steps


def u_unraid(entry, ctx):
    data, err = _gql(ctx, "{ array { state } }")
    if data is None:
        return [{"v": "alert", "color": "red", "secs": 2}] + _scroll("UNRAID NOT ANSWERING", "red")
    state = str((data.get("array") or {}).get("state", "?")).upper()
    if state != "STARTED":
        return [{"v": "alert", "color": "orange", "secs": 2}] + _scroll(f"ARRAY {state}", "orange")
    return [{"v": "heart", "secs": float(entry.get("secs", 4))}]


def u_plex(entry, ctx):
    sec = ctx.section("tautulli")
    url, key = sec.get("url"), sec.get("api_key")
    if not url or not key:
        raise SourceError("plex: set tautulli url and api_key in sources.yaml")
    res = ctx.http(url.rstrip("/") + "/api/v2?" + urllib.parse.urlencode({"apikey": key, "cmd": "get_activity"}),
                   ttl=int(sec.get("refresh_seconds", 30)))
    sessions = ((res.get("response") or {}).get("data") or {}).get("sessions") or []
    if not sessions:
        return []
    titles = []
    for s in sessions:
        t = s.get("grandparent_title") or s.get("title") or "?"
        if t not in titles:
            titles.append(t)
    return [{"v": "eq", "secs": 4}] + _scroll(" + ".join(titles), "purple")


def u_bins(entry, ctx):
    bins = ctx.section("family").get("bins") or []
    if not bins:
        raise SourceError("bins: add family.bins in sources.yaml")
    today = ctx.now.date()
    nxt = {}
    for b in bins:
        first = dt.date.fromisoformat(str(b["first"]))
        step = int(b.get("every_weeks", 1)) * 7
        d = first if first >= today else first + dt.timedelta(days=((today - first).days + step - 1) // step * step)
        nxt.setdefault(d, []).append(b)
    soonest = min(nxt)
    days = (soonest - today).days
    if days > int(entry.get("within_days", 1)):
        return []
    steps = []
    for b in nxt[soonest]:
        col = b.get("colour") or b.get("color") or next((c for c in ("grey", "blue", "green", "black", "brown", "red", "purple") if c in str(b["name"]).lower()), "grey")
        steps.append({"v": "bin", "color": col, "secs": 2.5})
    when = "TODAY" if days == 0 else "TOMORROW" if days == 1 else DAY3[soonest.weekday()]
    return steps + _scroll(f"BINS {when}", "white")


def u_countdown(entry, ctx):
    today = ctx.now.date()
    events = entry.get("events") or ctx.section("family").get("countdowns") or []
    found = []
    for ev in events:
        when, _ = _parse_date(ev["date"], today)
        days = (when - today).days
        if 0 <= days <= int(entry.get("within_days", 60)):
            found.append((days, ev))
    if not found:
        return []
    found.sort(key=lambda t: t[0])
    days, ev = found[0]
    col = ev.get("colour") or ev.get("color") or "orange"
    if days == 0:
        return [{"v": "effect", "name": "rainbow", "secs": 3}] + _scroll(f"IT'S {ev['name']}!", "rainbow")
    return [{"v": "number", "text": f"{days}D" if days < 100 else str(days), "color": col, "secs": 3}] + _scroll(f"TO {ev['name']}", col)


def u_birthdays(entry, ctx):
    today = ctx.now.date()
    steps = []
    for b in ctx.section("family").get("birthdays") or []:
        parts = str(b["date"]).split("-")
        when, _ = _parse_date("-".join(parts[-2:]), today)
        days = (when - today).days
        if days == 0:
            steps += [{"v": "effect", "name": "rainbow", "secs": 3}] + _scroll(f"HAPPY BIRTHDAY {b['name']}!")
        elif days <= int(entry.get("within_days", 7)):
            steps += [{"v": "number", "text": f"{days}D", "color": "pink", "secs": 2}] + _scroll(f"{b['name']}'S BIRTHDAY", "pink")
    return steps


def u_weekday(entry, ctx):
    day = DAYS[(ctx.now.weekday() + (1 if entry.get("day") == "tomorrow" else 0)) % 7]
    items = (entry.get("days") or {}).get(day) or []
    if isinstance(items, str):
        items = [items]
    return _scroll(" + ".join(_subst(i, ctx) for i in items), entry.get("color", "yellow")) if items else []


def u_homeassistant(entry, ctx):
    """Scroll an HA template; `color:` may also be a template, e.g.
    color: "{{ 'red' if is_state('binary_sensor.front_door', 'on') else 'green' }}"."""
    sec = ctx.section("homeassistant")
    url, token = sec.get("url"), sec.get("token")
    if not url or not token:
        raise SourceError("homeassistant: set url and token in sources.yaml")
    text_t = entry.get("template") or " ".join(str(l) for l in entry.get("lines") or [])
    col_t = str(entry.get("color", "rainbow"))
    out = str(ctx.http(url.rstrip("/") + "/api/template", ttl=int(sec.get("refresh_seconds", 30)),
                       headers={"Authorization": f"Bearer {token}"},
                       data={"template": f"{text_t}\n@@COLOR@@\n{col_t}"}, verify=sec.get("verify_ssl", True)))
    text, _, col = out.partition("@@COLOR@@")
    return _scroll(" ".join(text.split()), col.strip() or "rainbow")



def u_labman(entry, ctx):
    """Red alert for urgent problems (orange for warnings with ``only: warning``)."""
    s = sources.labman_summary(ctx)
    show, problems = sources.labman_alert(entry, s)
    if not show:
        return [] if entry.get("quiet_when_ok", True) else _scroll("LAB OK", "green")
    color = "red" if s["state"] == "critical" else "orange"
    first = f": {problems[0].get('title', '')}" if problems else ""
    return [{"v": "alert", "color": color, "secs": 2}] + _scroll((str(s.get("headline", "")) + first).upper(), color)



def u_calendar(entry, ctx):
    """Events scroll past in the calendar's colour (``color``, default cyan)."""
    events = sources.calendar_events(entry, ctx)
    if not events:
        return []
    today = ctx.now.date()
    text = " - ".join(f"{sources.day_name(d, today)} {t} {s}".replace("  ", " ") for d, t, s in events)
    return _scroll(text.upper(), entry.get("color", "cyan"))


def u_jellyfin(entry, ctx):
    titles = list(dict.fromkeys(title for _, title in sources.jellyfin_playing(ctx)))
    return [{"v": "eq", "secs": 4}] + _scroll(" + ".join(titles), "blue") if titles else []


def u_air(entry, ctx):
    air = sources.air_now(entry, ctx)
    if not air:
        return []
    col = "green" if air[0] <= 40 else "yellow" if air[0] <= 60 else "orange" if air[0] <= 80 else "red"
    return [{"v": "number", "text": str(air[0]), "color": col, "secs": 3}] + _scroll(f"AIR {air[1]}", col)


def u_pollen(entry, ctx):
    found = sources.pollen_today(entry, ctx)
    if not found:
        return []
    col = ("white", "green", "yellow", "orange", "red")[found[0][2]]
    return _scroll("POLLEN: " + ", ".join(f"{plant} {name}" for plant, name, _ in found), col)


def u_drawing(entry, ctx):
    return [sources.drawing_step({k: v for k, v in entry.items() if k != "text"}, ctx)]


UNICORN_SOURCES = {
    "clock": u_clock, "effect": u_effect, "text": u_text, "weather": u_weather,
    "docker": u_docker, "unraid": u_unraid, "plex": u_plex, "bins": u_bins, "countdown": u_countdown,
    "birthdays": u_birthdays, "weekday": u_weekday, "homeassistant": u_homeassistant,
    "labman": u_labman, "calendar": u_calendar, "jellyfin": u_jellyfin, "air": u_air, "pollen": u_pollen,
    "drawing": u_drawing,
}

NAMES = {
    "clock": "Clock", "effect": "Effect", "text": "Text", "weather": "Weather",
    "docker": "Containers", "unraid": "Unraid", "plex": "Plex", "bins": "Bins", "countdown": "Countdown",
    "birthdays": "Birthdays", "weekday": "Today", "homeassistant": "Home Assistant",
    "labman": "labman", "calendar": "Calendar", "jellyfin": "Jellyfin", "air": "Air quality", "pollen": "Pollen",
    "drawing": "Drawing",
}


def message_steps(text):
    return [{"v": "flash", "color": "white"}, {"v": "effect", "name": "rainbow", "secs": 1.5}] + _scroll(text, "rainbow")
