"""NHL:n testiaineisto: pelaajan rivi jokaisesta pelistä ja muuttujat, jotka tiedettiin ennen peliä.

python analyysi/nhl_aineisto.py    -> analyysi/data/nhl/aineisto.pkl (vaatii numpyn ja scikit-learnin)

Jokainen muuttuja lasketaan vain aiemmista pelipäivistä: päivän pelit lisätään historiaan vasta, kun koko päivä on
käsitelty. Laukauspaikkojen maaliodotus (xG) on oma malli, koska NHL ei julkaise xG:tä. Se sovitetaan vain
kauteen 2024–25, ja testit alkavat kaudesta 2025–26.
"""
import gzip
import json
import math
import pickle
import sys
from datetime import date, datetime, timezone
from itertools import groupby
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

JUURI = Path(__file__).resolve().parent
sys.path.insert(0, str(JUURI.parent))
import nhl_pelaajamalli as nhl  # noqa: E402
import poisson_malli as pm  # noqa: E402
from pelaajamalli import kausi_vuosi, ottelukerroin  # noqa: E402

DATA = JUURI / "data" / "nhl"
TYYPIT = ["wrist", "snap", "slap", "backhand", "tip-in", "deflected", "wrap-around"]
XG_KAUSI = 2025              # kausi, johon xG-malli sovitetaan (2024–25)


def lue_kansio(nimi):
    for polku in sorted((DATA / nimi).glob("*.json.gz")):
        with gzip.open(polku, "rt", encoding="utf-8") as tiedosto:
            yield json.load(tiedosto)


def sekunteina(era, teksti):
    minuutit, sekunnit = teksti.split(":")
    return (era - 1) * 1200 + int(minuutit) * 60 + int(sekunnit)


# ===== LAUKAUKSET JA xG =====
def laukaukset(peli):
    # -> [(joukkue, laukoja, laji, tilanne, aika, piirteet tai None, maali, syöttäjät)]
    koti = peli["koti"][0]
    rivit, edellinen = [], {}
    for t in peli["tapahtumat"]:
        if t[0] == "J":
            continue
        laji, era, aika, tilanne, joukkue, laukoja, vahti, x, y, tyyppi, puoli, syottajat = t
        hetki = sekunteina(era, aika)
        tilanne = tilanne or "1551"
        omat, muut = (int(tilanne[2]), int(tilanne[1])) if joukkue == koti else (int(tilanne[1]), int(tilanne[2]))
        tyhja = tilanne[0 if joukkue == koti else 3] == "0"       # vastustajan maali tyhjä
        # Maalivahdin tilalle otettu kenttäpelaaja ei ole ylivoimaa: 6–5 oma maali tyhjänä lasketaan tasakentäksi
        omat -= tilanne[3 if joukkue == koti else 0] == "0"
        muut -= tyhja
        piirteet = None
        if x is not None and laji != "B":
            # Kotijoukkueen puolustama pääty kertoo, kumpaan maaliin laukaistiin
            suunta = (1 if puoli == "left" else -1) * (1 if joukkue == koti else -1)
            dx, dy = 89 - x * suunta, abs(y)
            matka = math.hypot(dx, dy)
            kulma = math.degrees(math.atan2(dy, dx)) if dx > 0 else 90 + math.degrees(math.atan2(-dx, dy or 0.1))
            ed = edellinen.get(joukkue)
            piirteet = [math.log(matka + 3), matka / 30, kulma / 45, (kulma / 45) ** 2, float(ed is not None and hetki - ed <= 3),
                        float(omat > muut), float(omat < muut)] + [float(tyyppi == nimi) for nimi in TYYPIT]
        edellinen[joukkue] = hetki
        rivit.append((joukkue, laukoja, laji, "YV" if omat > muut else "AV" if omat < muut else "TK", hetki, piirteet, tyhja,
                      syottajat))
    return rivit


