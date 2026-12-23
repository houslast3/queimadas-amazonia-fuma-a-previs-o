/* Mapa, tempo, camadas e carga de dados. */
import { $, $$, esc, clamp, num, pct, fmt, ago, api, bin, icon, mx, my, plural } from './util.js';
import { FiresLayer, SmokeLayer, FieldLayer } from './gl.js';
import { Overlay, GROUPS, shape } from './overlay.js';
import { S, D, A } from './state.js';
import { FIELDS, IMAGES, buildField, frameAt, css } from './fields.js';
import { initPanels } from './panels.js';

const mobile = () => innerWidth <= 820, still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const V = { amazonia: [[-74.5, -17.5], [-43, 6.5]], brasil: [[-74, -34], [-34, 6]], sul: [[-82, -36], [-34, 13]], animais: [[-100, -54], [-18, 44]] };
const HOME = { fogo: 'amazonia', fumaca: 'amazonia', previsao: 'amazonia', animais: 'animais', clima: 'brasil' };
/* Mapa base: OpenFreeMap (OpenStreetMap), livre e sem chave, com estilo próprio. */
const nm = ['coalesce', ['get', 'name:pt'], ['get', 'name:latin'], ['get', 'name']], font = ['Noto Sans Regular'], halo = { 'text-halo-color': 'rgba(11,15,14,.85)', 'text-halo-width': 1.3 };
const zl = (...a) => ['interpolate', ['linear'], ['zoom'], ...a], L = (id, sl, type, paint, o = {}) => ({ id, type, source: 'omt', 'source-layer': sl, paint, ...o });
const STYLE = { version: 8, glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  sources: { omt: { type: 'vector', url: 'https://tiles.openfreemap.org/planet', attribution: '<a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/">OpenMapTiles</a>, dados © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }, relevo: { type: 'raster', tiles: ['https://tiles.openfreemap.org/natural_earth/ne2sr/{z}/{x}/{y}.png'], tileSize: 256, maxzoom: 6 } },
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#1a211e' } },
    { id: 'relevo', type: 'raster', source: 'relevo', paint: { 'raster-saturation': -1, 'raster-opacity': zl(3, .2, 8, .06), 'raster-brightness-max': .42, 'raster-contrast': .35 } },
    L('mata', 'landcover', 'fill', { 'fill-color': '#1d2a22', 'fill-opacity': .7 }, { filter: ['==', ['get', 'class'], 'wood'], minzoom: 6 }),
    L('cidade', 'landuse', 'fill', { 'fill-color': '#2c3430', 'fill-opacity': .7 }, { filter: ['==', ['get', 'class'], 'residential'], minzoom: 7 }),
    L('agua', 'water', 'fill', { 'fill-color': '#0b1215', 'fill-opacity': .995 }), L('rios', 'waterway', 'line', { 'line-color': '#2b4450', 'line-width': zl(4, .5, 8, 1.1, 12, 2.4) }),
    L('estrada', 'transportation', 'line', { 'line-color': '#3a4540', 'line-width': zl(6, .4, 10, 1.2, 14, 4) }, { filter: ['match', ['get', 'class'], ['motorway', 'trunk', 'primary', 'secondary'], true, false], minzoom: 6 }),
    L('estados', 'boundary', 'line', { 'line-color': '#55635c', 'line-width': zl(3, .4, 8, 1), 'line-dasharray': [3, 2] }, { filter: ['all', ['==', ['get', 'admin_level'], 4], ['!=', ['get', 'maritime'], 1]], minzoom: 3 }),
    L('paises', 'boundary', 'line', { 'line-color': '#78877f', 'line-width': zl(2, .6, 8, 1.6) }, { filter: ['all', ['==', ['get', 'admin_level'], 2], ['!=', ['get', 'maritime'], 1]] }),
    L('n-rio', 'waterway', 'symbol', { 'text-color': '#6f97a6', ...halo }, { minzoom: 8, layout: { 'symbol-placement': 'line', 'text-field': nm, 'text-font': ['Noto Sans Italic'], 'text-size': 11 } }),
    L('n-vila', 'place', 'symbol', { 'text-color': '#97a29b', ...halo }, { minzoom: 8, filter: ['match', ['get', 'class'], ['town', 'village'], true, false], layout: { 'text-field': nm, 'text-font': font, 'text-size': 11 } }),
    L('n-cidade', 'place', 'symbol', { 'text-color': '#c3cbc5', ...halo }, { minzoom: 3.6, filter: ['all', ['==', ['get', 'class'], 'city'], ['any', ['<=', ['get', 'rank'], 7], ['>=', ['zoom'], 6]]], layout: { 'text-field': nm, 'text-font': font, 'text-size': zl(4, 11, 9, 15), 'symbol-sort-key': ['get', 'rank'], 'text-max-width': 8 } }),
    L('n-pais', 'place', 'symbol', { 'text-color': '#8f9b94', ...halo }, { maxzoom: 5, filter: ['all', ['==', ['get', 'class'], 'country'], ['<=', ['get', 'rank'], 4]], layout: { 'text-field': nm, 'text-font': font, 'text-size': zl(2, 10.5, 5, 14), 'text-max-width': 7 } })] };
const map = A.map = new maplibregl.Map({
  container: 'map', attributionControl: false, minZoom: 1.6, maxZoom: 14, dragRotate: false, pitchWithRotate: false, touchPitch: false, renderWorldCopies: false, fadeDuration: 0,
  style: STYLE,
  bounds: V.amazonia, fitBoundsOptions: { padding: pad() },
});
function pad() { const i = document.body.classList.contains('insp'); if (mobile()) return { top: 100, bottom: Math.round(innerHeight * (i ? .58 : .46)) + 10, left: 14, right: 14 }; const r = getComputedStyle(document.documentElement), w = v => parseFloat(r.getPropertyValue(v)); return { left: w('--pw') + 20, right: (i ? w('--iw') : 0) + 20, top: 20, bottom: 100 }; }
map.touchZoomRotate.disableRotation(); map.addControl(new maplibregl.AttributionControl({ compact: mobile(), customAttribution: 'Dados: INPE, NASA, CAMS, Open-Meteo' }), 'bottom-right');
const fires = A.fires = new FiresLayer(), smoke = A.smoke = new SmokeLayer(), field = A.field = new FieldLayer(), ov = A.ov = new Overlay(map);
A.fit = (b, o = {}) => map.fitBounds(b, { padding: pad(), duration: still ? 0 : 1100, maxZoom: 9, ...o });
A.go = (lat, lon, z) => { const p = pad(); map.easeTo({ center: [lon, lat], zoom: z ?? Math.max(map.getZoom(), 6), offset: [(p.left - p.right) / 2, (p.top - p.bottom) / 2], duration: still ? 0 : 1100 }); };
A.home = k => A.fit(V[k || HOME[S.mode]]);

/* ---------- tempo ---------- */
export function range() {
  const n = S.now, f = S.field && FIELDS[S.field];
  if (f?.src === 'fields') return { a: n - 30 * 86400, b: n + 6.9 * 86400, k: 'day', dur: 30 };
  if (f?.src === 'fc') { const a = (D.fc?.first ?? Math.floor(n / 86400)) * 86400; return { a: a + 1, b: a + 7 * 86400 - 1, k: 'day', dur: 14 }; }
  if (f?.src === 'risk') { const a = Math.floor(n / 86400) * 86400; return { a: a + 1, b: a + 4 * 86400 - 1, k: 'day', dur: 10 }; }
  if (S.mode === 'animais') return { a: n - 30 * 86400, b: n, k: 'hour', dur: 30 };
  return { a: n - 86400, b: n + 48 * 3600, k: 'hour', dur: 34 };
}
A.setT = t => { const r = range(); S.t = clamp(t, r.a, r.b); S.live = false; paintTime(); };
A.live = () => { S.live = true; S.play = false; S.t = S.now; paintTime(); };
A.toggle = () => { S.play = !S.play; if (S.play) { const r = range(); if (S.t >= r.b - 60 || S.live) S.t = r.b > S.now + 3600 && r.k === 'hour' ? S.now - 21600 : r.a; S.live = false; } paintTime(); };
$('#timeline').innerHTML = `<button id="play" aria-label="Reproduzir">${icon('play')}</button><div id="when"><b></b><span></span></div><div id="track"><canvas></canvas><input type="range" min="0" max="1000" step="1" aria-label="Momento mostrado no mapa"></div><button id="golive"></button>`;
$('#play').onclick = A.toggle; $('#golive').onclick = A.live;
$('#track input').oninput = e => { const r = range(); S.play = false; A.setT(r.a + e.target.value / 1000 * (r.b - r.a)); };
let lastPlay;
function paintTime() {
  const r = range(), day = r.k === 'day', d = S.t - S.now, w = $('#when');
  w.firstChild.textContent = day ? fmt(S.t, 'dayUTC') : fmt(S.t, 'full');
  const dd = Math.floor(S.t / 86400) - Math.floor(S.now / 86400);
  w.lastChild.textContent = day ? (dd === 0 ? 'hoje' : dd > 0 ? `previsão, ${dd === 1 ? 'amanhã' : `em ${dd} dias`}` : dd === -1 ? 'ontem' : `${-dd} dias atrás`) : S.live || Math.abs(d) < 900 ? 'ao vivo' : d > 0 ? `previsão, em ${Math.round(d / 3600)} h` : -d < 172800 ? `${Math.round(-d / 3600)} h atrás` : `${Math.round(-d / 86400)} dias atrás`;
  const g = $('#golive'); g.textContent = S.live ? 'Ao vivo' : day ? 'Hoje' : 'Voltar ao vivo'; g.classList.toggle('on', S.live); g.disabled = S.live;
  if (lastPlay !== S.play) { lastPlay = S.play; $('#play').innerHTML = icon(S.play ? 'pause' : 'play'); $('#play').setAttribute('aria-label', S.play ? 'Pausar' : 'Reproduzir'); }
  const inp = $('#track input'); inp.value = (S.t - r.a) / (r.b - r.a) * 1000; inp.setAttribute('aria-valuetext', w.textContent); drawTrack(r);
  if (field.d && S.field) { const f = FIELDS[S.field], src = D[f.src]; if (src) field.f = frameAt(f, src, S.t); }
  fires.t = smoke.t = S.t; map.triggerRepaint(); A.onTime?.();
}
function drawTrack(r) {
  const c = $('#track canvas'), w = c.clientWidth, h = c.clientHeight, d = Math.min(devicePixelRatio, 2); if (!w) return; if (c.width !== w * d | 0) { c.width = w * d; c.height = h * d; } const x = c.getContext('2d'); x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, w, h);
  const X = t => (t - r.a) / (r.b - r.a) * w, B = h - 14, small = h < 34; x.font = '500 10.5px "Red Hat Text",sans-serif';
  if (S.now < r.b) { x.fillStyle = 'rgba(235,232,223,.05)'; x.fillRect(X(Math.max(S.now, r.a)), 0, w, B); }
  if (r.k === 'hour' && D.state?.summary && S.mode !== 'animais') { const H = D.state.summary.hourly, m = Math.max(...H, 1), t1 = D.state.summary.last; H.forEach((v, i) => { const t = S.now - (48 - i) * 3600; if (t + 3600 < r.a || !v) return; const a = X(t), b = X(t + 3600), k = v / m * (B - 3); x.fillStyle = t < S.t ? '#ff9a3d' : '#6b4a2c'; x.fillRect(a + .5, B - k, Math.max(b - a - 1, 1), k); }); }
  else if (S.mode === 'animais' && D.sightDaily) { const H = D.sightDaily, m = Math.max(...H, 1); H.forEach((v, i) => { const t = S.now - (30 - i) * 86400, a = X(t), b = X(t + 86400), k = Math.sqrt(v / m) * (B - 3); x.fillStyle = t < S.t ? '#b8c4bd' : '#46524c'; x.fillRect(a + .5, B - k, b - a - 1, k); }); }
  x.fillStyle = '#2a3531'; x.fillRect(0, B, w, 1); x.fillStyle = '#a3ada7'; const DAY = 86400, off = r.k === 'day' ? 0 : new Date(S.now * 1000).getTimezoneOffset() * 60, span = (r.b - r.a) / DAY, st = span > 20 ? 5 : 1; let last = -99;
  for (let t = Math.ceil((r.a - off) / DAY) * DAY + off; t < r.b; t += DAY * st) { const a = X(t); x.fillRect(a, B, 1, 4); const s = span > 20 ? fmt(t + 43200, r.k === 'day' ? 'dsUTC' : 'dm') : fmt(t + 43200, 'wd') + ' ' + new Date((t + 43200) * 1000).getDate(); const tw = x.measureText(s).width; if (a > last + 8 && a + tw + 4 < w) { x.fillText(s, a + 4, h - 2); last = a + tw + 4; } }
  if (S.now > r.a && S.now < r.b) { x.fillStyle = '#a3ada7'; x.fillRect(X(S.now), 0, 1, B); if (!small && X(S.now) + 38 < w) x.fillText('agora', X(S.now) + 4, 9); }
  const p = clamp(X(S.t), 2, w - 2); x.fillStyle = '#ebe8df'; x.fillRect(p - 1, 0, 2, B + 1); x.beginPath(); x.arc(p, B, 5, 0, 7); x.fill();
}
let last = performance.now(), slow = 0;
function tick(c) {
  const dt = Math.min(.1, (c - last) / 1000); last = c; S.now = Date.now() / 1000;
  if (S.play) { const r = range(); S.t += (r.b - r.a) / r.dur * dt; if (S.t >= r.b) S.t = r.a; paintTime(); }
  else if (S.live) { S.t = S.now; if (c - slow > 5000) { slow = c; paintTime(); } }
  if (S.replay != null && S.replayOn && S.fullTrack) { const k = S.fullTrack, a = k[0][0], b = k.at(-1)[0]; S.replay += (b - a) / 26 * dt; if (S.replay >= b) { S.replay = b; S.replayOn = false; } A.onReplay?.((S.replay - a) / (b - a)); }
  ov.draw(S, c); if (!document.hidden) requestAnimationFrame(tick); else setTimeout(() => requestAnimationFrame(tick), 400);
}

