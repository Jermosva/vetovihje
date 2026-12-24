import json
import math
import sys
import time
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
from urllib.parse import urlencode

import pelaajauutiset
from hae_maalivahdit import TAUKO, lue
from pelaajamalli import (KAMBI_OSOITE, hae_json, hae_kambi_kertoimet, kausi_vuosi, kertoimet_varjoon,
                          lisaa_versio, ottelukerroin, paino, sido_markkinaan, vahintaan, varjon_versiot,
                          vertailunimi, vihjepaatokset)
from pelaajatulokset import (NHL_ETULIITE, PERUS_SARAKKEET, nhl_verkosta, tallenna_peleittain,
                             tulosta_vertailu)
from poisson_malli import NHL_NIMET, SARJA_ASETUKSET, malli_vanhentunut

# NHL-pelaajamalli: todennäköisyys, että pelaaja tekee vähintään k maalia, syöttöä, pistettä, ylivoimapistettä tai
# laukausta (jatkoaika mukaan, voittolaukaukset ei). Sama ajatus kuin pelaajamalli.py:ssä, mutta
# NHL:n rajapinta ei kerro ketjuja. Siksi roolin tilalla on peliaika:
#
# 1. Pelaajan tahti = tapahtumia per sekunti jäällä, erikseen ylivoimalla ja muussa pelissä, kutistettuna
#    pelipaikan (H/P) keskitasoon. Tuoreet pelit painavat enemmän (PUOLIINTUMINEN, KAUSIKERROIN).
# 2. Maalitahti = sekoitus maaleista ja laukauksista (laukaukset × pelipaikan maalit/laukaus).
#    NHL:n rajapinta ei anna pelaajan xG:tä, ja laukaukset ovat maaleja vakaampi mittari.
# 3. Odotettu peliaika ja ylivoima-aika 3 ja 20 viime pelistä.
# 4. Illan odotus = tahti × peliaika × ottelukerroin (vastustajan puolustus, koti/vieras, väsymys)
#    poisson.json:n NHL-mallista. Laukauksiin vaikuttaa vastustajan päästämä laukausmäärä.
# 5. Todennäköisyys Poisson-jakaumasta (laukauksissa leveämpi negatiivinen binomijakauma) ja 80 %:n väli tahdin
#    epävarmuudesta.
#
# Muuttujat on valittu kaudella 2025–26 ja tarkistettu kaudella 2026–27 (analyysi/nhl_testi.py, tulokset
# analyysi/README.md). Samassa testissä vire, lepo, joukkueen xG ja aloittava maalivahti eivät parantaneet mallia.
#
# Ei mallissa (rajapinnasta ei saa ennen peliä): loukkaantumiset, vahvistettu kokoonpano, ketjukaverit
# ja aloittava maalivahti. Kokoonpanoksi oletetaan joukkueen edellisen pelin pelaajat, jotka ovat yhä
# joukkueen pelaajistossa. Kaikki ennusteet ovat siis ennakkoennusteita. Poissaololista
# (pelaajauutiset.py) lisätään ennusteisiin varoituksena, mutta se ei muuta lukuja.

# ===== ASETUKSET =====
# Tavallinen ajo on POIS PÄÄLTÄ, kunnes rajapinnat on tarkistettu (--tarkista) ja käytöstä on päätetty,
# ks. docs/kayttoonotto.md. Poissaololistalla on oma valintansa (pelaajauutiset.py).
NHL_KAYTOSSA = False         # NHL:n tilastot, otteluohjelma ja ennusteet
KERTOIMET_KAYTOSSA = False   # NHL-kertoimet Kambista ja Veikkaukselta. Tallentuu ennusteisiin: koskee myös sivua

TILASTOT = "https://api.nhle.com/stats/rest/en/"
OTTELUT = "https://api-web.nhle.com/v1/"
PELAAJADATA = "nhl_pelaajat.json"
ENNUSTEET = "nhl_pelaajaennusteet.json"
VARJO = "nhl_pelaajavarjo.json"
VARJOARKISTO = "nhl_varjoarkisto_{}.json"    # ratkaistujen pelien vanhat versiot kuukausittain (nhl_paivitys.py)
POISSON = "poisson.json"
VERSIO = 3                   # 1 = koko peliaika yhtenä. 2 = ylivoima erikseen, laukaukset vastustajan mukaan.
                             # 3 = kuten 2, mutta laukauksille leveämpi jakauma (LAUKAUS_HAJONTA) ja uutena vetona
                             #     ylivoimapisteet. Muut todennäköisyydet eivät muuttuneet
VERROKKI = 1                 # vanha malli lasketaan ja tallennetaan rinnalla, jotta versioita voi verrata

DATA_ALKAA = "2024-10-01"    # kaudet 2024-25, 2025-26 ja 2026-27
UUSINTA_PAIVAT = 3           # viime päivät haetaan uudelleen: NHL korjaa tilastoja pelin jälkeen
JAKSO_PAIVAT = 7             # pelaajarivit haetaan viikko kerrallaan
SIVU = 100                   # riviä per haku
RIVIN_PITUUS = 12            # pelaajarivin kentät, ks. lisaa_pelit

# Version 2 asetukset, sovitettu kauteen 2025–26. Kutistus = tunteja jäällä, joilla pelaaja vedetään
# pelipaikkansa keskitasoon (tk = muu peli kuin ylivoima, yv = ylivoima)
ASETUKSET = {
    "kutistus_tk": {"m": 3.0, "s": 5.0, "l": 3.0},
    "kutistus_yv": {"m": 1.0, "s": 1.0, "l": 0.5},
    "laukaus_paino": 0.5,    # laukausten osuus maalitahdissa (0 = vain maalit)
    "peliaika": [3, 20],     # odotettu peliaika = näiden kahden keskiarvon keskiarvo
    "peliaika_kutistus": 0.5,    # pelipaikan keskiarvoa näin monta peliä
    "ottelukerroin": 0.5,
    # Tasokorjaukset (logaritmisia). yv_rooli: ylivoima-aika pelipaikan keskiarvoon verrattuna. Ylivoimalla
    # pelaavat ovat parempia kuin pelipaikan keskitaso, johon kutistus heidät vetää
    "taso": {"m": -0.012, "s": -0.019, "l": -0.0246},
    "yv_rooli": {"m": 0.110, "s": 0.091},
    "vastustajan_laukaukset": 1.077,
    # Ylivoimapisteet x = ylivoiman osuus maali- ja syöttöodotuksesta: korjaus a + b·ln(x / 0,2) + c·(x − 0,2).
    # Ilman sitä kärki on liian optimistinen (yli 40 %:n arvioista toteutui 33–37 %). analyysi/ylivoimapisteet.py
    "yvpisteet": [0.051, 0.473, -2.285],
}
YVPISTEET_MAX = 0.64         # korjauskäyrän huippu: suurempi odotus ei saa pienentää todennäköisyyttä
# Vastustajan päästämät laukaukset: puoliintuminen päivinä, kausikerroin ja kutistus peleinä
LAUKAUSTASO = (120, 0.5, 15)
# Laukausmäärä vaihtelee enemmän kuin Poisson-jakauma olettaa: 1+ oli liian todennäköinen ja 5+ tai enemmän liian
# harvinainen. Varianssi = odotus × (1 + odotus / hajonta). Valittu kaudella 2025–26 rajoista 1+…7+, tarkistettu
# kaudella 2026–27 (analyysi/laukausjakauma.py, tulokset analyysi/README.md).
LAUKAUS_HAJONTA = 20
# Version 1 asetukset. Lähtöarvot Liigan mallista
ASETUKSET_V1 = {
    "kutistus_m": 5.0,       # tunteja jäällä, joilla pelaaja vedetään pelipaikkansa keskitasoon
    "kutistus_s": 5.0,
    "kutistus_l": 3.0,
    "laukaus_paino": 0.3,    # laukausten osuus maalitahdissa (0 = vain maalit)
    "ottelukerroin": 0.75,
}
PUOLIINTUMINEN = 480         # päivää
KAUSIKERROIN = 0.7
PELIAIKA_PELIT = 5           # versio 1: odotettu peliaika = näin monen viime pelin keskiarvo
# Liigassa mitattu paino (pelaajamalli.py). NHL:n pelaajamarkkina on vähintään yhtä tarkka, joten
# mallin osuutta ei kasvateta ennen omaa näyttöä (ks. vertailu varjokirjanpidosta).
MARKKINA_PAINO = 0.9
# Samat vihjesäännöt kuin sivulla (pelaajat.js): raja vetotyypeille, joita Liigalla ei ole, ja vedot ilman vihjettä
MUUT_VARMA_RAJA = 0.35
EI_VIHJEITA = ("laukaukset_1",)
ENNAKKO_TUNNIT = 36          # ennusteet otteluille, jotka alkavat tämän ajan sisällä
PELIAIKA_MUUTOS = 0.15       # 3 viime pelin peliaika poikkeaa 10 pelin tasosta: rooli on muuttunut

