(function () {
  'use strict';
  const $ = s => document.querySelector(s);
  const $$ = s => [...document.querySelectorAll(s)];
  const api = (method, url, body) => fetch(url, {
    method, credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  }).then(r => r.json().catch(() => ({})).then(j => { if (!r.ok) throw new Error(j.error || j.output || 'HTTP ' + r.status); return j; }));
  const state = { board: null, cfg: null, status: null };
  const logEl = $('#log');
  function log(text) { logEl.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) + '  ' + text; }

  // ── the HAT: 16x16 LEDs polled from the Pi ──
  const cv = $('#leds'), ctx = cv.getContext('2d');
  const S = cv.width / 16;
  function drawLeds(bytes) {
    ctx.fillStyle = '#0b0b0d'; ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 256; i++) {
      const r = bytes[i * 3], g = bytes[i * 3 + 1], b = bytes[i * 3 + 2];
      const x = (i % 16) * S + S / 2, y = Math.floor(i / 16) * S + S / 2;
      if (r + g + b > 24) {
        ctx.fillStyle = `rgba(${r},${g},${b},0.22)`;
        ctx.beginPath(); ctx.arc(x, y, S * 0.78, 0, Math.PI * 2); ctx.fill();
      }
    }
    ctx.globalCompositeOperation = 'source-over';
    for (let i = 0; i < 256; i++) {
      let r = bytes[i * 3], g = bytes[i * 3 + 1], b = bytes[i * 3 + 2];
      if (r + g + b <= 24) { r = 34; g = 34; b = 38; }
      const x = (i % 16) * S, y = Math.floor(i / 16) * S;
      ctx.fillStyle = `rgb(${r},${g},${b})`;
      ctx.fillRect(x + S * 0.22, y + S * 0.22, S * 0.56, S * 0.56);
    }
  }
  let ledBusy = false;
  function pollLeds() {
    if (ledBusy || document.hidden) return;
    ledBusy = true;
    fetch('/api/unicorn/leds', { credentials: 'same-origin', cache: 'no-store' })
      .then(r => r.arrayBuffer()).then(buf => drawLeds(new Uint8Array(buf)))
      .catch(() => {}).finally(() => { ledBusy = false; });
  }
  setInterval(pollLeds, 100);

  // ── show something now ──
  const FX = [
    ['clock', 'Clock', 'linear-gradient(90deg,#1b2a6b,#e8c53a)'],
    ['rainbow', 'Rainbow', 'linear-gradient(90deg,#ff5f6d,#ffc371,#7cf29c,#5ec9ff,#b18cff)'],
    ['plasma', 'Plasma', 'linear-gradient(90deg,#ff3fa4,#7a3bff,#21d4fd,#ffde59)'],
    ['swirl', 'Swirl', 'radial-gradient(circle,#0f6,#06f 45%,#103 80%)'],
    ['checker', 'Checker', 'repeating-linear-gradient(90deg,#f7a33b 0 8px,#111 8px 16px)'],
    ['fire', 'Fire', 'linear-gradient(90deg,#2a0500,#c62a00,#ff8a00,#ffd36a)'],
    ['candle', 'Candle', 'radial-gradient(circle at 50% 70%,#fff3c4,#ff9a2e 35%,#3a1300 75%)'],
    ['stars', 'Stars', 'radial-gradient(circle at 20% 50%,#fff 1px,transparent 2px),radial-gradient(circle at 70% 40%,#fff 1px,transparent 2px),#05060c'],
    ['matrix', 'Matrix', 'repeating-linear-gradient(90deg,#062,#0f4 3px,#020 6px)'],
    ['life', 'Life', 'repeating-linear-gradient(45deg,#7cf29c 0 4px,#111 4px 9px)'],
    ['equaliser', 'Equaliser', 'linear-gradient(90deg,#2ce06a,#f4e23b,#ff4e3b)'],
    ['heart', 'Heart', 'linear-gradient(90deg,#3a0008,#ff1744,#3a0008)'],
  ];
  FX.forEach(([key, name, bg]) => {
    const b = document.createElement('button');
    const i = document.createElement('i'); i.style.background = bg;
    const s = document.createElement('span'); s.textContent = name;
    b.append(i, s);
    b.addEventListener('click', () => api('POST', '/api/play', { name: key })
      .then(() => log(`${name} sent to the HAT`)).catch(e => log('Could not reach the Pi: ' + e.message)));
    $('#fx').append(b);
  });

  // ── say something ──
  const msg = $('#msg');
  function say(text) {
    text = (text || '').trim(); if (!text) { msg.focus(); return; }
    const minutes = +$('#mins').value || 10;
    api('POST', '/api/message', { text, minutes, everywhere: Shared.everywhere() }).then(r => log(`Saying "${text.toUpperCase()}" for ${minutes} min${Shared.missed(r)}`))
      .catch(e => log('Could not send the message: ' + e.message));
  }
  $('#sayBtn').addEventListener('click', () => say(msg.value));
  msg.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing && e.keyCode !== 229) say(msg.value); });  // skip Enter that confirms IME text
  $('#hush').addEventListener('click', () => api('DELETE', '/api/message' + (Shared.everywhere() ? '?everywhere=1' : '')).then(r => log('Message stopped' + Shared.missed(r))));
  ['Dinner is ready!', 'Bedtime', 'Shoes on', 'Welcome home'].forEach(p => {
    const b = document.createElement('button'); b.className = 'chip'; b.textContent = p.toUpperCase();
    b.addEventListener('click', () => { msg.value = p; say(p); });
    $('#presets').append(b);
  });

  // ── playlist and now ──
  const describe = s => s.v === 'scroll' ? `"${s.text}"` : s.v === 'effect' ? s.name : s.v === 'icon' ? s.name : s.v === 'temp' ? `${Math.round(s.value)}°`
    : s.v === 'number' ? s.text : s.v === 'drawing' ? 'your drawing' : s.v === 'bin' ? `${s.color} bin` : s.v === 'dots' ? `${s.items.length} containers` : s.v;
  let lastSig = '';
  function renderPlaylist() {
    const ul = $('#playlist'), list = (state.board && state.board.items) || [];
    const sig = JSON.stringify(list.map(i => [i.name, i.steps.map(describe)]));
    if (sig === lastSig) return; lastSig = sig;
    ul.replaceChildren();
    if (!list.length) { ul.innerHTML = '<li><span class="idx">–</span><div class="t"><b>Nothing to show right now</b><div>The HAT shows the clock until an item has something to say.</div></div></li>'; return; }
    list.forEach((it, i) => {
      const li = document.createElement('li'); li.dataset.i = i;
      li.innerHTML = '<span class="idx"></span><div class="t"><b></b><div></div></div><div class="meta"></div>';
      li.querySelector('.idx').textContent = i + 1;
      li.querySelector('b').textContent = it.name;
      li.querySelector('.t div').textContent = it.steps.map(describe).join(' → ');
      const meta = li.querySelector('.meta');
      if (it.when) { const w = document.createElement('span'); w.className = 'when'; w.textContent = it.when; meta.append(w); }
      const k = document.createElement('span'); k.className = 'kind'; k.textContent = it.kind; meta.append(k);
      ul.append(li);
    });
  }
  function renderNow() {
    const now = (state.board && state.board.now) || {};
    const fresh = now.at && Date.now() / 1000 - now.at < 30;
    const el = $('#nowWhat'); el.textContent = fresh ? (now.name || now.kind || '…') : 'Not reporting';
    if (fresh && now.kind === 'message' && now.text) { const s = document.createElement('small'); s.textContent = now.text; el.append(s); }
    $$('.pl li').forEach(li => li.classList.toggle('on', now.kind === 'item' && +li.dataset.i === now.index));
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
  const setMsg = (t, ok = true) => { const m = $('#setMsg'); m.className = 'msgline ' + (ok ? 'ok' : 'err'); m.textContent = t; clearTimeout(setMsg.t); setMsg.t = setTimeout(() => { m.textContent = ''; }, 2500); };
  const patch = body => api('PATCH', '/api/settings', body).then(r => { state.cfg.settings = r.settings; setMsg('Saved. The HAT picks it up within a second.'); }).catch(e => setMsg(e.message, false));
  const bright = $('#bright'), speed = $('#speed');
  bright.addEventListener('input', () => { $('#brightOut').textContent = bright.value + '%'; });
  bright.addEventListener('change', () => patch({ brightness: +bright.value }));
  speed.addEventListener('input', () => { $('#speedOut').textContent = speed.value + ' col/s'; });
  speed.addEventListener('change', () => patch({ scroll_speed: +speed.value }));
  const setRot = r => $$('#rotSeg button').forEach(b => b.setAttribute('aria-pressed', +b.dataset.r === r));
  $$('#rotSeg button').forEach(b => b.addEventListener('click', () => { setRot(+b.dataset.r); patch({ rotate: +b.dataset.r }); }));
  ['offAt', 'onAt'].forEach(id => $('#' + id).addEventListener('change', () => patch({ off_at: $('#offAt').value, on_at: $('#onAt').value })));
  function fillSettings(s) {
    const d = s.display, sc = s.screen;
    bright.value = sc.brightness; $('#brightOut').textContent = sc.brightness + '%';
    speed.value = d.scroll_speed; $('#speedOut').textContent = d.scroll_speed + ' col/s';
    setRot(+d.rotate || 0);
    $('#offAt').value = sc.off_at || ''; $('#onAt').value = sc.on_at || '';
  }

  // ── maintenance ──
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
    const st = s.services[s.display_unit || 'pi-marquee-unicorn'];
    const pill = $('#botState'); pill.className = 'pill' + (st === 'active' ? ' ok' : ''); pill.textContent = st === 'active' ? 'Running' : 'Display ' + st;
    const used = s.mem_total - s.mem_available;
    const thr = s.throttled === 'throttled=0x0' ? 'OK' : (s.throttled === 'n/a' ? 'n/a' : s.throttled.replace('throttled=', ''));
    const box = $('#stats'); box.replaceChildren();
    box.append(
      stat('CPU temp', s.cpu_temp != null ? s.cpu_temp + '°C' : '?', 'Load ' + s.load[0].toFixed(2), s.cpu_temp),
      stat('Memory', fmtBytes(used), 'of ' + fmtBytes(s.mem_total), used / s.mem_total * 100),
      stat('SD card', fmtBytes(s.disk_used), 'of ' + fmtBytes(s.disk_total), s.disk_used / s.disk_total * 100),
      s.wifi ? stat('Wi-Fi', `${s.wifi.dbm} dBm`, s.wifi.dbm > -60 ? 'Good' : s.wifi.dbm > -70 ? 'Fair' : 'Weak', Math.max(0, Math.min(100, (s.wifi.dbm + 90) * 2.5))) : stat('Network', 'wired', ''),
      stat('Uptime', fmtDur(s.uptime), s.model.replace('Raspberry Pi ', 'Pi ')),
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
    edMsg('Checking…', true);
    api('POST', '/api/preview', { name: current, text: $('#editor').value }).then(r => {
      const errs = Object.entries(r.status).filter(([, v]) => !v.ok).map(([k, v]) => `${k}: ${v.error}`);
      edMsg(`${r.pages.length} item(s) would play now` + (errs.length ? ' · problems: ' + errs.join(' · ') : ''), !errs.length);
      const box = $('#edSteps'); box.replaceChildren();
      r.pages.forEach(it => { const d = document.createElement('div'); const b = document.createElement('b'); b.textContent = it.name + ': '; d.append(b, it.steps.map(describe).join(' → ')); box.append(d); });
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
    api('DELETE', '/api/config/' + current).then(() => { edMsg('Deleted (kept on the Pi as .deleted)', true); current = null; $('#editor').value = ''; $('#edName').textContent = '—'; loadConfig(); })
      .catch(e => edMsg(e.message, false));
  });
  $('#newBtn').addEventListener('click', () => {
    const n = $('#newName').value.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '-'); if (!n) return;
    const name = `playlists/${n}.yaml`;
    const tpl = `# ${n}\npages:\n  - type: clock\n  - type: effect\n    name: rainbow\n    secs: 10\n  - type: text\n    text: "HELLO FROM ${n.toUpperCase()}"\n`;
    api('PUT', '/api/config/' + name, { text: tpl }).then(() => { $('#newName').value = ''; return loadConfig(); }).then(() => openFile(name)).catch(e => edMsg(e.message, false));
  });

  // ── loading ──
  function loadConfig() { return api('GET', '/api/config').then(c => { state.cfg = c; Shared.displays(c.displays); $('#pwwarn').hidden = c.password_set; fillSettings(c.settings); renderFiles(); return c; }); }
  function loadBoard() { return api('GET', '/api/board').then(b => { state.board = b; renderPlaylist(); renderNow(); }).catch(() => { $('#nowWhat').textContent = 'Cannot reach the Pi'; }); }
  function loadStatus() { return api('GET', '/api/status').then(s => { state.status = s; Shared.undone(s.undone); renderStatus(s); }).catch(() => {}); }
  loadConfig().then(c => { const f = `playlists/${c.active}.yaml`; if (c.files.includes(f)) openFile(f); });
  loadBoard(); loadStatus();
  setInterval(loadBoard, 2000);
  setInterval(loadStatus, 15000);
})();
