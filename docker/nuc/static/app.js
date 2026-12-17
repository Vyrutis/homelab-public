'use strict';
const $ = s => document.querySelector(s);
let D = null, dirty = false;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function msg(t, bad) { const m = $('#msg'); m.textContent = t; m.style.display = 'block'; m.className = bad ? 'bad' : 'ok'; clearTimeout(msg.t); msg.t = setTimeout(() => m.style.display = 'none', 5000); }
async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-NUC': '1' }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.status);
  return r.json();
}
const ago = s => s == null ? 'never' : s < 90 ? Math.round(s) + ' s ago' : s < 5400 ? Math.round(s / 60) + ' min ago' : (s / 3600).toFixed(1) + ' h ago';
const dur = s => s == null ? '-' : s > 86400 ? (s / 86400).toFixed(1) + ' d' : (s / 3600).toFixed(1) + ' h';
function cls(v, a, b) { return v == null ? '' : v >= b ? 'bad' : v >= a ? 'warn' : 'ok'; }
function tile(l, v, c) { return `<div class="tile"><small>${l}</small><b class="${c || ''}">${v}</b></div>`; }

function seg(id, opts, cur, onpick) {
  const el = $(id); el.innerHTML = opts.map(o => `<button data-v="${o[0]}" class="${String(cur) === String(o[0]) ? 'on' : ''}">${o[1]}</button>`).join('');
  el.onclick = e => { const b = e.target.closest('button'); if (b) onpick(b.dataset.v); };
}
// two-step button: first click arms, second within 4 s confirms
function twostep(btn, label, fn) {
  btn.onclick = () => {
    if (btn.classList.contains('arm')) { btn.classList.remove('arm'); btn.textContent = btn.dataset.l; return fn(); }
    btn.dataset.l = btn.dataset.l || btn.textContent; btn.classList.add('arm'); btn.textContent = label;
    setTimeout(() => { btn.classList.remove('arm'); btn.textContent = btn.dataset.l; }, 4000);
  };
}
async function saveCfg(c) { try { D.config = await post('/api/config', c); msg('Saved'); render(true); } catch (e) { msg('Not saved: ' + e.message, true); } }
async function cmd(c, app) { try { await post('/api/cmd', { cmd: c, app }); msg('Sent, the daemon picks it up within 15 s'); setTimeout(load, 4000); } catch (e) { msg('Failed: ' + e.message, true); } }