KAMBI_POLKU = "ice_hockey/nhl/all/all"
VEIKKAUS_NHL = 944           # drilldownTagIds, ks. pelaajakertoimet.py

# Laskettavat vedot: tyyppi -> rajat
RAJAT = {"maalit": [1, 2, 3], "syotot": [1, 2, 3], "pisteet": [1, 2, 3], "laukaukset": [1, 2, 3, 4, 5, 6, 7],
         "yvpisteet": [1, 2]}
# Varjokirjanpitoon kaikki lasketut vedot. Neljä ensimmäistä samassa järjestyksessä kuin Liigalla
# (sivu lukee ne paikan mukaan)
VARJO_SARAKKEET = PERUS_SARAKKEET + [t + "_" + str(k) for t, rajat in RAJAT.items() for k in rajat
                                     if t + "_" + str(k) not in PERUS_SARAKKEET]

# Walk-forward-testi: asetukset valitaan säätökaudella, ja tulos luetaan varmistuskaudelta,
# jota valinnassa ei ole käytetty
SAATO_ALKAA = date(2025, 9, 1)
VARMISTUS_ALKAA = date(2026, 9, 1)
TESTIVEDOT = [t + "_" + str(k) for t, rajat in RAJAT.items() for k in rajat]


# ===== DATA =====
def nhl_paiva(nyt):
    # NHL:n pelipäivä: vaihtuu klo 10 UTC, jolloin länsirannikonkin pelit ovat ohi
    return (nyt.astimezone(timezone.utc) - timedelta(hours=10)).date()


def hae(osoite):
    # None = haku epäonnistui (myös kelvoton JSON)
    try:
        return hae_json(osoite)
    except ValueError as virhe:
        print("VIRHE:", osoite, virhe)
        return None


def tilastosivu(alku, loppu, alkuindeksi, raportti="summary"):
    ehto = f'gameDate<="{loppu} 23:59:59" and gameDate>="{alku}" and gameTypeId=2'
    jarjestys = '[{"property":"gameId","direction":"ASC"},{"property":"playerId","direction":"ASC"}]'
    return hae(TILASTOT + "skater/" + raportti + "?" + urlencode(
        {"isAggregate": "false", "isGame": "true", "sort": jarjestys, "start": alkuindeksi,
         "limit": SIVU, "factCayenneExp": "gamesPlayed>=1", "cayenneExp": ehto}))


def hae_rivit(alku, loppu, raportti="summary"):
    # Pelaajien pelikohtaiset tilastot aikaväliltä. None = haku jäi vajaaksi: mitään ei tallenneta
    rivit = []
    while True:
        data = tilastosivu(alku, loppu, len(rivit), raportti)
        if data is None or "total" not in data:
            return None
        sivu = data.get("data") or []
        rivit.extend(sivu)
        if len(rivit) >= data["total"]:
            break
        if not sivu:
            print("VIRHE: NHL-rivejä puuttuu", alku, "-", loppu)
            return None
        time.sleep(TAUKO)
    if len({(r["gameId"], r["playerId"]) for r in rivit}) != len(rivit):
        print("VIRHE: NHL-rivejä kahteen kertaan", alku, "-", loppu)
        return None
    return rivit


def hae_jakso(alku, loppu):
    # Perustilastot ja ylivoima samalle riville. Ylivoima on omassa raportissaan (skater/powerplay), jossa on
    # samat pelaajat. None = kumpi tahansa jäi vajaaksi
    rivit = hae_rivit(alku, loppu)
    if not rivit:
        return rivit
    time.sleep(TAUKO)
    ylivoima = hae_rivit(alku, loppu, "powerplay")
    if ylivoima is None:
        return None
    ylivoima = {(r["gameId"], r["playerId"]): r for r in ylivoima}
    if any((r["gameId"], r["playerId"]) not in ylivoima for r in rivit):
        print("VIRHE: NHL:n ylivoimatietoja puuttuu", alku, "-", loppu)
        return None
    return [dict(ylivoima[(r["gameId"], r["playerId"])], **r) for r in rivit]


def lisaa_pelit(data, rivit):
    # Rajapinnan rivit -> {"nimet": {id: nimi}, "pelit": {pelin id: {...}}}. Pelaajarivi:
    # [id, puoli, pelipaikka, maalit, syötöt, laukaukset, peliaika sekunteina, yv-pisteet,
    #  yv-aika sekunteina, yv-maalit, yv-syötöt, yv-laukaukset]
    uudet = {}
    for r in rivit:
        peliaika = round(r.get("timeOnIcePerGame") or 0)
        if peliaika == 0:
            continue                         # ei pelannut
        koti = r["homeRoad"] == "H"
        oma, vastustaja = r["teamAbbrev"], r["opponentTeamAbbrev"]
        peli = uudet.setdefault(str(r["gameId"]), {
            "pvm": r["gameDate"][:10], "koti": oma if koti else vastustaja,
            "vieras": vastustaja if koti else oma, "pelaajat": []})
        peli["pelaajat"].append([r["playerId"], "K" if koti else "V",
                                 "P" if r["positionCode"] == "D" else "H",
                                 r["goals"], r["assists"], r["shots"], peliaika, r["ppPoints"],
                                 round(r["ppTimeOnIce"] or 0), r["ppGoals"], r["ppAssists"], r["ppShots"]])
        data["nimet"][str(r["playerId"])] = r["skaterFullName"]
    for avain, peli in uudet.items():
        if {rivi[1] for rivi in peli["pelaajat"]} != {"K", "V"}:
            print("VAROITUS: NHL-pelistä puuttuu joukkue, ohitetaan:", avain)
            continue
        data["pelit"][avain] = peli


def tallenna_data(data):
    # Yksi peli per rivi, kuten liiga_pelaajat.json
    rivit = [json.dumps(avain) + ": " + json.dumps(data["pelit"][avain], separators=(",", ":"))
             for avain in sorted(data["pelit"])]
    with open(PELAAJADATA, "w", encoding="utf-8") as tiedosto:
        tiedosto.write('{"nimet": ' + json.dumps(data["nimet"], ensure_ascii=False, sort_keys=True)
                       + ',\n"pelit": {\n' + ",\n".join(rivit) + "\n}}\n")


