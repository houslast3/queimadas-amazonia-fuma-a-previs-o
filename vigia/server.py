"""Servidor web do Vigia: páginas, dados binários para o mapa, análises sob demanda e fluxo ao vivo (SSE)."""
import asyncio, json, math, os, time
from contextlib import suppress
from datetime import datetime, timezone
import numpy as np
from aiohttp import web
from skimage import measure
from . import core
from .core import ROOT, SourceError, fetch_json, hub, km, loop_source, pack
from .models import danger, fauna, forecast, smoke, spread
from .sources import animals, fires, weather

OM = "https://api.open-meteo.com/v1/forecast"

# id, nome, grupo, site, função, intervalo (s), atraso inicial (s)
SOURCES = [
    ("inpe_focos", "INPE Programa Queimadas – focos", "Fogo", "https://terrabrasilis.dpi.inpe.br/queimadas/portal/", fires.refresh, 150, 0),
    ("vento", "Open-Meteo – vento 10 m e 925 hPa", "Clima", "https://open-meteo.com/", weather.wind, 6 * 3600, 0),
    ("ar", "Copernicus CAMS via Open-Meteo – PM2,5", "Ar", "https://atmosphere.copernicus.eu/", weather.air, 6 * 3600, 2),
    ("inpe_risco", "INPE – Risco de Fogo previsto", "Fogo", "https://dataserver-coids.inpe.br/queimadas/queimadas/riscofogo_meteorologia/", weather.risk, 6 * 3600, 25),
    ("metar", "METAR – estações de aeroportos", "Clima", "https://aviationweather.gov/", weather.metar, 300, 1),
    ("sensores", "Sensor.Community – sensores de PM", "Ar", "https://sensor.community/", weather.sensors, 300, 1),
    ("ocearch", "OCEARCH – tubarões e tartarugas", "Animais", "https://www.ocearch.org/tracker/", animals.ocearch, 300, 1),
    ("tamar", "Projeto Tamar – tartarugas-de-couro", "Animais", "https://telemetria.tamar.org.br/", animals.tamar, 3600, 2),
    ("ballenas", "Siguiendo Ballenas – baleias-francas", "Animais", "https://siguiendoballenas.org/", animals.ballenas, 1800, 3),
    ("movebank", "Movebank – aves com GPS", "Animais", "https://www.movebank.org/", animals.movebank, 6 * 3600, 30),
    ("jaguar", "Movebank Data Repository – onças (arquivo)", "Animais", "https://datarepository.movebank.org/", animals.jaguars, 5 * 86400, 12),
    ("inat", "iNaturalist – avistamentos", "Animais", "https://www.inaturalist.org/", animals.sightings, 300, 4),
    ("gbif", "GBIF – ocorrências de espécies", "Animais", "https://www.gbif.org/", None, 0, 0),
    ("clima_diario", "Open-Meteo – clima diário e evapotranspiração", "Clima", "https://open-meteo.com/", weather.daily, 12 * 3600, 6),
    ("mar", "Open-Meteo Marine – ondas, correntes, temperatura", "Mar", "https://open-meteo.com/en/docs/marine-weather-api", weather.marine, 3 * 3600, 8),
    ("boias", "NOAA NDBC – boias oceânicas (PIRATA)", "Mar", "https://www.ndbc.noaa.gov/", weather.buoys, 1200, 3),
    ("deter", "INPE DETER – alertas de desmatamento", "Terra", "https://terrabrasilis.dpi.inpe.br/", weather.deter, 6 * 3600, 5),
    ("enso", "NOAA CPC – El Niño / La Niña", "Clima", "https://www.cpc.ncep.noaa.gov/", weather.enso, 43200, 2),
    ("previsao", "Modelo Vigia – fogo em 7 dias", "Modelos", "", forecast.build, 12 * 3600, 20),
    ("gibs", "NASA GIBS – imagens GOES, VIIRS, SMAP", "Satélite", "https://worldview.earthdata.nasa.gov/", None, 0, 0),
]