function render(force) {
  const o = D, c = o.config, g = c.guard, w = c.watchdog, idle = o.idle || {};
  $('#clock').textContent = new Date(o.time * 1000).toLocaleTimeString();
  const lvl = o.guard.level;
  $('#ov').innerHTML = tile('CPU temp', o.temp == null ? '-' : o.temp.toFixed(0) + ' C', cls(o.temp, 80, 90)) + tile('Load', o.load.join(' / ')) +
    tile('CPU pressure', o.cpu_psi == null ? '-' : o.cpu_psi + '%', cls(o.cpu_psi, 40, 70)) + tile('IO pressure', o.io_psi == null ? '-' : o.io_psi + '%', cls(o.io_psi, 20, 40)) +
    tile('RAM free', o.mem.available == null ? '-' : (o.mem.available / 1024).toFixed(1) + ' GB', o.mem.available < 1024 ? 'bad' : o.mem.available < 2048 ? 'warn' : 'ok') +
    tile('Load guard', lvl ? 'Level ' + lvl : 'calm', lvl ? 'warn' : 'ok') + tile('Held by guard', o.guard.held.length) + tile('Uptime', dur(o.uptime)) +
    tile('Disk /', o.disk_root ? o.disk_root.pct + '%' : '-', cls(o.disk_root && o.disk_root.pct, 80, 90)) + tile('Disk /data', o.disk_data ? o.disk_data.pct + '%' : '-', cls(o.disk_data && o.disk_data.pct, 80, 90)) +
    tile('Failing checks', o.watchdog.failing.length, o.watchdog.failing.length ? 'bad' : 'ok');
  if (dirty && !force) return;
  seg('#mode', [['off', 'Off'], ['observe', 'Observe'], ['live', 'Live']], c.idle.mode, v => { const n = JSON.parse(JSON.stringify(c)); n.idle.mode = v; saveCfg(n); });
  const now = o.time, st = (idle.apps || {});
  $('#apps').innerHTML = Object.entries(o.apps).map(([k, a]) => {
    const s = st[k] || {}, ac = c.idle.apps[k] || {}, state = s.state || 'unknown';
    const extra = s.would_sleep ? ' <small class="warn">(would sleep)</small>' : '';
    return `<tr data-k="${esc(k)}"><td>${esc(a.title)}</td><td class="${state === 'awake' ? 'ok' : state === 'asleep' ? 'warn' : ''}">${esc(state)}${extra}</td>
      <td>${ago(s.last_used ? now - s.last_used : null)}</td>
      <td><input type="number" min="5" max="720" class="im" value="${ac.idle_min || a.default_idle_min}"></td>
      <td><button class="en ${ac.enabled ? 'on' : ''}">${ac.enabled ? 'On' : 'Off'}</button></td>
      <td><button class="wk">Wake now</button> <button class="sl danger">Sleep now</button></td></tr>`;
  }).join('') || '<tr><td colspan=6>No apps in the registry</td></tr>';
  document.querySelectorAll('#apps tr').forEach(tr => {
    const k = tr.dataset.k;
    const upd = patch => { const n = JSON.parse(JSON.stringify(c)); n.idle.apps[k] = Object.assign({ enabled: false, idle_min: o.apps[k].default_idle_min }, n.idle.apps[k], patch); saveCfg(n); };
    tr.querySelector('.en').onclick = () => upd({ enabled: !(c.idle.apps[k] || {}).enabled });
    const im = tr.querySelector('.im'); im.oninput = () => dirty = true; im.onchange = () => { dirty = false; upd({ idle_min: +im.value }); };
    tr.querySelector('.wk').onclick = () => cmd('wake', k);
    const sl = tr.querySelector('.sl'); sl.dataset.l = 'Sleep now'; twostep(sl, 'Really sleep?', () => cmd('sleep', k));
    if (c.idle.mode !== 'live') sl.disabled = true, sl.title = 'Only in live mode';
  });
  seg('#g_en', [[1, 'On'], [0, 'Off']], g.enabled ? 1 : 0, v => { const n = JSON.parse(JSON.stringify(c)); n.guard.enabled = v === '1'; saveCfg(n); });
  const T = [['temp', 'CPU temp (C)', 3], ['cpu', 'CPU pressure (%)', 2], ['mem', 'RAM available (MB, falling)', 3], ['io', 'IO pressure (%)', 2]];
  $('#thr').innerHTML = T.map(([k, l, n]) => `<div class="row"><div>${l}</div><div class="thr">${g[k].map((v, i) => `<span>L${i + 1}</span><input type="number" data-k="${k}" data-i="${i}" value="${v}">`).join('')}</div></div>`).join('') +
    `<div class="row"><div>Throttle to (CPUs)</div><div><input type="number" step="0.1" id="g_thr" value="${g.throttle_cpus}"></div></div>`;
  document.querySelectorAll('#thr input').forEach(i => i.oninput = () => dirty = true);
  $('#g_save').onclick = () => {
    const n = JSON.parse(JSON.stringify(c));
    document.querySelectorAll('#thr input[data-k]').forEach(i => n.guard[i.dataset.k][+i.dataset.i] = +i.value);
    n.guard.throttle_cpus = +$('#g_thr').value; dirty = false; saveCfg(n);
  };
  seg('#w_maint', [[1, 'On'], [0, 'Off']], w.maintenance ? 1 : 0, v => { const n = JSON.parse(JSON.stringify(c)); n.watchdog.maintenance = v === '1'; saveCfg(n); });
  const W = [['network', 'Network checks'], ['network_reboot', 'Reboot if the network stays down'], ['dns', 'Pi-hole / DNS repair'], ['tailscale', 'Tailscale repair'], ['containers', 'Container restarts'], ['disk', 'Disk alerts and cleanup'], ['backup', 'Backup freshness'], ['units', 'Failed service alerts']];
  $('#wd').innerHTML = W.map(([k, l]) => `<div class="row"><div>${l}</div><button data-k="${k}" class="${w[k] ? 'on' : ''}">${w[k] ? 'On' : 'Off'}</button></div>`).join('');
  document.querySelectorAll('#wd button').forEach(b => b.onclick = () => { const n = JSON.parse(JSON.stringify(c)); n.watchdog[b.dataset.k] = !w[b.dataset.k]; saveCfg(n); });
}
async function events() {
  try { const e = await (await fetch('/api/events')).json(); $('#ev').innerHTML = e.map(x => `<div class="${x.level === 'error' ? 'bad' : x.level === 'warn' ? 'warn' : ''}">${new Date(x.t * 1000).toLocaleString()} [${esc(x.src)}] ${esc(x.msg)}</div>`).join('') || '<div>No events yet</div>'; } catch { }
}
async function load() { try { D = await (await fetch('/api/overview')).json(); render(false); events(); } catch (e) { msg('Cannot reach the NUC page: ' + e.message, true); } }
$('#t_notify').onclick = () => cmd('test_notify');
twostep($('#t_wake'), 'Really wake all?', () => cmd('wake_all'));
load(); setInterval(load, 10000);
