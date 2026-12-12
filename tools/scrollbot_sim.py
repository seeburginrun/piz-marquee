#!/usr/bin/env python3
"""Scroll Bot simulator: the 17x7 LED mouth of a Pimoroni Scroll Bot, in your terminal.

A proof of concept for running piz-marquee content on a Scroll Bot (Pi Zero W +
Scroll pHAT HD). The LED panel is the robot's mouth, so the visuals are mouths,
waveforms, icons and graphs, with text scrolling only where words are needed.
Each LED has its own brightness (like the real hardware), and the default colour
mimics white LEDs behind the bot's orange acrylic.

Plain Python 3, no packages needed. Works in Windows Terminal, macOS and Linux.

  python scrollbot_sim.py                    # demo playlist
  python scrollbot_sim.py --list             # list every visual
  python scrollbot_sim.py --show wave        # loop one visual
  python scrollbot_sim.py --text "HELLO"     # talk, then scroll your text
  python scrollbot_sim.py --url http://192.168.1.50:8080 --password secret
                                             # live pages from a piz-marquee
  python scrollbot_sim.py --tint white       # bare pHAT colours instead of the bot
  python scrollbot_sim.py --gif out.gif      # save the demo as a GIF (needs Pillow)

Ctrl+C to quit.
"""
import argparse
import base64
import datetime as dt
import json
import math
import os
import random
import re
import sys
import time
import urllib.request

W, H = 17, 7
FPS = 20


# ── canvas helpers ───────────────────────────────────────

def blank(v=0.0):
    return [[v] * W for _ in range(H)]


def sprite(rows, b=1.0, dim=0.35):
    """'#' = full, '+' = dim, anything else off. Centred on the 17x7 panel."""
    g = blank()
    h, w = len(rows), max(len(r) for r in rows)
    oy, ox = (H - h) // 2, (W - w) // 2
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == "#":
                g[oy + y][ox + x] = b
            elif c == "+":
                g[oy + y][ox + x] = b * dim
    return g


def stamp(g, rows, x0, y0, b=1.0):
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == "#" and 0 <= x0 + x < W and 0 <= y0 + y < H:
                g[y0 + y][x0 + x] = b
    return g


# ── fonts ────────────────────────────────────────────────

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


# ── mouth sprites (the whole panel is the mouth) ─────────

E = "." * W
MOUTHS = {
    "flat":  [E, E, E, "#" * W, E, E, E],
    "smile": [E, "#...............#", ".#.............#.", "..##.........##..",
              "....##.....##....", "......#####......", E],
    "frown": [E, "......#####......", "....##.....##....", "..##.........##..",
              ".#.............#.", "#...............#", E],
    "o_small": [E, E, "......#####......", ".....#.....#.....", "......#####......", E, E],
    "o_big": ["......#####......", "....##.....##....", "...#.........#...", "...#.........#...",
              "...#.........#...", "....##.....##....", "......#####......"],
    "tongue_mid":   [E, E, "#" * W, "......+++++......", "......+++++......", ".......+++.......", E],
    "tongue_left":  [E, E, "#" * W, ".....+++++.......", ".....+++++.......", "......+++........", E],
    "tongue_right": [E, E, "#" * W, ".......+++++.....", ".......+++++.....", "........+++......", E],
    "teeth_open": [".###.###.###.###.", ".###.###.###.###.", E, E, E, ".###.###.###.###.", ".###.###.###.###."],
    "teeth_shut": [E, ".###.###.###.###.", ".###.###.###.###.", E, ".###.###.###.###.", ".###.###.###.###.", E],
    "teeth_bite": [E, E, ".###.###.###.###.", E, ".###.###.###.###.", E, E],
}


def mouth(name, b=1.0):
    return sprite(MOUTHS[name], b)


ICONS = {
    "sun":   ["...#...", ".#...#.", "..###..", "#.###.#", "..###..", ".#...#.", "...#..."],
    "cloud": [".......", "..##...", ".#..##.", "#.....#", ".#####.", ".......", "......."],
    "rain":  ["..##...", ".#..##.", "#.....#", ".#####.", ".......", ".#.#.#.", "#.#.#.."],
    "snow":  ["..##...", ".#..##.", "#.....#", ".#####.", ".......", "#.#.#.#", "......."],
    "storm": ["..##...", ".#..##.", "#.....#", ".##.##.", "...#...", "..#....", "...#..."],
    "bin":   ["..#..", "#####", ".#.#.", ".#.#.", ".#.#.", ".###.", ".#.#."],
}