def sovita_xg(pelit):
    x, y, tyhjat = [], [], [0, 0]
    for peli in pelit:
        if kausi_vuosi(date.fromisoformat(peli["pvm"])) != XG_KAUSI:
            continue
        for _, _, laji, _, _, piirteet, tyhja, _ in peli["laukaukset"]:
            if piirteet is None:
                continue
            if tyhja:
                tyhjat[0] += 1
                tyhjat[1] += laji == "M"
            else:
                x.append(piirteet)
                y.append(laji == "M")
    malli = LogisticRegression(max_iter=500).fit(np.array(x), np.array(y))
    tyhjan_tn = tyhjat[1] / max(tyhjat[0], 1)
    print(f"xG-malli: {len(y)} laukausta, maaleja {sum(y)}, tyhjä maali {tyhjan_tn:.2f} (n {tyhjat[0]})")
    return malli, tyhjan_tn


def lue_pelit():
    ajat = {}
    for osa in lue_kansio("peliajat"):
        for peli, pelaaja, tk, yv, av, _, vaihdot in osa["rivit"]:
            ajat.setdefault(peli, {})[pelaaja] = (tk, yv, av, vaihdot)
    pelit = [p for osa in lue_kansio("tapahtumat") for p in osa.values() if p["id"] in ajat]
    for p in pelit:
        p["laukaukset"] = laukaukset(p)
        p["ajat"] = ajat[p["id"]]
    pelit.sort(key=lambda p: (p["pvm"], p["id"]))
    return pelit


def pelin_rivit(peli, xg_malli, tyhjan_tn):
    # {pelaaja: rivi}, {joukkue: yhteenveto}
    lyhenne = {peli["koti"][0]: peli["koti"][1], peli["vieras"][0]: peli["vieras"][1]}
    rivit = {}
    for pelaaja, joukkue, paikka, nimi in peli["pelaajat"]:
        if paikka != "G" and pelaaja in peli["ajat"]:
            tk, yv, av, vaihdot = peli["ajat"][pelaaja]
            rivit[pelaaja] = {"id": pelaaja, "nimi": nimi, "joukkue": lyhenne[joukkue], "pp": "P" if paikka == "D" else "H",
                              "tk": tk, "yv": yv, "av": av, "toi": tk + yv + av, "m": 0, "s": 0, "l": 0, "yritykset": 0, "xg": 0.0,
                              "m_yv": 0, "p_yv": 0, "l_yv": 0, "s1": 0}
    yhteensa = {j: {"laukaukset": 0, "xg": 0.0, "maalit": 0, "jaahyt": 0, "yv_maalit": 0, "tyhjaan": 0} for j in lyhenne.values()}
    piirteet = [r[5] for r in peli["laukaukset"] if r[5] is not None]
    todennakoisyydet = iter(xg_malli.predict_proba(np.array(piirteet))[:, 1] if piirteet else [])
    vahdit = {}
    for joukkue, laukoja, laji, tilanne, _, piirre, tyhja, syottajat in peli["laukaukset"]:
        oma = yhteensa[lyhenne[joukkue]]
        xg = float(next(todennakoisyydet)) if piirre is not None else 0.0
        if tyhja and piirre is not None:
            xg = tyhjan_tn
        r = rivit.get(laukoja)
        maalia_kohti = laji in "ML"
        oma["laukaukset"] += maalia_kohti
        oma["xg"] += 0 if tyhja else xg
        oma["maalit"] += laji == "M"
        oma["tyhjaan"] += laji == "M" and tyhja
        oma["yv_maalit"] += laji == "M" and tilanne == "YV"
        if r:
            r["yritykset"] += 1
            r["l"] += maalia_kohti
            r["xg"] += xg
            r["m"] += laji == "M"
            r["m_yv"] += laji == "M" and tilanne == "YV"
            r["p_yv"] += laji == "M" and tilanne == "YV"
            r["l_yv"] += maalia_kohti and tilanne == "YV"
        for i, syottaja in enumerate(syottajat):
            if syottaja in rivit:
                rivit[syottaja]["s"] += 1
                rivit[syottaja]["s1"] += i == 0
                rivit[syottaja]["p_yv"] += tilanne == "YV"
    for t in peli["tapahtumat"]:
        if t[0] == "J" and t[7] in (2, 4) and t[4] in lyhenne:
            yhteensa[lyhenne[t[4]]]["jaahyt"] += 1
        elif t[0] in "ML" and t[6] and t[4] in lyhenne:
            vahdit.setdefault(lyhenne[t[4]], t[6])                # joukkueen kohtaama maalivahti = vastustajan aloittaja
    for j, muu in (tuple(lyhenne.values()), tuple(lyhenne.values())[::-1]):
        yhteensa[j]["vahti"] = vahdit.get(muu)
    return rivit, yhteensa


