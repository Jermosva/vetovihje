import hashlib
import json
import math
import os
import re
import time
import unicodedata
from collections import Counter
from datetime import datetime, date, timedelta
import requests

from hae_maalivahdit import TAUKO, pelipaikka
from poisson_malli import malli_vanhentunut
from verkko import hae_json

# Pelaajamalli: todennäköisyys, että pelaaja tekee illan pelissä vähintään
# 1/2/3 maalia, syöttöä tai pistettä (jatkoaika mukaan, voittolaukaukset ei).
#
# 1. Pelaajan taso = suhdeluku roolinsa keskitasoon (rooli = pelipaikka + ketju):
#       taso = (toteutuneet + KUTISTUS) / (roolin odotus + KUTISTUS)
#    Sama kutistus kuin poisson_malli.py:n hyökkäysvoimissa: vähän pelannut
#    pelaaja vedetään kohti roolinsa keskitasoa (taso 1.0).
# 2. Muoto: viimeisten MUOTO_PELIT pelin taso, painolla MUOTO_PAINO.
# 3. Illan odotus = taso × illan roolin keskitaso × ottelukerroin, jossa
#    ottelukerroin = vastustajan puolustus × vastustajan maalivahti × koti/vieras × väsymys.
# 4. Todennäköisyys Poisson-jakaumasta: P(≥1) = 1 − e^(−λ). Pisteille λ = maalit + syötöt.

# ===== ASETUKSET =====
PELAAJADATA = "liiga_pelaajat.json"
MAALIVAHDIT = "liiga_maalivahdit.json"     # aloittavat maalivahdit (oletettu vahti ennakkoon)
PELITILASTOT = "liiga_pelitilastot.json"   # peliajat, laukaukset, xG ja Corsi (tasokorjaus, ennakko-osion tausta)
POISSON = "poisson.json"
ENNUSTEET = "pelaajaennusteet.json"
VARJO = "pelaajavarjo.json"
LIIGA_KAUSI = 2027
VERSIO = 7                # 2 = sivu laskee ennusteet itse liiga.fi:n kokoonpanosta,
                          # 3 = ketjuvaimennus ja liigatason kerroin, 4 = ottelukerroin 0,75 ja kotietu,
                          # 5 = todennäköisyys sidottu Kambin reiluun todennäköisyyteen (MARKKINA_PAINO),
                          # 6 = Veikkauksen kertoimet ja kerroinkuvat (pelaajakertoimet.py), Kambista
                          #     myös 2+ maalia ja 2+ syöttöä
                          # 7 = ennakkoennusteet ennen kokoonpanojen julkaisua: kokoonpanoksi oletetaan
                          #     joukkueen edellisen pelin kokoonpano (ks. ENNAKKO-asetukset)
# Versio 8 = tasoon mukaan laukaukset, xG, peliaika ja Corsi (TASOKORJAUS). Se lasketaan ja kirjataan varjoon
# rinnalla, mutta sivu ja vihjeet käyttävät versiota 7. Kaudella 2026-27 se oli kaikilla pelaajilla parempi, mutta
# kärkipelaajilla, joille vetoyhtiöt antavat kertoimia, eroa ei näkynyt (analyysi/README.md). Vaihto on käyttäjän
# päätös, kun mallien_seuranta.py näyttää sen ennen pelejä tallennetuista ennusteista paremmaksi.
HAASTAJA = 8

# Walk-forward-testissä valitut arvot (ks. testin tuloste)
PUOLIINTUMINEN = 480      # päivää: näin vanha peli painaa puolet tuoreesta
KAUSIKERROIN = 0.7        # edellisen kauden pelien lisäpaino (1.0 = ei vaikutusta)
KUTISTUS_MAALIT = 5       # "keskitason maaleja", joilla pelaaja vedetään kohti roolinsa tasoa
KUTISTUS_SYOTOT = 8       # sama syötöille
MUOTO_PELIT = 15          # montako viimeistä peliä on "muoto"
MUOTO_PAINO = 0.3         # muodon paino (0 = ei muotoa, 1 = vain muoto). Testissä 0,2–0,3 yhtä
                          # hyviä kaikilla pelaajilla, mutta nousijoilla 0,3 osui oikeaan (0,2 aliarvioi)
MUOTO_KUTISTUS = 1        # muodon tasoa vedetään kohti pitkän ajan tasoa
# 1 = ottelukerroin täysimääräisenä, 0 = ei vaikutusta. Residuaalitesti (2024-25…2026-27):
# painolla 0,5 malli yliarvioi vieraspelit (−1,2 %-yks.) ja vahvemmat vastustajat (−1,3).
OTTELUKERROIN_PAINO = 0.75
# Kotietu pelaajan odotukseen: × KOTIETU kotona, / KOTIETU vieraissa. Walk-forward kolmella
# kaudella: 0,75 + 1,02 paras (ei heikennä yhtään kautta). Väsymys (pelasi eilen) ja vastustajan
# lepo eivät näyttäneet puuttuvan mallista, joten niihin ei lisätty mitään.
KOTIETU = 1.02
# Markkinaan sidottu todennäköisyys: kun Kambilla on vedolle reilu todennäköisyys (yli/alle-pari,
# marginaali poistettu), tn = sigmoid(w × logit(kambi_reilu) + (1 − w) × logit(malli_tn)).
# Varjokirjanpidossa (2 120 pelaaja-peliä) Kambin reilu tn oli selvästi mallia tarkempi
# (1+ piste log loss 0,6362 vs 0,6470) ja 0,9 hieman paras. Ilman reilua tn:ää käytetään mallia.
MARKKINA_PAINO = 0.9
# Ketjun vaikutuksen vaimennus: roolin keskitaso = paikan keskitaso^(1-g) × roolin^g.
# Ykkösketjun korkea keskitaso johtuu osin siitä, että sinne pannaan parhaat pelaajat, ja
# pelaajan oma taso sisältää jo laadun (muuten laatu lasketaan kahteen kertaan). Walk-forward
# 2024-25…2026-27: 1.0 selvästi huonoin, 0.6 paras kaikilla kolmella kaudella (0.7 lähes sama).
KETJU_PAINO = 0.6
# Liigatason kerroin: liigan tuore tehotaso suhteessa pitkän ajan tasoon. Tarvitaan, koska
# pelaajan taso lasketaan suhteessa nykyiseen keskitasoon, jolloin liigan tason muutos
# (esim. kauden 2026-27 maalimäärän lasku ~10 %) kumoutuu laskennassa. Kerroin kohdistuu
# odotusarvoon (lambda), ei todennäköisyyteen. Walk-forward kolmella kaudella: 60 pv ja
# paino 0,5 paras keskiarvoltaan; kutistus pitää kertoimen lähellä 1:tä, kun dataa on vähän.
LIIGATASO_PUOLIINTUMINEN = 60    # päivää
LIIGATASO_PAINO = 0.5            # 1 = koko ero, 0 = ei kerrointa
LIIGATASO_KUTISTUS = 1000        # pelaajapelejä, joilla tuore taso vedetään kohti pitkää
# Tasokorjaus: pelaajan taso kerrotaan luvulla exp(paino × muuttuja + ...), ks. tasokorjaus. Laukaukset ja xG
# kertovat maalitahdista vakaammin kuin maalit, ja peliaika roolin sisällä kertoo valmentajan luottamuksesta ja
# ylivoimasta. Muuttujat ja painot valittu kausilla 2024-25 ja 2025-26, tulos kaudelta 2026-27, jota valinnassa
# ei käytetty (analyysi/liiga_testi.py, tulokset analyysi/README.md). Negatiiviset painot purkavat muodon ja
# syöttötason liian suurta painoa versiossa 7. Vain haastajassa (versio 8).
TASOKORJAUS = {
    "m": {"laukaukset_maalit": 0.611, "xg": 0.350},
    "s": {"peliaika": 0.781, "maalit": 0.233, "vire": -0.232, "syotot": -0.214, "corsi": 0.86},
}
# Kutistus kohti pelattujen roolien keskitasoa, keskivertopeleinä
TASO_KUTISTUS = {"m": 20, "s": 20, "l": 5, "xg": 10, "toi": 2}
NOUSIJA_RAJA = 0.25       # nousija: odotus vähintään 25 % yli pelaajan tason ennen tätä kautta
NOUSIJA_MIN_PELIT = 8     # ja tällä kaudella vähintään näin monta peliä

# Unibetin, Pafin ja LeoVegasin pelaajavetojen kertoimet (Kambi, samat kaikilla kolmella).
# Tallennetaan varjokirjanpitoon, jotta vihjeiden tuotto voidaan mitata ilman omaa vaivaa.
# Sama logiikka kuin sivulla (pelaajat.js), jotta mitataan samoja vihjeitä.
KAMBI_OSOITE = "https://eu-offering-api.kambicdn.com/offering/v2018/ub/"
KAMBI_JOUKKUEET = {"K-Espoo": "Espoo"}     # liiga.fi:n nimi -> Kambin nimen osa
# Tallennettavat vetotyypit (vertailuun muiden yhtiöiden kanssa myös 2+ maalia ja 2+ syöttöä)
KAMBI_TYYPIT = ["maalit_1", "maalit_2", "maalit_3", "syotot_1", "syotot_2",
                "pisteet_1", "pisteet_2", "pisteet_3"]
KAMBI_KYLLA = ("OT_YES", "OT_OVER")
KAMBI_EI = ("OT_NO", "OT_UNDER")
# Hyväksyttävät markkinat vertailunimi-muodossa (samat lausekkeet sivulla, testi vertaa). Koko nimen on
# täsmättävä: ylimääräinen sana ("power play", "first", "period") tarkoittaa eri vetoa, ja se ohitetaan.
KAMBI_MARKKINAT = {
    "maalit": re.compile(r"^to score( at least \d+)?( goals?)? including overtime$"),
    "syotot": re.compile(r"^((player )?to (score|get|record|make|have) at least \d+|total) assists?( by the player)? including overtime$"),
    "pisteet": re.compile(r"^((player )?to (score|get|record|make|have) at least \d+|total) points?( by the player)? including overtime$"),
}
# Varjokirjanpidon ennusterivin sarakkeet id:n jälkeen. Neljä ensimmäistä ovat samat kuin vanhoilla
# riveillä (sivu lukee ne paikan mukaan), uudet lisätään loppuun.
VARJO_SARAKKEET = ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2", "maalit_2", "syotot_2", "pisteet_3"]
# Vihjesäännöt, samat kuin sivulla (pelaajat.js, testi vertaa). Päätös tallennetaan varjoon ennen peliä,
# joten sääntöjen muutos ei muuta vanhojen vihjeiden joukkoa eikä ROI:ta.
VARMA_RAJA = {"maalit_1": 0.25, "syotot_1": 0.30, "pisteet_1": 0.35, "pisteet_2": 0.20}
VARMA_MIN_VALUE = 0.08
ISO_MIN_VALUE = 0.15
ISO_MIN_TN = 0.08
VIHJE_RISTIRIITA = 0.10
KERROIN_IKA_H = 3         # vanhempaa kerrointa ei yhdistetä uuteen ennusteeseen (myös kohdeanalyysi.py)

