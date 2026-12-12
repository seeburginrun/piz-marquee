#!/usr/bin/env python3
"""Unicorn HAT HD simulator: the 16x16 RGB HAT in your terminal.

Shows what the piz-marquee Unicorn mode puts on the HAT, using the same visuals
code as the Pi.

Plain Python 3, no packages needed. Works in Windows Terminal, macOS and Linux.

  python unicorn_sim.py                    # demo: a lap of status and effects
  python unicorn_sim.py --show clock       # loop one visual (see --list)
  python unicorn_sim.py --list
  python unicorn_sim.py --text "HELLO"     # rainbow text
  python unicorn_sim.py --url http://unicorn.local:8080 --password secret
                                           # mirror a real Pi's LEDs live
  python unicorn_sim.py --gif out.gif      # save the demo as a GIF (needs Pillow)

Ctrl+C to quit. Weather icons by LoveBootCaptain (MIT).
"""
import argparse
import base64
import colorsys
import datetime as dt
import lzma
import math
import os
import random
import sys
import time
import urllib.request

H = 7
W = 17


# ── fonts (from the piz-marquee visuals module) ────────────

def _font(d):
    return {k: v.split() for k, v in d.items()}


FONT5x7 = _font({
    "A": ".###. #...# #...# ##### #...# #...# #...#", "B": "####. #...# #...# ####. #...# #...# ####.",
    "C": ".###. #...# #.... #.... #.... #...# .###.", "D": "####. #...# #...# #...# #...# #...# ####.",
    "E": "##### #.... #.... ####. #.... #.... #####", "F": "##### #.... #.... ####. #.... #.... #....",
    "G": ".###. #...# #.... #.### #...# #...# .####", "H": "#...# #...# #...# ##### #...# #...# #...#",
    "I": "### .#. .#. .#. .#. .#. ###", "J": "..### ...#. ...#. ...#. ...#. #..#. .##..",
    "K": "#...# #..#. #.#.. ##... #.#.. #..#. #...#", "L": "#.... #.... #.... #.... #.... #.... #####",
    "M": "#...# ##.## #.#.# #.#.# #...# #...# #...#", "N": "#...# #...# ##..# #.#.# #..## #...# #...#",
    "O": ".###. #...# #...# #...# #...# #...# .###.", "P": "####. #...# #...# ####. #.... #.... #....",
    "Q": ".###. #...# #...# #...# #.#.# #..#. .##.#", "R": "####. #...# #...# ####. #.#.. #..#. #...#",
    "S": ".#### #.... #.... .###. ....# ....# ####.", "T": "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
    "U": "#...# #...# #...# #...# #...# #...# .###.", "V": "#...# #...# #...# #...# #...# .#.#. ..#..",
    "W": "#...# #...# #...# #.#.# #.#.# #.#.# .#.#.", "X": "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
    "Y": "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..", "Z": "##### ....# ...#. ..#.. .#... #.... #####",
    "0": ".###. #...# #..## #.#.# ##..# #...# .###.", "1": ".#. ##. .#. .#. .#. .#. ###",
    "2": ".###. #...# ....# ...#. ..#.. .#... #####", "3": "##### ...#. ..#.. ...#. ....# #...# .###.",
    "4": "...#. ..##. .#.#. #..#. ##### ...#. ...#.", "5": "##### #.... ####. ....# ....# #...# .###.",
    "6": "..##. .#... #.... ####. #...# #...# .###.", "7": "##### ....# ...#. ..#.. .#... .#... .#...",
    "8": ".###. #...# #...# .###. #...# #...# .###.", "9": ".###. #...# #...# .#### ....# ...#. .##..",
    ".": ". . . . . . #", ",": ".. .. .. .. .. .# #.", ":": ". # . . # . .", ";": ".. .# .. .. .# #. ..",
    "!": "# # # # # . #", "?": ".###. #...# ....# ...#. ..#.. ..... ..#..", "'": "# # . . . . .",
    "-": ".... .... .... #### .... .... ....", "/": "....# ...#. ...#. ..#.. .#... .#... #....",
    "%": "##..# ##..# ...#. ..#.. .#... #..## #..##", "+": "..... ..#.. ..#.. ##### ..#.. ..#.. .....",
    "°": ".#. #.# .#. ... ... ... ...", "(": ".# #. #. #. #. #. .#", ")": "#. .# .# .# .# .# #.",
    "&": ".##.. #..#. #.#.. .#... #.#.# #..#. .##.#", "#": ".#.#. .#.#. ##### .#.#. ##### .#.#. .#.#.",
    " ": "... ... ... ... ... ... ...", "·": "... ... ... .#. ... ... ...",
})