# ===== HISTORIA =====
class Kertyma:
    # Aikapainotettu summa: sama paino kuin mallissa (puoliintuminen päivinä × kausikerroin)
    def __init__(self, n, puoliintuminen, kausikerroin):
        self.s, self.paiva, self.kausi = np.zeros(n), None, None
        self.p, self.k = puoliintuminen, kausikerroin

    def arvo(self, paiva):
        if self.paiva is None:
            return self.s
        return self.s * 0.5 ** ((paiva - self.paiva).days / self.p) * self.k ** (kausi_vuosi(paiva) - self.kausi)

    def lisaa(self, paiva, x):
        self.s = self.arvo(paiva) + x
        self.paiva, self.kausi = paiva, kausi_vuosi(paiva)


# Vertailtavat muistin pituudet: (puoliintuminen päivinä, kausikerroin). Ensimmäinen on nykyisen mallin
MUISTIT = [(nhl.PUOLIINTUMINEN, nhl.KAUSIKERROIN), (120, 0.7), (240, 0.7), (960, 0.8), (3000, 1.0)]
SUMMAT = ["toi", "m", "s", "l", "yritykset", "xg", "tk", "yv", "m_yv", "p_yv", "l_yv", "s1"]


def vektori(r):
    return np.array([r[k] for k in SUMMAT], float)


