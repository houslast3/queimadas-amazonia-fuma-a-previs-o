"""Animais com transmissor (OCEARCH, Tamar, Siguiendo Ballenas, Movebank) e avistamentos (iNaturalist, GBIF)."""
import asyncio, csv, io, json, re, time
from datetime import datetime
import numpy as np
from bs4 import BeautifulSoup
from ..core import SourceError, fetch, fetch_json, hub, LAT0, LAT1, LON0, LON1
from ..models import motion

PT = {"Carcharodon carcharias": "Tubarão-branco", "Galeocerdo cuvier": "Tubarão-tigre", "Chelonia mydas": "Tartaruga-verde",
      "Caretta caretta": "Tartaruga-cabeçuda", "Dermochelys coriacea": "Tartaruga-de-couro", "Lepidochelys olivacea": "Tartaruga-oliva",
      "Isurus oxyrinchus": "Tubarão-mako", "Prionace glauca": "Tubarão-azul", "Rhincodon typus": "Tubarão-baleia",
      "Carcharhinus leucas": "Tubarão-cabeça-chata", "Sphyrna mokarran": "Tubarão-martelo-grande", "Sphyrna lewini": "Tubarão-martelo",
      "Sphyrnidae": "Tubarão-martelo", "Carcharhinus obscurus": "Tubarão-fidalgo", "Carcharias taurus": "Tubarão-mangona",
      "Carcharhinus falciformis": "Tubarão-seda", "Carcharhinus limbatus": "Tubarão-galha-preta", "Xiphias gladius": "Peixe-espada",
      "Arctocephalus townsendi": "Lobo-marinho-de-guadalupe", "Alligator mississippiensis": "Jacaré-americano",
      "Delphinus capensis": "Golfinho-comum", "Phoca vitulina": "Foca-comum", "Eubalaena australis": "Baleia-franca-austral",
      "Cathartes aura": "Urubu-de-cabeça-vermelha", "Panthera onca": "Onça-pintada", "Ciconia ciconia": "Cegonha-branca",
      "Larus fuscus": "Gaivota-de-asa-escura", "Larus argentatus": "Gaivota-prateada", "Phoebastria irrorata": "Albatroz-das-galápagos"}


def group(sp, cat=""):
    s = (sp + " " + cat).lower()
    if re.search(r"whale shark|shark|carch|sphyrn|isurus|prionace|galeocerdo|rhincodon", s):
        return "tubarao"
    if re.search(r"turtle|chelonia|caretta|dermochelys|lepidochelys|tartaruga", s):
        return "tartaruga"
    if re.search(r"whale|dolphin|eubalaena|delphinus|globicephala|megaptera|balaen", s):
        return "baleia"
    if re.search(r"cathartes|ciconia|larus|phoebastria|aves|bird", s):
        return "ave"
    if re.search(r"panthera|puma|seal|phoca|arctocephalus", s):
        return "mamifero"
    return "outro"


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def animal(aid, name, sp, src, url, pts, **kw):
    """pts: lista (t, lat, lon, erro_km). Filtra saltos impossíveis e estima posição atual."""
    pts = sorted({int(p[0]): p for p in pts}.values())
    g = kw.pop("group", None) or group(sp)
    pts = motion.despike(pts, vmax={"ave": 130, "baleia": 22, "tubarao": 25, "tartaruga": 12}.get(g, 30))
    return dict(id=aid, name=name, sp=sp, pt=PT.get(sp, sp), group=g, src=src, url=url, pts=pts, **kw) if pts else None


