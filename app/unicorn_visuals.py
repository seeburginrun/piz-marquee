"""Unicorn HAT HD visuals: 16x16 RGB frames for the Unicorn driver.

Every visual is a generator of (frame, seconds), where frame is a list of 16 rows
of 16 (r, g, b) tuples with values 0.0-1.0.

The effects are written for this project, inspired by Pimoroni's Unicorn HAT HD
examples (rainbow, candle, forest fire, stars, matrix, game of life, demo shaders).
Weather icons: animated 16x16 strips by LoveBootCaptain (MIT), from the same repo.
"""
import colorsys
import datetime as dt
import math
import os
import random

import visuals   # fonts shared with the Scroll Bot

N = 16
FPS = 20
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "vendor", "weather-icons")

COLOURS = {
    "red": (1, 0.08, 0.05), "green": (0.1, 1, 0.2), "blue": (0.1, 0.35, 1), "yellow": (1, 0.85, 0.05),
    "orange": (1, 0.45, 0.02), "purple": (0.6, 0.15, 1), "pink": (1, 0.3, 0.6), "white": (1, 1, 1),
    "grey": (0.45, 0.45, 0.5), "black": (0.2, 0.2, 0.22), "brown": (0.55, 0.3, 0.1), "cyan": (0.1, 0.9, 1),
}


def colour(c, default="white"):
    if isinstance(c, (list, tuple)) and len(c) == 3:
        return tuple(float(v) / (255 if max(c) > 1 else 1) for v in c)
    return COLOURS.get(str(c or default).lower(), COLOURS[default])


def blank():
    return [[(0.0, 0.0, 0.0)] * N for _ in range(N)]


def hsv(h, s=1.0, v=1.0):
    return colorsys.hsv_to_rgb(h % 1.0, max(0, min(1, s)), max(0, min(1, v)))


def stamp(f, rows, x0, y0, col):
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == "#" and 0 <= x0 + x < N and 0 <= y0 + y < N:
                f[y0 + y][x0 + x] = col
    return f


def text_width(rows):
    return len(rows[0]) if rows else 0


def big_rows(text):
    """5x7 font rows for short text (1px spacing)."""
    rows = [""] * 7
    for i, ch in enumerate(str(text).upper()):
        g = visuals.FONT5x7.get(ch) or visuals.FONT5x7["?"]
        for y in range(7):
            rows[y] += ("." if i else "") + g[y]
    return rows


# ── text ─────────────────────────────────────────────────

def v_scroll(text, col="rainbow", speed=20):
    cols = visuals.text_columns(str(text).upper())
    pad = [[0.0] * 7] * N
    allc = pad + cols + pad
    rainbow = str(col) == "rainbow"
    base = None if rainbow else colour(col)
    for x in range(len(allc) - N + 1):
        f = blank()
        for cx in range(N):
            column = allc[x + cx]
            c = hsv((x + cx) / 40.0) if rainbow else base
            for y in range(7):
                if column[y]:
                    f[4 + y][cx] = c
        yield f, 1.0 / speed