# Ennakkoennusteet: yhtiöt julkaisevat Liigan pelaajavedot jo 1–2 päivää ennen ottelua, mutta
# kokoonpano julkaistaan vasta pelipäivänä klo 12. Walk-forward (Liiga 2024–2027, 25 044
# pelaaja-peliä): edellisen pelin pelaajista 91,5 % pelaa seuraavan pelin, heistä 84,2 % samassa
# ketjussa, ja ennuste edellisen pelin kokoonpanolla on lähes yhtä hyvä kuin oikealla (log loss
# piste 0,59132 vs 0,59091). Ennakkoennusteita ei tallenneta varjokirjanpitoon.
ENNAKKO_PAIVAT = 2        # ennakkoennusteet otteluille, jotka ovat enintään näin monen päivän päästä
ENNAKKO_MV_PELIT = 5      # oletettu maalivahti: eniten aloituksia joukkueen näin monesta viime pelistä
ENNAKKO_KETJU_PELIT = 3   # luottamus: pelasiko pelaaja samassa ketjussa joukkueen näin monessa viime pelissä

TESTAA = False            # True = aja walk-forward-testi (hidas), False = vain illan ennusteet
ARVIOINTI_ALKAA = "2025-09-01"   # arvioidaan kaudet 2025–26 ja 2026–27


# ===== DATA =====
def kausi_vuosi(paiva):
    # Liigan kausi nimetään päättymisvuoden mukaan: syyskuu 2026 -> 2027
    if paiva.month >= 7:
        return paiva.year + 1
    return paiva.year


def rooli(paikka, rooli_koodi, ketju):
    # Esim. "H1" = ykkösketjun hyökkääjä, "P2" = kakkospari.
    # 13. hyökkääjä ja 7. puolustaja pelaavat vähän, joten ne ovat omia ryhmiään.
    # Samoin muut numeroidut lisäpelaajat ("14. H", "8. P") ja harvinaiset yhdistelmät
    # (puolustaja ketjussa 4, hyökkääjä ketjussa 5).
    lisapelaaja = bool(rooli_koodi) and rooli_koodi[0].isdigit()
    if paikka == "H" and (lisapelaaja or ketju >= 5):
        return "H13"
    if paikka == "P" and (lisapelaaja or ketju >= 4):
        return "P7"
    return paikka + str(ketju)


def lue_pelit():
    # Lukee hae_maalivahdit.py:n keräämän datan ja palauttaa pelit aikajärjestyksessä:
    # jokaisella pelillä lista pelaajarivejä (pelaaja, joukkue, vastustaja, rooli, maalit, syötöt)
    with open(PELAAJADATA, "r", encoding="utf-8") as tiedosto:
        data = json.load(tiedosto)

    tilastot = lue_pelitilastot()
    pelit = []
    for avain, peli in data["pelit"].items():
        paiva = date.fromisoformat(peli["alkaa"][:10])
        rivit = []
        for pelaaja_id, puoli, paikka, koodi, ketju, m, s, _ in peli["pelaajat"]:
            koti = puoli == "K"
            rivit.append({
                "id": pelaaja_id,
                "joukkue": peli["koti"] if koti else peli["vieras"],
                "koti": koti,
                "paikka": paikka,
                "rooli": rooli(paikka, koodi, ketju),
                "ketju": ketju,
                "m": m,
                "s": s,
                # None = pelin tilastoja ei ole. Pelaaja puuttuu pelin tilastoista = ei ollut jäällä
                "t": tilastot[avain].get(pelaaja_id, (0,) * len(TILASTOKENTAT)) if avain in tilastot else None,
            })
        pelit.append({"avain": avain, "paiva": paiva, "kausi": kausi_vuosi(paiva),
                      "koti": peli["koti"], "vieras": peli["vieras"], "rivit": rivit})

    pelit.sort(key=lambda p: (p["paiva"], p["avain"]))
    return pelit, data["nimet"]


TILASTOKENTAT = ["timeofice", "shots", "expectedGoalsPlayer", "corsiFor", "corsiAgainst"]


def lue_pelitilastot():
    # {pelin avain: {pelaaja_id: (peliaika, laukaukset, xG, Corsi puolesta, Corsi vastaan)}}
    if not os.path.exists(PELITILASTOT):
        return {}
    with open(PELITILASTOT, "r", encoding="utf-8") as tiedosto:
        tilastot = json.load(tiedosto)
    i_id = tilastot["kentat"].index("playerId")
    paikat = [tilastot["kentat"].index(k) for k in TILASTOKENTAT]
    return {avain: {r[i_id]: tuple(r[i] or 0 for i in paikat) for r in peli["pelaajat"]}
            for avain, peli in tilastot["pelit"].items()}


# ===== MALLI =====
def paino(paiva, kausi, hetki, kausi_nyt, puoliintuminen, kausikerroin):
    # Aikapaino kuten poisson_malli.py:ssä: tuore peli 1, puoliintuminen päivää vanha 0,5
    ika = (hetki - paiva).days
    return 0.5 ** (ika / puoliintuminen) * kausikerroin ** (kausi_nyt - kausi)


def roolien_tahdit(pelit, hetki, puoliintuminen=PUOLIINTUMINEN, kausikerroin=KAUSIKERROIN,
                   ryhma="rooli", ketju_paino=KETJU_PAINO):
    # Liigan keskitaso jokaiselle roolille: (maaleja per peli, syöttöjä per peli).
    # ryhma="paikka" antaa keskitason pelkälle pelipaikalle (H/P).
    # Roolien tasot vaimennetaan kohti pelipaikan tasoa (KETJU_PAINO). Samat vaimennetut tasot
    # käytetään sekä pelaajan historian odotuksiin että illan odotukseen.
    kausi_nyt = kausi_vuosi(hetki)
    summat = {}     # rooli -> [paino, maalit, syötöt]
    for p in pelit:
        w = paino(p["paiva"], p["kausi"], hetki, kausi_nyt, puoliintuminen, kausikerroin)
        for r in p["rivit"]:
            s = summat.setdefault(r[ryhma], [0, 0, 0])
            s[0] += w
            s[1] += w * r["m"]
            s[2] += w * r["s"]
    tahdit = {rooli: (s[1] / s[0], s[2] / s[0]) for rooli, s in summat.items() if s[0] > 0}
    if ryhma != "rooli" or ketju_paino == 1:
        return tahdit

    # Pelipaikan taso tavallisista ketjuista ja pareista, jokainen yhtä painavana
    paikka = {}
    for p, roolit in [("H", ["H1", "H2", "H3", "H4"]), ("P", ["P1", "P2", "P3"])]:
        r = [tahdit[x] for x in roolit if x in tahdit]
        if r:
            paikka[p] = (sum(a for a, _ in r) / len(r), sum(b for _, b in r) / len(r))
    g = ketju_paino
    return {rooli: ((paikka[rooli[0]][0] ** (1 - g) * em ** g, paikka[rooli[0]][1] ** (1 - g) * es ** g)
                    if rooli[0] in paikka else (em, es))
            for rooli, (em, es) in tahdit.items()}


def liigakerroin(pelit, hetki, puoliintuminen=PUOLIINTUMINEN, kausikerroin=KAUSIKERROIN):
    # (maalien kerroin, syöttöjen kerroin): liigan tuore taso (LIIGATASO_PUOLIINTUMINEN) suhteessa
    # pitkän ajan tasoon, jolla pelaajien tasot on laskettu. Kauden alussa tuoreessa tasossa
    # on vähän pelejä, joten se vedetään kohti pitkää tasoa (LIIGATASO_KUTISTUS).
    kausi_nyt = kausi_vuosi(hetki)
    tuore = [0.0, 0.0, 0.0]          # paino, maalit, syötöt
    pitka = [0.0, 0.0, 0.0]
    for p in pelit:
        if p["paiva"] >= hetki:
            continue
        n = len(p["rivit"])
        m = sum(r["m"] for r in p["rivit"])
        s = sum(r["s"] for r in p["rivit"])
        wt = 0.5 ** ((hetki - p["paiva"]).days / LIIGATASO_PUOLIINTUMINEN)
        wp = paino(p["paiva"], p["kausi"], hetki, kausi_nyt, puoliintuminen, kausikerroin)
        for summa, w in [(tuore, wt), (pitka, wp)]:
            summa[0] += w * n
            summa[1] += w * m
            summa[2] += w * s
    if pitka[0] == 0 or pitka[1] == 0 or pitka[2] == 0:
        return 1.0, 1.0
    pitka_m, pitka_s = pitka[1] / pitka[0], pitka[2] / pitka[0]
    tuore_m = (tuore[1] + LIIGATASO_KUTISTUS * pitka_m) / (tuore[0] + LIIGATASO_KUTISTUS)
    tuore_s = (tuore[2] + LIIGATASO_KUTISTUS * pitka_s) / (tuore[0] + LIIGATASO_KUTISTUS)
    return (tuore_m / pitka_m) ** LIIGATASO_PAINO, (tuore_s / pitka_s) ** LIIGATASO_PAINO


def pelaajan_summat(historia, hetki, tahdit, muoto_pelit=MUOTO_PELIT,
                    puoliintuminen=PUOLIINTUMINEN, kausikerroin=KAUSIKERROIN):
    # historia: pelaajan aiemmat pelit aikajärjestyksessä [(päivä, kausi, rooli, maalit, syötöt)]
    # Palauttaa summat: toteutuneet ja roolin perusteella odotetut.
    #   koko  = kaikki pelit aikapainoin
    #   muoto = viimeiset muoto_pelit peliä ilman aikapainoa
    kausi_nyt = kausi_vuosi(hetki)
    koko = [0.0, 0.0, 0.0, 0.0]     # maalit, odotetut maalit, syötöt, odotetut syötöt
    muoto = [0.0, 0.0, 0.0, 0.0]
    raja = len(historia) - muoto_pelit
    for i, (paiva, kausi, r, m, s, *_) in enumerate(historia):
        em, es = tahdit.get(r, (0, 0))
        w = paino(paiva, kausi, hetki, kausi_nyt, puoliintuminen, kausikerroin)
        rivi = (m, em, s, es)
        for j in range(4):
            koko[j] += w * rivi[j]
        if i >= raja:
            for j in range(4):
                muoto[j] += rivi[j]
    return koko, muoto


def tasot(koko, muoto, kutistus_m=KUTISTUS_MAALIT, kutistus_s=KUTISTUS_SYOTOT,
          muoto_paino=MUOTO_PAINO, muoto_kutistus=MUOTO_KUTISTUS):
    # Pelaajan taso (suhdeluku roolin keskitasoon) maaleille ja syötöille
    tulos = []
    for j, kutistus in [(0, kutistus_m), (2, kutistus_s)]:
        pitka = (koko[j] + kutistus) / (koko[j + 1] + kutistus)
        # Muoto vedetään kohti pitkän ajan tasoa, jottei yksi hyvä ilta heilauta liikaa
        lyhyt = (muoto[j] + muoto_kutistus * pitka) / (muoto[j + 1] + muoto_kutistus)
        tulos.append((1 - muoto_paino) * pitka + muoto_paino * lyhyt)
    return tulos


