/* Campos em grade (cores, escala e origem) e imagens de satélite da NASA GIBS. */
const c = (...s) => s.map(([p, h, a]) => [p, [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16), a]]);
const HOT = c([0, '3a2a1c', 0], [.12, '6b3d1f', .35], [.35, 'b8571f', .68], [.6, 'e8842c', .82], [.8, 'ffc05a', .9], [1, 'fff0c8', .95]);
const WET = c([0, 'b5562b', .8], [.25, 'c99a55', .65], [.5, '8f9a78', .5], [.75, '3f7f8f', .65], [1, '2b5f97', .85]);
const RAIN = c([0, '20303a', 0], [.08, '3b6478', .45], [.4, '4c93b5', .75], [.7, '86c9d8', .85], [1, 'e8fbff', .95]);
const TEMP = c([0, '3a5f8c', .7], [.35, '6fa08c', .6], [.6, 'dcb45c', .65], [.8, 'e07a35', .78], [1, 'a92b2b', .88]);
const AIR = c([0, '4c5a4e', 0], [.12, '6e8a6e', .18], [.28, 'c9b458', .5], [.5, 'e08a3c', .68], [.75, 'c4452f', .8], [1, '7a2140', .9]);
const RISK = c([0, '35503f', .1], [.15, '4f7b52', .3], [.4, 'c9b458', .5], [.7, 'e2802f', .72], [.95, 'c93a28', .86], [1, 'c93a28', .86]);
export const FIELDS = {
  pm: { name: 'Poluição do ar (PM2,5)', short: 'PM2,5', unit: 'µg/m³', src: 'air', k: 'pm', to: v => Math.sqrt(v / 10 / 150), from: x => x * x * 150, pal: AIR, ticks: ['0', '15', '55', '150'], note: 'Copernicus CAMS, por hora', at: [0, .316, .605, 1] },
  prob: { land: 1, name: 'Chance de fogo (modelo Vigia)', short: 'Chance de fogo', unit: '', src: 'fc', k: 'p', raw: 250, from: x => x * x, pal: HOT, ticks: ['0%', '25%', '50%', '100%'], at: [0, .5, .707, 1], note: 'Estimativa por célula de 28 km' },
  risk: { land: 1, name: 'Risco de Fogo (INPE)', short: 'Risco de Fogo', unit: '', src: 'risk', k: 'p', raw: 200, from: x => x, pal: RISK, ticks: ['mínimo', 'médio', 'crítico'], at: [0, .5, 1], note: 'INPE Programa Queimadas, hoje e mais 3 dias' },
  soil: { land: 1, name: 'Água no solo', short: 'Água no solo', unit: '%', src: 'fields', k: 'soil', max: 100, pal: WET, ticks: ['seco', '50%', 'cheio'], at: [0, .5, 1], note: 'Balanço de chuva e evapotranspiração (FAO-56)' },
  pse: { land: 1, name: 'Dias de secura (PSE)', short: 'Secura', unit: 'dias', src: 'fields', k: 'pse', max: 105, pal: HOT, ticks: ['0', '50', '105 dias'], at: [0, .48, 1], note: 'Índice do INPE sobre 120 dias de chuva' },
  fwi: { land: 1, name: 'Perigo pelo clima (FWI)', short: 'FWI', unit: '', src: 'fields', k: 'fwi', max: 60, pal: HOT, ticks: ['0', '30', '60+'], at: [0, .5, 1], note: 'Índice canadense FWI, calculado aqui' },
  rain: { name: 'Chuva do dia', short: 'Chuva', unit: 'mm', src: 'fields', k: 'rain', to: v => Math.sqrt(v / 10 / 60), from: x => x * x * 60, pal: RAIN, ticks: ['0', '15', '60 mm'], at: [0, .5, 1], note: 'Open-Meteo, total diário' },
  tx: { name: 'Temperatura máxima', short: 'Máxima', unit: '°C', src: 'fields', k: 'tx', to: v => (v / 10 - 14) / 28, from: x => 14 + x * 28, pal: TEMP, ticks: ['14', '28', '42 °C'], at: [0, .5, 1], note: 'Open-Meteo, por dia' },
  rh: { name: 'Umidade mínima do ar', short: 'Umidade', unit: '%', src: 'fields', k: 'rh', max: 100, pal: WET, ticks: ['0', '50', '100%'], at: [0, .5, 1], note: 'Open-Meteo, por dia' },
};
export function buildField(f, d) {
  const [n, h, w] = d[f.k].shape, a = d[f.k], o = new Uint8Array(a.length); let lo = d.lon0, la = d.lat0, s = d.g || d.s;
  if (f.raw) for (let i = 0; i < a.length; i++) o[i] = a[i] === 255 ? 255 : Math.min(254, a[i] / f.raw * 254);
  else { const to = f.to || (v => v / 10 / f.max); for (let i = 0; i < a.length; i++) o[i] = Math.max(0, Math.min(254, to(Math.max(a[i], 0)) * 254)); }
  return { n, h, w, lon0: lo, lat0: la, dx: s, dy: s, frames: o, pal: f.pal };
}
export const frameAt = (f, d, t) => f.src === 'air' ? (t - d.t0) / 3600 : f.src === 'fc' ? t / 86400 - d.first - .5 : f.src === 'risk' ? (t - Math.floor(Date.now() / 864e5) * 86400) / 86400 - .5 : t / 86400 - d.day0 - .5;
export const css = p => `linear-gradient(90deg,${p.map(([x, [r, g, b, a]]) => `rgba(${r},${g},${b},${Math.max(a, .12)}) ${x * 100}%`).join(',')})`;

