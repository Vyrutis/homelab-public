/* Command palette (Ctrl/Cmd+K, or / away from a text field) + "g then letter" page jumps. Loaded by shell.js on every page. */
(() => {
  const D = window.D, $ = D.$, esc = D.esc;
  const GO = [['h', 'Home', 'home'], ['m', 'Monitoring', 'monitoring'], ['s', 'Storage and backups', 'storage'], ['n', 'Network', 'network'], ['c', 'CS2', 'cs2'], ['d', 'Desktop', 'desktop'], [',', 'Settings', 'settings']];
  const THEME = {bauhaus: 'Bauhaus', auto: 'Light (auto)', paper: 'Warm paper', dark: 'Dark'};
  let pool = null, items = [], sel = 0, el;
  async function load() {
    const [c, s] = await Promise.all([D.get('api/config').catch(() => ({apps: []})), D.get('api/services').catch(() => [])]);
    pool = {apps: c.apps || [], svc: (s || []).flatMap(g => g.monitors)};
  }
  const act = (name, hint, run) => ({kind: 'action', name, hint, run});
  const base = () => [
    ...GO.map(([k, n, u]) => ({kind: 'page', name: 'Go to ' + n, hint: 'g ' + k, run: () => { if (u === 'settings') location.href = 'settings'; else D.go(u); }})),
    act('Wake the desktop PC', 'action', async () => { const r = await D.post('api/desktop/wake', {}).catch(() => ({message: 'failed'})); D.toast(r.message || 'Wake sent'); }),
    act('Paste clipboard to Drop', 'action', async () => {
      let t = ''; try { t = (await navigator.clipboard.readText()).trim(); } catch { /* blocked */ }
      if (!t) return D.toast('Clipboard is empty or blocked');
      const r = await D.post('api/drop/text', {text: t}); D.toast(r.ok ? 'Sent to Drop' : r.message || 'Could not send');
    }),
    ...Object.entries(THEME).map(([id, n]) => act('Theme: ' + n, D.ui.theme === id ? 'current' : 'theme', () => D.saveUI({theme: id}))),
    ...(pool ? pool.apps.map(a => ({kind: 'app', name: a.name, hint: a.category || 'app', icon: a.icon, run: () => window.open(a.url, '_blank', 'noopener')})) : []),
    ...(pool ? pool.svc.filter(m => m.url).map(m => ({kind: 'service', name: m.display, hint: 'service', icon: m.icon && 'icons/' + m.icon + '.png', run: () => window.open(m.url, '_blank', 'noopener')})) : []),
    ...(pool ? pool.svc.filter(m => m.container && !m.protected).map(m => act('Restart ' + m.display, 'container', async () => {
      if (!await D.confirm('Restart ' + m.display + '?', 'Restart')) return;
      const r = await D.post('api/service/power', {name: m.key, action: 'restart'}).catch(() => ({message: 'failed'})); D.toast(r.message || 'Restarted');
    })) : [])
  ];
  function draw() {
    const q = $('pq').value.trim().toLowerCase();
    if (q.startsWith('note ') && q.length > 5) { const t = $('pq').value.trim().slice(5); items = [act('Add sticky note: ' + t, 'note', async () => { const n = await D.get('api/notes').catch(() => []); n.unshift({id: String(Date.now()), text: t, c: 0}); await D.post('api/notes', n); D.toast('Note added'); })]; }
    else if (q.startsWith('drop ') && q.length > 5) { const t = $('pq').value.trim().slice(5); items = [act('Send to Drop: ' + t, 'drop', async () => { const r = await D.post('api/drop/text', {text: t}); D.toast(r.ok ? 'Sent to Drop' : 'Could not send'); })]; }
    else {
      const all = base();
      items = (q ? all.filter(x => x.name.toLowerCase().includes(q)) : all.filter(x => x.kind === 'page' || x.kind === 'action').slice(0, 9))
        .sort((a, b) => q ? (b.name.toLowerCase().startsWith(q)) - (a.name.toLowerCase().startsWith(q)) : 0).slice(0, 9);
    }
    sel = 0;
    $('plist').innerHTML = items.map((x, i) => `<button type="button" class="pi ${i === 0 ? 'sel' : ''}" data-i="${i}">${x.icon ? `<img src="${esc(x.icon)}" alt="">` : `<span class="pk">${x.kind === 'page' ? '&rarr;' : x.kind === 'action' ? '&#9889;' : ''}</span>`}<span>${esc(x.name)}</span><small>${esc(x.hint || '')}</small></button>`).join('') || '<p class="empty" style="padding:14px">Nothing matches. Try "note buy milk" or "drop https://...".</p>';
  }
  const mark = () => [...$('plist').children].forEach((b, i) => b.classList.toggle('sel', i === sel));
  async function open(pre = '') {
    if (!el) {
      el = document.createElement('div'); el.id = 'pal'; el.className = 'pal'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Command palette');
      el.innerHTML = '<div class="pbox"><input id="pq" type="text" placeholder="Jump to a page, app or service. Or: note ..., drop ..." autocomplete="off" aria-label="Command"><div id="plist"></div><div class="phint">Enter to run - Esc to close - g then h/m/s/n/c/d to jump</div></div>';
      document.body.append(el);
      el.onclick = e => { if (e.target === el) close(); };
      $('pq').oninput = draw;
      $('pq').onkeydown = e => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (items.length) { sel = (sel + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length; mark(); } }
        else if (e.key === 'Enter' && items[sel]) { const it = items[sel]; close(); it.run(); }
        else if (e.key === 'Escape') close();
      };
      $('plist').onclick = e => { const b = e.target.closest('[data-i]'); if (b) { const it = items[+b.dataset.i]; close(); it.run(); } };
    }
    el.classList.add('on'); $('pq').value = pre; draw(); $('pq').focus();
    if (!pool) load().then(() => el.classList.contains('on') && draw());
  }
  const close = () => el && el.classList.remove('on');
  window.PALETTE = {open, close};
  let gAt = 0;
  document.addEventListener('keydown', e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) || document.activeElement.isContentEditable;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); el && el.classList.contains('on') ? close() : open(); return; }
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === '/' && !D.$('q')) { e.preventDefault(); open(); return; }
    if (e.key === 'g') { gAt = Date.now(); return; }
    if (Date.now() - gAt < 1200) { const t = GO.find(x => x[0] === e.key); gAt = 0; if (t) { e.preventDefault(); if (t[2] === 'settings') location.href = 'settings'; else D.go(t[2]); } }
  });
})();