def roolien_tilastot(pelit, hetki):
    # Roolin keskiarvo peliä kohti: {rooli: [m, s, peliaika, laukaukset, xG]}. Vain pelit, joilla on tilastot
    kausi_nyt = kausi_vuosi(hetki)
    summat = {}
    for p in pelit:
        if p["paiva"] >= hetki or not p["rivit"] or p["rivit"][0].get("t") is None:
            continue
        w = paino(p["paiva"], p["kausi"], hetki, kausi_nyt, PUOLIINTUMINEN, KAUSIKERROIN)
        for r in p["rivit"]:
            s = summat.setdefault(r["rooli"], [0.0] * 6)
            for i, x in enumerate((r["m"], r["s"], *r["t"][:3], 1)):
                s[i] += w * x
    return {rooli: [x / s[5] for x in s[:5]] for rooli, s in summat.items()}


def tasokorjaus(historia, hetki, roolit):
    # Kertoimet pelaajan tasoon: (maalit, syötöt). Pelaajaa verrataan rooleihin, joissa hän on pelannut, joten
    # korjaus ei riipu illan roolista ja sivu voi laskea ennusteen oikealla kokoonpanolla ilman muutoksia.
    pelit = [h for h in historia if len(h) > 5 and h[5] is not None and h[2] in roolit]
    if not pelit:
        return 1.0, 1.0
    kausi_nyt = kausi_vuosi(hetki)
    oma = [0.0] * 5              # m, s, peliaika, laukaukset, xG aikapainoin
    odotus = [0.0] * 5           # sama, jos pelaaja olisi pelannut kuin roolinsa keskiverto
    n = cf = ca = 0.0
    for paiva, kausi, r, m, s, t in pelit:
        w = paino(paiva, kausi, hetki, kausi_nyt, PUOLIINTUMINEN, KAUSIKERROIN)
        n += w
        cf += w * t[3]
        ca += w * t[4]
        for i, x in enumerate((m, s, *t[:3])):
            oma[i] += w * x
            odotus[i] += w * roolit[r][i]

    def taso(i, avain):
        lisa = TASO_KUTISTUS[avain] * odotus[i] / n
        return math.log((oma[i] + lisa + 1e-9) / (odotus[i] + lisa + 1e-9))
    viisi, kymmenen = pelit[-5:], pelit[-10:]
    aika = TASO_KUTISTUS["toi"] * odotus[2] / n
    maalit = taso(0, "m")
    muuttujat = {
        "maalit": maalit, "syotot": taso(1, "s"), "xg": taso(4, "xg"), "laukaukset_maalit": taso(3, "l") - maalit,
        # Peliaika 5 viime pelissä verrattuna samojen roolien keskiarvoon
        "peliaika": math.log((sum(h[5][0] for h in viisi) + aika) / (sum(roolit[h[2]][2] for h in viisi) + aika)),
        # Pisteet 10 viime pelissä verrattuna omaan pitkän ajan tahtiin
        "vire": math.log((sum(h[3] + h[4] for h in kymmenen) + 3) / ((oma[0] + oma[1]) / n * len(kymmenen) + 3)),
        "corsi": (cf + 100) / (cf + ca + 200) - 0.5,
    }
    return tuple(math.exp(sum(b * muuttujat[k] for k, b in TASOKORJAUS[laji].items())) for laji in "ms")


def ottelukerroin(pmalli, joukkue, vastustaja, koti, vastustajan_mv, joukkue_eilen, vastustaja_eilen):
    # Joukkueen odotetut maalit tässä ottelussa suhteessa sen tavalliseen tasoon.
    # Joukkueen oma hyökkäys on jo pelaajan tasossa, joten se jätetään pois.
    ka = (pmalli["koti_ka"] + pmalli["vieras_ka"]) / 2
    kerroin = (pmalli["koti_ka"] if koti else pmalli["vieras_ka"]) / ka
    kerroin *= pmalli["puol"].get(vastustaja, 1.0)
    kerroin *= 1 - pmalli.get("mv_paino", 0) * pmalli.get("mv_tasot", {}).get(str(vastustajan_mv), 0)
    vasymys = pmalli.get("vasymys", 0)
    if joukkue_eilen:
        kerroin *= 1 - vasymys
    if vastustaja_eilen:
        kerroin *= 1 + vasymys
    return kerroin


def sido_markkinaan(malli_tn, kambi_reilu, paino=MARKKINA_PAINO):
    # Markkinaan sidottu todennäköisyys logit-asteikolla (sama laskenta kuin sivulla)
    if kambi_reilu is None or malli_tn is None:
        return malli_tn

    def logit(p):
        p = min(max(p, 1e-6), 1 - 1e-6)
        return math.log(p / (1 - p))
    return 1 / (1 + math.exp(-(paino * logit(kambi_reilu) + (1 - paino) * logit(malli_tn))))


def vahintaan(lam, k):
    # Poisson: P(X ≥ k) = 1 − P(0) − ... − P(k−1)
    return 1 - sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k))


def todennakoisyydet(lam_m, lam_s):
    lam_p = lam_m + lam_s
    return {
        "maalit_1": vahintaan(lam_m, 1), "maalit_2": vahintaan(lam_m, 2),
        "syotot_1": vahintaan(lam_s, 1), "syotot_2": vahintaan(lam_s, 2),
        "pisteet_1": vahintaan(lam_p, 1), "pisteet_2": vahintaan(lam_p, 2),
        "pisteet_3": vahintaan(lam_p, 3),
    }


def historiat(pelit, ennen):
    # Jokaisen pelaajan aiemmat pelit ennen annettua päivää
    tulos = {}
    for p in pelit:
        if p["paiva"] >= ennen:
            break
        for r in p["rivit"]:
            tulos.setdefault(r["id"], []).append((p["paiva"], p["kausi"], r["rooli"], r["m"], r["s"], r.get("t")))
    return tulos


# ===== ILLAN ENNUSTEET =====
def illan_pelit(ohjelma, tanaan):
    # Ensimmäinen pelipäivä tänään tai myöhemmin, jolla on päättymättömiä pelejä. Mukaan
    # koko päivä, myös jo alkaneet pelit, jotta myöhässä käynnistyvä ajo ei pudota niitä.
    # Lisäksi päättymättömät pelit ENNAKKO_PAIVAT päivän sisällä (ennakkoennusteet).
    tulevat = [p for p in ohjelma if not p["ended"] and p["start"][:10] >= tanaan.isoformat()]
    if not tulevat:
        return None, []
    paiva = min(p["start"][:10] for p in tulevat)
    raja = (tanaan + timedelta(days=ENNAKKO_PAIVAT)).isoformat()
    valitut = [p for p in ohjelma if p["start"][:10] == paiva
               or (paiva < p["start"][:10] <= raja and not p["ended"])]
    return paiva, sorted(valitut, key=lambda p: p["start"])


def pelasi_edellisena_paivana(ohjelma, joukkue, paiva, viimeisimmat):
    # Väsymys: pelasiko joukkue ottelupäivää edeltävänä päivänä. Otteluohjelmasta, jotta myös
    # huomisen ottelun väsymys tunnetaan (tämän päivän peli ei ole vielä joukkuemallissa).
    eilen = (date.fromisoformat(paiva) - timedelta(days=1)).isoformat()
    if viimeisimmat.get(joukkue) == eilen:
        return True
    return any(p["start"][:10] == eilen and joukkue in (p["homeTeamName"], p["awayTeamName"])
               for p in ohjelma)


def kokoonpano(pelaajat, pois_sivussa=False):
    # Illan kokoonpano: kenttäpelaajat, joilla on ketju, ja aloittava maalivahti.
    # pois_sivussa = jätetään pois loukkaantuneet ja pelikieltoiset (oletettu kokoonpano)
    kentalla = [p for p in pelaajat if p.get("line") is not None and p.get("role") != "GOALIE"
                and not (pois_sivussa and (p.get("injured") or p.get("suspended")))]
    vahti = None
    for p in pelaajat:
        if p.get("role") == "GOALIE" and p.get("line") == 1:
            vahti = p["id"]
    return kentalla, vahti


# ===== ENNAKKO: OLETETTU KOKOONPANO =====
def lue_ennakkodata(pelit):
    # Ennakkoennusteiden tausta jo pelatuista peleistä:
    #   kokoonpanot[joukkue] = [(pelin avain, {pelaaja_id: rooli})], uusin ensin
    #   aloittajat[joukkue]  = [(pelin avain, vahdin id, nimi)], uusin ensin
    #   peliajat[pelaaja_id] = [(alkaa, peliaika sekunteina)], vanhin ensin
    kokoonpanot = {}
    for p in reversed(pelit):
        joukkueet = {}
        for r in p["rivit"]:
            joukkueet.setdefault(r["joukkue"], {})[r["id"]] = r["rooli"]
        for joukkue, roolit in joukkueet.items():
            kokoonpanot.setdefault(joukkue, []).append((p["avain"], roolit))

    vahdit = {}
    if os.path.exists(MAALIVAHDIT):
        with open(MAALIVAHDIT, "r", encoding="utf-8") as tiedosto:
            vahdit = json.load(tiedosto)
    aloittajat = {}
    for p in reversed(pelit):
        v = vahdit.get(p["avain"]) or {}
        for puoli, joukkue in [("koti", p["koti"]), ("vieras", p["vieras"])]:
            if (v.get(puoli) or {}).get("id"):
                aloittajat.setdefault(joukkue, []).append((p["avain"], v[puoli]["id"], v[puoli].get("nimi")))

    peliajat = {}
    if os.path.exists(PELITILASTOT):
        with open(PELITILASTOT, "r", encoding="utf-8") as tiedosto:
            tilastot = json.load(tiedosto)
        i_id = tilastot["kentat"].index("playerId")
        i_aika = tilastot["kentat"].index("timeofice")
        for peli in tilastot["pelit"].values():
            for rivi in peli["pelaajat"]:
                if rivi[i_aika]:
                    peliajat.setdefault(rivi[i_id], []).append((peli["alkaa"], rivi[i_aika]))
        for lista in peliajat.values():
            lista.sort()
    return {"kokoonpanot": kokoonpanot, "aloittajat": aloittajat, "peliajat": peliajat}


def edellinen_kokoonpano(ohjelma, joukkue, ennen, haetut):
    # Joukkueen edellisen ottelun liiga.fi-kokoonpano (line, role, roleCode): uusin ennen tätä
    # ottelua oleva peli, jonka kokoonpano on julkaistu (myös tänään pelattava peli, jos sen
    # kokoonpano on jo tiedossa). Pois pelaajat, jotka olivat siinä pelissä loukkaantuneita tai
    # pelikiellossa. -> (pelin avain, alkaa, kenttäpelaajat, aloittava vahti) tai None
    aiemmat = sorted([p for p in ohjelma if p["start"] < ennen
                      and joukkue in (p["homeTeamName"], p["awayTeamName"])],
                     key=lambda p: p["start"], reverse=True)
    for peli in aiemmat[:2]:
        avain = str(peli["season"]) + "_" + str(peli["id"])
        if avain not in haetut:
            haetut[avain] = hae_json("https://liiga.fi/api/v2/games/" + str(peli["season"]) + "/" + str(peli["id"]))
            time.sleep(TAUKO)
        data = haetut[avain]
        if data is None:
            return None
        puoli = "homeTeamPlayers" if peli["homeTeamName"] == joukkue else "awayTeamPlayers"
        pelaajat = data.get(puoli, [])
        kentalla, vahti = kokoonpano(pelaajat, pois_sivussa=True)
        if kentalla:
            vahdin_nimi = next((p["firstName"] + " " + p["lastName"] for p in pelaajat if p["id"] == vahti), None)
            return avain, peli["start"], kentalla, (vahti, vahdin_nimi)
    return None


