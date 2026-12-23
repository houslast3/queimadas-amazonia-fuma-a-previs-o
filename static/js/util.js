export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
const nf = [0, 1, 2, 3].map(d => new Intl.NumberFormat('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: 0 }));
export const num = (v, d = 0) => v == null || !isFinite(v) ? 'sem dado' : nf[d].format(v);
export const pct = (v, d = 0) => num(v * 100, d) + '%';
export const plural = (n, s, p) => `${num(n)} ${n === 1 ? s : p}`;
const dtf = (o) => new Intl.DateTimeFormat('pt-BR', o);
const F = { hm: dtf({ hour: '2-digit', minute: '2-digit' }), dm: dtf({ day: 'numeric', month: 'short' }), wd: dtf({ weekday: 'short' }), full: dtf({ weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }), dmy: dtf({ day: 'numeric', month: 'short', year: 'numeric' }), dayUTC: dtf({ weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC' }), dsUTC: dtf({ day: 'numeric', month: 'short', timeZone: 'UTC' }) };
export const fmt = (t, k) => F[k].format(new Date(t * 1000)).replace(/\./g, '');
export function ago(t, now = Date.now() / 1000) {
  const s = now - t;
  if (s < 90) return 'agora há pouco';
  if (s < 5400) return `há ${Math.round(s / 60)} min`;
  if (s < 129600) return `há ${Math.round(s / 3600)} h`;
  if (s < 86400 * 60) return `há ${Math.round(s / 86400)} dias`;
  return fmt(t, 'dmy');
}
const DIR = ['norte', 'nordeste', 'leste', 'sudeste', 'sul', 'sudoeste', 'oeste', 'noroeste'];
export const dir = d => DIR[Math.round(((d % 360) + 360) % 360 / 45) % 8];
export async function api(p, opt) {
  const r = await fetch(p, opt);
  if (!r.ok) { let m = `Erro ${r.status}`; let k; try { const j = await r.json(); m = j.erro || m; k = j.erro === 'carregando'; } catch { /* corpo sem JSON */ } const e = new Error(m); e.loading = k; throw e; }
  return r.json();
}
const TA = { f4: Float32Array, i4: Int32Array, i2: Int16Array, u2: Uint16Array, u1: Uint8Array };
export async function bin(p) {
  const r = await fetch(p);
  if (!r.ok) { const e = new Error('carregando'); e.loading = r.status === 503; throw e; }
  const b = await r.arrayBuffer(), n = new DataView(b).getUint32(0, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n)));
  for (const [k, m] of Object.entries(h.arrays)) { h[k] = new TA[m.t](b, 4 + n + m.o, m.n); h[k].shape = m.shape; }
  delete h.arrays; return h;
}
export const mx = lon => (lon + 180) / 360;
export const my = lat => .5 - Math.log(Math.tan(Math.PI / 4 + clamp(lat, -85, 85) * Math.PI / 360)) / (2 * Math.PI);
export const km = (a, b, c, d) => { const p = Math.PI / 180, q = Math.sin((c - a) * p / 2) ** 2 + Math.cos(a * p) * Math.cos(c * p) * Math.sin((d - b) * p / 2) ** 2; return 12742 * Math.asin(Math.sqrt(q)); };

/* ---------- gráficos pequenos em SVG ---------- */
export function lineChart(series, { w = 340, h = 84, min, max, now, labels, fmtv = v => num(v, 1), bands, color = 'var(--ink)', bars, unit = '' } = {}) {
  const v = series.filter(x => x != null); if (!v.length) return '<p class="muted">Sem dados para este ponto.</p>';
  const lo = min ?? Math.min(...v), hi = max ?? Math.max(...v, lo + 1), P = 4, B = labels ? 16 : 2, n = series.length;
  const X = i => P + i / (n - 1) * (w - 2 * P), Y = y => P + (1 - (y - lo) / (hi - lo || 1)) * (h - P - B);
  let d = '', pen = false; series.forEach((y, i) => { if (y == null) { pen = false; return; } d += `${pen ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(y).toFixed(1)}`; pen = true; });
  const bs = bars ? (() => { const m = Math.max(...bars, 1); return bars.map((b, i) => b > 0 ? `<rect x="${(X(i) - (w / n) * .36).toFixed(1)}" y="${P}" width="${(w / n * .72).toFixed(1)}" height="${(b / m * (h - P - B) * .8).toFixed(1)}" fill="var(--rain)"/>` : '').join(''); })() : '';
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Gráfico: mínimo ${fmtv(Math.min(...v))}, máximo ${fmtv(Math.max(...v))} ${unit}">
  ${(bands || []).map(b => `<line x1="${P}" x2="${w - P}" y1="${Y(b.v)}" y2="${Y(b.v)}" class="gridline"/><text x="${b.l ? P : w - P}" y="${Y(b.v) - 3}" class="gt" text-anchor="${b.l ? 'start' : 'end'}">${esc(b.t)}</text>`).join('')}
  ${bs}${now != null ? `<rect x="${X(now)}" y="0" width="${w - P - X(now)}" height="${h - B}" fill="var(--future)"/><line x1="${X(now)}" x2="${X(now)}" y1="0" y2="${h - B}" class="nowline"/>` : ''}
  <path d="${d}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linejoin="round"/>
  ${(labels || []).map(([i, t, a]) => `<text x="${X(i)}" y="${h - 3}" class="gt" text-anchor="${a || 'middle'}">${esc(t)}</text>`).join('')}</svg>`;
}
export function rose(r, s = 44) {
  const m = Math.max(...r, .01), c = s / 2; let o = '';
  r.forEach((v, i) => { const a = (i * 45 - 90) * Math.PI / 180, l = c * .96 * Math.sqrt(v / m), g = .3; o += `<path d="M${c} ${c}L${(c + l * Math.cos(a - g)).toFixed(1)} ${(c + l * Math.sin(a - g)).toFixed(1)}L${(c + l * Math.cos(a + g)).toFixed(1)} ${(c + l * Math.sin(a + g)).toFixed(1)}Z"/>`; });
  return `<svg class="rose" viewBox="0 0 ${s} ${s}" aria-hidden="true"><circle cx="${c}" cy="${c}" r="${c - .5}"/>${o}</svg>`;
}
const I = {
  fogo: '<path d="M12 3c.6 3.2 4.8 5 4.8 10a4.8 4.8 0 0 1-9.6 0c0-1.9.9-3.1 1.8-4.1.2 1.3.8 2.1 1.6 2.500C10.3 8.5 10.5 5.5 12 3Z"/>',
  fumaca: '<path d="M3 9h11a3 3 0 1 0-2.8-4M3 13h15.500a2.750 2.750 0 1 1-2.6 3.600M3 17h7.500a2.2 2.2 0 1 1-2 3"/>',
  previsao: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M8 3v4M16 3v4M9 15l2 2 4-4"/>',
  animais: '<ellipse cx="7" cy="10" rx="1.7" ry="2.3"/><ellipse cx="17" cy="10" rx="1.7" ry="2.3"/><ellipse cx="10" cy="6" rx="1.6" ry="2.3"/><ellipse cx="14" cy="6" rx="1.6" ry="2.3"/><path d="M12 11.500c2.6 0 5 3 5 5.3 0 1.7-1.4 2.4-2.7 2.2-.9-.1-1.5-.4-2.3-.4s-1.4.3-2.3.4C8.4 19.2 7 18.5 7 16.800c0-2.3 2.4-5.3 5-5.300Z"/>',
  clima: '<path d="M12 3.500s6 6.4 6 10.700a6 6 0 0 1-12 0C6 9.9 12 3.5 12 3.500Z"/><path d="M9 14.500a3 3 0 0 0 3 3"/>',
  camadas: '<path d="m12 4 8.5 4.500L12 13 3.5 8.5 12 4Z"/><path d="m4 12.5 8 4.2 8-4.200M4 16.300l8 4.2 8-4.2"/>',
  play: '<path d="M8 5.500v13l10.5-6.500L8 5.500Z" fill="currentColor"/>', pause: '<path d="M8 5.500v13M16 5.500v13" stroke-width="3"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>', busca: '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>', mais: '<path d="M12 5v14M5 12h14"/>', menos: '<path d="M5 12h14"/>',
  casa: '<circle cx="12" cy="12" r="7"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>', seta: '<path d="M12 20V5M6 11l6-6 6 6"/>', volta: '<path d="M15 5l-7 7 7 7"/>', ext: '<path d="M8 6h10v10M18 6 6 18"/>',
};
export const icon = (n, c = '') => `<svg class="i ${c}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[n]}</svg>`;
