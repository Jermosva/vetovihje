"""Liigan testiaineisto: pelaajan rivi jokaisesta pelistä, nykyisen mallin odotus ja muuttujat ennen peliä.

python analyysi/liiga_aineisto.py    -> analyysi/data/liiga/aineisto.pkl (vaatii numpyn, hakee joukkuetulokset liiga.fi:stä)

Pelikohtaiset tilastot (peliaika, laukaukset, xG, ylivoimapisteet) ovat liiga_pelitilastot.json:ssa, jota malli ei
vielä käytä. Kaikki luvut lasketaan vain aiemmista pelipäivistä. Kokoonpano ja ketjut ovat illan todelliset, koska
ne julkaistaan ennen peliä.
"""
import json
import pickle
import sys
from itertools import groupby
from pathlib import Path

import numpy as np

JUURI = Path(__file__).resolve().parent
sys.path.insert(0, str(JUURI))
sys.path.insert(0, str(JUURI.parent))
import pelaajamalli as pm  # noqa: E402
from nhl_aineisto import Kertyma  # noqa: E402

DATA = JUURI / "data" / "liiga"
ALKAA = "2024-09-01"         # ennusteet kausille 2024–25, 2025–26 ja 2026–27. Kausi 2023–24 on vain historiaa
SUMMAT = ["n", "toi", "m", "s", "l", "xg", "m_yv", "s_yv", "cf", "ca", "oz", "dz", "sulj"]
MUISTIT = [(pm.PUOLIINTUMINEN, pm.KAUSIKERROIN), (120, 0.7), (240, 0.7), (960, 0.8), (3000, 1.0)]


def lue():
    pelit, _ = pm.lue_pelit()
    with open(JUURI.parent / pm.PELITILASTOT, encoding="utf-8") as tiedosto:
        tilastot = json.load(tiedosto)
    i = {k: n for n, k in enumerate(tilastot["kentat"])}
    kentat = [("toi", "timeofice"), ("l", "shots"), ("xg", "expectedGoalsPlayer"), ("m_yv", "powerplayGoals"),
              ("s_yv", "powerplayAssists"), ("cf", "corsiFor"), ("ca", "corsiAgainst"), ("oz", "fsZoneStartsOz"),
              ("dz", "fsZoneStartsDz"), ("sulj", "blockedShots")]
    for p in pelit:
        omat = tilastot["pelit"].get(p["avain"], {"pelaajat": [], "joukkueet": {}})
        rivit = {r[0]: r for r in omat["pelaajat"]}
        p["joukkueet"] = omat["joukkueet"]
        for r in p["rivit"]:
            t = rivit.get(r["id"])
            # Ilman peliaikaa pelaaja ei ollut jäällä (13. hyökkääjä): rivi on aineistossa kuten mallissakin
            r["x"] = np.array([1.0, *[float((t[i[k]] or 0) if t else 0) for k in ("timeofice",)], r["m"], r["s"],
                               *[float((t[i[k]] or 0) if t else 0) for _, k in kentat[1:]]])
    return pelit