def oletettu_vahti(aloittajat, lahde_avain, lahde_vahti):
    # Aloittaja, jolla eniten aloituksia joukkueen ENNAKKO_MV_PELIT viime pelistä (tasatilanteessa
    # tuorein). Oletetun kokoonpanon peli lisätään alkuun, jos se ei ole vielä datassa (kesken).
    lista = list(aloittajat)
    if lahde_vahti[0] is not None and all(a != lahde_avain for a, _, _ in lista):
        lista.insert(0, (lahde_avain, lahde_vahti[0], lahde_vahti[1]))
    viime = lista[:ENNAKKO_MV_PELIT]
    if not viime:
        return None, None
    maarat = Counter(v for _, v, _ in viime)
    eniten = max(maarat.values())
    return next((v, nimi) for _, v, nimi in viime if maarat[v] == eniten)


def oletetut_kokoonpanot(ohjelma, peli, data, haetut, ennakkodata):
    # Molempien joukkueiden oletettu kokoonpano ja maalivahti. None, jos jommaltakummalta
    # puuttuu edellinen peli (esim. kauden ensimmäinen ottelu) tai haku epäonnistui.
    tulos = {}
    for puoli, joukkue, avain_pelaajat in [("K", peli["homeTeamName"], "homeTeamPlayers"),
                                            ("V", peli["awayTeamName"], "awayTeamPlayers")]:
        edellinen = edellinen_kokoonpano(ohjelma, joukkue, peli["start"], haetut)
        if edellinen is None:
            return None
        lahde_avain, alkaa, kentalla, lahde_vahti = edellinen
        # Joukkueesta lähtenyt pelaaja ei voi pelata: mukaan vain tämän ottelun pelaajistossa olevat
        pelaajisto = {p["id"] for p in data.get(avain_pelaajat, [])}
        if pelaajisto:
            kentalla = [p for p in kentalla if p["id"] in pelaajisto]
        vahti = oletettu_vahti(ennakkodata["aloittajat"].get(joukkue, []), lahde_avain, lahde_vahti)
        roolit = {p["id"]: rooli(pelipaikka(p), p.get("roleCode"), p["line"]) for p in kentalla}
        tulos[puoli] = {"pelaajat": kentalla, "vahti": vahti, "alkaa": alkaa, "avain": lahde_avain,
                        "roolit": roolit, "joukkue": joukkue}
    return tulos


def ennakkotiedot(pelaaja_id, puoli, historia, kausi_nyt, ennakkodata):
    # Ennakkoennusteen lisäkentät: luottamus ja pelaajan tausta (tietoa, ei erillinen signaali,
    # koska malli ja markkina huomioivat nämä jo)
    rooli_ed = puoli["roolit"][pelaaja_id]
    viime = list(ennakkodata["kokoonpanot"].get(puoli["joukkue"], []))
    if all(a != puoli["avain"] for a, _ in viime):
        viime.insert(0, (puoli["avain"], puoli["roolit"]))
    sama_ketju = all(r.get(pelaaja_id) == rooli_ed for _, r in viime[:ENNAKKO_KETJU_PELIT])

    pisteet = [h[3] + h[4] for h in historia]
    kauden = [h[3] + h[4] for h in historia if h[1] == kausi_nyt]
    ajat = [aika for _, aika in ennakkodata["peliajat"].get(pelaaja_id, [])[-5:]]
    return {
        "ennakko": True, "kokoonpano": "oletettu",
        # pelasi_edellisen on aina tosi: oletettu kokoonpano otetaan edellisestä pelistä
        "luottamus": {"pelasi_edellisen": True, "sama_ketju_3": sama_ketju},
        "tausta": {
            "p5": sum(pisteet[-5:]), "p10": sum(pisteet[-10:]), "pelit": len(pisteet),
            "ppg": round(sum(kauden) / len(kauden), 2) if kauden else None,
            "osuma": round(sum(1 for x in kauden if x >= 1) / len(kauden), 3) if kauden else None,
            "kauden_pelit": len(kauden),
            "toi5": round(sum(ajat) / len(ajat)) if ajat else None,       # sekuntia
            "rooli_ed": rooli_ed,
        },
    }


def tee_ennusteet(pelit, nimet, pmalli, tanaan):
    # Palauttaa None, jos jokin haku epäonnistui: silloin edellinen tiedosto jää voimaan
    ohjelma = hae_json("https://liiga.fi/api/v2/schedule?tournament=runkosarja&season=" + str(LIIGA_KAUSI))
    if ohjelma is None:
        return None
    paiva, illan = illan_pelit(ohjelma, tanaan)
    if paiva is None:
        print("Ei tulevia pelejä")
        return {"paivitetty": datetime.now().astimezone().isoformat(timespec="minutes"),
                "pvm": None, "versio": VERSIO, "viime_pelit": MUOTO_PELIT, "ottelut": []}

    hetki = date.fromisoformat(paiva)
    aiemmat = [p for p in pelit if p["paiva"] < hetki]
    tahdit = roolien_tahdit(aiemmat, hetki)
    roolit = roolien_tilastot(aiemmat, hetki)
    liiga = liigakerroin(aiemmat, hetki)
    print(f"Liigatason kerroin: maalit {liiga[0]:.3f}, syötöt {liiga[1]:.3f}")
    pelaajien_historia = historiat(pelit, hetki)
    kausi_nyt = kausi_vuosi(hetki)
    viimeisimmat = pmalli.get("viimeisin_peli", {})
    ennakko_raja = (tanaan + timedelta(days=ENNAKKO_PAIVAT)).isoformat()
    ennakkodata = None        # luetaan vasta, kun ennakkoennusteita tarvitaan
    haetut = {}               # tällä ajolla haetut liiga.fi-pelit (pelin avain -> data)

    ottelut = []
    for peli in illan:
        avain = str(peli["season"]) + "_" + str(peli["id"])
        koti, vieras = peli["homeTeamName"], peli["awayTeamName"]
        data = hae_json("https://liiga.fi/api/v2/games/" + str(peli["season"]) + "/" + str(peli["id"]))
        time.sleep(TAUKO)
        if data is None:
            return None
        haetut[avain] = data
        koti_kp, koti_mv = kokoonpano(data.get("homeTeamPlayers", []))
        vieras_kp, vieras_mv = kokoonpano(data.get("awayTeamPlayers", []))
        valmis = len(koti_kp) > 0 and len(vieras_kp) > 0

        # Ennakko: kokoonpanoa ei ole vielä julkaistu -> oletetaan joukkueen edellisen pelin
        # kokoonpano ja useimmin aloittanut maalivahti. Oikea kokoonpano korvaa ennakon heti.
        ennakko = None
        if not valmis and not peli["ended"] and peli["start"][:10] <= ennakko_raja:
            if ennakkodata is None:
                ennakkodata = lue_ennakkodata(pelit)
            ennakko = oletetut_kokoonpanot(ohjelma, peli, data, haetut, ennakkodata)
            if ennakko:
                koti_kp, koti_mv = ennakko["K"]["pelaajat"], ennakko["K"]["vahti"][0]
                vieras_kp, vieras_mv = ennakko["V"]["pelaajat"], ennakko["V"]["vahti"][0]

        # Väsymys ottelupäivän mukaan (ennakko-ottelu voi olla huomenna)
        koti_eilen = pelasi_edellisena_paivana(ohjelma, koti, peli["start"][:10], viimeisimmat)
        vieras_eilen = pelasi_edellisena_paivana(ohjelma, vieras, peli["start"][:10], viimeisimmat)
        kertoimet = {
            True: ottelukerroin(pmalli, koti, vieras, True, vieras_mv, koti_eilen, vieras_eilen),
            False: ottelukerroin(pmalli, vieras, koti, False, koti_mv, vieras_eilen, koti_eilen),
        }
        ka = (pmalli["koti_ka"] + pmalli["vieras_ka"]) / 2
        odotetut = [ka * pmalli["hyok"].get(koti, 1) * kertoimet[True],
                    ka * pmalli["hyok"].get(vieras, 1) * kertoimet[False]]

        # Koko pelaajiston tasot (myös ne, jotka eivät ole vielä kokoonpanossa). Sivu hakee
        # illan kokoonpanon itse liiga.fi:stä ja laskee niistä ennusteet, joten ennusteet
        # eivät riipu siitä, milloin GitHubin ajastettu ajo sattuu käynnistymään.
        pelaajatasot = {}
        for puoli, avain_pelaajat in [("K", "homeTeamPlayers"), ("V", "awayTeamPlayers")]:
            for p in data.get(avain_pelaajat, []):
                if p.get("role") == "GOALIE":
                    continue
                t = pelaajan_tasot(pelaajien_historia.get(p["id"], []), hetki, tahdit, kausi_nyt, roolit)
                t["nimi"] = p["firstName"] + " " + p["lastName"]
                t["puoli"] = puoli
                pelaajatasot[str(p["id"])] = t
        mv_tasot = pmalli.get("mv_tasot", {})
        vahdit = {str(p["id"]): round(mv_tasot.get(str(p["id"]), 0), 4)
                  for p in data.get("homeTeamPlayers", []) + data.get("awayTeamPlayers", [])
                  if p.get("role") == "GOALIE"}
        # Ottelukerroin ilman vastustajan maalivahtia: sivu lisää sen aloittajan mukaan
        pohja = [ottelukerroin(pmalli, koti, vieras, True, None, koti_eilen, vieras_eilen),
                 ottelukerroin(pmalli, vieras, koti, False, None, vieras_eilen, koti_eilen)]

        rivit = []
        if valmis or ennakko:
            for on_koti, kp, joukkue, puoli in [(True, koti_kp, koti, "K"), (False, vieras_kp, vieras, "V")]:
                kerroin = kertoimet[on_koti] ** OTTELUKERROIN_PAINO * (KOTIETU if on_koti else 1 / KOTIETU)
                for p in kp:
                    historia = pelaajien_historia.get(p["id"], [])
                    t = pelaajatasot.get(str(p["id"])) or pelaajan_tasot(historia, hetki, tahdit, kausi_nyt, roolit)
                    rivi = pelaajan_ennuste(p, joukkue, kerroin, tahdit, t, liiga)
                    if ennakko:
                        rivi.update(ennakkotiedot(p["id"], ennakko[puoli], historia, kausi_nyt, ennakkodata))
                    rivit.append(rivi)

        rivit.sort(key=lambda r: r["tn"]["pisteet_1"], reverse=True)
        ottelu = {"avain": avain, "alkaa": peli["start"], "koti": koti, "vieras": vieras,
                  "paattynyt": peli["ended"],
                  "odotetut_maalit": [round(x, 2) for x in odotetut],
                  "kokoonpano": valmis, "pelaajat": rivit,
                  "kerroin_pohja": [round(x, 4) for x in pohja],
                  "vahdit": vahdit, "pelaajatasot": pelaajatasot}
        if ennakko:
            # kokoonpano pysyy epätotena: ennakkoennusteet eivät mene varjokirjanpitoon
            ottelu["ennakko"] = True
            ottelu["oletetut_vahdit"] = [ennakko["K"]["vahti"][1], ennakko["V"]["vahti"][1]]
            ottelu["oletettu_pohja"] = [ennakko["K"]["alkaa"], ennakko["V"]["alkaa"]]
        ottelut.append(ottelu)
        tila = f"{len(rivit)} pelaajaa" if valmis else \
            f"ennakko, oletettu kokoonpano {len(rivit)} pelaajaa" if ennakko else "kokoonpano puuttuu"
        print(f"{peli['start'][:10]} {koti} - {vieras}: {tila}")

    # Mallin osat, joilla sivu laskee ennusteet itse (sama laskenta kuin pelaajan_ennuste)
    malli = {"tahdit": {r: [round(em, 5), round(es, 5)] for r, (em, es) in tahdit.items()},
             "ottelukerroin_paino": OTTELUKERROIN_PAINO, "mv_paino": pmalli.get("mv_paino", 0),
             "nousija_raja": NOUSIJA_RAJA, "nousija_min_pelit": NOUSIJA_MIN_PELIT,
             # Sivu käyttää samaa kerrointa (lasketaan vain täällä)
             "liigakerroin": [round(liiga[0], 4), round(liiga[1], 4)], "ketju_paino": KETJU_PAINO,
             "kotietu": KOTIETU, "markkina_paino": MARKKINA_PAINO}
    return {"paivitetty": datetime.now().astimezone().isoformat(timespec="minutes"),
            "pvm": paiva, "versio": VERSIO, "viime_pelit": MUOTO_PELIT, "malli": malli,
            "ottelut": ottelut}


