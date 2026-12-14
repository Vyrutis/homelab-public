/* Storage section of the one page (own scope: nothing leaks into the other sections) */
(() => {
const {$, esc} = D;
const pctCls = p => p > 90 ? 'bad' : p > 75 ? 'warn' : '';
async function load(){
  let d; try { d = await D.get('api/storage'); } catch { $('bkb').innerHTML = '<p class="empty">The dash backend did not answer.</p>'; return; }
  $('fs').innerHTML = d.fs.length ? d.fs.map(f => { const used = f.size - f.free, p = 100 * used / f.size;
    return `<div class="meterrow"><span class="nm" title="${esc(f.dev || '')}">${esc(f.mount)}</span><div class="bar ${pctCls(p)}"><i style="width:${p.toFixed(1)}%"></i></div><span class="v">${D.fmtB(f.free)} free</span></div>`; }).join('') : '<p class="empty">No disk data (Prometheus).</p>';
  $('sm').innerHTML = d.smart.length ? d.smart.map(s => `<div class="meterrow" style="grid-template-columns:1fr auto auto"><span class="nm">${esc(s.name)}</span><span class="v">${s.temp != null ? s.temp + ' C' : ''}${s.hours ? ' - ' + Math.round(s.hours / 24) + ' d on' : ''}</span><span class="pillr ${s.ok ? 'ok' : 'bad'}"><span class="dot ${s.ok ? 'ok' : 'bad'}"></span>${s.ok ? 'Healthy' : 'Check it'}</span></div>`).join('') : '<p class="empty">No drives reported.</p>';
  if (d.smart.length) $('sm').innerHTML += '<div class="hint2"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg><span>The USB media drive (/data) is not listed: its health is not read through the USB dock.</span></div>';
  const b = d.backup;
  if (!b || b.error) { $('bkb').innerHTML = `<p class="empty">${b && b.error ? 'Could not read the backup repository: ' + esc(b.error) : 'No status yet. The host job (dash-status) has not written its first file.'}</p>`; return; }
  const age = b.last ? (Date.now() / 1000 - b.last) : null, stale = age == null || age > 36 * 3600;
  const ok = b.result === 'success' && !stale;
  $('bkb').innerHTML = `<div class="kv"><span class="pillr ${b.running ? 'warn' : ok ? 'ok' : 'bad'}"><span class="dot ${b.running ? 'warn' : ok ? 'ok' : 'bad'}"></span>${b.running ? 'Running now' : ok ? 'Last backup OK' : stale ? 'Backup is overdue' : 'Last run failed'}</span><span class="big">${b.last ? D.ago(b.last) : '-'}</span></div>
    <div class="mini"><span>snapshots <b>${b.count}</b></span><span>repository <b>${D.fmtB(b.repo_bytes)}</b></span><span>nightly <b>03:30</b></span></div>
    <div class="snaps" title="newest on the right">${(b.recent || []).map(t => `<i title="${esc(t.replace('T', ' '))}"></i>`).join('')}</div>
    <div class="hint2 warn"><svg viewBox="0 0 24 24"><path d="M12 3 2.5 20h19z"/><path d="M12 10v4.5M12 17.5h.01"/></svg><span>The media on <b>/data</b> (one USB drive) is not in this backup. Photos, notes and settings are.</span></div>
    <p class="note">Backed up to the NUC's own backup disk, then pulled to the desktop. Status refreshes every 10 minutes${d.status_age != null ? ' (updated ' + Math.round(d.status_age / 60) + ' min ago)' : ''}.</p>`;
}
D.poll(load, 60000, 'storage');
})();