def rakenna():
    pelit = lue()
    pm.ARVIOINTI_ALKAA = ALKAA
    polku = DATA / "ottelukertoimet.pkl"
    if polku.exists():
        kertoimet = pickle.loads(polku.read_bytes())
    else:
        kertoimet = pm.ottelukertoimet_testiin(pelit)
        DATA.mkdir(parents=True, exist_ok=True)
        polku.write_bytes(pickle.dumps(kertoimet))
    print("Pelejä", len(pelit), "| ottelukertoimet", len(kertoimet), flush=True)
    historia, kertymat, viime, viime_rooli = {}, {}, {}, {}
    roolit = {}                              # rooli -> Kertyma (tilastojen keskitaso)
    joukkueet = {}                           # joukkue -> Kertyma [tehdyt laukaukset, xg, ylivoimat, yv-maalit, päästetyt ..., 1]
    edelliset, rivit = {}, []
    aiemmat = []
    for paiva, paivan in groupby(pelit, key=lambda p: p["paiva"]):
        paivan = list(paivan)
        if paiva.isoformat() >= ALKAA:
            tahdit = pm.roolien_tahdit(aiemmat, paiva)
            liiga = pm.liigakerroin(aiemmat, paiva)
            rooliluvut = pm.roolien_tilastot(aiemmat, paiva)
            liigataso = sum(k.arvo(paiva) for k in joukkueet.values())
            for p in paivan:
                if p["avain"] not in kertoimet:
                    continue
                tasot = {}
                for r in p["rivit"]:
                    koko, muoto = pm.pelaajan_summat(historia.get(r["id"], []), paiva, tahdit)
                    tasot[r["id"]] = pm.tasot(koko, muoto)
                for r in p["rivit"]:
                    em, es = tahdit.get(r["rooli"], (0.05, 0.1))
                    ok = kertoimet[p["avain"]][r["koti"]]
                    k = ok ** pm.OTTELUKERROIN_PAINO * (pm.KOTIETU if r["koti"] else 1 / pm.KOTIETU)
                    vastus = p["vieras"] if r["koti"] else p["koti"]
                    ketju = [q for q in p["rivit"] if q["koti"] == r["koti"] and q["id"] != r["id"]]
                    kaverit = [q["id"] for q in ketju if q["rooli"] == r["rooli"]]
                    pari = [q["id"] for q in ketju if q["ketju"] == r["ketju"] and q["paikka"] != r["paikka"]]
                    ed = edelliset.get(r["id"])
                    omat = kertymat.get(r["id"])
                    rivit.append({
                        "avain": p["avain"], "pvm": paiva, "id": r["id"], "rooli": r["rooli"], "pp": r["paikka"], "koti": r["koti"],
                        "m": r["m"], "s": r["s"], "l": r["x"][4], "toi": r["x"][1], "n": len(historia.get(r["id"], [])),
                        "lam_m": tasot[r["id"]][0] * em * k * liiga[0], "lam_s": tasot[r["id"]][1] * es * k * liiga[1],
                        # Tuotantokoodin tasokorjaus (versio 8), jotta sen tulos voidaan tarkistaa samoilla riveillä
                        "korjaus": pm.tasokorjaus(historia.get(r["id"], []), paiva, rooliluvut),
                        "taso": tasot[r["id"]], "tahti": (em, es), "liigak": liiga, "kerroin": ok,
                        "kertymat": np.array([m.arvo(paiva) for m in omat]) if omat else np.zeros((len(MUISTIT), len(SUMMAT))),
                        "odotetut": omat[0].odotetut(paiva) if omat else np.zeros(len(SUMMAT)),
                        "viime": np.array(viime.get(r["id"], [])[-20:]).reshape(-1, len(SUMMAT)),
                        "viime_rooli": viime_rooli.get(r["id"], [])[-20:],       # pelatun roolin keskimääräinen peliaika
                        "roolitaso": roolit[r["rooli"]].arvo(paiva).copy() if r["rooli"] in roolit else np.zeros(len(SUMMAT)),
                        "oma": joukkueet[r["joukkue"]].arvo(paiva).copy() if r["joukkue"] in joukkueet else np.zeros(9),
                        "muu": joukkueet[vastus].arvo(paiva).copy() if vastus in joukkueet else np.zeros(9), "liiga": liigataso,
                        "kaverit": [sum(tasot[q]) / 2 for q in kaverit], "toinen_osa": [sum(tasot[q]) / 2 for q in pari],
                        "samat_kaverit": len(set(kaverit) & set(ed["kaverit"])) if ed else 0, "kavereita": len(kaverit),
                        "ed_rooli": ed["rooli"] if ed else None, "sama_joukkue": bool(ed) and ed["joukkue"] == r["joukkue"],
                        "tauko": (paiva - ed["pvm"]).days if ed else 99})
        for p in paivan:
            for r in p["rivit"]:
                historia.setdefault(r["id"], []).append((p["paiva"], p["kausi"], r["rooli"], r["m"], r["s"], r["t"]))
                if r["rooli"] not in roolit:
                    roolit[r["rooli"]] = Kertyma(len(SUMMAT), *MUISTIT[0])
                roolit[r["rooli"]].lisaa(paiva, r["x"])
            for r in p["rivit"]:
                if r["id"] not in kertymat:
                    kertymat[r["id"]] = [Pelaaja(len(SUMMAT), *m) for m in MUISTIT]
                rooli = roolit[r["rooli"]]
                for m in kertymat[r["id"]]:
                    m.lisaa_pelaaja(paiva, r["x"], rooli.s / rooli.s[0])
                viime.setdefault(r["id"], []).append(r["x"])
                viime_rooli.setdefault(r["id"], []).append(rooli.s[1] / rooli.s[0])
                edelliset[r["id"]] = {"pvm": paiva, "rooli": r["rooli"], "joukkue": r["joukkue"],
                                      "kaverit": [q["id"] for q in p["rivit"] if q["koti"] == r["koti"] and q["rooli"] == r["rooli"]]}
            summat = {}
            for r in p["rivit"]:
                s = summat.setdefault(r["joukkue"], np.zeros(len(SUMMAT)))
                s += r["x"]
            for oma, muu, puoli in ((p["koti"], p["vieras"], "K"), (p["vieras"], p["koti"], "V")):
                a, b = summat.get(oma), summat.get(muu)
                if a is None or b is None or a[1] == 0 or b[1] == 0:
                    continue
                yv = [float((p["joukkueet"].get(x) or [0, 0])[1] or 0) for x in (puoli, "V" if puoli == "K" else "K")]
                if oma not in joukkueet:
                    joukkueet[oma] = Kertyma(9, 120, 0.5)
                joukkueet[oma].lisaa(paiva, np.array([a[4], a[5], yv[0], a[6], b[4], b[5], yv[1], b[6], 1.0]))
        aiemmat += paivan
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "aineisto.pkl", "wb") as tiedosto:
        pickle.dump({"summat": SUMMAT, "muistit": MUISTIT, "rivit": rivit}, tiedosto)
    print("Rivejä", len(rivit), "| ensimmäinen", rivit[0]["pvm"], "| viimeinen", rivit[-1]["pvm"])


class Pelaaja(Kertyma):
    # Pelaajan summat ja samoilla painoilla se, mitä roolin keskivertopelaaja olisi tehnyt samoissa peleissä
    def __init__(self, n, puoliintuminen, kausikerroin):
        super().__init__(n, puoliintuminen, kausikerroin)
        self.rooli = Kertyma(n, puoliintuminen, kausikerroin)

    def lisaa_pelaaja(self, paiva, x, roolin_taso):
        self.lisaa(paiva, x)
        self.rooli.lisaa(paiva, roolin_taso)

    def odotetut(self, paiva):
        return self.rooli.arvo(paiva)


if __name__ == "__main__":
    rakenna()
