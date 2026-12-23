"""Onde pode haver fogo nos próximos dias: aprendizado supervisionado em grade de 0,25°.

Sinais: histórico recente de focos (memória auto-excitante com decaimentos), vizinhança e vizinhança a barlavento,
sazonalidade (mesma época em anos anteriores), dias sem chuva do INPE, clima previsto e FWI.
Validação honesta: últimos dias ficam fora do treino e o acerto é medido neles."""
import asyncio, ctypes, gc, io, time
from contextlib import suppress
from datetime import date, timedelta
import numpy as np
import pandas as pd
from scipy import io as sio
from scipy.ndimage import gaussian_filter, map_coordinates, shift as nshift
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from ..core import DATA, SourceError, fetch, hub, log
from . import danger

S = .25
LA = np.arange(-34 + S / 2, 6, S)
LO = np.arange(-74.5 + S / 2, -34, S)
NY, NX = len(LA), len(LO)
B = "https://dataserver-coids.inpe.br/queimadas/queimadas/"
AGG = DATA / "agregados"
AGG.mkdir(exist_ok=True)
E0 = date(1970, 1, 1)
H = 7
POL = ("NOAA", "NPP", "AQUA", "TERRA")
progress = dict(step="", pct=0)


def prog(step, pct):
    progress.update(step=step, pct=pct)
    hub.emit({"type": "forecast_progress", **progress})


