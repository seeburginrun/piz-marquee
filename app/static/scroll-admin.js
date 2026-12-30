(function () {
  'use strict';
  const { W, H, blank, mouth, ANIM, stepGen, FUN } = window.SBV;
  const $ = s => document.querySelector(s);
  const $$ = s => [...document.querySelectorAll(s)];

  const api = (method, url, body) => fetch(url, {
    method, credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  }).then(r => r.json().catch(() => ({})).then(j => { if (!r.ok) throw new Error(j.error || j.output || 'HTTP ' + r.status); return j; }));

  const state = { board: null, cfg: null, status: null, speed: 20, bright: 0.7, tint: 'bot' };

  // ── LEDs drawn into the bot's mouth ──
  const NS = 'http://www.w3.org/2000/svg';
  const ledLayer = $('#ledLayer'), glowLayer = $('#glowLayer');
  const leds = [], glows = [];
  const X0 = 165, Y0 = 249, P = 16.25, R = 5.4;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const cx = X0 + x * P + P / 2 - 1, cy = Y0 + y * P + P / 2 - 3;
    const gl = document.createElementNS(NS, 'circle'); gl.setAttribute('cx', cx); gl.setAttribute('cy', cy); gl.setAttribute('r', R + 3); gl.setAttribute('opacity', 0);
    const c = document.createElementNS(NS, 'circle'); c.setAttribute('cx', cx); c.setAttribute('cy', cy); c.setAttribute('r', R);
    glowLayer.appendChild(gl); ledLayer.appendChild(c); glows.push(gl); leds.push(c);
  }
  const TINT = { bot: { on: [255, 179, 56], off: [74, 28, 13], win: '#2a0f07' }, white: { on: [248, 248, 255], off: [44, 44, 50], win: '#151619' } };
  const mix = (a, b, v) => `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * v)).join(',')})`;
  function render(g) {
    const t = TINT[state.tint], on = mix(t.on, t.on, 1);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const v = Math.max(0, Math.min(1, g[y][x])) * Math.max(0.25, state.bright), i = y * W + x;
      leds[i].setAttribute('fill', mix(t.off, t.on, v));
      glows[i].setAttribute('fill', on);
      glows[i].setAttribute('opacity', (v * .7).toFixed(2));
    }
  }
  const eyes = $('#eyes');
  for (const cx of [212, 388]) {
    const cy = 172;
    for (let k = 0; k < 18; k++) {
      const a = k / 18 * Math.PI * 2, l = document.createElementNS(NS, 'line');
      l.setAttribute('x1', cx + Math.cos(a) * 34); l.setAttribute('y1', cy + Math.sin(a) * 34);
      l.setAttribute('x2', cx + Math.cos(a) * 44); l.setAttribute('y2', cy + Math.sin(a) * 44);
      eyes.appendChild(l);
    }
    const c = document.createElementNS(NS, 'circle'); c.setAttribute('cx', cx); c.setAttribute('cy', cy); c.setAttribute('r', 25); eyes.appendChild(c);
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', `M${cx + 12} ${cy - 8} A14 14 0 1 0 ${cx + 12} ${cy + 8} M${cx - 2} ${cy} H${cx + 14}`);
    p.setAttribute('stroke-width', '5'); eyes.appendChild(p);
  }

  // ── preview player ──
  // Follows what the bot reports it is showing; plays the playlist itself when the bot isn't reporting.
  const P_ = { gen: null, timer: null, paused: false, idx: 0, seq: null, holdUntil: 0, sinceFun: 0, mode: '' };
  function setNow(name, sub) {
    const el = $('#nowWhat'); el.textContent = name;
    if (sub) { const s = document.createElement('small'); s.textContent = sub; el.append(s); }
  }
  function items() { return (state.board && state.board.items) || []; }
  function stepsGen(steps) { return (function* () { for (const st of steps) yield* stepGen(st, state.speed); })(); }
  function playItem(i) {
    const list = items();
    if (!list.length) { P_.gen = stepsGen([{ v: 'clock', secs: 4 }]); setNow('Clock', 'nothing else to show'); return; }
    P_.idx = (i + list.length) % list.length;
    const it = list[P_.idx];
    P_.gen = stepsGen(it.steps); setNow(it.name, it.kind);
    $$('.pl li').forEach(li => li.classList.toggle('on', +li.dataset.i === P_.idx));
  }
  function playGen(gen, name, sub) {
    P_.gen = gen; setNow(name, sub);
    $$('.pl li').forEach(li => li.classList.remove('on'));
  }
  function step() {
    clearTimeout(P_.timer);
    if (P_.paused) return;
    if (!P_.gen) playItem(0);
    let r = P_.gen.next(), guard = 0;
    while (r.done && guard++ < 5) {
      const every = +((state.board && state.board.display && state.board.display.fun_every) || 0);
      if (P_.mode === 'local' && every && ++P_.sinceFun >= every) {
        P_.sinceFun = 0; const n = FUN[Math.floor(Math.random() * FUN.length)];
        playGen(ANIM[n](), 'Fun break', n);
      } else playItem(P_.idx + 1);
      r = P_.gen.next();
    }
    if (r.done) return;
    render(r.value[0]);
    P_.timer = setTimeout(step, r.value[1] * 1000);
  }
  function follow(now) {
    // now: {kind, index, name, seq, at} reported by the driver
    const fresh = now && now.at && (Date.now() / 1000 - now.at) < 90;
    P_.mode = fresh ? 'follow' : 'local';
    $('#follow').textContent = fresh ? 'Following the bot' : 'The bot is not reporting, so this preview plays the playlist by itself';
    if (!fresh || Date.now() < P_.holdUntil || now.seq === P_.seq) return;
    P_.seq = now.seq;
    if (now.kind === 'item') playItem(now.index);
    else if (now.kind === 'anim' && ANIM[now.name]) playGen(ANIM[now.name](), now.name[0].toUpperCase() + now.name.slice(1), 'animation');
    else if (now.kind === 'anim' && state.board.play && state.board.play.steps) playGen(stepsGen(state.board.play.steps), now.name, 'your drawing');
    else if (now.kind === 'message' && state.board.message) playGen(stepsGen(state.board.message.steps || []), 'Message', now.text || '');
    else if (now.kind === 'asleep') { playGen((function* () { yield [blank(), 3600]; })(), 'Asleep', 'screen-off time'); }
    P_.paused = false; updatePause(); step();
  }
  const holdLocal = () => { P_.holdUntil = Date.now() + 30000; };

  const pauseBtn = $('#pause');
  function updatePause() { pauseBtn.textContent = P_.paused ? '▶︎' : '❚❚'; pauseBtn.setAttribute('aria-label', P_.paused ? 'Resume the preview' : 'Pause the preview'); }
  pauseBtn.addEventListener('click', () => { P_.paused = !P_.paused; holdLocal(); updatePause(); if (!P_.paused) step(); });
  $('#next').addEventListener('click', () => { holdLocal(); playItem(P_.idx + 1); P_.paused = false; updatePause(); step(); });
  $('#prev').addEventListener('click', () => { holdLocal(); playItem(P_.idx - 1); P_.paused = false; updatePause(); step(); });

  // ── make it do something ──
  const ACTS = [['teeth', 'Teeth', 'Chatter and bite'], ['tongue', 'Tongue', 'Sticks it out'], ['talk', 'Talk', 'Waveform'],
    ['smile', 'Smile', 'Happy'], ['surprised', 'Surprised', 'Big O'], ['frown', 'Frown', 'Grumpy'],
    ['yawn', 'Yawn', 'Sleepy fade'], ['music', 'Music', 'Equaliser'], ['heartbeat', 'Heartbeat', 'Alive'],
    ['plasma', 'Glow', 'Ambient']];
  const acts = $('#acts'), thumbs = [];
  ACTS.forEach(([key, name, desc]) => {
    const b = document.createElement('button'); b.className = 'act';
    const cv = document.createElement('canvas'); cv.width = 68; cv.height = 28;
    const s = document.createElement('span'); s.textContent = name;
    const em = document.createElement('em'); em.textContent = desc;
    b.append(cv, s, em);
    b.addEventListener('click', () => {
      holdLocal(); playGen(ANIM[key](), name, 'on demand'); P_.paused = false; updatePause(); step();
      api('POST', '/api/scroll/play', { name: key }).then(() => log(`${name} sent to the bot`)).catch(e => log('Could not reach the bot: ' + e.message));
    });
    acts.append(b);
    thumbs.push({ cv, key, gen: ANIM[key]() });
  });
  function drawThumb(t) {
    const ctx = t.cv.getContext('2d'), tint = TINT[state.tint];
    let r = t.gen.next(); if (r.done) { t.gen = ANIM[t.key](); r = t.gen.next(); }
    const g = r.value[0];
    ctx.fillStyle = tint.win; ctx.fillRect(0, 0, 68, 28);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { ctx.fillStyle = mix(tint.off, tint.on, Math.max(0, Math.min(1, g[y][x]))); ctx.fillRect(x * 4, y * 4, 3, 3); }
    return r.value[1];
  }
  thumbs.forEach(t => { const loop = () => setTimeout(loop, Math.max(50, drawThumb(t) * 1000)); loop(); });

  // ── say something ──
  const msg = $('#msg');
  function say(text) {
    text = (text || '').trim(); if (!text) { msg.focus(); return; }
    const minutes = +$('#mins').value || 10;
    api('POST', '/api/message', { text, minutes, everywhere: Shared.everywhere() }).then(r => {
      holdLocal(); playGen(stepsGen(r.steps || []), 'Message', text.toUpperCase()); P_.paused = false; updatePause(); step();
      log(`Saying "${text.toUpperCase()}" for ${minutes} min${Shared.missed(r)}`);
    }).catch(e => log('Could not send the message: ' + e.message));
  }
  $('#sayBtn').addEventListener('click', () => say(msg.value));
  msg.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) say(msg.value); });  // skip Enter that confirms IME text
  $('#hush').addEventListener('click', () => api('DELETE', '/api/message' + (Shared.everywhere() ? '?everywhere=1' : '')).then(r => log('Message stopped' + Shared.missed(r))));
  ['Dinner is ready!', 'Bedtime', 'Shoes on', 'Welcome home'].forEach(p => {
    const b = document.createElement('button'); b.className = 'chip'; b.textContent = p.toUpperCase();
    b.addEventListener('click', () => { msg.value = p; say(p); });
    $('#presets').append(b);
  });

  // ── playlist ──
  function renderPlaylist() {
    const ul = $('#playlist'); ul.replaceChildren();
    const list = items();
    if (!list.length) { ul.innerHTML = '<li><span class="idx">–</span><div class="t"><b>Nothing to show right now</b><div>The bot shows the clock until an item has something to say.</div></div></li>'; return; }
    list.forEach((it, i) => {
      const li = document.createElement('li'); li.dataset.i = i; li.tabIndex = 0;
      li.innerHTML = '<span class="idx"></span><div class="t"><b></b><div></div></div><div class="meta"></div>';
      li.querySelector('.idx').textContent = i + 1;
      li.querySelector('b').textContent = it.name;
      li.querySelector('.t div').textContent = it.steps.map(s => s.v === 'scroll' ? `"${s.text}"` : s.v === 'anim' ? s.name : s.v === 'icon' ? `${s.icon} ${s.text}` : s.v === 'big' ? s.text : s.v === 'drawing' ? 'your drawing' : s.v).join(' → ');
      const meta = li.querySelector('.meta');
      if (it.when) { const w = document.createElement('span'); w.className = 'when'; w.textContent = it.when; meta.append(w); }
      const k = document.createElement('span'); k.className = 'kind'; k.textContent = it.kind; meta.append(k);
      const go = () => { holdLocal(); playItem(i); P_.paused = false; updatePause(); step(); };
      li.addEventListener('click', go);
      li.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
      if (i === P_.idx) li.classList.add('on');
      ul.append(li);
    });
  }
  function renderSources() {
    const box = $('#srcs'); box.replaceChildren();
    const src = (state.status && state.status.sources) || {};
    Object.keys(src).sort().forEach(k => {
      const v = src[k], d = document.createElement('div');
      d.innerHTML = '<span class="dot"></span><code></code><span></span>';
      d.querySelector('.dot').classList.add(v.ok ? 'ok' : 'bad');
      d.querySelector('code').textContent = k;
      d.querySelector('span:last-child').textContent = v.ok ? 'ok' : v.error;
      box.append(d);
    });
  }
  $('#plSel').addEventListener('change', e => api('PATCH', '/api/settings', { playlist: e.target.value })
    .then(() => { log(`Playlist "${e.target.value}" is now active`); loadConfig(); setTimeout(loadBoard, 1500); }));

  // ── settings ──
  const setMsg = t => { const m = $('#setMsg'); m.className = 'msgline ok'; m.textContent = t; clearTimeout(setMsg.t); setMsg.t = setTimeout(() => { m.textContent = ''; }, 2500); };
  const patch = body => api('PATCH', '/api/settings', body).then(r => { state.cfg.settings = r.settings; setMsg('Saved. The bot picks it up within a second.'); })
    .catch(e => { const m = $('#setMsg'); m.className = 'msgline err'; m.textContent = e.message; });
  const bright = $('#bright'), speed = $('#speed');
  bright.addEventListener('input', () => { state.bright = bright.value / 100; $('#brightOut').textContent = bright.value + '%'; });
  bright.addEventListener('change', () => patch({ brightness: +bright.value }));
  speed.addEventListener('input', () => { state.speed = +speed.value; $('#speedOut').textContent = speed.value + ' col/s'; });
  speed.addEventListener('change', () => patch({ scroll_speed: +speed.value }));
  $('#mood').addEventListener('change', e => patch({ fun_every: +e.target.value }));
  ['offAt', 'onAt'].forEach(id => $('#' + id).addEventListener('change', () => patch({ off_at: $('#offAt').value, on_at: $('#onAt').value })));
  const setRot = r => { $('#rot0').setAttribute('aria-pressed', r === 0); $('#rot180').setAttribute('aria-pressed', r === 180); };
  $('#rot0').addEventListener('click', () => { setRot(0); patch({ rotate: 0 }); });
  $('#rot180').addEventListener('click', () => { setRot(180); patch({ rotate: 180 }); });
  function setTint(t) {
    state.tint = t; $('#tintBot').setAttribute('aria-pressed', t === 'bot'); $('#tintWhite').setAttribute('aria-pressed', t === 'white');
    $('#bot rect[x="156"][y="238"]').setAttribute('fill', TINT[t].win);
    try { localStorage.setItem('sb-tint', t); } catch (e) { /* storage blocked */ }
  }
  $('#tintBot').addEventListener('click', () => setTint('bot'));
  $('#tintWhite').addEventListener('click', () => setTint('white'));
  try { if (localStorage.getItem('sb-tint') === 'white') setTint('white'); } catch (e) { /* storage blocked */ }

  function fillSettings(s) {
    const d = s.display, sc = s.screen;
    bright.value = sc.brightness; state.bright = sc.brightness / 100; $('#brightOut').textContent = sc.brightness + '%';
    speed.value = d.scroll_speed; state.speed = d.scroll_speed; $('#speedOut').textContent = d.scroll_speed + ' col/s';
    const mood = $('#mood'); mood.value = String(d.fun_every);
    if (mood.value !== String(d.fun_every)) { const o = new Option(`Every ${d.fun_every} items`, d.fun_every); mood.add(o); mood.value = String(d.fun_every); }
    $('#offAt').value = sc.off_at || ''; $('#onAt').value = sc.on_at || '';
    setRot(+d.rotate === 180 ? 180 : 0);
  }

  // ── maintenance ──
  const logEl = $('#log');
  function log(text) { logEl.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) + '  ' + text; }
  const fmtBytes = n => { const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (n >= 1024 && i < 4) { n /= 1024; i++; } return n.toFixed(n >= 10 ? 0 : 1) + ' ' + u[i]; };
  const fmtDur = s => { s = Math.floor(s); const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`; };
  function stat(k, v, s, pct, color) {
    const d = document.createElement('div'); d.className = 'stat';
    d.innerHTML = '<span class="k"></span><span class="v"></span><span class="s"></span>';
    d.querySelector('.k').textContent = k; const vv = d.querySelector('.v'); vv.textContent = v; if (color) vv.style.color = color;
    d.querySelector('.s').textContent = s || '';
    if (pct != null) { const b = document.createElement('div'); b.className = 'bar'; const i = document.createElement('i'); i.style.width = Math.max(0, Math.min(100, pct)) + '%'; b.append(i); d.append(b); }
    return d;
  }
  function renderStatus(s) {
    $('#host').textContent = `${s.hostname}.local · ${s.ip}`;
    $('#ver').textContent = 'v' + s.app_version;
    const unit = s.display_unit || 'pi-marquee-scroll', st = s.services[unit];
    const pill = $('#botState'); pill.className = 'pill' + (st === 'active' ? ' ok' : ''); pill.textContent = st === 'active' ? 'Running' : 'Mouth ' + st;
    const box = $('#stats'); box.replaceChildren();
    const used = s.mem_total - s.mem_available;
    const thr = s.throttled === 'throttled=0x0' ? 'OK' : (s.throttled === 'n/a' ? 'n/a' : s.throttled.replace('throttled=', ''));
    box.append(
      stat('CPU temp', s.cpu_temp != null ? s.cpu_temp + '°C' : '?', 'Load ' + s.load[0].toFixed(2), s.cpu_temp),
      stat('Memory', fmtBytes(used), 'of ' + fmtBytes(s.mem_total), used / s.mem_total * 100),
      stat('SD card', fmtBytes(s.disk_used), 'of ' + fmtBytes(s.disk_total), s.disk_used / s.disk_total * 100),
      s.wifi ? stat('Wi-Fi', `${s.wifi.dbm} dBm`, s.wifi.dbm > -60 ? 'Good' : s.wifi.dbm > -70 ? 'Fair' : 'Weak', Math.max(0, Math.min(100, (s.wifi.dbm + 90) * 2.5))) : stat('Wi-Fi', 'wired', ''),
      stat('Uptime', fmtDur(s.uptime), s.model.replace('Raspberry Pi ', 'Pi ').replace(' Rev 1.1', '')),
      stat('Power', thr, thr === 'OK' ? 'No under-voltage' : thr === 'n/a' ? 'Not available' : 'Under-voltage seen: check the supply', null, thr === 'OK' ? 'var(--ok)' : thr === 'n/a' ? '' : 'var(--warn)'),
    );
    renderSources();
  }
  $$('[data-act]').forEach(b => {
    const orig = b.textContent; let to;
    b.addEventListener('click', () => {
      if (b.dataset.confirm && !b.classList.contains('armed')) {
        b.classList.add('armed'); b.textContent = `Confirm ${orig.toLowerCase()}?`;
        to = setTimeout(() => { b.classList.remove('armed'); b.textContent = orig; }, 4000); return;
      }
      clearTimeout(to); b.classList.remove('armed'); b.textContent = orig;
      log(orig + '…');
      api('POST', '/api/action', { action: b.dataset.act }).then(r => log(r.output || 'Done')).catch(e => log('Failed: ' + e.message));
    });
  });
  $('#logBtn').addEventListener('click', () => api('GET', '/api/logs?unit=' + $('#logUnit').value)
    .then(r => { logEl.textContent = (r.text || '(empty)').split('\n').slice(-40).join('\n'); }).catch(e => log(e.message)));

  // ── content editor ──
  let current = null;
  const edMsg = (t, ok) => { const m = $('#edMsg'); m.className = 'msgline ' + (ok ? 'ok' : 'err'); m.textContent = t; };
  function renderFiles() {
    const ul = $('#files'); ul.replaceChildren();
    state.cfg.files.forEach(f => {
      const li = document.createElement('li');
      const name = document.createElement('span'); name.textContent = f; li.append(name);
      if (f === `playlists/${state.cfg.active}.yaml`) { const t = document.createElement('span'); t.className = 'tag'; t.textContent = 'active'; li.append(t); }
      if (f === current) li.classList.add('sel');
      li.addEventListener('click', () => openFile(f));
      ul.append(li);
    });
    const sel = $('#plSel'); sel.replaceChildren();
    state.cfg.playlists.forEach(p => sel.add(new Option(p, p, false, p === state.cfg.active)));
  }
  let opened = '';
  document.addEventListener('playlist-changed', e => {          // the pixel editor added an item to it
    if (current !== `playlists/${e.detail}.yaml`) return;
    if ($('#editor').value.replace(/\r/g, '') === opened.replace(/\r/g, '')) openFile(current);
    else edMsg('The drawing was added to this file on disk. Saving your edits here removes it, so open the file again first.', false);
  });
  function openFile(name) {
    api('GET', '/api/config/' + name).then(r => {
      current = name; $('#editor').value = opened = r.text; $('#edName').textContent = name;
      const pl = name.startsWith('playlists/');
      $('#edPreview').hidden = !pl; $('#edActivate').hidden = !pl; $('#edDelete').hidden = !pl;
      edMsg('', true); $('#edSteps').replaceChildren(); renderFiles();
    });
  }
  $('#editor').addEventListener('keydown', e => {
    if (e.key === 'Tab') { e.preventDefault(); const s = e.target.selectionStart; e.target.setRangeText('  ', s, e.target.selectionEnd, 'end'); }
    if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); $('#edSave').click(); }
  });
  $('#edSave').addEventListener('click', () => current && api('PUT', '/api/config/' + current, { text: $('#editor').value })
    .then(() => { opened = $('#editor').value; edMsg('Saved ' + current, true); loadConfig(); setTimeout(loadBoard, 1500); }).catch(e => edMsg(e.message, false)));
  $('#edPreview').addEventListener('click', () => {
    edMsg('Resolving…', true);
    api('POST', '/api/preview', { name: current, text: $('#editor').value }).then(r => {
      const errs = Object.entries(r.status).filter(([, v]) => !v.ok).map(([k, v]) => `${k}: ${v.error}`);
      edMsg(`${r.pages.length} item(s) would play now` + (errs.length ? ' · problems: ' + errs.join(' · ') : ''), !errs.length);
      const box = $('#edSteps'); box.replaceChildren();
      r.pages.forEach(it => {
        const d = document.createElement('div'); const b = document.createElement('b'); b.textContent = it.name + ': ';
        d.append(b, it.steps.map(s => s.v === 'scroll' ? `"${s.text}"` : s.v === 'anim' ? s.name : s.v).join(' → ')); box.append(d);
      });
      if (r.pages.length) { holdLocal(); playGen(stepsGen(r.pages.flatMap(p => p.steps)), 'Preview', current); P_.paused = false; updatePause(); step(); }
    }).catch(e => edMsg(e.message, false));
  });
  $('#edActivate').addEventListener('click', () => {
    const name = current.replace('playlists/', '').replace('.yaml', '');
    api('PATCH', '/api/settings', { playlist: name }).then(() => { edMsg(`"${name}" is now playing`, true); loadConfig(); setTimeout(loadBoard, 1500); });
  });
  let delArmed = false;
  $('#edDelete').addEventListener('click', () => {
    if (!delArmed) { delArmed = true; $('#edDelete').textContent = 'Confirm delete?'; setTimeout(() => { delArmed = false; $('#edDelete').textContent = 'Delete'; }, 4000); return; }
    delArmed = false; $('#edDelete').textContent = 'Delete';
    api('DELETE', '/api/config/' + current).then(() => { edMsg('Deleted (kept on the bot as .deleted)', true); current = null; $('#editor').value = ''; $('#edName').textContent = '—'; loadConfig(); })
      .catch(e => edMsg(e.message, false));
  });
  $('#newBtn').addEventListener('click', () => {
    const n = $('#newName').value.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '-'); if (!n) return;
    const name = `playlists/${n}.yaml`;
    const tpl = `# ${n}\npages:\n  - type: clock\n  - type: animation\n    name: smile\n  - type: text\n    text: "HELLO FROM ${n.toUpperCase()}"\n`;
    api('PUT', '/api/config/' + name, { text: tpl }).then(() => { $('#newName').value = ''; return loadConfig(); }).then(() => openFile(name)).catch(e => edMsg(e.message, false));
  });

  // ── loading ──
  function loadConfig() {
    return api('GET', '/api/config').then(c => { state.cfg = c; Shared.displays(c.displays); $('#pwwarn').hidden = c.password_set; fillSettings(c.settings); renderFiles(); return c; });
  }
  let lastItems = '';
  function loadBoard() {
    return api('GET', '/api/board').then(b => {
      state.board = b;
      const sig = JSON.stringify(b.items.map(i => [i.name, i.steps.length]));
      if (sig !== lastItems) { lastItems = sig; renderPlaylist(); }
      follow(b.now);
      if (!P_.gen) { playItem(0); step(); }
    }).catch(() => { $('#follow').textContent = 'Cannot reach the bot'; });
  }
  function loadStatus() { return api('GET', '/api/status').then(s => { state.status = s; Shared.undone(s.undone); renderStatus(s); }).catch(() => {}); }

  loadConfig().then(c => { const f = `playlists/${c.active}.yaml`; if (c.files.includes(f)) openFile(f); });
  loadBoard(); loadStatus();
  setInterval(loadBoard, 2000);
  setInterval(loadStatus, 15000);
})();
