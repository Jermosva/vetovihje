"""Yhdistelmävedot: kuinka saman ottelun pelaajavedot riippuvat toisistaan, ja pitääkö kertolasku eri otteluissa.

python analyysi/yhdistelmat.py Liiga     (noin minuutti, vaatii numpyn ja scipyn)
python analyysi/yhdistelmat.py NHL       (noin kaksi minuuttia, hakee joukkuepelien tulokset kuten --testaa)
python analyysi/yhdistelmat.py kokoa     (kirjoittaa ../yhdistelma_malli.json, jota sivu käyttää)

Jokainen todennäköisyys on laskettu vain aiempien pelien datasta (samat walk-forward-testit kuin malleissa). Riippuvuus on
Gaussin kopulan korrelaatio: 0 = vedot osuvat toisistaan riippumatta. Se sovitetaan kaudella 2025–26 ja tarkistetaan
kaudella 2026–27. Käyttöön tulee molempien kausien arvo, jos tarkistuskausi parani, muuten 0. Tulokset: README.md.
"""
import itertools
import json
import os
import random
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from scipy.special import ndtri

JUURI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(JUURI))
VALI = JUURI / "analyysi" / "data"
VARMISTUS = date(2026, 9, 1)
MIN_PISTE_TN = 0.20            # pareihin vain pelaajat, joista vetoja tehdään
YV_RAJA = 120                  # ylivoimapelaaja: vähintään 2 min ylivoimaa / peli (5 viime peliä)
PAREJA = 60000                 # satunnaisotos paria / ryhmä ja kausi
MIN_PAREJA = 2000              # pienemmästä ryhmästä ei päätellä mitään: sivu käyttää ryhmää ilman _yv-päätettä
RAJAT = {"maalit": [1], "syotot": [1], "pisteet": [1, 2], "laukaukset": [2, 3], "yvpisteet": [1]}
TYYPIT = {"Liiga": ["maalit", "syotot", "pisteet"], "NHL": ["maalit", "syotot", "pisteet", "laukaukset", "yvpisteet"]}
SOLMUT, PAINOT = np.polynomial.legendre.leggauss(12)


# ===== ENNUSTEET =====
def liigan_rivit():
    import pelaajamalli as pm
    pelit, _ = pm.lue_pelit()
    kertoimet = pm.ottelukertoimet_testiin(pelit)
    asetukset = {"muoto_pelit": pm.MUOTO_PELIT, "kutistus_m": pm.KUTISTUS_MAALIT, "kutistus_s": pm.KUTISTUS_SYOTOT,
                 "muoto_paino": pm.MUOTO_PAINO, "ottelukerroin": pm.OTTELUKERROIN_PAINO}
    # keraa_ennusteet käy pelaajat samassa järjestyksessä: liitetään ketju
    pelaajat = iter([(p, r) for p in pelit if p["paiva"].isoformat() >= pm.ARVIOINTI_ALKAA and p["avain"] in kertoimet
                     for r in p["rivit"]])
    for e in pm.keraa_ennusteet(pelit, kertoimet):
        p, r = next(pelaajat)
        assert (p["avain"], r["joukkue"], r["m"], r["s"]) == (e["avain"], e["joukkue"], e["m"], e["s"])
        yield {"paiva": e["paiva"], "peli": p["avain"], "joukkue": r["joukkue"], "pp": r["paikka"], "ketju": r["ketju"], "yv": 0,
               "tn": pm.todennakoisyydet(*pm.lambdat(e, "malli", asetukset)),
               "maalit": e["m"], "syotot": e["s"], "pisteet": e["m"] + e["s"]}


def nhl_rivit():
    import nhl_pelaajamalli as nhl
    import poisson_malli
    pelit = nhl.lue_pelit(json.loads((JUURI / nhl.PELAAJADATA).read_text(encoding="utf-8")))
    ennusteet, _ = nhl.keraa_testiin(pelit, nhl.SAATO_ALKAA, poisson_malli.hae_pelit("NHL"), nhl.hae_joukkuenimet())
    missa = {(p["paiva"], r["id"]): (p["avain"], r["joukkue"], r["pp"]) for p in pelit for r in p["rivit"]}
    for e in ennusteet:
        if not e["pelasi"]:
            continue
        historia = e["historia"][:e["n"]]
        lam, _ = nhl.pelaajan_odotus(historia, e["paiva"], e["perus"], e["kerroin"], e["laukaustaso"])
        peli, joukkue, paikka = missa[(e["paiva"], e["id"])]
        viime = historia[-5:]
        yield {"paiva": e["paiva"], "peli": peli, "joukkue": joukkue, "pp": paikka, "ketju": None,
               "yv": sum(h[6] for h in viime) / len(viime) if viime else 0, "tn": nhl.todennakoisyydet(lam),
               "maalit": e["m"], "syotot": e["s"], "pisteet": e["m"] + e["s"], "laukaukset": e["l"], "yvpisteet": e["yv"]}


