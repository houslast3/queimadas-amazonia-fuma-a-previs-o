"""Perigo meteorológico (FWI canadense, Van Wagner 1987), secura INPE (Setzer & Sismanoglu 2019) e água no solo (FAO-56)."""
import numpy as np


def fwi(tx, rh, ws, pr, months, lat):
    """Séries [dia, ...]; vento km/h, chuva mm. Usa Tmáx/URmín diárias. Retorna dict com FWI e componentes."""
    n = tx.shape[0]
    F, P, D = np.full(tx.shape[1:], 85.), np.full(tx.shape[1:], 40.), np.full(tx.shape[1:], 200.)
    out = {k: np.empty(tx.shape, "f4") for k in ("ffmc", "dmc", "dc", "isi", "bui", "fwi")}
    trop = np.abs(lat) < 15
    Le_s = np.array([12.4, 10.9, 9.4, 8.0, 7.0, 6.0, 6.0, 6.4, 7.5, 9.2, 10.7, 12.0])[[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]]
    Lf_s = np.array([6.4, 5.0, 2.4, .4, -1.6, -1.6, -1.6, -1.6, -1.6, .9, 3.8, 5.8])
    for i in range(n):
        T, H, W, r = tx[i], np.clip(rh[i], 1, 100), ws[i], pr[i]
        m = int(months[i]) - 1
        # FFMC
        mo = 147.2 * (101 - F) / (59.5 + F)
        rf = np.maximum(r - .5, 1e-6)
        mr = mo + 42.5 * rf * np.exp(-100 / (251 - mo)) * (1 - np.exp(-6.93 / rf))
        mr = np.where(mo > 150, mr + .0015 * (mo - 150) ** 2 * np.sqrt(rf), mr)
        mo = np.where(r > .5, np.minimum(mr, 250), mo)
        q = .18 * (21.1 - T) * (1 - np.exp(-.115 * H))
        Ed = .942 * H ** .679 + 11 * np.exp((H - 100) / 10) + q
        Ew = .618 * H ** .753 + 10 * np.exp((H - 100) / 10) + q
        h1, h2 = H / 100, (100 - H) / 100
        kd = (.424 * (1 - h1 ** 1.7) + .0694 * np.sqrt(W) * (1 - h1 ** 8)) * .581 * np.exp(.0365 * T)
        kw = (.424 * (1 - h2 ** 1.7) + .0694 * np.sqrt(W) * (1 - h2 ** 8)) * .581 * np.exp(.0365 * T)
        mm = np.where(mo > Ed, Ed + (mo - Ed) * 10 ** -kd, np.where(mo < Ew, Ew - (Ew - mo) * 10 ** -kw, mo))
        F = np.clip(59.5 * (250 - mm) / (147.2 + mm), 0, 101)
        # DMC
        re = .92 * r - 1.27
        Mo = 20 + np.exp(5.6348 - P / 43.43)
        b = np.where(P <= 33, 100 / (.5 + .3 * P), np.where(P <= 65, 14 - 1.3 * np.log(np.maximum(P, 1)), 6.2 * np.log(np.maximum(P, 1)) - 17.2))
        Mr = Mo + 1000 * re / (48.77 + b * re)
        P = np.where(r > 1.5, np.maximum(244.72 - 43.43 * np.log(np.maximum(Mr - 20, 1e-3)), 0), P)
        P = P + 1.894 * (np.maximum(T, -1.1) + 1.1) * (100 - H) * np.where(trop, 9., Le_s[m]) * 1e-4
        # DC
        rd = .83 * r - 1.27
        Q = 800 * np.exp(-D / 400)
        D = np.where(r > 2.8, np.maximum(D - 400 * np.log(1 + 3.937 * rd / Q), 0), D)
        D = D + np.maximum(.5 * (.36 * (np.maximum(T, -2.8) + 2.8) + np.where(trop, 1.4, Lf_s[m])), 0)
        # ISI, BUI, FWI
        fF = 91.9 * np.exp(-.1386 * mm) * (1 + mm ** 5.31 / 4.93e7)
        I = .208 * np.exp(.05039 * W) * fF
        U = np.where(P <= .4 * D, .8 * P * D / np.maximum(P + .4 * D, 1e-3),
                     P - (1 - .8 * D / np.maximum(P + .4 * D, 1e-3)) * (.92 + (.0114 * P) ** 1.7))
        U = np.maximum(U, 0)
        fD = np.where(U <= 80, .626 * U ** .809 + 2, 1000 / (25 + 108.64 * np.exp(-.023 * U)))
        B = .1 * I * fD
        S = np.where(B > 1, np.exp(2.72 * (.434 * np.log(np.maximum(B, 1.0001))) ** .647), B)
        for k, v in zip(out, (F, P, D, I, U, S)):
            out[k][i] = v
    return out


FP = [(1, .14), (1, .07), (1, .04), (1, .03), (1, .02), (5, .01), (5, .008), (15, .004), (30, .002), (30, .001), (30, .0007)]


def pse(pr):
    """Dias de Secura do INPE: 105 x produto dos fatores exponenciais de chuva por janela. pr: [dia, ...], último = ontem."""
    x, i = np.zeros(pr.shape[1:]), pr.shape[0]
    for w, a in FP:
        x = x - a * pr[max(i - w, 0):max(i, 0)].sum(0)
        i -= w
    return 105 * np.exp(x)


def rf_inpe(ps, A, tx, rh):
    rb = .45 * (1 + np.sin(np.radians(np.minimum(A * ps, 180) - 90)))
    return np.clip(rb * (rh * -.006 + 1.3) * (tx * .02 + .4), 0, 1)


def bucket(pr, et0, fc=.32, wp=.18, zr=1.0, kc=1.0, p=.5, start=.5):
    """Balde FAO-56: esgotamento Dr com estresse Ks. Devolve % da água disponível, drenagem e ETa por dia."""
    taw = 1000 * (fc - wp) * zr
    raw = p * taw
    dr = np.full(pr.shape[1:], taw * (1 - start))
    th, dp, eta = np.empty(pr.shape, "f4"), np.empty(pr.shape, "f4"), np.empty(pr.shape, "f4")
    for i in range(pr.shape[0]):
        ks = np.clip((taw - dr) / (taw - raw), 0, 1)
        e = ks * kc * et0[i]
        run = .1 * np.maximum(pr[i] - 25, 0)           # escoamento simples em chuva forte
        d = dr - (pr[i] - run) + e
        dp[i] = np.maximum(-d, 0)
        dr = np.clip(d, 0, taw)
        eta[i] = e
        th[i] = 100 * (1 - dr / taw)
    return dict(pct=th, drain=dp, eta=eta, taw=float(np.mean(taw)))