def paivita_data(nyt):
    # Hakee puuttuvat pelit vanhimmasta uusimpaan. -> (data, onnistuiko kaikki). Virhe katkaisee
    # haun, jotta väliin ei jää aukkoa: seuraava ajo jatkaa viimeisestä onnistuneesta jaksosta.
    data = lue(PELAAJADATA, {"nimet": {}, "pelit": {}})
    viimeisin = max((p["pvm"] for p in data["pelit"].values()), default=None)
    alku = date.fromisoformat(DATA_ALKAA)
    if viimeisin:
        alku = date.fromisoformat(viimeisin) - timedelta(days=UUSINTA_PAIVAT)
        # Version 1 riveissä ei ole ylivoimaa: ne haetaan uudelleen
        vajaat = [p["pvm"] for p in data["pelit"].values() if any(len(r) < RIVIN_PITUUS for r in p["pelaajat"])]
        if vajaat:
            alku = min(alku, date.fromisoformat(min(vajaat)))
    viimeinen = nhl_paiva(nyt) - timedelta(days=1)      # vain varmasti päättyneet pelipäivät
    onnistui = True
    while alku <= viimeinen:
        loppu = min(alku + timedelta(days=JAKSO_PAIVAT - 1), viimeinen)
        print(f"NHL-tilastot {alku} – {loppu} (tavoite {viimeinen})", flush=True)
        rivit = hae_jakso(alku, loppu)
        if rivit is None:
            onnistui = False
            break
        lisaa_pelit(data, rivit)
        alku = loppu + timedelta(days=1)
        time.sleep(TAUKO)
    if data["pelit"]:
        tallenna_data(data)
    return data, onnistui


def lue_pelit(data):
    # Pelit aikajärjestyksessä. summat = pelin pelipaikkakohtaiset summat keskitasoa varten:
    # {"H": [pelaajia, peliaika, maalit, syötöt, laukaukset, yv-aika, yv-maalit, yv-syötöt, yv-laukaukset],
    #  "P": [...]}
    pelit = []
    for avain, peli in data["pelit"].items():
        paiva = date.fromisoformat(peli["pvm"])
        rivit = []
        summat = {}
        for pelaaja_id, puoli, paikka, m, s, l, toi, _, *yv in peli["pelaajat"]:
            rivit.append({"id": pelaaja_id, "koti": puoli == "K", "pp": paikka,
                          "m": m, "s": s, "l": l, "toi": toi, "yv": yv,
                          "joukkue": peli["koti"] if puoli == "K" else peli["vieras"]})
            summa = summat.setdefault(paikka, [0] * 9)
            for i, x in enumerate([1, toi, m, s, l] + yv):
                summa[i] += x
        pelit.append({"avain": avain, "paiva": paiva, "kausi": kausi_vuosi(paiva),
                      "koti": peli["koti"], "vieras": peli["vieras"], "rivit": rivit, "summat": summat,
                      "laukaukset": {j: sum(r["l"] for r in rivit if r["joukkue"] == j)
                                     for j in (peli["koti"], peli["vieras"])}})
    pelit.sort(key=lambda p: (p["paiva"], p["avain"]))
    return pelit


# ===== MALLI =====
def perustahdit(pelit, hetki):
    # Pelipaikan keskitaso ennen hetkeä: peliaika per peli ja tapahtumat per sekunti
    summat = {}
    for p in pelit:
        if p["paiva"] >= hetki:
            continue
        w = paino(p["paiva"], p["kausi"], hetki, kausi_vuosi(hetki), PUOLIINTUMINEN, KAUSIKERROIN)
        for paikka, summa in p["summat"].items():
            s = summat.setdefault(paikka, [0.0] * 9)
            for i in range(9):
                s[i] += w * summa[i]
    tulos = {}
    for paikka, (n, toi, m, s, l, yv, yv_m, yv_s, yv_l) in summat.items():
        muu = max(toi - yv, 1)
        tulos[paikka] = {"toi": toi / n, "m": m / toi, "s": s / toi, "l": l / toi, "yv_toi": yv / n,
                         "tk": {"m": (m - yv_m) / muu, "s": (s - yv_s) / muu, "l": (l - yv_l) / muu},
                         "yv": {"m": yv_m / max(yv, 1), "s": yv_s / max(yv, 1), "l": yv_l / max(yv, 1)}}
    return tulos


def historiarivi(peli, r):
    # (päivä, kausi, maalit, syötöt, laukaukset, peliaika, yv-aika, yv-maalit, yv-syötöt, yv-laukaukset)
    return (peli["paiva"], peli["kausi"], r["m"], r["s"], r["l"], r["toi"], *r["yv"])


def laukaustasot(pelit, hetki):
    # Joukkueiden päästämät laukaukset peliä kohti suhteessa liigaan: {joukkue: logaritminen ero}. 0 = keskitaso
    puoliintuminen, kausikerroin, kutistus = LAUKAUSTASO
    summat = {}
    for p in pelit:
        if p["paiva"] >= hetki:
            continue
        w = paino(p["paiva"], p["kausi"], hetki, kausi_vuosi(hetki), puoliintuminen, kausikerroin)
        for joukkue, vastustaja in [(p["koti"], p["vieras"]), (p["vieras"], p["koti"])]:
            s = summat.setdefault(joukkue, [0.0, 0.0])
            s[0] += w
            s[1] += w * p["laukaukset"][vastustaja]
    if not summat:
        return {}
    keski = sum(l for _, l in summat.values()) / sum(n for n, _ in summat.values())
    return {j: math.log((l + kutistus * keski) / (n + kutistus) / keski) for j, (n, l) in summat.items()}


def odotettu_aika(ajat, keskitaso, a):
    # Lyhyen ja pitkän keskiarvon keskiarvo. Vähän pelannut vedetään kohti pelipaikan keskiarvoa
    lyhyt, pitka = a["peliaika"]
    n = min(len(ajat), pitka)
    if n == 0:
        return keskitaso
    keski = (sum(ajat[-lyhyt:]) / min(n, lyhyt) + sum(ajat[-pitka:]) / n) / 2
    return (n * keski + a["peliaika_kutistus"] * keskitaso) / (n + a["peliaika_kutistus"])