def js(o, status=200):
    def d(v):
        if isinstance(v, np.generic):
            v = v.item()
            return None if isinstance(v, float) and not math.isfinite(v) else v
        if isinstance(v, np.ndarray):
            return v.tolist()
        raise TypeError(type(v))
    r = web.Response(text=json.dumps(o, ensure_ascii=False, default=d, separators=(",", ":")), content_type="application/json", status=status)
    r.enable_compression()
    return r


def bin_(b):
    r = web.Response(body=b, content_type="application/octet-stream")
    r.enable_compression()
    return r


R = web.RouteTableDef()


def need(k):
    v = hub.get(k)
    if v is None:
        raise web.HTTPServiceUnavailable(text=json.dumps(dict(erro="carregando", key=k)), content_type="application/json")
    return v


@R.get("/api/state")
async def state(rq):
    f = hub.get("fires")
    return js(dict(now=time.time(), versions=hub.version, sources=[hub.sources[s[0]] for s in SOURCES], summary=f["summary"] if f else None,
                   enso=hub.get("enso"), progress=forecast.progress))


@R.get("/api/fires.bin")
async def fires_bin(rq):
    f = need("fires")
    h = dict(now=f["now"] * 60, sats=f["sats"], biomas=fires.BIOMAS, geo=[int(s.startswith(("GOES", "MSG"))) for s in f["sats"]])
    return bin_(await asyncio.to_thread(pack, h, dict(lon=f["lon"].astype("f4"), lat=f["lat"].astype("f4"), age=(f["now"] - f["t"]).astype("i4"),
                                                    frp=f["frp"].astype("f4"), cid=f["cid"].astype("i4"), sat=f["sat"], bio=f["bio"], sus=f["sus"].astype("u1"))))


@R.get("/api/events")
async def events(rq):
    f = need("fires")
    return js(dict(summary=f["summary"], events=[fires.ev_json(e) for e in f["ev"].head(500).itertuples()]))


