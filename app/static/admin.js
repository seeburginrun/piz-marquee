(function () {
  'use strict';
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var cfg = null;
  var current = null;     // file open in the editor

  function api(method, url, body) {
    return fetch(url, {
      method: method, credentials: 'same-origin',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.error || j.output || ('HTTP ' + r.status));
        return j;
      });
    });
  }

  function toast(text) {
    var t = $('#toast'); t.textContent = text; t.classList.add('show');
    clearTimeout(toast._t); toast._t = setTimeout(function () { t.classList.remove('show'); }, 2600);
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function ago(ts) {
    if (!ts) return 'never';
    var s = Math.round(Date.now() / 1000 - ts);
    return s < 60 ? s + 's ago' : Math.round(s / 60) + 'm ago';
  }

  function bytes(n) {
    if (n == null) return '?';
    var u = ['B', 'KB', 'MB', 'GB', 'TB']; var i = 0;
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return n.toFixed(n >= 10 ? 0 : 1) + ' ' + u[i];
  }

  function dur(s) {
    s = Math.floor(s); var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return d ? d + 'd ' + h + 'h' : h ? h + 'h ' + m + 'm' : m + 'm';
  }

  function renderPages(target, pages, cols) {
    target.replaceChildren();
    if (!pages.length) { target.innerHTML = '<p class="muted">No pages would show right now (check "when" rules and source status).</p>'; return; }
    pages.forEach(function (p, i) {
      var div = document.createElement('div'); div.className = 'page';
      var html = p.lines.map(function (l) {
        if (l.charAt(0) === '@') { var t = l.slice(1); return '<span class="au">' + esc(t.padStart(cols)) + '</span>'; }
        return esc(l.padEnd(cols));
      }).join('\n');
      div.innerHTML = html + '<small>#' + (i + 1) + ' · ' + p.hold + 's</small>';
      target.appendChild(div);
    });
  }

  // ── tabs ──
  $$('nav button').forEach(function (b) {
    b.addEventListener('click', function () {
      $$('nav button').forEach(function (x) { x.classList.toggle('active', x === b); });
      $$('.tab').forEach(function (t) { t.classList.toggle('active', t.id === 'tab-' + b.dataset.tab); });
      if (b.dataset.tab === 'maint') { loadStatus(); loadLogs(); }
    });
  });

  // ── config + settings ──
  function loadConfig() {
    return api('GET', '/api/config').then(function (c) {
      cfg = c; Shared.displays(c.displays);
      $('#pwwarn').hidden = c.password_set;
      var sel = $('#playlistSel'); sel.replaceChildren();
      c.playlists.forEach(function (p) {
        var o = document.createElement('option'); o.value = p; o.textContent = p; o.selected = p === c.active; sel.appendChild(o);
      });
      $('#typeList').innerHTML = c.source_types.map(function (t) { return '<code>' + t + '</code>'; }).join(' ');
      renderFiles();
      fillSettings(c.settings);
    });
  }

  function fillSettings(s) {
    var th = $('#s_theme'); th.replaceChildren();
    cfg.themes.forEach(function (t) { var o = document.createElement('option'); o.value = t; o.textContent = t; o.selected = s.display.theme === t; th.appendChild(o); });
    ['cols', 'rows', 'hold_seconds', 'flip_ms', 'char_delay'].forEach(function (k) { $('#s_' + k).value = s.display[k]; });
    var sp = $('#s_speed'); sp.replaceChildren();
    var labels = { realistic: 'Realistic (every letter)', quick: 'Quick (last 12 letters)', snappy: 'Snappy (last 5 letters)' };
    (cfg.speeds || []).forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = labels[k] || k; o.selected = (s.display.speed || 'quick') === k; sp.appendChild(o); });
    $('#s_sound').checked = !!s.display.sound;
    $('#s_show_errors').checked = !!s.display.show_errors;
    $('#s_brightness').value = s.screen.brightness; $('#briVal').textContent = s.screen.brightness + '%';
    $('#s_off_at').value = s.screen.off_at || ''; $('#s_on_at').value = s.screen.on_at || '';
  }

  $('#s_brightness').addEventListener('input', function () { $('#briVal').textContent = this.value + '%'; });
  $('#s_brightness').addEventListener('change', function () {
    api('PATCH', '/api/settings', { brightness: +this.value }).then(function () { toast('Brightness set'); });
  });

  $('#saveSettings').addEventListener('click', function () {
    var body = {
      theme: $('#s_theme').value, speed: $('#s_speed').value, sound: $('#s_sound').checked, show_errors: $('#s_show_errors').checked,
      brightness: +$('#s_brightness').value, off_at: $('#s_off_at').value, on_at: $('#s_on_at').value
    };
    ['cols', 'rows', 'hold_seconds', 'flip_ms', 'char_delay'].forEach(function (k) { body[k] = +$('#s_' + k).value; });
    api('PATCH', '/api/settings', body).then(function (r) {
      cfg.settings = r.settings; $('#setMsg').className = 'msg ok'; $('#setMsg').textContent = 'Saved. The board will update in a few seconds.';
    }).catch(function (e) { $('#setMsg').className = 'msg err'; $('#setMsg').textContent = e.message; });
  });

  $('#playlistSel').addEventListener('change', function () {
    api('PATCH', '/api/settings', { playlist: this.value }).then(function () { toast('Playlist switched'); loadConfig(); setTimeout(loadBoard, 1500); });
  });

  // ── board tab ──
  function loadBoard() {
    api('GET', '/api/board').then(function (b) {
      renderPages($('#pagesNow'), b.pages, b.display.cols);
      $('#pageCount').textContent = '(' + b.pages.length + ' · playlist "' + b.playlist + '")';
    }).catch(function () {});
    api('GET', '/api/status').then(function (s) {
      Shared.undone(s.undone);
      $('#hostname').textContent = s.hostname; $('#hostip').textContent = s.ip;
      var ok = s.services['pi-marquee-kiosk'] === 'active';
      var h = $('#health'); h.className = 'pill ' + (ok ? 'ok' : 'bad'); h.textContent = ok ? 'kiosk running' : 'kiosk ' + s.services['pi-marquee-kiosk'];
      var tb = $('#srcTable tbody'); tb.replaceChildren();
      var keys = Object.keys(s.sources).sort();
      if (!keys.length) tb.innerHTML = '<tr><td class="muted">No sources used yet.</td></tr>';
      keys.forEach(function (k) {
        var v = s.sources[k];
        var tr = document.createElement('tr');
        tr.innerHTML = '<td><span class="dot ' + (v.ok ? 'ok' : 'bad') + '"></span>' + esc(k) + '</td><td>' +
          (v.ok ? '<span class="muted">ok · ' + ago(v.at) + '</span>' : esc(v.error)) + '</td>';
        tb.appendChild(tr);
      });
    }).catch(function () {});
  }

  ['DINNER IS READY', 'BEDTIME!', 'SHOES ON - LEAVING IN 5', 'WELCOME HOME'].forEach(function (p) {
    var b = document.createElement('button'); b.className = 'ghost'; b.textContent = p;
    b.addEventListener('click', function () { $('#msgText').value = p; });
    $('#msgPresets').appendChild(b);
  });

  $('#msgSend').addEventListener('click', function () {
    var text = $('#msgText').value.trim(); if (!text) return;
    var body = text.indexOf('\n') >= 0 ? { lines: text.split('\n').map(function (l) { return /^[\^>@]/.test(l) || l.indexOf('|') >= 0 ? l : '^' + l; }) } : { text: text };
    body.minutes = +$('#msgMins').value || 10; body.everywhere = Shared.everywhere();
    api('POST', '/api/message', body).then(function (r) { toast('Message on the board' + Shared.missed(r)); });
  });
  $('#msgClear').addEventListener('click', function () { api('DELETE', '/api/message' + (Shared.everywhere() ? '?everywhere=1' : '')).then(function (r) { toast('Message cleared' + Shared.missed(r)); }); });
  $('#reloadBoard').addEventListener('click', function () { action('reload-board'); $('#live').src = '/board?preview=1'; });
  $('#refreshData').addEventListener('click', function () { action('refresh-data'); setTimeout(loadBoard, 3000); });

  // ── content tab ──
  function renderFiles() {
    var ul = $('#fileList'); ul.replaceChildren();
    cfg.files.forEach(function (f) {
      var li = document.createElement('li');
      var isActive = f === 'playlists/' + cfg.active + '.yaml';
      li.innerHTML = '<span>' + esc(f) + '</span>' + (isActive ? '<span class="tag">active</span>' : '');
      if (f === current) li.className = 'sel';
      li.addEventListener('click', function () { openFile(f); });
      ul.appendChild(li);
    });
  }

  function openFile(name) {
    api('GET', '/api/config/' + name).then(function (r) {
      current = name; $('#editor').value = r.text; $('#editName').textContent = name;
      var isPl = name.indexOf('playlists/') === 0;
      $('#previewBtn').hidden = !isPl; $('#activateBtn').hidden = !isPl; $('#deleteBtn').hidden = !isPl;
      $('#editMsg').textContent = ''; $('#previewPages').replaceChildren();
      renderFiles();
    });
  }

  function editMsg(text, ok) { var m = $('#editMsg'); m.className = 'msg ' + (ok ? 'ok' : 'err'); m.textContent = text; }

  $('#editor').addEventListener('keydown', function (e) {
    if (e.key === 'Tab') { e.preventDefault(); var s = this.selectionStart; this.setRangeText('  ', s, this.selectionEnd, 'end'); }
    if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); $('#saveBtn').click(); }
  });

  $('#saveBtn').addEventListener('click', function () {
    if (!current) return;
    api('PUT', '/api/config/' + current, { text: $('#editor').value })
      .then(function () { editMsg('Saved ' + current, true); loadConfig(); })
      .catch(function (e) { editMsg(e.message, false); });
  });

  $('#previewBtn').addEventListener('click', function () {
    editMsg('Resolving…', true);
    api('POST', '/api/preview', { name: current, text: $('#editor').value }).then(function (r) {
      var errs = Object.keys(r.status).filter(function (k) { return !r.status[k].ok; })
        .map(function (k) { return k + ': ' + r.status[k].error; });
      editMsg(r.pages.length + ' page(s)' + (errs.length ? ' · problems: ' + errs.join(' · ') : ''), !errs.length);
      renderPages($('#previewPages'), r.pages, cfg.settings.display.cols);
    }).catch(function (e) { editMsg(e.message, false); });
  });

  $('#activateBtn').addEventListener('click', function () {
    var name = current.replace('playlists/', '').replace('.yaml', '');
    api('PATCH', '/api/settings', { playlist: name }).then(function () { toast('"' + name + '" is now showing'); loadConfig(); });
  });

  $('#deleteBtn').addEventListener('click', function () {
    if (!confirm('Delete ' + current + '? (kept on the Pi as .deleted)')) return;
    api('DELETE', '/api/config/' + current).then(function () {
      toast('Deleted'); current = null; $('#editor').value = ''; $('#editName').textContent = '—'; loadConfig();
    }).catch(function (e) { editMsg(e.message, false); });
  });

  $('#newBtn').addEventListener('click', function () {
    var n = $('#newName').value.trim().toLowerCase().replace(/[^a-z0-9_-]/g, '-');
    if (!n) return;
    var name = 'playlists/' + n + '.yaml';
    var tpl = '# ' + n + ' playlist\npages:\n  - type: clock\n  - type: text\n    lines:\n      - "^HELLO"\n      - ""\n      - "^FROM ' + n.toUpperCase() + '"\n';
    api('PUT', '/api/config/' + name, { text: tpl }).then(function () { $('#newName').value = ''; return loadConfig(); }).then(function () { openFile(name); });
  });

  // ── maintenance tab ──
  function stat(k, v, s, pct) {
    return '<div class="stat"><div class="k">' + k + '</div><div class="v">' + v + '</div>' +
      (s ? '<div class="s">' + s + '</div>' : '') + (pct != null ? '<div class="bar"><i style="width:' + Math.min(100, pct) + '%"></i></div>' : '') + '</div>';
  }

  function loadStatus() {
    api('GET', '/api/status').then(function (s) {
      var memUsed = s.mem_total - s.mem_available;
      var thr = s.throttled === 'throttled=0x0' ? 'OK' : s.throttled.replace('throttled=', '');
      var bl = s.backlight.present ? (s.backlight.on ? 'On · ' + s.backlight.percent + '%' : 'Off') : 'n/a';
      $('#stats').innerHTML =
        stat('CPU temp', s.cpu_temp != null ? s.cpu_temp + '°C' : '?', 'Load ' + s.load.map(function (x) { return x.toFixed(2); }).join(' '), s.cpu_temp) +
        stat('Memory', bytes(memUsed), 'of ' + bytes(s.mem_total), memUsed / s.mem_total * 100) +
        stat('SD card', bytes(s.disk_used), 'of ' + bytes(s.disk_total), s.disk_used / s.disk_total * 100) +
        stat('Uptime', dur(s.uptime), s.hostname + ' · ' + s.ip) +
        stat('Power', thr, thr === 'OK' ? 'No under-voltage' : (thr === 'n/a' ? 'vcgencmd not found' : 'Under-voltage seen: check the PSU')) +
        stat('Screen', bl, s.backlight.name || '') +
        stat('Services', s.services['pi-marquee-kiosk'], 'web ' + s.services['pi-marquee-web'] + ' · ssh ' + s.services.ssh) +
        stat('Software', 'v' + s.app_version, s.os);
    });
  }

  function action(name) {
    $('#actOut').textContent = name + '…';
    return api('POST', '/api/action', { action: name })
      .then(function (r) { $('#actOut').textContent = r.output || 'Done'; toast(r.output ? r.output.split('\n')[0] : 'Done'); })
      .catch(function (e) { $('#actOut').textContent = 'Failed: ' + e.message; });
  }

  $$('[data-act]').forEach(function (b) {
    b.addEventListener('click', function () {
      if (b.dataset.confirm && !confirm(b.dataset.confirm)) return;
      action(b.dataset.act).then(function () { setTimeout(loadStatus, 2000); });
    });
  });
  $('#scrOff').addEventListener('click', function () { action('screen-off'); });
  $('#scrOn').addEventListener('click', function () { action('screen-on'); });

  function loadLogs() {
    api('GET', '/api/logs?unit=' + $('#logUnit').value).then(function (r) {
      var o = $('#logOut'); o.textContent = r.text || '(empty)'; o.scrollTop = o.scrollHeight;
    }).catch(function (e) { $('#logOut').textContent = e.message; });
  }
  $('#logBtn').addEventListener('click', loadLogs);
  $('#logUnit').addEventListener('change', loadLogs);

  loadConfig().then(function () {
    var first = 'playlists/' + cfg.active + '.yaml';
    if (cfg.files.indexOf(first) >= 0) openFile(first);
  });
  loadBoard();
  setInterval(loadBoard, 15000);
})();