def pelaajan_odotus(historia, hetki, perus, kerroin=1.0, vastustajan_laukaukset=0.0, a=ASETUKSET):
    # -> (odotukset {"m", "s", "l", "yv"}, tiedon määrä samoin). Tahti lasketaan erikseen ylivoimalle ("yv") ja
    # muulle pelille ("tk"), ja odotus "yv" on ylivoimapisteet. Kutistus on sama kuin gamma-priori: tahdin suhteellinen hajonta on 1 / sqrt(tieto).
    # vastustajan_laukaukset = laukaustasot(...)[vastustaja]
    summat = {osa: {"aika": 0.0, "m": 0.0, "s": 0.0, "l": 0.0} for osa in ("tk", "yv")}
    for paiva, kausi, m, s, l, toi, yv, yv_m, yv_s, yv_l in historia:
        w = paino(paiva, kausi, hetki, kausi_vuosi(hetki), PUOLIINTUMINEN, KAUSIKERROIN)
        for osa, luvut in [("tk", (toi - yv, m - yv_m, s - yv_s, l - yv_l)), ("yv", (yv, yv_m, yv_s, yv_l))]:
            for avain, x in zip(("aika", "m", "s", "l"), luvut):
                summat[osa][avain] += w * x
    aika = odotettu_aika([h[5] for h in historia], perus["toi"], a)
    yv_aika = odotettu_aika([h[6] for h in historia], perus["yv_toi"], a)
    ajat = {"tk": max(aika - yv_aika, 0.0), "yv": yv_aika}

    lam = {"m": 0.0, "s": 0.0, "l": 0.0, "yv": 0.0}
    varianssi = dict(lam)
    for osa, summa in summat.items():
        tahti = {}
        tieto = {}
        for avain in "msl":
            kutistus = a["kutistus_" + osa][avain] * 3600
            tieto[avain] = summa[avain] + kutistus * perus[osa][avain]
            tahti[avain] = tieto[avain] / (summa["aika"] + kutistus)
        if perus[osa]["l"] > 0:
            laukauksista = tahti["l"] * perus[osa]["m"] / perus[osa]["l"]
            tahti["m"] = (1 - a["laukaus_paino"]) * tahti["m"] + a["laukaus_paino"] * laukauksista
        for avain in "msl":
            osuus = tahti[avain] * ajat[osa]
            for x in [avain, "yv"] if osa == "yv" and avain != "l" else [avain]:
                lam[x] += osuus
                varianssi[x] += osuus ** 2 / tieto[avain] if tieto[avain] > 0 else osuus ** 2

    # Ottelukerroin on laskettu maaleista, joten laukauksille käytetään vastustajan päästämiä laukauksia
    viime = [h[6] for h in historia[-5:]]
    yv_rooli = math.log(((sum(viime) / len(viime) if viime else perus["yv_toi"]) + 30) / (perus["yv_toi"] + 30))
    ok = kerroin ** a["ottelukerroin"]
    korjaus = {"m": ok * math.exp(a["taso"]["m"] + a["yv_rooli"]["m"] * yv_rooli),
               "s": ok * math.exp(a["taso"]["s"] + a["yv_rooli"]["s"] * yv_rooli),
               "l": math.exp(a["taso"]["l"] + a["vastustajan_laukaukset"] * vastustajan_laukaukset),
               "yv": ok}
    # Tahdin suhteellinen hajonta ei riipu korjauksista
    tieto = {x: lam[x] ** 2 / varianssi[x] if varianssi[x] > 0 else 0.0 for x in lam}
    lam["yv"] = yvpisteiden_taso(lam["yv"], a)
    return {x: lam[x] * korjaus[x] for x in lam}, tieto


def yvpisteiden_taso(x, a=ASETUKSET):
    if x <= 0:
        return 0.0
    x = min(x, YVPISTEET_MAX)
    taso, koko, karki = a["yvpisteet"]
    return x * math.exp(taso + koko * math.log(x / 0.2) + karki * (x - 0.2))


def pelaajan_odotus_v1(historia, hetki, perus, kerroin=1.0, a=ASETUKSET_V1):
    # VERSIO 1, säilytetään vertailukohtana: ei erota ylivoimaa muusta pelistä.
    # -> (odotukset {"m", "s", "l"}, tiedon määrä {"m", "s", "l"}). Kutistus on sama kuin
    # gamma-priori: tahdin suhteellinen keskihajonta on 1 / sqrt(tiedon määrä).
    summat = [0.0, 0.0, 0.0]
    aika = 0.0
    for paiva, kausi, m, s, l, toi, *_ in historia:
        w = paino(paiva, kausi, hetki, kausi_vuosi(hetki), PUOLIINTUMINEN, KAUSIKERROIN)
        aika += w * toi
        for i, x in enumerate((m, s, l)):
            summat[i] += w * x
    tahti = {}
    tieto = {}
    for avain, summa in zip("msl", summat):
        kutistus = a["kutistus_" + avain] * 3600
        tieto[avain] = summa + kutistus * perus[avain]
        tahti[avain] = tieto[avain] / (aika + kutistus)
    if perus["l"] > 0:
        laukauksista = tahti["l"] * perus["m"] / perus["l"]
        tahti["m"] = (1 - a["laukaus_paino"]) * tahti["m"] + a["laukaus_paino"] * laukauksista

    viime = [h[5] for h in historia[-PELIAIKA_PELIT:]]
    peliaika = sum(viime) / len(viime) if viime else perus["toi"]
    ok = kerroin ** a["ottelukerroin"]
    # Ottelukerroin on laskettu maaleista, joten sitä ei käytetä laukauksiin
    return {"m": tahti["m"] * peliaika * ok, "s": tahti["s"] * peliaika * ok,
            "l": tahti["l"] * peliaika}, tieto


def vahintaan_nb(odotus, k, hajonta):
    # Negatiivinen binomijakauma: varianssi = odotus × (1 + odotus / hajonta)
    p = hajonta / (hajonta + odotus)
    termi = p ** hajonta
    summa = 0.0
    for i in range(k):
        summa += termi
        termi *= (i + hajonta) / (i + 1) * (1 - p)
    return 1 - summa


def laukauksia_vahintaan(odotus, k, hajonta=LAUKAUS_HAJONTA):
    return vahintaan_nb(odotus, k, hajonta) if hajonta else vahintaan(odotus, k)


def todennakoisyydet(lam, hajonta=LAUKAUS_HAJONTA):
    # hajonta = None: laukaukset Poisson-jakaumasta kuten versioissa 1 ja 2. Versio 1 ei laske ylivoimapisteitä
    odotukset = {"maalit": lam["m"], "syotot": lam["s"], "pisteet": lam["m"] + lam["s"],
                 "laukaukset": lam["l"]}
    if "yv" in lam:
        odotukset["yvpisteet"] = lam["yv"]
    tulos = {}
    for tyyppi in odotukset:
        for k in RAJAT[tyyppi]:
            tulos[tyyppi + "_" + str(k)] = laukauksia_vahintaan(odotukset[tyyppi], k, hajonta) \
                if tyyppi == "laukaukset" else vahintaan(odotukset[tyyppi], k)
    return tulos


def epavarmuusvalit(lam, tieto):
    # Todennäköisyyden 80 %:n väli, kun vain pelaajan tahti on epävarma. Ei sisällä kokoonpanon,
    # peliajan eikä maalivahdin epävarmuutta, joten todellinen epävarmuus on suurempi.
    hajonnat = {x: lam[x] / math.sqrt(tieto[x]) if tieto[x] > 0 else lam[x] for x in lam}
    pisteet = math.sqrt(hajonnat["m"] ** 2 + hajonnat["s"] ** 2)
    odotukset = {"maalit": (lam["m"], hajonnat["m"]), "syotot": (lam["s"], hajonnat["s"]),
                 "pisteet": (lam["m"] + lam["s"], pisteet), "laukaukset": (lam["l"], hajonnat["l"]),
                 "yvpisteet": (lam["yv"], hajonnat["yv"])}
    return {tyyppi + "_" + str(k): [round((laukauksia_vahintaan if tyyppi == "laukaukset" else vahintaan)(
                                        max(x + suunta * 1.28 * sd, 0), k), 3) for suunta in (-1, 1)]
            for tyyppi, (x, sd) in odotukset.items() for k in RAJAT[tyyppi]}


# ===== ILLAN ENNUSTEET =====
def nhl_sama_joukkue(nimi, muu_nimi):
    # "Toronto Maple Leafs" ~ "TOR Maple Leafs": viimeinen sana on jokaisella NHL-joukkueella eri
    a = vertailunimi(nimi).split()
    b = vertailunimi(muu_nimi).split()
    return bool(a and b) and a[-1] == b[-1]


def hae_joukkuenimet():
    # Lyhenne -> sama koko nimi kuin poisson.json:ssa, esim. "TOR" -> "Toronto Maple Leafs"
    data = hae(TILASTOT + "team")
    if data is None:
        return None
    return {j["triCode"]: NHL_NIMET.get(j["fullName"], j["fullName"]) for j in data["data"]}


def hae_ohjelma(nyt):
    # Viikon runkosarjapelit NHL:n pelipäivän mukaan
    data = hae(OTTELUT + "schedule/" + nhl_paiva(nyt).isoformat())
    if data is None:
        return None
    return [dict(peli, pvm=paiva["date"]) for paiva in data["gameWeek"] for peli in paiva["games"]
            if peli["gameType"] == 2 and peli.get("gameScheduleState", "OK") == "OK"]


