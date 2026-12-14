/* Home page. Widgets are built in the order saved in Settings; each widget has an init function that fills it and polls. */
const {$, esc, get, post, fmtB, rate, pct, ago} = D;
let cfg = {apps: [], links: [], app_categories: []};
let svc = [];                       // last services answer (also feeds the launcher)
const mapName = m => (m || '').replace('de_', '').replace(/^./, c => c.toUpperCase());
const svg = p => `<svg viewBox="0 0 24 24" style="width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round">${p}</svg>`;
const KIND_ICON = {
  file: svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>'),
  text: svg('<path d="M4 6h16M4 12h16M4 18h10"/>'),
  link: svg('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>')
};
const GEAR = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>';

/* an icon that falls back to the first letter when the png is missing (no inline handlers: names are untrusted text) */
document.addEventListener('error', e => {
  const i = e.target;
  if (i.tagName === 'IMG' && i.dataset.l !== undefined) i.replaceWith(document.createTextNode(i.dataset.l));
}, true);
const icoHTML = r => `<div class="ico">${r.icon ? `<img src="icons/${esc(r.icon)}.png" alt="" data-l="${esc((r.display || '?')[0].toUpperCase())}">` : esc((r.display || '?')[0].toUpperCase())}</div>`;

/* ---------- widgets: markup ---------- */
const I = (n, c) => D.icon(n, c);
const EMPTY = (ic, t, a = '') => `<div class="emptyx">${I(ic)}<span>${t}</span>${a}</div>`;
/* [S, M, L] column spans out of 12 (Grid layout); Focus ignores sizes */
const SPANS = {apps: [12, 12, 12], services: [5, 7, 12], nuc: [4, 5, 12], drop: [4, 5, 12], desktop: [3, 3, 6], cs2: [3, 4, 8], links: [6, 12, 12], backups: [3, 4, 6], speed: [3, 4, 6], notes: [4, 6, 12]};
const HALF = new Set(['desktop', 'cs2', 'backups', 'speed']);          // two per row in Focus
const MARKUP = {
  apps: () => `<section class="card"><h2>${I('apps')}Apps <span><a href="settings#apps">Customize</a></span></h2><div class="achips" id="achips"></div><div class="agroups" id="agroups"><div class="sk" style="height:150px;grid-column:1/-1"></div></div></section>`,
  services: () => `<section class="card"><h2>${I('server')}Services <span id="svsum"></span></h2>
    <button type="button" class="svhead" id="svtog" aria-expanded="false" aria-controls="svfold"><div class="svbar" id="svbar"><span class="sk" style="flex:1;height:22px"></span></div><span class="svmsg" id="svmsg">Checking...</span><svg class="svchev" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg></button>
    <div class="fold" id="svfold"><div><div id="svdots"></div><div class="collapse" id="svwrap"><div id="svlist"></div></div><div id="svhint" class="dim small">Hover a dot to peek, click a name to see its items.</div><a href="#" id="hidtog" class="dim small">Show hidden</a></div></div></section>`,
  nuc: () => `<section class="card"><h2>${I('cpu')}NUC <span id="nucup"></span></h2><div class="stats" id="nuc"><div class="sk" style="height:150px;grid-column:span 2"></div></div><div class="fold" id="nucx"><div><div class="stats" id="nuc2"></div></div></div><div class="morerow"><button type="button" class="morebtn2" id="nucmore" aria-expanded="false">Network speed</button><a class="dim small" href="#monitoring">History and top containers</a></div></section>`,
  drop: () => `<section class="card"><h2>${I('inbox')}Drop <a href="https://drop.lab" target="_blank" rel="noopener">Open</a></h2>
    <form class="dropbox" id="dform"><input id="dtext" placeholder="Send a note or link to all devices" autocomplete="off" maxlength="20000"><button class="pri" aria-label="Send">Send</button></form>
    <div id="dlist"><div class="sk" style="height:48px"></div></div></section>`,
  desktop: () => `<a class="card dsklink dskpill noedge" href="#desktop"><span class="dot" id="ddot"></span><div class="dskt"><b id="dtxt">checking...</b><small>Gaming PC</small></div>${I('monitor')}</a>`,
  cs2: () => `<a class="cs2card" id="cs2c" href="#cs2" style="background-image:url(maps/de_ancient.jpg)"></a>`,
  links: () => `<section class="card"><h2>${I('link')}My links <button class="edit" id="bedit" type="button">Edit</button></h2><div class="links" id="links"></div>
    <form class="add" id="addf"><input id="ln" placeholder="Name" required><input id="lu" type="url" placeholder="https://..." required><button>Add</button></form></section>`,
  backups: () => `<a class="card dsklink" href="#storage" id="bkc"><h2>${I('disk')}Backups <span>Details</span></h2><div id="bkw"><div class="sk" style="height:60px"></div></div></a>`,
  speed: () => `<a class="card dsklink" href="#network" id="spc"><h2>${I('gauge')}Internet <span>Details</span></h2><div id="spw"><div class="sk" style="height:60px"></div></div></a>`,
  notes: () => `<section class="card"><h2>${I('note')}Sticky notes</h2><form class="dropbox" id="nform"><input id="ntext" placeholder="Jot something down" autocomplete="off" maxlength="600"><button class="pri">Add</button></form><div class="snotes" id="snotes"></div></section>`
};
const WTITLE = {apps: 'Apps', services: 'Services', nuc: 'NUC', drop: 'Drop', desktop: 'Desktop', cs2: 'CS2', links: 'My links', backups: 'Backups', speed: 'Internet', notes: 'Sticky notes'};
/* phone-first: what you reach for on a phone comes first when the layouts are not split */
const phoneOrder = ord => D.PHONE_ORDER.filter(w => ord.includes(w)).concat(ord.filter(w => !D.PHONE_ORDER.includes(w)));

