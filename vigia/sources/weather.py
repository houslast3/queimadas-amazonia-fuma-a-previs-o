"""Vento, ar, clima diário, mar: Open-Meteo (GFS/ECMWF/CAMS) sem chave. Estações reais: METAR, Sensor.Community, NDBC."""
import asyncio, time
from collections import defaultdict
import numpy as np
from ..core import DATA, SourceError, fetch, fetch_json, hub, LAT0, LAT1, LON0, LON1

G = 2.5
LATS = np.arange(LAT0, LAT1 + .1, G)
LONS = np.arange(LON0, LON1 + .1, G)
DG = 3.0
DLATS = np.arange(-34, 8.1, DG)
DLONS = np.arange(-76, -33.9, DG)
_gate = asyncio.Lock()
_budget = []  # (instante, peso) para respeitar o limite por minuto do Open-Meteo


async def _pace(w):
    async with _gate:
        while True:
            now = time.time()
            _budget[:] = [b for b in _budget if now - b[0] < 61]
            if sum(b[1] for b in _budget) + w <= 560 or not _budget:
                _budget.append((now, w))
                return
            await asyncio.sleep(max(.5, 61 - (now - _budget[0][0])))


async def om_grid(url, lats, lons, ttl, weight=1.0, batch=100, **params):
    """Consulta uma grade em lotes. Devolve lista de respostas na ordem (lat, lon)."""
    la, lo = np.meshgrid(lats, lons, indexing="ij")
    la, lo = la.ravel(), lo.ravel()
    out = []
    for i in range(0, len(la), batch):
        p = dict(latitude=",".join(f"{v:g}" for v in la[i:i + batch]),
                 longitude=",".join(f"{v:g}" for v in lo[i:i + batch]), timeformat="unixtime", **params)
        from ..core import _path
        import json
        c = _path("GET" + url + json.dumps(p, sort_keys=True, default=str) + "None")
        if not (c.exists() and time.time() - c.stat().st_mtime < ttl):
            await _pace(len(la[i:i + batch]) * weight)
        r = await fetch_json(url, p, ttl=ttl)
        out += r if isinstance(r, list) else [r]
    return out


def _cube(res, var, ny, nx, sec="hourly"):
    a = np.array([[np.nan if v is None else v for v in r[sec][var]] for r in res], "f4")
    return a.T.reshape(-1, ny, nx)


async def wind():
    r = await om_grid("https://api.open-meteo.com/v1/forecast", LATS, LONS, 6 * 3600 - 60,
                      hourly="wind_speed_10m,wind_direction_10m,wind_speed_925hPa,wind_direction_925hPa,boundary_layer_height",
                      past_days=3, forecast_days=5, wind_speed_unit="ms")
    ny, nx = len(LATS), len(LONS)
    t = np.array(r[0]["hourly"]["time"], "i8")
    o = {}
    for lev in ("10m", "925hPa"):
        s = _cube(r, f"wind_speed_{lev}", ny, nx)
        a = np.radians(_cube(r, f"wind_direction_{lev}", ny, nx))
        o["u" + lev] = np.nan_to_num(-s * np.sin(a))
        o["v" + lev] = np.nan_to_num(-s * np.cos(a))
    hub.put("wind", dict(t=t, lats=LATS, lons=LONS, pbl=np.nan_to_num(_cube(r, "boundary_layer_height", ny, nx), nan=500), **o))
    return dict(count=ny * nx, data_time=time.time())


async def air():
    r = await om_grid("https://air-quality-api.open-meteo.com/v1/air-quality", LATS, LONS, 6 * 3600 - 60,
                      hourly="pm2_5,aerosol_optical_depth,carbon_monoxide", past_days=2, forecast_days=4)
    ny, nx = len(LATS), len(LONS)
    hub.put("air", dict(t=np.array(r[0]["hourly"]["time"], "i8"), lats=LATS, lons=LONS,
                        pm=_cube(r, "pm2_5", ny, nx), aod=_cube(r, "aerosol_optical_depth", ny, nx),
                        co=_cube(r, "carbon_monoxide", ny, nx)))
    return dict(count=ny * nx, data_time=time.time())


