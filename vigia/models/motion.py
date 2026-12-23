"""Movimento animal: passeio aleatório correlacionado em tempo contínuo (CTCRW, Johnson et al. 2008) com filtro de Kalman."""
import math, time
import numpy as np
from ..core import km


def despike(p, vmax):
    """Remove posições que exigiriam velocidade impossível (km/h) em relação às vizinhas."""
    if len(p) < 3:
        return p
    out = [p[0]]
    for i in range(1, len(p)):
        a, b = out[-1], p[i]
        dt = max((b[0] - a[0]) / 3600, .25)
        d = float(km(a[1], a[2], b[1], b[2]))
        if d / dt > vmax and d > 3 * (a[3] + b[3]):
            if i + 1 < len(p) and float(km(a[1], a[2], p[i + 1][1], p[i + 1][2])) / max((p[i + 1][0] - a[0]) / 3600, .25) > vmax:
                out.append(b)  # a vizinha seguinte confirma a mudança: o erro era o ponto anterior
            continue
        out.append(b)
    return out


def _filter(ts, xy, r, beta, sig):
    """Kalman 1D duplo (x e y independentes) com velocidade Ornstein-Uhlenbeck. Retorna estado final e -logL."""
    s = np.array([xy[0], (0., 0.)])
    P = np.array([[r[0] ** 2, 0.], [0., sig ** 2 / (2 * beta)]])
    nll = 0.
    for k in range(1, len(ts)):
        dt = max(ts[k] - ts[k - 1], 1e-3)
        s, P = _predict(s, P, dt, beta, sig)
        S = P[0, 0] + r[k] ** 2
        inn = xy[k] - s[0]
        nll += math.log(S) + float(inn @ inn) / (2 * S)
        K = P[:, 0] / S
        s = s + np.outer(K, inn)
        P = P - np.outer(K, P[0])
    return s, P, nll


def _predict(s, P, dt, b, sig):
    e = math.exp(-b * dt)
    T = np.array([[1, (1 - e) / b], [0, e]])
    q = sig ** 2
    Q = np.array([[q / b ** 2 * (dt - 2 * (1 - e) / b + (1 - e * e) / (2 * b)), q / (2 * b ** 2) * (1 - 2 * e + e * e)],
                  [0, q / (2 * b) * (1 - e * e)]])
    Q[1, 0] = Q[0, 1]
    return T @ s, T @ P @ T.T + Q


def nowcast(pts, group):
    """Posição provável agora. Unidades: km e horas. Projeta no máximo 10 dias."""
    now = time.time()
    p = pts[-160:]
    age = (now - p[-1][0]) / 3600
    base = dict(lat=p[-1][1], lon=p[-1][2], r=p[-1][3], age_h=round(age, 1), speed=None, head=None)
    if len(p) < 6 or age > 240:
        return {**base, "ok": False}
    la0, lo0 = p[-1][1], p[-1][2]
    kx = 111.2 * math.cos(math.radians(la0))
    ts = [(q[0] - p[0][0]) / 3600 for q in p]
    xy = np.array([((q[2] - lo0) * kx, (q[1] - la0) * 111.2) for q in p])
    r = [max(q[3], .05) for q in p]
    best = None
    for b in (1 / 3, 1 / 12, 1 / 36, 1 / 96):
        for v in (.15, .5, 1.2, 2.5, 6.):   # desvio típico da velocidade, km/h
            f = _filter(ts, xy, r, b, v * math.sqrt(2 * b))
            if np.isfinite(f[2]) and (best is None or f[2] < best[0][2]):
                best = (f, b, v)
    (s, P, _), b, v = best
    s2, P2 = _predict(s, P, max(age, 1e-3), b, v * math.sqrt(2 * b))
    vx, vy = s[1]
    return dict(ok=True, lat=round(la0 + s2[0][1] / 111.2, 4), lon=round(lo0 + s2[0][0] / kx, 4),
                r=round(2.45 * math.sqrt(max(P2[0, 0], 0)), 1), age_h=round(age, 1), speed=round(math.hypot(vx, vy), 2),
                head=round(math.degrees(math.atan2(vx, vy)) % 360), tau=round(1 / b, 1), v=v)
