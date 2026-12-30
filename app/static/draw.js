// The pixel editor on the LED admin pages: 16x16 colours on the Unicorn HD, 17x7 on and dim on the Scroll Bot.
(function () {
  'use strict';
  const $ = s => document.querySelector(s), grid = $('#drawGrid');
  const colour = document.documentElement.dataset.device === 'unicorn';
  const W = colour ? 16 : 17, H = colour ? 16 : 7, OFF = colour ? '000000' : '.';
  const INKS = colour
    ? [['ffffff', 'White'], ['ff1a0d', 'Red'], ['ff7305', 'Orange'], ['ffd90d', 'Yellow'], ['1aff33', 'Green'], ['1ae6ff', 'Cyan'], ['1a59ff', 'Blue'], ['9926ff', 'Purple'], ['ff4d99', 'Pink'], ['8c4d1a', 'Brown'], [OFF, 'Off']]
    : [['#', 'Bright'], ['+', 'Dim'], [OFF, 'Off']];
  const css = v => colour ? (v === OFF ? '' : '#' + v) : { '#': 'var(--accent)', '+': 'color-mix(in srgb, var(--accent) 40%, transparent)' }[v] || '';
  let cells = Array(W * H).fill(OFF), ink = INKS[0][0], at = 0, painting = null, undo = [], saved = {};
  const api = (method, url, body) => fetch(url, { method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) })
    .then(r => r.json().catch(() => ({})).then(j => { if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status); return j; }));
  const say = (t, ok = true) => { const m = $('#drawMsg'); m.className = 'msgline ' + (ok ? 'ok' : 'err'); m.textContent = t; };
  const nameOf = v => (INKS.find(i => i[0] === v) || [0, '#' + v])[1];

  grid.style.setProperty('--cols', W);
  const els = cells.map(() => { const i = document.createElement('i'); grid.append(i); return i; });
  const paintAll = () => els.forEach((e, i) => { e.style.background = css(cells[i]); });
  const keep = () => { undo.push(cells.slice()); if (undo.length > 50) undo.shift(); };
  const set = (i, v) => { cells[i] = v; els[i].style.background = css(v); };
  function move(i) { els[at].classList.remove('at'); at = i; els[at].classList.add('at'); $('#drawAt').textContent = `Column ${at % W + 1}, row ${Math.floor(at / W) + 1}: ${nameOf(cells[at])}`; }
  const under = e => { const r = grid.getBoundingClientRect(), x = Math.floor((e.clientX - r.left) / r.width * W), y = Math.floor((e.clientY - r.top) / r.height * H); return x >= 0 && x < W && y >= 0 && y < H ? y * W + x : null; };
  grid.addEventListener('pointerdown', e => {
    const i = under(e); if (i == null || e.button) return;
    keep(); painting = cells[i] === ink ? OFF : ink;               // press a square again to rub it out
    try { grid.setPointerCapture(e.pointerId); } catch (err) { /* the pointer has already gone */ }
    set(i, painting); move(i);
  });
  grid.addEventListener('pointermove', e => { if (painting == null) return; const i = under(e); if (i == null) return;
    // a fast drag skips squares, so fill the line from the last one
    const x0 = at % W, y0 = Math.floor(at / W), dx = i % W - x0, dy = Math.floor(i / W) - y0, n = Math.max(Math.abs(dx), Math.abs(dy), 1);
    for (let k = 1; k <= n; k++) set(Math.round(y0 + dy * k / n) * W + Math.round(x0 + dx * k / n), painting);
    move(i);
  });
  ['pointerup', 'pointercancel'].forEach(t => grid.addEventListener(t, () => { painting = null; }));
  grid.addEventListener('keydown', e => {
    const x = at % W, y = Math.floor(at / W);
    const to = { ArrowLeft: x ? at - 1 : at, ArrowRight: x < W - 1 ? at + 1 : at, ArrowUp: y ? at - W : at, ArrowDown: y < H - 1 ? at + W : at }[e.key];
    if (to != null) { e.preventDefault(); move(to); }
    if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); keep(); set(at, cells[at] === ink ? OFF : ink); move(at); }
  });

  const inkBtns = INKS.map(([v, name]) => {
    const b = document.createElement('button'), s = document.createElement('i');
    b.type = 'button'; b.className = 'ink sm'; s.style.background = css(v); b.append(s, name);
    b.addEventListener('click', () => pick(v)); $('#drawInks').append(b); return [b, v];
  });
  let own = null;
  if (colour) {
    own = document.createElement('input'); own.type = 'color'; own.value = '#ffffff'; own.setAttribute('aria-label', 'Any other colour');
    own.addEventListener('input', () => pick(own.value.slice(1).toLowerCase())); $('#drawInks').append(own);
  }
  function pick(v) { ink = v; inkBtns.forEach(([b, x]) => b.setAttribute('aria-pressed', String(x === v))); }
  pick(ink);

  $('#drawClear').addEventListener('click', () => { keep(); cells.fill(OFF); paintAll(); });
  $('#drawUndo').addEventListener('click', () => { if (undo.length) { cells = undo.pop(); paintAll(); } });
  const rows = () => Array.from({ length: H }, (_, y) => cells.slice(y * W, (y + 1) * W).join(''));
  function load(select) {
    return api('GET', '/api/drawings').then(r => {
      saved = r.drawings; const names = Object.keys(saved).sort(), sel = $('#drawSel');
      sel.replaceChildren(...(names.length ? names.map(n => new Option(n, n)) : [new Option('No drawings yet', '')]));
      if (select) sel.value = select;
      sel.disabled = $('#drawOpen').disabled = $('#drawDelete').disabled = !names.length;
    });
  }
  function save() {
    const name = $('#drawName').value.trim().toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^[-_]+/, '');
    if (!name) { $('#drawName').focus(); return Promise.reject(new Error('Give the drawing a name first.')); }
    $('#drawName').value = name;
    return api('PUT', '/api/drawings/' + name, { rows: rows() }).then(() => load(name)).then(() => name);
  }
  const run = (fn, text) => () => fn().then(r => say(text(r))).catch(e => say(e.message, false));
  $('#drawSave').addEventListener('click', run(save, n => `Saved "${n}".`));
  $('#drawShow').addEventListener('click', run(() => save().then(n => api('POST', `/api/drawings/${n}/show`)), () => 'Showing it for 10 seconds.'));
  $('#drawAdd').addEventListener('click', run(() => save().then(n => api('POST', `/api/drawings/${n}/playlist`)).then(r => { document.dispatchEvent(new CustomEvent('playlist-changed', { detail: r.playlist })); return r; }), r => `Added to the end of "${r.playlist}".`));
  $('#drawOpen').addEventListener('click', () => {
    const n = $('#drawSel').value, r = saved[n]; if (!r) return;
    keep(); cells = r.flatMap(row => colour ? row.match(/.{6}/g) : [...row]); paintAll(); $('#drawName').value = n; say(`Opened "${n}".`);
  });
  let armed;
  $('#drawDelete').addEventListener('click', e => {
    const b = e.currentTarget, off = () => { b.classList.remove('armed'); b.textContent = 'Delete'; };
    if (!b.classList.contains('armed')) { b.classList.add('armed'); b.textContent = 'Confirm delete?'; armed = setTimeout(off, 4000); return; }
    clearTimeout(armed); off(); const n = $('#drawSel').value;
    api('DELETE', '/api/drawings/' + n).then(() => load()).then(() => say(`Deleted "${n}". Playlists that name it skip it.`)).catch(err => say(err.message, false));
  });
  load().catch(e => say(e.message, false)); paintAll();
})();