/* ---------- hero, status strip, launcher ---------- */
function hero() {
  const h = new Date().getHours();
  $('hello').textContent = h < 5 ? 'Good night' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
  $('today').textContent = new Date().toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long'});
}
let dropCount = null;
async function strip() {
  const s = await get('api/summary').catch(() => null);
  const pill = (dot, html, href) => `<${href ? `a href="${href}"` : 'span'} class="sp"><span class="dot live ${dot}"></span>${html}</${href ? 'a' : 'span'}>`;
  let h = '';
  if (!s || !s.services) h += pill('warn', 'Monitoring <b>not reachable</b>');
  else {
    const d = s.services.down.length;
    h += pill(d ? 'bad' : 'ok', `<b>${s.services.up}/${s.services.total}</b> services up${d ? ' - ' + esc(s.services.down.slice(0, 2).join(', ')) + (d > 2 ? ' +' + (d - 2) : '') : ''}`);
  }
  if (s && s.containers) {
    const u = s.containers.unhealthy.length;
    h += pill(u ? 'warn' : 'ok', `<b>${s.containers.running}</b> containers running${u ? ' - ' + u + ' need a look' : ''}`);
  }
  if (s && s.desktop) h += pill(s.desktop.up === true ? 'ok' : s.desktop.up === false ? 'bad' : 'warn', `Desktop <b>${s.desktop.up === true ? 'on' : s.desktop.up === false ? 'off' : '?'}</b>`, '#desktop');
  if (dropCount > 0) h += pill('ok', `<b>${dropCount}</b> in Drop`, 'https://drop.lab');
  $('strip').innerHTML = h;
}

let sel = -1, hits = [];
function launcher() {
  const q = $('q'), res = $('res');
  const pool = () => [
    ...cfg.apps.map(a => ({name: a.name, url: a.url, icon: a.icon, tag: a.category})),
    ...svc.flatMap(g => g.monitors).filter(r => r.url).map(r => ({name: r.display, url: r.url, icon: r.icon && 'icons/' + r.icon + '.png', tag: 'service'}))
  ];
  const draw = () => {
    const t = q.value.trim().toLowerCase();
    if (!t) { res.classList.remove('on'); hits = []; return; }
    const seen = new Set();
    hits = pool().filter(x => x.name.toLowerCase().includes(t) && !seen.has(x.url) && seen.add(x.url))
      .sort((a, b) => (b.name.toLowerCase().startsWith(t)) - (a.name.toLowerCase().startsWith(t))).slice(0, 7);
    sel = hits.length ? 0 : -1;
    res.innerHTML = hits.length ? hits.map((x, i) => `<a href="${esc(x.url)}" target="_blank" rel="noopener" class="${i === 0 ? 'sel' : ''}">${x.icon ? `<img src="${esc(x.icon)}" alt="">` : ''}${esc(x.name)}<small>${esc(x.tag || '')}</small></a>`).join('')
      : '<a style="pointer-events:none;color:var(--dim)">Nothing matches</a>';
    res.classList.add('on');
  };
  const mark = () => [...res.querySelectorAll('a')].forEach((a, i) => a.classList.toggle('sel', i === sel));
  q.addEventListener('input', draw);
  q.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (hits.length) { sel = (sel + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length; mark(); } }
    else if (e.key === 'Enter' && hits[sel]) { window.open(hits[sel].url, '_blank', 'noopener'); q.value = ''; draw(); }
    else if (e.key === 'Escape') { q.value = ''; draw(); q.blur(); }
  });
  q.addEventListener('blur', () => setTimeout(() => res.classList.remove('on'), 150));
  q.addEventListener('focus', draw);
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) { e.preventDefault(); q.focus(); }
  });
}