def v_number(text, col="white", secs=3):
    rows = big_rows(str(text)[:3])
    f = blank()
    w = text_width(rows)
    stamp(f, rows, max(0, (N - w) // 2), 4, colour(col))
    yield f, secs


# ── clock: hours on top, minutes below, a seconds comet round the edge ──

def _ring():
    pts = [(x, 0) for x in range(8, N)] + [(N - 1, y) for y in range(1, N)] + \
          [(x, N - 1) for x in range(N - 2, -1, -1)] + [(0, y) for y in range(N - 2, -1, -1)] + \
          [(x, 0) for x in range(1, 8)]
    return pts[:60]


RING = _ring()


def v_clock(secs=5):
    for i in range(int(secs * 4)):
        now = dt.datetime.now()
        h = now.hour + now.minute / 60
        hue = 0.66 - 0.53 * (1 - abs(h - 12) / 12)          # night blue -> midday yellow
        f = blank()
        hh, mm = visuals.small_text(now.strftime("%H")), visuals.small_text(now.strftime("%M"))
        stamp(f, hh, 4, 2, hsv(hue, 0.9, 1))
        stamp(f, mm, 4, 9, hsv(hue + 0.5, 0.35, 0.9))
        s = now.second + now.microsecond / 1e6
        for k in range(6):                                    # comet with a fading tail
            idx = int(s * 1) - k
            x, y = RING[idx % 60]
            f[y][x] = hsv(hue + 0.1, 0.6, 1 - k / 6)
        yield f, 0.25


# ── icons and data cards ─────────────────────────────────

_ICON_CACHE = {}


def _icon_frames(name):
    if name in _ICON_CACHE:
        return _ICON_CACHE[name]
    frames = []
    try:
        from PIL import Image
        img = Image.open(os.path.join(ICON_DIR, f"{name}.png")).convert("RGB")
        for i in range(img.width // N):
            fr = blank()
            for y in range(N):
                for x in range(N):
                    r, g, b = img.getpixel((i * N + x, y))
                    fr[y][x] = (r / 255, g / 255, b / 255)
            frames.append(fr)
    except Exception:
        frames = []
    _ICON_CACHE[name] = frames
    return frames


def v_icon(name, secs=3):
    frames = _icon_frames(name) or _icon_frames("error")
    if not frames:
        yield from v_number("?", "white", secs)
        return
    n = int(secs / 0.25)
    for i in range(max(1, n)):
        yield frames[i % len(frames)], 0.25


def temp_colour(t):
    return hsv(0.66 - max(0.0, min(1.0, (t + 5) / 35)) * 0.66, 0.9, 1)


def v_temp(value, secs=3):
    t = round(float(value))
    rows = big_rows(str(t))
    f = blank()
    w = text_width(rows)
    x0 = max(0, (N - w - 4) // 2)
    c = temp_colour(t)
    stamp(f, rows, x0, 5, c)
    stamp(f, [".#.", "#.#", ".#."], min(N - 3, x0 + w + 1), 5, c)
    yield f, secs


def v_drawing(rows, secs=5):
    """A drawing from the admin page: 16 rows of 16 colours, six hex digits each."""
    f = blank()
    for y, row in enumerate(rows[:N]):
        for x in range(min(N, len(row) // 6)):
            f[y][x] = tuple(int(row[x * 6 + i:x * 6 + i + 2], 16) / 255 for i in (0, 2, 4))
    yield f, secs


def v_dots(items, secs=4):
    """One square per container: dim green when running, flashing red when stopped."""
    n = len(items)
    pitch, size = (3, 2) if n <= 25 else (2, 1) if n <= 64 else (1, 1)
    per_row = max(1, (N + (pitch - size)) // pitch)
    for i in range(int(secs * 4)):
        f = blank()
        for k, (name, ok) in enumerate(items[: per_row * per_row]):
            gx, gy = (k % per_row) * pitch, (k // per_row) * pitch
            c = (0.05, 0.5, 0.12) if ok else ((1, 0.05, 0.03) if i % 2 == 0 else (0.35, 0, 0))
            for yy in range(size):
                for xx in range(size):
                    if gx + xx < N and gy + yy < N:
                        f[gy + yy][gx + xx] = c
        yield f, 0.25


BIN = ["...######.......", "..########......", ".##########.....", "..#........#....",
       "..########......", "..########......", "..########......", "..########......",
       "..########......", "..########......", "..########......", "..########......",
       "...######.......", "..##....##......", "..##....##......", "................"]


def v_bin(col="grey", secs=3):
    c = colour(col, "grey")
    f = blank()
    for y, row in enumerate(BIN):
        for x, ch in enumerate(row):
            if ch == "#":
                shade = 1.0 if y < 3 else 0.75 if x in (2, 9) else 0.9
                f[y][x + 3] = tuple(v * shade for v in c) if y not in (13, 14) else (0.25, 0.25, 0.25)
    yield f, secs


def v_eq(secs=4):
    bars = [random.random() * N for _ in range(N)]
    for _ in range(int(secs * FPS)):
        f = blank()
        for x in range(N):
            bars[x] = bars[x] * 0.5 + random.random() ** 1.4 * N * 0.5
            for k in range(int(bars[x])):
                f[N - 1 - k][x] = hsv(0.33 - 0.33 * k / N, 1, 0.9)
        yield f, 1 / FPS


HEART = ["................", "..###......###..", ".#####....#####.", "#######..#######",
         "################", "################", "################", ".##############.",
         "..############..", "...##########...", "....########....", ".....######.....",
         "......####......", ".......##.......", "................", "................"]


def v_heart(secs=4, bpm=72):
    beat = 60 / bpm
    t = 0.0
    while t < secs:
        phase = (t % beat) / beat
        pulse = 1.0 if phase < 0.12 or 0.25 < phase < 0.37 else 0.45
        f = blank()
        for y, row in enumerate(HEART):
            for x, ch in enumerate(row):
                if ch == "#":
                    f[y][x] = (pulse, 0.03 * pulse, 0.08 * pulse)
        yield f, 0.05
        t += 0.05


def v_alert(col="red", secs=3):
    c = colour(col, "red")
    for i in range(int(secs * 4)):
        f = blank()
        if i % 2 == 0:
            for k in range(2, 14):
                f[k][k] = f[k][N - 1 - k] = c
                if k + 1 < 14:
                    f[k][k + 1] = f[k][N - 2 - k] = c
        yield f, 0.25


def v_flash(col="white"):
    c = colour(col)
    for _ in range(2):
        yield [[c] * N for _ in range(N)], 0.1
        yield blank(), 0.1


# ── effects ──────────────────────────────────────────────

def e_rainbow(secs):
    for i in range(int(secs * FPS)):
        t = i / FPS
        yield [[hsv((x + y) / 32 + t * 0.15, 1, 0.9) for x in range(N)] for y in range(N)], 1 / FPS


def e_plasma(secs):
    for i in range(int(secs * FPS)):
        t = i / FPS
        f = []
        for y in range(N):
            row = []
            for x in range(N):
                v = (math.sin(x * 0.4 + t * 1.7) + math.sin(y * 0.35 - t * 1.3)
                     + math.sin((x + y) * 0.25 + t) + math.sin(math.hypot(x - 7.5, y - 7.5) * 0.5 - t * 2))
                row.append(hsv(v / 8 + t * 0.05, 0.9, 0.85))
            f.append(row)
        yield f, 1 / FPS


def e_swirl(secs):
    for i in range(int(secs * FPS)):
        step = i * 0.6
        f = []
        for y in range(N):
            row = []
            for x in range(N):
                dx, dy = x - 7.5, y - 7.5
                dist = math.hypot(dx, dy) / 2
                a = step / 10 + dist * 1.5
                s, c = math.sin(a), math.cos(a)
                xs, ys = dx * c - dy * s, dx * s + dy * c
                r = max(0.0, min(1.0, (abs(xs + ys) * 12 - 20) / 255))
                row.append((r, max(0.0, min(1.0, r + s * 0.5)), max(0.0, min(1.0, r + c * 0.5))))
            f.append(row)
        yield f, 1 / FPS


def e_checker(secs):
    for i in range(int(secs * FPS)):
        a = i / 15
        s, c = math.sin(a), math.cos(a)
        zoom = 2.2 + math.sin(i / 25) * 1.2
        f = []
        for y in range(N):
            row = []
            for x in range(N):
                dx, dy = x - 7.5, y - 7.5
                xs, ys = (dx * c - dy * s) / zoom, (dx * s + dy * c) / zoom
                on = (math.floor(xs) + math.floor(ys)) % 2 == 0
                row.append(hsv(i / 200, 0.8, 0.9) if on else (0.02, 0.02, 0.05))
            f.append(row)
        yield f, 1 / FPS


def _heat_palette(v):
    v = max(0.0, min(1.0, v))
    return (min(1.0, v * 1.8), max(0.0, min(1.0, v * 1.8 - 0.55)) * 0.8, max(0.0, v * 2.5 - 2.0) * 0.6)


def e_fire(secs):
    heat = [[0.0] * N for _ in range(N + 1)]
    for _ in range(int(secs * FPS)):
        for x in range(N):                                   # fresh embers along the bottom
            heat[N][x] = random.uniform(0.75, 1.0) if random.random() < 0.6 else random.uniform(0.0, 0.3)
        new = [row[:] for row in heat]
        for y in range(N):
            for x in range(N):
                below = (heat[y + 1][x] * 2 + heat[y + 1][(x - 1) % N] + heat[y + 1][(x + 1) % N]) / 4
                new[y][x] = max(0.0, below * random.uniform(0.86, 0.985) - 0.008)
        heat = new
        yield [[_heat_palette(heat[y][x]) for x in range(N)] for y in range(N)], 1 / FPS


def e_candle(secs):
    heat = [[0.0] * N for _ in range(N)]
    step = 0
    for _ in range(int(secs * FPS)):
        step += random.randint(0, 15)
        for x in (6, 7, 8, 9):
            heat[15][x] = heat[14][x] = 2.0
        new = [[0.0] * N for _ in range(N)]
        for y in range(N):
            sway = math.sin(y / 30 + step / 10) * ((16 - y) / 20)
            for x in range(N):
                v = 0.0
                for i in range(3):
                    for j in range(3):
                        sx, sy = x + i + sway - 1, y + j
                        if 0 <= sy < N and 0 <= sx < N - 1:
                            ix = int(sx)
                            fr = sx - ix
                            v += heat[sy][ix] * (1 - fr) + heat[sy][ix + 1] * fr
                new[y][x] = v / 10
        heat = new
        f = []
        for y in range(N):
            row = []
            for x in range(N):
                v = min(1.0, heat[y][x] / 0.8)
                row.append(hsv(0.02 + v * 0.1, 1 - v * 0.6, v * (0.5 if v < 0.3 else 1)))
            f.append(row)
        yield f, 1 / FPS


def e_stars(secs):
    stars = [[random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(0.1, 1)] for _ in range(40)]
    for _ in range(int(secs * FPS)):
        f = blank()
        for s in stars:
            s[2] -= 0.02
            if s[2] <= 0.02:
                s[:] = [random.uniform(-1, 1), random.uniform(-1, 1), 1.0]
            x, y = int(7.5 + s[0] / s[2] * 4), int(7.5 + s[1] / s[2] * 4)
            if 0 <= x < N and 0 <= y < N:
                b = min(1.0, (1 - s[2]) * 1.3)
                f[y][x] = (b, b, b * 0.9 + 0.1)
        yield f, 1 / FPS


def e_matrix(secs):
    drops = [[random.randrange(N), random.uniform(-N, 0), random.uniform(0.3, 0.8)] for _ in range(14)]
    for _ in range(int(secs * FPS)):
        f = blank()
        for d in drops:
            d[1] += d[2]
            if d[1] - 8 > N:
                d[:] = [random.randrange(N), random.uniform(-6, 0), random.uniform(0.3, 0.8)]
            head = int(d[1])
            for k in range(8):
                y = head - k
                if 0 <= y < N:
                    f[y][d[0]] = (0.7, 1, 0.7) if k == 0 else (0, max(0.08, 1 - k / 8), 0)
        yield f, 1 / FPS


def e_life(secs):
    grid = [[random.random() < 0.3 for _ in range(N)] for _ in range(N)]
    hue = random.random()
    still = 0
    for i in range(int(secs * 8)):
        new = [[False] * N for _ in range(N)]
        for y in range(N):
            for x in range(N):
                n = sum(grid[(y + dy) % N][(x + dx) % N] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
                new[y][x] = n == 3 or (grid[y][x] and n == 2)
        still = still + 1 if new == grid else 0
        grid = new if still < 6 else [[random.random() < 0.3 for _ in range(N)] for _ in range(N)]
        yield [[hsv(hue + (x + y) / 64, 0.8, 0.9) if grid[y][x] else (0, 0, 0) for x in range(N)] for y in range(N)], 1 / 8


EFFECTS = {
    "rainbow": e_rainbow, "plasma": e_plasma, "swirl": e_swirl, "checker": e_checker, "fire": e_fire,
    "candle": e_candle, "stars": e_stars, "matrix": e_matrix, "life": e_life,
    "equaliser": v_eq, "heart": v_heart,
}


def step_frames(step, scroll_speed=20):
    v = step.get("v")
    secs = float(step.get("secs") or 4)
    if v == "clock":
        return v_clock(secs)
    if v == "icon":
        return v_icon(step.get("name", "cloudy"), secs)
    if v == "temp":
        return v_temp(step.get("value", 0), secs)
    if v == "dots":
        return v_dots(step.get("items") or [], secs)
    if v == "drawing":
        return v_drawing(step.get("rows") or [], secs)
    if v == "bin":
        return v_bin(step.get("color", "grey"), secs)
    if v == "number":
        return v_number(step.get("text", ""), step.get("color", "white"), secs)
    if v == "scroll":
        return v_scroll(step.get("text", ""), step.get("color", "rainbow"), scroll_speed)
    if v == "eq":
        return v_eq(secs)
    if v == "heart":
        return v_heart(secs)
    if v == "alert":
        return v_alert(step.get("color", "red"), secs)
    if v == "flash":
        return v_flash(step.get("color", "white"))
    if v == "effect":
        return EFFECTS.get(step.get("name"), e_rainbow)(secs)
    return v_scroll(str(step.get("text") or v or "?"), "white", scroll_speed)