async def daily():
    r = await om_grid("https://api.open-meteo.com/v1/forecast", DLATS, DLONS, 20 * 3600, weight=5, batch=75,
                      daily="temperature_2m_max,relative_humidity_2m_min,wind_speed_10m_max,precipitation_sum,et0_fao_evapotranspiration",
                      past_days=60, forecast_days=9, timezone="GMT")
    ny, nx = len(DLATS), len(DLONS)
    c = lambda v: _cube(r, v, ny, nx, "daily")
    hub.put("daily", dict(day=np.array(r[0]["daily"]["time"], "i8") // 86400, lats=DLATS, lons=DLONS,
                          tx=c("temperature_2m_max"), rh=c("relative_humidity_2m_min"), ws=c("wind_speed_10m_max"),
                          pr=c("precipitation_sum"), et0=c("et0_fao_evapotranspiration")))
    return dict(count=ny * nx * len(r[0]["daily"]["time"]), data_time=time.time())


async def marine():
    la = np.arange(-38, 10, 4.0)
    lo = np.arange(-54, -24, 4.0)
    r = await om_grid("https://marine-api.open-meteo.com/v1/marine", la, lo, 3 * 3600,
                      current="wave_height,wave_direction,wave_period,sea_surface_temperature,ocean_current_velocity,ocean_current_direction")
    pts = []
    for x in r:
        c = x.get("current") or {}
        if c.get("wave_height") is None and c.get("sea_surface_temperature") is None:
            continue
        pts.append(dict(lat=x["latitude"], lon=x["longitude"], wave=c.get("wave_height"), wdir=c.get("wave_direction"),
                        period=c.get("wave_period"), sst=c.get("sea_surface_temperature"),
                        cur=c.get("ocean_current_velocity"), cdir=c.get("ocean_current_direction"), t=c.get("time")))
    hub.put("marine", pts)
    return dict(count=len(pts), data_time=max(p["t"] for p in pts) if pts else None)


async def metar():
    r = await fetch_json("https://aviationweather.gov/api/data/metar",
                         dict(bbox=f"{LAT0},{LON0},{LAT1},{LON1}", format="json", hours=2), ttl=240)
    best = {}
    for m in r:
        k = m.get("icaoId")
        if k and (k not in best or m["obsTime"] > best[k]["obsTime"]):
            best[k] = m
    out = []
    for m in best.values():
        T, D = m.get("temp"), m.get("dewp")
        rh = None
        if T is not None and D is not None:
            rh = round(100 * np.exp(17.625 * D / (243.04 + D)) / np.exp(17.625 * T / (243.04 + T)))
        wx = m.get("wxString") or ""
        vis = m.get("visib")
        try:
            vis = round(float(str(vis).replace("+", "")) * 1.609, 1)
        except ValueError:
            vis = None
        wd = m.get("wdir")
        out.append(dict(id=m["icaoId"], name=(m.get("name") or m["icaoId"]).split(",")[0], lat=m["lat"], lon=m["lon"],
                        t=m["obsTime"], temp=T, rh=rh, wdir=wd if isinstance(wd, (int, float)) else None,
                        wspd=round((m.get("wspd") or 0) * .5144, 1), vis=vis, wx=wx,
                        smoke="FU" in wx, haze="HZ" in wx, raw=m.get("rawOb")))
    hub.put("metar", out)
    return dict(count=len(out), data_time=max(o["t"] for o in out) if out else None)


async def sensors():
    r = await fetch_json(f"https://data.sensor.community/airrohr/v1/filter/box={LAT1},{LON0},{LAT0},{LON1}", ttl=240)
    import calendar
    acc = defaultdict(lambda: defaultdict(list))
    for x in r:
        l = x["location"]
        if str(l.get("indoor")) == "1":
            continue
        k = (round(float(l["latitude"]), 4), round(float(l["longitude"]), 4))
        acc[k]["t"].append(calendar.timegm(time.strptime(x["timestamp"], "%Y-%m-%d %H:%M:%S")))
        acc[k]["cc"].append(l.get("country"))
        for v in x["sensordatavalues"]:
            try:
                acc[k][v["value_type"]].append(float(v["value"]))
            except (ValueError, KeyError):
                pass
    out = []
    for (la, lo), v in acc.items():
        pm = float(np.median(v["P2"])) if v.get("P2") else None
        if pm is None and not v.get("temperature"):
            continue
        bad = pm is not None and pm > 500  # leituras impossíveis = sensor defeituoso
        out.append(dict(lat=la, lon=lo, t=max(v["t"]), pm25=None if bad or pm is None else round(pm, 1), faulty=bad,
                        pm10=round(float(np.median(v["P1"])), 1) if v.get("P1") and not bad else None,
                        temp=round(float(np.median(v["temperature"])), 1) if v.get("temperature") else None,
                        rh=round(float(np.median(v["humidity"]))) if v.get("humidity") else None, cc=v["cc"][0]))
    hub.put("sensors", out)
    return dict(count=len(out), data_time=max(o["t"] for o in out) if out else None)