/* ---------- apps: every category stacked on the page; the chips only scroll to a group ---------- */
const hostOf = u => { try { return new URL(u, location.href).host; } catch { return ''; } };
/* host -> true when a monitored service on that host is down (shown as a red dot on the app tile) */
const downHosts = () => new Set(svc.flatMap(g => g.monitors).filter(m => m.status === 0 && m.url).map(m => hostOf(m.url)));
const tile = (a, dn) => `<a class="app ${dn.has(hostOf(a.url)) ? 'down' : ''}" href="${esc(a.url)}" target="_blank" rel="noopener" title="${esc(a.name)}${dn.has(hostOf(a.url)) ? ' - service is down' : ''}"><div class="ic"><img src="${esc(a.icon)}" alt="" decoding="sync"></div><span>${esc(a.name)}</span></a>`;
function apps() {
  if (!$('agroups')) return;
  const ui = D.ui, vis = cfg.apps.filter(a => !ui.hiddenApps.includes(a.name)), dn = downHosts();
  const fav = ui.pinned.map(n => vis.find(a => a.name === n)).filter(Boolean);
  const cats = (cfg.app_categories || []).filter(c => vis.some(a => a.category === c));
  const other = vis.filter(a => !cats.includes(a.category));
  const groups = [...(fav.length ? [['Favourites', fav]] : []), ...cats.map(c => [c, vis.filter(a => a.category === c)]), ...(other.length ? [['Other', other]] : [])];
  const gh = groups.map(([n, l], i) => `<div class="agroup" id="ag${i}"><div class="alabel">${esc(n)}<small>${l.length}</small></div><div class="agrid">${l.map(a => tile(a, dn)).join('')}</div></div>`).join('') || EMPTY('apps', 'No apps are switched on.', '<a class="btn" href="settings#apps">Open Settings</a>');
  const ch = groups.length > 1 ? groups.map(([n], i) => `<button type="button" data-g="ag${i}">${esc(n)}</button>`).join('') : '';
  if ($('agroups').dataset.h !== gh) { $('agroups').innerHTML = gh; $('agroups').dataset.h = gh; }    // same markup: leave the DOM alone, so icons never reload
  if ($('achips').dataset.h !== ch) { $('achips').innerHTML = ch; $('achips').dataset.h = ch; }
}

