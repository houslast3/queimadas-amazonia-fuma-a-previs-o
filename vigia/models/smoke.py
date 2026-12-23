"""Transporte de fumaça: partículas lagrangianas para frente (plumas) e para trás (origem), estilo HYSPLIT/STILT."""
import numpy as np
from ..core import km

FRE_KG = 0.368      # kg de biomassa por MJ (Wooster et al. 2005)
EF = {0: 9.1, 1: 7.2, 5: 7.2}   # g PM2.5 por kg queimado (Akagi et al. 2011): floresta tropical, savana


class Wind:
    def __init__(self, w):
        self.t0, self.dt = float(w["t"][0]), 3600.
        self.la0, self.lo0 = w["lats"][0], w["lons"][0]
        self.g = float(w["lats"][1] - w["lats"][0])
        self.F = np.stack([w["u10m"], w["v10m"], w["u925hPa"], w["v925hPa"]]).astype("f4")
        self.pbl = w["pbl"]

    def _idx(self, t, lat, lon):
        nt, ny, nx = self.F.shape[1:]
        ft = np.clip((t - self.t0) / self.dt, 0, nt - 1.001)
        fy = np.clip((lat - self.la0) / self.g, 0, ny - 1.001)
        fx = np.clip((lon - self.lo0) / self.g, 0, nx - 1.001)
        return ft, fy, fx

    def _interp(self, A, t, lat, lon):
        ft, fy, fx = np.broadcast_arrays(*self._idx(t, lat, lon))
        i, j, k = ft.astype(int), fy.astype(int), fx.astype(int)
        a, b, c = ft - i, fy - j, fx - k
        r = 0
        for di, wa in ((0, 1 - a), (1, a)):
            for dj, wb in ((0, 1 - b), (1, b)):
                for dk, wc in ((0, 1 - c), (1, c)):
                    r = r + A[..., i + di, j + dj, k + dk] * (wa * wb * wc)
        return r

    def uv(self, t, lat, lon, mix):
        """mix: 0 = vento a 10 m, 1 = vento a 925 hPa (~760 m)."""
        F = self._interp(self.F, t, lat, lon)
        return F[0] * (1 - mix) + F[2] * mix, F[1] * (1 - mix) + F[3] * mix

    def step(self, t, lat, lon, mix, h, du=0., dv=0.):
        """Runge-Kutta 2 (ponto médio); h em segundos, negativo = para trás."""
        def adv(la, lo, u, v, s):
            return la + (v + dv) * s / 111200, lo + (u + du) * s / (111200 * np.cos(np.radians(la)))
        u, v = self.uv(t, lat, lon, mix)
        la, lo = adv(lat, lon, u, v, h / 2)
        u, v = self.uv(t + h / 2, la, lo, mix)
        return adv(lat, lon, u, v, h)


def diurnal(t, lon):
    """Ciclo diário médio da potência do fogo: pico no começo da tarde (hora solar local)."""
    h = (t / 3600 + lon / 15) % 24
    return .12 + np.exp(-((h - 14) ** 2) / 18)


