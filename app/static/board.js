/* piz-marquee kiosk driver.
 * Polls /api/board and plays the resolved pages on a SolariBoard in order.
 * Uses the library's internal _layoutQuote/_displayQuote so we control page
 * order, per-page hold times and interruptions (vendor file is pinned). */
(function () {
  'use strict';
  var params = new URLSearchParams(location.search);
  var preview = params.has('preview');
  var POLL_MS = 4000;

  var el = document.getElementById('board');
  var offline = document.getElementById('offline');
  if (!preview) document.body.classList.add('kiosk');

  var data = null;          // latest /api/board payload
  var board = null;
  var displayKey = null;    // JSON of display settings the board was built with
  var reloadToken = null;
  var idx = 0;
  var holdTimer = null;
  var animating = false;
  var shownMsg = null;
  var shown = '';           // id of the settings on screen; '' until a page has been shown

  function idlePage() {
    var host = (data && data.host) ? data.host : location.host;
    return { lines: ['^PIZ-MARQUEE', '', '^NO PAGES YET', '', '^' + host + ':8080'], hold: 30 };
  }

  function size(cols, rows) {
    var W = window.innerWidth, H = window.innerHeight;
    var gap = Math.max(2, Math.round(W / 260));
    var pad = Math.max(6, Math.round(Math.min(W, H) / 36));
    var cw = Math.floor((W - 2 * pad - gap * (cols - 1)) / cols);
    var ch = Math.floor(cw * 1.45);
    var maxCh = Math.floor((H - 2 * pad - gap * (rows - 1)) / rows);
    if (ch > maxCh) { ch = maxCh; cw = Math.floor(ch / 1.45); }
    var s = document.documentElement.style;
    s.setProperty('--cw', cw + 'px');
    s.setProperty('--ch', ch + 'px');
    s.setProperty('--gap', gap + 'px');
    s.setProperty('--pad', pad + 'px');
    s.setProperty('--radius', Math.round(pad * 0.8) + 'px');
    s.setProperty('--fs', Math.round(ch * 0.62) + 'px');
  }

  // Replace the library's drum timing with configurable speed. Same forward-only
  // motion, but optionally starting only maxSpin letters before the target.
  function tuneDrum(b, disp) {
    var DRUM = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?\'-/%+\u00b0()&#';
    var minGap = disp.drumMin || 35, maxGap = disp.drumMax || 160, maxSpin = disp.maxSpin || 0;
    b._drumToChar = function (index, targetChar, baseDelay) {
      this._cancelCell(index);
      var fromIdx = DRUM.indexOf(this._currentChars[index]);
      var toIdx = DRUM.indexOf(targetChar);
      if (fromIdx < 0) fromIdx = 0;
      if (toIdx < 0) toIdx = 0;
      var steps = [], pos = fromIdx;
      while (pos !== toIdx) { pos = (pos + 1) % DRUM.length; steps.push(DRUM[pos]); }
      if (!steps.length) return 0;
      if (maxSpin > 0 && steps.length > maxSpin) steps = steps.slice(-maxSpin);
      var self = this, t = 0;
      for (var s = 0; s < steps.length; s++) {
        var p = s / steps.length;
        (function (when, ch) {
          self._cellTimers[index].push(setTimeout(function () { self._flipCell(index, ch); }, baseDelay + when));
        })(t, steps[s]);
        t += minGap + (maxGap - minGap) * p * p;
      }
      return t + this._flipMs;
    };
  }

  function build(d) {
    var disp = d.display;
    displayKey = JSON.stringify(disp);
    size(disp.cols, disp.rows);
    document.documentElement.style.setProperty('--flip', (disp.flipMs / 1000) + 's');
    board = new SolariBoard(el, {
      cols: disp.cols, rows: disp.rows, theme: disp.theme,
      flipMs: disp.flipMs, charDelay: Math.max(1, disp.charDelay),
      sound: disp.sound && !preview, quotes: [['']]
    });
    board._holdMs = 0;                      // we run our own hold timer
    board._charDelay = Math.min(disp.charDelay, disp.cascadeMax == null ? 200 : disp.cascadeMax);
    tuneDrum(board, disp);
    if (disp.sound && !preview) {
      try { board._initAudio(); } catch (e) { /* needs --autoplay-policy flag */ }
    }
    window.addEventListener('resize', function () { size(disp.cols, disp.rows); });
  }

  function messageActive() {
    return data && data.message && data.message.until * 1000 > Date.now();
  }

  function next() {
    clearTimeout(holdTimer);
    if (!board || !data) return;
    var page, config = data.config || '';
    if (messageActive()) {
      shownMsg = data.message.id;
      page = { lines: data.message.lines, hold: 10 };
    } else {
      shownMsg = null;
      var pages = data.pages.length ? data.pages : [idlePage()];
      if (idx >= pages.length) idx = 0;
      page = pages[idx++];
    }
    animating = true;
    board._cancelAll();
    board._displayQuote(board._layoutQuote(page.lines), function () {
      animating = false;
      shown = config;
      holdTimer = setTimeout(next, Math.max(1, page.hold) * 1000);
    });
  }

  function apply(d) {
    var first = data === null;
    if (!first && JSON.stringify(d.display) !== displayKey) { location.reload(); return; }
    if (reloadToken !== null && d.reload !== reloadToken) { location.reload(); return; }
    reloadToken = d.reload;
    if (data && data.playlist !== d.playlist) idx = 0;
    data = d;
    if (first) { build(d); next(); return; }
    // A new quick message (or one being cleared) jumps the queue once the current flip ends.
    var msgId = messageActive() ? d.message.id : null;
    if (msgId !== shownMsg && !animating) next();
  }

  function poll() {
    // The kiosk says what it's showing, so the web service can undo a change that stops it
    fetch('/api/board' + (preview ? '' : '?shown=' + encodeURIComponent(shown)), { cache: 'no-store', credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { offline.classList.remove('show'); try { apply(d); } catch (e) { shown = ''; throw e; } })
      .catch(function () { offline.classList.add('show'); })
      .then(function () { setTimeout(poll, POLL_MS); });
  }

  // Browsers start audio "suspended" until the page is clicked or a key is
  // pressed (the kiosk's Chromium flag skips this). Resume it on first input.
  function unlockAudio() {
    var ctx = board && board._audioCtx;
    if (ctx && ctx.state === 'suspended') ctx.resume();
  }
  document.addEventListener('pointerdown', unlockAudio);
  document.addEventListener('keydown', unlockAudio);

  // Tap the screen to skip to the next page.
  document.addEventListener('click', function () { if (!animating) next(); });

  window.addEventListener('error', function () { shown = ''; });

  poll();
})();
