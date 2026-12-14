/* Tiny inline-SVG charts, themed through CSS variables. C.line(values, opts) -> SVG string. */
window.C = (() => {
  const nums = v => v.filter(x => x != null && isFinite(x));
  const stat = v => { const n = nums(v); return n.length ? {min: Math.min(...n), max: Math.max(...n), avg: n.reduce((a, b) => a + b, 0) / n.length, last: n[n.length - 1]} : null; };
  /* opts: w,h (viewBox), min, max (fixed axis), stroke (css colour), fill (bool), grid (bool) */
  function line(v, o = {}) {
    const w = o.w || 300, h = o.h || 64, pad = 3;
    const n = nums(v);
    if (n.length < 2) return `<svg class="ch" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><text x="8" y="${h / 2}" fill="currentColor" fill-opacity=".5" font-size="12">No data yet</text></svg>`;
    const lo = o.min ?? Math.min(...n), hi = Math.max(o.max ?? Math.max(...n), lo + 1e-9);
    const X = i => pad + i * ((w - 2 * pad) / (v.length - 1)), Y = x => h - pad - ((x - lo) / (hi - lo)) * (h - 2 * pad);
    let d = '', pen = false;
    v.forEach((x, i) => { if (x == null || !isFinite(x)) { pen = false; return; } d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(x).toFixed(1); pen = true; });
    const stroke = o.stroke || 'var(--acc)';
    const area = o.fill === false ? '' : `<path d="${d} L${X(v.length - 1).toFixed(1)},${h} L${X(0).toFixed(1)},${h}Z" fill="${stroke}" opacity=".13"/>`;
    const grid = o.grid ? [.25, .5, .75].map(f => `<line x1="0" x2="${w}" y1="${(h * f).toFixed(1)}" y2="${(h * f).toFixed(1)}" stroke="currentColor" stroke-opacity=".08"/>`).join('') : '';
    return `<svg class="ch" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="${o.label || 'chart'}">${grid}${area}<path d="${d}" fill="none" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>`;
  }
  return {line, stat};
})();
