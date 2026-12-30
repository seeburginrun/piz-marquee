// Shared by all three admin pages: put a backup back, and send a message to the other displays.
window.Shared = (function () {
  'use strict';
  const $ = s => document.querySelector(s);
  $('#restoreForm').addEventListener('submit', e => {
    e.preventDefault();
    const btn = e.target.querySelector('button'), msg = $('#restoreMsg'), body = new FormData();
    const say = (t, ok) => { msg.classList.toggle('ok', ok); msg.classList.toggle('err', !ok); msg.textContent = t; };
    body.append('file', $('#restoreFile').files[0]); btn.disabled = true;
    fetch('/api/backup', { method: 'POST', body, credentials: 'same-origin' })
      .then(r => r.json().then(j => { if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status); return j; }))
      .then(r => { say(`Put back ${r.restored.length} files. Reloading…`, true); setTimeout(() => location.reload(), 1500); })
      .catch(err => { say(err.message, false); btn.disabled = false; });
  });
  const undoneEl = document.createElement('div');
  undoneEl.className = 'banner'; undoneEl.setAttribute('role', 'status'); undoneEl.hidden = true; $('#pwwarn').after(undoneEl);
  return {
    // the display stopped after a change, so the web service went back to the last working settings
    undone(u) {
      const text = u ? `The display stopped after a change, so the last working settings are back (${new Date(u.at * 1000).toLocaleString()}). Your change is on the Pi as ${u.files.map(f => f + '.bak').join(', ')}.` : '';
      undoneEl.hidden = !u; if (undoneEl.textContent !== text) undoneEl.textContent = text;
    },
    displays(names) { $('#everyRow').hidden = !names || !names.length; $('#everyNames').textContent = (names || []).join(', '); },
    everywhere() { return !$('#everyRow').hidden && $('#everywhere').checked; },
    missed(r) { const bad = (r.others || []).filter(o => !o.ok); return bad.length ? `. Not on ${bad.map(o => `${o.name} (${o.error})`).join(', ')}` : ''; },
  };
})();