def pelaajan_tasot(historia, hetki, tahdit, kausi_nyt, roolit):
    # Pelaajan tasot, jotka eivät riipu illan roolista: taso = suhdeluku roolin
    # keskitasoon (maalit, syötöt), aiempi = sama ennen tätä kautta (nousijat), haastaja = taso
    # tasokorjauksen kanssa (versio 8, vain varjokirjanpidon vertailuun).
    # Pyöristys 4 desimaaliin, jotta sivu ja tämä tiedosto laskevat saman tuloksen.
    koko, muoto = pelaajan_summat(historia, hetki, tahdit)
    taso_m, taso_s = tasot(koko, muoto)
    korjaus_m, korjaus_s = tasokorjaus(historia, hetki, roolit)
    # Uusi pelaaja = roolinsa keskitaso (taso 1)
    aiempi, _ = pelaajan_summat([h for h in historia if h[1] < kausi_nyt], hetki, tahdit, 0)
    aiempi_m, aiempi_s = tasot(aiempi, [0, 0, 0, 0], muoto_paino=0)
    kauden = [h for h in historia if h[1] == kausi_nyt]
    viime = historia[-MUOTO_PELIT:]
    km = sum(h[3] for h in kauden)
    ks = sum(h[4] for h in kauden)
    vm = sum(h[3] for h in viime)
    vs = sum(h[4] for h in viime)
    return {
        "taso": [round(taso_m, 4), round(taso_s, 4)],
        "haastaja": [round(taso_m * korjaus_m, 4), round(taso_s * korjaus_s, 4)],
        "aiempi": [round(aiempi_m, 4), round(aiempi_s, 4)],
        "kausi": {"ottelut": len(kauden), "maalit": km, "syotot": ks, "pisteet": km + ks},
        "viime": {"ottelut": len(viime), "maalit": vm, "syotot": vs, "pisteet": vm + vs},
    }


def pelaajan_ennuste(p, joukkue, kerroin, tahdit, t, liiga=(1.0, 1.0)):
    # Illan ennuste: pelaajan taso × illan roolin keskitaso × ottelukerroin × liigatason kerroin
    paikka = pelipaikka(p)
    r = rooli(paikka, p.get("roleCode"), p["line"])
    em, es = tahdit.get(r, tahdit.get(paikka + "4", (0.05, 0.1)))
    lam_m = t["taso"][0] * em * kerroin * liiga[0]
    lam_s = t["taso"][1] * es * kerroin * liiga[1]

    # Nousija: mallin odotus verrattuna pelaajan tasoon ennen tätä kautta. Vetoyhtiöt
    # nojaavat usein tähän vanhaan tasoon. Ottelu- ja liigakerroin supistuvat suhteesta pois.
    aiempi_lam = (t["aiempi"][0] * em * liiga[0] + t["aiempi"][1] * es * liiga[1]) * kerroin
    nosto = (lam_m + lam_s) / aiempi_lam - 1
    nousija = None
    if nosto >= NOUSIJA_RAJA and t["kausi"]["ottelut"] >= NOUSIJA_MIN_PELIT:
        nousija = {"nosto": round(nosto, 2), "aiempi": round(aiempi_lam, 3),
                   "nyt": round(lam_m + lam_s, 3)}

    return {
        "id": p["id"], "nimi": p["firstName"] + " " + p["lastName"], "joukkue": joukkue,
        "pp": paikka, "ketju": p["line"],
        "kausi": t["kausi"],
        "viime": t["viime"],
        "lambda": {"maalit": round(lam_m, 3), "syotot": round(lam_s, 3)},
        "tn": {k: round(v, 4) for k, v in todennakoisyydet(lam_m, lam_s).items()},
        "tn_verrokki": {k: round(v, 4) for k, v in todennakoisyydet(
            t["haastaja"][0] * em * kerroin * liiga[0], t["haastaja"][1] * es * kerroin * liiga[1]).items()},
        "nousija": nousija,
    }


# ===== KAMBI-KERTOIMET =====
def vertailunimi(nimi):
    # "Jiří Ticháček" -> "jiri tichacek", "K-Espoo" -> "k espoo"
    nimi = unicodedata.normalize("NFD", (nimi or "").lower())
    nimi = "".join(merkki for merkki in nimi if not unicodedata.combining(merkki))
    return re.sub(r"[^a-z0-9]+", " ", nimi).strip()


def sama_joukkue(liiga_nimi, kambi_nimi):
    a = vertailunimi(KAMBI_JOUKKUEET.get(liiga_nimi, liiga_nimi))
    b = vertailunimi(kambi_nimi)
    return a != "" and b != "" and (a in b or b in a)


def kambi_markkina(markkina):
    # Markkinan nimi -> "maalit", "syotot", "pisteet" tai None (muu veto)
    nimi = vertailunimi(markkina)
    return next((tyyppi for tyyppi, muoto in KAMBI_MARKKINAT.items() if muoto.search(nimi)), None)


def kambi_vetotyyppi(markkina, raja):
    # "Player to score at least 2 points - Including Overtime" + 2 -> "pisteet_2"
    tyyppi = kambi_markkina(markkina)
    if raja is None or tyyppi is None:
        return None
    avain = tyyppi + "_" + str(raja)
    return avain if avain in KAMBI_TYYPIT else None


def kambi_raja(vaihtoehto, markkina=""):
    # Kambin raja on tuhannesosina: 2000 = "vähintään 2". Yli/alle-vedon puolikas raja
    # pyöristetään ylös: yli 0,5 = 1+, yli 2,5 = 3+ (round(2.5) olisi 2).
    # None = raja ei vastaa mallin vetoa. Yli/alle kokonaisluvulla palauttaa panoksen tasan rajalla,
    # eikä palautusta lasketa EV:ssä. Poikkeus: "at least 2" kertoo, että 2 riittää osumaan.
    linja = vaihtoehto.get("line")
    yli_alle = vaihtoehto.get("type") in ("OT_OVER", "OT_UNDER")
    vahintaan_n = re.search(r"at least (\d+)", markkina.lower())
    n = int(vahintaan_n.group(1)) if vahintaan_n else None
    if not linja:
        return None if yli_alle and n is None else n or 1
    if linja % 1000 == 500:
        raja = linja // 1000 + 1
    elif linja % 1000 == 0 and (not yli_alle or n is not None):
        raja = linja // 1000
    else:
        return None
    return raja if n in (None, raja) else None


def lue_pelaajakertoimet(tarjoukset):
    # -> {pelaajan vertailunimi: {vetotyyppi: [kerroin, markkina]}}
    # markkina = yhtiön oma todennäköisyys ilman marginaalia (None, jos "Ei" puuttuu)
    # Vain tunnetut vaihtoehtotyypit: muiden vastaavuutta mallin vetoon ei ole vahvistettu
    tulos = {}
    tuntemattomat = set()
    ohitetut = set()
    for tarjous in tarjoukset or []:
        kylla = {}
        ei = {}
        markkinan_nimi = (tarjous.get("criterion") or {}).get("englishLabel") or ""
        if kambi_markkina(markkinan_nimi) is None:
            if any(v.get("participant") for v in tarjous.get("outcomes") or []):
                ohitetut.add(markkinan_nimi)
            continue
        for vaihtoehto in tarjous.get("outcomes") or []:
            if not vaihtoehto.get("participant"):
                continue
            avain = kambi_vetotyyppi(markkinan_nimi, kambi_raja(vaihtoehto, markkinan_nimi))
            if avain is None:
                continue
            if vaihtoehto.get("status") != "OPEN" or not vaihtoehto.get("odds"):
                continue
            # "Alle" on sama kuin "Ei": sen kerrointa ei saa tulkita osumakertoimeksi
            tyyppi = vaihtoehto.get("type")
            if tyyppi not in KAMBI_KYLLA + KAMBI_EI:
                tuntemattomat.add(avain + " " + str(tyyppi))
                continue
            kohde = kylla if tyyppi in KAMBI_KYLLA else ei
            kohde[(vertailunimi(vaihtoehto["participant"]), avain)] = vaihtoehto["odds"] / 1000
        for (nimi, avain), kerroin in kylla.items():
            markkina = None
            if (nimi, avain) in ei:
                markkina = round((1 / kerroin) / (1 / kerroin + 1 / ei[(nimi, avain)]), 4)
            tulos.setdefault(nimi, {})[avain] = [kerroin, markkina]
    if tuntemattomat:
        print("VAROITUS: Kambin tuntemattomat vaihtoehtotyypit ohitettiin:", ", ".join(sorted(tuntemattomat)))
    if ohitetut:                             # näkyviin, jotta oikean markkinan nimenmuutos huomataan
        print("Kambin ohitetut pelaajamarkkinat:", "; ".join(sorted(ohitetut)))
    return tulos