/* ---------- campos e imagens ---------- */
const FSRC = { air: '/api/air.bin', fc: '/api/forecast.bin', risk: '/api/risk.bin', fields: '/api/fields.bin' };
A.src = async k => D[k] ??= await bin(FSRC[k]);
A.setField = async k => {
  S.field = k; field.visible = !!k; if (!k) { map.triggerRepaint(); legend(); if (!S.live) A.live(); else paintTime(); return; } const f = FIELDS[k];
  try { const d = await A.src(f.src); if (S.field !== k) return; field.set(buildField(f, d)); field.visible = true; order(); const r = range(); if (S.t < r.a || S.t > r.b) { S.t = clamp(S.now, r.a, r.b); S.live = true; } paintTime(); }
  catch (e) { field.visible = false; if (e.loading) setTimeout(() => S.field === k && A.setField(k), 6000); } legend();
};
A.valueAt = (k, lat, lon, t) => { const f = FIELDS[k], d = D[f.src]; if (!d) return null; const [n, h, w] = d[f.k].shape, s = d.g || d.s, y = Math.round((lat - d.lat0) / s), x = Math.round((lon - d.lon0) / s), i = clamp(Math.round(frameAt(f, d, t)), 0, n - 1); if (x < 0 || y < 0 || x >= w || y >= h) return null; const v = d[f.k][(i * h + y) * w + x]; if (f.raw) return v === 255 ? null : f.from(v / f.raw); return v / 10; };
let img = null, imgBusy = 0;
/* sem imagem, campos de terra ficam sob a água; com imagem, sobre ela */
const order = () => { if (map.style && map.getLayer('campo')) map.moveLayer('campo', !img && FIELDS[S.field]?.land ? 'agua' : 'rios'); };
/* atraso real do GOES varia: procura o horário mais novo já publicado */
let lag = 3600, lagAt = 0;
async function findLag(im) {
  if (Date.now() - lagAt < 240000) return; lagAt = Date.now(); const base = Math.floor((S.now - 1500) / 600) * 600;
  for (let i = 0; i < 10; i++) { const t = base - i * 600, r = await fetch(`https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/${im.id}/default/${new Date(t * 1000).toISOString().slice(0, 19)}Z/GoogleMapsCompatible_Level${im.l}/3/4/2.${im.x}`).catch(() => null); if (r?.ok) { lag = S.now - t; return; } }
}
const stamp = im => { if (im.time === 'min') { const st = S.live ? 600 : 1800, t = Math.floor(Math.min(S.t, S.now - lag + 5) / st) * st; return new Date(t * 1000).toISOString().slice(0, 19) + 'Z'; } if (im.time === 'day') return new Date(Math.min(S.t, S.now - 86400) * 1000).toISOString().slice(0, 10); return 'default'; };
function syncImage() {
  const im = IMAGES[S.image]; if (!map.style || !map.getLayer('campo')) return;
  if (im.time === 'min' && S.live) { findLag(im); if (!img && Date.now() - lagAt < 2500 && lag === 3600) return; }
  if (!im.id) { if (img) { drop(img); img = null; order(); legend(); } return; } const ts = stamp(im), key = S.image + ts; if (img?.key === key || (imgBusy && performance.now() - imgBusy < 6000)) return;
  const old = img, id = 'img' + Math.random().toString(36).slice(2, 7); img = { id, key, ts, im }; imgBusy = performance.now();
  map.addSource(id, { type: 'raster', tileSize: 256, maxzoom: im.l, tiles: [`https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/${im.id}/default/${ts}/GoogleMapsCompatible_Level${im.l}/{z}/{y}/{x}.${im.x}`], attribution: 'Imagem: NASA GIBS' });
  map.addLayer({ id, type: 'raster', source: id, paint: { 'raster-opacity': im.o, 'raster-fade-duration': 0 } }, 'rios'); order();
  const done = () => { imgBusy = 0; map.off('idle', done); clearTimeout(to); if (old) drop(old); }; const to = setTimeout(done, 4500); map.on('idle', done); legend();
}
const drop = o => { if (map.getLayer(o.id)) map.removeLayer(o.id); if (map.getSource(o.id)) map.removeSource(o.id); };
A.setImage = k => { S.image = k; imgBusy = 0; syncImage(); renderLayers(); };
setInterval(syncImage, 700);
/* celulares podem descartar o WebGL em segundo plano: recarrega ao voltar */
map.on('webglcontextrestored', () => location.reload());

