/* Network section of the one page (own scope: nothing leaks into the other sections) */
(() => {
const {$, esc} = D;
let showOff = false;
const none = t => `<p class="empty">${t}</p>`;
async function load(){
  let d; try { d = await D.get('api/network'); } catch { $('phb').innerHTML = none('The dash backend did not answer.'); return; }
  const p = d.pihole;
  $('phb').innerHTML = p ? `<div class="kv"><span class="big">${p.blocked.toLocaleString('en-GB')}</span><small>blocked today</small></div><div class="bar"><i style="width:${Math.min(100, p.pct)}%"></i></div>
    <div class="mini"><span><b>${p.pct.toFixed(1)}%</b> of ${p.total.toLocaleString('en-GB')} queries</span></div><div class="mini"><span>block list <b>${(p.domains || 0).toLocaleString('en-GB')}</b></span><span>clients <b>${p.clients ?? '-'}</b></span></div>`
    : none('Pi-hole stats are not connected.');
  const s = d.speed;
  const sb = v => Math.min(100, v / 10);                                           // bars are scaled to the 1 Gbit/s line
  $('spb').innerHTML = s && s.down ? `<div class="kv"><span class="big">${Math.round(s.down)}</span><small>Mbit/s down</small></div><div class="spd"><div><span>down</span><div class="bar"><i style="width:${sb(s.down)}%"></i></div><b>${Math.round(s.down)}</b></div><div><span>up</span><div class="bar"><i style="width:${sb(s.up)}%"></i></div><b>${Math.round(s.up)}</b></div></div><div class="mini"><span>ping <b>${s.ping.toFixed(0)}</b> ms</span></div>
    <p class="note">${esc(s.server || '')}, ${s.at ? D.ago(new Date(s.at).getTime() / 1000) : ''}</p>` : none('No speed test yet.');
  const t = d.tailscale;
  $('tsb').innerHTML = !t ? none('No Tailscale status yet (host job has not run).') : t.error ? none('Tailscale: ' + esc(t.error)) :
    `<div class="kv"><span class="pillr ${t.state === 'Running' ? 'ok' : 'bad'}"><span class="dot ${t.state === 'Running' ? 'ok' : 'bad'}"></span>${esc(t.state)}</span><small>${esc(t.me || '')} ${esc(t.ip || '')}</small></div>` +
    t.peers.filter(x => x.online).map(x => `<div class="peer"><span class="dot ok" style="margin:0"></span>${esc(x.name)}<small>${esc(x.os || '')}</small></div>`).join('') +
    (t.peers.some(x => !x.online) ? `<button type="button" class="offbtn" id="offtog">${showOff ? 'Hide' : 'Show'} ${t.peers.filter(x => !x.online).length} offline</button>` + (showOff ? t.peers.filter(x => !x.online).map(x => `<div class="peer"><span class="dot" style="margin:0"></span>${esc(x.name)}<small>${esc(x.os || '')}</small></div>`).join('') : '') : '');
  if ($('offtog')) $('offtog').onclick = () => { showOff = !showOff; window.FX && FX.tick(); load(); };
}
async function traffic(){
  let d; try { d = await D.get('api/history?h=24'); } catch { return; }
  for (const k of ['rx', 'tx']) { const s = C.stat(d[k] || []); $(k).innerHTML = C.line(d[k] || [], {min: 0, h: 80, grid: 1, label: k}); $(k + 'n').textContent = s ? 'now ' + D.rate(s.last) + ' - peak ' + D.rate(s.max) : ''; }
}
D.poll(load, 30000, 'network'); D.poll(traffic, 60000, 'network');
})();