def pelaajan_kertoimet(kertoimet, nimi, omat_nimet):
    # Sama nimi, samat nimen osat eri järjestyksessä tai sukunimi + alkukirjain.
    # Varanimeksi ei kelpaa toisen saman ottelun pelaajan oma nimi.
    nimi = vertailunimi(nimi)
    if nimi in kertoimet:
        return kertoimet[nimi]
    osat = nimi.split(" ")
    ehdokkaat_kaikki = [n for n in kertoimet if n not in omat_nimet]
    kokeilut = [
        lambda n: sorted(n.split(" ")) == sorted(osat),
        lambda n: n.split(" ")[1:] == osat[1:] and n[:1] == osat[0][:1],
    ]
    for kokeilu in kokeilut:
        ehdokkaat = [n for n in ehdokkaat_kaikki if kokeilu(n)]
        if len(ehdokkaat) == 1:
            return kertoimet[ehdokkaat[0]]
    return {}


def hae_kambi_kertoimet(ottelut, polku="ice_hockey/finland/liiga/all", samat=sama_joukkue):
    # -> {ottelun avain: {"pelaaja_id": {vetotyyppi: [kerroin, markkina]}}}
    # Avain puuttuu = haku epäonnistui. Avaimella tyhjä = haku onnistui, mutta Kambi ei tarjoa vetoja.
    # polku ja samat (joukkuenimien vertailu) vaihtuvat sarjan mukaan (ks. nhl_pelaajamalli.py)
    lista = hae_json(KAMBI_OSOITE + "listView/" + polku + "/matches.json"
                     "?lang=en_GB&market=FI")
    tapahtumat = (lista or {}).get("events")
    if not isinstance(tapahtumat, list):     # haku epäonnistui tai vastaus on vajaa
        return {}
    tulos = {}
    for ottelu in ottelut:
        if not ottelu["pelaajat"]:           # ei kokoonpanoa eikä ennakkoennusteita
            continue
        alkaa = datetime.fromisoformat(ottelu["alkaa"].replace("Z", "+00:00"))
        pari = None
        for k in tapahtumat:
            tapahtuma = k["event"]
            kambi_alkaa = datetime.fromisoformat(tapahtuma["start"].replace("Z", "+00:00"))
            if samat(ottelu["koti"], tapahtuma.get("homeName")) \
                    and samat(ottelu["vieras"], tapahtuma.get("awayName")) \
                    and abs((kambi_alkaa - alkaa).total_seconds()) < 3 * 3600:
                pari = tapahtuma["id"]
        if pari is None:                     # Kambi ei tarjoa ottelua (enää)
            tulos[ottelu["avain"]] = {}
            continue
        data = hae_json(KAMBI_OSOITE + "betoffer/event/" + str(pari) + ".json?lang=en_GB&market=FI")
        time.sleep(TAUKO)
        tarjoukset = (data or {}).get("betOffers")
        if not isinstance(tarjoukset, list):
            continue
        kertoimet = lue_pelaajakertoimet(tarjoukset)
        omat_nimet = {vertailunimi(p["nimi"]) for p in ottelu["pelaajat"]}
        pelaajat = {}
        for p in ottelu["pelaajat"]:
            k = pelaajan_kertoimet(kertoimet, p["nimi"], omat_nimet)
            if k:
                pelaajat[str(p["id"])] = k
        tulos[ottelu["avain"]] = pelaajat
    return tulos


def lue_varjo():
    if os.path.exists(VARJO):
        with open(VARJO, "r", encoding="utf-8") as tiedosto:
            return json.load(tiedosto)
    return {}


def tallenna_varjo(varjo):
    # Yksi peli per rivi, kuten liiga_pelaajat.json
    rivit = [json.dumps(avain) + ": " + json.dumps(varjo[avain], ensure_ascii=False)
             for avain in sorted(varjo)]
    with open(VARJO, "w", encoding="utf-8") as tiedosto:
        tiedosto.write("{\n" + ",\n".join(rivit) + "\n}\n")


def kertoimet_varjoon(uudet, vanha, haettu, nyt):
    # -> {"kertoimet", "kertoimet_haettu"} varjon uuteen versioon.
    # uudet = {}: haku onnistui, mutta vetoja ei tarjota. Vanha hinta ei kelpaa, ja hakuaika kertoo, milloin
    # markkinan todettiin olevan kiinni. uudet = None: haku epäonnistui. Silloin edellisen version
    # kertoimet ja niiden alkuperäinen hakuaika kelpaavat, kunnes ne ovat yli KERROIN_IKA_H vanhoja (tai
    # hakuaikaa ei tiedetä). Sen jälkeen hintaa ei ehkä enää tarjota: uusi versio jää ilman kertoimia.
    # Tulevaisuuteen päivätyn kertoimen ikää ei tiedetä: se hylätään kuten vanhentunut, myös uusi.
    def tuore(hakuaika):
        return timedelta(0) <= nyt - hakuaika <= timedelta(hours=KERROIN_IKA_H)

    if uudet is not None and tuore(haettu):
        return {"kertoimet": uudet, "kertoimet_haettu": haettu.isoformat(timespec="seconds")}
    aika = vanha.get("kertoimet_haettu")
    if aika and tuore(datetime.fromisoformat(aika)):
        return {"kertoimet": vanha.get("kertoimet") or {}, "kertoimet_haettu": aika}
    return {"kertoimet": {}, "kertoimet_haettu": None}


def varjon_versiot(peli):
    # Pelin kaikki kirjatut versiot vanhimmasta uusimpaan (rivi itse ja sen "versiot"-lista)
    def aika(versio):
        return datetime.fromisoformat(versio["kirjattu"]).timestamp() if versio.get("kirjattu") else 0
    return sorted([peli] + peli.get("versiot", []), key=aika)


