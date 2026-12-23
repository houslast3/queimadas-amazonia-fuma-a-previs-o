"""Núcleo: rede com cache em disco, registro de fontes, agendador e eventos em tempo real."""
from __future__ import annotations
import contextvars, zlib, asyncio, hashlib, json, logging, struct, time
from pathlib import Path
from urllib.parse import urlparse
import aiohttp
import numpy as np

log = logging.getLogger("vigia")
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
UA = "Mozilla/5.0 (compatible; VigiaAmazonia/1.0; uso educacional e ambiental)"

# Domínio principal: América do Sul tropical
LAT0, LAT1, LON0, LON1 = -35.0, 12.5, -82.5, -32.5


class SourceError(Exception):
    pass


class Hub:
    """Estado em memória + versões + assinantes SSE."""

    def __init__(self):
        self.data: dict[str, object] = {}
        self.version: dict[str, int] = {}
        self.sources: dict[str, dict] = {}
        self.subs: set[asyncio.Queue] = set()

    def put(self, key, value):
        self.data[key] = value
        self.version[key] = int(time.time() * 1000)
        self.emit({"type": "update", "key": key, "v": self.version[key]})

    def get(self, key, default=None):
        return self.data.get(key, default)

    def emit(self, msg):
        for q in list(self.subs):
            if q.qsize() < 200:
                q.put_nowait(msg)

    def source(self, sid, **kw):
        s = self.sources.setdefault(sid, dict(id=sid, state="aguardando", last_ok=None, last_try=None,
                                              ms=None, count=None, data_time=None, error=None))
        s.update(kw)
        return s


hub = Hub()
_session: aiohttp.ClientSession | None = None
_host_sem: dict[str, asyncio.Semaphore] = {}
PACE = {"api.gbif.org": .28, "api.inaturalist.org": .8}     # intervalo mínimo entre pedidos, em segundos
_next: dict[str, float] = {}


async def session():
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(
            headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"},
            timeout=aiohttp.ClientTimeout(total=180, connect=20),
            connector=aiohttp.TCPConnector(limit=24, ttl_dns_cache=600))
    return _session


async def close():
    if _session:
        await _session.close()


def _path(key):
    return CACHE / (hashlib.sha1(key.encode()).hexdigest() + ".bin")


# coletas em que alguma resposta veio da última cópia em disco, para a tela avisar que o dado está atrasado
_stale = contextvars.ContextVar("stale", default=None)


def _read(p):
    b = p.read_bytes()
    try:
        return zlib.decompress(b)
    except zlib.error:
        return b


def _write(p, b):
    t = p.with_suffix(".tmp")
    t.write_bytes(zlib.compress(b, 5))
    t.replace(p)


async def fetch(url, params=None, ttl=0, method="GET", data=None, headers=None, retries=2, timeout=120, stale_ok=True):
    """Baixa bytes. `ttl` em segundos usa cache em disco; em caso de falha devolve a última cópia."""
    key = method + url + json.dumps(params, sort_keys=True, default=str) + str(data)
    p = _path(key)
    if ttl and p.exists() and time.time() - p.stat().st_mtime < ttl:
        return await asyncio.to_thread(_read, p)
    host = urlparse(url).netloc
    sem = _host_sem.setdefault(host, asyncio.Semaphore(4))
    err = None
    for i in range(retries + 1):
        try:
            async with sem:
                if host in PACE:
                    w = max(0, _next.get(host, 0) - time.time())
                    _next[host] = time.time() + w + PACE[host]
                    await asyncio.sleep(w)
                s = await session()
                async with s.request(method, url, params=params, data=data, headers=headers,
                                     timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    body = await r.read()
                    if r.status == 429:
                        raise SourceError("limite de uso do site atingido (HTTP 429), tentando de novo mais tarde")
                    if r.status >= 400:
                        raise SourceError(f"HTTP {r.status}")
            if ttl:
                await asyncio.to_thread(_write, p, body)
            return body
        except SourceError as e:
            err = e
            if "429" in str(e) and host == "api.gbif.org":
                await asyncio.sleep(6)
            elif "HTTP 4" in str(e):
                break
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            err = SourceError(f"sem resposta ({type(e).__name__})")
        if i < retries:
            await asyncio.sleep(1.5 * (i + 1))
    if stale_ok and ttl and p.exists() and time.time() - p.stat().st_mtime < max(ttl * 20, 86400):
        if _stale.get() is not None:
            _stale.get().append(p.stat().st_mtime)
        return await asyncio.to_thread(_read, p)
    raise err or SourceError("falha desconhecida")


async def fetch_json(url, params=None, **kw):
    b = await fetch(url, params, **kw)
    try:
        return json.loads(b)
    except ValueError:
        raise SourceError("resposta não é JSON")


def prune_cache(max_age=12 * 86400):
    now = time.time()
    for f in CACHE.glob("*.bin"):
        if now - f.stat().st_mtime > max_age:
            f.unlink(missing_ok=True)


async def run_source(sid, fn):
    s = hub.source(sid)
    t0 = time.time()
    s["last_try"] = t0
    s["state"] = "buscando" if s["last_ok"] is None else s["state"]
    old = []
    _stale.set(old)
    try:
        info = await fn() or {}
        s.update(state="atrasado" if old else "ok", last_ok=min(old) if old else time.time(), ms=int((time.time() - t0) * 1000), error=None, **info)
        ok = True
    except asyncio.CancelledError:
        raise
    except Exception as e:  # uma fonte fora do ar nunca derruba o sistema
        s.update(state="erro", error=str(e)[:180] or type(e).__name__)
        if not isinstance(e, SourceError):
            log.exception("fonte %s", sid)
        else:
            log.warning("fonte %s: %s", sid, e)
        ok = False
    hub.emit({"type": "source", "source": s})
    return ok


async def loop_source(sid, fn, every, delay=0, retry=60):
    """Repete a coleta; em erro usa espera progressiva."""
    if delay:
        await asyncio.sleep(delay)
    fails = 0
    while True:
        ok = await run_source(sid, fn)
        fails = 0 if ok else fails + 1
        await asyncio.sleep(every if ok else min(every, retry * 2 ** min(fails - 1, 5)))


def pack(header, arrays):
    """Formato binário simples: uint32 tamanho do cabeçalho + JSON + blocos alinhados em 4 bytes."""
    blocks, off, meta = [], 0, {}
    for k, a in arrays.items():
        a = np.ascontiguousarray(a)
        b = a.tobytes()
        meta[k] = dict(o=off, n=int(a.size), t=a.dtype.str.lstrip("<|"), shape=list(a.shape))
        pad = (-len(b)) % 4
        blocks.append(b + b"\0" * pad)
        off += len(b) + pad
    h = json.dumps({**header, "arrays": meta}, ensure_ascii=False).encode()
    h += b" " * ((-len(h)) % 4)
    return struct.pack("<I", len(h)) + h + b"".join(blocks)


def km(lat1, lon1, lat2, lon2):
    """Distância haversine (km), vetorizada."""
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