/* ---------- legenda ---------- */
function legend() {
  let h = ''; const f = S.field && FIELDS[S.field];
  if (f) h += `<div class="lg"><b>${f.name}</b><i style="background:${css(f.pal)}"></i><div>${f.ticks.map(t => `<span>${t}</span>`).join('')}</div>${field.visible ? '' : '<span>Carregando…</span>'}</div>`;
  if (fires.visible && !f) h += `<div class="lg"><b>Focos de fogo</b><i style="background:linear-gradient(90deg,#fff0c0,#ff9f36 16%,#e5452a 50%,#7c1f22)"></i><div><span>agora</span><span>12 h</span><span>24 h</span></div></div>`;
  if (img) h += `<div class="lg"><b>${img.im.name}</b>${img.im.time ? `, ${img.im.time === 'day' ? fmt(Date.parse(img.ts) / 1000 + 43200, 'dsUTC') : fmt(Date.parse(img.ts) / 1000, 'full')}` : ', mais recente'}</div>`;
  if (mobile() && document.body.classList.contains('insp')) h = ''; $('#legend').innerHTML = h;
}
A.legend = legend;

/* ---------- camadas ---------- */
const TOG = [['fires', 'Focos de fogo'], ['smoke', 'Fumaça simulada'], ['wind', 'Vento'], ['animals', 'Animais rastreados'], ['sightings', 'Espécies avistadas'], ['deter', 'Alertas de desmatamento'], ['metar', 'Estações de aeroportos'], ['sensors', 'Sensores de poluição'], ['buoys', 'Mar: ondas, correntes e boias'], ['old', 'Animais que pararam de transmitir']];
const NEED = { sightings: 'sightings', deter: 'deter', metar: 'metar', sensors: 'sensors', old: 'animals_old' };
A.show = (k, v) => {
  if (k === 'fires') fires.visible = v; else if (k === 'smoke') smoke.visible = v; else ov.show[k] = v; if (v && NEED[k]) load(NEED[k]); if (v && k === 'buoys') { load('buoys'); load('marine'); } if (k === 'wind') ov.seed(); map.triggerRepaint(); legend();
};
const isOn = k => k === 'fires' ? fires.visible : k === 'smoke' ? smoke.visible : ov.show[k];
function renderLayers() {
  const el = $('#layers'), y = el.scrollTop, rd = (g, k, on, n, s) => `<button class="rd" role="radio" aria-checked="${on}" data-${g}="${k}"><div>${n}<br><span>${s}</span></div></button>`;
  el.innerHTML = `<h3>No mapa</h3>${TOG.map(([k, n]) => `<button class="sw" role="switch" aria-checked="${!!isOn(k)}" data-t="${k}">${n}</button>`).join('')}<button class="sw" role="switch" aria-checked="${!!ov.high}" data-t="high">Vento a 800 m de altura</button>
  <h3>Imagem de satélite</h3><div role="radiogroup" aria-label="Imagem de satélite">${Object.entries(IMAGES).map(([k, i]) => rd('i', k, S.image === k, i.name, i.note)).join('')}</div>
  <h3>Camada de cores</h3><div role="radiogroup" aria-label="Camada de cores">${rd('f', '', !S.field, 'Nenhuma', 'só o mapa')}${Object.entries(FIELDS).map(([k, i]) => rd('f', k, S.field === k, i.name, i.note)).join('')}</div>
  <h3><label for="op">Intensidade das cores</label></h3><input id="op" type="range" min="20" max="100" value="${field.opacity * 100}">`; el.scrollTop = y;
}
$('#layers').onclick = e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.t === 'high') { ov.high = !ov.high; ov.seed(); } else if (b.dataset.t) A.show(b.dataset.t, !isOn(b.dataset.t)); else if (b.dataset.i) return A.setImage(b.dataset.i); else if (b.dataset.f != null) { const k = b.dataset.f || null; A.setField(k); A.refresh?.(); } const s = e.target.closest('button').dataset; renderLayers(); for (const k in s) $(`#layers [data-${k}="${s[k]}"]`)?.focus({ preventScroll: true }); };
$('#layers').oninput = e => { if (e.target.id === 'op') { field.opacity = e.target.value / 100; map.triggerRepaint(); } };
$('#tools').innerHTML = `<button class="t" id="bl" aria-expanded="false" aria-controls="layers">${icon('camadas')}Camadas</button><div class="z"><button aria-label="Aproximar" id="zi">${icon('mais')}</button><button aria-label="Afastar" id="zo">${icon('menos')}</button><button aria-label="Voltar à visão geral" id="zh">${icon('casa')}</button></div>`;
const pop = v => { const l = $('#layers'); l.hidden = !v; $('#bl').setAttribute('aria-expanded', v); if (v) renderLayers(); };
$('#bl').onclick = () => pop($('#layers').hidden); $('#zi').onclick = () => map.zoomIn(); $('#zo').onclick = () => map.zoomOut(); $('#zh').onclick = () => A.home();
document.addEventListener('pointerdown', e => { if (!$('#layers').hidden && !e.target.closest('#layers,#bl')) pop(false); });