/* ---------- services: uptime dot grid, hover peek, list ---------- */
let openCat = null, showHid = false;
const busy = new Set();
function sub(r) {
  if (r.container && r.state && r.state !== 'running') return `<span class="l">${esc(r.state)}</span>`;
  return r.status === 1 ? `up${r.ping != null ? ' - ' + r.ping + ' ms' : ''}` : r.status === 0 ? '<span class="l">down</span>' : 'no data';
}
const dcls = m => m.status === 1 ? 'ok' : m.status === 0 ? 'bad' : 'warn';
function drawSvc() {
  if (!$('svdots')) return;
  if (!svc.length) { $('svdots').innerHTML = ''; return; }
  let up = 0, all = 0;
  $('svdots').innerHTML = svc.map(g => {
    const ok = g.monitors.filter(m => m.status === 1).length;
    up += ok; all += g.monitors.length;
    return `<div class="dcat ${openCat === g.name ? 'on' : ''}"><button type="button" class="dname" data-c="${esc(g.name)}" aria-expanded="${openCat === g.name}">${esc(g.name)}<span class="n">${ok}/${g.monitors.length}</span></button>
      <div class="dgrid">${g.monitors.map(m => `<button type="button" class="d ${dcls(m)}" data-k="${esc(m.key)}" aria-label="${esc(m.display)}: ${m.status === 1 ? 'up' : m.status === 0 ? 'down' : 'no data'}"></button>`).join('')}</div></div>`;
  }).join('');
  $('svsum').innerHTML = `<span class="${up === all ? 'w' : 'l'}">${up}/${all} up</span>`;
  svSummary(up, all);
  const g = svc.find(x => x.name === openCat);
  $('svhint').style.display = g ? 'none' : '';
  $('svwrap').classList.toggle('open', !!g);
  clearTimeout(drawSvc.t);
  if (!g) { drawSvc.t = setTimeout(() => { $('svlist').innerHTML = ''; $('svlist').dataset.h = ''; }, 420); return; }     // keep the rows while it folds away
  const sh = g ? g.monitors.map(r => `<div class="srow ${r.hidden ? 'hid' : ''}" data-k="${esc(r.key)}">${icoHTML(r)}<div class="nm"><b>${esc(r.display)}</b><small>${r.hidden ? 'hidden - ' : ''}${sub(r)}</small></div>
    ${r.container ? `<button class="sw ${r.state === 'running' ? 'on' : ''} ${busy.has(r.key) ? 'busy' : ''}" data-t="${esc(r.key)}" ${r.protected || busy.has(r.key) ? 'disabled' : ''} title="${r.protected ? 'Locked: the homelab depends on this' : r.state === 'running' ? 'Turn off' : 'Turn on'}" role="switch" aria-checked="${r.state === 'running'}" aria-label="Toggle ${esc(r.display)}"></button>` : '<span class="tag">monitor</span>'}
    <button class="gear" data-s="${esc(r.key)}" aria-label="Settings for ${esc(r.display)}">${GEAR}</button></div>`).join('') : '';
  if ($('svlist').dataset.h !== sh) { $('svlist').innerHTML = sh; $('svlist').dataset.h = sh; }
}
async function services() {
  const g = await get(showHid ? 'api/services/all' : 'api/services').catch(() => null);
  if (!g) { if ($('svhint')) { $('svhint').style.display = ''; $('svhint').textContent = 'Uptime Kuma is not reachable.'; } return; }
  svc = g;
  apps();
  if (!$('svdots')) return;
  if (!g.some(x => x.name === openCat)) openCat = null;
  drawSvc();
}
/* hover peek */
let peekT;
function peek(btn) {
  const m = svc.flatMap(g => g.monitors).find(x => x.key === btn.dataset.k); if (!m) return;
  let p = $('peek');
  if (!p) { p = document.createElement('div'); p.id = 'peek'; p.className = 'peek'; document.body.append(p); }
  p.innerHTML = `<b>${esc(m.display)}</b><span class="dim">${esc(m.category)}</span><div style="margin-top:6px">${sub(m)}${m.uptime != null ? ' - ' + (m.uptime * 100).toFixed(1) + '% over 24 h' : ''}</div>${m.container ? `<div class="dim">container ${esc(m.container)}: ${esc(m.state || '?')}</div>` : ''}
    <div class="beats">${(m.beats || []).map(b => `<i class="${b === 1 ? 'ok' : b === 0 ? 'bad' : ''}"></i>`).join('')}</div>`;
  const r = btn.getBoundingClientRect(), pw = 240;
  p.style.left = Math.max(8, Math.min(innerWidth - pw - 8, r.left + r.width / 2 - pw / 2)) + 'px';
  p.style.top = (r.bottom + 8 + 150 > innerHeight ? r.top - 8 - 130 : r.bottom + 8) + 'px';
  requestAnimationFrame(() => p.classList.add('on'));
}
const unpeek = () => { clearTimeout(peekT); const p = $('peek'); if (p) p.classList.remove('on'); };
/* one calm line: a tick per monitor, and a sentence; the detail stays folded unless something is down */
let svUser = null;
function svSummary(up, all) {
  const mons = svc.flatMap(g => g.monitors), bad = mons.filter(m => m.status === 0), name = m => m.display;
  const h = mons.map((m, i) => `<i class="${m.status === 1 ? '' : m.status === 0 ? 'bad' : 'warn'}" style="--i:${i}" title="${esc(m.display)}"></i>`).join('');
  if ($('svbar').dataset.h !== h) { $('svbar').innerHTML = h; $('svbar').dataset.h = h; }
  $('svmsg').innerHTML = bad.length ? `<b class="l">${bad.length} down</b> - ${esc(bad.slice(0, 2).map(name).join(', '))}${bad.length > 2 ? ' +' + (bad.length - 2) : ''}` : `<b class="w">All ${all} up</b>`;
  const open = svUser != null ? svUser : bad.length > 0;                       // a problem opens it by itself; your own choice wins after that
  $('svfold').classList.toggle('open', open); $('svtog').setAttribute('aria-expanded', String(open));
}
function servicesInit() {
  $('svtog').onclick = () => { svUser = !$('svfold').classList.contains('open'); svSummary(...[svc.flatMap(g => g.monitors).filter(m => m.status === 1).length, svc.flatMap(g => g.monitors).length]); };
  $('hidtog').onclick = e => { e.preventDefault(); showHid = !showHid; $('hidtog').textContent = showHid ? 'Hide hidden again' : 'Show hidden'; services(); };
  const dots = $('svdots');
  dots.onclick = e => {
    const d = e.target.closest('.d'), b = e.target.closest('.dname');
    if (d) { unpeek(); return openSheet(d.dataset.k); }
    if (b) { openCat = openCat === b.dataset.c ? null : b.dataset.c; drawSvc(); }
  };
  dots.addEventListener('mouseover', e => { const d = e.target.closest('.d'); if (d) { clearTimeout(peekT); peekT = setTimeout(() => peek(d), 120); } });
  dots.addEventListener('mouseout', e => { if (e.target.closest('.d')) unpeek(); });
  dots.addEventListener('focusin', e => { const d = e.target.closest('.d'); if (d) peek(d); });
  dots.addEventListener('focusout', unpeek);
  $('svlist').onclick = async e => {
    const t = e.target.closest('[data-t]'), s = e.target.closest('[data-s]');
    if (s) return openSheet(s.dataset.s);
    if (!t) return;
    const k = t.dataset.t, row = svc.flatMap(g => g.monitors).find(m => m.key === k), on = row.state === 'running';
    busy.add(k); drawSvc();
    const r = await post('api/service/power', {name: k, action: on ? 'off' : 'on'}).catch(() => ({message: 'failed'}));
    busy.delete(k); await services();
    if (r.message && !/^(Started|Stopped)$/.test(r.message)) D.toast(r.message);
  };
}

