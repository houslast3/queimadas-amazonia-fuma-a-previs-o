"""Focos de calor: INPE (diário + arquivos de 10 min) com NASA FIRMS como reserva."""
import asyncio, io
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd
from scipy import ndimage
from ..core import SourceError, fetch, hub, LAT0, LAT1, LON0, LON1

B = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv"
F = "https://firms.modaps.eosdis.nasa.gov/data/active_fire"
FIRMS = {"NOAA-20": "noaa-20-viirs-c2/csv/J1_VIIRS_C2_South_America_48h.csv",
         "NOAA-21": "noaa-21-viirs-c2/csv/J2_VIIRS_C2_South_America_48h.csv",
         "NPP-375": "suomi-npp-viirs-c2/csv/SUOMI_VIIRS_C2_South_America_48h.csv"}
BIOMAS = ["Amazônia", "Cerrado", "Mata Atlântica", "Caatinga", "Pampa", "Pantanal", "Fora do Brasil"]
UF9 = {"ACRE", "AMAPÁ", "AMAZONAS", "MARANHÃO", "MATO GROSSO", "PARÁ", "RONDÔNIA", "RORAIMA", "TOCANTINS"}
COLS = ["lat", "lon", "data_hora_gmt", "satelite", "municipio", "estado", "pais", "numero_dias_sem_chuva",
        "risco_fogo", "bioma", "frp"]


def _read(b):
    d = pd.read_csv(io.BytesIO(b), usecols=lambda c: c in COLS, skipinitialspace=True, low_memory=False)
    d["t"] = (pd.to_datetime(d.pop("data_hora_gmt"), errors="coerce") - pd.Timestamp(0)) // pd.Timedelta(minutes=1)
    return d


def _read10(b):
    d = pd.read_csv(io.BytesIO(b), skipinitialspace=True)
    if d.empty:
        return d
    d = d.rename(columns={"data": "dh"})
    d["t"] = (pd.to_datetime(d.pop("dh"), errors="coerce") - pd.Timestamp(0)) // pd.Timedelta(minutes=1)
    return d


def _readfirms(b, sat):
    d = pd.read_csv(io.BytesIO(b))
    if d.empty:
        return d
    t = pd.to_datetime(d.acq_date + d.acq_time.astype(str).str.zfill(4), format="%Y-%m-%d%H%M")
    return pd.DataFrame(dict(lat=d.latitude, lon=d.longitude, t=(t - pd.Timestamp(0)) // pd.Timedelta(minutes=1),
                             satelite=sat, frp=d.frp))


async def _daily(day, ttl):
    return _read(await fetch(f"{B}/diario/America_Sul/focos_diario_{day:%Y%m%d}.csv", ttl=ttl))