def plumes(w, fires, now, nmax=220, every=3, life=36, ahead=72):
    """Baforadas liberadas pelos incêndios mais intensos; posições de hora em hora."""
    W = Wind(w)
    ev = fires["ev"]
    ev = ev[(ev.t1 > now / 60 - 1440)].nlargest(nmax, "frp_mean")
    t0 = int(now // 3600 - 48) * 3600
    rel = np.arange(0, 48 + ahead, every)
    E, H = np.meshgrid(np.arange(len(ev)), rel, indexing="ij")
    E, H = E.ravel(), H.ravel()
    T = t0 + H * 3600.
    a, b = ev.t0.to_numpy()[E] * 60., ev.t1.to_numpy()[E] * 60.
    act = np.where((T >= a - 3 * 3600) & (T <= b + 3 * 3600), 1., 0.)
    fut = T > b + 3 * 3600
    act = np.where(fut, np.exp(-(T - b) / (20 * 3600.)), act)     # persistência decai com ~20 h
    lon0, lat0 = ev.lon.to_numpy()[E], ev.lat.to_numpy()[E]
    ef = np.vectorize(lambda x: EF.get(int(x), 7.2))(ev.b.to_numpy()[E])
    q = ev.frp_mean.to_numpy()[E] * 3600 * every * FRE_KG * ef / 1000 * act * diurnal(T, lon0)   # kg de PM2.5
    k = q > np.percentile(q[q > 0], 25) if (q > 0).any() else q > 0
    E, H, T, q, lat, lon = E[k], H[k], T[k], q[k], lat0[k].copy(), lon0[k].copy()
    rng = np.random.default_rng(7)
    mix = rng.uniform(.35, .95, len(T))
    P = np.empty((life + 1, len(T), 2), "f4")
    P[0] = np.c_[lat, lon]
    du, dv = rng.normal(0, .9, (2, len(T)))
    for s in range(life):
        du = .72 * du + rng.normal(0, .62, len(T))
        dv = .72 * dv + rng.normal(0, .62, len(T))
        lat, lon = W.step(T + s * 3600, lat, lon, mix, 3600., du, dv)
        P[s + 1] = np.c_[lat, lon]
    ids = ev.c.to_numpy()[E]
    return dict(t0=t0, life=life, h=H.astype("i2"), q=q.astype("f4"), pos=np.round(P * 100).astype("i2").transpose(1, 0, 2), ev=ids.astype("i4"),
                mw=float(ev.frp_mean.sum()), n=len(ev))


def origin(w, fires, lat, lon, t, hours=48, n=240):
    """De onde veio o ar: conjunto de retrotrajetórias + atribuição aos incêndios cruzados no caminho."""
    W = Wind(w)
    hours = int(min(hours, max(6, (t - W.t0) / 3600 - 1)))
    rng = np.random.default_rng(3)
    la = lat + rng.normal(0, .05, n)
    lo = lon + rng.normal(0, .05, n)
    mix = rng.uniform(.05, .95, n)
    du, dv = rng.normal(0, .9, (2, n))
    dt = 1800.
    ns = int(hours * 3600 / dt)
    tr = np.empty((ns + 1, n, 2))
    tr[0] = np.c_[la, lo]
    for s in range(ns):
        a = np.exp(-dt / (3 * 3600))      # escala de tempo lagrangiana ~3 h
        du = a * du + rng.normal(0, .9 * np.sqrt(1 - a * a), n)
        dv = a * dv + rng.normal(0, .9 * np.sqrt(1 - a * a), n)
        la, lo = W.step(t - s * dt, la, lo, mix, -dt, -du, -dv)
        tr[s + 1] = np.c_[la, lo]
    ev = fires["ev"]
    ev = ev[ev.t0 * 60 < t]
    sc = np.zeros(len(ev))
    hit_t = np.full(len(ev), np.nan)
    y, x = ev.lat.to_numpy(), ev.lon.to_numpy()
    f0, f1, frp = ev.t0.to_numpy() * 60., ev.t1.to_numpy() * 60., ev.frp_mean.to_numpy()
    pbl = 900.
    acc = np.zeros(len(ev))
    for s in range(1, ns + 1, 2):
        ts = t - s * dt
        on = (ts >= f0 - 6 * 3600) & (ts <= f1 + 6 * 3600)
        if not on.any():
            continue
        sig = 14 + 1.6 * s * dt / 3600          # abertura da pluma com o tempo de viagem (km)
        i = np.where(on)[0]
        d = km(tr[s, :, 0][:, None], tr[s, :, 1][:, None], y[i][None], x[i][None])
        kern = np.exp(-d ** 2 / (2 * sig ** 2)).mean(0) / (2 * np.pi * sig ** 2 * pbl / 1000)
        add = kern * frp[i] * diurnal(ts, x[i]) * np.exp(-s * dt / (36 * 3600))
        sc[i] += add
        acc[i] += add * s * dt / 3600
    tot = sc.sum()
    # concentração equivalente (µg/m3): MW*s -> MJ -> kg PM2.5; volume em km3
    ug = float(tot * 3600 * FRE_KG * 8 / 1000 * 1e9 / 1e9)
    o = np.argsort(-sc)[:12]
    src = [dict(i=int(k), share=float(sc[k] / tot), hours=float(acc[k] / sc[k])) for k in o if tot > 0 and sc[k] / tot > .01]
    mean = np.median(tr[::4], axis=1)
    bx = (mean[min(4, len(mean) - 1)][1] - lon) * np.cos(np.radians(lat))
    by = mean[min(4, len(mean) - 1)][0] - lat
    return dict(hours=hours, step_h=1.0, paths=np.round(tr[::2, ::4], 3).transpose(1, 0, 2).tolist(), median=np.round(tr[::2].mean(1), 3).tolist(),
                sources=src, ev=ev, ug=ug, from_deg=float(np.degrees(np.arctan2(bx, by)) % 360),
                reach_km=float(np.median(km(lat, lon, tr[-1, :, 0], tr[-1, :, 1]))))