/* settings sheet for one service */
async function openSheet(k) {
  const d = await get('api/service?name=' + encodeURIComponent(k)).catch(() => null);
  if (!d || d.error) return;
  const row = svc.flatMap(g => g.monitors).find(m => m.key === k) || {};
  const dk = d.docker, cats = svc.map(g => g.name);
  const up = dk && dk.started ? new Date(dk.started).toLocaleString('en-GB') : '-';
  $('sheetc').innerHTML = `<h2><span style="display:flex;align-items:center;gap:12px;font-size:17px">${icoHTML(row)}${esc(row.display || k)}</span><button class="edit" id="sx">Close</button></h2>
   ${d.note ? `<p class="dim small">${esc(d.note)}</p>` : ''}
   <h3>Status</h3><dl class="kv"><dt>Monitor</dt><dd>${row.status === 1 ? '<span class="w">up</span>' : row.status === 0 ? '<span class="l">down</span>' : 'no data'}${row.ping != null ? ' - ' + row.ping + ' ms' : ''}</dd>
   <dt>Uptime 24 h</dt><dd>${row.uptime != null ? (row.uptime * 100).toFixed(2) + '%' : '-'}</dd>
   ${dk ? `<dt>Container</dt><dd>${esc(d.container)} (${esc(dk.state)}${dk.health && dk.health !== 'none' ? ', ' + esc(dk.health) : ''})</dd><dt>Image</dt><dd>${esc(dk.image)}</dd><dt>Started</dt><dd>${esc(up)}</dd><dt>Restarts</dt><dd>${dk.restarts ?? 0}</dd><dt>On boot</dt><dd>${dk.policy && dk.policy !== 'no' ? 'starts automatically (' + esc(dk.policy) + ')' : 'stays stopped'}</dd>` : '<dt>Container</dt><dd class="dim">none - this is only a monitor</dd>'}</dl>
   <div class="acts">${d.url ? `<a class="btn" href="${esc(d.url)}" target="_blank" rel="noopener">Open</a>` : ''}${d.container ? `<a class="btn" href="https://logs.lab/" target="_blank" rel="noopener">Logs</a><button id="srs" ${d.protected ? 'disabled' : ''}>Restart</button>` : ''}</div>
   <h3>Display</h3>
   <label for="sn">Name</label><input type="text" id="sn" value="${esc(d.settings.name || '')}" placeholder="${esc(k)}">
   <label for="sc">Category</label><input type="text" id="sc" list="scl" value="${esc(d.settings.category || '')}" placeholder="${esc(row.category || '')}"><datalist id="scl">${cats.map(c => `<option>${esc(c)}`).join('')}</datalist>
   <label class="chk"><input type="checkbox" id="sh" ${d.settings.hidden ? 'checked' : ''}>Hide from the list</label>
   <div class="acts" style="margin-top:18px"><button id="ssv">Save</button><button id="srt">Reset</button></div><div id="smsg" class="dim small" style="margin-top:10px"></div>`;
  $('sheet').classList.add('on');
  $('sx').onclick = closeSheet;
  const save = async reset => { await post('api/service/settings', {name: k, display: reset ? '' : $('sn').value, category: reset ? '' : $('sc').value, hidden: reset ? false : $('sh').checked}); await services(); closeSheet(); };
  $('ssv').onclick = () => save(false); $('srt').onclick = () => save(true);
  if ($('srs')) $('srs').onclick = async () => { if (!await D.confirm('Restart ' + (row.display || k) + '?', 'Restart')) return; $('smsg').textContent = 'Restarting...'; const r = await post('api/service/power', {name: k, action: 'restart'}).catch(() => ({message: 'failed'})); $('smsg').textContent = r.message; services(); };
}
const closeSheet = () => $('sheet').classList.remove('on');
$('sheet').onclick = e => { if (e.target === $('sheet')) closeSheet(); };
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSheet(); });