async def ocearch():
    d = await fetch_json("https://www.mapotic.com/api/v1/maps/3413/pois.geojson/", ttl=240)
    now = time.time()
    feats = [f for f in d["features"] if f["properties"].get("last_move_datetime")]
    feats.sort(key=lambda f: f["properties"]["last_move_datetime"], reverse=True)
    live, old = [], []
    sem = asyncio.Semaphore(4)

    async def one(f):
        p = f["properties"]
        t = _ts(p["last_move_datetime"])
        m = re.match(r"\s*(.*?)\s*\(([^)]*)\)", p["species"] or "")
        sp = (m.group(2) if m else p["species"] or "").replace(" species", "").strip()
        base = dict(aid=f"oc{p['id']}", name=p["name"], sp=sp, src="ocearch", url=f"https://www.ocearch.org/tracker/detail/{p['slug']}",
                    img=p.get("image"), sex={"Female": "fêmea", "Male": "macho"}.get(p.get("gender")), length=p.get("length"),
                    weight=p.get("weight"), tagged=p.get("tag_location"), group=group(p["species"] or "", str(p.get("category_name"))))
        lo, la = f["geometry"]["coordinates"][:2]
        if now - t < 75 * 86400:
            async with sem:
                try:
                    mv = await fetch_json(f"https://www.mapotic.com/api/v1/maps/3413/pois/{p['id']}/motion/",
                                          ttl=300 if now - t < 3 * 86400 else 6 * 3600)
                    pts = [(_ts(q["dt_move"]), q["point"]["coordinates"][1], q["point"]["coordinates"][0], 1.5) for q in mv]
                except SourceError:
                    pts = []
            live.append(animal(pts=pts or [(t, la, lo, 1.5)], **base))
        else:
            old.append(dict(id=base["aid"], name=p["name"], pt=PT.get(sp, sp), group=base["group"], lat=la, lon=lo, t=int(t)))
    await asyncio.gather(*[one(f) for f in feats])
    await store("ocearch", [a for a in live if a])
    hub.put("animals_old", sorted(old, key=lambda a: -a["t"]))
    return dict(count=len(live), data_time=max(a["pts"][-1][0] for a in live if a) if live else None,
                note=f"{len(live)} transmitindo nos últimos 75 dias; {len(old)} silenciosos")


ARGOS = {"3": .25, "2": .5, "1": 1.5, "0": 5, "A": 6, "B": 12, "Z": 30}


async def ballenas():
    h = (await fetch("https://siguiendoballenas.org/", ttl=12 * 3600)).decode("utf8", "ignore")
    ids = re.findall(r"wildlifecomputers\.com/data/map/\?id=([0-9a-f]+)", h)
    if not ids:
        raise SourceError("mapa da temporada não encontrado na página")
    d = json.loads(await fetch("https://my.wildlifecomputers.com/data/map/data/", method="POST",
                               data={"data": json.dumps({"id": ids[0]})}, ttl=1500))
    out = []
    for x in d["deployments"]:
        name = re.sub(r"^Name:\s*", "", x.get("title") or "?")
        pts = [(l["date"], l["latitude"], l["longitude"], ARGOS.get((l.get("notes") or "").split()[-1:][0] if l.get("notes") else "A", 6))
               for l in x["locations"]]
        out.append(animal("sb" + x["_id"]["$oid"][-8:], name, "Eubalaena australis", "ballenas",
                          f"https://siguiendoballenas.org/inicio/{name.lower()}/", pts, tagged="Península Valdés, Argentina"))
    out = [a for a in out if a and time.time() - a["pts"][-1][0] < 150 * 86400]
    await store("ballenas", out)
    return dict(count=len(out), data_time=max(a["pts"][-1][0] for a in out))


async def tamar():
    U = "https://telemetria.tamar.org.br"
    h = (await fetch(U + "/", ttl=6 * 3600)).decode("utf8", "ignore")
    m = re.search(r'switchAnimals = JSON\.parse\("(.*?)"\);', h, re.S)
    if not m:
        raise SourceError("lista de tartarugas não encontrada na página")
    an = json.loads(json.loads('"' + m.group(1).replace("\\'", "'") + '"'))
    q = [("ptts[]", a["ptt_number"]) for a in an] + [("ptts_interval", "360")]
    d = await fetch_json(U + "/public/api/ptt-positioning-data", q, ttl=3600, headers={"X-Requested-With": "XMLHttpRequest"})
    out = []
    for a in an:
        p = d.get(a["ptt_number"]) or {}
        gps = p.get("fast_gps") or []
        pts = [(x["date"], x["latitude"], x["longitude"], .3) for x in gps]
        if pts:
            out.append(animal("tm" + a["ptt_number"], a["name"].split(" - ")[0], "Dermochelys coriacea", "tamar", U, pts,
                              sex="fêmea", tagged="Reserva Biológica de Comboios, ES"))
    out = [a for a in out if a]
    await store("tamar", out)
    return dict(count=len(out), data_time=max(a["pts"][-1][0] for a in out),
                note=f"{sum(time.time() - a['pts'][-1][0] < 20 * 86400 for a in out)} com sinal nos últimos 20 dias")


