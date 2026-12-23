/* Camadas em canvas 2D: partículas de vento, animais, rotas, avistamentos, trajetórias. */
import { mx, my, clamp, fmt } from './util.js';
export const GROUPS = { baleia: ['Baleias', '#8cc8f0'], tartaruga: ['Tartarugas', '#86d19a'], tubarao: ['Tubarões', '#c5cdd4'], ave: ['Aves', '#f0d264'], mamifero: ['Mamíferos', '#e0a274'], reptil: ['Répteis', '#b7c26a'], anfibio: ['Anfíbios', '#6fc7b6'], cetaceo: ['Baleias e golfinhos', '#8cc8f0'], flora: ['Flora', '#7fae72'], outro: ['Outros', '#bdb7aa'] };
const SH = {
  baleia: 'M1.5 13.500C1.5 9.5 5.5 7 10.5 7c4 0 6.8 1.9 8.3 4.6.7-.9.9-2.1.5-3.6 1.2.3 2 1 2.4 1.9.4-.9 1.1-1.5 2.1-1.7-.1 2.3-1.3 4.3-3.3 5.5-1.7 2.3-4.9 3.8-9 3.8-1.2 0-2.3-.1-3.3-.4l-1.6 1.8-.6-2.500C3.5 15.7 1.5 14.9 1.5 13.500Z',
  tartaruga: 'M12 6.500c3 0 5.3 2.5 5.3 5.600S15 17.8 12 17.800s-5.3-2.6-5.3-5.700S9 6.5 12 6.500ZM12 2.200c1.2 0 1.9.9 1.9 2s-.8 1.7-1.9 1.7-1.9-.6-1.9-1.7.7-2 1.9-2ZM16 7.200c1.8-1.8 4-2.4 6-1.5-.6 2.1-2.2 3.4-4.5 3.700ZM8 7.200C6.2 5.4 4 4.8 2 5.700c.6 2.1 2.2 3.4 4.5 3.700ZM16.3 16c1.6.4 2.7 1.5 3.2 3.2-1.9.1-3.3-.6-4.3-2ZM7.7 16c-1.6.4-2.7 1.5-3.2 3.2 1.9.1 3.3-.6 4.3-2Z',
  tubarao: 'M.8 13c2.6-2.3 5.7-3.5 9-3.600L13.6 5c.6 1.7.6 3.2.2 4.6 2.5.3 4.5.9 6 1.700L23 7.500c.2 2.4-.2 4.2-1 5.6.7 1.1 1.1 2.5 1 4.200l-3.6-2.800c-2 .9-4.2 1.4-6.5 1.500L10 19.200l-.6-3.300C6 15.5 3 14.6.8 13Z',
  ave: 'M1 7.500c3.9-.6 7 .5 9.3 3.200l1.7-1.2 1.7 1.200C16 8 19.1 6.9 23 7.500c-2.7 1.1-4.7 2.7-6 4.8-.9 1.5-2.1 2.5-3.6 3l1.6 4.200L12 18l-3 1.5 1.6-4.200c-1.5-.5-2.7-1.5-3.6-3C5.7 10.2 3.7 8.6 1 7.500Z',
  mamifero: 'M7 7.700c1.1 0 1.9 1.1 1.9 2.500S8.1 12.7 7 12.700s-1.9-1.1-1.9-2.500S5.9 7.7 7 7.700ZM17 7.700c1.1 0 1.9 1.1 1.9 2.500s-.8 2.5-1.9 2.5-1.9-1.1-1.9-2.5.8-2.5 1.9-2.500ZM10.2 3.500c1 0 1.7 1.1 1.7 2.500s-.7 2.5-1.7 2.500S8.5 7.4 8.5 6s.7-2.5 1.7-2.500ZM13.8 3.500c1 0 1.7 1.1 1.7 2.500s-.7 2.5-1.7 2.5-1.7-1.1-1.7-2.5.7-2.5 1.7-2.500ZM12 11c2.8 0 5.3 3.2 5.3 5.7 0 2-1.5 2.8-2.9 2.6-1-.1-1.5-.5-2.4-.5s-1.4.4-2.4.5c-1.4.2-2.9-.6-2.9-2.600C6.7 14.2 9.2 11 12 11Z',
};
SH.outro = SH.mamifero; SH.anfibio = SH.tartaruga; SH.flora = 'M12 21c-.6-5 .2-9 3.5-12.500C13 10 11.5 12 11 14.5 7.5 14 5.5 11 6 6c5 .3 8 2.5 7.5 6.500C15 7.5 17 5 20 4c1 7-2 11-7 11.500L12.8 21Z'; SH.cetaceo = SH.baleia; SH.reptil = SH.tartaruga;
const PATH = {}; for (const k in SH) PATH[k] = new Path2D(SH[k]);
export const shape = g => `<svg viewBox="0 0 24 24" class="sh" aria-hidden="true"><path d="${SH[g] || SH.outro}" fill="${(GROUPS[g] || GROUPS.outro)[1]}"/></svg>`;

