"""Scroll Bot visuals: the 17x7 LED mouth's fonts, mouths, icons and animations.

Shared by the Scroll Bot driver (bin/scrollbot.py) and kept in step with the
JavaScript copy in static/scroll-admin.html, so the admin preview matches the bot.

Every visual is a generator of (grid, seconds): grid is 7 rows x 17 columns of
brightness values from 0.0 to 1.0, shown for that many seconds.
"""
import datetime as dt
import math
import random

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


def drawing(rows, text=None):
    """A drawing from the admin page: the whole panel, or its left 7 columns beside short text."""
    g = blank()
    for y, row in enumerate(rows[:H]):
        for x, c in enumerate(str(row)[:7 if text else W]):
            g[y][x] = {"#": 1.0, "+": 0.35}.get(c, 0.0)
    if text:
        t = small_text(text)
        stamp(g, t, min(8 + max(0, (W - 8 - len(t[0])) // 2), max(8, W - len(t[0]))), 1)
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



# ── steps: the JSON the server sends for each playlist item ──

ANIMATIONS = {
    "teeth": v_teeth, "smile": v_smile, "frown": v_frown, "surprised": v_surprised,
    "tongue": v_tongue, "yawn": v_yawn,
    "wave": lambda: v_wave(3), "talk": lambda: v_wave(3),
    "equaliser": lambda: v_equaliser(3.5), "music": lambda: v_equaliser(3.5),
    "heartbeat": lambda: v_heartbeat(3.5), "rain": lambda: v_rain(3.5, 0.7),
    "plasma": lambda: v_plasma(5),
}
FUN = ["teeth", "smile", "tongue"]


def step_frames(step, scroll_speed=20):
    """Frames for one step dict, e.g. {"v": "scroll", "text": "HELLO"}."""
    v = step.get("v")
    secs = float(step.get("secs", 3))
    if v == "clock":
        return v_clock(secs)
    if v == "anim":
        return ANIMATIONS.get(step.get("name"), v_smile)()
    if v == "wave":
        return v_wave(secs)
    if v == "eq":
        return v_equaliser(secs)
    if v == "heart":
        return v_heartbeat(secs)
    if v == "rain":
        return v_rain(secs, float(step.get("k", 0.6)))
    if v == "graph":
        return v_graph(step.get("values") or [0], secs)
    if v == "icon":
        return v_static(icon_with_text(step.get("icon", "cloud"), str(step.get("text", ""))[:4]), secs)
    if v == "drawing":
        return v_static(drawing(step.get("rows") or [], str(step.get("text") or "")[:4]), secs)
    if v == "big":
        return v_static(sprite(small_text(str(step.get("text", ""))[:4])), secs)
    if v == "scroll":
        return v_scroll(str(step.get("text", "")), scroll_speed)
    if v == "flash":
        return v_flash()
    if v == "plasma":
        return v_plasma(secs)
    if v == "blank":
        return v_static(blank(), secs)
    return v_scroll(str(step.get("text", v or "?")), scroll_speed)