async def movebank():
    """Aves com GPS em estudos abertos sem conta. O site limita acessos; a coleta é bem espaçada."""
    out = []
    since = int((time.time() - 200 * 86400) * 1000)
    for sid, nm in ((481458, "Urubus – Acopian Center / Hawk Mountain"), (24442409, "Cegonhas – LifeTrack"), (1258895879, "Gaivotas – Países Baixos")):
        d = await fetch_json("https://www.movebank.org/movebank/service/public/json",
                             dict(study_id=sid, sensor_type="gps", timestamp_start=since, max_events_per_individual=400),
                             ttl=6 * 3600, retries=0)
        for x in d.get("individuals", []):
            pts = [(l["timestamp"] / 1000, l["location_lat"], l["location_long"], .05) for l in x["locations"]]
            sp = x.get("individual_taxon_canonical_name") or "Aves"
            a = animal(f"mb{sid}-{x['individual_local_identifier']}", x["individual_local_identifier"], sp, "movebank",
                       f"https://www.movebank.org/cms/webapp?gwt_fragment=page=studies,path=study{sid}", pts, group="ave", tagged=nm)
            if a and time.time() - a["pts"][-1][0] < 60 * 86400:
                out.append(a)
        await asyncio.sleep(20)
    await store("movebank", out)
    return dict(count=len(out), data_time=max((a["pts"][-1][0] for a in out), default=None))


