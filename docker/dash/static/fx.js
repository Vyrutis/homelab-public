/* Motion and sound for the dash: a swoosh + sweep when you switch sections, a tab pill that glides, cards that rise in as they arrive.
   Everything is optional polish: if this file fails, the page still works. Sound is on by default; the speaker in the bar mutes it. */
(() => {
  const D = window.D; if (!D) return;
  const REDUCED = matchMedia('(prefers-reduced-motion:reduce)').matches;
  const SKEY = 'dash.sound';
  const soundOn = () => localStorage.getItem(SKEY) !== '0';
  const SECS = () => [...document.querySelectorAll('.pg')].map(s => s.dataset.sec);

  /* ---- sound: all synthesized (no files), quiet by design ---- */
  const AC = window.AudioContext || window.webkitAudioContext;
  let ctx = null, noise = null;
  const ensure = () => {
    if (!AC) return false;
    if (!ctx) {
      ctx = new AC();
      noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
      const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    if (ctx.state === 'suspended') ctx.resume();
    return true;
  };
  for (const ev of ['pointerdown', 'keydown', 'touchstart', 'touchend', 'click']) addEventListener(ev, () => ensure(), {passive: true, once: false});
  const env = (g, t, peak, a, r) => { g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + r); };
  const FX = {
    /* filtered-noise sweep: rising for "down the page", falling for "up" */
    swoosh(dir = 1, vol = 1, dur = .34) {
      if (!soundOn() || !ensure()) return;
      const t = ctx.currentTime, src = ctx.createBufferSource(), bp = ctx.createBiquadFilter(), g = ctx.createGain();
      src.buffer = noise; src.loop = true;
      bp.type = 'bandpass'; bp.Q.value = 0.9;
      bp.frequency.setValueAtTime(dir > 0 ? 500 : 3400, t); bp.frequency.exponentialRampToValueAtTime(dir > 0 ? 3400 : 500, t + dur);
      env(g, t, .11 * vol, dur * .35, dur * .65);
      src.connect(bp); bp.connect(g); g.connect(ctx.destination); src.start(t); src.stop(t + dur + .05);
    },
    tick() {
      if (!soundOn() || !ensure()) return;
      const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain();
      o.type = 'sine'; o.frequency.setValueAtTime(1180, t); o.frequency.exponentialRampToValueAtTime(760, t + .05);
      env(g, t, .05, .004, .06); o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + .09);
    },
    pop(up = true) {
      if (!soundOn() || !ensure()) return;
      const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain();
      o.type = 'triangle'; o.frequency.setValueAtTime(up ? 440 : 660, t); o.frequency.exponentialRampToValueAtTime(up ? 700 : 400, t + .1);
      env(g, t, .06, .006, .12); o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + .16);
    }
  };
  window.FX = FX;

  /* ---- sweep: a soft band of accent colour travels down (or up) the screen with the swoosh ---- */
  const sweep = document.createElement('div'); sweep.className = 'fxsweep'; sweep.setAttribute('aria-hidden', 'true'); document.body.append(sweep);
  const doSweep = dir => {
    if (REDUCED || !sweep.animate) return;
    sweep.getAnimations().forEach(a => a.cancel());
    const a = dir > 0 ? ['-110%', '110%'] : ['110%', '-110%'];
    sweep.animate([{transform: `translateY(${a[0]})`, opacity: 0}, {opacity: 1, offset: .35}, {transform: `translateY(${a[1]})`, opacity: 0}], {duration: 620, easing: 'cubic-bezier(.4,0,.2,1)'});
  };

  /* ---- cards rise in: once as they first scroll into view, and again for the section you jump to ---- */
  const rise = (el, i = 0) => {
    if (REDUCED || !el.animate) return;
    el.animate([{opacity: 0, transform: 'translateY(18px) scale(.985)'}, {opacity: 1, transform: 'none'}], {duration: 560, delay: Math.min(i, 8) * 55, easing: 'cubic-bezier(.2,.9,.3,1.12)', fill: 'backwards'});
  };
  let jumping = false;
  const seen = new WeakSet();
  const io = window.IntersectionObserver ? new IntersectionObserver(es => {
    let i = 0;
    for (const e of es) if (e.isIntersecting) { io.unobserve(e.target); if (!seen.has(e.target)) { seen.add(e.target); if (!jumping) rise(e.target, i++); } }
  }, {threshold: .08}) : null;
  const tag = () => { if (io) document.querySelectorAll('.pg .card, .pg .hero, .pg .tiles6>*, .pg .dhero, .pg .act').forEach(c => { if (!c.dataset.fx) { c.dataset.fx = '1'; io.observe(c); } }); };
  tag();
  new MutationObserver(() => tag()).observe(document.querySelector('main'), {childList: true, subtree: true});

  const arrive = id => {
    const sec = document.getElementById('sec-' + id); if (!sec) return;
    const h = sec.querySelector('h1');
    if (h && h.animate && !REDUCED) h.animate([{transform: 'translateX(-22px)', opacity: 0, letterSpacing: '.06em'}, {transform: 'none', opacity: 1, letterSpacing: getComputedStyle(h).letterSpacing}], {duration: 520, easing: 'cubic-bezier(.2,.9,.3,1)'});
    const vis = [...sec.querySelectorAll('.card, .hero, .tiles6>*, .dhero, .act')].filter(c => { const r = c.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && c.offsetParent; });
    vis.forEach((c, i) => rise(c, i));
  };

  /* ---- section switching: wrap D.go ---- */
  let cur = 'home';
  const origGo = D.go;
  D.go = (id, o = {}) => {
    const order = SECS(), a = order.indexOf(cur), b = order.indexOf(id);
    if (document.getElementById('sec-' + id) && !o.instant && id !== cur) {
      const dir = b >= a ? 1 : -1;
      FX.swoosh(dir, Math.min(1, .55 + Math.abs(b - a) * .15));
      doSweep(dir);
      jumping = true;
    }
    cur = id;
    const p = origGo(id, o);
    const done = () => { jumping = false; if (!o.instant) arrive(id); };
    if (p && p.then) p.then(done); else setTimeout(done, 950);
    return p;
  };

  /* small sounds on the things you tap */
  document.addEventListener('click', e => {
    const t = e.target;
    if (t.closest('.dlg-ok')) return FX.pop(true);
    if (t.closest('.dlg-no')) return FX.pop(false);
    if (t.closest('.achips button')) { FX.swoosh(1, .45, .24); const g = document.getElementById(t.closest('.achips button').dataset.g); if (g && g.animate) setTimeout(() => g.animate([{background: 'var(--acc-soft)'}, {background: 'transparent'}], {duration: 1100, easing: 'ease-out'}), 380); return; }
    if (t.closest('.seg button, .tabs2 button, .dname, .sw, .act, #qa button, .sp')) FX.tick();
  }, true);

  /* the rail is built after this file loads, so wait for it */
  const whenNav = fn => { const t = () => document.querySelector('#nav .tabs') && document.querySelector('#nav .end'); if (t()) return fn(); const mo = new MutationObserver(() => { if (t()) { mo.disconnect(); fn(); } }); mo.observe(document.body, {childList: true, subtree: true}); };
  whenNav(() => {
  /* ---- tab pill that glides between the sections ---- */
  const tabs = document.querySelector('#nav .tabs');
  if (tabs) {
    const pill = document.createElement('i'); pill.id = 'fxpill'; pill.setAttribute('aria-hidden', 'true'); tabs.prepend(pill);
    let first = true;
    const place = () => {
      let el = [...tabs.querySelectorAll('a.on, .morebtn.on')].find(x => x.offsetParent);
      if (!el) { pill.style.opacity = 0; return; }
      const r = el.getBoundingClientRect(), p = tabs.getBoundingClientRect();
      if (first) { pill.style.transition = 'none'; }
      pill.style.opacity = 1;
      pill.style.width = r.width + 'px'; pill.style.height = r.height + 'px';
      pill.style.transform = `translate(${r.left - p.left}px,${r.top - p.top}px)`;
      if (first) { first = false; requestAnimationFrame(() => { pill.style.transition = ''; }); }
    };
    new MutationObserver(place).observe(tabs, {attributes: true, attributeFilter: ['class'], subtree: true});
    addEventListener('resize', place); document.fonts && document.fonts.ready.then(place);
    place(); setTimeout(place, 400);
  }

  /* ---- sound switch in the bar ---- */
  const end = document.querySelector('#nav .end');
  if (end) {
    const b = document.createElement('button'); b.type = 'button'; b.id = 'fxsnd'; b.className = 'sndbtn';
    const paint = () => { const on = soundOn(); b.setAttribute('aria-pressed', String(on)); b.title = on ? 'Sounds on (tap to mute)' : 'Sounds off'; b.innerHTML = D.icon(on ? 'volume' : 'mute'); };
    b.onclick = () => { localStorage.setItem(SKEY, soundOn() ? '0' : '1'); paint(); if (soundOn()) { ensure(); FX.swoosh(1, .8); } };
    D.ICONS.volume = '<path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>';
    D.ICONS.mute = '<path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/>';
    paint(); end.prepend(b);
  }
  });

  /* ---- the side column of the home page follows you down while it fits on screen (no empty column beside a long main one) ---- */
  const stick = () => { const a = document.querySelector('.haside'); if (a) a.classList.toggle('fx-stick', !D.isPhone() && a.offsetHeight < innerHeight - 40); };
  addEventListener('resize', stick); setInterval(stick, 2500); setTimeout(stick, 800);

  /* page enter: the first screen eases in */
  if (!REDUCED && document.body.animate) document.querySelector('main').animate([{opacity: 0}, {opacity: 1}], {duration: 420, easing: 'ease-out'});
})();