FONT3x5 = _font({
    "0": "### #.# #.# #.# ###", "1": ".#. ##. .#. .#. ###", "2": "### ..# ### #.. ###",
    "3": "### ..# .## ..# ###", "4": "#.# #.# ### ..# ..#", "5": "### #.. ### ..# ###",
    "6": "### #.. ### #.# ###", "7": "### ..# ..# .#. .#.", "8": "### #.# ### #.# ###",
    "9": "### #.# ### ..# ###", "A": ".#. #.# ### #.# #.#", "D": "##. #.# #.# #.# ##.",
    "E": "### #.. ##. #.. ###", "F": "### #.. ##. #.. #..", "H": "#.# #.# ### #.# #.#",
    "I": "### .#. .#. .#. ###", "M": "#.# ### ### #.# #.#", "N": "##. #.# #.# #.# #.#",
    "O": "### #.# #.# #.# ###", "R": "##. #.# ##. #.# #.#", "S": ".## #.. .#. ..# ##.",
    "T": "### .#. .#. .#. .#.", "U": "#.# #.# #.# #.# ###", "W": "#.# #.# ### ### #.#",
    "Y": "#.# #.# .#. .#. .#.", "°": "## ## .. .. ..", "%": "#.# ..# .#. #.. #.#",
    "-": "... ... ### ... ...", ":": ". # . # .", " ": ". . . . .",
})


def small_text(text):
    """Rows for a string in the 3x5 font (1px spacing)."""
    rows = [""] * 5
    for i, ch in enumerate(text.upper()):
        g = FONT3x5.get(ch, FONT3x5[" "])
        for y in range(5):
            rows[y] += ("." if i else "") + g[y]
    return rows


def text_columns(text):
    cols = []
    for ch in text.upper():
        g = FONT5x7.get(ch) or FONT5x7["?"]
        for x in range(len(g[0])):
            cols.append([1.0 if g[y][x] == "#" else 0.0 for y in range(H)])
        cols.append([0.0] * H)
    return cols




class visuals:                     # the names unicorn_visuals expects from the shared module
    FONT5x7 = FONT5x7
    FONT3x5 = FONT3x5
    small_text = staticmethod(small_text)
    text_columns = staticmethod(text_columns)


# ── embedded data ────────────────────────────────────────

_ICONS_B64 = """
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
ZMDeAAHcU/ulEgBswzovscRn+wIAAAAABFla
"""

def _load_icons():
    out = {}
    for part in lzma.decompress(base64.b64decode(_ICONS_B64)).split(b"\x00SEP\x00"):
        head, data = part.split(b"\n", 1)
        name, n, w = head.decode().split(":")
        n, w = int(n), int(w)
        frames = []
        for i in range(n):
            fr = []
            for y in range(16):
                row = []
                for x in range(16):
                    o = (y * w + i * 16 + x) * 3
                    row.append((data[o] / 255, data[o + 1] / 255, data[o + 2] / 255))
                fr.append(row)
            frames.append(fr)
        out[name] = frames
    return out


ICONS = _load_icons()


# ── visuals (from the piz-marquee unicorn_visuals module) ──

N = 16
FPS = 20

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

def _icon_frames(name):
    return ICONS.get(name, [])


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


SHOW = {
    "clock": ("Hours over minutes in time-of-day colours, seconds comet", lambda: v_clock(8)),
    "weather": ("Animated rain icon, then the temperature", lambda: chain(v_icon("rain", 4), v_temp(12, 3))),
    "sunny": ("Sunny icon, then a warm temperature", lambda: chain(v_icon("clear-day", 4), v_temp(24, 3))),
    "containers": ("A square per container, two stopped", lambda: chain(v_dots(DEMO_DOCKERS, 4), v_scroll("KAVITA, RADARR DOWN", "red"))),
    "unraid": ("Beating heart while the array is started", lambda: v_heart(5)),
    "plex": ("Equaliser and what's playing", lambda: chain(v_eq(4), v_scroll("BLUEY", "purple"))),
    "bins": ("Bins in their colours", lambda: chain(v_bin("grey", 2.5), v_bin("green", 2.5), v_scroll("BINS TOMORROW", "white"))),
    "countdown": ("Days to go, then the event", lambda: chain(v_number("9D", "orange", 3), v_scroll("TO HALLOWEEN", "orange"))),
    "message": ("Quick message", lambda: chain(v_flash("white"), EFFECTS["rainbow"](1.5), v_scroll("DINNER IS READY!", "rainbow"))),
}
for _k in EFFECTS:
    SHOW.setdefault(_k, (f"Effect: {_k}", (lambda k=_k: EFFECTS[k](10))))

DEMO_DOCKERS = [[n, n not in ("kavita", "radarr")] for n in
                ["adguard", "audiobookshelf", "authentik", "dozzle", "kavita", "komga", "plex", "postgres",
                 "radarr", "redis", "sonarr", "swag", "tautulli", "vaultwarden", "prowlarr", "cloudflared"]]


def chain(*gens):
    for g in gens:
        yield from g