def icon_with_text(icon, text):
    """A 7px-tall icon on the left, 3x5 text centred in the space on the right."""
    g = blank()
    ic = ICONS[icon]
    stamp(g, ic, 0, 0, b=0.55)                  # dimmer icon keeps it apart from the text
    t = small_text(text)
    iw, tw = len(ic[0]), len(t[0])
    x0 = iw + max(1, (W - iw - tw) // 2)
    stamp(g, t, min(x0, W - tw), 1)
    return g


# ── visuals: generators of (grid, seconds) ───────────────

def v_clock(seconds=4):
    for i in range(int(seconds * 2)):
        t = dt.datetime.now()
        g = blank()
        stamp(g, small_text(t.strftime("%H")), 0, 1)
        if i % 2 == 0:
            g[2][8] = g[4][8] = 1.0
        stamp(g, small_text(t.strftime("%M")), 10, 1)
        yield g, 0.5


def v_teeth():
    seq = [("teeth_shut", 0.5)] + [("teeth_open", 0.1), ("teeth_shut", 0.1)] * 5 + \
          [("teeth_open", 0.7), ("teeth_shut", 0.12), ("teeth_bite", 0.5), ("teeth_shut", 0.3)]
    for name, s in seq:
        yield mouth(name), s


def v_wave(seconds=3.0, loud=1.0):
    """Talking waveform like an audio trace: jagged peaks mirrored about the
    middle row, brightest along the centre line."""
    phase = random.random() * 10
    seeds = [random.uniform(0.6, 1.6) for _ in range(3)]
    for f in range(int(seconds * FPS)):
        t = f / FPS
        # syllables: bursts of sound with short gaps
        env = min(1.0, max(0.0, (math.sin(t * 7.0 + phase) + 0.45) / 1.45)) ** 0.6 \
            * (0.65 + 0.35 * math.sin(t * 1.9 + phase)) * loud
        g = blank()
        g[3] = [0.45] * W                       # the centre line is always lit
        for x in range(W):
            spiky = (abs(math.sin(x * seeds[0] + t * 23)) * abs(math.sin(x * seeds[1] * 0.6 - t * 9))
                     + 0.35 * abs(math.sin(x * seeds[2] * 2.1 + t * 31)))
            taper = 1 - (abs(x - 8) / 9.5) ** 2  # quieter towards the corners of the mouth
            h = min(3.0, env * spiky * taper * 4.2)
            for y in range(H):
                d = abs(y - 3)
                if 0 < d <= h:
                    g[y][x] = 1.0 - 0.18 * (d - 1)
                elif 0 < d and d - h < 0.6:
                    g[y][x] = 0.2               # soft tip
            if h >= 0.5:
                g[3][x] = 1.0
        yield g, 1 / FPS


def v_morph(names, holds, b=1.0):
    for name, s in zip(names, holds):
        yield mouth(name, b), s


def v_smile():
    yield from v_morph(["flat", "smile", "flat", "smile"], [0.3, 1.2, 0.12, 1.2])


def v_frown():
    yield from v_morph(["flat", "frown"], [0.3, 1.6])


def v_surprised():
    yield from v_morph(["flat", "o_small", "o_big", "o_small", "o_big"], [0.3, 0.15, 1.0, 0.12, 0.9])


def v_tongue():
    yield mouth("smile"), 0.5
    yield mouth("flat"), 0.15
    for name in ["tongue_mid", "tongue_left", "tongue_right"] * 3 + ["tongue_mid"]:
        yield mouth(name), 0.18
    yield mouth("smile"), 0.6


def v_yawn():
    for b, name, s in [(1, "flat", 0.3), (1, "o_small", 0.3), (1, "o_big", 1.4), (1, "o_small", 0.3),
                       (0.6, "flat", 0.6), (0.3, "flat", 0.6), (0.1, "flat", 0.6)]:
        yield mouth(name, b), s


def v_equaliser(seconds=4.0):
    bars = [random.random() * 7 for _ in range(W)]
    for _ in range(int(seconds * FPS)):
        g = blank()
        for x in range(0, W, 2):
            bars[x] = bars[x] * 0.55 + (random.random() ** 1.5 * 7) * 0.45
            for k in range(int(round(bars[x]))):
                g[H - 1 - k][x] = 0.35 + 0.65 * (k + 1) / 7
        yield g, 1 / FPS


def v_heartbeat(seconds=4.0, bpm=70):
    beat = [3, 3, 3, 2, 3, 3, 4, 0, 6, 3, 3, 2, 2, 3]       # one ECG beat, a row per column
    period = max(len(beat), int(FPS * 60 / bpm))
    line = []
    for f in range(int(seconds * FPS)):
        i = f % period
        line.append(beat[i] if i < len(beat) else 3)
        recent = line[-W:]
        g = blank()
        for x, y in enumerate(recent):
            xx = W - len(recent) + x
            b = max(0.15, 1 - (len(recent) - 1 - x) / W)       # older trace fades
            g[y][xx] = b
            if x and abs(recent[x - 1] - y) > 1:              # join the spike
                for yy in range(min(recent[x - 1], y), max(recent[x - 1], y)):
                    g[yy][xx] = max(g[yy][xx], b * 0.8)
        yield g, 1 / FPS


def v_rain(seconds=4.0, intensity=0.6):
    drops = []
    for _ in range(int(seconds * FPS)):
        if random.random() < intensity:
            drops.append([random.randrange(W), 0.0, random.uniform(0.5, 1.0)])
        g = blank()
        for d in drops:
            d[1] += 0.45
            y = int(d[1])
            if y < H:
                g[y][d[0]] = d[2]
                if y > 0:
                    g[y - 1][d[0]] = max(g[y - 1][d[0]], d[2] * 0.3)
        drops = [d for d in drops if d[1] < H + 1]
        yield g, 1 / FPS


def v_graph(values, seconds=3.0):
    """Bar graph, a column per value (e.g. the next 17 hours of temperature)."""
    values = list(values)[-W:]
    lo, hi = min(values), max(values)
    g = blank()
    x0 = W - len(values)
    for i, v in enumerate(values):
        h = 1 + round((v - lo) / ((hi - lo) or 1) * (H - 1))
        for k in range(h):
            g[H - 1 - k][x0 + i] = 0.3 + 0.7 * (k + 1) / H
    for x in range(1, W + 1):                              # grow in from the left
        yield [[g[y][c] if c < x else 0.0 for c in range(W)] for y in range(H)], 0.03
    yield g, seconds


def v_plasma(seconds=4.0):
    for f in range(int(seconds * FPS)):
        t = f / FPS
        g = blank()
        for y in range(H):
            for x in range(W):
                v = (math.sin(x * 0.45 + t * 2) + math.sin((x + y) * 0.3 + t * 1.3)
                     + math.sin(math.hypot(x - 8, y - 3) * 0.6 - t * 2.5))
                g[y][x] = ((v + 3) / 6) ** 2.2
        yield g, 1 / FPS


def v_static(grid, seconds=3.0):
    yield grid, seconds


def v_scroll(text, speed=20):
    cols = [[0.0] * H] * W + text_columns(text) + [[0.0] * H] * W
    for x in range(len(cols) - W + 1):
        win = cols[x:x + W]
        yield [[win[c][y] for c in range(W)] for y in range(H)], 1.0 / speed


def v_flash():
    for _ in range(2):
        yield blank(1.0), 0.1
        yield blank(0.0), 0.1


DEMO_TEMPS = [12, 12, 13, 14, 14, 13, 12, 11, 10, 9, 9, 8, 8, 7, 7, 8, 9]

VISUALS = {
    "clock":     ("Static HH:MM in the small font, colon blinking", lambda: v_clock(4)),
    "wave":      ("Talking waveform (lead-in before messages)", lambda: v_wave(3)),
    "teeth":     ("Chattering teeth", v_teeth),
    "smile":     ("Smiling mouth (all OK)", v_smile),
    "frown":     ("Frowning mouth (something's down)", v_frown),
    "surprised": ("Little 'o' to big 'O' (a message arrived)", v_surprised),
    "tongue":    ("Sticks its tongue out and waggles it", v_tongue),
    "yawn":      ("Yawns and dims (before screen off)", v_yawn),
    "equaliser": ("Music bars (Plex is playing)", lambda: v_equaliser(4)),
    "heartbeat": ("ECG trace (server alive)", lambda: v_heartbeat(4)),
    "rain":      ("Falling rain, heavier with a higher chance", lambda: v_rain(4, 0.7)),
    "graph":     ("Next 17 hours of temperature as bars", lambda: v_graph(DEMO_TEMPS)),
    "weather":   ("Weather icon + temperature", lambda: v_static(icon_with_text("rain", "12°"), 3)),
    "bins":      ("Bin icon + collection day", lambda: v_static(icon_with_text("bin", "TUE"), 3)),
    "countdown": ("Big day count", lambda: v_static(sprite(small_text("64D")), 3)),
    "plasma":    ("Ambient glow (idle)", lambda: v_plasma(4)),
}


def demo():
    """How a Scroll Bot playlist could map piz-marquee content to visuals."""
    yield from v_clock(4)
    yield from v_smile()
    yield from v_static(icon_with_text("rain", "12°"), 3)       # weather now
    yield from v_rain(3, 0.75)                                   # 80% chance of rain
    yield from v_graph(DEMO_TEMPS, 2.5)                          # temps for the next 17h
    yield from v_static(icon_with_text("bin", "TUE"), 3)         # bins
    yield from v_scroll("GREY + GREEN")
    yield from v_teeth()
    yield from v_frown()                                         # a container is down
    yield from v_scroll("KAVITA DOWN")
    yield from v_heartbeat(3.5)                                  # Unraid alive
    yield from v_equaliser(3)                                    # Plex playing
    yield from v_scroll("BLUEY")
    yield from v_static(sprite(small_text("9D")), 2.5)           # countdown
    yield from v_scroll("TO HALLOWEEN")
    yield from v_tongue()
    yield from v_flash()                                         # quick message arrives
    yield from v_surprised()
    yield from v_wave(2.5)
    yield from v_scroll("DINNER IS READY!")
    yield from v_teeth()


# ── live piz-marquee pages ─────────────────────────────────

def flatten_page(lines):
    parts = [re.sub(r"\s+", " ", l.lstrip("@")).strip() for l in lines]
    parts = [p for p in parts if p]
    if not parts:
        return ""
    return parts[0] if len(parts) == 1 else parts[0] + ": " + ", ".join(parts[1:])


def live_pages(url, user, password):
    while True:
        try:
            req = urllib.request.Request(url.rstrip("/") + "/api/board")
            if password:
                token = base64.b64encode(f"{user}:{password}".encode()).decode()
                req.add_header("Authorization", "Basic " + token)
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.load(r)
        except Exception:
            yield from v_frown()
            yield from v_scroll("CANNOT REACH PIZ-MARQUEE")
            continue
        yield from v_clock(4)
        msg = data.get("message")
        if msg and msg.get("until", 0) > time.time():
            yield from v_flash()
            yield from v_surprised()
            yield from v_wave(2.5)
            yield from v_scroll(flatten_page(msg["lines"]))
        for i, p in enumerate(data.get("pages", [])):
            text = flatten_page(p["lines"])
            if not text:
                continue
            if "DOWN" in text:
                yield from v_frown()
            yield from v_scroll(text)
            if i % 3 == 2:
                yield from random.choice([v_teeth, v_smile, v_tongue])()


# ── output ───────────────────────────────────────────────

TINTS = {
    "bot":   {"on": (255, 176, 48), "off": (58, 24, 12), "bg": (34, 13, 8), "edge": (110, 60, 45)},
    "white": {"on": (245, 245, 255), "off": (36, 36, 40), "bg": (14, 15, 17), "edge": (70, 70, 78)},
}


def mix(c_off, c_on, v):
    return tuple(int(a + (b - a) * v) for a, b in zip(c_off, c_on))


def play_terminal(frames, tint, brightness):
    if os.name == "nt":
        os.system("")                                      # enable ANSI on Windows 10+
    if not sys.stdout.isatty():
        sys.exit("Run this in a terminal (Windows Terminal, macOS Terminal, Linux).")
    t = TINTS[tint]
    edge = "\x1b[38;2;%d;%d;%dm" % t["edge"]
    sys.stdout.write("\x1b[?25l\x1b[2J")
    try:
        for g, secs in frames:
            out = ["\x1b[H", edge, "  ╭", "─" * (W * 2 + 2), "╮\n"]
            for row in g:
                out.append(edge + "  │ ")
                for v in row:
                    v = max(0.0, min(1.0, v)) * brightness
                    out.append("\x1b[38;2;%d;%d;%dm" % mix(t["off"], t["on"], v) + ("██" if v > 0.02 else "▪ "))
                out.append(edge + " │\n")
            out += [edge, "  ╰", "─" * (W * 2 + 2), "╯\x1b[0m\n"]
            sys.stdout.write("".join(out))
            sys.stdout.flush()
            time.sleep(secs)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[0m\x1b[?25h\n")


def save_gif(path, frames, tint, brightness, scale=16, max_seconds=120):
    try:
        from PIL import Image, ImageChops, ImageDraw, ImageFilter
    except ImportError:
        sys.exit("--gif needs Pillow: pip install pillow")
    t = TINTS[tint]
    pad = scale
    size = (W * scale + 2 * pad, H * scale + 2 * pad)
    images, durs, total = [], [], 0.0
    for g, secs in frames:
        im = Image.new("RGB", size, t["bg"])
        glow = Image.new("RGB", size, (0, 0, 0))
        d, dg = ImageDraw.Draw(im), ImageDraw.Draw(glow)
        for y in range(H):
            for x in range(W):
                v = max(0.0, min(1.0, g[y][x])) * brightness
                x0, y0 = pad + x * scale + 3, pad + y * scale + 3
                box = [x0, y0, x0 + scale - 7, y0 + scale - 7]
                d.ellipse(box, fill=mix(t["off"], t["on"], v))
                if v > 0.05:
                    dg.ellipse([box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3],
                               fill=mix((0, 0, 0), t["on"], v * 0.55))
        images.append(ImageChops.add(im, glow.filter(ImageFilter.GaussianBlur(5))))
        durs.append(max(20, int(secs * 1000)))
        total += secs
        if total > max_seconds:
            break
    images[0].save(path, save_all=True, append_images=images[1:], loop=0, duration=durs)
    print(f"Saved {len(images)} frames ({total:.0f}s) to {path}")


def main():
    ap = argparse.ArgumentParser(description="Simulate a Pimoroni Scroll Bot's 17x7 LED mouth")
    ap.add_argument("--show", choices=sorted(VISUALS), help="loop one visual")
    ap.add_argument("--list", action="store_true", help="list the visuals")
    ap.add_argument("--text", help="talk, then scroll this text")
    ap.add_argument("--url", help="piz-marquee address for live pages, e.g. http://192.168.1.50:8080")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--password")
    ap.add_argument("--tint", choices=sorted(TINTS), default="bot")
    ap.add_argument("--brightness", type=int, default=90, help="10-100")
    ap.add_argument("--gif", help="save to an animated GIF instead of playing (needs Pillow)")
    args = ap.parse_args()

    if args.list:
        for k, (desc, _) in VISUALS.items():
            print(f"  {k:<10} {desc}")
        return

    once = args.gif is not None

    def frames():
        while True:
            if args.show:
                yield from VISUALS[args.show][1]()
            elif args.text:
                yield from v_wave(2)
                yield from v_scroll(args.text)
            elif args.url:
                yield from live_pages(args.url, args.user, args.password)
            else:
                yield from demo()
            if once:
                return

    b = max(10, min(100, args.brightness)) / 100
    if args.gif:
        save_gif(args.gif, frames(), args.tint, b)
    else:
        play_terminal(frames(), args.tint, b)


if __name__ == "__main__":
    main()