# ===== RIIPPUVUUS =====
def yhdessa(p1, p2, rho):
    # P(molemmat osuvat), kun taustalla on kaksi normaalijakaumaa korrelaatiolla rho. Sama kaava yhdistelmat.js:ssä
    a, b = ndtri(p1), ndtri(p2)
    summa = np.zeros_like(p1)
    for x, w in zip((SOLMUT + 1) / 2 * rho, PAINOT / 2 * rho):
        summa += w * np.exp(-(a * a - 2 * x * a * b + b * b) / (2 * (1 - x * x))) / (2 * np.pi * np.sqrt(1 - x * x))
    return p1 * p2 + summa


def ryhma(a, b):
    # Sama jako yhdistelmat.js:ssä (parinRyhma). HP-ryhmissä hyökkääjä on aina ensin
    if a["joukkue"] != b["joukkue"]:
        return "vastustajat"
    paikat = a["pp"] + b["pp"]
    if paikat == "HH" and a["ketju"] and a["ketju"] == b["ketju"] and a["ketju"] <= 4:
        return "sama_ketju"
    return "oma_" + paikat + ("_yv" if min(a["yv"], b["yv"]) >= YV_RAJA else "")


def tappio(p1, p2, y1, y2, rho):
    j = yhdessa(p1, p2, rho)
    solu = np.where(y1 & y2, j, np.where(y1, p1 - j, np.where(y2, p2 - j, 1 - p1 - p2 + j)))
    return -np.log(np.clip(solu, 1e-9, 1)).mean()


def paras_rho(osat):
    # Kultainen leikkaus: pienin keskimääräinen tappio yli rajojen (esim. pisteet 1+ ja 2+)
    f = lambda r: sum(tappio(*o, r) for o in osat)
    a, b, k = -0.4, 0.8, 0.618
    c, d = b - k * (b - a), a + k * (b - a)
    fc, fd = f(c), f(d)
    while b - a > 0.01:
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - k * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + k * (b - a)
            fd = f(d)
    return (a + b) / 2


def riippuvuudet(rivit, tyypit):
    pelit = defaultdict(list)
    for i, r in enumerate(rivit):
        if r["tn"]["pisteet_1"] >= MIN_PISTE_TN:
            pelit[r["peli"]].append(i)
    parit = defaultdict(list)
    for peli in pelit.values():
        for i, j in itertools.combinations(peli, 2):
            if rivit[i]["pp"] > rivit[j]["pp"]:          # "H" < "P"
                i, j = j, i
            parit[(ryhma(rivit[i], rivit[j]), rivit[i]["paiva"] >= VARMISTUS)].append((i, j))
    avaimet = [(t, k) for t in tyypit for k in RAJAT[t]]
    tn = {(t, k): np.clip([r["tn"][f"{t}_{k}"] for r in rivit], 1e-4, 0.9999) for t, k in avaimet}
    osui = {(t, k): np.array([r[t] >= k for r in rivit]) for t, k in avaimet}
    arpa = random.Random(1)
    tulos = {}
    for nimi in sorted({n for n, _ in parit}):
        otokset = []
        for kausi in (False, True):
            lista = parit[(nimi, kausi)]
            p = np.array(arpa.sample(lista, min(PAREJA, len(lista))))
            # Samanlaisten pelaajien järjestys on sattumaa: molemmat suunnat mukaan
            otokset.append(p if "HP" in nimi else np.vstack([p, p[:, ::-1]]))
        for t1, t2 in itertools.product(tyypit, repeat=2):
            if "HP" not in nimi and tyypit.index(t1) > tyypit.index(t2):
                continue
            osat = [[(tn[(t1, a)][p[:, 0]], tn[(t2, b)][p[:, 1]], osui[(t1, a)][p[:, 0]], osui[(t2, b)][p[:, 1]])
                     for a in RAJAT[t1] for b in RAJAT[t2]] for p in otokset]
            saato = paras_rho(osat[0])
            ero = sum(tappio(*o, saato) - tappio(*o, 0.0) for o in osat[1]) / len(osat[1])
            p1, p2, y1, y2 = osat[1][0]
            tulos[f"{nimi}|{t1}|{t2}"] = {
                "rho": round(paras_rho(osat[0] + osat[1]), 2) if ero < 0 else 0.0, "saatokausi": round(saato, 2),
                "tarkistuskausi": round(paras_rho(osat[1]), 2), "ero": round(1e4 * ero, 1),
                # Tarkistuskauden toteuma ja ennuste suhteessa kertolaskuun (ensimmäiset rajat)
                "toteuma": round(float((y1 & y2).mean() / (p1 * p2).mean()), 2),
                "ennuste": round(float(yhdessa(p1, p2, saato).mean() / (p1 * p2).mean()), 2), "pareja": len(p1)}
    return tulos