def hae_pelaajisto(lyhenne):
    # Joukkueen nykyisten kenttäpelaajien id:t. None = haku epäonnistui
    data = hae(OTTELUT + "roster/" + lyhenne + "/current")
    time.sleep(TAUKO)
    if data is None:
        return None
    return {p["id"] for p in data.get("forwards", []) + data.get("defensemen", [])}


def oletettu_kokoonpano(pelit, lyhenne, pelaajisto):
    # Edellisen pelin pelaajat, jotka ovat yhä joukkueessa: (pelin päivä, rivit)
    for p in reversed(pelit):
        if lyhenne in (p["koti"], p["vieras"]):
            return p["paiva"], [r for r in p["rivit"] if r["joukkue"] == lyhenne and r["id"] in pelaajisto]
    return None, []


def summa_tilasto(rivit):
    maalit = sum(h[2] for h in rivit)
    syotot = sum(h[3] for h in rivit)
    return {"ottelut": len(rivit), "maalit": maalit, "syotot": syotot, "pisteet": maalit + syotot,
            "laukaukset": sum(h[4] for h in rivit)}


def pelaajan_ennuste(r, nimi, joukkue, historia, hetki, perus, kerroin, vastustajan_laukaukset=0.0):
    # Sama muoto kuin pelaajamalli.py:n ennakkoennusteissa, jotta sivu osaa näyttää sen
    lam, tieto = pelaajan_odotus(historia, hetki, perus, kerroin, vastustajan_laukaukset)
    vanha, _ = pelaajan_odotus_v1(historia, hetki, perus, kerroin)
    kauden = [h for h in historia if h[1] == kausi_vuosi(hetki)]
    pisteet = [h[2] + h[3] for h in historia]
    kauden_pisteet = [h[2] + h[3] for h in kauden]
    viime = historia[-PELIAIKA_PELIT:]
    toi3, toi10 = [sum(h[5] for h in historia[-n:]) / len(historia[-n:]) for n in (3, 10)]
    return {
        "id": r["id"], "nimi": nimi, "joukkue": joukkue, "pp": r["pp"], "ketju": None,
        "kausi": summa_tilasto(kauden), "viime": summa_tilasto(historia[-15:]),
        "lambda": {"maalit": round(lam["m"], 3), "syotot": round(lam["s"], 3),
                   "laukaukset": round(lam["l"], 3), "yvpisteet": round(lam["yv"], 3)},
        "tn": {k: round(v, 4) for k, v in todennakoisyydet(lam).items()},
        "tn_verrokki": {k: round(v, 4) for k, v in todennakoisyydet(vanha, None).items()},  # versio 1, vain seurantaan
        "vali": epavarmuusvalit(lam, tieto),
        "nousija": None, "ennakko": True, "kokoonpano": "oletettu",
        "luottamus": {"pelasi_edellisen": True, "peliaika_muuttunut": abs(toi3 / toi10 - 1) > PELIAIKA_MUUTOS},
        "tausta": {
            "p5": sum(pisteet[-5:]), "p10": sum(pisteet[-10:]), "pelit": len(pisteet),
            "ppg": round(sum(kauden_pisteet) / len(kauden), 2) if kauden else None,
            "osuma": round(sum(1 for x in kauden_pisteet if x >= 1) / len(kauden), 3) if kauden else None,
            "kauden_pelit": len(kauden),
            "toi5": round(sum(h[5] for h in viime) / len(viime)),
            "l5": round(sum(h[4] for h in viime) / len(viime), 1),
            "yv5": round(sum(h[6] for h in viime) / len(viime)),          # ylivoima-aika sekunteina
            "rooli_ed": r["pp"],
        },
    }


def tee_ennusteet(data, pmalli, nyt):
    # None = haku epäonnistui: edellinen tiedosto jää voimaan
    nimet = hae_joukkuenimet()
    ohjelma = hae_ohjelma(nyt)
    if nimet is None or ohjelma is None:
        return None
    pelit = lue_pelit(data)
    pelipaivat = {(j, p["paiva"].isoformat()) for p in pelit for j in (p["koti"], p["vieras"])}
    pelipaivat |= {(p[puoli]["abbrev"], p["pvm"]) for p in ohjelma for puoli in ("homeTeam", "awayTeam")}

    ottelut = []
    pelaajistot = {}
    for peli in sorted(ohjelma, key=lambda p: (p["startTimeUTC"], p["id"])):
        alkaa = datetime.fromisoformat(peli["startTimeUTC"].replace("Z", "+00:00"))
        if peli["gameState"] not in ("FUT", "PRE") or not nyt < alkaa <= nyt + timedelta(hours=ENNAKKO_TUNNIT):
            continue
        lyhenteet = [peli["homeTeam"]["abbrev"], peli["awayTeam"]["abbrev"]]
        koti, vieras = [nimet.get(j, j) for j in lyhenteet]
        for lyhenne in lyhenteet:
            if lyhenne not in pelaajistot:
                pelaajistot[lyhenne] = hae_pelaajisto(lyhenne)
        if any(pelaajistot[j] is None for j in lyhenteet):
            print(f"OHITETAAN {koti} - {vieras}: pelaajistoa ei saatu")
            continue
        if koti not in pmalli["puol"] or vieras not in pmalli["puol"]:
            print(f"OHITETAAN {koti} - {vieras}: joukkue puuttuu joukkuemallista")
            continue

        hetki = date.fromisoformat(peli["pvm"])
        eilen = (hetki - timedelta(days=1)).isoformat()
        koti_eilen, vieras_eilen = [(j, eilen) in pelipaivat for j in lyhenteet]
        kertoimet = [ottelukerroin(pmalli, koti, vieras, True, None, koti_eilen, vieras_eilen),
                     ottelukerroin(pmalli, vieras, koti, False, None, vieras_eilen, koti_eilen)]
        perus = perustahdit(pelit, hetki)
        paastetyt = laukaustasot(pelit, hetki)
        historiat = {}
        for p in pelit:
            if p["paiva"] < hetki:
                for r in p["rivit"]:
                    historiat.setdefault(r["id"], []).append(historiarivi(p, r))

        rivit = []
        pohjat = []
        for lyhenne, vastustaja, joukkue, kerroin in zip(lyhenteet, lyhenteet[::-1], [koti, vieras], kertoimet):
            pohja, kokoonpano = oletettu_kokoonpano(pelit, lyhenne, pelaajistot[lyhenne])
            pohjat.append(pohja.isoformat() if pohja else None)
            rivit += [pelaajan_ennuste(r, data["nimet"][str(r["id"])], joukkue, historiat[r["id"]],
                                       hetki, perus[r["pp"]], kerroin, paastetyt.get(vastustaja, 0.0))
                      for r in kokoonpano]
        if len({p["joukkue"] for p in rivit}) < 2:
            print(f"OHITETAAN {koti} - {vieras}: oletettua kokoonpanoa ei saatu")
            continue
        rivit.sort(key=lambda p: p["tn"]["pisteet_1"], reverse=True)
        ka = (pmalli["koti_ka"] + pmalli["vieras_ka"]) / 2
        ottelut.append({
            "avain": NHL_ETULIITE + str(peli["id"]), "alkaa": peli["startTimeUTC"],
            "koti": koti, "vieras": vieras, "paattynyt": False,
            "odotetut_maalit": [round(ka * pmalli["hyok"].get(j, 1) * k, 2)
                                for j, k in zip([koti, vieras], kertoimet)],
            "eilen": [koti_eilen, vieras_eilen],
            "kokoonpano": False, "ennakko": True, "oletettu_pohja": pohjat, "pelaajat": rivit})
        print(f"{peli['startTimeUTC']} {koti} - {vieras}: oletettu kokoonpano {len(rivit)} pelaajaa")

    ensimmainen = min((o["alkaa"] for o in ottelut), default=None)
    pvm = None
    if ensimmainen:
        pvm = datetime.fromisoformat(ensimmainen.replace("Z", "+00:00")).astimezone().date().isoformat()
    return {"paivitetty": nyt.astimezone().isoformat(timespec="minutes"), "sarja": "NHL", "pvm": pvm,
            "versio": VERSIO, "viime_pelit": 15, "malli": {"markkina_paino": MARKKINA_PAINO},
            "historia_alkaa": min((p["paiva"].isoformat() for p in pelit), default=None),
            "kertoimet_kaytossa": KERTOIMET_KAYTOSSA,       # sivu ei hae kertoimia ilman tätä
            "ottelut": ottelut}