/* ---------- temas ---------- */
const DEF = { fogo: { fires: 1, smoke: 1, wind: 1, animals: 0 }, fumaca: { fires: 1, smoke: 1, wind: 1, field: 'pm' }, previsao: { fires: 0, smoke: 0, wind: 1, field: 'prob' }, animais: { animals: 1, sightings: 1 }, clima: { wind: 1, metar: 1, field: 'soil' } };
A.mode = async (m, fly = true) => {
  const prev = S.mode; S.mode = m; A.close(true); const d = DEF[m]; S.play = false; S.live = true; S.t = S.now; for (const [k] of TOG) A.show(k, !!d[k]); fires.dim = d.field ? .85 : 1; S.hot = null; ov.gfilter = null; ov.gsel = null; ov.arch = false; S.group = null;
  if ((d.field || null) !== S.field) { S.field = d.field || null; field.visible = false; } A.setField(S.field); $$('#modes button').forEach(b => b.setAttribute('aria-current', b.dataset.m === m)); A.panel(); if (fly && HOME[prev] !== HOME[m]) A.home(); paintTime(); if (!$('#layers').hidden) renderLayers(); history.replaceState(null, '', '#' + m);
};

/* ---------- dados ---------- */
const busy = {};
export async function load(k) {
  if (busy[k]) return; busy[k] = 1;
  try {
    if (k === 'fires') { const [f, e, st] = await Promise.all([bin('/api/fires.bin'), api('/api/events'), api('/api/state')]); D.fires = f; D.events = e.events; D.state = st; fires.set(f); A.refresh?.(); paintTime(); }
    else if (k === 'smoke') { D.smoke = await bin('/api/smoke.bin'); smoke.set(D.smoke); }
    else if (k === 'wind') { D.wind = await bin('/api/wind.bin'); ov.setWind(D.wind); }
    else if (k === 'state') { D.state = await api('/api/state'); A.status(); }
    else if (k === 'animals') { ov.data.animals = D.animals = await api('/api/animals'); A.refresh?.(); }
    else { const d = await api('/api/layers/' + k); D[k] = d; ov.data[{ animals_old: 'old' }[k] || k] = d; if (k === 'sightings') { const H = Array(30).fill(0); d.forEach(o => { const i = 29 - Math.floor((S.now - o.t) / 86400); if (i >= 0 && i < 30) H[i]++; }); D.sightDaily = H; A.refresh?.(); paintTime(); } if (k === 'sensors') ov.data.sensors = d.filter(s => !s.faulty); }
  } catch (e) { if (e.loading || e instanceof TypeError) setTimeout(() => load(k), 5000); else console.warn(k, e); } finally { busy[k] = 0; }
}
A.load = load;
function stream() {
  const es = new EventSource('/api/stream'), t = {}; const later = (k, ms = 800) => { clearTimeout(t[k]); t[k] = setTimeout(() => load(k), ms); };
  es.onmessage = e => { const m = JSON.parse(e.data);
    if (m.type === 'sightings') A.newSightings?.(m.items); if (m.type === 'forecast_progress') { D.progress = m; if (S.mode === 'previsao' && !D.fc) A.refresh?.(); }
    if (m.type !== 'update') return; const k = m.key; if (k === 'fires') { later('fires'); later('smoke', 2500); } else if (k === 'wind') { later('wind'); later('smoke', 2500); } else if (k === 'animals') later('animals'); else if (['sightings', 'metar', 'sensors', 'buoys', 'marine', 'deter'].includes(k) && (D[k] || k === 'sightings')) later(k);
    else { const s = { air: 'air', forecast: 'fc', risk: 'risk', wxfields: 'fields', daily: 'fields' }[k]; if (s) { delete D[s]; if (S.field && FIELDS[S.field].src === s) A.setField(S.field).then(() => A.refresh?.()); else if (S.mode === 'previsao' || S.mode === 'fumaca') A.refresh?.(); } } later('state', 1500);
  }; es.onopen = () => { S.online = true; A.status(); }; es.onerror = () => { S.online = false; A.status(); };
}