def _grid_csv(b, y, m):
    """Conta detecções de satélites polares por célula e dia."""
    n = ((date(y + m // 12, m % 12 + 1, 1)) - date(y, m, 1)).days
    g = np.zeros((n, NY, NX), "u2")
    for d in pd.read_csv(io.BytesIO(b), usecols=["lat", "lon", "data_hora_gmt", "satelite"], skipinitialspace=True, chunksize=200000):
        d = d[d.satelite.str.startswith(POL, na=False)]
        dd = d.data_hora_gmt.str.slice(8, 10).astype(int).to_numpy() - 1
        i, j = np.floor((d.lat.to_numpy() + 34) / S).astype(int), np.floor((d.lon.to_numpy() + 74.5) / S).astype(int)
        k = (i >= 0) & (i < NY) & (j >= 0) & (j < NX)
        np.add.at(g, (dd[k], i[k], j[k]), 1)
    return g


async def month(y, m, live=False):
    f = AGG / f"focos_{y}{m:02d}.npz"
    if f.exists() and (not live or time.time() - f.stat().st_mtime < 6 * 3600):
        return np.load(f)["g"]
    b = await fetch(f"{B}focos/csv/mensal/Brasil/focos_mensal_br_{y}{m:02d}.csv", ttl=0, timeout=600)
    g = await asyncio.to_thread(_grid_csv, b, y, m)
    np.savez_compressed(f, g=g)
    return g


async def ndwr(d):
    f = AGG / f"secos_{d:%Y%m%d}.npy"
    if f.exists():
        return np.load(f)
    b = await fetch(f"{B}riscofogo_meteorologia/observado/numero_dias_sem_chuva/INPE_FireRiskModel_2.2_NDWR_{d:%Y%m%d}.nc", ttl=0, retries=1)

    def rd():
        h = sio.netcdf_file(io.BytesIO(b), mmap=False)
        a = h.variables["ndsc120"][0].astype("f4")
        la, lo = h.variables["lat"][:], h.variables["lon"][:]
        i = np.abs(la[:, None] - LA[None]).argmin(0)
        j = np.abs(lo[:, None] - LO[None]).argmin(0)
        v = a[np.ix_(i, j)]
        return np.where(v < 0, np.nan, v)
    v = await asyncio.to_thread(rd)
    np.save(f, v)
    return v


def regrid(a, lats, lons):
    y = (LA - lats[0]) / (lats[1] - lats[0])
    x = (LO - lons[0]) / (lons[1] - lons[0])
    yy, xx = np.meshgrid(y, x, indexing="ij")
    a = np.nan_to_num(a)
    return np.stack([map_coordinates(k, [yy, xx], order=1, mode="nearest") for k in a]).astype("f4")


def weather_fields(dw):
    """Perigo e umidade do solo na grade climática; usado pelo mapa e pelo modelo."""
    days = [E0 + timedelta(days=int(d)) for d in dw["day"]]
    lat = dw["lats"][:, None] * np.ones((1, len(dw["lons"])))
    A = {k: np.nan_to_num(dw[k], nan=float(np.nanmean(dw[k]))).astype("f8") for k in ("tx", "rh", "ws", "pr", "et0")}
    f = danger.fwi(A["tx"], A["rh"], A["ws"], A["pr"], [d.month for d in days], lat)
    ps = np.stack([danger.pse(A["pr"][max(0, i - 120):i]) if i else np.full(lat.shape, 60.) for i in range(len(days))])
    sw = danger.bucket(A["pr"], A["et0"])
    return dict(days=dw["day"], fwi=f["fwi"], dc=f["dc"], pse=ps, soil=sw["pct"], **A)


NAMES = ["fogo_1d", "fogo_3d", "fogo_7d", "fogo_30d", "vizinhos_3d", "vizinhos_7d", "barlavento_3d", "dias_desde_fogo", "sazonal",
         "dias_sem_chuva", "tmax", "urmin", "vento", "chuva_dia", "chuva_3d", "fwi", "secura_pse", "agua_solo", "horizonte"]


def features(d, hh, day0, c, clim, dry, wx, uv):
    """d: índice do último dia conhecido em c; hh: horizonte em dias."""
    L = np.log1p(c[max(0, d - 30):d + 1].astype("f4"))
    n = len(L)
    age = np.arange(n)[::-1][:, None, None]
    f1 = L[-1]
    f3, f7, f30 = [(L * np.exp(-age / tau)).sum(0) for tau in (2., 5., 15.)]
    v3, v7 = gaussian_filter(f3, 1.2), gaussian_filter(f7, 3.)
    u, v = uv
    ms = np.hypot(u, v).mean() + 1e-6
    bar = nshift(v3, (v.mean() / ms, u.mean() / ms), order=1)      # foco vizinho empurrado pelo vento médio
    since = np.where((c[max(0, d - 30):d + 1] > 0).any(0), (c[max(0, d - 30):d + 1][::-1] > 0).argmax(0), 31)
    k = int(np.clip(day0 + d + hh - wx["d0"], 0, wx["fwi"].shape[0] - 1))
    cols = [f1, f3, f7, f30, v3, v7, bar, since, clim,
            dry, wx["tx"][k], wx["rh"][k], wx["ws"][k], wx["pr"][k], wx["pr"][max(0, k - 2):k + 1].sum(0), wx["fwi"][k], wx["pse"][k], wx["soil"][k],
            np.full((NY, NX), hh, "f4")]
    return np.stack([np.asarray(x, "f4") for x in cols], -1).reshape(-1, len(cols))


async def build():
    prog("Aguardando clima diário", 1)
    for _ in range(300):
        dw = hub.get("daily")
        if dw is not None:
            break
        await asyncio.sleep(2)
    if dw is None:
        raise SourceError("aguardando dados climáticos")
    prog("Baixando focos do mês atual e anterior", 5)
    today = date.today()
    pm = today.replace(day=1) - timedelta(days=1)
    cur, prv = await asyncio.gather(month(today.year, today.month, True), month(pm.year, pm.month))
    c = np.concatenate([prv, cur])
    day0 = (pm.replace(day=1) - E0).days
    last = (today - E0).days - day0 - 1        # ontem: último dia completo
    prog("Baixando a mesma época em anos anteriores", 25)
    # sazonalidade: fração de dias com fogo em ±20 dias da data, nos dois anos anteriores
    fr, wt = np.zeros((NY, NX)), 0
    for back in (1, 2):
        c0 = date(today.year - back, today.month, min(today.day, 28))
        need = sorted({((c0 + timedelta(days=x)).year, (c0 + timedelta(days=x)).month) for x in (-15, 0, 22)})
        for (y, m) in need:
            try:
                g = await month(y, m)
            except SourceError:
                continue
            dd = [i for i in range(len(g)) if abs((date(y, m, i + 1) - c0).days - 3) <= 20]
            if dd:
                fr += (g[dd] > 0).sum(0)
                wt += len(dd)
    clim = gaussian_filter(fr / max(wt, 1), .7).astype("f4")
    TR = 34
    prog("Baixando dias sem chuva do INPE", 45)
    sem = asyncio.Semaphore(3)
    dry = {}

    async def nd(i):
        async with sem:
            try:
                dry[i] = await ndwr(E0 + timedelta(days=day0 + i))
            except SourceError:
                pass
    idx = [i for i in range(last - TR, last + 1) if i >= 0]
    await asyncio.gather(*[nd(i) for i in idx])
    prog("Treinando e validando o modelo", 70)
    res = await asyncio.to_thread(train, c, day0, last, clim, dry, dw, idx)
    hub.put("forecast", res)
    gc.collect()
    with suppress(OSError, AttributeError):       # devolve ao sistema a memória do treino (Linux)
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    prog("Pronto", 100)
    return dict(count=int(NY * NX), data_time=time.time(), note=f"AUC {res['skill'][0]['auc']} em 1 dia, medido em dias fora do treino")


def train(c, day0, last, clim, dry, dw, idx):
    wf = weather_fields(dw)
    hub.put("wxfields", wf)
    d0 = int(wf["days"][0])
    use = slice(max(0, day0 - d0), None)
    wx = {k: regrid(wf[k][use], dw["lats"], dw["lons"]) for k in ("tx", "rh", "ws", "pr", "fwi", "pse", "soil")}
    wx["d0"] = d0 + use.start
    w = hub.get("wind")
    uv = (w["u10m"][-72:].mean(0), w["v10m"][-72:].mean(0)) if w else (np.array([-2.]), np.array([0.]))
    dr = lambda i: dry.get(i, dry.get(max([k for k in dry if k <= i], default=max(dry) if dry else -1), np.full((NY, NX), np.nan)))
    # máscara: células que já queimaram (ou vizinhas) ou terra com dado de chuva do INPE
    land = np.isfinite(dr(last)) if dry else np.ones((NY, NX), bool)
    seen = gaussian_filter((c.sum(0) > 0).astype("f4") + (clim > 0), 1) > .01
    mask = (land & seen).ravel()
    rng = np.random.default_rng(1)
    fx = lambda d, h: features(d, h, day0, c, clim, dr(d), wx, uv)[mask]
    yy = lambda d: (c[d].ravel()[mask] > 0)
    TEST = 8

    def make(dmax):
        X, Y = [], []
        for d in [i for i in idx if i <= dmax]:
            for h in range(1, H + 1):
                if d + h > dmax:
                    break
                y = yy(d + h)
                neg = np.where(~y)[0]
                keep = np.r_[np.where(y)[0], rng.choice(neg, len(neg) // 6, replace=False)]
                X.append(fx(d, h)[keep])
                Y.append(y[keep])
        return np.concatenate(X), np.concatenate(Y)

    def fit(X, Y):
        return HistGradientBoostingClassifier(max_iter=160, learning_rate=.08, max_leaf_nodes=24, min_samples_leaf=150,
                                              l2_regularization=2., random_state=0).fit(X, Y)
    fixp = lambda p: p / (p + (1 - p) * 6)       # desfaz a subamostragem dos negativos
    X, Y = make(last - TEST)
    m = fit(X, Y)
    rec = lambda d: gaussian_filter((c[max(d - 2, 0):d + 1].sum(0) > 0).astype("f4"), .8).ravel()[mask] > .12
    Q = np.r_[np.linspace(0, .9, 19), .93, .96, .98, .99, 1]

    def curve(r, y):
        """Curva de calibração monótona: probabilidade bruta -> frequência observada, por faixas de quantil."""
        k = np.clip(np.searchsorted(np.quantile(r, Q[1:-1]), r), 0, len(Q) - 2)
        n = np.maximum(np.bincount(k, minlength=len(Q) - 1), 1)
        return np.bincount(k, r, len(Q) - 1) / n, np.maximum.accumulate(np.bincount(k, y.astype(float), len(Q) - 1) / n)
    skill, dayc = [], []
    for h in range(1, H + 1):
        P, T, B0, C0, OLD = [], [], [], [], []
        for tgt in range(last - TEST + 1, last + 1):
            d = tgt - h
            if d < 0:
                continue
            x = fx(d, h)
            P.append(fixp(m.predict_proba(x)[:, 1]))
            T.append(yy(tgt))
            B0.append(x[:, 4])
            C0.append(clim.ravel()[mask])
            OLD.append(rec(d))
        p, t, b0, c0, o_ = map(np.concatenate, (P, T, B0, C0, OLD))
        dayc.append((p, t, o_))
        k = max(int(len(p) * .1), 1)
        cap = lambda s: float(t[np.argsort(-s)[:k]].sum() / max(t.sum(), 1))
        skill.append(dict(h=h, auc=round(float(roc_auc_score(t, p)), 3), ap=round(float(average_precision_score(t, p)), 3), base=round(float(t.mean()), 4),
                          cap10=round(cap(p), 3), cap10_persist=round(cap(b0), 3), cap10_clim=round(cap(c0), 3),
                          pred=round(float(p.mean()), 4)))
    # chance em 7 dias: os dias não são independentes, então 1-prod(1-p) exagera. Calibra com o que de fato queimou.
    raw, hit, old = [], [], []
    for d in range(last - TEST, last - H + 1):
        raw.append(1 - np.prod([1 - fixp(m.predict_proba(fx(d, h))[:, 1]) for h in range(1, H + 1)], axis=0))
        hit.append((c[d + 1:d + H + 1].sum(0) > 0).ravel()[mask])
        old.append(rec(d))
    raw, hit, old = map(np.concatenate, (raw, hit, old))
    cal = {new: curve(raw[old != new], hit[old != new]) for new in (True, False)}
    p, t, o_ = map(np.concatenate, zip(*dayc))
    cald = {new: curve(p[o_ != new], t[o_ != new]) for new in (True, False)}
    for k in (True, False):
        log.info("calibração %s: 7 dias %s | diária %s", "sem fogo recente" if k else "com fogo recente", np.round(np.c_[cal[k]][-6:], 2).tolist(), np.round(np.c_[cald[k]][-6:], 2).tolist())
    del p, t, o_, dayc
    del X, Y
    X, Y = make(last)
    m = fit(X, Y)
    del X, Y
    out = np.full((H, NY * NX), 255, "u1")
    probs, praw = [], []
    for h in range(1, H + 1):
        p = fixp(m.predict_proba(fx(last, h))[:, 1])
        praw.append(p)
        p = np.where(rec(last), np.interp(p, *cald[False]), np.interp(p, *cald[True]))
        out[h - 1, mask] = np.clip(np.round(np.sqrt(p) * 250), 0, 250)
        probs.append(p)
    # importância por permutação simples no último dia de teste
    xt, yt = fx(last - 1, 1), yy(last)
    b = roc_auc_score(yt, m.predict_proba(xt)[:, 1])
    imp = []
    for j, nme in enumerate(NAMES[:-1]):
        z = xt.copy()
        z[:, j] = rng.permutation(z[:, j])
        imp.append([nme, round(max(0., float(b - roc_auc_score(yt, m.predict_proba(z)[:, 1]))), 4)])
    # pontos quentes: maior chance calibrada em 7 dias, separando "continua" de "novo", com ao menos ~110 km entre eles
    r7, now_ = 1 - np.prod(1 - np.stack(praw), 0), rec(last)
    pc = np.where(now_, np.interp(r7, *cal[False]), np.interp(r7, *cal[True]))
    pc = np.maximum(pc, np.max(probs, 0))
    cells = np.where(mask)[0]
    hot = []
    for new, n in ((True, 12), (False, 8)):
        got = []
        for i in np.argsort(-np.where(now_ != new, r7, -1)):
            if len(got) == n or now_[i] == new:
                break
            la, lo = float(LA[cells[i] // NX]), float(LO[cells[i] % NX])
            if all(abs(la - q["lat"]) >= 1 or abs(lo - q["lon"]) >= 1 for q in got):
                got.append(dict(lat=round(la, 3), lon=round(lo, 3), p7=round(float(pc[i]), 3), raw=round(float(r7[i]), 3), new=new, best=int(np.argmax([q[i] for q in praw])), p=[round(float(q[i]), 3) for q in probs]))
        hot += got
    return dict(grid=out.reshape(H, NY, NX), first=day0 + last + 1, skill=skill, imp=sorted(imp, key=lambda x: -x[1])[:8], hot=hot, made=time.time(),
                expected=[int(p.sum()) for p in probs], observed=int((c[last] > 0).sum()), test_days=TEST,
                cal7=dict(new=round(float(cal[True][1][-1]), 3), old=round(float(cal[False][1][-1]), 3)))