def eri_ottelut(rivit, tyypit):
    # Tuplat ja triplat saman päivän eri otteluista: kertolaskun ennuste ja toteuma kaudella 2026–27
    paivat = defaultdict(list)
    for r in rivit:
        if r["paiva"] >= VARMISTUS:
            for t in tyypit:
                for k in RAJAT[t]:
                    if r["tn"][f"{t}_{k}"] >= 0.3:
                        paivat[r["paiva"]].append((r["peli"], r["tn"][f"{t}_{k}"], r[t] >= k))
    arpa = random.Random(1)
    tulos = {}
    for osia in (2, 3):
        lokerot = defaultdict(lambda: [0, 0.0, 0])
        for lista in paivat.values():
            for _ in range(4000 if len(lista) >= osia else 0):
                valinta = arpa.sample(lista, osia)
                if len({v[0] for v in valinta}) < osia:
                    continue
                p = float(np.prod([v[1] for v in valinta]))
                lokero = lokerot[min(int(p * 10), 5)]
                lokero[0] += 1
                lokero[1] += p
                lokero[2] += all(v[2] for v in valinta)
        tulos[str(osia)] = [[round(s / n, 3), round(o / n, 3), n] for _, (n, s, o) in sorted(lokerot.items()) if n >= 1000]
    return tulos


def aja(sarja):
    os.chdir(JUURI)
    rivit = list(liigan_rivit() if sarja == "Liiga" else nhl_rivit())
    tulos = {"pelaajapeleja": len(rivit), "riippuvuudet": riippuvuudet(rivit, TYYPIT[sarja]),
             "eri_ottelut": eri_ottelut(rivit, TYYPIT[sarja])}
    VALI.mkdir(exist_ok=True)
    (VALI / f"yhdistelmat_{sarja}.json").write_text(json.dumps(tulos, ensure_ascii=False, indent=1), encoding="utf-8")
    print(sarja, len(rivit), "pelaajapeliä. rho säätö/tarkistus -> käyttöön | log loss -ero × 10 000 | toteuma/ennuste ÷ kertolasku")
    for avain, r in tulos["riippuvuudet"].items():
        print(f"  {avain:36} {r['saatokausi']:+.2f}/{r['tarkistuskausi']:+.2f} -> {r['rho']:+.2f} | {r['ero']:+7.1f} | "
              f"{r['toteuma']:.2f}/{r['ennuste']:.2f} (n {r['pareja']})")
    print("  Eri ottelut (ennuste, toteuma, n):", tulos["eri_ottelut"])


def kokoa():
    ulos = {"yv_raja": YV_RAJA, "sarjat": {}}
    for sarja in TYYPIT:
        t = json.loads((VALI / f"yhdistelmat_{sarja}.json").read_text(encoding="utf-8"))
        ulos["sarjat"][sarja] = {"riippuvuudet": {k: r["rho"] for k, r in t["riippuvuudet"].items()
                                                  if r["pareja"] >= MIN_PAREJA},
                                 "eri_ottelut": t["eri_ottelut"], "pelaajapeleja": t["pelaajapeleja"]}
    (JUURI / "yhdistelma_malli.json").write_text(json.dumps(ulos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    kokoa() if sys.argv[1] == "kokoa" else aja(sys.argv[1])
