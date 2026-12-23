"""Fuga e sobrevivência: velocidade máxima por massa corporal (Hirt et al. 2017) contra a frente de fogo;
mortalidade direta de referência de Jolly et al. (2022)."""
import math

MASS = {  # kg, massa adulta típica por gênero
    "Ara": 1.1, "Amazona": .45, "Orthopsittaca": .37, "Pionus": .25, "Brotogeris": .06, "Aratinga": .12, "Eupsittula": .09, "Psittacara": .16, "Ramphastos": .6, "Pteroglossus": .25,
    "Harpia": 6.5, "Rupornis": .27, "Buteogallus": .9, "Caracara": 1.1, "Milvago": .3, "Cathartes": 1.4, "Coragyps": 1.8, "Sarcoramphus": 3.5, "Crax": 3.0, "Penelope": 1.4,
    "Ortalis": .5, "Mitu": 3.0, "Pauxi": 3.0, "Aburria": 1.2, "Opisthocomus": .8, "Ardea": 1.0, "Bubulcus": .35, "Egretta": .35, "Butorides": .2, "Tigrisoma": .85, "Jabiru": 6.5, "Mycteria": 2.4, "Mesembrinibis": .75,
    "Anhinga": 1.2, "Nannopterum": 1.3, "Vanellus": .32, "Jacana": .11, "Crotophaga": .11, "Guira": .14, "Piaya": .1, "Megaceryle": .3, "Chloroceryle": .06, "Pitangus": .06,
    "Tyrannus": .04, "Tyrannulus": .008, "Myiozetetes": .027, "Turdus": .065, "Thraupis": .035, "Ramphocelus": .027, "Coereba": .01, "Volatinia": .01, "Sporophila": .01, "Psarocolius": .35, "Cacicus": .09, "Columbina": .04, "Patagioenas": .25, "Leptotila": .15,
    "Phaethornis": .005, "Thalurania": .0045, "Dryocopus": .19, "Campephilus": .24, "Celeus": .11, "Tinamus": 1.1, "Crypturellus": .4, "Rhea": 23, "Cariama": 1.6, "Psophia": 1.2, "Athene": .16, "Tyto": .4, "Dendrocygna": .75, "Cairina": 2.8,
    "Panthera": 90, "Puma": 50, "Leopardus": 8, "Herpailurus": 5, "Tapirus": 200, "Tayassu": 32, "Dicotyles": 21, "Pecari": 21, "Mazama": 25, "Subulo": 18, "Passalites": 17, "Ozotoceros": 32, "Blastocerus": 100, "Hydrochoerus": 50, "Cuniculus": 9, "Dasyprocta": 4,
    "Myrmecophaga": 32, "Tamandua": 5, "Cyclopes": .25, "Bradypus": 4.3, "Choloepus": 6.5, "Priodontes": 40, "Dasypus": 4, "Euphractus": 4.7, "Cabassous": 4, "Chrysocyon": 25, "Cerdocyon": 6, "Speothos": 6, "Atelocynus": 9, "Nasua": 4.5, "Procyon": 6, "Potos": 3, "Eira": 4.5, "Lontra": 9, "Pteronura": 28,
    "Alouatta": 6.5, "Ateles": 8.5, "Lagothrix": 7.5, "Sapajus": 3, "Cebus": 2.6, "Saimiri": .8, "Saguinus": .5, "Leontocebus": .4, "Mico": .35, "Callithrix": .32, "Plecturocebus": 1, "Aotus": .9, "Pithecia": 2.2, "Cacajao": 3, "Chiropotes": 3, "Didelphis": 1.2, "Philander": .4, "Coendou": 4, "Inia": 130, "Sotalia": 45, "Trichechus": 380, "Sciurus": .5, "Notosciurus": .3, "Urosciurus": .6,
    "Caiman": 25, "Melanosuchus": 150, "Paleosuchus": 12, "Iguana": 4, "Tupinambis": 2, "Salvator": 4, "Ameiva": .05, "Tropidurus": .03, "Boa": 12, "Corallus": 1.2, "Epicrates": 2, "Eunectes": 35, "Bothrops": .5, "Lachesis": 4, "Crotalus": 1.5, "Micrurus": .15, "Chironius": .4, "Podocnemis": 12, "Chelonoidis": 7, "Chelus": 8, "Hemidactylus": .004, "Dracaena": 2.5, "Uranoscodon": .04, "Plica": .05,
    "Rhinella": .25, "Boana": .008, "Osteocephalus": .015, "Phyllomedusa": .02, "Leptodactylus": .08, "Dendrobates": .003, "Ameerega": .003, "Ceratophrys": .2, "Pipa": .1}