async def buoys():
    txt = (await fetch("https://www.ndbc.noaa.gov/data/latest_obs/latest_obs.txt", ttl=600)).decode()
    import calendar
    out = []
    for l in txt.splitlines()[2:]:
        p = l.split()
        try:
            la, lo = float(p[1]), float(p[2])
        except (ValueError, IndexError):
            continue
        if not (-45 < la < 20 and -60 < lo < 12):
            continue
        n = lambda i: None if p[i] == "MM" else float(p[i])
        out.append(dict(id=p[0], lat=la, lon=lo, t=calendar.timegm(tuple(map(int, p[3:8])) + (0,)), wdir=n(8), wspd=n(9),
                        wave=n(11), pres=n(15), temp=n(17), sst=n(18)))
    hub.put("buoys", out)
    return dict(count=len(out), data_time=max(o["t"] for o in out) if out else None)


async def enso():
    txt = (await fetch("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt", ttl=86400)).decode().split("\n")
    rows = [l.split() for l in txt[1:] if len(l.split()) == 4]
    wk = (await fetch("https://www.cpc.ncep.noaa.gov/data/indices/wksst9120.for", ttl=43200)).decode().strip().split("\n")
    import re
    n = re.findall(r"-?\d+\.\d", wk[-1])
    hub.put("enso", dict(oni=float(rows[-1][3]), season=rows[-1][0], year=int(rows[-1][1]),
                         series=[[f"{r[0]} {r[1]}", float(r[3])] for r in rows[-24:]],
                         week=wk[-1].split()[0], nino34=float(n[5]) if len(n) > 5 else None))
    return dict(count=len(rows), data_time=time.time())


async def deter():
    r = await fetch_json("https://terrabrasilis.dpi.inpe.br/geoserver/deter-amz/ows",
                         dict(service="WFS", version="1.0.0", request="GetFeature", typeName="deter-amz:deter_amz",
                              maxFeatures=3000, outputFormat="application/json", sortBy="view_date D"), ttl=6 * 3600, timeout=170)
    out = []
    for f in r["features"]:
        p, b = f["properties"], f.get("bbox")
        if not b:
            continue
        out.append(dict(lat=round((b[1] + b[3]) / 2, 4), lon=round((b[0] + b[2]) / 2, 4), cls=p["classname"], date=p["view_date"],
                        km2=round(p.get("areamunkm") or 0, 2), mun=p.get("municipality"), uf=p.get("uf"), uc=p.get("uc"), sat=p.get("satellite")))
    hub.put("deter", out)
    return dict(count=len(out), data_time=time.mktime(time.strptime(out[0]["date"], "%Y-%m-%d")) if out else None)


async def risk():
    """Risco de Fogo oficial do INPE (GeoTIFF 1 km). Lido em faixas para usar pouca memória."""
    import io
    import tifffile
    B = "https://dataserver-coids.inpe.br/queimadas/queimadas/riscofogo_meteorologia/previsto/risco_fogo/"
    S = 0.2
    la = np.arange(LAT1, LAT0 - .01, -S)
    lo = np.arange(LON0, LON1 + .01, S)

    def sample(b):
        with tifffile.TiffFile(io.BytesIO(b)) as tf:
            pg = tf.pages[0]
            dx, dy = pg.tags[33550].value[:2]
            x0, y0 = pg.tags[33922].value[3:5]
            rows, cols = ((y0 - la) / dy).astype(int), ((lo - x0) / dx).astype(int)
            out = np.full((len(la), len(lo)), 255, "u1")
            for seg, idx, shp in pg.segments(maxworkers=1):
                if seg is None:
                    continue
                r0, c0 = idx[-3], idx[-2]
                s = seg.reshape(shp[-3], shp[-2])
                ri = np.where((rows >= r0) & (rows < r0 + s.shape[0]))[0]
                ci = np.where((cols >= c0) & (cols < c0 + s.shape[1]))[0]
                if len(ri) and len(ci):
                    v = s[np.ix_(rows[ri] - r0, cols[ci] - c0)]
                    out[np.ix_(ri, ci)] = np.where((v >= 0) & (v <= 1.01), np.clip(v, 0, 1) * 200, 255).astype("u1")
        return out
    days = []
    for d in range(4):
        b = await fetch(f"{B}RF.PREV.T{d}.tif", ttl=8 * 3600)
        days.append(await asyncio.to_thread(sample, b))
        del b
    hub.put("risk", dict(lat=la, lon=lo, days=np.stack(days)))
    return dict(count=int((days[0] < 255).sum()), data_time=time.time())