export const IMAGES = {
  mapa: { name: 'Mapa escuro', note: 'sem imagem' },
  geocolor: { name: 'Satélite agora', note: 'GOES-19, a cada 10 min', id: 'GOES-East_ABI_GeoColor', l: 7, x: 'png', time: 'min', o: 1 },
  firetemp: { name: 'Calor do fogo', note: 'GOES-19, a cada 10 min', id: 'GOES-East_ABI_FireTemp', l: 7, x: 'png', time: 'min', o: 1 },
  cores: { name: 'Cores reais em detalhe', note: 'VIIRS, diário, 250 m', id: 'VIIRS_NOAA20_CorrectedReflectance_TrueColor', l: 9, x: 'jpg', time: 'day', o: 1 },
  aerossol: { name: 'Fumaça na coluna de ar', note: 'OMPS, diário', id: 'OMPS_NOAA21_NadirMapper_AerosolIndex_380', l: 6, x: 'png', o: .85 },
  aod: { name: 'Espessura de aerossóis', note: 'MODIS MAIAC, diário', id: 'MODIS_Combined_MAIAC_L2G_AerosolOpticalDepth', l: 7, x: 'png', o: .85 },
  chuva: { name: 'Chuva por satélite', note: 'GPM IMERG, 30 min', id: 'IMERG_Precipitation_Rate_30min', l: 6, x: 'png', o: .85 },
  solo: { name: 'Umidade do solo', note: 'SMAP, atraso de 3 dias', id: 'SMAP_L4_Analyzed_Root_Zone_Soil_Moisture', l: 6, x: 'png', o: .8 },
  flora: { name: 'Verde da vegetação', note: 'NDVI MODIS, 8 dias', id: 'MODIS_Terra_NDVI_8Day', l: 9, x: 'png', o: .85 },
  mar: { name: 'Temperatura do mar', note: 'MUR, diário', id: 'GHRSST_L4_MUR_Sea_Surface_Temperature', l: 7, x: 'png', o: .85 },
  clorofila: { name: 'Clorofila no mar', note: 'PACE, diário', id: 'OCI_PACE_Chlorophyll_a', l: 7, x: 'png', o: .9 },
};
export const CITIES = [['Manaus', -3.1, -60.02], ['Belém', -1.45, -48.49], ['Porto Velho', -8.76, -63.9], ['Rio Branco', -9.97, -67.81], ['Santarém', -2.44, -54.71], ['Macapá', .03, -51.07], ['Boa Vista', 2.82, -60.67], ['Altamira', -3.2, -52.21], ['Marabá', -5.37, -49.12], ['São Luís', -2.53, -44.3], ['Imperatriz', -5.52, -47.48], ['Palmas', -10.18, -48.33], ['Cuiabá', -15.6, -56.1], ['Sinop', -11.86, -55.5], ['Tefé', -3.35, -64.71], ['Natal', -5.79, -35.21], ['Brasília', -15.79, -47.88], ['São Paulo', -23.55, -46.63]];
