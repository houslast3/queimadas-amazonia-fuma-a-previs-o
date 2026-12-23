"""Propagação do fogo: Rothermel (1972) com umidade fina de Simard, elipse de Anderson (1983) e tempo mínimo de percurso."""
import heapq, math
import numpy as np

# carga fina (lb/ft2), razão superfície/volume (1/ft), altura (ft), umidade de extinção, redutor de vento a meia-chama
FUEL = dict(pasto=dict(w=.138, s=1500, d=2.5, mx=.25, waf=.42, nome="Pastagem / capim alto", ref="Anderson modelo 3"),
            cerrado=dict(w=.092, s=3000, d=1.0, mx=.15, waf=.36, nome="Cerrado / capim com lenhosas", ref="Anderson modelo 2"),
            floresta=dict(w=.069, s=2000, d=.2, mx=.30, waf=.12, nome="Floresta (serrapilheira)", ref="Anderson modelo 8"),
            derrubada=dict(w=.184, s=1500, d=2.3, mx=.20, waf=.43, nome="Área derrubada / galhada", ref="Anderson modelo 12"))


def moisture(T, H):
    """Umidade de equilíbrio do combustível fino morto (Simard 1968), fração."""
    F = T * 1.8 + 32
    H = np.clip(H, 1, 100)
    m = np.where(H < 10, .03229 + .281073 * H - .000578 * H * F,
                 np.where(H < 50, 2.22749 + .160107 * H - .01478 * F, 21.0606 + .005565 * H ** 2 - .00035 * H * F - .483199 * H))
    return np.clip(m, 1, 40) / 100


def rothermel(fuel, M, U):
    """Velocidade da frente (m/min) e intensidade de linha (kW/m). U: vento 10 m em m/s."""
    f = FUEL[fuel]
    w0, sg, dp, mx = f["w"], f["s"], f["d"], f["mx"]
    r = min(M / mx, 1)
    nm = max(1 - 2.59 * r + 5.11 * r * r - 3.52 * r ** 3, 0)
    rb = w0 / dp
    be = rb / 32
    bo = 3.348 * sg ** -.8189
    gm = sg ** 1.5 / (495 + .0594 * sg ** 1.5)
    A = 133 * sg ** -.7913
    g = gm * (be / bo) ** A * math.exp(A * (1 - be / bo))
    IR = g * w0 * (1 - .0555) * 8000 * nm * .4174
    xi = math.exp((.792 + .681 * math.sqrt(sg)) * (be + .1)) / (192 + .2595 * sg)
    ef = math.exp(-138 / sg)
    Q = 250 + 1116 * M
    uf = min(U * 196.85 * f["waf"], .9 * IR if IR > 0 else 0)
    C = 7.47 * math.exp(-.133 * sg ** .55)
    Bx = .02526 * sg ** .54
    E = .715 * math.exp(-3.59e-4 * sg)
    pw = C * uf ** Bx * (be / bo) ** -E if uf > 0 else 0
    R = IR * xi * (1 + pw) / (rb * ef * Q)
    I = IR * (384 / sg) * R / 60 * 3.459      # Byram: IR x tempo de residência x R
    return R * .3048, I


def arrival(fuel, seeds, bbox_km, hours, T, H, U, D, P):
    """Tempo mínimo de percurso (h) em grade local. seeds: [(x,y)] km. Séries horárias; D = para onde sopra (rad, matemático)."""
    n = 121
    L = bbox_km
    dx = 2 * L / (n - 1)
    ros, ecc = [], []
    wet = 0.
    for i in range(hours):
        wet = wet * .82 + P[i]                   # memória da chuva: folhas secam em horas
        M = float(moisture(T[i], H[i])) + min(.35, .06 * wet)
        r, _ = rothermel(fuel, M, U[i])
        lw = min(.936 * math.exp(.2566 * U[i] * 2.237 * FUEL[fuel]["waf"]) + .461 * math.exp(-.1548 * U[i] * 2.237 * FUEL[fuel]["waf"]) - .397, 8)
        lw = max(lw, 1.0001)
        ros.append(r * 60 / 1000 * (.35 if fuel != "floresta" else .6))   # km/h; fator de continuidade da paisagem (estradas, rios, aceiros)
        ecc.append(math.sqrt(lw * lw - 1) / lw)
    A = np.full((n, n), np.inf)
    pq = []
    for x, y in seeds:
        j, i = int(round((x + L) / dx)), int(round((y + L) / dx))
        if 0 <= i < n and 0 <= j < n and A[i, j] > 0:
            A[i, j] = 0
            pq.append((0., i, j))
    heapq.heapify(pq)
    nb = [(a, b, math.hypot(a, b) * dx, math.atan2(a, b)) for a in range(-2, 3) for b in range(-2, 3) if (a or b) and math.gcd(a, b) == 1]
    cosT = [[math.cos(q[3] - D[h]) for q in nb] for h in range(hours)]
    while pq:
        t, i, j = heapq.heappop(pq)
        if t > A[i, j] or t >= hours:
            continue
        for k, (a, b, dist, _) in enumerate(nb):
            y, x = i + a, j + b
            if not (0 <= y < n and 0 <= x < n) or A[y, x] <= t:
                continue
            tt, rem = t, dist
            while rem > 0 and tt < hours:       # integra a velocidade hora a hora
                h = int(tt)
                v = ros[h] * (1 - ecc[h]) / (1 - ecc[h] * cosT[h][k])
                left = h + 1 - tt
                if v * left >= rem:
                    tt += rem / v
                    rem = 0
                else:
                    rem -= v * left
                    tt = h + 1.
            if rem <= 0 and tt < A[y, x]:
                A[y, x] = tt
                heapq.heappush(pq, (tt, y, x))
    return A, dx, ros
