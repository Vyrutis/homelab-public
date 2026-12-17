/* Monitoring section of the one page (own scope: nothing leaks into the other sections) */
(() => {
const {$, esc} = D;
let H = +localStorage.getItem('dash.range') || 24;
const seg = $('rng');
function mark(){ seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', +b.dataset.h === H)); }
seg.onclick = e => { const b = e.target.closest('button'); if (!b) return; H = +b.dataset.h; localStorage.setItem('dash.range', H); mark(); hist(); };
mark();
const SPEC = [['cpu', 'CPU', '%', v => D.pct(v), 0, 100, 'cpu'], ['mem', 'Memory', '%', v => D.pct(v), 0, 100, 'server'], ['rx', 'Network in', '', D.rate, 0, null, 'globe'], ['tx', 'Network out', '', D.rate, 0, null, 'globe'], ['temp', 'CPU temperature', '', v => Math.round(v) + ' C', 20, 100, 'gauge'], ['load', 'Load (5 min)', '', v => v.toFixed(2), 0, null, 'activity']];
async function hist(){
  let d; try { d = await D.get('api/history?h=' + H); } catch { $('charts').innerHTML = '<section class="card"><p class="empty">Prometheus is not answering.</p></section>'; return; }
  $('charts').innerHTML = SPEC.map(([k, name, , fmt, lo, hi, ic]) => {
    const v = d[k] || [], s = C.stat(v);
    return `<section class="card"><h2>${D.icon(ic)}${name}</h2><div class="kv"><span class="big">${s ? fmt(s.last) : '-'}</span><small>now</small></div>${C.line(v, {min: lo, max: hi, label: name, grid: 1})}
      ${s ? `<div class="mini"><span>avg <b>${fmt(s.avg)}</b></span><span>peak <b>${fmt(s.max)}</b></span><span>low <b>${fmt(s.min)}</b></span></div>` : ''}</section>`;
  }).join('');
}
const bar = (name, pct, label) => `<div class="meterrow"><span class="nm" title="${esc(name)}">${esc(name)}</span><div class="bar"><i style="width:${Math.min(100, pct)}%"></i></div><span class="v">${label}</span></div>`;
async function topc(){
  let d; try { d = await D.get('api/containers/top'); } catch { return; }
  if (!d) { $('tcpu').innerHTML = $('tmem').innerHTML = '<p class="empty">No data.</p>'; return; }
  const mc = Math.max(1, ...d.cpu.map(x => x.v)), mm = Math.max(1, ...d.mem.map(x => x.v));
  $('tcpu').innerHTML = d.cpu.map(x => bar(x.name, 100 * x.v / mc, x.v.toFixed(1) + '% core')).join('');
  $('tmem').innerHTML = d.mem.map(x => bar(x.name, 100 * x.v / mm, D.fmtB(x.v))).join('');
}
async function svc(){
  let d; try { d = await D.get('api/services'); } catch { $('hist').innerHTML = '<p class="empty">Monitoring is not reachable.</p>'; return; }
  const rows = (d || []).flatMap(c => c.monitors).filter(m => (m.beats || []).length);
  rows.sort((a, b) => (a.status === 1) - (b.status === 1) || a.display.localeCompare(b.display));
  $('hist').innerHTML = rows.map(m => `<div class="meterrow" style="grid-template-columns:minmax(110px,190px) 1fr auto"><span class="nm">${esc(m.display)}</span><div class="beats">${m.beats.map(b => `<i class="${b === 1 ? 'ok' : b === 0 ? 'bad' : ''}"></i>`).join('')}</div><span class="v">${m.uptime != null ? (m.uptime * 100).toFixed(1) + '%' : '-'}</span></div>`).join('') || '<p class="empty">No history yet.</p>';
}
{ const h = $('histh'), x = $('histx'), set = o => { x.classList.toggle('open', o); h.setAttribute('aria-expanded', String(o)); localStorage.setItem('dash.histopen', o ? '1' : '0'); if (window.FX) FX.tick(); };
  h.onclick = () => set(!x.classList.contains('open')); h.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); h.click(); } };
  set(localStorage.getItem('dash.histopen') === '1'); }
D.poll(hist, 60000, 'monitoring'); D.poll(topc, 30000, 'monitoring'); D.poll(svc, 30000, 'monitoring');
})();