# ===== VARJOKIRJANPITO =====
def paivita_varjo(varjo, ennusteet, kambi, nyt, haettu=None):
    # Ennusteet, kertoimet ja mallin versio talteen ennen peliä, jokainen ajo omana versionaan
    # (lisaa_versio). Pelin alettua mitään ei enää lisätä.
    # haettu = milloin kambi-kertoimet haettiin (oletus nyt)
    # Ennusteen ja tuloksen alku on samassa muodossa kuin pelaajavarjo.json:ssa (sivu lukee molempia).
    for ottelu in ennusteet["ottelut"]:
        if nyt >= datetime.fromisoformat(ottelu["alkaa"].replace("Z", "+00:00")):
            continue
        vanha = varjo.get(ottelu["avain"]) or {}
        if vanha.get("tulokset") is not None:
            continue
        edellinen = varjon_versiot(vanha)[-1]
        kerrointiedot = kertoimet_varjoon(kambi.get(ottelu["avain"]), edellinen, haettu or nyt, nyt)
        kertoimet = kerrointiedot["kertoimet"]
        # [koti, vieras]: None = joukkuetta ei ole tarkistettu kertaakaan ennen peliä (eri asia kuin
        # "ei poissaoloja"). Jos joukkue puuttuu uudesta listasta, aiemmin tarkistettu tieto jää voimaan.
        poissaolot = list(edellinen.get("poissaolot") or [None, None])
        for i, lista in enumerate(ottelu.get("poissaolot") or [None, None]):
            if lista is not None:
                joukkue = [ottelu["koti"], ottelu["vieras"]][i]
                poissaolot[i] = {"lahde": ennusteet["poissaololahde"]["nimi"],
                                 "tarkistettu": ennusteet["poissaololahde"]["tarkistettu"],
                                 "pelaajat": {str(p["id"]): p["poissaolo"] for p in ottelu["pelaajat"]
                                              if p["joukkue"] == joukkue and p.get("poissaolo")}}
        markkina_tn = {
            str(p["id"]): {t: round(sido_markkinaan(p["tn"][t], k[1], MARKKINA_PAINO), 4)
                           for t, k in kertoimet[str(p["id"])].items()
                           if k[1] is not None and t in p["tn"]}
            for p in ottelu["pelaajat"] if kertoimet.get(str(p["id"]))}
        lisaa_versio(varjo, ottelu["avain"], {
            "pvm": ottelu["alkaa"][:10], "alkaa": ottelu["alkaa"],
            "ottelu": ottelu["koti"] + " - " + ottelu["vieras"],
            "versio": VERSIO, "asetukset": dict(ASETUKSET), "kirjattu": nyt.isoformat(timespec="seconds"),
            "sarakkeet": VARJO_SARAKKEET,
            "ennusteet": [[p["id"]] + [round(p["tn"][t], 4) for t in VARJO_SARAKKEET]
                          for p in ottelu["pelaajat"]],
            "verrokki": {"versio": VERROKKI, "ennusteet": [
                [p["id"]] + [round(p["tn_verrokki"][t], 4) if t in p["tn_verrokki"] else None for t in VARJO_SARAKKEET]
                for p in ottelu["pelaajat"] if p.get("tn_verrokki")]},
            **kerrointiedot,
            "markkina_tn": markkina_tn,
            "vihjeet": vihjepaatokset(ottelu["pelaajat"], kertoimet, markkina_tn, MUUT_VARMA_RAJA, EI_VIHJEITA),
            "poissaolot": poissaolot,
        })


def ratkaise_varjo(varjo, data, nyt):
    # -> montako peliä ratkaistiin tai korjattiin. NHL korjaa tilastoja pelin jälkeen (UUSINTA_PAIVAT):
    # uusi toteuma korvaa vanhan, ja vanha jää kenttään "tuloshistoria". Ennusteisiin ei kosketa.
    muuttuneita = 0
    for avain, peli in varjo.items():
        pelattu = data["pelit"].get(avain[len(NHL_ETULIITE):])
        if not pelattu:
            continue
        tulokset = [[r[0], r[3], r[4], r[5], r[7]] for r in pelattu["pelaajat"]]
        vanhat = peli["tulokset"]
        if vanhat is not None:
            if sorted(vanhat) == sorted(tulokset):
                continue
            peli.setdefault("tuloshistoria", []).append(
                {"korvattu": nyt.isoformat(timespec="seconds"), "tulokset": vanhat})
        peli["tulokset"] = tulokset
        muuttuneita += 1
    return muuttuneita


# ===== WALK-FORWARD-TESTI =====
def puuttuvat_joukkuepelit(pelit, joukkuepelit, nimet):
    # Pelaajadatan pelit, joille ei ole 60 minuutin tulosta: [(päivä, koti, vieras)]
    tulokset = {(q["paiva"].date(), q["koti"], q["vieras"]) for q in joukkuepelit}
    avaimet = [(p["paiva"], nimet.get(p["koti"], p["koti"]), nimet.get(p["vieras"], p["vieras"])) for p in pelit]
    return [avain for avain in avaimet if avain not in tulokset]


