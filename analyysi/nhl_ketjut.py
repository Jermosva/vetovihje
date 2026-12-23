"""Parantavatko ketjukaverit NHL-pelaajamallia? Kaverit luetaan vaihtodatasta: kuka oli jäällä kenen kanssa.

python analyysi/nhl_ketjut.py    (ensin nhl_lataa.py, nhl_aineisto.py ja nhl_testi.py, vaatii numpyn)

Kaverin taso = hänen omat pisteensä tunnissa ennen peliä, kutistettuna pelipaikan keskitasoon. Pelaajan muuttuja on
kavereiden taso yhteisellä peliajalla painotettuna. Painot sovitetaan kauteen 2025–26, tulos luetaan kaudelta 2026–27.
Vaihtodata puuttuu noin joka kymmenennestä pelistä: silloin käytetään edellisiä pelejä.
"""
import gzip
import json
from datetime import date
from itertools import groupby

import numpy as np

import nhl_testi as nt
from nhl_aineisto import lue_pelit

VIIME = 3                    # peliä, joista nykyiset kaverit päätellään
PITKA = 20
KUTISTUS = 5 * 3600          # sekuntia pelipaikan keskitasoa
PUOLIINTUMINEN = 480


def lue_vaihdot():
    kaikki = {}
    for polku in sorted((nt.JUURI / "data" / "nhl" / "vaihdot").glob("*.json.gz")):
        with gzip.open(polku, "rt", encoding="utf-8") as tiedosto:
            for peli, joukkueet in json.load(tiedosto).items():
                kaikki[int(peli)] = {int(a): {int(b): s for b, s in muut.items()}
                                     for j in joukkueet.values() for a, muut in j.items()}
    return kaikki


def kaverit():
    # {(peli, pelaaja): [kavereiden taso 3 viime pelissä, 20 viime pelissä, tänään poissa olevien osuus]}
    # Vain hyökkääjäkaverit: puolustajat vaihtuvat hyökkäysketjun takana jatkuvasti
    vaihdot = lue_vaihdot()
    tahdit, paikat, historia, tulos = {}, {}, {}, {}
    for pvm, paivan in groupby(lue_pelit(), key=lambda p: p["pvm"]):
        paivan = list(paivan)
        paiva = date.fromisoformat(pvm)

        def taso(i):
            pisteet, aika, viimeksi, pp = tahdit[i]
            w = 0.5 ** ((paiva - viimeksi).days / PUOLIINTUMINEN)
            keski = paikat[pp][0] / paikat[pp][1]
            return (w * pisteet + KUTISTUS * keski) / (w * aika + KUTISTUS)
        for p in paivan:
            illan = {i for i, *_ in p["pelaajat"] if i in p["ajat"]}
            for i in illan:
                pelit = historia.get(i, [])
                if not pelit:
                    continue
                luvut = []
                for joukko in (pelit[-VIIME:], pelit[-PITKA:]):
                    yhteensa = {}
                    for peli in joukko:
                        for j, s in peli.items():
                            yhteensa[j] = yhteensa.get(j, 0) + s
                    summa = sum(yhteensa.values())
                    luvut.append(sum(s * taso(j) for j, s in yhteensa.items()) / summa if summa else np.nan)
                    if joukko == pelit[-VIIME:] and summa:
                        poissa = sum(s for j, s in yhteensa.items() if j not in illan) / summa
                tulos[p["id"], i] = luvut + [poissa if np.isfinite(luvut[0]) else 0.0]
        for p in paivan:
            pisteet = {}
            for x in p["laukaukset"]:
                if x[2] == "M":
                    for i in [x[1], *x[-1]]:
                        pisteet[i] = pisteet.get(i, 0) + 1
            hyokkaajat = set()
            for i, _, pp, _ in p["pelaajat"]:
                if pp == "G" or i not in p["ajat"]:
                    continue
                pp = "P" if pp == "D" else "H"
                aika = sum(p["ajat"][i][:3])
                if pp == "H":
                    hyokkaajat.add(i)
                vanha = tahdit.get(i, (0.0, 0.0, paiva, pp))
                w = 0.5 ** ((paiva - vanha[2]).days / PUOLIINTUMINEN)
                tahdit[i] = (w * vanha[0] + pisteet.get(i, 0), w * vanha[1] + aika, paiva, pp)
                s = paikat.setdefault(pp, [0.0, 0.0])
                s[0] += pisteet.get(i, 0)
                s[1] += aika
            for i, muut in vaihdot.get(p["id"], {}).items():
                muut = {j: s for j, s in muut.items() if j in hyokkaajat}
                if muut:
                    historia.setdefault(i, []).append(muut)
    return tulos


def main():
    d = nt.Aineisto(nt.JUURI / "data" / "nhl" / "aineisto.pkl")
    with open(nt.JUURI / "data" / "nhl" / "tuotanto.json", encoding="utf-8") as tiedosto:
        tuotanto = json.load(tiedosto)
    rakenne = nt.rakennemalli(d, tuotanto["asetukset"])
    f = nt.muuttujat(d, rakenne)
    lam = {}
    for laji, painot in tuotanto["painot"].items():
        lam[laji] = nt.sovella(rakenne[laji], np.array(list(painot.values())),
                               np.column_stack([f[n] for n in painot if n != "taso"] or [np.zeros((d.n, 0))]))
    k = kaverit()
    x = np.array([k.get((r["peli"], r["id"]), [np.nan] * 3) for r in d.rivit], float)
    print(f"Kavereiden taso tiedossa {np.isfinite(x[:, 0]).mean():.1%} riveistä")
    keski = np.nanmean(x[:, 1])
    muutos = np.nan_to_num(np.log(x[:, 0] / x[:, 1]))
    taso = np.nan_to_num(np.log(x[:, 1] / keski))
    hyokkaaja = d.pp == "H"
    uudet = {"kavereiden taso (20 peliä)": taso, "kavereiden taso (3 peliä)": taso + muutos, "kaverit vaihtuneet parempiin": muutos,
             "sama, vain hyökkääjät": muutos * hyokkaaja, "kavereista poissa tänään": np.nan_to_num(x[:, 2])}
    saato, varm = ~d.varmistus, d.varmistus
    pohja, _ = nt.laajenna(d, lam, uudet, {a: [] for a in "msl"}, saato)
    print("Valinta, vain säätökausi:")
    valitut = nt.valitse(d, lam, uudet, saato, pois={"kavereista poissa tänään"})
    print("  ", valitut)
    print("Varmistuskausi, log loss × 10 000 malliversion 2 päällä, negatiivinen = parempi, * = väli ei sisällä nollaa:")
    for nimi in uudet:
        uusi, painot = nt.laajenna(d, lam, uudet, {a: [nimi] for a in "msl"}, saato)
        nt.vertaa(d, nimi, uusi, pohja, varm)
        print("      painot", {a: round(float(b[1]), 3) for a, b in painot.items()})
    karki = varm & (1 - np.exp(-lam["m"] - lam["s"]) >= 0.45)
    if any(valitut.values()):
        uusi, _ = nt.laajenna(d, lam, uudet, valitut, saato)
        nt.vertaa(d, "valitut yhdessä", uusi, pohja, varm)
        nt.vertaa(d, "valitut, vain kärkipelaajat", uusi, pohja, karki)


if __name__ == "__main__":
    main()