export class Overlay {
  constructor(map) {
    this.map = map; const c = map.getCanvasContainer();
    this.w = this.mk(c, 'wind'); this.b = this.mk(c, 'base'); this.f = this.mk(c, 'fx'); this.rev = 0; this.pul = []; this.parts = []; this.hits = []; this.still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.show = { wind: true, animals: true, sightings: false, metar: false, sensors: false, buoys: false, deter: false, old: false };
    this.data = {}; this.trails = false; this.resize(); map.on('resize', () => this.resize());
    map.on('move', () => { this.moving = true; this.w.x.clearRect(0, 0, this.W, this.H); }); map.on('moveend', () => { this.moving = false; this.seed(); });
  }
  mk(c, n) { const e = document.createElement('canvas'); e.className = 'ov ' + n; c.appendChild(e); return { e, x: e.getContext('2d') }; }
  resize() {
    const r = this.map.getContainer().getBoundingClientRect(); this.W = r.width; this.H = r.height; const d = Math.min(devicePixelRatio, 2);
    for (const l of [this.w, this.b, this.f]) { l.e.width = r.width * d; l.e.height = r.height * d; l.e.style.width = r.width + 'px'; l.e.style.height = r.height + 'px'; l.x.setTransform(d, 0, 0, d, 0, 0); } this.key = null; this.seed();
  }
  view() { const m = this.map, z = 512 * 2 ** m.getZoom(), c = m.project([0, 0]); this.z = z; this.ox = c.x - .5 * z; this.oy = c.y - .5 * z; }
  px(lo, la) { return [mx(lo) * this.z + this.ox, my(la) * this.z + this.oy]; }
  /* ---- vento ---- */
  setWind(d) { this.wind = d; const [n, h, w] = d.u.shape; Object.assign(d, { nt: n, h, w }); this.seed(); }
  uv(lo, la, t, up) {
    const d = this.wind, y = (la - d.lat0) / d.g, x = (lo - d.lon0) / d.g; if (x < 0 || y < 0 || x >= d.w - 1 || y >= d.h - 1) return null;
    const T = clamp((t - d.t0) / 3600, 0, d.nt - 1.001), k = T | 0, a = T - k, i = y | 0, j = x | 0, b = y - i, c = x - j, U = up ? d.ub : d.u, V = up ? d.vb : d.v; let u = 0, v = 0;
    for (let p = 0; p < 2; p++) { const wa = p ? a : 1 - a, o = (k + p) * d.h * d.w; for (let q = 0; q < 2; q++) { const wb = wa * (q ? b : 1 - b), r = o + (i + q) * d.w + j; u += wb * (U[r] * (1 - c) + U[r + 1] * c); v += wb * (V[r] * (1 - c) + V[r + 1] * c); } } return [u / 100, v / 100];
  }
  seed() { const n = Math.round(clamp(this.W * this.H / 620, 500, 2600)); this.parts = Array.from({ length: n }, () => [Math.random() * this.W, Math.random() * this.H, Math.random() * 80, 0]); this.w.x.clearRect(0, 0, this.W, this.H); this.stillDone = false; }
  drawWind(t) {
    const x = this.w.x; this.w.e.style.opacity = this.show.wind ? 1 : 0; if (!this.wind || !this.show.wind || this.moving) return; if (t < this.wind.t0 || t > this.wind.t0 + this.wind.nt * 3600) { x.clearRect(0, 0, this.W, this.H); return; } if (this.still && this.stillDone) return;
    for (let r = 0; r < (this.still ? 34 : 1); r++) {
      if (!this.still) { x.globalCompositeOperation = 'destination-in'; x.fillStyle = 'rgba(0,0,0,.945)'; x.fillRect(0, 0, this.W, this.H); x.globalCompositeOperation = 'source-over'; }
      const B = [[], [], []], sc = .16 * Math.pow(1.13, this.map.getZoom());
      for (const p of this.parts) {
        if (p[2]++ > 95) { p[0] = Math.random() * this.W; p[1] = Math.random() * this.H; p[2] = Math.random() * 40; }
        const lo = ((p[0] - this.ox) / this.z) * 360 - 180, la = (2 * Math.atan(Math.exp((.5 - (p[1] - this.oy) / this.z) * 2 * Math.PI)) - Math.PI / 2) * 180 / Math.PI, v = this.uv(lo, la, t, this.high); if (!v) { p[2] = 99; continue; }
        const s = Math.hypot(v[0], v[1]), X = p[0] + v[0] * sc, Y = p[1] - v[1] * sc; B[s < 3 ? 0 : s < 7 ? 1 : 2].push(p[0], p[1], X, Y); p[0] = X; p[1] = Y; if (X < 0 || Y < 0 || X > this.W || Y > this.H) p[2] = 99;
      }
      B.forEach((b, i) => { x.strokeStyle = ['rgba(190,205,200,.30)', 'rgba(205,220,214,.48)', 'rgba(235,242,236,.72)'][i]; x.lineWidth = [.8, 1, 1.25][i]; x.beginPath(); for (let k = 0; k < b.length; k += 4) { x.moveTo(b[k], b[k + 1]); x.lineTo(b[k + 2], b[k + 3]); } x.stroke(); });
    } this.stillDone = true;
  }
  /* ---- animais e pontos ---- */
  posAt(a, t) {
    const k = a.track, n = k.length, L = k[n - 1]; if (t >= L[0]) { const w = a.now; if (w?.ok) { const f = clamp((t - L[0]) / Math.max(w.age_h * 3600, 1), 0, 1); return [L[1] + (w.lat - L[1]) * f, L[2] + (w.lon - L[2]) * f, n - 1, f]; } return [L[1], L[2], n - 1, 0]; }
    if (t < k[0][0]) return null; let i = 0, j = n - 1; while (j - i > 1) { const m = (i + j) >> 1; k[m][0] <= t ? i = m : j = m; } const f = (t - k[i][0]) / (k[j][0] - k[i][0] || 1); return [k[i][1] + (k[j][1] - k[i][1]) * f, k[i][2] + (k[j][2] - k[i][2]) * f, i, 0];
  }
  poly(pts, st, w, al = 1, dash) { const x = this.f.x; if (pts.length < 2) return; x.globalAlpha = al; x.strokeStyle = st; x.lineWidth = w; x.setLineDash(dash || []); x.beginPath(); pts.forEach(([la, lo], i) => { const [X, Y] = this.px(lo, la); i ? x.lineTo(X, Y) : x.moveTo(X, Y); }); x.stroke(); x.setLineDash([]); x.globalAlpha = 1; }
  /* círculos pequenos vêm de figuras prontas: bem mais leve que desenhar centenas de arcos por quadro */
  sprite(r, c, ring, icon) {
    const k = `${r}|${c}|${ring || 0}|${icon || ''}`, M = this.sp ??= new Map(); let q = M.get(k); if (q) return q; const d = Math.min(devicePixelRatio, 2), h = Math.ceil(r + (ring || 0) + 1); q = document.createElement('canvas'); q.width = q.height = h * 2 * d; q.h = h; const x = q.getContext('2d'); x.scale(d, d); x.translate(h, h); x.beginPath(); x.arc(0, 0, r, 0, 7); if (ring) { x.strokeStyle = c; x.lineWidth = ring; x.stroke(); } else { x.fillStyle = c; x.fill(); }
    if (icon) { x.scale(r / 15, r / 15); x.translate(-12, -12); x.fillStyle = c; x.fill(PATH[icon] || PATH.outro); } if (M.size > 1500) M.clear(); M.set(k, q); return q;
  }
  dot(X, Y, r, c, al = 1, ring, icon) {
    const x = this.f.x; x.globalAlpha = al; if (r <= 32) { const q = this.sprite(Math.round(r * 2) / 2 || .5, c, ring, icon); x.drawImage(q, X - q.h, Y - q.h, q.h * 2, q.h * 2); x.globalAlpha = 1; return; }
    x.beginPath(); x.arc(X, Y, r, 0, 7); if (ring) { x.strokeStyle = c; x.lineWidth = ring; x.stroke(); } else { x.fillStyle = c; x.fill(); } x.globalAlpha = 1;
  }
  inside(X, Y, m = 20) { return X > -m && Y > -m && X < this.W + m && Y < this.H + m; }
  label(X, Y, s, sub) { const x = this.f.x; x.font = '600 12px "Red Hat Text",sans-serif'; x.lineWidth = 3.5; x.strokeStyle = 'rgba(10,14,13,.9)'; x.lineJoin = 'round'; x.strokeText(s, X, Y); x.fillStyle = '#edebe3'; x.fillText(s, X, Y); if (sub) { x.font = '500 11px "Red Hat Text",sans-serif'; x.strokeText(sub, X, Y + 14); x.fillStyle = '#a9b1ab'; x.fillText(sub, X, Y + 14); } }
  draw(S, clock) {
    const f = this.f; this.view(); f.x.clearRect(0, 0, this.W, this.H); this.drawWind(S.t);
    /* camada parada: só redesenha quando algo muda */
    const k = [this.z, this.ox, this.oy, this.W, this.H, S.live ? Math.floor(S.now / 60) : S.t, S.mode, S.selAnimal?.id, S.replay, S.fullTrack?.length, this.hover, this.arch, S.pin, S.hot?.length, S.spPts?.length, this.gsel, JSON.stringify(this.show), ...Object.values(this.data).map(d => d?.length + '/' + (d?.[0]?.t ?? d?.[0]?.last ?? 0))].join('|');
    if (k !== this.key) { this.key = k; this.f = this.b; this.b.x.clearRect(0, 0, this.W, this.H); this.pul = []; this.base(S); this.bh = this.hits; this.f = f; }
    this.hits = this.bh.slice(); const { data } = this, H = this.hits, x = f.x, z = this.map.getZoom(), hit = (X, Y, r, type, o) => H.push([X, Y, r, type, o]);
    if (!this.still) for (const [X, Y, r, c, n, ph, per, w] of this.pul) { const p = (clock / per + ph) % 1; this.dot(X, Y, r + p * n, c, (1 - p) * .6, w); }
    if (this.show.buoys) {
      for (const m of data.marine || []) { const [X, Y] = this.px(m.lon, m.lat); if (!this.inside(X, Y) || m.cur == null) continue; const a = m.cdir * Math.PI / 180, l = 7 + m.cur * 4, ph = this.still ? .5 : (clock / 1600 + m.lat) % 1; x.strokeStyle = '#7fb8cf'; x.lineWidth = 1.5; x.globalAlpha = .75; const dx = Math.sin(a), dy = -Math.cos(a); x.beginPath(); x.moveTo(X - dx * l, Y - dy * l); x.lineTo(X + dx * l, Y + dy * l); x.lineTo(X + dx * (l - 5) - dy * 4, Y + dy * (l - 5) + dx * 4); x.moveTo(X + dx * l, Y + dy * l); x.lineTo(X + dx * (l - 5) + dy * 4, Y + dy * (l - 5) - dx * 4); x.stroke(); x.globalAlpha = 1; this.dot(X + dx * l * (ph * 2 - 1), Y + dy * l * (ph * 2 - 1), 1.8, '#d9f0f7'); if (z > 4.2 && m.wave != null) this.label(X + 8, Y + 4, `${m.wave.toFixed(1).replace('.', ',')} m`); hit(X, Y, 16, 'marine', m); }
      for (const b of data.buoys || []) { const [X, Y] = this.px(b.lon, b.lat); if (!this.inside(X, Y)) continue; this.dot(X, Y, 6, '#0c1110'); this.dot(X, Y, 4.5, '#f0a94b'); hit(X, Y, 14, 'buoy', b); }
    }
    if (S.origin) this.origin(S, clock); if (S.route) this.route(S, clock); if (S.flee) this.flee(S, clock);
  }
  base(S) {
    const x = this.f.x, { show, data } = this, z = this.map.getZoom(), H = this.hits = [], now = S.now, hit = (X, Y, r, type, o) => H.push([X, Y, r, type, o]);
    if (show.deter) for (const d of data.deter || []) { const [X, Y] = this.px(d.lon, d.lat); if (!this.inside(X, Y)) continue; const r = clamp(1.4 + Math.sqrt(d.km2) * .7 + (z - 4) * .5, 1.6, 9), burn = d.cls.includes('QUEIMADA'); x.fillStyle = burn ? '#b0563c' : '#d9c07a'; x.globalAlpha = .8; x.beginPath(); x.moveTo(X, Y - r); x.lineTo(X + r, Y); x.lineTo(X, Y + r); x.lineTo(X - r, Y); x.fill(); x.globalAlpha = 1; if (z > 5) hit(X, Y, r + 4, 'deter', d); }
    if (show.metar) for (const m of data.metar || []) { const [X, Y] = this.px(m.lon, m.lat); if (!this.inside(X, Y)) continue; const c = m.smoke ? '#ff8a4c' : m.haze ? '#d8b98a' : '#aab5af'; if (m.wdir != null && m.wspd > .2) { const a = (m.wdir + 180) * Math.PI / 180, l = 8 + m.wspd * 2.2; x.strokeStyle = c; x.lineWidth = 1.4; x.beginPath(); x.moveTo(X, Y); x.lineTo(X + Math.sin(a) * l, Y - Math.cos(a) * l); x.stroke(); } this.dot(X, Y, 4.6, '#0c1110'); this.dot(X, Y, 3.4, c); if (z > 5.4 && m.temp != null) this.label(X + 8, Y + 4, `${Math.round(m.temp)} °C`); hit(X, Y, 12, 'metar', m); }
    if (show.sensors) for (const s of data.sensors || []) { if (s.pm25 == null) continue; const [X, Y] = this.px(s.lon, s.lat); if (!this.inside(X, Y)) continue; const c = s.pm25 <= 15 ? '#7cc08a' : s.pm25 <= 35 ? '#e0c25c' : s.pm25 <= 55 ? '#ef8f4a' : '#d9483b'; x.fillStyle = '#0c1110'; x.fillRect(X - 5.5, Y - 5.5, 11, 11); x.fillStyle = c; x.fillRect(X - 4, Y - 4, 8, 8); hit(X, Y, 12, 'sensor', s); }
    if (show.sightings && !S.selAnimal && !S.spPts) {
      const W = S.mode === 'animais' && S.t < now - 7200 ? 86400 * 2 : 86400 * 14;
      for (const o of data.sightings || []) { if (this.gfilter && !this.gfilter(o.g)) continue; if (o.t > S.t + 3600 || S.t - o.t > W) continue; const [X, Y] = this.px(o.lon, o.lat); if (!this.inside(X, Y)) continue; const c = (GROUPS[o.g] || GROUPS.outro)[1], fr = now - o.c < 3 * 3600; if (fr && this.pul.length < 50) this.pul.push([X, Y, 3, c, 11, o.id % 7 / 7, 1500, 1.3]); this.dot(X, Y, z > 6 ? 4.4 : 2.8, '#0c1110'); this.dot(X, Y, z > 6 ? 3.6 : 2.1, c, .95); hit(X, Y, 9, 'sighting', o); }
    }
    if (show.old) for (const a of data.old || []) { const [X, Y] = this.px(a.lon, a.lat); if (!this.inside(X, Y)) continue; this.dot(X, Y, 2.6, GROUPS[a.group][1], .45); hit(X, Y, 7, 'old', a); }
    for (const o of S.spPts || []) { const [X, Y] = this.px(o.lon, o.lat); if (!this.inside(X, Y)) continue; this.dot(X, Y, 4.6, '#0c1110'); this.dot(X, Y, 3.4, '#ebe8df', .9); hit(X, Y, 9, 'sighting', o); }
    if (show.animals) {
      const L = []; for (const a of data.animals || []) {
        if (S.spPts || (this.gfilter && !this.gfilter(a.group))) continue; if (a.archive && S.selAnimal?.id !== a.id && !this.arch) continue; const c = GROUPS[a.group][1], sel = S.selAnimal?.id === a.id, t = sel && S.replay != null ? S.replay : a.archive ? 9e9 : S.t, k = sel && S.fullTrack ? S.fullTrack : a.track, q = this.posAt(sel && S.fullTrack ? { ...a, track: k } : a, t); if (!q) continue;
        const [X, Y] = this.px(q[1], q[0]);
        if (sel || (!S.selAnimal && S.mode === 'animais')) { this.poly(k.map(v => [v[1], v[2]]), c, 1, sel ? .55 : .22); const T = sel ? 86400 * 40 : 86400 * 14, tr = []; for (let i = q[2]; i >= 0 && k[i][0] > t - T - (a.archive ? 9e9 : 0) && tr.length < 220; i--) tr.unshift([k[i][1], k[i][2]]); tr.push([q[0], q[1]]); const g = Math.max(1, Math.floor(tr.length / 5)); for (let s = 0; s < 5; s++) this.poly(tr.slice(Math.max(0, s * g - 1), s === 4 ? undefined : (s + 1) * g), c, sel ? 2.6 : 1.7, .2 + s * .18); }
        if (!this.inside(X, Y)) continue; L.push([a, X, Y, q, c, sel, t]);
      }
      L.sort((p, q) => p[5] - q[5] || p[0].last - q[0].last);
      for (const [a, X, Y, q, c, sel, t] of L) {
        const stale = !a.archive && t - a.last > 86400 * 12, live = !a.archive && now - a.last < 86400 * 2 && S.t > now - 7200, r = sel ? 15 : z < 3 ? 9 : 11.5;
        if (a.now?.ok && q[3] > .5 && (sel || !S.selAnimal)) { const R = a.now.r / 40075 / Math.cos(q[0] * Math.PI / 180) * this.z; if (R > r + 2 && R < 900) { this.dot(X, Y, R, c, sel ? .13 : .05); if (sel) this.dot(X, Y, R, c, .5, 1); } }
        if (live && (sel || !S.selAnimal)) this.pul.push([X, Y, r, c, 13, a.last % 11 / 11, 2100, 1.5]);
        if (S.selAnimal && !sel) { this.dot(X, Y, 4, c, .4); hit(X, Y, 8, 'animal', a); continue; }
        x.globalAlpha = stale ? .5 : 1; this.dot(X, Y, r, '#101715', stale ? .7 : .95); this.dot(X, Y, r, c, stale ? .5 : 1, sel ? 2.4 : 1.4, a.group);
        if (sel || z > 4.6 || this.hover === a.id) this.label(X + r + 5, Y + 1, a.name, sel || this.hover === a.id ? a.pt : null); hit(X, Y, r + 6, 'animal', a);
      }
    }
    if (S.pin) { const [X, Y] = this.px(S.pin[1], S.pin[0]); this.dot(X, Y, 8, '#edebe3', 1, 2); this.dot(X, Y, 2.5, '#edebe3'); }
    if (S.hot) for (const h of S.hot) { const [X, Y] = this.px(h.lon, h.lat); if (!this.inside(X, Y)) continue; const s = Math.max(7, .25 / 360 * this.z / 2); x.strokeStyle = '#fff4dc'; x.lineWidth = 1.6; x.strokeRect(X - s, Y - s, s * 2, s * 2); hit(X, Y, s + 6, 'hot', h); }
  }
  origin(S, clock) {
    const o = S.origin, n = o.paths[0].length, w = this.still ? n : ((clock - o.born) / 1000 * 9), head = Math.min(n - 1, w), loop = ((clock - o.born) / 1000 * 7) % (n + 6);
    o.paths.forEach(p => this.poly(p.slice(0, Math.ceil(head) + 1), '#cfd8d2', .8, .22)); this.poly(o.median.slice(0, Math.ceil(head) + 1), '#f3efe2', 2.2, .95);
    if (!this.still) o.paths.forEach((p, i) => { const q = n - 1 - ((loop + i * .7) % n), k = q | 0, f = q - k, a = p[k], b = p[Math.min(k + 1, n - 1)]; const [X, Y] = this.px(a[1] + (b[1] - a[1]) * f, a[0] + (b[0] - a[0]) * f); this.dot(X, Y, 1.8, '#f3efe2', .8); });
    for (let h = 12; h < head; h += 12) { const m = o.median[h], [X, Y] = this.px(m[1], m[0]); this.dot(X, Y, 3, '#f3efe2'); if (!o.sources.some(s => { const [a, b] = this.px(s.lon, s.lat); return Math.hypot(a - X - 24, b - Y) < 46 + Math.sqrt(s.share) * 22; })) this.label(X + 7, Y + 4, `${h} h antes`); }
    o.sources.forEach((s, i) => { const [X, Y] = this.px(s.lon, s.lat); const r = 7 + Math.sqrt(s.share) * 22; this.dot(X, Y, r, '#ffb35c', .18); this.dot(X, Y, r, '#ffb35c', 1, 1.6); this.label(X - 4, Y + 4, String(i + 1)); this.hits.push([X, Y, r + 4, 'fire', s]); });
  }
  route(S, clock) {
    const m = S.route.filter(q => q.lat != null); if (m.length < 2) return; const p = m.map(q => [q.lat, q.lon]); this.poly([...p, p[0]], '#f0d264', 1.6, .55, [5, 5]);
    const used = []; m.forEach(q => { const [X, Y] = this.px(q.lon, q.lat); this.dot(X, Y, 3.2, '#f0d264'); if (used.some(u => Math.abs(u[0] - X) < 28 && Math.abs(u[1] - Y) < 14)) return; used.push([X, Y]); this.label(X + 7, Y + 4, ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'][q.m - 1]); });
    const f = this.still ? 0 : (clock / 1100) % m.length, i = f | 0, a = m[i], b = m[(i + 1) % m.length], e = f - i, s = e * e * (3 - 2 * e), [X, Y] = this.px(a.lon + (b.lon - a.lon) * s, a.lat + (b.lat - a.lat) * s), x = this.f.x;
    this.dot(X, Y, 15, '#101715'); this.dot(X, Y, 15, '#f0d264', 1, 2, S.routeG || 'ave');
  }
  flee(S, clock) { /* simulação: grupos se afastando da borda do fogo; raio = distância máxima de fuga */
    const { lat, lon, groups, wind, r0 } = S.flee, T = 5200, p = this.still ? 1 : ((clock - S.flee.born) % T) / T, kx = 111.2 * Math.cos(lat * Math.PI / 180);
    let pr = -99; for (const g of [...groups].sort((a, b) => b.dist - a.dist)) { const c = g.c, D = g.dist; for (const a of g.a) { const lost = a[3] * 100 > g.surv, d = r0 * a[2] + D * a[1] * Math.pow(p, .7) * (lost ? .12 : 1) + .02, y = lat + Math.sin(a[0]) * d / 111.2, xx = lon + Math.cos(a[0]) * d / kx, [X, Y] = this.px(xx, y); if (this.inside(X, Y)) this.dot(X, Y, lost ? 2.8 : 2.4, lost && p > .25 ? '#e5533a' : c, lost ? 1 - p * .5 : 1 - p * .4); } const [X0, Y0] = this.px(lon, lat), R = (r0 + D) / 40075 / Math.cos(lat * Math.PI / 180) * this.z; if (R > 6 && R < 3000) { const x = this.f.x; x.setLineDash([3, 5]); this.dot(X0, Y0, R, c, .7, 1.2); x.setLineDash([]); if (R > 30 && this.inside(X0, Y0 - R) && Math.abs(R - pr) > 14) { pr = R; this.label(X0 + 4, Y0 - R - 4, groups.filter(q => Math.abs(q.dist - g.dist) / 40075 / Math.cos(lat * Math.PI / 180) * this.z <= 14).map(q => q.cls).join(' e ')); } } }
  }
  pick(X, Y) { let b = null, bd = 1e9; const pr = { animal: 0, hot: 2, fire: 3 }; for (const h of this.hits) { const d = Math.hypot(h[0] - X, h[1] - Y); if (d < h[2]) { const s = d + (pr[h[3]] ?? 5); if (s < bd) { bd = s; b = h; } } } return b && { type: b[3], o: b[4] }; }
}