async def refresh():
    now = datetime.now(timezone.utc)
    days = [now - timedelta(days=i) for i in range(3)]
    res = await asyncio.gather(_daily(days[0], 900), _daily(days[1], 7200), _daily(days[2], 86400),
                               return_exceptions=True)
    frames = [r for r in res if isinstance(r, pd.DataFrame) and len(r)]
    used = "INPE"
    if not frames:
        fr = await asyncio.gather(*[fetch(f"{F}/{p}", ttl=900) for p in FIRMS.values()], return_exceptions=True)
        frames = [d for s, b in zip(FIRMS, fr) if isinstance(b, bytes) for d in [_readfirms(b, s)] if len(d)]
        used = "NASA FIRMS (reserva)"
        if not frames:
            raise SourceError("INPE e NASA FIRMS sem resposta")
    # arquivos de 10 minutos: os mais novos possíveis
    base = now.replace(minute=now.minute // 10 * 10, second=0, microsecond=0)
    slots = [base - timedelta(minutes=10 * i) for i in range(0, 24)]

    async def ten(s):
        age = (now - s).total_seconds()
        try:
            return _read10(await fetch(f"{B}/10min/focos_10min_{s:%Y%m%d_%H%M}.csv", retries=0,
                                       ttl=86400 if age > 5400 else 100, stale_ok=False, timeout=30))
        except SourceError:
            return None
    tens = [d for d in await asyncio.gather(*[ten(s) for s in slots]) if d is not None and len(d)]
    out = await asyncio.to_thread(build, frames + tens, now)
    hub.put("fires", out)
    return dict(count=len(out["lat"]), data_time=int(out["t"].max()) * 60, note=used)


def build(frames, now):
    d = pd.concat(frames, ignore_index=True)
    for c in ("municipio", "estado", "pais", "bioma", "frp", "numero_dias_sem_chuva", "risco_fogo"):
        if c not in d:
            d[c] = np.nan
    tnow = int(now.timestamp() // 60)
    d = d[(d.lat.between(LAT0, LAT1)) & (d.lon.between(LON0, LON1)) & (d.t > tnow - 48 * 60) & (d.t <= tnow + 5)]
    d["k"] = (d.lat.round(3) * 1000).astype("int64") * 10 ** 7 + (d.lon.round(3) * 1000).astype("int64")
    d = d.sort_values("municipio", na_position="last").drop_duplicates(["k", "t", "satelite"]).sort_values("t")
    lat, lon, t = d.lat.to_numpy("f8"), d.lon.to_numpy("f8"), d.t.to_numpy("i8")
    frp = d.frp.fillna(0).clip(0, 5000).to_numpy("f8")
    # valores sentinela do INPE viram "sem dado"
    dsc = d.numero_dias_sem_chuva.where(d.numero_dias_sem_chuva >= 0).to_numpy("f8")
    rf = d.risco_fogo.where(d.risco_fogo >= 0).to_numpy("f8")
    sats = sorted(d.satelite.astype(str).unique())
    si = d.satelite.astype(str).map({s: i for i, s in enumerate(sats)}).to_numpy("u1")
    bi = d.bioma.map({b: i for i, b in enumerate(BIOMAS)}).fillna(6).to_numpy("u1")
    geo = np.array([s.startswith(("GOES", "MSG")) for s in sats])[si]

    # --- agrupamento em incêndios: componentes conectados numa grade de ~2,2 km
    R = 0.02
    iy, ix = ((lat - LAT0) / R).astype(int), ((lon - LON0) / R).astype(int)
    g = np.zeros((int((LAT1 - LAT0) / R) + 2, int((LON1 - LON0) / R) + 2), bool)
    g[iy, ix] = True
    lab, n = ndimage.label(g, structure=np.ones((3, 3)))
    cid = lab[iy, ix] - 1
    del g, lab
    df = pd.DataFrame(dict(c=cid, lat=lat, lon=lon, t=t, frp=frp, s=si, b=bi, geo=geo, dsc=dsc, rf=rf,
                           cell=iy.astype("i8") * 100000 + ix))
    df["mun"], df["uf"], df["pais"] = d.municipio.to_numpy(), d.estado.to_numpy(), d.pais.to_numpy()
    gp = df.groupby("c")
    ev = gp.agg(lat=("lat", "mean"), lon=("lon", "mean"), t0=("t", "min"), t1=("t", "max"), n=("t", "size"),
                cells=("cell", "nunique"), leo=("geo", lambda x: int((~x).sum())), dsc=("dsc", "max"), rf=("rf", "max"),
                b=("b", "min"), nsat=("s", "nunique"),
                y0=("lat", "min"), y1=("lat", "max"), x0=("lon", "min"), x1=("lon", "max"))
    # GOES superaquece sobre salinas e areia: se os satélites polares passaram e não viram nada, é suspeito
    ev["sus"] = (ev.leo == 0) & ((ev.t1 - ev.t0 > 600) | (ev.t1 < tnow - 840))
    pas = df.groupby(["c", "s", "t", "geo"]).frp.sum().reset_index()
    pas = pas[~pas.geo | pas.c.map(ev.leo == 0)]      # potência: usa satélites polares quando existem
    ev["frp_max"] = pas.groupby("c").frp.max()
    ev["frp"] = pas.sort_values("t").groupby("c").frp.last()
    ev["frp_mean"] = pas.groupby("c").frp.mean()
    ev[["mun", "uf", "pais"]] = gp[["mun", "uf", "pais"]].first()
    # deslocamento: centro das detecções polares da 1a metade contra a 2a metade
    leo = df[~df.geo]
    mid = leo.groupby("c").t.transform("mean")
    a = leo[leo.t <= mid].groupby("c")[["lat", "lon", "t"]].mean()
    z = leo[leo.t > mid].groupby("c")[["lat", "lon", "t"]].mean()
    mv = a.join(z, lsuffix="a", rsuffix="z", how="inner")
    dt = (mv.tz - mv.ta) / 1440
    ok = dt > 0.3
    ev["vy"] = ((mv.latz - mv.lata) * 111.2 / dt)[ok]
    ev["vx"] = ((mv.lonz - mv.lona) * 111.2 * np.cos(np.radians(mv.lata)) / dt)[ok]
    ev["score"] = np.sqrt(ev.frp_max) * np.log1p(ev.cells) * np.where(ev.sus, .02, np.where(ev.leo > 0, 1, .3)) * np.where(ev.t1 > tnow - 1440, 1, .4)
    ev["frp_mean"] *= np.where(ev.sus, 0, np.where(ev.leo > 0, 1, .3))      # peso da emissão de fumaça
    ev = ev.sort_values("score", ascending=False).reset_index(names="c")
    day = t > tnow - 1440
    am = np.isin(df.uf.fillna("").to_numpy(str), list(UF9))
    hrs = np.clip((tnow - t) // 60, 0, 47)
    vi = ~geo & day
    br = (df.pais == "Brasil").to_numpy()

    def top(mask, col, k=8):
        return [[str(i), int(v)] for i, v in df[mask][col].value_counts().head(k).items()]
    prev = (~day) & ~geo
    summary = dict(
        total24=int(day.sum()), polar24=int(vi.sum()), polar_prev=int(prev.sum()),
        amazonia24=int((vi & am).sum()), amazonia_prev=int((prev & am).sum()),
        brasil24=int((vi & br).sum()), brasil_prev=int((prev & br).sum()),
        events=int(((ev.t1 > tnow - 1440) & ~ev.sus).sum()), suspects=int(ev.sus.sum()), last=int(t.max()) * 60,
        by_uf=top(vi & br, "uf"), by_mun=top(vi & am, "mun"), by_pais=top(vi, "pais", 6),
        by_bioma=[[BIOMAS[i], int(v)] for i, v in enumerate(np.bincount(bi[vi & br], minlength=7)[:6])],
        hourly=np.bincount(47 - hrs, minlength=48).tolist(),
        sats=[[s, int(((si == i) & day).sum())] for i, s in enumerate(sats)])
    return dict(lat=lat, lon=lon, t=t, frp=frp, sat=si, bio=bi, geo=geo, sus=ev.set_index("c").sus.reindex(range(n)).to_numpy(bool)[cid], sats=sats, cid=cid, ev=ev, summary=summary, now=tnow)


def ev_json(e):
    f = lambda v, k=2: None if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), k)
    s = lambda v: v.title().replace(" De ", " de ").replace(" Do ", " do ").replace(" Da ", " da ").replace(" Dos ", " dos ") if isinstance(v, str) else None
    return dict(id=int(e.c), lat=f(e.lat, 4), lon=f(e.lon, 4), t0=int(e.t0) * 60, t1=int(e.t1) * 60, n=int(e.n),
                cells=int(e.cells), polar=int(e.leo), frp=f(e.frp, 1), frp_max=f(e.frp_max, 1), frp_mean=f(e.frp_mean, 1),
                dsc=f(e.dsc, 0), rf=f(e.rf), bioma=BIOMAS[int(e.b)], mun=s(e.mun), uf=s(e.uf), pais=s(e.pais),
                vx=f(e.vx, 1), vy=f(e.vy, 1), nsat=int(e.nsat), sus=bool(e.sus),
                bbox=[f(e.x0, 3), f(e.y0, 3), f(e.x1, 3), f(e.y1, 3)])