def rakenna():
    pelit = lue_pelit()
    print("Pelejä", len(pelit), pelit[0]["pvm"], "–", pelit[-1]["pvm"])
    xg_malli, tyhjan_tn = sovita_xg(pelit)
    asetukset = pm.SARJA_ASETUKSET["NHL"]
    pitka, pelatut = {}, {}                  # pelaaja -> Kertyma, viimeiset pelit
    paikat = {}                              # pelipaikka -> [pelaajia, toi, m, s, l, yritykset, xg, tk, yv, ...]
    joukkueet, vahdit = {}, {}               # joukkue -> Kertyma tehdyt/päästetyt, maalivahti -> Kertyma
    kokoonpanot, pelipaivat, tulokset = {}, {}, []
    rivit = []
    for pvm, paivan in groupby(pelit, key=lambda p: p["pvm"]):
        paiva = date.fromisoformat(pvm)
        hetki = datetime(paiva.year, paiva.month, paiva.day, 12, tzinfo=timezone.utc)
        valmiit = [(p, *pelin_rivit(p, xg_malli, tyhjan_tn)) for p in paivan]
        testi = kausi_vuosi(paiva) > XG_KAUSI
        malli = None
        if testi:
            malli = pm.sovita(tulokset, hetki, kausikerroin=asetukset["kausikerroin"])
            malli["vasymys"] = asetukset["vasymys"]
            liiga = sum(k.arvo(paiva) for k in joukkueet.values())
        for peli, pelaajat, yhteensa in valmiit:
            if not testi:
                continue
            koti, vieras = peli["koti"][1], peli["vieras"][1]
            for joukkue, vastus, on_koti in ((koti, vieras, True), (vieras, koti, False)):
                if joukkue not in malli["puol"] or vastus not in malli["puol"]:
                    continue
                oma, muu = joukkueet[joukkue].arvo(paiva), joukkueet[vastus].arvo(paiva)
                lepo = [min((paiva - pelipaivat[j][-1]).days, 7) for j in (joukkue, vastus)]
                kerroin = ottelukerroin(malli, joukkue, vastus, on_koti, None, lepo[0] == 1, lepo[1] == 1)
                edellinen = kokoonpanot.get(joukkue, {})
                omat = {i: r for i, r in pelaajat.items() if r["joukkue"] == joukkue}
                # Odotettu osuus joukkueen ylivoima-ajasta viidestä viime pelistä
                vahti = yhteensa[vastus]["vahti"]
                v = vahdit[vahti].arvo(paiva) if vahti in vahdit else np.zeros(3)
                yhteiset = {
                    "pvm": paiva, "peli": peli["id"], "koti": on_koti, "joukkue": joukkue, "vastus": vastus, "kerroin": kerroin,
                    "lepo": lepo[0], "lepo_v": lepo[1], "tiheys": sum((paiva - d).days <= 6 for d in pelipaivat[joukkue]),
                    # [tehdyt laukaukset, xg, jäähyt otetut, yv-maalit, päästetyt laukaukset, xg, saadut ylivoimat, av-maalit, pelit]
                    "oma": oma, "muu": muu, "liiga": liiga, "vahti": v,
                    # Vahti ennakkotietona: vastustajan edellisen pelin torjuja (pelannut eilen = vaihtuu yleensä)
                    "vahti_tuttu": vahti in vahdit}
                puuttuu = [i for i in edellinen if i not in omat]
                for i, r in omat.items():
                    h = pelatut.get(i, [])
                    if not h:
                        rivit.append(dict(yhteiset, id=i, nimi=r["nimi"], pp=r["pp"], n=0, pitka=np.zeros(len(SUMMAT)),
                                          viime=np.zeros((0, len(SUMMAT))), perus=paikat[r["pp"]].arvo(paiva).copy(),
                                          edellisessa=i in edellinen, puuttuu=0.0, tauko=99, sama_joukkue=False,
                                          muistit=np.zeros((len(MUISTIT) - 1, len(SUMMAT))),
                                          **{k: r[k] for k in ("m", "s", "l", "toi", "yv")}))
                        continue
                    # Joukkueen edellisen pelin pelaajista poissa olevien osuus pisteistä (tahti × peliaika)
                    rivit.append(dict(yhteiset, id=i, nimi=r["nimi"], pp=r["pp"], n=len(h), pitka=pitka[i][0].arvo(paiva).copy(),
                                      muistit=np.array([m.arvo(paiva) for m in pitka[i][1:]]),
                                      viime=np.array([x[2] for x in h[-20:]]), perus=paikat[r["pp"]].arvo(paiva).copy(),
                                      edellisessa=i in edellinen, tauko=(paiva - h[-1][0]).days, sama_joukkue=h[-1][1] == joukkue,
                                      puuttuu=sum(edellinen[j] for j in puuttuu if j != i),
                                      **{k: r[k] for k in ("m", "s", "l", "toi", "yv")}))
        for peli, pelaajat, yhteensa in valmiit:
            koti, vieras = peli["koti"][1], peli["vieras"][1]
            k, v = peli["tulos"]
            if peli["paattyi"] != "REG":
                k = v = min(k, v)
            tulokset.append({"koti": koti, "vieras": vieras, "paiva": hetki, "kausi": kausi_vuosi(paiva), "k60": k, "v60": v,
                             "k_malli": k, "v_malli": v})
            for joukkue, vastus in ((koti, vieras), (vieras, koti)):
                a, b = yhteensa[joukkue], yhteensa[vastus]
                joukkueet.setdefault(joukkue, Kertyma(9, 120, 0.5)).lisaa(paiva, np.array(
                    [a["laukaukset"], a["xg"], a["jaahyt"], a["yv_maalit"], b["laukaukset"], b["xg"], b["jaahyt"], b["yv_maalit"], 1.0]))
                pelipaivat.setdefault(joukkue, []).append(paiva)
                if a["vahti"]:
                    vahdit.setdefault(a["vahti"], Kertyma(3, 365, 0.8)).lisaa(
                        paiva, np.array([b["maalit"] - b["tyhjaan"], b["xg"], b["laukaukset"]], float))
                kokoonpanot[joukkue] = {}
            for i, r in pelaajat.items():
                x = vektori(r)
                for muisti in pitka.setdefault(i, [Kertyma(len(SUMMAT), *m) for m in MUISTIT]):
                    muisti.lisaa(paiva, x)
                pelatut.setdefault(i, []).append((paiva, r["joukkue"], x))
                paikat.setdefault(r["pp"], Kertyma(len(SUMMAT) + 1, nhl.PUOLIINTUMINEN, nhl.KAUSIKERROIN)).lisaa(paiva, np.append(x, 1.0))
                p = pitka[i][0].s
                kokoonpanot[r["joukkue"]][i] = (p[1] + p[2]) / p[0] * r["toi"] if p[0] else 0.0
    with open(DATA / "aineisto.pkl", "wb") as tiedosto:
        pickle.dump({"summat": SUMMAT, "muistit": MUISTIT, "rivit": rivit}, tiedosto)
    print("Rivejä", len(rivit))


if __name__ == "__main__":
    rakenna()
