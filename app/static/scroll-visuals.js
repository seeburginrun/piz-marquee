/* Scroll Bot visuals for the admin preview. A JavaScript copy of app/visuals.py:
 * keep the two in step so the preview matches the bot. Every visual is a
 * generator of [grid, seconds]; grid is 7 rows x 17 columns of 0..1. */
(function () {
  'use strict';
  const W = 17, H = 7, FPS = 20;
  const f = d => Object.fromEntries(Object.entries(d).map(([k, v]) => [k, v.split(' ')]));
  const FONT5 = f({
    A: ".###. #...# #...# ##### #...# #...# #...#", B: "####. #...# #...# ####. #...# #...# ####.",
    C: ".###. #...# #.... #.... #.... #...# .###.", D: "####. #...# #...# #...# #...# #...# ####.",
    E: "##### #.... #.... ####. #.... #.... #####", F: "##### #.... #.... ####. #.... #.... #....",
    G: ".###. #...# #.... #.### #...# #...# .####", H: "#...# #...# #...# ##### #...# #...# #...#",
    I: "### .#. .#. .#. .#. .#. ###", J: "..### ...#. ...#. ...#. ...#. #..#. .##..",
    K: "#...# #..#. #.#.. ##... #.#.. #..#. #...#", L: "#.... #.... #.... #.... #.... #.... #####",
    M: "#...# ##.## #.#.# #.#.# #...# #...# #...#", N: "#...# #...# ##..# #.#.# #..## #...# #...#",
    O: ".###. #...# #...# #...# #...# #...# .###.", P: "####. #...# #...# ####. #.... #.... #....",
    Q: ".###. #...# #...# #...# #.#.# #..#. .##.#", R: "####. #...# #...# ####. #.#.. #..#. #...#",
    S: ".#### #.... #.... .###. ....# ....# ####.", T: "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
    U: "#...# #...# #...# #...# #...# #...# .###.", V: "#...# #...# #...# #...# #...# .#.#. ..#..",
    W: "#...# #...# #...# #.#.# #.#.# #.#.# .#.#.", X: "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
    Y: "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..", Z: "##### ....# ...#. ..#.. .#... #.... #####",
    0: ".###. #...# #..## #.#.# ##..# #...# .###.", 1: ".#. ##. .#. .#. .#. .#. ###",
    2: ".###. #...# ....# ...#. ..#.. .#... #####", 3: "##### ...#. ..#.. ...#. ....# #...# .###.",
    4: "...#. ..##. .#.#. #..#. ##### ...#. ...#.", 5: "##### #.... ####. ....# ....# #...# .###.",
    6: "..##. .#... #.... ####. #...# #...# .###.", 7: "##### ....# ...#. ..#.. .#... .#... .#...",
    8: ".###. #...# #...# .###. #...# #...# .###.", 9: ".###. #...# #...# .#### ....# ...#. .##..",
    ".": ". . . . . . #", ",": ".. .. .. .. .. .# #.", ":": ". # . . # . .", ";": ".. .# .. .. .# #. ..",
    "!": "# # # # # . #", "?": ".###. #...# ....# ...#. ..#.. ..... ..#..", "'": "# # . . . . .",
    "-": ".... .... .... #### .... .... ....", "/": "....# ...#. ...#. ..#.. .#... .#... #....",
    "%": "##..# ##..# ...#. ..#.. .#... #..## #..##", "+": "..... ..#.. ..#.. ##### ..#.. ..#.. .....",
    "°": ".#. #.# .#. ... ... ... ...", "(": ".# #. #. #. #. #. .#", ")": "#. .# .# .# .# .# #.",
    "&": ".##.. #..#. #.#.. .#... #.#.# #..#. .##.#", "#": ".#.#. .#.#. ##### .#.#. ##### .#.#. .#.#.",
    " ": "... ... ... ... ... ... ...", "·": "... ... ... .#. ... ... ...",
  });
  const FONT3 = f({
    0: "### #.# #.# #.# ###", 1: ".#. ##. .#. .#. ###", 2: "### ..# ### #.. ###", 3: "### ..# .## ..# ###",
    4: "#.# #.# ### ..# ..#", 5: "### #.. ### ..# ###", 6: "### #.. ### #.# ###", 7: "### ..# ..# .#. .#.",
    8: "### #.# ### #.# ###", 9: "### #.# ### ..# ###", A: ".#. #.# ### #.# #.#", D: "##. #.# #.# #.# ##.",
    E: "### #.. ##. #.. ###", F: "### #.. ##. #.. #..", H: "#.# #.# ### #.# #.#", I: "### .#. .#. .#. ###",
    M: "#.# ### ### #.# #.#", N: "##. #.# #.# #.# #.#", O: "### #.# #.# #.# ###", R: "##. #.# ##. #.# #.#",
    S: ".## #.. .#. ..# ##.", T: "### .#. .#. .#. .#.", U: "#.# #.# #.# #.# ###", W: "#.# #.# ### ### #.#",
    Y: "#.# #.# .#. .#. .#.", "°": "## ## .. .. ..", "%": "#.# ..# .#. #.. #.#", "-": "... ... ### ... ...",
    ":": ". # . # .", " ": ". . . . .",
  });

  const blank = (v = 0) => Array.from({ length: H }, () => Array(W).fill(v));
  function small(text) {
    const rows = ['', '', '', '', ''];
    [...String(text).toUpperCase()].forEach((ch, i) => {
      const g = FONT3[ch] || FONT3[' '];
      for (let y = 0; y < 5; y++) rows[y] += (i ? '.' : '') + g[y];
    });
    return rows;
  }
  function stamp(g, rows, x0, y0, b = 1) {
    rows.forEach((r, y) => [...r].forEach((c, x) => {
      if (c === '#' && x0 + x >= 0 && x0 + x < W && y0 + y >= 0 && y0 + y < H) g[y0 + y][x0 + x] = b;
    }));
    return g;
  }
  function sprite(rows, b = 1) {
    const g = blank(), h = rows.length, w = Math.max(...rows.map(r => r.length));
    const oy = Math.floor((H - h) / 2), ox = Math.floor((W - w) / 2);
    rows.forEach((r, y) => [...r].forEach((c, x) => {
      if (c === '#') g[oy + y][ox + x] = b; else if (c === '+') g[oy + y][ox + x] = b * 0.35;
    }));
    return g;
  }

  const E = '.'.repeat(W), T = '.###.###.###.###.';
  const MOUTH = {
    flat: [E, E, E, '#'.repeat(W), E, E, E],
    smile: [E, '#...............#', '.#.............#.', '..##.........##..', '....##.....##....', '......#####......', E],
    frown: [E, '......#####......', '....##.....##....', '..##.........##..', '.#.............#.', '#...............#', E],
    o_small: [E, E, '......#####......', '.....#.....#.....', '......#####......', E, E],
    o_big: ['......#####......', '....##.....##....', '...#.........#...', '...#.........#...', '...#.........#...', '....##.....##....', '......#####......'],
    tongue_mid: [E, E, '#'.repeat(W), '......+++++......', '......+++++......', '.......+++.......', E],
    tongue_left: [E, E, '#'.repeat(W), '.....+++++.......', '.....+++++.......', '......+++........', E],
    tongue_right: [E, E, '#'.repeat(W), '.......+++++.....', '.......+++++.....', '........+++......', E],
    teeth_open: [T, T, E, E, E, T, T], teeth_shut: [E, T, T, E, T, T, E], teeth_bite: [E, E, T, E, T, E, E],
  };
  const mouth = (n, b = 1) => sprite(MOUTH[n], b);
  const ICON = {
    sun: ['...#...', '.#...#.', '..###..', '#.###.#', '..###..', '.#...#.', '...#...'],
    cloud: ['.......', '..##...', '.#..##.', '#.....#', '.#####.', '.......', '.......'],
    rain: ['..##...', '.#..##.', '#.....#', '.#####.', '.......', '.#.#.#.', '#.#.#..'],
    snow: ['..##...', '.#..##.', '#.....#', '.#####.', '.......', '#.#.#.#', '.......'],
    storm: ['..##...', '.#..##.', '#.....#', '.##.##.', '...#...', '..#....', '...#...'],
    bin: ['..#..', '#####', '.#.#.', '.#.#.', '.#.#.', '.###.', '.#.#.'],
  };
  function drawing(rows, text) {
    const g = blank();
    rows.slice(0, H).forEach((r, y) => [...r].slice(0, text ? 7 : W).forEach((c, x) => { g[y][x] = { '#': 1, '+': 0.35 }[c] || 0; }));
    if (text) {
      const t = small(text), w = t[0].length;
      stamp(g, t, Math.min(8 + Math.max(0, Math.floor((W - 8 - w) / 2)), Math.max(8, W - w)), 1);
    }
    return g;
  }
  function iconText(icon, text) {
    const g = blank(), ic = ICON[icon] || ICON.cloud, t = small(text);
    stamp(g, ic, 0, 0, 0.55);
    const iw = ic[0].length, tw = t[0].length;
    stamp(g, t, Math.min(iw + Math.max(1, Math.floor((W - iw - tw) / 2)), W - tw), 1);
    return g;
  }

  function* vClock(sec = 4) {
    for (let i = 0; i < sec * 2; i++) {
      const d = new Date(), g = blank();
      stamp(g, small(String(d.getHours()).padStart(2, '0')), 0, 1);
      if (i % 2 === 0) { g[2][8] = 1; g[4][8] = 1; }
      stamp(g, small(String(d.getMinutes()).padStart(2, '0')), 10, 1);
      yield [g, 0.5];
    }
  }
  function* seq(list, b = 1) { for (const [n, s] of list) yield [mouth(n, b), s]; }
  function* vTeeth() {
    const s = [['teeth_shut', .5]];
    for (let i = 0; i < 5; i++) s.push(['teeth_open', .1], ['teeth_shut', .1]);
    s.push(['teeth_open', .7], ['teeth_shut', .12], ['teeth_bite', .5], ['teeth_shut', .3]);
    yield* seq(s);
  }
  const vSmile = () => seq([['flat', .3], ['smile', 1.2], ['flat', .12], ['smile', 1.2]]);
  const vFrown = () => seq([['flat', .3], ['frown', 1.6]]);
  const vSurprised = () => seq([['flat', .3], ['o_small', .15], ['o_big', 1], ['o_small', .12], ['o_big', .9]]);
  function* vTongue() {
    yield [mouth('smile'), .5]; yield [mouth('flat'), .15];
    for (let i = 0; i < 3; i++) for (const n of ['tongue_mid', 'tongue_left', 'tongue_right']) yield [mouth(n), .18];
    yield [mouth('tongue_mid'), .18]; yield [mouth('smile'), .6];
  }
  function* vYawn() {
    for (const [b, n, s] of [[1, 'flat', .3], [1, 'o_small', .3], [1, 'o_big', 1.4], [1, 'o_small', .3], [.6, 'flat', .6], [.3, 'flat', .6], [.1, 'flat', .6]])
      yield [mouth(n, b), s];
  }
  function* vWave(sec = 3) {
    const ph = Math.random() * 10, sd = [0, 0, 0].map(() => 0.6 + Math.random());
    for (let fr = 0; fr < sec * FPS; fr++) {
      const t = fr / FPS;
      const env = Math.pow(Math.min(1, Math.max(0, (Math.sin(t * 7 + ph) + 0.45) / 1.45)), 0.6) * (0.65 + 0.35 * Math.sin(t * 1.9 + ph));
      const g = blank(); g[3] = Array(W).fill(0.45);
      for (let x = 0; x < W; x++) {
        const spiky = Math.abs(Math.sin(x * sd[0] + t * 23)) * Math.abs(Math.sin(x * sd[1] * 0.6 - t * 9)) + 0.35 * Math.abs(Math.sin(x * sd[2] * 2.1 + t * 31));
        const h = Math.min(3, env * spiky * (1 - Math.pow(Math.abs(x - 8) / 9.5, 2)) * 4.2);
        for (let y = 0; y < H; y++) {
          const d = Math.abs(y - 3);
          if (d > 0 && d <= h) g[y][x] = 1 - 0.18 * (d - 1);
          else if (d > 0 && d - h < 0.6) g[y][x] = 0.2;
        }
        if (h >= 0.5) g[3][x] = 1;
      }
      yield [g, 1 / FPS];
    }
  }
  function* vEq(sec = 4) {
    const bars = Array(W).fill(0).map(() => Math.random() * 7);
    for (let fr = 0; fr < sec * FPS; fr++) {
      const g = blank();
      for (let x = 0; x < W; x += 2) {
        bars[x] = bars[x] * .55 + Math.pow(Math.random(), 1.5) * 7 * .45;
        for (let k = 0; k < Math.round(bars[x]); k++) g[H - 1 - k][x] = .35 + .65 * (k + 1) / 7;
      }
      yield [g, 1 / FPS];
    }
  }
  function* vHeart(sec = 4) {
    const beat = [3, 3, 3, 2, 3, 3, 4, 0, 6, 3, 3, 2, 2, 3], period = Math.max(beat.length, Math.floor(FPS * 60 / 70));
    const line = [];
    for (let fr = 0; fr < sec * FPS; fr++) {
      const i = fr % period; line.push(i < beat.length ? beat[i] : 3);
      const rec = line.slice(-W), g = blank();
      rec.forEach((y, x) => {
        const xx = W - rec.length + x, b = Math.max(.15, 1 - (rec.length - 1 - x) / W);
        g[y][xx] = b;
        if (x && Math.abs(rec[x - 1] - y) > 1)
          for (let yy = Math.min(rec[x - 1], y); yy < Math.max(rec[x - 1], y); yy++) g[yy][xx] = Math.max(g[yy][xx], b * .8);
      });
      yield [g, 1 / FPS];
    }
  }
  function* vRain(sec = 4, k = .7) {
    let drops = [];
    for (let fr = 0; fr < sec * FPS; fr++) {
      if (Math.random() < k) drops.push([Math.floor(Math.random() * W), 0, .5 + Math.random() * .5]);
      const g = blank();
      for (const d of drops) {
        d[1] += .45; const y = Math.floor(d[1]);
        if (y < H) { g[y][d[0]] = d[2]; if (y > 0) g[y - 1][d[0]] = Math.max(g[y - 1][d[0]], d[2] * .3); }
      }
      drops = drops.filter(d => d[1] < H + 1);
      yield [g, 1 / FPS];
    }
  }
  function* vGraph(vals, sec = 3) {
    vals = (vals || [0]).slice(-W);
    const lo = Math.min(...vals), hi = Math.max(...vals), g = blank(), x0 = W - vals.length;
    vals.forEach((v, i) => { const h = 1 + Math.round((v - lo) / ((hi - lo) || 1) * (H - 1)); for (let k = 0; k < h; k++) g[H - 1 - k][x0 + i] = .3 + .7 * (k + 1) / H; });
    for (let x = 1; x <= W; x++) yield [g.map(r => r.map((v, c) => c < x ? v : 0)), .03];
    yield [g, sec];
  }
  function* vPlasma(sec = 4) {
    for (let fr = 0; fr < sec * FPS; fr++) {
      const t = fr / FPS, g = blank();
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
        const v = Math.sin(x * .45 + t * 2) + Math.sin((x + y) * .3 + t * 1.3) + Math.sin(Math.hypot(x - 8, y - 3) * .6 - t * 2.5);
        g[y][x] = Math.pow((v + 3) / 6, 2.2);
      }
      yield [g, 1 / FPS];
    }
  }
  function* vStatic(g, sec = 3) { yield [g, sec]; }
  function cols(text) {
    const out = [];
    for (const ch of String(text).toUpperCase()) {
      const g = FONT5[ch] || FONT5['?'];
      for (let x = 0; x < g[0].length; x++) out.push(g.map(r => r[x] === '#' ? 1 : 0));
      out.push(Array(H).fill(0));
    }
    return out;
  }
  function* vScroll(text, speed = 20) {
    const pad = Array(W).fill(0).map(() => Array(H).fill(0));
    const c = [...pad, ...cols(text), ...pad];
    for (let x = 0; x <= c.length - W; x++) {
      const win = c.slice(x, x + W);
      yield [Array.from({ length: H }, (_, y) => win.map(col => col[y])), 1 / speed];
    }
  }
  function* vFlash() { for (let i = 0; i < 2; i++) { yield [blank(1), .1]; yield [blank(0), .1]; } }

  const ANIM = {
    teeth: vTeeth, smile: vSmile, frown: vFrown, surprised: vSurprised, tongue: vTongue, yawn: vYawn,
    wave: () => vWave(3), talk: () => vWave(3), equaliser: () => vEq(3.5), music: () => vEq(3.5),
    heartbeat: () => vHeart(3.5), rain: () => vRain(3.5, .7), plasma: () => vPlasma(5),
  };

  function stepGen(step, speed) {
    const s = +step.secs || 3;
    switch (step.v) {
      case 'clock': return vClock(s);
      case 'anim': return (ANIM[step.name] || vSmile)();
      case 'wave': return vWave(s);
      case 'eq': return vEq(s);
      case 'heart': return vHeart(s);
      case 'rain': return vRain(s, +step.k || .6);
      case 'graph': return vGraph(step.values, s);
      case 'icon': return vStatic(iconText(step.icon, String(step.text || '').slice(0, 4)), s);
      case 'drawing': return vStatic(drawing(step.rows || [], String(step.text || '').slice(0, 4)), s);
      case 'big': return vStatic(sprite(small(String(step.text || '').slice(0, 4))), s);
      case 'scroll': return vScroll(step.text || '', speed);
      case 'flash': return vFlash();
      case 'plasma': return vPlasma(s);
      default: return vScroll(step.text || step.v || '?', speed);
    }
  }
  function* stepsGen(steps, speedFn) { for (const st of steps) yield* stepGen(st, speedFn()); }

  window.SBV = { W, H, blank, mouth, ANIM, stepGen, stepsGen, FUN: ['teeth', 'smile', 'tongue'] };
})();