async def jaguars():
    """Arquivo aberto (CC0): onças do Pantanal com colar GPS. Histórico, não é ao vivo."""
    b = await fetch("https://datarepository.movebank.org/server/api/core/bitstreams/6e6e50c2-5ca9-4092-af15-d3bf967dd8e5/content", ttl=11 * 86400)

    def parse():
        tr = {}
        for r in csv.DictReader(io.StringIO(b.decode("utf8"))):
            if r["visible"] == "true" and r["location-lat"]:
                tr.setdefault(r["individual-local-identifier"], []).append(
                    (_ts(r["timestamp"].split(".")[0] + "+00:00"), float(r["location-lat"]), float(r["location-long"]), .02))
        return [a for a in (animal("jg" + k, k, "Panthera onca", "jaguar", "https://datarepository.movebank.org/", v[:: max(1, len(v) // 1500)],
                                   group="mamifero", tagged="Pantanal, Brasil", archive=True) for k, v in tr.items()) if a]
    out = await asyncio.to_thread(parse)
    await store("jaguar", out)
    return dict(count=len(out), data_time=max(a["pts"][-1][0] for a in out), note="arquivo histórico 2008–2016, não é ao vivo")


async def store(src, lst):
    def est():
        for a in lst:
            if not a.get("archive"):
                a["now"] = motion.nowcast(a["pts"], a["group"])
    await asyncio.to_thread(est)
    allv = dict(hub.get("animals_by") or {})
    allv[src] = lst
    hub.data["animals_by"] = allv
    hub.put("animals", [a for v in allv.values() for a in v])


INAT = "https://api.inaturalist.org/v2/observations"
FIELDS = "(id:!t,created_at:!t,time_observed_at:!t,observed_on:!t,location:!t,obscured:!t,place_guess:!t,quality_grade:!t,taxon:(id:!t,name:!t,preferred_common_name:!t,iconic_taxon_name:!t),photos:(url:!t,attribution:!t))"


def _obs(o, grp):
    if not o.get("location") or not o.get("taxon"):
        return None
    la, lo = map(float, o["location"].split(","))
    ph = (o.get("photos") or [None])[0]
    ts = o.get("time_observed_at") or ((o.get("observed_on") or "") + "T12:00:00-03:00")
    try:
        t = _ts(ts)
    except ValueError:
        return None
    return dict(id=o["id"], g=grp, lat=round(la, 4), lon=round(lo, 4), t=int(t), c=int(_ts(o["created_at"])), sp=o["taxon"]["name"], tid=o["taxon"]["id"],
                pt=o["taxon"].get("preferred_common_name") or o["taxon"]["name"], place=o.get("place_guess"), obs=o.get("obscured"),
                img=ph["url"] if ph else None, by=ph["attribution"] if ph else None)


async def sightings():
    now = time.time()
    jobs = [("ave", dict(iconic_taxa="Aves"), 2), ("mamifero", dict(iconic_taxa="Mammalia"), 1), ("reptil", dict(iconic_taxa="Reptilia"), 1),
            ("anfibio", dict(iconic_taxa="Amphibia"), 1), ("flora", dict(iconic_taxa="Plantae"), 1), ("cetaceo", dict(taxon_id=152871), 1)]
    out = []
    for g, p, pages in jobs:
        for pg in range(1, pages + 1):
            d = await fetch_json(INAT, dict(nelat=8, nelng=-32, swlat=-34, swlng=-74, per_page=200, page=pg, order_by="observed_on" if g == "cetaceo" else "created_at",
                                            geo="true", locale="pt-BR", preferred_place_id=6878, captive="false", fields=FIELDS, **p), ttl=280)
            out += [x for x in (_obs(o, g) for o in d["results"]) if x]
            await asyncio.sleep(1.1)
    prev = {o["id"]: o for o in hub.get("sightings") or []}
    new = [o for o in out if o["id"] not in prev]
    for o in out:
        prev[o["id"]] = o
    lst = sorted((o for o in prev.values() if now - max(o["t"], o["c"]) < 30 * 86400 or o["g"] == "cetaceo"), key=lambda o: -o["c"])[:3000]
    first = hub.get("sightings") is None
    hub.put("sightings", lst)
    if new and not first:
        hub.emit({"type": "sightings", "items": sorted(new, key=lambda o: -o["c"])[:12]})
    return dict(count=len(lst), data_time=max(o["c"] for o in lst), note=f"{len(new)} novos nesta coleta" if not first else None)


async def search(q):
    d = await fetch_json("https://api.inaturalist.org/v1/taxa/autocomplete", dict(q=q, locale="pt-BR", preferred_place_id=6878, per_page=20), ttl=86400)
    from unicodedata import normalize
    f = lambda s: normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    k = f(q)
    # espécies cujo nome popular começa com o termo vêm primeiro; gêneros e famílias, depois
    order = lambda t: (f(t.get("preferred_common_name")) != k, k not in f(t.get("preferred_common_name")), t["rank"] not in ("species", "subspecies"), not f(t.get("preferred_common_name")).startswith(k), -(t.get("observations_count") or 0))
    return [dict(id=t["id"], name=t["name"], pt=t.get("preferred_common_name") or t["name"], rank=t["rank"], g=t.get("iconic_taxon_name"),
                 img=(t.get("default_photo") or {}).get("square_url"), n=t.get("observations_count")) for t in sorted(d["results"], key=order)
            if t.get("iconic_taxon_name") in ("Aves", "Mammalia", "Reptilia", "Amphibia", "Plantae", "Actinopterygii", "Animalia", "Insecta", "Arachnida")]


async def species(tid, route=True):
    """Dossiê de espécie: registros recentes + rota sazonal por centro mensal de avistamentos no GBIF."""
    t = (await fetch_json(f"https://api.inaturalist.org/v1/taxa/{tid}", dict(locale="pt-BR", preferred_place_id=6878), ttl=5 * 86400))["results"][0]
    rec = await fetch_json(INAT, dict(taxon_id=tid, nelat=20, nelng=-20, swlat=-56, swlng=-95, per_page=200, order_by="observed_on", geo="true",
                                      locale="pt-BR", fields=FIELDS), ttl=900)
    pts = [x for x in (_obs(o, "sp") for o in rec["results"]) if x]
    mt = await fetch_json("https://api.gbif.org/v1/species/match", dict(name=t["name"]), ttl=11 * 86400) if route else {}
    key = mt.get("usageKey")
    months, total, shift = [], 0, 0
    if key:
        months, total, shift = await seasonal(key, mt.get("classKey"))
    s = t.get("conservation_status") or {}
    return dict(id=tid, name=t["name"], pt=t.get("preferred_common_name") or t["name"], g=t.get("iconic_taxon_name"),
                img=(t.get("default_photo") or {}).get("medium_url"), by=(t.get("default_photo") or {}).get("attribution"),
                wiki=BeautifulSoup(t.get("wikipedia_summary") or "", "html.parser").get_text().replace("(", " (").replace("  ", " ")[:520],
                status=s.get("status_name") or s.get("status"), points=pts, months=months, total=total,
                shift_km=round(shift), migratory=bool(t.get("iconic_taxon_name") == "Aves" and shift > 900 and total > 600 and _cyclic(months)))



LAB = [(a, a + 8) for a in range(-56, 60, 8)]
LOB = [(a, a + 10) for a in range(-130, -30, 10)]


async def _bands(key):
    """Contagem mês x faixa de latitude/longitude, por facetas do GBIF (todos os registros, sem amostragem)."""
    async def one(la, lo):
        d = await fetch_json("https://api.gbif.org/v1/occurrence/search",
                             dict(taxonKey=key, hasCoordinate="true", hasGeospatialIssue="false", year="2015,2026", limit=0, facet="month", facetLimit=12,
                                  decimalLatitude=f"{la[0]},{la[1]}", decimalLongitude=f"{lo[0]},{lo[1]}"), ttl=11 * 86400)
        v = np.zeros(12)
        for c in d["facets"][0]["counts"] if d.get("facets") else []:
            v[int(c["name"]) - 1] = c["count"]
        return v
    A = await asyncio.gather(*[one(b, (-130, -30)) for b in LAB], *[one((-56, 60), b) for b in LOB])
    return np.array(A[:len(LAB)]), np.array(A[len(LAB):])


def _cyclic(months):
    """Migração verdadeira é um vaivém suave no ano; ruído de amostragem não é."""
    m = [(o["m"], o["lat"]) for o in months if "lat" in o]
    if len(m) < 10:
        return False
    a, y = np.array([x[0] for x in m]) * np.pi / 6, np.array([x[1] for x in m])
    X = np.c_[np.ones(len(a)), np.cos(a), np.sin(a)]
    r = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
    return bool(r.var() < .3 * y.var())


async def seasonal(key, cls):
    """Centro mensal de ocorrência, corrigido pelo esforço de observação (razão espécie / classe em cada faixa)."""
    (sa, so), (ca, co) = await asyncio.gather(_bands(key), _bands(cls or 212))
    n = sa.sum(0)
    ra, ro = np.where(ca > 200, sa / np.maximum(ca, 1), 0), np.where(co > 200, so / np.maximum(co, 1), 0)
    ya, yo = np.array([sum(b) / 2 for b in LAB]), np.array([sum(b) / 2 for b in LOB])
    out = []
    for m in range(12):
        if n[m] < 15 or ra[:, m].sum() == 0 or ro[:, m].sum() == 0:
            out.append(dict(m=m + 1, n=int(n[m])))
            continue
        la = float((ra[:, m] * ya).sum() / ra[:, m].sum())
        lo = float((ro[:, m] * yo).sum() / ro[:, m].sum())
        out.append(dict(m=m + 1, n=int(n[m]), lat=round(la, 2), lon=round(lo, 2), sd=round(float(np.sqrt((ra[:, m] * (ya - la) ** 2).sum() / ra[:, m].sum())), 1)))
    lat = [o["lat"] for o in out if "lat" in o]
    return out, int(n.sum()), (max(lat) - min(lat)) * 111 if lat else 0