/* ---------- NUC (live numbers from Glances, 24 h lines from Prometheus) ---------- */
let h24 = null;
const lineFor = k => h24 && h24[k] && h24[k].length > 1 ? C.line(h24[k], {h: 40, min: 0, max: k === 'temp' ? 100 : k === 'cpu' || k === 'mem' ? 100 : undefined, label: k + ' 24 hours'}) : '';
async function nuc24() { h24 = await get('api/history?h=24').catch(() => h24); fillLines(); }
function fillLines() { document.querySelectorAll('[data-k24]').forEach(el => { el.innerHTML = lineFor(el.dataset.k24); }); }
async function nuc() {
  const s = await get('api/nuc').catch(() => null);
  if (!s) { $('nuc').innerHTML = '<span class="dim small" style="grid-column:span 2">Glances is not reachable.</span>'; return; }
  $('nucup').textContent = s.uptime ? 'up ' + s.uptime.replace(/:\d\d$/, '') : '';
  const box = (l, v, subt, bar, k) => `<div class="stat"><div class="lbl">${l}${k ? ' <span class="dim">24 h</span>' : ''}</div><div class="val">${v}</div>${bar != null ? `<div class="bar"><i style="width:${bar}%"></i></div>` : ''}${k ? `<div class="l24" data-k24="${k}"></div>` : ''}<div class="lbl">${subt || ''}</div></div>`;
  $('nuc').innerHTML = box('CPU', pct(s.cpu), 'load ' + (s.load != null ? s.load.toFixed(2) : '-'), null, 'cpu') +
    box('Memory', pct(s.mem), s.mem_total ? fmtB(s.mem_used) + ' of ' + fmtB(s.mem_total) : '', null, 'mem') +
    box('Temperature', s.temp != null ? Math.round(s.temp) + ' C' : '-', 'package', null, 'temp') +
    box('Disk', pct(s.disk), s.disk_total ? fmtB(s.disk_used) + ' of ' + fmtB(s.disk_total) : '', s.disk);
  $('nuc2').innerHTML = box('Download', rate(s.rx), '', null, 'rx') + box('Upload', rate(s.tx), '', null, 'tx');
  fillLines();
}

/* ---------- desktop (status pill) ---------- */
async function desktop() {
  const d = await get('api/desktop').catch(() => ({up: null}));
  $('ddot').className = 'dot live ' + (d.up === true ? 'ok' : d.up === false ? 'bad' : 'warn');
  $('dtxt').textContent = d.up === true ? 'Desktop is on' : d.up === false ? 'Desktop is off' : 'Desktop unknown';
  deskUp = d.up; qaDraw();
}
let deskUp = null;

/* ---------- CS2 ---------- */
async function cs2() {
  const c = await get('api/cs2').catch(() => null);
  if (!c) return;
  const l = c.live, t = c.totals, last = c.recent[0];
  const live = l && l.map && l.map_phase && l.map_phase !== 'gameover' && l.mode;
  const m = live ? l.map : last && last.map;
  if (m) $('cs2c').style.backgroundImage = `url(maps/${encodeURIComponent(m)}.jpg)`;
  $('cs2c').innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:auto"><b style="font-size:15px">CS2</b><span class="pill ${live ? 'live' : ''}">${live ? 'Live' : 'Idle'}</span></div>
  ${live ? `<div class="big">${esc(l.score_us)} : ${esc(l.score_them)}</div><div style="opacity:.8;font-size:13px">${esc(mapName(l.map))} - round ${esc(l.round)}</div>`
    : last ? `<div class="big ${last.result === 'win' ? 'w' : last.result === 'loss' ? 'l' : ''}">${esc(last.score_us)} : ${esc(last.score_them)}</div><div style="opacity:.8;font-size:13px">Last match: ${esc(mapName(last.map))}${t && t.kd ? ' - K/D ' + esc(t.kd) : ''}</div>` : '<div style="opacity:.8">No matches yet - play one and it shows up here</div>'}
  <div style="opacity:.6;font-size:12px;margin-top:8px">Open stats</div>`;
}

/* ---------- Drop ---------- */
function dropInit() {
  $('dform').onsubmit = async e => {
    e.preventDefault();
    const t = $('dtext').value.trim();
    if (!t) return;
    const r = await post('api/drop/text', {text: t});
    if (r.ok) { $('dtext').value = ''; D.toast('Sent to Drop'); drop(); } else D.toast(r.message || 'Could not send');
  };
}
async function drop() {
  const d = await get('api/drop').catch(() => null);
  const box = $('dlist');
  if (!d || !d.configured) { dropCount = null; if (box) box.innerHTML = EMPTY('inbox', 'Drop is not connected yet. Add its token to the dash settings (docs/drop.md).'); return; }
  if (d.error) { dropCount = null; if (box) box.innerHTML = EMPTY('inbox', 'Drop is not reachable right now.'); return; }
  dropCount = d.count;
  strip();
  if (!box) return;
  box.innerHTML = d.items.slice(0, 3).map(it => {
    const label = it.kind === 'file' ? it.name : (it.text || '').replace(/\s+/g, ' ').slice(0, 80);
    const href = it.kind === 'file' ? `https://drop.lab/api/file/${encodeURIComponent(it.id)}` : it.kind === 'link' && /^https?:\/\//i.test(it.text || '') ? it.text : 'https://drop.lab';
    return `<a class="ditem" href="${esc(href)}" target="_blank" rel="noopener"><div class="ico">${KIND_ICON[it.kind] || KIND_ICON.file}</div><div class="nm"><b>${esc(label)}</b><small>${esc(it.device)} - ${ago(it.created)}${it.kind === 'file' ? ' - ' + fmtB(it.size) : ''}</small></div></a>`;
  }).join('') + (d.items.length > 3 ? `<a class="dim small" href="https://drop.lab" target="_blank" rel="noopener">+ ${d.count - 3 > 0 ? d.count - 3 : d.items.length - 3} more in Drop</a>` : '') || EMPTY('inbox', 'Nothing in Drop yet. Send a note or link above, or share a file from your phone.');
}