def keraa_testiin(pelit, alkaen, joukkuepelit, nimet):
    # joukkuepelit = poisson_malli.hae_pelit("NHL"): samat 60 minuutin tulokset, joista tuotannon joukkuemalli
    # (poisson.json) sovitetaan. Pelaajien maaleista niitä ei voi laskea, koska jatkoaikamaalit ovat mukana.
    # nimet = joukkueen lyhenne -> joukkuemallin nimi (hae_joukkuenimet).
    # Jokainen ennuste vain aiempien pelipäivien datasta: päivän pelit lisätään historiaan vasta,
    # kun koko päivä on ennustettu. n = historian pituus ennustehetkellä (lista kasvaa myöhemmin).
    # Pelaajat ja pelipaikat tulevat joukkueen edellisestä pelistä kuten tuotannossa, eivät
    # ennustettavan pelin tilastoista. pelasi = False: veto olisi mitätöity, joten ennustetta ei
    # pisteytetä. Päivän pelaajistoa ei ole historiasta: siirretyt pelaajat näkyvät pelaamattomina.
    # -> (ennusteet, pelanneet pelaajat, joille ei syntynyt ennustetta)
    import poisson_malli as pm
    asetukset = SARJA_ASETUKSET["NHL"]
    pelipaivat = set()
    historiat = {}
    aiemmat = []
    ennusteet = []
    ennustamatta = 0
    kokoonpanot = {}          # joukkue -> edellisen pelin rivit
    for paiva, paivan in groupby(pelit, key=lambda p: p["paiva"]):
        paivan = list(paivan)
        aiemmat_tulokset = [q for q in joukkuepelit if q["paiva"].date() < paiva]
        if paiva >= alkaen and aiemmat and aiemmat_tulokset:
            perus = perustahdit(aiemmat, paiva)
            paastetyt = laukaustasot(aiemmat, paiva)
            hetki = datetime(paiva.year, paiva.month, paiva.day, 12, tzinfo=timezone.utc)
            jmalli = pm.sovita(aiemmat_tulokset, hetki, kausikerroin=asetukset["kausikerroin"])
            jmalli["vasymys"] = asetukset["vasymys"]
            eilen = paiva - timedelta(days=1)
            for p in paivan:
                toteutuneet = {(r["joukkue"], r["id"]): r for r in p["rivit"]}
                k_nimi, v_nimi = nimet.get(p["koti"], p["koti"]), nimet.get(p["vieras"], p["vieras"])
                if k_nimi not in jmalli["puol"] or v_nimi not in jmalli["puol"]:
                    ennustamatta += len(toteutuneet)       # kuten tuotannossa: ei ennustetta
                    continue
                e_koti, e_vieras = (p["koti"], eilen) in pelipaivat, (p["vieras"], eilen) in pelipaivat
                kertoimet = {
                    True: ottelukerroin(jmalli, k_nimi, v_nimi, True, None, e_koti, e_vieras),
                    False: ottelukerroin(jmalli, v_nimi, k_nimi, False, None, e_vieras, e_koti)}
                ennustetut = set()
                for joukkue, vastustaja, koti in [(p["koti"], p["vieras"], True), (p["vieras"], p["koti"], False)]:
                    for r in kokoonpanot.get(joukkue, []):
                        ennustetut.add((joukkue, r["id"]))
                        tulos = toteutuneet.get((joukkue, r["id"]))
                        historia = historiat[r["id"]]
                        ennusteet.append({"paiva": paiva, "id": r["id"], "historia": historia, "n": len(historia),
                                          "perus": perus[r["pp"]], "kerroin": kertoimet[koti],
                                          "laukaustaso": paastetyt.get(vastustaja, 0.0),
                                          "pelasi": tulos is not None,
                                          **{x: tulos[x] if tulos else None for x in "msl"},
                                          "yv": tulos["yv"][1] + tulos["yv"][2] if tulos else None})
                ennustamatta += len(set(toteutuneet) - ennustetut)
        for p in paivan:
            for joukkue in (p["koti"], p["vieras"]):
                kokoonpanot[joukkue] = [r for r in p["rivit"] if r["joukkue"] == joukkue]
            pelipaivat.update([(p["koti"], paiva), (p["vieras"], paiva)])
            for r in p["rivit"]:
                historiat.setdefault(r["id"], []).append(historiarivi(p, r))
        aiemmat += paivan
    return ennusteet, ennustamatta


def pisteyta(ennusteet, malli=VERSIO):
    # -> {vetotyyppi: {"n", "brier", "logloss", "lokerot": {0-9: [n, ennusteiden summa, osumat]}}}
    # malli = versio, tai 0 = vertailukohta, jossa jokainen pelaaja on pelipaikkansa keskitasoa. Versiot 2 ja 3
    # eroavat vain laukausten jakaumassa
    tulos = {v: {"n": 0, "brier": 0.0, "logloss": 0.0, "lokerot": {}} for v in TESTIVEDOT}
    for e in ennusteet:
        if not e["pelasi"]:
            continue                         # veto mitätöity
        historia = e["historia"][:e["n"]]
        if malli == 0:
            lam = {x: e["perus"][x] * e["perus"]["toi"] for x in "msl"}
            lam["yv"] = (e["perus"]["yv"]["m"] + e["perus"]["yv"]["s"]) * e["perus"]["yv_toi"]
        elif malli == 1:
            lam, _ = pelaajan_odotus_v1(historia, e["paiva"], e["perus"], e["kerroin"])
        else:
            lam, _ = pelaajan_odotus(historia, e["paiva"], e["perus"], e["kerroin"], e["laukaustaso"])
        tn = todennakoisyydet(lam, LAUKAUS_HAJONTA if malli >= 3 else None)
        maarat = {"maalit": e["m"], "syotot": e["s"], "pisteet": e["m"] + e["s"], "laukaukset": e["l"], "yvpisteet": e["yv"]}
        for v in tn:
            tyyppi, raja = v.split("_")
            osui = 1 if maarat[tyyppi] >= int(raja) else 0
            x = tn[v]
            rajattu = min(max(x, 0.001), 0.999)
            t = tulos[v]
            t["n"] += 1
            t["brier"] += (x - osui) ** 2
            t["logloss"] -= math.log(rajattu if osui else 1 - rajattu)
            lokero = t["lokerot"].setdefault(min(int(x * 10), 9), [0, 0.0, 0])
            lokero[0] += 1
            lokero[1] += x
            lokero[2] += osui
    for t in tulos.values():
        if t["n"]:
            t["brier"] /= t["n"]
            t["logloss"] /= t["n"]
    return tulos


def testaa(pelit):
    # Joukkuepelien 60 minuutin tulokset haetaan verkosta (sama haku kuin poisson_malli.py:ssä)
    import poisson_malli as pm
    print("===== WALK-FORWARD-TESTI: NHL-pelaajamalli =====")
    nimet = hae_joukkuenimet()
    if nimet is None:
        print("Joukkueiden nimiä ei saatu: testiä ei ajeta")
        return
    joukkuepelit = pm.hae_pelit("NHL")
    puuttuvat = puuttuvat_joukkuepelit(pelit, joukkuepelit, nimet)
    print("Pelejä ilman 60 minuutin tulosta:", len(puuttuvat), "/", len(pelit), puuttuvat[:5])
    if len(puuttuvat) > 0.01 * len(pelit):       # esim. yhden kauden haku epäonnistui
        print("Joukkuemallin tuloksia puuttuu yli 1 %: testiä ei ajeta")
        return
    kaikki, ennustamatta = keraa_testiin(pelit, SAATO_ALKAA, joukkuepelit, nimet)
    pelanneet = [e for e in kaikki if e["pelasi"]]
    print("Oletetun kokoonpanon pelaajista ei pelannut (veto mitätöity):", len(kaikki) - len(pelanneet), "/",
          len(kaikki), "| pelasi ilman ennustetta:", ennustamatta)
    saato = [e for e in pelanneet if e["paiva"] < VARMISTUS_ALKAA]
    varmistus = [e for e in pelanneet if e["paiva"] >= VARMISTUS_ALKAA]
    print("Pisteytettyjä ennusteita: säätökausi", len(saato), "| varmistuskausi", len(varmistus))
    if not saato or not varmistus:
        print("Ei tarpeeksi dataa.")
        return

    nimet = {0: "pelipaikan keskitaso", VERROKKI: f"versio {VERROKKI}", VERSIO: f"versio {VERSIO}"}
    for otsikko, rivit in [("Säätökausi", saato), ("Varmistuskausi", varmistus)]:
        print(otsikko + " (Brier / log loss, pienempi = parempi):")
        tulokset = {malli: pisteyta(rivit, malli) for malli in nimet}
        for malli, t in tulokset.items():
            print(f"  {nimet[malli]:22} " + "  ".join(
                f"{v} {t[v]['brier']:.4f}/{t[v]['logloss']:.4f}" for v in TESTIVEDOT if t[v]["n"]))
    print(f"Kalibraatio, varmistuskausi, versio {VERSIO} (väli, n, malli, toteutui):")
    for v in TESTIVEDOT:
        for lokero, (n, summa, osui) in sorted(tulokset[VERSIO][v]["lokerot"].items()):
            print(f"  {v:13} {lokero * 10:3}–{lokero * 10 + 10:3} % {n:6} {summa / n:6.1%} {osui / n:6.1%}")
    print("Asetusten sovitus ja muuttujien vertailu: analyysi/nhl_testi.py")