/* ---------- mapa: interação ---------- */
const tip = $('#tip'); let mv;
map.on('mousemove', e => { cancelAnimationFrame(mv); mv = requestAnimationFrame(() => { const h = ov.pick(e.point.x, e.point.y); ov.hover = h?.type === 'animal' ? h.o.id : null; map.getCanvas().style.cursor = h || nearFire(e.point, 9) >= 0 ? 'pointer' : 'crosshair'; const s = h && A.tip(h); tip.hidden = !s; if (s) { tip.innerHTML = s; const r = tip.getBoundingClientRect(); tip.style.left = Math.min(e.point.x + 16, innerWidth - r.width - 10) + 'px'; tip.style.top = clamp(e.point.y - r.height / 2, 8, innerHeight - r.height - 8) + 'px'; } }); });
map.on('mouseout', () => { tip.hidden = true; });
function nearFire(p, R = 12) { const d = D.fires; if (!d || !fires.visible) return -1; ov.view(); let b = -1, m = R * R; const T = (S.t - d.now) / 60; for (let i = 0; i < d.lon.length; i++) { if (d.sus[i]) continue; const age = d.age[i] + Math.min(T, 30); if (age < 0 || age > 1440) continue; const X = mx(d.lon[i]) * ov.z + ov.ox - p.x, Y = my(d.lat[i]) * ov.z + ov.oy - p.y, q = X * X + Y * Y; if (q < m) { m = q; b = d.cid[i]; } } return b; }
map.on('click', e => {
  tip.hidden = true; const h = ov.pick(e.point.x, e.point.y); if (h) { if (h.type === 'animal') return A.animal(h.o.id); if (h.type === 'fire') return A.event(h.o.id); if (h.type === 'sighting' && h.o.tid) return A.species(h.o.tid, h.o); if (h.type === 'old') return A.old(h.o); }
  if (S.mode !== 'fumaca' || map.getZoom() > 7) { const f = nearFire(e.point, mobile() ? 18 : 12); if (f >= 0) return A.event(f); } A.point(e.lngLat.lat, e.lngLat.lng);
});
addEventListener('keydown', e => { if (e.target.matches('input,select')) return; if (e.code === 'Space' && !e.target.matches('button,a')) { e.preventDefault(); A.toggle(); } if (e.key === 'Escape') { if (!$('#layers').hidden) { pop(false); $('#bl').focus(); } else A.close(); } });
addEventListener('resize', () => { map.resize(); paintTime(); });
new ResizeObserver(() => paintTime()).observe($('#track'));