@R.get("/api/wind.bin")
async def wind_bin(rq):
    w = need("wind")
    q = lambda k: np.round(w[k] * 100).clip(-32000, 32000).astype("i2")
    k0 = max(0, int((time.time() - w["t"][0]) // 3600) - 50)
    return bin_(await asyncio.to_thread(pack, dict(t0=int(w["t"][k0]), lat0=float(w["lats"][0]), lon0=float(w["lons"][0]), g=weather.G),
                                        dict(u=q("u10m")[k0:], v=q("v10m")[k0:], ub=q("u925hPa")[k0:], vb=q("v925hPa")[k0:])))


@R.get("/api/air.bin")
async def air_bin(rq):
    a = need("air")
    return bin_(pack(dict(t0=int(a["t"][0]), lat0=float(a["lats"][0]), lon0=float(a["lons"][0]), g=weather.G),
                     dict(pm=np.nan_to_num(a["pm"] * 10, nan=0).clip(0, 32000).astype("i2"), aod=np.nan_to_num(a["aod"] * 1000, nan=0).clip(0, 32000).astype("i2"))))


_smoke = {}


@R.get("/api/smoke.bin")
async def smoke_bin(rq):
    k = (hub.version.get("fires"), hub.version.get("wind"))
    need("fires"), need("wind")
    if _smoke.get("k") != k:
        p = await asyncio.to_thread(smoke.plumes, hub.get("wind"), hub.get("fires"), time.time())
        _smoke.update(k=k, b=pack(dict(t0=p["t0"], life=p["life"], n=p["n"], mw=p["mw"]), dict(h=p["h"], q=p["q"], pos=p["pos"], ev=p["ev"])))
    return bin_(_smoke["b"])


@R.get("/api/forecast.bin")
async def fc_bin(rq):
    f = need("forecast")
    return bin_(pack({k: v for k, v in f.items() if k != "grid"} | dict(lat0=float(forecast.LA[0]), lon0=float(forecast.LO[0]), s=forecast.S), dict(p=f["grid"])))


@R.get("/api/risk.bin")
async def risk_bin(rq):
    r = need("risk")
    return bin_(pack(dict(lat0=float(r["lat"][-1]), lon0=float(r["lon"][0]), s=.2), dict(p=r["days"][:, ::-1])))


@R.get("/api/fields.bin")
async def fields_bin(rq):
    """Grade climática diária: água no solo, secura, FWI, chuva, temperatura, umidade."""
    f = hub.get("wxfields")
    dw = need("daily")
    if f is None:
        f = await asyncio.to_thread(forecast.weather_fields, dw)
        hub.data["wxfields"] = f
    s = slice(-39, None)
    q = lambda k, m: np.round(np.nan_to_num(f[k][s]) * m).clip(-32000, 32000).astype("i2")
    return bin_(pack(dict(day0=int(f["days"][s][0]), lat0=float(dw["lats"][0]), lon0=float(dw["lons"][0]), g=weather.DG),
                     dict(soil=q("soil", 10), pse=q("pse", 10), fwi=q("fwi", 10), rain=q("pr", 10), tx=q("tx", 10), rh=q("rh", 10))))


@R.get("/api/layers/{k}")
async def layers(rq):
    k = rq.match_info["k"]
    if k not in ("metar", "sensors", "buoys", "marine", "deter", "sightings", "animals_old", "enso"):
        raise web.HTTPNotFound()
    return js(need(k))


@R.get("/api/animals")
async def animals_(rq):
    out = []
    for a in need("animals"):
        p = a["pts"]
        cut = p[-1][0] - 120 * 86400
        r = [q for q in p if q[0] > cut]
        r = r[:-1][:: max(1, len(r) // 260)] + [p[-1]]
        d = sum(float(km(x[1], x[2], y[1], y[2])) for x, y in zip(p, p[1:]))
        out.append({k: v for k, v in a.items() if k != "pts"} | dict(n=len(p), first=int(p[0][0]), last=int(p[-1][0]), dist=round(d),
                                                                  track=[[int(q[0]), round(q[1], 3), round(q[2], 3)] for q in r]))
    out.sort(key=lambda a: -a["last"])
    return js(out)


@R.get("/api/animals/{id}")
async def animal_one(rq):
    a = next((a for a in need("animals") if a["id"] == rq.match_info["id"]), None)
    if not a:
        raise web.HTTPNotFound()
    p = a["pts"]
    q = p[:-1][:: max(1, len(p) // 2500)] + [p[-1]]
    return js({k: v for k, v in a.items() if k != "pts"} | dict(track=[[int(x[0]), round(x[1], 3), round(x[2], 3)] for x in q]))


@R.get("/api/species/search")
async def sp_search(rq):
    q = rq.query.get("q", "").strip()
    return js(await animals.search(q) if len(q) > 1 else [])


@R.get("/api/species/{id:\\d+}")
async def sp_one(rq):
    t0 = time.time()
    if "leve" in rq.query:
        return js(await animals.species(int(rq.match_info["id"]), route=False))
    r = await animals.species(int(rq.match_info["id"]))
    hub.source("gbif", state="ok", last_ok=time.time(), ms=int((time.time() - t0) * 1000), count=r["total"])
    return js(r)


def ll(rq):
    try:
        la, lo = float(rq.query["lat"]), float(rq.query["lon"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest(text="lat/lon")
    if not (-90 <= la <= 90 and -180 <= lo <= 180):
        raise web.HTTPBadRequest(text="lat/lon")
    return la, lo


@R.get("/api/origin")
async def origin(rq):
    la, lo = ll(rq)
    w, f = need("wind"), need("fires")
    if not (core.LAT0 <= la <= core.LAT1 and core.LON0 <= lo <= core.LON1):
        raise web.HTTPBadRequest(text=json.dumps(dict(erro="Fora da área com vento calculado (América do Sul tropical).")), content_type="application/json")
    t = float(rq.query.get("t", time.time()))
    t = min(max(t, w["t"][0] + 7 * 3600), w["t"][-1])
    r = await asyncio.to_thread(smoke.origin, w, f, la, lo, t)
    ev = r.pop("ev")
    r["sources"] = [dict(fires.ev_json(next(ev.iloc[[s["i"]]].itertuples())), share=round(s["share"], 3), hours=round(s["hours"], 1),
                         km=round(float(km(la, lo, ev.lat.iloc[s["i"]], ev.lon.iloc[s["i"]])))) for s in r["sources"]]
    a = hub.get("air")
    if a:
        i = int(np.clip((t - a["t"][0]) // 3600, 0, len(a["t"]) - 1))
        y, x = (la - a["lats"][0]) / weather.G, (lo - a["lons"][0]) / weather.G
        r["pm"] = round(float(a["pm"][i, int(round(y)), int(round(x))]), 1)
    return js(r | dict(lat=la, lon=lo, t=t))


DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


@R.get("/api/point")
async def point(rq):
    la, lo = ll(rq)
    k = (round(la * 20) / 20, round(lo * 20) / 20)
    p = dict(latitude=k[0], longitude=k[1])
    jobs = dict(
        wx=fetch_json(OM, p | dict(current="temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m,wind_gusts_10m,surface_pressure,cloud_cover",
                                   hourly="wind_speed_10m,wind_direction_10m", daily="temperature_2m_max,relative_humidity_2m_min,wind_speed_10m_max,precipitation_sum,et0_fao_evapotranspiration",
                                   past_days=92, forecast_days=10, wind_speed_unit="ms", timezone="America/Sao_Paulo", timeformat="unixtime"), ttl=1800),
        soil=fetch_json(OM, p | dict(hourly="soil_moisture_0_to_7cm,soil_moisture_7_to_28cm,soil_moisture_28_to_100cm,soil_temperature_0_to_7cm", models="ecmwf_ifs025",
                                     past_days=1, forecast_days=1, timeformat="unixtime"), ttl=3600),
        air=fetch_json("https://air-quality-api.open-meteo.com/v1/air-quality", p | dict(current="pm2_5,pm10,carbon_monoxide,ozone,nitrogen_dioxide,aerosol_optical_depth",
                                                                                       hourly="pm2_5", past_days=3, forecast_days=3, timeformat="unixtime"), ttl=1800),
        river=fetch_json("https://flood-api.open-meteo.com/v1/flood", p | dict(daily="river_discharge,river_discharge_mean", past_days=60, forecast_days=30), ttl=43200),
        sg=fetch_json("https://rest.isric.org/soilgrids/v2.0/properties/query", [("lon", k[1]), ("lat", k[0]), ("value", "mean"), ("depth", "15-30cm")] +
                      [("property", x) for x in ("clay", "sand", "soc", "wv0033", "wv1500")], ttl=11 * 86400, timeout=9, retries=0),
        life=fetch_json("https://api.gbif.org/v1/occurrence/search", dict(geoDistance=f"{k[0]},{k[1]},50km", facet=["classKey"], facetLimit=30, limit=0), ttl=5 * 86400))
    vals = dict(zip(jobs, await asyncio.gather(*jobs.values(), return_exceptions=True)))
    ok = {a: b for a, b in vals.items() if not isinstance(b, Exception)}
    out = dict(lat=la, lon=lo)
    if "wx" not in ok:
        raise web.HTTPBadGateway(text=json.dumps(dict(erro=f"Clima indisponível agora: {vals['wx']}")), content_type="application/json")
    wx = ok["wx"]
    out["current"] = wx["current"] | dict(elev=wx.get("elevation"))
    # vento histórico por dia da semana (92 dias)
    t = np.array(wx["hourly"]["time"], "i8")
    s = np.array([np.nan if v is None else v for v in wx["hourly"]["wind_speed_10m"]], float)
    d = np.radians(np.array([np.nan if v is None else v for v in wx["hourly"]["wind_direction_10m"]], float))
    past = (t < time.time()) & np.isfinite(s) & np.isfinite(d)
    loc = t - 3 * 3600
    dow = ((loc // 86400) + 3) % 7
    u, v = np.sin(d) * s, np.cos(d) * s
    week = []
    for i in range(7):
        m = past & (dow == i)
        U, V = u[m].mean(), v[m].mean()
        rose = np.bincount(((np.degrees(d[m]) + 22.5) // 45 % 8).astype(int), minlength=8) / max(m.sum(), 1)
        week.append(dict(d=DIAS[i], **{"from": round(float(np.degrees(np.arctan2(U, V)) % 360))}, spd=round(float(s[m].mean()), 1),
                         steady=round(float(np.hypot(U, V) / max(s[m].mean(), .01)), 2), rose=np.round(rose, 3).tolist()))
    out["week"], out["today"] = week, int(((time.time() - 3 * 3600) // 86400 + 3) % 7)
    # água no solo
    dd = wx["daily"]
    n = lambda k_: np.array([0 if v is None else v for v in dd[k_]], float)
    fc, wp, tex = .32, .18, None
    sg = ok.get("sg")
    if sg:
        g = {l["name"]: l["depths"][0]["values"].get("mean") for l in sg["properties"]["layers"]}
        if g.get("clay") is not None:
            tex = dict(clay=g["clay"] / 10, sand=g["sand"] / 10, soc=(g.get("soc") or 0) / 10)
        if g.get("wv0033") and g.get("wv1500"):
            fc, wp = g["wv0033"] / 1000, g["wv1500"] / 1000
    b = danger.bucket(n("precipitation_sum"), n("et0_fao_evapotranspiration"), fc, max(min(wp, fc - .04), .02))
    day = [int(x) for x in dd["time"]]
    pr, i0 = n("precipitation_sum"), 92
    ps = danger.pse(pr[:i0])
    out["soil"] = dict(day=day, pct=np.round(b["pct"], 1).tolist(), rain=pr.round(1).tolist(), taw=round(b["taw"]), today=i0, texture=tex, fc=fc, wp=wp,
                       kept=round(float(b["pct"][i0]) / 100 * b["taw"]), rain30=round(float(pr[i0 - 30:i0].sum())), dry=int(next((j for j, x in enumerate(pr[:i0][::-1]) if x >= 1), 92)))
    if "soil" in ok:
        h = ok["soil"]["hourly"]
        i = int(np.clip((time.time() - h["time"][0]) // 3600, 0, len(h["time"]) - 1))
        out["soil"]["layers"] = [[a_, h[b_][i]] for a_, b_ in (("0–7 cm", "soil_moisture_0_to_7cm"), ("7–28 cm", "soil_moisture_7_to_28cm"), ("28–100 cm", "soil_moisture_28_to_100cm")) if h.get(b_)]
        out["soil"]["temp"] = (h.get("soil_temperature_0_to_7cm") or [None] * (i + 1))[i]
    tx, rh, ws = n("temperature_2m_max"), n("relative_humidity_2m_min"), n("wind_speed_10m_max") * 3.6
    mon = [datetime.fromtimestamp(x, timezone.utc).month for x in day]
    f = danger.fwi(tx[:, None], rh[:, None], ws[:, None], pr[:, None], mon, np.array([la]))
    out["danger"] = dict(fwi=np.round(f["fwi"][i0:, 0], 1).tolist(), pse=round(float(ps)), rf={k_: round(float(danger.rf_inpe(ps, A, tx[i0], rh[i0])), 2) for k_, A in
                         (("Floresta", 1.5), ("Cerrado", 3.), ("Lavoura", 4.), ("Pasto", 6.))}, tx=tx[i0:].tolist(), rh=rh[i0:].tolist(), day=day[i0:])
    if "air" in ok:
        out["air"] = ok["air"]["current"] | dict(t=ok["air"]["hourly"]["time"], series=ok["air"]["hourly"]["pm2_5"])
    if "river" in ok and ok["river"].get("daily"):
        q = ok["river"]["daily"]
        if (q["river_discharge"][60] or 0) > 20:
            out["river"] = dict(now=q["river_discharge"][60], mean=(q.get("river_discharge_mean") or [None] * 61)[60], series=q["river_discharge"], today=60)
    if "life" in ok:
        nm = {"212": "Aves", "359": "Mamíferos", "131": "Anfíbios", "11592253": "Répteis", "11418114": "Répteis", "11493978": "Répteis", "216": "Insetos", "220": "Plantas com flor", "196": "Gramíneas e afins", "7228684": "Samambaias"}
        L = {}
        for c in ok["life"]["facets"][0]["counts"] if ok["life"].get("facets") else []:
            if c["name"] in nm:
                L[nm[c["name"]]] = L.get(nm[c["name"]], 0) + c["count"]
        out["life"] = sorted(L.items(), key=lambda x: -x[1])
        hub.source("gbif", state="ok", last_ok=time.time(), count=ok["life"]["count"])
    r = hub.get("risk")
    if r is not None:
        i, j = int(round((r["lat"][0] - la) / .2)), int(round((lo - r["lon"][0]) / .2))
        if 0 <= i < len(r["lat"]) and 0 <= j < len(r["lon"]) and r["days"][0, i, j] < 255:
            out["danger"]["inpe"] = [round(int(x) / 200, 2) for x in r["days"][:, i, j]]
    fo = hub.get("forecast")
    if fo:
        i, j = int((la + 34) / .25), int((lo + 74.5) / .25)
        if 0 <= i < forecast.NY and 0 <= j < forecast.NX and fo["grid"][0, i, j] < 255:
            out["danger"]["prob"] = [round((int(x) / 250) ** 2, 3) for x in fo["grid"][:, i, j]]
    fr = hub.get("fires")
    if fr:
        e = fr["ev"][(fr["ev"].t1 > fr["now"] - 1440) & ~fr["ev"].sus]
        ds = km(la, lo, e.lat.to_numpy(), e.lon.to_numpy())
        o = np.argsort(ds)[:4]
        out["near"] = [fires.ev_json(next(e.iloc[[q]].itertuples())) | dict(km=round(float(ds[q]))) for q in o]
        out["near100"] = int((ds < 100).sum())
    m = hub.get("metar")
    if m:
        best = min(m, key=lambda z: km(la, lo, z["lat"], z["lon"]))
        out["station"] = best | dict(km=round(float(km(la, lo, best["lat"], best["lon"]))))
    out["missing"] = [k_ for k_, v_ in vals.items() if isinstance(v_, Exception)]
    return js(out)


@R.get("/api/event/{id}")
async def event(rq):
    f = need("fires")
    e = f["ev"][f["ev"].c == int(rq.match_info["id"])]
    if not len(e):
        raise web.HTTPNotFound(text=json.dumps(dict(erro="Este incêndio saiu da lista na última atualização.")), content_type="application/json")
    e = next(e.itertuples())
    fuel = rq.query.get("fuel") or {0: "derrubada", 2: "floresta"}.get(int(e.b), "cerrado" if int(e.b) in (1, 3) else "pasto")
    if fuel not in spread.FUEL:
        raise web.HTTPBadRequest()
    k = (round(e.lat * 10) / 10, round(e.lon * 10) / 10)
    HR = 72
    wx, sp = await asyncio.gather(
        fetch_json(OM, dict(latitude=k[0], longitude=k[1], hourly="temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m", past_days=1, forecast_days=5,
                            wind_speed_unit="ms", timeformat="unixtime"), ttl=3600),
        fetch_json("https://api.inaturalist.org/v1/observations/species_counts", dict(lat=k[0], lng=k[1], radius=75, locale="pt-BR", preferred_place_id=6878, per_page=200, quality_grade="research"), ttl=86400),
        return_exceptions=True)
    if isinstance(wx, Exception):
        raise web.HTTPBadGateway(text=json.dumps(dict(erro=f"Clima indisponível agora: {wx}")), content_type="application/json")
    h = wx["hourly"]
    i0 = int(np.clip((time.time() - h["time"][0]) // 3600, 0, len(h["time"]) - HR - 1))
    g = lambda n_: np.array([0 if v is None else v for v in h[n_][max(0, i0 - 12):i0 + HR]], float)
    T, Hm, Pr, U = g("temperature_2m"), g("relative_humidity_2m"), g("precipitation"), g("wind_speed_10m")
    Dr = np.radians(270 - g("wind_direction_10m"))
    m = f["cid"] == e.c
    la, lo = f["lat"][m], f["lon"][m]
    kx = 111.2 * math.cos(math.radians(e.lat))
    x, y = (lo - e.lon) * kx, (la - e.lat) * 111.2
    span = max(np.ptp(x), np.ptp(y), 1) / 2

    def calc():
        # reduz sementes para no máximo 300 e escolhe o tamanho da grade conforme a velocidade esperada
        s = list({(round(a, 1), round(b, 1)) for a, b in zip(x, y)})[:300]
        r0 = max(spread.rothermel(fuel, float(spread.moisture(a, b)), c)[0] for a, b, c in zip(T[12:], Hm[12:], U[12:])) * 60 / 1000
        L = float(np.clip(span * 1.3 + r0 * 9, span + 2, 90))
        pre = 0.
        for v in Pr[:12]:
            pre = pre * .82 + v
        P2 = Pr[12:].copy()
        P2[0] += pre
        A, dx, ros = spread.arrival(fuel, s, L, HR, T[12:], Hm[12:], U[12:], Dr[12:], P2)
        iso = []
        for hh in (6, 12, 24, 48, 72):
            B = np.pad(np.where(np.isfinite(A), A, 999.), 1, constant_values=999.)
            area = float((A <= hh).sum() * dx * dx)
            rings = []
            for c in measure.find_contours(B, hh - .01):
                if len(c) > 6:
                    c = c[:: max(1, len(c) // 160)]
                    pts = [[round(e.lon + ((q[1] - 1) * dx - L) / kx, 4), round(e.lat + ((q[0] - 1) * dx - L) / 111.2, 4)] for q in c]
                    rings.append(pts + [pts[0]])
            rings.sort(key=len, reverse=True)
            iso.append(dict(h=hh, km2=round(area, 1), rings=rings[:14]))
        return iso, ros, float((A <= .01).sum() * dx * dx)
    iso, ros, area0 = await asyncio.to_thread(calc)
    mx = [float(spread.moisture(a, b)) for a, b in zip(T[12:], Hm[12:])]
    j = int(np.argmax(ros))
    R0, I0 = spread.rothermel(fuel, mx[j], U[12 + j])
    severe = I0 > 2000 or (fuel in ("floresta", "derrubada") and e.frp_max > 400)
    peak = max(ros)
    out = dict(ev=fires.ev_json(e), fuel=fuel, fuels={k_: dict(nome=v["nome"], ref=v["ref"]) for k_, v in spread.FUEL.items()}, iso=iso, area0=round(area0, 1),
               ros=[round(r, 3) for r in ros], ros_peak=round(peak, 3), intensity=round(I0), severe=bool(severe), t0=h["time"][i0],
               wx=dict(T=T[12:].tolist(), H=Hm[12:].tolist(), P=Pr[12:].tolist(), U=U[12:].tolist(), D=np.round((270 - np.degrees(Dr[12:])) % 360).tolist()),
               frp=_frp_series(f, m))
    if isinstance(sp, Exception):
        out["fauna_erro"] = str(sp)
        out["fauna"] = []
    else:
        L = []
        cl = {3: "Aves", 40151: "Mammalia", 26036: "Reptilia", 20978: "Amphibia"}
        for r in sp["results"]:
            t = r["taxon"]
            c = cl.get(t.get("iconic_taxon_id"))
            if not c or t.get("rank") != "species":
                continue
            a = fauna.assess(t["name"].split()[0], c, peak, severe)
            L.append(a | dict(id=t["id"], sp=t["name"], pt=t.get("preferred_common_name") or t["name"], n=r["count"], img=(t.get("default_photo") or {}).get("square_url"),
                              th=(t.get("conservation_status") or {}).get("status")))
        L.sort(key=lambda z: (z["surv"], -z["n"]))
        G = {}
        for z in L:
            G.setdefault(z["cls"], []).append(z)
        out["groups"] = [dict(cls=k_, n=len(v), surv=round(float(np.mean([z["surv"] for z in v])), 1), lo=round(float(np.mean([100 - z["mort_hi"] for z in v])), 1),
                              hi=round(float(np.mean([100 - z["mort_lo"] for z in v])), 1), dist=round(float(np.median([z["dist"] for z in v])), 2),
                              vsus=round(float(np.median([z["vsus"] for z in v])), 2)) for k_, v in G.items()]
        out["fauna"] = L[:60]
    return js(out)


def _frp_series(f, m):
    b = {}
    for t, p, s in zip(f["t"][m], f["frp"][m], f["sat"][m]):
        b[(int(t), int(s))] = b.get((int(t), int(s)), 0) + p
    return [[k[0] * 60, round(v, 1), f["sats"][k[1]]] for k, v in sorted(b.items())][-150:]


@R.get("/api/stream")
async def stream(rq):
    r = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    await r.prepare(rq)
    q = asyncio.Queue()
    hub.subs.add(q)
    try:
        await r.write(b"retry: 4000\n\n")
        while True:
            try:
                m = await asyncio.wait_for(q.get(), 20)
                await r.write(f"data: {json.dumps(m, ensure_ascii=False, default=str)}\n\n".encode())
            except asyncio.TimeoutError:
                await r.write(b": vivo\n\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        hub.subs.discard(q)
    return r


@R.get("/")
async def index(rq):
    return web.FileResponse(ROOT / "static" / "index.html", headers={"Cache-Control": "no-cache"})


@web.middleware
async def errors(rq, handler):
    try:
        r = await handler(rq)
        if rq.path.startswith("/static/") and "vendor" not in rq.path:
            r.headers["Cache-Control"] = "no-cache"
        return r
    except web.HTTPException:
        raise
    except SourceError as e:
        return js(dict(erro=f"Fonte externa indisponível: {e}"), 502)
    except (ConnectionResetError, asyncio.CancelledError):
        raise
    except Exception:
        core.log.exception("erro em %s", rq.path)
        return js(dict(erro="Falha interna ao calcular. Veja o terminal do servidor."), 500)


async def background(app):
    for sid, name, grp, url, fn, every, delay in SOURCES:
        hub.source(sid, name=name, group=grp, url=url, every=every, state="aguardando" if fn else "sob demanda")
    core.prune_cache()
    tasks = [asyncio.create_task(loop_source(s[0], s[4], s[5], s[6], retry=900 if s[0] == "movebank" else 45)) for s in SOURCES if s[4]]

    async def warm():        # esforço de observação por classe: demora na 1a vez, depois fica em cache
        await asyncio.sleep(90)
        for c in (212, 359):
            with suppress(SourceError):
                await animals._bands(c)
    tasks.append(asyncio.create_task(warm()))
    yield
    for t in tasks:
        t.cancel()
    with suppress(asyncio.CancelledError):
        await asyncio.gather(*tasks, return_exceptions=True)
    await core.close()


def main():
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    app = web.Application(middlewares=[errors])
    app.add_routes(R)
    app.router.add_static("/static", ROOT / "static")
    app.cleanup_ctx.append(background)
    port = int(os.environ.get("PORT", 8000))
    print(f"\n  Vigia no ar: http://localhost:{port}\n")
    web.run_app(app, host="0.0.0.0", port=port, print=None)