def demo():
    for k in ("clock", "weather", "containers", "unraid", "plex", "bins", "countdown", "message"):
        yield from SHOW[k][1]()
    for k in ("candle", "plasma", "fire", "matrix", "stars"):
        yield from EFFECTS[k](6)


# ── live mirror of a real Pi ─────────────────────────────

def mirror(url, user, password):
    req = urllib.request.Request(url.rstrip("/") + "/api/unicorn/leds")
    if password:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode())
    while True:
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                b = r.read()
            yield [[(b[(y * 16 + x) * 3] / 255, b[(y * 16 + x) * 3 + 1] / 255, b[(y * 16 + x) * 3 + 2] / 255)
                     for x in range(16)] for y in range(16)], 0.1
        except Exception as e:
            yield from v_scroll(f"CANNOT REACH THE PI", "red")


# ── output ───────────────────────────────────────────────

def play_terminal(frames, brightness):
    if os.name == "nt":
        os.system("")
    if not sys.stdout.isatty():
        sys.exit("Run this in a terminal (Windows Terminal, macOS Terminal, Linux).")
    sys.stdout.write("\x1b[?25l\x1b[2J")
    edge = "\x1b[38;2;60;60;68m"
    try:
        for f, secs in frames:
            out = ["\x1b[H", edge, "  ┌", "─" * 34, "┐\n"]
            for row in f:
                out.append(edge + "  │ ")
                for r, g, b in row:
                    c = [int(max(0, min(1, v)) * 255 * brightness) for v in (r, g, b)]
                    if max(c) < 20:
                        out.append("\x1b[38;2;34;34;40m▪ ")
                    else:
                        out.append("\x1b[38;2;%d;%d;%dm██" % tuple(c))
                out.append(edge + "│\n")
            out += [edge, "  └", "─" * 34, "┘\x1b[0m\n", "  \x1b[2mUNICORN HAT HD · 16×16\x1b[0m\n"]
            sys.stdout.write("".join(out))
            sys.stdout.flush()
            time.sleep(secs)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?25h\n")


def save_gif(path, frames, brightness, scale=14, max_seconds=120):
    try:
        from PIL import Image, ImageChops, ImageDraw, ImageFilter
    except ImportError:
        sys.exit("--gif needs Pillow: pip install pillow")
    size = 16 * scale + 2 * scale
    imgs, durs, total = [], [], 0.0
    for f, secs in frames:
        im = Image.new("RGB", (size, size), (11, 11, 13))
        glow = Image.new("RGB", (size, size), (0, 0, 0))
        d, dg = ImageDraw.Draw(im), ImageDraw.Draw(glow)
        for y in range(16):
            for x in range(16):
                c = tuple(int(max(0, min(1, v)) * 255 * brightness) for v in f[y][x])
                x0, y0 = scale + x * scale + 3, scale + y * scale + 3
                box = [x0, y0, x0 + scale - 7, y0 + scale - 7]
                d.rectangle(box, fill=c if max(c) >= 20 else (30, 30, 36))
                if max(c) >= 20:
                    dg.rectangle([box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3], fill=tuple(v // 2 for v in c))
        imgs.append(ImageChops.add(im, glow.filter(ImageFilter.GaussianBlur(5))))
        durs.append(max(20, int(secs * 1000)))
        total += secs
        if total > max_seconds:
            break
    imgs[0].save(path, save_all=True, append_images=imgs[1:], loop=0, duration=durs)
    print(f"Saved {len(imgs)} frames ({total:.0f}s) to {path}")


def main():
    ap = argparse.ArgumentParser(description="Simulate the Unicorn HAT HD (16x16 RGB)")
    ap.add_argument("--show", choices=sorted(SHOW), help="loop one visual")
    ap.add_argument("--list", action="store_true", help="list the visuals")
    ap.add_argument("--text", help="scroll this text in rainbow")
    ap.add_argument("--url", help="mirror a real Pi, e.g. http://unicorn.local:8080")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password")
    ap.add_argument("--brightness", type=int, default=100, help="10-100")
    ap.add_argument("--gif", help="save to an animated GIF instead of playing (needs Pillow)")
    args = ap.parse_args()
    if args.list:
        for k, (desc, _) in sorted(SHOW.items()):
            print(f"  {k:<11} {desc}")
        return
    once = args.gif is not None

    def frames():
        if args.url:
            yield from mirror(args.url, args.user, args.password)
            return
        while True:
            if args.show:
                yield from SHOW[args.show][1]()
            elif args.text:
                yield from v_scroll(args.text, "rainbow")
            else:
                yield from demo()
            if once:
                return

    b = max(10, min(100, args.brightness)) / 100
    if args.gif:
        save_gif(args.gif, frames(), b)
    else:
        play_terminal(frames(), b)


if __name__ == "__main__":
    main()