/* isócronas */
A.iso = list => { const s = map.getSource('iso'); if (s) s.setData({ type: 'FeatureCollection', features: (list || []).flatMap(i => i.rings.map(r => ({ type: 'Feature', properties: { h: i.h }, geometry: { type: 'Polygon', coordinates: [r] } }))).reverse() }); A.isoHour(999); };
A.isoHour = h => { for (const l of ['iso-f', 'iso-l']) if (map.getLayer(l)) map.setFilter(l, ['<=', ['get', 'h'], h]); };

initPanels();
map.on('load', () => {
  map.addLayer(field, 'rios'); map.addLayer(smoke, 'n-rio'); map.addSource('iso', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } }); const col = ['interpolate', ['linear'], ['get', 'h'], 6, '#fff0c0', 24, '#ff9f36', 72, '#c23a28'];
  map.addLayer({ id: 'iso-f', type: 'fill', source: 'iso', paint: { 'fill-color': col, 'fill-opacity': .13 } }, 'n-rio'); map.addLayer({ id: 'iso-l', type: 'line', source: 'iso', paint: { 'line-color': col, 'line-width': 1.6 } }, 'n-rio'); map.addLayer(fires, 'n-rio');
  const m = location.hash.slice(1).split('/')[0]; A.mode(DEF[m] ? m : 'fogo'); load('fires'); load('wind'); load('smoke'); load('animals'); load('sightings'); load('state'); stream(); requestAnimationFrame(tick);
});
window.vigia = { S, D, A };