# ===== RAJAPINTOJEN TARKISTUS =====
def kentta(data, polku):
    # Sisäkkäinen kenttä: kentta(data, "games.0.id"). None = puuttuu
    for osa in polku.split("."):
        try:
            data = data[int(osa) if osa.isdigit() else osa]
        except (KeyError, IndexError, TypeError):
            return None
    return data


def tarkista_rajapinnat(nyt):
    # Muutama haku ennen käyttöönottoa: löytyvätkö koodin käyttämät kentät oikeista vastauksista?
    # Ei tallenna mitään. -> lista puutteista. Pelaajarivit tarkistetaan kauden 2024-25 alusta, jotta
    # tulos ei riipu siitä, pelataanko juuri nyt.
    puutteet = []

    def tarkista(nimi, data, polut):
        puuttuu = [polku for polku in polut if kentta(data, polku) is None]
        print(f"  {nimi}: {'puuttuu ' + ', '.join(puuttuu) if puuttuu else 'OK'}")
        if puuttuu:
            puutteet.append(nimi)

    tarkista("NHL joukkueet", hae(TILASTOT + "team"), ["data.0.triCode", "data.0.fullName"])
    tarkista("NHL pelaajisto", hae(OTTELUT + "roster/TOR/current"), ["forwards.0.id", "defensemen.0.id"])
    ohjelma = hae(OTTELUT + "schedule/" + nhl_paiva(nyt).isoformat())
    pelit = [peli for paiva in kentta(ohjelma, "gameWeek") or [] for peli in paiva.get("games") or []]
    tarkista("NHL ohjelma", {"gameWeek": kentta(ohjelma, "gameWeek"), "games": pelit},
             ["gameWeek.0.date"] + ["games.0." + k for k in (
                 "id", "gameType", "gameState", "startTimeUTC", "homeTeam.abbrev", "awayTeam.abbrev")])

    alku = date.fromisoformat(DATA_ALKAA)
    rivit = tilastosivu(alku, alku + timedelta(days=14), 0)
    tarkista("NHL pelaajarivit", rivit, ["total"] + ["data.0." + k for k in (
        "gameId", "playerId", "homeRoad", "teamAbbrev", "opponentTeamAbbrev", "gameDate", "positionCode",
        "goals", "assists", "shots", "timeOnIcePerGame", "ppPoints", "skaterFullName")])
    tarkista("NHL ylivoima", tilastosivu(alku, alku + timedelta(days=14), 0, "powerplay"), ["total"] + [
        "data.0." + k for k in ("gameId", "playerId", "ppTimeOnIce", "ppGoals", "ppAssists", "ppShots")])
    peli_id = kentta(rivit, "data.0.gameId")
    poytakirja = nhl_verkosta(NHL_ETULIITE + str(peli_id)) if peli_id else None
    tarkista("NHL pöytäkirja", {"pelaajat": poytakirja}, ["pelaajat"])

    kambi = hae(KAMBI_OSOITE + "listView/" + KAMBI_POLKU + "/matches.json?lang=en_GB&market=FI")
    tarkista("Kambi", kambi, ["events.0.event." + k for k in ("id", "homeName", "awayName", "start")])
    if pelaajauutiset.POISSAOLOT_KAYTOSSA:
        poissaolot = pelaajauutiset.lue_poissaolot(hae(pelaajauutiset.POISSAOLOT_OSOITE))
        tarkista("ESPN poissaolot", {"joukkueet": poissaolot}, ["joukkueet"])
    return puutteet


# ===== PÄÄOHJELMA =====
def aja():
    if not NHL_KAYTOSSA:
        print("NHL-pelaajamalli ei ole käytössä (NHL_KAYTOSSA, ks. docs/kayttoonotto.md)")
        return 0
    nyt = datetime.now(timezone.utc)
    data, onnistui = paivita_data(nyt)
    print("NHL-pelaajadataa:", len(data["pelit"]), "peliä")

    varjo = lue(VARJO, {})
    muuttuneita = ratkaise_varjo(varjo, data, nyt)
    print("NHL-varjosta ratkaistu tai korjattu:", muuttuneita, "peliä")
    if muuttuneita:
        tallenna_peleittain(VARJO, varjo)
    tulosta_vertailu(varjo)

    if not onnistui:
        print("NHL-datan haku jäi kesken: edelliset ennusteet jäävät voimaan")
        return 1
    pmalli = lue(POISSON, {}).get("NHL")
    if not pmalli or malli_vanhentunut(pmalli, nyt):
        print("NHL:n joukkuemalli puuttuu tai on vanhentunut (poisson_malli.py): edelliset ennusteet jäävät voimaan")
        return 1
    ennusteet = tee_ennusteet(data, pmalli, nyt)
    if ennusteet is None:
        print("Haku epäonnistui: edelliset ennusteet jäävät voimaan")
        return 1
    # Poissaololistan virhe ei saa kaataa ennusteita: silloin sivu kertoo, ettei listaa ole tarkistettu
    if pelaajauutiset.POISSAOLOT_KAYTOSSA:
        try:
            saatiin = pelaajauutiset.lisaa_poissaolot(ennusteet, hae(pelaajauutiset.POISSAOLOT_OSOITE),
                                                      nhl_sama_joukkue, nyt)
            print("NHL-poissaolot:", "lisätty" if saatiin else "ei saatu")
        except Exception as virhe:
            print("VIRHE: NHL-poissaolot:", repr(virhe))
    with open(ENNUSTEET, "w", encoding="utf-8") as tiedosto:
        json.dump(ennusteet, tiedosto, ensure_ascii=False, separators=(",", ":"))

    # Kertoimien virhe ei saa kaataa ennusteita eikä varjokirjanpitoa
    kambi = {}
    haettu = datetime.now(timezone.utc)      # ennen hakua: kertoimet ovat vähintään näin tuoreita
    if KERTOIMET_KAYTOSSA:
        try:
            kambi = hae_kambi_kertoimet(ennusteet["ottelut"], KAMBI_POLKU, nhl_sama_joukkue)
        except Exception as virhe:
            print("VIRHE: Kambin NHL-kertoimet:", repr(virhe))
        print("Unibetin kertoimet", sum(len(k) for k in kambi.values()), "NHL-pelaajalle")
    # Haut kestävät: kellonaika luetaan uudelleen, ettei juuri alkanut peli muutu
    paivita_varjo(varjo, ennusteet, kambi, datetime.now(timezone.utc), haettu)
    if varjo:
        tallenna_peleittain(VARJO, varjo)
    if not KERTOIMET_KAYTOSSA:
        return 0
    try:
        import pelaajakertoimet
        veikkaus_haettu = datetime.now(timezone.utc)
        veikkaus = pelaajakertoimet.hae_veikkaus_kertoimet(ennusteet["ottelut"], VEIKKAUS_NHL, nhl_sama_joukkue)
        pelaajakertoimet.lisaa_kerroinkuvat(pelaajakertoimet.KUVAT_NHL, "Veikkaus", veikkaus, kambi,
                                            alut={o["avain"]: o["alkaa"] for o in ennusteet["ottelut"]},
                                            haettu=veikkaus_haettu, kambi_haettu=haettu)
    except Exception as virhe:
        print("VIRHE: Veikkaus / NHL-kerroinkuvat:", repr(virhe))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    if "--testaa" in sys.argv:
        testaa(lue_pelit(lue(PELAAJADATA, {"nimet": {}, "pelit": {}})))
    elif "--tarkista" in sys.argv:
        raise SystemExit(1 if tarkista_rajapinnat(datetime.now(timezone.utc)) else 0)
    else:
        raise SystemExit(aja())