def sinetti(versio):
    # Tiiviste kaikesta, mitä ennen peliä kirjattiin. Jos kirjattua versiota muutetaan myöhemmin, tiiviste ei
    # enää täsmää, ja mallien_seuranta.py jättää pelin pois tuloksista. Pelin jälkeen tulevat kentät eivät kuulu siihen.
    sisalto = {k: v for k, v in versio.items() if k not in ("tulokset", "tuloshistoria", "versiot", "sinetti")}
    return hashlib.sha256(json.dumps(sisalto, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def lisaa_versio(varjo, avain, uusi):
    # Jokainen ajo ennen peliä on oma versionsa, eikä kirjattua versiota muuteta tai poisteta. Pelin rivillä on
    # seurattava versio: ensimmäinen, jossa on kertoimet (sitä ennen ensimmäinen). Sivu ja vertailut lukevat
    # vain sen, joten myöhempi ajo ei muuta seurattavaa ennustetta, kerrointa eikä vihjepäätöstä. Muut
    # versiot ovat kentässä "versiot". Sama sisältö tallennetaan vain kerran.
    def sisalto(versio):
        return {k: v for k, v in versio.items() if k not in ("kirjattu", "tulokset", "versiot", "sinetti")}

    uusi = dict(uusi, sinetti=sinetti(uusi))
    vanha = varjo.get(avain)
    if not vanha:
        varjo[avain] = dict(uusi, tulokset=None)
    elif sisalto(varjon_versiot(vanha)[-1]) == sisalto(uusi):
        return
    elif uusi["kertoimet"] and not vanha.get("kertoimet"):
        aiempi = {k: v for k, v in vanha.items() if k not in ("tulokset", "versiot")}
        varjo[avain] = dict(uusi, tulokset=None, versiot=vanha.get("versiot", []) + [aiempi])
    else:
        vanha.setdefault("versiot", []).append(uusi)


def vihjepaatokset(pelaajat, kertoimet, markkina_tn, muut_raja=None, ei_vihjeita=()):
    # Mitkä vedot ovat vihjeitä Kambin kertoimella nyt voimassa olevilla säännöillä:
    # {"pelaaja_id": {vetotyyppi: ["varma" tai "iso", malli selvästi markkinaa korkeammalla]}}.
    # Lasketaan varjoon tallennettavista (pyöristetyistä) luvuista, jotta päätös on toistettavissa.
    # muut_raja = "varma"-raja vetotyypeille, joita VARMA_RAJA ei tunne (None: niistä ei tehdä vihjeitä).
    # Pelaaja, jolla on voimassa oleva poissaolomerkintä (NHL), ei ole vihje: sama sääntö kuin onPoissaolo (pelaajat.js).
    tulos = {}
    for p in pelaajat:
        if p.get("poissaolo") and not p["poissaolo"].get("ristiriita"):
            continue
        pid = str(p["id"])
        for avain, (kerroin, reilu) in kertoimet.get(pid, {}).items():
            raja = VARMA_RAJA.get(avain, muut_raja)
            if raja is None or avain in ei_vihjeita or avain not in p["tn"]:
                continue
            malli = round(p["tn"][avain], 4)
            tn = markkina_tn.get(pid, {}).get(avain, malli)
            varma = tn >= raja
            if not varma and tn < ISO_MIN_TN:
                continue
            if tn * kerroin < 1 + (VARMA_MIN_VALUE if varma else ISO_MIN_VALUE):
                continue
            ristiriita = reilu is not None and malli - reilu > VIHJE_RISTIRIITA
            tulos.setdefault(pid, {})[avain] = ["varma" if varma else "iso", ristiriita]
    return tulos


def paivita_varjo(ennusteet, kambi, nyt=None, haettu=None):
    # Varjokirjanpito: kaikkien kokoonpanon pelaajien ennusteet ennen peliä ja
    # Unibetin kertoimet, jokainen ajo omana versionaan (lisaa_versio). tarkista_tulokset.py täyttää
    # tulokset pelin jälkeen.
    # Pelin alettua mitään ei enää kirjata eikä muuteta: jälkikäteen tehty rivi ei ole ennuste,
    # vaikka se laskettaisiin vanhasta datasta. Myöhästynyt ajo jättää pelin pois varjosta.
    # haettu = milloin kambi-kertoimet haettiin (oletus nyt)
    nyt = nyt or datetime.now().astimezone()
    varjo = lue_varjo()
    lisatty = 0
    for ottelu in ennusteet["ottelut"]:
        # Ennakkoennusteet (oletettu kokoonpano) eivät koskaan korvaa oikean kokoonpanon ennusteita
        if not ottelu["kokoonpano"] or ottelu.get("ennakko") or ottelu.get("paattynyt"):
            continue
        vanha = varjo.get(ottelu["avain"]) or {}
        if vanha.get("tulokset") is not None:
            continue
        if nyt >= datetime.fromisoformat(ottelu["alkaa"].replace("Z", "+00:00")):
            if not vanha:
                print("VAROITUS: peli alkoi ennen ajoa, ei varjokirjanpitoon:", ottelu["avain"])
            continue
        kerrointiedot = kertoimet_varjoon(kambi.get(ottelu["avain"]), varjon_versiot(vanha)[-1], haettu or nyt, nyt)
        kertoimet_nyt = kerrointiedot["kertoimet"]
        # Markkinaan sidottu todennäköisyys niille vedoille, joille Kambilla on reilu tn
        markkina_tn = {
            str(p["id"]): {t: round(sido_markkinaan(p["tn"][t], k[1]), 4)
                           for t, k in kertoimet_nyt.get(str(p["id"]), {}).items()
                           if k[1] is not None and t in p["tn"]}
            for p in ottelu["pelaajat"] if kertoimet_nyt.get(str(p["id"]))}
        lisaa_versio(varjo, ottelu["avain"], {
            "pvm": ottelu["alkaa"][:10], "ottelu": ottelu["koti"] + " - " + ottelu["vieras"],
            "versio": VERSIO, "kirjattu": nyt.isoformat(timespec="seconds"),
            # Millä liigatason kertoimella ennusteet laskettiin (maalit, syötöt)
            "liigakerroin": ennusteet.get("malli", {}).get("liigakerroin"),
            "sarakkeet": VARJO_SARAKKEET,
            "ennusteet": [[p["id"]] + [round(p["tn"][t], 4) for t in VARJO_SARAKKEET]
                          for p in ottelu["pelaajat"]],
            "verrokki": {"versio": HAASTAJA, "ennusteet": [
                [p["id"]] + [round(p["tn_verrokki"][t], 4) for t in VARJO_SARAKKEET]
                for p in ottelu["pelaajat"] if p.get("tn_verrokki")]},
            **kerrointiedot,
            "markkina_tn": markkina_tn,
            "vihjeet": vihjepaatokset(ottelu["pelaajat"], kertoimet_nyt, markkina_tn),
        })
        lisatty += 1
    tallenna_varjo(varjo)
    print("Varjokirjanpitoon tallennettu", lisatty, "pelin ennusteet")


def tulosta_ennakko(ennusteet, kambi):
    # Ennakko-otteluiden tarkistus: oletetun kokoonpanon koko, esimerkkipelaajat ja Kambi-yhdistys
    for ottelu in ennusteet["ottelut"]:
        if not ottelu.get("ennakko"):
            continue
        print()
        print(f"ENNAKKO {ottelu['alkaa'][:16]} {ottelu['koti']} - {ottelu['vieras']}:"
              f" oletettu kokoonpano {len(ottelu['pelaajat'])} pelaajaa,"
              f" maalivahdit {ottelu['oletetut_vahdit'][0]} / {ottelu['oletetut_vahdit'][1]},"
              f" pohjana pelit {ottelu['oletettu_pohja'][0][:10]} / {ottelu['oletettu_pohja'][1][:10]}")
        kertoimet = kambi.get(ottelu["avain"], {})
        for p in ottelu["pelaajat"][:3]:
            k = kertoimet.get(str(p["id"]), {}).get("pisteet_1")
            markkina = sido_markkinaan(p["tn"]["pisteet_1"], k[1] if k else None)
            aika = p["tausta"]["toi5"]
            print(f"  {p['nimi']:25} {p['tausta']['rooli_ed']:4} peliaika "
                  f"{(str(aika // 60) + ':' + str(aika % 60).zfill(2)) if aika else '–':>6}"
                  f"  1+ piste markkina_tn {markkina:.1%} (malli {p['tn']['pisteet_1']:.1%}"
                  f"{', Kambi reilu ' + format(k[1], '.1%') if k and k[1] else ', ei Kambin reilua'})"
                  f"{'' if p['luottamus']['sama_ketju_3'] else '  ⚠ ketju vaihtunut'}")
        print(f"  Kambin kertoimiin yhdistetty {len(kertoimet)} / {len(ottelu['pelaajat'])} pelaajaa")


# ===== WALK-FORWARD-TESTI =====
TESTI_MUODOT = [5, 10, 15]      # kokeiltavat muotoikkunat (pelejä)
VETOTYYPIT = ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2"]


def ottelukertoimet_testiin(pelit):
    # Joukkueiden ottelukertoimet jokaiselle testipelille: Poisson-malli sovitetaan
    # jokaiselle pelipäivälle vain aiemmilla peleillä (kuten poisson_malli.py:n testissä).
    import poisson_malli as pm
    asetukset = pm.SARJA_ASETUKSET["Liiga"]
    joukkuepelit = pm.hae_pelit("Liiga")
    pm.aseta_xg(joukkuepelit, asetukset["xg_paino"])
    joukkuepelit.sort(key=lambda q: q["paiva"])
    tunnetut = {q["id_avain"]: q for q in joukkuepelit}

    tulos = {}
    mallin_paiva = None
    for p in pelit:
        if p["paiva"].isoformat() < ARVIOINTI_ALKAA or p["avain"] not in tunnetut:
            continue
        q = tunnetut[p["avain"]]
        if p["paiva"] != mallin_paiva:
            aiemmat = [a for a in joukkuepelit if a["paiva"].date() < p["paiva"]]
            malli = pm.sovita(aiemmat, q["paiva"], kausikerroin=asetukset["kausikerroin"])
            summat = pm.maalivahtien_summat(aiemmat)
            malli["mv_paino"] = asetukset["mv_paino"]
            malli["mv_tasot"] = {str(mv): pm.mv_taso(summat[mv], asetukset["mv_kutistus"]) for mv in summat}
            malli["vasymys"] = asetukset["vasymys"]
            mallin_paiva = p["paiva"]
        tulos[p["avain"]] = {
            True: ottelukerroin(malli, q["koti"], q["vieras"], True, q["vieras_mv"],
                                q["koti_eilen"], q["vieras_eilen"]),
            False: ottelukerroin(malli, q["vieras"], q["koti"], False, q["koti_mv"],
                                 q["vieras_eilen"], q["koti_eilen"]),
        }
    return tulos


def keraa_ennusteet(pelit, kertoimet, puoliintuminen=PUOLIINTUMINEN, kausikerroin=KAUSIKERROIN):
    # HIDAS: jokaiselle testipelin pelaajalle tallennetaan summat vain aiemmista peleistä.
    # Pisteytys eri asetuksilla on sen jälkeen nopea.
    ennusteet = []
    historia = {}
    paiva_nyt = None
    tahdit = paikkatahdit = None
    for i, p in enumerate(pelit):
        if p["paiva"] != paiva_nyt:
            # Uusi pelipäivä: päivän pelit lisätään historiaan vasta kun päivä vaihtuu
            if paiva_nyt is not None:
                for q in pelit[:i]:
                    if q["paiva"] == paiva_nyt:
                        for r in q["rivit"]:
                            historia.setdefault(r["id"], []).append(
                                (q["paiva"], q["kausi"], r["rooli"], r["m"], r["s"]))
            paiva_nyt = p["paiva"]
            if p["paiva"].isoformat() >= ARVIOINTI_ALKAA:
                tahdit = roolien_tahdit(pelit[:i], p["paiva"], puoliintuminen, kausikerroin)
                # Pelkkä pelipaikka (vertailukohta)
                paikkatahdit = roolien_tahdit(pelit[:i], p["paiva"], puoliintuminen, kausikerroin, "paikka")
                liiga = liigakerroin(pelit[:i], p["paiva"], puoliintuminen, kausikerroin)

        if p["paiva"].isoformat() < ARVIOINTI_ALKAA or p["avain"] not in kertoimet:
            continue

        for r in p["rivit"]:
            h = historia.get(r["id"], [])
            em, es = tahdit.get(r["rooli"], (0.05, 0.1))
            muodot = {}
            for n in TESTI_MUODOT:
                koko, muoto = pelaajan_summat(h, p["paiva"], tahdit, n, puoliintuminen, kausikerroin)
                muodot[n] = muoto
            kauden = [x for x in h if x[1] == p["kausi"]]
            aiempi, _ = pelaajan_summat([x for x in h if x[1] < p["kausi"]], p["paiva"], tahdit, 0,
                                        puoliintuminen, kausikerroin)
            ennusteet.append({
                "aiempi": aiempi,
                "koko": koko, "muodot": muodot, "em": em, "es": es,
                "paikka": paikkatahdit[r["paikka"]],
                "kerroin": kertoimet[p["avain"]][r["koti"]],
                "kausi": (len(kauden), sum(x[3] for x in kauden), sum(x[4] for x in kauden)),
                "m": r["m"], "s": r["s"], "rooli": r["rooli"], "liiga": liiga,
                # Tilannetekijöiden tarkistusta varten (koti/vieras, lepo, peräkkäiset pelit)
                "avain": p["avain"], "paiva": p["paiva"], "joukkue": r["joukkue"], "koti": r["koti"],
            })
    return ennusteet


def lambdat(e, tapa, asetukset):
    # Palauttaa (maalien λ, syöttöjen λ) valitulla tavalla
    if tapa == "paikka":
        return e["paikka"]
    if tapa == "kausi":
        n, m, s = e["kausi"]
        if n == 0:
            return e["paikka"]
        return m / n, s / n
    if tapa == "rooli":
        return e["em"], e["es"]
    a = asetukset
    taso_m, taso_s = tasot(e["koko"], e["muodot"][a["muoto_pelit"]], a["kutistus_m"], a["kutistus_s"],
                           a["muoto_paino"], MUOTO_KUTISTUS)
    kerroin = e["kerroin"] ** a["ottelukerroin"]
    kotietu = a.get("kotietu", KOTIETU)
    kerroin *= kotietu if e.get("koti") else 1 / kotietu
    # Liigatason kerroin (asetus "liigataso": False = vertailu ilman kerrointa)
    lm, ls = e["liiga"] if a.get("liigataso", True) else (1.0, 1.0)
    return taso_m * e["em"] * kerroin * lm, taso_s * e["es"] * kerroin * ls


def pisteyta(ennusteet, tapa="malli", asetukset=None, kalibraatio=False):
    # NOPEA: Brier ja log loss vedoille 1+ maali, 1+ syöttö, 1+ piste, 2+ pistettä
    tulos = {v: [0.0, 0.0] for v in VETOTYYPIT}
    lokerot = {v: {} for v in VETOTYYPIT}
    for e in ennusteet:
        lam_m, lam_s = lambdat(e, tapa, asetukset)
        tn = todennakoisyydet(lam_m, lam_s)
        toteutui = {"maalit_1": e["m"] >= 1, "syotot_1": e["s"] >= 1,
                    "pisteet_1": e["m"] + e["s"] >= 1, "pisteet_2": e["m"] + e["s"] >= 2}
        for v in VETOTYYPIT:
            x = min(max(tn[v], 0.001), 0.999)     # log(0) ei onnistu
            y = 1 if toteutui[v] else 0
            tulos[v][0] += (x - y) ** 2
            tulos[v][1] += -math.log(x if y else 1 - x)
            if kalibraatio:
                lokero = min(int(tn[v] * 10), 9)
                l = lokerot[v].setdefault(lokero, [0, 0.0, 0])
                l[0] += 1
                l[1] += tn[v]
                l[2] += y
    n = len(ennusteet)
    pisteet = {v: (tulos[v][0] / n, tulos[v][1] / n) for v in VETOTYYPIT}
    return (pisteet, lokerot) if kalibraatio else pisteet


def testaa(pelit, nimet):
    print()
    print("===== WALK-FORWARD-TESTI: pelaajamalli =====")
    alku = time.time()
    kertoimet = ottelukertoimet_testiin(pelit)
    print(f"Ottelukertoimet {len(kertoimet)} peliin ({time.time() - alku:.0f} s)")

    def rivi(nimi, p):
        osat = "  ".join(f"{p[v][0]:.4f} {p[v][1]:.4f}" for v in VETOTYYPIT)
        print(f"{nimi:44} {osat}")

    otsikko = "  ".join(f"{v:>13}" for v in VETOTYYPIT)
    oletus = {"muoto_pelit": MUOTO_PELIT, "kutistus_m": KUTISTUS_MAALIT, "kutistus_s": KUTISTUS_SYOTOT,
              "muoto_paino": MUOTO_PAINO, "ottelukerroin": OTTELUKERROIN_PAINO}

    paras = None
    for puoliintuminen, kausikerroin in [(120, 0.7), (240, 0.7), (480, 0.7), (240, 0.5), (240, 1.0)]:
        alku = time.time()
        enn = keraa_ennusteet(pelit, kertoimet, puoliintuminen, kausikerroin)
        print()
        print(f"--- Puoliintuminen {puoliintuminen} pv, kausikerroin {kausikerroin}:"
              f" {len(enn)} pelaajaennustetta ({time.time() - alku:.0f} s)")
        print(f"{'(Brier, log loss)':44} {otsikko}")
        if paras is None:
            rivi("Vertailu: pelipaikan keskitaso", pisteyta(enn, "paikka"))
            rivi("Vertailu: kauden tahti ilman kutistusta", pisteyta(enn, "kausi"))
            rivi("Vertailu: roolin (paikka + ketju) keskitaso", pisteyta(enn, "rooli"))

        # Ruudukko: kutistus, muodon ikkuna ja paino, ottelukertoimen paino
        tulokset = []
        for kutistus in [2, 3, 5, 8, 12]:
            for muoto_pelit in TESTI_MUODOT:
                for muoto_paino in [0, 0.1, 0.2, 0.3, 0.5]:
                    for ok in [0, 0.5, 1.0]:
                        a = {"muoto_pelit": muoto_pelit, "kutistus_m": kutistus, "kutistus_s": kutistus,
                             "muoto_paino": muoto_paino, "ottelukerroin": ok}
                        p = pisteyta(enn, "malli", a)
                        # Valintamittari: log lossien summa kolmelle päävedolle
                        mittari = p["maalit_1"][1] + p["syotot_1"][1] + p["pisteet_1"][1]
                        tulokset.append((mittari, a, p))
        tulokset.sort(key=lambda t: t[0])
        for mittari, a, p in tulokset[:5]:
            rivi(f"K {a['kutistus_m']}, muoto {a['muoto_pelit']} p × {a['muoto_paino']}, ok {a['ottelukerroin']}", p)
        # Muodon vaikutus parhailla muilla asetuksilla
        print("Muodon paino (muut parhaat):")
        a0 = tulokset[0][1]
        for muoto_paino in [0, 0.1, 0.2, 0.3, 0.5]:
            a = dict(a0, muoto_paino=muoto_paino)
            rivi(f"  muoto {a['muoto_pelit']} p × {muoto_paino}", pisteyta(enn, "malli", a))
        # Kutistus erikseen maaleille ja syötöille
        for km in [2, 3, 5, 8, 12, 20]:
            for ks in [2, 3, 5, 8, 12, 20]:
                a = dict(a0, kutistus_m=km, kutistus_s=ks)
                p = pisteyta(enn, "malli", a)
                mittari = p["maalit_1"][1] + p["syotot_1"][1] + p["pisteet_1"][1]
                tulokset.append((mittari, a, p))
        tulokset.sort(key=lambda t: t[0])
        rivi(f"Paras: K {tulokset[0][1]['kutistus_m']}/{tulokset[0][1]['kutistus_s']}, "
             f"muoto {tulokset[0][1]['muoto_pelit']} × {tulokset[0][1]['muoto_paino']}, "
             f"ok {tulokset[0][1]['ottelukerroin']}", tulokset[0][2])
        if paras is None or tulokset[0][0] < paras[0]:
            paras = (tulokset[0][0], tulokset[0][1], puoliintuminen, kausikerroin, enn)

    _, a, puoliintuminen, kausikerroin, enn = paras
    print()
    print(f"PARAS: puoliintuminen {puoliintuminen}, kausikerroin {kausikerroin}, {a}")
    print(f"Nykyiset asetukset: {oletus}")

    # Liigatason kerroin päälle ja pois samoilla ennusteilla
    print(f"{'(Brier, log loss)':44} {otsikko}")
    rivi("Ilman liigatason kerrointa", pisteyta(enn, "malli", dict(a, liigataso=False)))
    rivi("Liigatason kerroin", pisteyta(enn, "malli", a))

    # Kalibraatio: kun malli sanoo 40 %, toteutuuko noin 40 %?
    _, lokerot = pisteyta(enn, "malli", a, kalibraatio=True)
    print()
    print("Kalibraatio (paras malli):")
    for v in VETOTYYPIT:
        print(f"  {v}:   ennuste   n      malli   toteutui")
        for lokero in sorted(lokerot[v]):
            n, summa, osui = lokerot[v][lokero]
            print(f"           {lokero * 10:3}–{lokero * 10 + 10:3} % {n:6}   {summa / n:6.1%}   {osui / n:6.1%}")

    # Nousijat: jatkuuko tahti? Joukko valitaan kerran nykyisillä asetuksilla, ja
    # eri muodon painoja verrataan samoihin pelaajiin (muuten joukko muuttuisi painon mukana).
    nykyinen = dict(a, muoto_paino=MUOTO_PAINO)

    def on_nousija(e):
        lam_m, lam_s = lambdat(e, "malli", nykyinen)
        aiempi_m, aiempi_s = tasot(e["aiempi"], [0, 0, 0, 0], a["kutistus_m"], a["kutistus_s"], 0)
        aiempi_lam = (aiempi_m * e["em"] + aiempi_s * e["es"]) * e["kerroin"] ** a["ottelukerroin"]
        return (lam_m + lam_s) / aiempi_lam - 1 >= NOUSIJA_RAJA and e["kausi"][0] >= NOUSIJA_MIN_PELIT

    nousijat = [e for e in enn if on_nousija(e)]
    print()
    print(f"Nousijat ({len(nousijat)} ennustetta: odotus ≥ +{NOUSIJA_RAJA:.0%} tasosta ennen kautta,"
          f" kaudella ≥ {NOUSIJA_MIN_PELIT} peliä):")
    print("  muodon paino   1+ piste malli  toteutui  log loss")
    for muoto_paino in [0, 0.1, 0.2, 0.3, 0.5]:
        p, _ = pisteyta(nousijat, "malli", dict(a, muoto_paino=muoto_paino), kalibraatio=True)
        malli = sum(todennakoisyydet(*lambdat(e, "malli", dict(a, muoto_paino=muoto_paino)))["pisteet_1"]
                    for e in nousijat) / len(nousijat)
        osui = sum(1 for e in nousijat if e["m"] + e["s"] >= 1) / len(nousijat)
        print(f"  {muoto_paino:5}           {malli:6.1%}    {osui:6.1%}   {p['pisteet_1'][1]:.4f}")

    # Roolien keskitasot (tarkistus)
    tahdit = roolien_tahdit(pelit, pelit[-1]["paiva"])
    print()
    print("Roolien keskitasot nyt (maalit / syötöt per peli):")
    for r in sorted(tahdit):
        print(f"  {r:4} {tahdit[r][0]:.3f} {tahdit[r][1]:.3f}")

    # Yhtiöiden hintaero Kambiin kerroinkuvista (kun kuvia on tarpeeksi) ja kertoimien
    # muutos ennakosta pelipäivään
    import pelaajakertoimet
    pelaajakertoimet.kerroinkuvaraportti(pelit)
    pelaajakertoimet.ennakkoraportti()

# ===== PÄÄOHJELMA =====
if __name__ == "__main__":
    pelit, nimet = lue_pelit()
    print("Pelaajadataa:", len(pelit), "peliä")

    with open(POISSON, "r", encoding="utf-8") as tiedosto:
        pmalli = json.load(tiedosto)["Liiga"]
    # Repossa on lokakuun joukkuemalli: se jää käyttöön, jos poisson_malli.py ei saanut pelejä
    if malli_vanhentunut(pmalli):
        print("::warning::Liigan joukkuemalli on vanhentunut: edelliset pelaajaennusteet jäävät voimaan")
        raise SystemExit(1)

    ennusteet = tee_ennusteet(pelit, nimet, pmalli, datetime.now().date())
    if ennusteet is None:
        print("Haku epäonnistui: edelliset ennusteet jäävät voimaan")
        raise SystemExit(1)
    with open(ENNUSTEET, "w", encoding="utf-8") as tiedosto:
        # Tiivis muoto: tiedosto ladataan puhelimeen joka kerta
        json.dump(ennusteet, tiedosto, ensure_ascii=False, separators=(",", ":"))
    # Kertoimien haku ei saa kaataa ennusteita: virheessä varjoon jää ilman kertoimia
    haettu = datetime.now().astimezone()     # ennen hakua: kertoimet ovat vähintään näin tuoreita
    try:
        kambi = hae_kambi_kertoimet(ennusteet["ottelut"])
    except (requests.RequestException, KeyError, TypeError, ValueError) as virhe:
        print("VIRHE: Kambin kertoimet:", virhe)
        kambi = {}
    print("Unibetin kertoimet", sum(len(k) for k in kambi.values()), "pelaajalle")
    paivita_varjo(ennusteet, kambi, haettu=haettu)
    tulosta_ennakko(ennusteet, kambi)

    # Veikkauksen kertoimet ja kerroinkuva (Veikkaus + samalla hetkellä haettu Kambi), myös
    # ennakko-otteluista: niistä nähdään, miten kertoimet muuttuvat ennakosta pelipäivään.
    # Yhden yhtiön virhe ei saa kaataa ajoa.
    try:
        import pelaajakertoimet
        veikkaus_haettu = datetime.now().astimezone()
        veikkaus = pelaajakertoimet.hae_veikkaus_kertoimet(ennusteet["ottelut"])
        alut = {o["avain"]: o["alkaa"] for o in ennusteet["ottelut"]}
        pelaajakertoimet.lisaa_kerroinkuvat(pelaajakertoimet.KUVAT, "Veikkaus", veikkaus, kambi, alut=alut,
                                            haettu=veikkaus_haettu, kambi_haettu=haettu)
    except Exception as virhe:
        print("VIRHE: Veikkaus / kerroinkuvat:", repr(virhe))

    # Tuloste: illan todennäköisimmät pistemiehet ja nousijat (vain oikeat kokoonpanot)
    kaikki = [p for o in ennusteet["ottelut"] if o["kokoonpano"] for p in o["pelaajat"]]
    print()
    print("Pelipäivä:", ennusteet["pvm"])
    print("Todennäköisimmät 1+ piste:")
    for p in sorted(kaikki, key=lambda p: p["tn"]["pisteet_1"], reverse=True)[:10]:
        print(f"  {p['nimi']:25} {p['joukkue']:10} {p['tn']['pisteet_1']:.0%}"
              f"  (raja {1 / p['tn']['pisteet_1']:.2f})")
    print("Nousijat:")
    for p in sorted([p for p in kaikki if p["nousija"]], key=lambda p: p["nousija"]["nosto"], reverse=True):
        print(f"  {p['nimi']:25} {p['joukkue']:10} +{p['nousija']['nosto']:.0%}"
              f"  kausi {p['kausi']['maalit']}+{p['kausi']['syotot']} / {p['kausi']['ottelut']} o")

    if TESTAA:
        testaa(pelit, nimet)