/* ---------- links ---------- */
let editing = false;
const drawLinks = edit => { $('links').innerHTML = cfg.links.map((l, i) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.name)}${edit ? `<button type="button" data-i="${i}" title="Remove">x</button>` : ''}</a>`).join('') || '<span class="dim small">No links yet. Press Edit to add one.</span>'; };
const saveLinks = () => post('api/links', cfg.links);
function linksInit() {
  drawLinks(false);
  $('bedit').onclick = () => { editing = !editing; $('addf').classList.toggle('on', editing); $('bedit').textContent = editing ? 'Done' : 'Edit'; drawLinks(editing); };
  $('links').onclick = e => { const b = e.target.closest('button[data-i]'); if (!b) return; e.preventDefault(); cfg.links.splice(+b.dataset.i, 1); saveLinks(); drawLinks(editing); };
  $('addf').onsubmit = e => { e.preventDefault(); cfg.links.push({name: $('ln').value.trim(), url: $('lu').value.trim()}); $('ln').value = $('lu').value = ''; saveLinks(); drawLinks(editing); };
}

/* ---------- backups, internet speed, sticky notes ---------- */
async function backups() {
  const b = await get('api/backup').catch(() => null), box = $('bkw');
  if (!box) return;
  if (!b || b.error) { box.innerHTML = EMPTY('disk', b && b.error ? 'Cannot read the backup repository.' : 'No status yet - the host job has not run.'); return; }
  const age = b.last ? Date.now() / 1000 - b.last : null, stale = age == null || age > 36 * 3600, ok = b.result === 'success' && !stale;
  box.innerHTML = `<div class="kv"><span class="pillr ${b.running ? 'warn' : ok ? 'ok' : 'bad'}"><span class="dot live ${b.running ? 'warn' : ok ? 'ok' : 'bad'}"></span>${b.running ? 'Running' : ok ? 'OK' : stale ? 'Overdue' : 'Failed'}</span><span class="big" style="font-size:22px">${b.last ? ago(b.last) : '-'}</span></div><div class="mini"><span><b>${b.count}</b> snapshots</span><span><b>${fmtB(b.repo_bytes)}</b></span></div>`;
}
async function speed() {
  const s = await get('api/speedtest').catch(() => null), box = $('spw');
  if (!box) return;
  box.innerHTML = s && s.down ? `<div class="kv"><span class="big">${Math.round(s.down)}</span><small>Mbit/s down</small></div><div class="mini"><span>up <b>${Math.round(s.up)}</b></span><span>ping <b>${s.ping.toFixed(0)} ms</b></span></div>` : EMPTY('gauge', 'No speed test yet.');
}
let notes = [], notesBusy = false;
const saveNotes = () => post('api/notes', notes);
function drawNotes() {
  const el = $('snotes'); if (!el) return;
  el.innerHTML = notes.map((n, i) => `<div class="sn" data-c="${n.c}" data-i="${i}" title="Click to change colour">${esc(n.text)}<button type="button" class="x" data-x="${i}" aria-label="Delete note">x</button></div>`).join('') || EMPTY('note', 'No notes. Type one above.');
}
async function loadNotes() { if (notesBusy) return; const n = await get('api/notes').catch(() => null); if (n) { notes = n; drawNotes(); } }
function notesInit() {
  $('nform').onsubmit = e => { e.preventDefault(); const t = $('ntext').value.trim(); if (!t) return; notes.unshift({id: String(Date.now()), text: t, c: notes.length % 4}); $('ntext').value = ''; drawNotes(); saveNotes(); };
  $('snotes').onclick = async e => {
    const x = e.target.closest('[data-x]'), n = e.target.closest('.sn');
    if (x) notes.splice(+x.dataset.x, 1); else if (n) notes[+n.dataset.i].c = (notes[+n.dataset.i].c + 1) % 4; else return;
    drawNotes(); notesBusy = true; await saveNotes(); notesBusy = false;
  };
}

/* ---------- quick actions bar ---------- */
function qaDraw() {
  const el = $('qa'); if (!el) return;
  const on = deskUp === true;
  el.innerHTML = `<button type="button" data-a="${on ? 'off' : 'wake'}" class="${on ? 'danger' : ''}">${I('power')}${on ? 'Shut down PC' : 'Wake PC'}</button>
    <button type="button" data-a="paste">${I('inbox')}Paste to Drop</button>
    <button type="button" data-a="note">${I('note')}New note</button>
    <button type="button" data-a="palette">${I('search')}Search <kbd>Ctrl K</kbd></button>`;
}
function qaInit() {
  qaDraw();
  $('qa').onclick = async e => {
    const b = e.target.closest('[data-a]'); if (!b) return;
    if (b.dataset.a === 'off') { if (!(await D.confirm('Shut down the desktop?', 'Shut down'))) return; const r = await post('api/desktop/off', {}).catch(() => ({message: 'failed'})); D.toast(r.message || 'Shutdown requested'); [4000, 15000, 30000].forEach(t => setTimeout(async () => { const d = await get('api/desktop').catch(() => null); if (d) { deskUp = d.up; qaDraw(); } }, t)); }
    else if (b.dataset.a === 'wake') { const r = await post('api/desktop/wake', {}).catch(() => ({message: 'failed'})); D.toast(r.message || 'Wake sent'); }
    else if (b.dataset.a === 'paste') {
      let t = ''; try { t = (await navigator.clipboard.readText()).trim(); } catch { /* blocked: fall through */ }
      if (!t) { const i = $('dtext'); if (i) { i.scrollIntoView({block: 'center'}); i.focus(); D.toast('Type or paste it here'); } else D.toast('Clipboard is empty or blocked'); return; }
      const r = await post('api/drop/text', {text: t}); D.toast(r.ok ? 'Sent to Drop' : r.message || 'Could not send'); drop();
    } else if (b.dataset.a === 'note') { const i = $('ntext'); if (i) { i.scrollIntoView({block: 'center'}); i.focus(); } else window.PALETTE && PALETTE.open('note '); }
    else if (b.dataset.a === 'palette') window.PALETTE && PALETTE.open();
  };
}

/* ---------- layout ---------- */
/* desktop: a wide main column (apps, services, drop, links, notes) and a side column of live panels; phone: one stack, phone order */
const SIDE = new Set(['nuc', 'desktop', 'cs2', 'backups', 'speed']);
function layout(order, phone) {
  const wi = w => `<div class="wi wi-${w}" data-w="${w}">${MARKUP[w]()}</div>`;
  if (phone) return `<div class="hstack">${order.map(wi).join('')}</div>`;
  return `<div class="hmain">${order.filter(w => !SIDE.has(w)).map(wi).join('')}</div><div class="haside">${order.filter(w => SIDE.has(w)).map(wi).join('')}</div>`;
}

/* ---------- start ---------- */
(async () => {
  hero();
  const [c] = await Promise.all([get('api/config').catch(() => cfg), D.loadUI()]);
  cfg = c;
  const ui = D.ui, pr = D.prof;
  let order = pr.widgets.order.filter(w => !pr.widgets.hidden.includes(w));
  if (D.isPhone() && !ui.split) order = phoneOrder(order);
  $('grid').innerHTML = layout(order, D.isPhone());
  if (!order.length) $('grid').innerHTML = `<div class="wi">${EMPTY('apps', 'Every widget is switched off.', '<a class="btn" href="settings">Open Settings</a>')}</div>`;
  const has = w => order.includes(w);
  launcher(); qaInit();
  if (D.iosSafari() && !localStorage.getItem('dash.instx')) { $('install').hidden = false; $('instx').onclick = () => { localStorage.setItem('dash.instx', '1'); $('install').hidden = true; }; }
  $('achips') && ($('achips').onclick = e => { const b = e.target.closest('[data-g]'); if (b) D.scrollTo($(b.dataset.g), {pad: 16}); });
  if (has('apps')) apps();
  if (has('services')) servicesInit();
  if (has('drop')) dropInit();
  if (has('links')) linksInit();
  if (has('notes')) { notesInit(); D.poll(loadNotes, 20000, 'home'); }
  D.poll(services, 10000, 'home');                                  // also feeds the launcher, the app-tile dots and the palette, even with the widget hidden
  D.poll(strip, 15000, 'home');
  D.poll(async () => { const d = await get('api/desktop').catch(() => null); if (d) { deskUp = d.up; qaDraw(); } }, 15000, 'home');
  if (has('nuc')) { $('nucmore').onclick = () => { const o = !$('nucx').classList.contains('open'); $('nucx').classList.toggle('open', o); $('nucmore').setAttribute('aria-expanded', String(o)); $('nucmore').textContent = o ? 'Hide network speed' : 'Network speed'; if (window.FX) FX.tick(); };
    D.poll(nuc, 3000, 'home'); D.poll(nuc24, 60000, 'home'); }
  if (has('desktop')) D.poll(desktop, 15000, 'home');
  if (has('cs2')) D.poll(cs2, 5000, 'home');
  if (has('backups')) D.poll(backups, 60000, 'home');
  if (has('speed')) D.poll(speed, 300000, 'home');
  D.poll(drop, 10000, 'home');
})();