SLOW = {"Bradypus": .25, "Choloepus": .5, "Cyclopes": .4, "Chelonoidis": .35, "Podocnemis": .8, "Chelus": .3, "Coendou": 1.5}     # km/h: exceções conhecidas à regra geral
REFUGE = {"Priodontes", "Dasypus", "Euphractus", "Cabassous", "Cuniculus", "Caiman", "Melanosuchus", "Paleosuchus", "Eunectes", "Podocnemis", "Chelus", "Lontra", "Pteronura", "Hydrochoerus", "Inia", "Sotalia", "Trichechus", "Pipa", "Athene", "Lachesis"}
CLS = dict(Aves=("Aves", .05, "voo", .45, 120), Mammalia=("Mamíferos", 2., "corrida", .28, 60), Reptilia=("Répteis", .15, "corrida", .10, 6),
           Amphibia=("Anfíbios", .015, "corrida", .07, 4), Insecta=("Insetos", .0005, "voo", .25, 20), Arachnida=("Aracnídeos", .002, "corrida", .08, 4))
FLIGHTLESS = {"Rhea", "Cariama", "Psophia", "Tinamus", "Crypturellus"}


def vmax(m, mode):
    """Hirt et al. 2017, Nat. Ecol. Evol. 1:1116 (km/h, m em kg)."""
    a, b, h, i = dict(voo=(142.8, .24, 2.4, -.72), corrida=(25.5, .26, 22., -.6), nado=(11.2, .36, 19.5, -.56))[mode]
    return a * m ** b * (1 - math.exp(-h * m ** i))


def assess(genus, cls, ros_kmh, severe):
    nm, m0, mode, frac, dur = CLS.get(cls, CLS["Mammalia"])
    m = MASS.get(genus)
    known = m is not None
    m = m or m0
    if genus in FLIGHTLESS:
        mode, frac = "corrida", .3
    vm = vmax(m, mode)
    vs = vm * frac
    if genus in SLOW:
        vm = SLOW[genus] * 1.6
        vs = SLOW[genus]
        dur = 60
    if cls == "Mammalia" and genus not in SLOW:
        dur = min(150, 45 * max(m, .1) ** .2)
    dist = vs * dur / 60
    # chance de ficar à frente do fogo: razão de velocidades + alcance do fôlego até sair do caminho (~1,5 km)
    if ros_kmh < .005:
        pe = .98
    else:
        pe = 1 / (1 + math.exp(-1.6 * math.log(max(vs, .01) / ros_kmh) - .5 * math.log(max(dist, .01) / 1.5)))
    if genus in REFUGE:
        pe = max(pe, .75)        # toca, água ou abrigo
    base, lo, hi = (7., 2., 21.) if severe else (2., 1., 7.)     # % de mortalidade direta (Jolly et al. 2022)
    k = .3 + 3.7 * (1 - pe)
    f = lambda x: round(min(x * k, 95), 1)
    return dict(cls=nm, mass=m, known=known, mode="voo" if mode == "voo" else ("rastejo/salto" if cls in ("Reptilia", "Amphibia") else "corrida"),
                vmax=round(vm, 1), vsus=round(vs, 2), dur=round(dur), dist=round(dist, 2), escape=round(pe, 3), refuge=genus in REFUGE,
                mort=f(base), mort_lo=f(lo), mort_hi=f(hi), surv=round(100 - f(base), 1))
