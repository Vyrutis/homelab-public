/* Shared shell for every dash page: helpers (D.*), saved UI settings, theme + font, left rail (desktop) / bottom tabs (phone).
   Load in <head> without defer so the theme, accent and font apply before first paint. */
(() => {
  const KEY = 'dash.ui';
  const WIDGETS = ['apps', 'services', 'nuc', 'desktop', 'backups', 'speed', 'notes', 'drop', 'cs2', 'links'];
  const THEMES = ['bauhaus', 'dark', 'light', 'paper', 'auto'];
  const DEF_ACC = '#9db8f5';                       // the old default; stored as "" = "use the theme's own accent"
  const PROF = {layout: 'focus', widgets: {order: WIDGETS, hidden: ['backups', 'speed', 'notes']}, sizes: {}};
  const DEFAULTS = {accent: '', theme: 'bauhaus', font: 'geist', density: 'cozy', refresh: 'normal', wallpaper: false, split: false,
    layout: PROF.layout, widgets: PROF.widgets, sizes: {}, phone: null, pinned: [], hiddenApps: []};
  const ICONS = {
    home: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v9.5h13V10"/>',
    monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    disk: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
    game: '<rect x="2.5" y="7" width="19" height="11" rx="4"/><path d="M7 10.5v4M5 12.5h4M15.5 11.5h.01M18 13.5h.01"/>',
    shield: '<path d="M12 3 4.5 6v5.5c0 4.6 3.1 8.2 7.5 9.5 4.4-1.3 7.5-4.9 7.5-9.5V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    more: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    apps: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    server: '<rect x="3.5" y="4" width="17" height="6.5" rx="2"/><rect x="3.5" y="13.5" width="17" height="6.5" rx="2"/><path d="M7.5 7.3h.01M7.5 16.8h.01"/>',
    cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
    cloud: '<path d="M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.5a4 4 0 0 1-.5 8.5z"/>',
    gauge: '<path d="M4.5 17a8.5 8.5 0 1 1 15 0"/><path d="m12 13 4-4"/>',
    note: '<path d="M5 4h14v11l-5 5H5z"/><path d="M14 20v-5h5"/>',
    inbox: '<path d="M3.5 13h5l1 2.5h5l1-2.5h5"/><path d="M5.5 5h13l2 8v6h-17v-6z"/>',
    link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    bolt: '<path d="M13 3 5 13.5h6L10 21l8-10.5h-6z"/>',
    star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.5 16a5 5 0 0 1 7 0"/><path d="M12 19.5h.01"/>',
    power: '<path d="M12 3v9"/><path d="M6.5 6.5a8 8 0 1 0 11 0"/>',
    terminal: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="m7 10 3 2.5L7 15M12.5 15H17"/>',
    chart: '<path d="M4 20V4"/><path d="M4 20h16"/><path d="m7.5 15 3.5-4.5 3 3L19 7"/>'
  };
  // Pages. [id, label, href, icon, onPhoneBar]. The phone bar fits four plus "More".
  const PAGES = [['home', 'Home', 'home', 1], ['monitoring', 'Monitor', 'activity', 1], ['desktop', 'Desktop', 'monitor', 1], ['storage', 'Storage', 'disk', 1],
    ['network', 'Network', 'globe', 0], ['cs2', 'CS2', 'game', 0]];                      // scroll sections of the one page; Settings is a page of its own
  const isPhone = () => matchMedia('(max-width:720px)').matches;

  const cleanProf = (u, base) => {
    const o = {layout: base.layout, widgets: {order: base.widgets.order.slice(), hidden: base.widgets.hidden.slice()}, sizes: {}};
    if (!u || typeof u !== 'object') return o;
    if (['focus', 'grid'].includes(u.layout)) o.layout = u.layout;
    if (u.widgets && Array.isArray(u.widgets.order)) {
      const ord = u.widgets.order.filter((w, i, a) => WIDGETS.includes(w) && a.indexOf(w) === i);
      o.widgets.order = ord.concat(WIDGETS.filter(w => !ord.includes(w)));      // new widgets show up at the end
      o.widgets.hidden = (Array.isArray(u.widgets.hidden) ? u.widgets.hidden : []).filter(w => WIDGETS.includes(w));
      // a widget that did not exist when this was saved stays off until it is switched on in Settings
      const known = new Set(u.widgets.order);
      for (const w of WIDGETS) if (!known.has(w) && !o.widgets.hidden.includes(w) && PROF.widgets.hidden.includes(w)) o.widgets.hidden.push(w);
    }
    if (u.sizes && typeof u.sizes === 'object') for (const w of WIDGETS) if (['s', 'm', 'l'].includes(u.sizes[w])) o.sizes[w] = u.sizes[w];
    return o;
  };
  const clean = u => {
    const o = JSON.parse(JSON.stringify(DEFAULTS));
    if (!u || typeof u !== 'object') return o;
    if (/^#[0-9a-f]{6}$/i.test(u.accent || '') && u.accent.toLowerCase() !== DEF_ACC) o.accent = u.accent.toLowerCase();
    if (THEMES.includes(u.theme)) o.theme = u.theme;
    if (['geist', 'system'].includes(u.font)) o.font = u.font;
    if (['cozy', 'compact'].includes(u.density)) o.density = u.density;
    if (['normal', 'slow'].includes(u.refresh)) o.refresh = u.refresh;
    o.wallpaper = u.wallpaper === true;
    o.split = u.split === true;
    Object.assign(o, cleanProf(u, DEFAULTS));
    o.phone = u.phone && typeof u.phone === 'object' ? cleanProf(u.phone, DEFAULTS) : null;
    o.pinned = Array.isArray(u.pinned) ? u.pinned.filter(x => typeof x === 'string').map(x => x.slice(0, 60)).slice(0, 60) : [];
    o.hiddenApps = Array.isArray(u.hiddenApps) ? u.hiddenApps.filter(x => typeof x === 'string').map(x => x.slice(0, 100)).slice(0, 100) : [];
    return o;
  };
  let ui;
  try { ui = clean(JSON.parse(localStorage.getItem(KEY))); } catch { ui = clean(null); }
  const root = document.documentElement;
  const dark = matchMedia('(prefers-color-scheme: dark)');
  const theme = () => {
    const t = ui.theme === 'auto' ? (dark.matches ? 'dark' : 'light') : ui.theme;
    root.dataset.theme = t;
    root.dataset.font = ui.font;
    root.dataset.density = ui.density;
    root.dataset.wall = ui.wallpaper ? '1' : '0';
    if (ui.accent) root.style.setProperty('--acc', ui.accent); else root.style.removeProperty('--acc');
    let m = document.querySelector('meta[name=theme-color]');
    if (m) m.content = {dark: '#14161b', light: '#f3f4f7', paper: '#ede7dc', bauhaus: '#f1ece0'}[t];
    if (ui.wallpaper) root.style.setProperty('--wall', 'url(wallpaper.jpg?v=' + (localStorage.getItem('dash.wall') || 0) + ')'); else root.style.removeProperty('--wall');
  };
  theme();
  dark.addEventListener('change', theme);

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const get = async u => {
    const r = await fetch(u, {cache: 'no-store'});
    if (!r.ok) throw new Error(r.status);
    return r.json();
  };
  const post = async (u, b) => {
    const r = await fetch(u, {method: 'POST', headers: {'X-Dash': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(b)});
    const j = await r.json().catch(() => ({}));
    if (!r.ok && !j.message) j.message = j.error || ('error ' + r.status);
    return j;
  };
  let saving = Promise.resolve();
  const D = {
    KEY, WIDGETS, THEMES, PHONE_ORDER: ['apps', 'drop', 'desktop', 'services', 'notes', 'backups', 'speed', 'nuc', 'cs2', 'links'], DEFAULTS, ICONS, PAGES, esc, get, post, clean, isPhone,
    $: id => document.getElementById(id),
    get ui() { return ui; },
    /* the layout in force on this device: the phone profile when "separate layouts" is on and this is a phone */
    get prof() { return ui.split && ui.phone && isPhone() ? ui.phone : ui; },
    /* the profile Settings edits on this device, as a patch for saveUI */
    profPatch(p) {
      if (ui.split && isPhone()) return {phone: {...(ui.phone || {layout: ui.layout, widgets: ui.widgets, sizes: ui.sizes}), ...p}};
      return p;
    },
    icon: (n, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ''}</svg>`,
    fmtB: b => b >= 1e12 ? (b / 1e12).toFixed(1) + ' TB' : b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : b >= 1e3 ? (b / 1e3 | 0) + ' kB' : (b | 0) + ' B',
    rate: b => b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB/s' : (b / 1e3).toFixed(0) + ' kB/s',
    pct: v => v == null ? '-' : Math.round(v) + '%',
    ago(t) {
      const s = Math.max(0, Date.now() / 1000 - t);
      return s < 60 ? 'now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : s < 86400 ? Math.floor(s / 3600) + ' h ago' : Math.floor(s / 86400) + ' d ago';
    },
    /* in-page confirm dialog (replaces the browser's confirm()); resolves true/false */
    confirm(msg, ok = 'Confirm') {
      return new Promise(res => {
        const o = document.createElement('div'); o.className = 'dlg-scrim';
        o.innerHTML = '<div class="dlg card noedge" role="alertdialog" aria-modal="true"><p></p><div class="dlg-b"><button type="button" class="dlg-no">Cancel</button><button type="button" class="dlg-ok"></button></div></div>';
        o.querySelector('p').textContent = msg; o.querySelector('.dlg-ok').textContent = ok;
        const done = v => { document.removeEventListener('keydown', key, true); o.remove(); res(v); };
        const key = e => { if (e.key === 'Escape') { e.preventDefault(); done(false); } };
        o.onclick = e => { if (e.target === o || e.target.closest('.dlg-no')) done(false); else if (e.target.closest('.dlg-ok')) done(true); };
        document.addEventListener('keydown', key, true); document.body.append(o); o.querySelector('.dlg-no').focus();
      });
    },
    toast(m) {
      let t = document.getElementById('toast');
      if (!t) { t = document.createElement('div'); t.id = 'toast'; t.className = 'toast'; document.body.append(t); }
      t.textContent = m; t.classList.add('on'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('on'), 1800);
    },
    /* fetch the saved settings from the server (applies theme), resolves with the settings */
    async loadUI() {
      try { ui = clean(await get('api/settings/ui')); localStorage.setItem(KEY, JSON.stringify(ui)); theme(); } catch { /* keep the cached copy */ }
      return ui;
    },
    /* applies at once, then saves to the server in order; resolves true only when the server took it */
    saveUI(patch) {
      ui = clean({...ui, ...patch});
      localStorage.setItem(KEY, JSON.stringify(ui)); theme();
      const body = ui;
      const job = saving.then(async () => {
        try { const r = await post('api/settings/ui', body); if (r.ok) return true; D.toast(r.message || 'Could not save'); }
        catch { D.toast('Could not reach the server - not saved'); }
        return false;
      });
      saving = job;
      return job;
    },
    applyTheme: theme
  };
  /* run fn now and then every ms (x3 when refresh is "slow", read each time); skipped while the tab is hidden,
     runs again when it comes back; never overlaps itself. fn handles its own errors (a throw is swallowed).
     With a section id, it also pauses while that section is more than a screen away, and refreshes the moment it comes near. */
  const secVis = new Map(), secRuns = new Map();
  let io = null;
  const watch = () => {
    if (io || !window.IntersectionObserver) return;
    io = new IntersectionObserver(es => es.forEach(e => {
      const id = e.target.dataset.sec; secVis.set(id, e.isIntersecting);
      if (e.isIntersecting) (secRuns.get(id) || []).forEach(f => f());
    }), {rootMargin: '100% 0px 100% 0px'});
    document.querySelectorAll('.pg').forEach(s => io.observe(s));
  };
  D.poll = (fn, ms, sec) => {
    let busy = false, ran = false;
    const el = sec && document.getElementById('sec-' + sec);
    const run = async () => {
      if (busy || document.hidden || (el && ran && secVis.get(sec) === false)) return;
      busy = true; ran = true; try { await fn(); } catch (e) { /* widget shows its own state */ } busy = false;
    };
    run();
    if (el) { watch(); if (!secRuns.has(sec)) secRuns.set(sec, []); secRuns.get(sec).push(run); }
    const loop = () => setTimeout(() => { run(); loop(); }, ms * (ui.refresh === 'slow' ? 3 : 1));
    loop();
    document.addEventListener('visibilitychange', run);
  };

  /* ---- one continuous page: eased scrolling between sections ---- */
  const REDUCED = matchMedia('(prefers-reduced-motion:reduce)');
  const topGap = () => isPhone() ? (document.getElementById('nav') ? document.getElementById('nav').offsetHeight : 54) : 0;
  let anim = null;
  const stopAnim = () => { if (anim) { cancelAnimationFrame(anim.raf); anim = null; } };
  /* slide the page so el sits at the top (below the phone's top bar); resolves when it has arrived */
  D.scrollTo = (el, o = {}) => new Promise(res => {
    stopAnim();
    const y0 = scrollY, y1 = Math.max(0, Math.min(el.getBoundingClientRect().top + y0 - topGap() - (o.pad || 0), document.documentElement.scrollHeight - innerHeight));
    const dist = Math.abs(y1 - y0);
    if (o.instant || REDUCED.matches || dist < 2) { scrollTo(0, y1); return res(); }
    const dur = Math.min(900, 360 + dist * 0.2), t0 = performance.now();
    const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    const step = now => {
      const t = Math.min(1, (now - t0) / dur);
      scrollTo(0, y0 + (y1 - y0) * ease(t));
      if (t < 1) anim.raf = requestAnimationFrame(step); else { anim = null; res(); }
    };
    anim = {raf: requestAnimationFrame(step)};
  });
  for (const ev of ['wheel', 'touchstart', 'keydown', 'mousedown']) addEventListener(ev, e => { if (anim && !(ev === 'keydown' && e.key === 'Shift')) stopAnim(); }, {passive: true});
  /* go to a section by id (home, monitoring...); from another page this opens the home page at that section */
  D.go = (id, o = {}) => {
    const el = document.getElementById('sec-' + id);
    if (!el) { location.href = './#' + id; return; }
    if (!o.noHash) history.replaceState(null, '', id === 'home' ? location.pathname : '#' + id);
    setActive(id, true);
    return D.scrollTo(el, o).then(() => setActive(id, false));
  };
  let activeSec = null, lock = null;
  const setActive = (id, locked) => {
    lock = locked ? id : null;
    if (activeSec === id) return;
    activeSec = id;
    document.querySelectorAll('#nav [data-p], #morepop [data-p]').forEach(a => { const on = a.dataset.p === id; a.classList.toggle('on', on); if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
    const mb = document.getElementById('morebtn'); if (mb) mb.classList.toggle('on', PAGES.some(p => !p[3] && p[0] === id));
  };
  const spy = () => {
    if (lock) return;
    let cur = null;
    document.querySelectorAll('.pg').forEach(s => { if (s.getBoundingClientRect().top <= innerHeight * .4 + topGap()) cur = s.dataset.sec; });
    if (cur) setActive(cur, false);
  };
  let spyT = 0;
  const spyLater = () => { if (!spyT) spyT = requestAnimationFrame(() => { spyT = 0; spy(); }); };
  document.addEventListener('click', e => {
    const a = e.target.closest('a[href^="#"]');
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    const id = a.getAttribute('href').slice(1);
    if (!document.getElementById('sec-' + id)) return;
    e.preventDefault(); D.go(id);
  });
  window.D = D;

  /* ---- installed-app helpers (iPhone home-screen app has no reload button) ---- */
  const standalone = () => navigator.standalone === true || matchMedia('(display-mode:standalone)').matches;
  D.standalone = standalone;
  D.iosSafari = () => /iPhone|iPad|iPod/.test(navigator.userAgent) && !standalone();
  D.installSteps = 'Tap the Share button in Safari, choose Add to Home Screen, then Add.';
  if (standalone()) root.dataset.app = '1';
  /* pull down from the very top to reload (only in the installed app, where there is no reload button) */
  const pull = () => {
    if (!standalone()) return;
    const bar = document.createElement('div'); bar.className = 'ptr'; bar.innerHTML = '<span></span>'; document.body.append(bar);
    let y0 = null, d = 0;
    addEventListener('touchstart', e => { y0 = scrollY <= 0 && e.touches.length === 1 && !e.target.closest('input,textarea,iframe,.drawer,.sheet,.pbox') ? e.touches[0].clientY : null; d = 0; }, {passive: true});
    addEventListener('touchmove', e => {
      if (y0 == null) return;
      d = Math.max(0, e.touches[0].clientY - y0);
      if (scrollY > 0) { y0 = null; bar.style.setProperty('--p', 0); return; }
      bar.style.setProperty('--p', Math.min(1, d / 110)); bar.classList.toggle('rdy', d > 110);
    }, {passive: true});
    addEventListener('touchend', () => { if (y0 != null && d > 110) { bar.classList.add('spin'); location.reload(); } bar.style.setProperty('--p', 0); bar.classList.remove('rdy'); y0 = null; });
  };
  pull();

  function nav() {
    const onPage = !!document.querySelector('.pg');
    const page = onPage ? 'home' : (document.body.dataset.page || '');
    const n = document.createElement('nav');
    n.id = 'nav';
    n.setAttribute('aria-label', 'Sections');
    const href = id => (onPage ? '#' : './#') + id;
    const tab = ([id, label, ic]) => `<a href="${href(id)}" data-p="${id}" class="${id === page ? 'on' : ''}"${id === page ? ' aria-current="page"' : ''}>${D.icon(ic)}<span>${label}</span></a>`;
    const rest = PAGES.filter(p => !p[3]);
    const gear = `<a href="settings" data-p="settings" class="${page === 'settings' ? 'on' : ''}"${page === 'settings' ? ' aria-current="page"' : ''}>${D.icon('gear')}<span>Settings</span></a>`;
    const adm = `<a href="admin" data-p="admin" class="${page === 'admin' ? 'on' : ''}"${page === 'admin' ? ' aria-current="page"' : ''}>${D.icon('shield')}<span>Admin</span></a>`;
    n.innerHTML = `<a class="brand" href="${href('home')}" aria-label="Homelab home"><img src="logo.svg" alt=""><b>Homelab</b></a>
      <div class="tabs">${PAGES.map(p => `<span class="${p[3] ? '' : 'xp'}" style="display:contents">${tab(p)}</span>`).join('')}<span class="xp rail-gap" style="display:contents">${adm}${gear}</span>
        <button type="button" class="morebtn ${rest.some(p => p[0] === page) ? 'on' : ''}" id="morebtn" aria-haspopup="true" aria-expanded="false">${D.icon('more')}<span>More</span></button></div>
      <div class="end"><span class="dot warn" id="navdot" title="checking"></span><span id="clk"></span></div>
      <div class="morepop" id="morepop" hidden>${rest.map(tab).join('')}${adm}${gear}</div>`;
    document.body.prepend(n);
    const mb = D.$('morebtn'), mp = D.$('morepop');
    mb.onclick = e => { e.stopPropagation(); mp.hidden = !mp.hidden; mb.setAttribute('aria-expanded', String(!mp.hidden)); };
    document.addEventListener('click', () => { mp.hidden = true; mb.setAttribute('aria-expanded', 'false'); });
    const tick = () => { D.$('clk').textContent = new Date().toLocaleString('en-GB', {weekday: 'short', hour: '2-digit', minute: '2-digit'}); };
    tick(); setInterval(tick, 15000);
    D.poll(async () => {
      const s = await get('api/summary');
      const bad = s.services && s.services.down && s.services.down.length;
      const d = D.$('navdot');
      d.className = 'dot live ' + (s.services == null ? 'warn' : bad ? 'bad' : 'ok');
      d.title = s.services == null ? 'Monitoring not reachable' : bad ? s.services.down.length + ' down: ' + s.services.down.slice(0, 5).join(', ') : 'All services up';
    }, 30000);
    const sc = document.createElement('script'); sc.src = 'palette.js'; sc.defer = true; document.head.append(sc);
    if (onPage) {
      if (window.ResizeObserver) new ResizeObserver(spyLater).observe(document.querySelector('main'));      // content arriving moves the sections
      addEventListener('scroll', spyLater, {passive: true}); addEventListener('resize', spyLater);
      const first = () => { const id = location.hash.slice(1); if (id && document.getElementById('sec-' + id)) { D.go(id, {instant: true, noHash: true}); return true; } return false; };
      const hasHash = first();
      let moved = false;
      for (const ev of ['wheel', 'touchstart', 'keydown']) addEventListener(ev, () => { moved = true; }, {once: true, passive: true});
      if (hasHash) setTimeout(() => { if (!moved) first(); }, 1600);        // the data has painted by now: land on the section again
      else spy();
      addEventListener('hashchange', first);
      matchMedia('(max-width:720px)').addEventListener('change', () => setTimeout(() => location.reload(), 120));
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', nav); else nav();
})();
