import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

from pelaajamalli import (TAUKO, hae_json, vertailunimi, pelaajan_kertoimet, sido_markkinaan,
                          kausi_vuosi)

# Pelaajavetojen kertoimet muilta yhtiöiltä Kambin (Unibet/Paf/LeoVegas) rinnalle ja
# "kerroinkuvat": jokainen haettu kerroin tallennetaan aikaleiman ja SAMALLA HETKELLÄ haetun
# Kambin kertoimen kanssa, jotta yhtiöiden hintaero voidaan mitata luotettavasti.
#   - Veikkaus haetaan täällä (GitHub Actions), koska sen avoin rajapinta toimii palvelimelta.
#   - EpicBet (selain) ja Coolbet (kirjanmerkki) haetaan sivulla, ja sivu tallentaa niiden
#     kuvat omaan tiedostoonsa (KUVAT_SELAIN), ettei sivun ja Actionsin commitit törmää.

# ===== ASETUKSET =====
VEIKKAUS_OSOITE = "https://vedot-icasino.veikkaus.fi/api/openbet/content/"
VEIKKAUS_LIIGA = 550            # drilldownTagIds: 550 = Finland Liiga (944 = NHL testiä varten)
# liiga.fi:n nimi -> Veikkauksen nimen osa (muut täsmäävät sellaisenaan, esim. "Sport", "K-Espoo")
VEIKKAUS_JOUKKUEET = {}
# Sisältääkö yhtiön pelaajaveto jatkoajan, kuten malli ja Kambi? None = ei vahvistettu (sama kuin sivulla, pelaajat.js).
# Vanhoissa sivun kuvissa ja = True oli pelkkä oletus, joten tämä kumoaa sen (jatkoaika_mukana).
# EpicBetin maalit, syötöt ja pisteet: käyttäjä vahvisti säännön 24.12.2026. Laukauksilla ja ylivoimapisteillä (vain
# NHL) on oma sääntönsä (_laukaukset). Coolbet on mukana käyttäjän päätöksellä 26.12.2026, vaikka sääntöä ei ole luettu.
JATKOAIKA_MUKAAN = {"Veikkaus": True, "EpicBet": True, "Coolbet": True,
                    "EpicBet_laukaukset": None, "Coolbet_laukaukset": None}
TYYPIT = ["maalit_1", "maalit_2", "syotot_1", "syotot_2", "pisteet_1", "pisteet_2"]
KUVAT = "pelaajakertoimet.json"            # Actions: Veikkaus + Kambi
KUVAT_SELAIN = "pelaajakertoimet_selain.json"   # sivu: EpicBet / Coolbet + Kambi
KUVAT_NHL = "nhl_pelaajakertoimet.json"    # nhl_pelaajamalli.py: Veikkaus + Kambi
KUVA_VALI_MIN = 30              # samalle ottelulle ja yhtiölle korkeintaan yksi kuva 30 minuutissa
KUVA_SAILYTYS_PV = 60           # yli 60 päivää vanhat kuvat poistetaan
RAPORTTI_MIN_OTTELUT = 20       # testaa()-raportti, kun kuvia on vähintään näin monesta ottelusta
VALUE_RAJA = 0.05               # raportin "value ≥ 5 %" -kertoimet (Kambin reilua tn:ää vastaan)
# Kertoimien muutos ennakosta pelipäivään (pelaajamalli VERSIO 7): ennakkokuva = yli 18 h ennen
# alkua, pelipäivän kuva = alle 4 h ennen alkua. Raportti, kun molemmat on vähintään 10 ottelusta.
ENNAKKO_TUNNIT = 18
PELIPAIVA_TUNNIT = 4
ENNAKKO_RAPORTTI_MIN = 10
KAMBI_NIMI = "Unibet (Kambi)"   # Kambin kertoimet kuvien "kambi"-kentästä omana yhtiönään
KAMBI_PERHE = {"Unibet", "Paf", "LeoVegas"}    # vetojen yhtiöt, joiden kertoimet tulevat Kambista


# ===== VEIKKAUS =====
def veikkaus_vedot(markkinat):
    # Ottelun markkinat -> {pelaajan vertailunimi: {vetotyyppi: [kerroin, None]}}.
    # Veikkauksen pelaajavedot ovat yksipuolisia (vain "kyllä"), joten reilua tn:ää ei ole.
    # Kaikki käytetyt vedot sisältävät jatkoajan ("sis. JA" / "sisältää jatkoajan").
    tulos = {}
    for m in markkinat or []:
        koodi = m.get("groupCode") or ""
        nimi = m.get("name") or ""
        if koodi.endswith("_1ST_PERIOD") or koodi.startswith("GOALSCORER_") or "varsinai" in nimi.lower():
            continue
        for v in m.get("outcomes") or []:
            hinnat = v.get("prices") or []
            if not hinnat or not hinnat[0].get("decimal"):
                continue
            kerroin = float(hinnat[0]["decimal"])
            if koodi in ("PLAYER_TOTAL_POINTS_UNDEFINED", "PLAYER_TOTAL_ASSISTS_UNDEFINED"):
                # "<Pelaaja> Tehopisteet yhteensä (...)", vaihtoehdot "1+" ja "2+"
                tyyppi = "pisteet" if koodi == "PLAYER_TOTAL_POINTS_UNDEFINED" else "syotot"
                erotin = " Tehopisteet" if tyyppi == "pisteet" else " Syöttöpisteet"
                pelaaja = nimi.split(erotin)[0]
                raja = re.match(r"(\d)\+", v.get("name") or "")
            elif koodi == "PLAYER_TOTAL_GOALS":
                # "Pelaaja 1+ maalia (sis. JA)", vaihtoehdon nimi = pelaaja
                tyyppi = "maalit"
                pelaaja = v.get("name") or ""
                raja = re.search(r"(\d)\+", nimi)
            else:
                continue
            if not raja or not pelaaja:
                continue
            avain = tyyppi + "_" + raja.group(1)
            if avain in TYYPIT:
                tulos.setdefault(vertailunimi(pelaaja), {})[avain] = [kerroin, None]
    return tulos


def veikkaus_sama_joukkue(liiga_nimi, veikkaus_nimi):
    a = vertailunimi(VEIKKAUS_JOUKKUEET.get(liiga_nimi, liiga_nimi))
    b = vertailunimi(veikkaus_nimi)
    return a != "" and b != "" and (a in b or b in a)


def hae_veikkaus_kertoimet(ottelut, tagi=VEIKKAUS_LIIGA, samat=veikkaus_sama_joukkue):
    # -> {ottelun avain: {"pelaaja_id": {vetotyyppi: [kerroin, None]}}}
    # Avain puuttuu = haku epäonnistui. Avaimella tyhjä = haku onnistui, mutta vetoja ei tarjota.
    lista = hae_json(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=" + str(tagi)
                     + "&eventSortsIncluded=MTCH&orderEventsBy=startTime&excludeExpiredMarkets=true"
                       "&excludeResultedEvents=true&channel=I&lang=fi-FI")
    tapahtumat = ((lista or {}).get("data") or {}).get("events")
    if not isinstance(tapahtumat, list):     # haku epäonnistui tai vastaus on vajaa
        return {}
    tulos = {}
    for ottelu in ottelut:
        if not ottelu.get("pelaajat"):       # ei kokoonpanoa eikä ennakkoennusteita
            continue
        alkaa = datetime.fromisoformat(ottelu["alkaa"].replace("Z", "+00:00"))
        pari = None
        for t in tapahtumat:
            osat = (t.get("name") or "").split(" - ")
            if len(osat) != 2 or not t.get("startTime"):
                continue
            t_alkaa = datetime.fromisoformat(t["startTime"].replace("Z", "+00:00"))
            if samat(ottelu["koti"], osat[0]) and samat(ottelu["vieras"], osat[1]) \
                    and abs((t_alkaa - alkaa).total_seconds()) < 3 * 3600:
                pari = t["id"]
        if pari is None:                     # Veikkaus ei tarjoa ottelua (enää)
            tulos[ottelu["avain"]] = {}
            continue
        data = hae_json(VEIKKAUS_OSOITE + "events-by-ids?eventIds=" + str(pari)
                        + "&includeChildMarkets=true&channel=I&lang=fi-FI")
        time.sleep(TAUKO)
        tapahtuma = ((data or {}).get("data") or {}).get("events") or []
        if not tapahtuma:
            continue
        vedot = veikkaus_vedot(tapahtuma[0].get("markets"))
        if not vedot:
            print(f"Veikkaus {ottelu['koti']} - {ottelu['vieras']}: ei pelaajavetoja")
            tulos[ottelu["avain"]] = {}
            continue
        tulos[ottelu["avain"]] = yhdista_pelaajiin("Veikkaus", ottelu, vedot)
    return tulos


def yhdista_pelaajiin(yhtio, ottelu, vedot):
    # {vertailunimi: {...}} -> {"pelaaja_id": {...}}. Tulostaa yhdistämättömien määrän ja esimerkit.
    omat_nimet = {vertailunimi(p["nimi"]) for p in ottelu["pelaajat"]}
    pelaajat = {}
    kaytetyt = set()
    for p in ottelu["pelaajat"]:
        k = pelaajan_kertoimet(vedot, p["nimi"], omat_nimet)
        if k:
            pelaajat[str(p["id"])] = k
            kaytetyt.update(n for n in vedot if vedot[n] is k)
    yhdistamatta = [n for n in vedot if n not in kaytetyt]
    esimerkit = []
    for p in ottelu["pelaajat"]:
        for tyyppi, (kerroin, _) in pelaajat.get(str(p["id"]), {}).items():
            if len(esimerkit) < 3:
                esimerkit.append(f"{p['nimi']} / {tyyppi} / {kerroin}")
    print(f"{yhtio} {ottelu['koti']} - {ottelu['vieras']}: yhdistetty {len(pelaajat)} pelaajaa,"
          f" yhdistämättä {len(yhdistamatta)}{' (' + ', '.join(yhdistamatta[:5]) + ')' if yhdistamatta else ''}"
          f" | esim. {'; '.join(esimerkit)}")
    return pelaajat


# ===== KERROINKUVAT =====
def aikaleima(teksti):
    # ISO-aika -> datetime (myös selaimen "2026-12-08T10:30:00.000Z"-muoto)
    return datetime.fromisoformat(teksti.replace("Z", "+00:00"))


def jatkoaika_mukana(kuva):
    # Voiko kuvan yhtiön kertoimia verrata malliin ja Kambiin? Yhtiön omien hintojen vertailu keskenään
    # (sulkeutuva_kerroin) ei tarvitse tätä: sääntö on molemmissa sama. ja_vahvistettu = käyttäjä on vahvistanut
    # säännön sivulla. Vanhoissa kuvissa on ja = true ilman vahvistusta, joten pelkkä ja ei riitä.
    return kuva.get("ja") is True and (JATKOAIKA_MUKAAN.get(kuva["yhtio"], True) is True
                                       or kuva.get("ja_vahvistettu") is True)


def lue_kuvat(tiedosto):
    if os.path.exists(tiedosto):
        with open(tiedosto, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def lue_kaikki_kuvat(tiedostot=(KUVAT, KUVAT_SELAIN)):
    # Actionsin (Veikkaus) ja sivun (EpicBet / Coolbet) kuvat yhteen: ottelun avain -> kuvat aikajärjestyksessä
    kuvat = {}
    for tiedosto in tiedostot:
        for avain, lista in lue_kuvat(tiedosto).items():
            kuvat.setdefault(avain, []).extend(lista)
    for lista in kuvat.values():
        lista.sort(key=lambda k: aikaleima(k["aika"]))
    return kuvat


def tallenna_kuvat(tiedosto, kuvat):
    # Yksi ottelu per rivi, kuten muissa kirjanpidoissa
    rivit = [json.dumps(avain) + ": " + json.dumps(kuvat[avain], ensure_ascii=False, separators=(",", ":"))
             for avain in sorted(kuvat)]
    with open(tiedosto, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(rivit) + "\n}\n")


def lisaa_kerroinkuvat(tiedosto, yhtio, kertoimet, kambi, aika=None, alut=None, haettu=None, kambi_haettu=None):
    # Lisää jokaiselle ottelulle kuvan: yhtiön kertoimet + samalla hetkellä haetut Kambin kertoimet.
    # Korkeintaan yksi kuva / ottelu / yhtiö / KUVA_VALI_MIN, yli KUVA_SAILYTYS_PV vanhat poistetaan.
    # alut = ottelun avain -> alkamisaika: kuvasta nähdään, kuinka kauan ennen ottelua se otettiin.
    # haettu, kambi_haettu = milloin kertoimet haettiin (aika = kuvan tallennus). kohdeanalyysi.py ei käytä
    # kertoimia ilman hakuaikaa. Jos ottelu puuttuu Kambin kertoimista, haku epäonnistui: aikaa ei merkitä.
    # Kun yhtiö sulkee vetonsa, siitä tallennetaan yksi tyhjä kuva: edellisen kuvan hintoja ei enää tarjota.
    aika = aika or datetime.now(timezone.utc)
    alut = alut or {}
    kuvat = lue_kuvat(tiedosto)
    lisatty = 0
    for avain, pelaajat in kertoimet.items():
        if alut.get(avain) and aika >= aikaleima(alut[avain]):
            continue              # live-kertoimia ei verrata ennakkokertoimiin
        lista = kuvat.setdefault(avain, [])
        edellinen = max((k for k in lista if k["yhtio"] == yhtio), key=lambda k: aikaleima(k["aika"]), default=None)
        if pelaajat:
            if edellinen and aika - aikaleima(edellinen["aika"]) < timedelta(minutes=KUVA_VALI_MIN):
                continue
        elif not edellinen or not edellinen["kertoimet"]:
            continue
        kuva = {"aika": aika.isoformat(timespec="seconds"), "yhtio": yhtio, "ja": True,
                "kertoimet": pelaajat, "kambi": kambi.get(avain, {})}
        if alut.get(avain):
            kuva["alkaa"] = alut[avain]
        for kentta, hakuaika in [("haettu", haettu), ("kambi_haettu", kambi_haettu if avain in kambi else None)]:
            if hakuaika:
                kuva[kentta] = hakuaika.isoformat(timespec="seconds")
        lista.append(kuva)
        lisatty += 1
    raja = aika - timedelta(days=KUVA_SAILYTYS_PV)
    for avain in list(kuvat):
        kuvat[avain] = [k for k in kuvat[avain] if datetime.fromisoformat(k["aika"]) >= raja]
        if not kuvat[avain]:
            del kuvat[avain]
    tallenna_kuvat(tiedosto, kuvat)
    print(f"Kerroinkuvia lisätty {lisatty} ({yhtio}) tiedostoon {tiedosto}")
    return lisatty


# ===== RAPORTTI (pelaajamalli.testaa) =====
def kerroinkuvaraportti(pelit):
    # Yhtiöittäin ja vetotyypeittäin: keskimääräinen kerroin / Kambin reilu kerroin samalta
    # hetkeltä, osuus Kambin reilun yläpuolella ja value ≥ 5 % -kertoimien toteutunut tuotto
    # tasapanoksin. Jokaisesta (ottelu, pelaaja, tyyppi, yhtiö) käytetään viimeisintä kuvaa.
    kuvat = lue_kaikki_kuvat()
    tulokset = {p["avain"]: {r["id"]: (r["m"], r["s"]) for r in p["rivit"]} for p in pelit}
    ratkaistut = [a for a in kuvat if a in tulokset]
    print()
    print("===== KERROINKUVAT: yhtiöiden hintaero Kambiin samalta hetkeltä =====")
    print(f"Otteluita kuvissa {len(kuvat)}, joista ratkaistu {len(ratkaistut)}")
    if len(kuvat) < RAPORTTI_MIN_OTTELUT:
        print(f"Raportti tulostetaan, kun kuvia on vähintään {RAPORTTI_MIN_OTTELUT} ottelusta.")
        return

    viimeisimmat = {}         # (avain, yhtiö, pelaaja, tyyppi) -> (kerroin, kambi_reilu)
    for avain, lista in kuvat.items():
        for kuva in lista:
            if not jatkoaika_mukana(kuva) or kuva.get("ajat"):
                continue          # jatkoaika ei ole varmasti mukana tai käsin syötetty eri aikaan: ei verrata suoraan
            for pid, tyypit in kuva["kertoimet"].items():
                for tyyppi, (kerroin, _) in tyypit.items():
                    kambi = kuva["kambi"].get(pid, {}).get(tyyppi)
                    if kambi and kambi[1]:
                        viimeisimmat[(avain, kuva["yhtio"], pid, tyyppi)] = (kerroin, kambi[1])

    ryhmat = {}
    for (avain, yhtio, pid, tyyppi), (kerroin, reilu) in viimeisimmat.items():
        r = ryhmat.setdefault((yhtio, tyyppi), {"n": 0, "suhde": 0.0, "yli": 0, "v_n": 0, "v_tuotto": 0.0})
        r["n"] += 1
        r["suhde"] += kerroin * reilu          # kerroin / (1 / reilu)
        r["yli"] += kerroin * reilu > 1
        tulos = tulokset.get(avain, {}).get(int(pid))
        if kerroin * reilu - 1 >= VALUE_RAJA and tulos is not None:
            m, s = tulos
            osui = {"maalit": m, "syotot": s, "pisteet": m + s}[tyyppi[:-2]] >= int(tyyppi[-1])
            r["v_n"] += 1
            r["v_tuotto"] += kerroin - 1 if osui else -1
    print(f"{'yhtiö':10} {'tyyppi':10} {'n':>5}  kerroin/Kambin reilu  yli reilun  value≥5 %: n  ROI")
    for (yhtio, tyyppi), r in sorted(ryhmat.items()):
        roi = f"{r['v_tuotto'] / r['v_n'] * 100:+.1f} %" if r["v_n"] else "–"
        print(f"{yhtio:10} {tyyppi:10} {r['n']:5}  {r['suhde'] / r['n']:19.3f}  {r['yli'] / r['n']:9.0%}"
              f"  {r['v_n']:12}  {roi}")


def ottelujen_alut():
    # Ottelun avain -> alkamisaika vanhoille kuville, joissa sitä ei ole (pelatut + tulevat ottelut)
    alut = {}
    for tiedosto, lista in [("liiga_pelaajat.json", lambda d: d.get("pelit", {}).items()),
                            ("pelaajaennusteet.json", lambda d: [(o["avain"], o) for o in d.get("ottelut", [])])]:
        if os.path.exists(tiedosto):
            with open(tiedosto, "r", encoding="utf-8") as f:
                for avain, peli in lista(json.load(f)):
                    if peli.get("alkaa"):
                        alut[avain] = peli["alkaa"]
    return alut


def ennakkoraportti():
    # Kannattaako lyödä ennakkoon? Yhtiöittäin ja vetotyypeittäin: kertoimen muutos ennakkokuvasta
    # (yli ENNAKKO_TUNNIT h ennen alkua) pelipäivän kuvaan (alle PELIPAIVA_TUNNIT h), laskeneiden ja
    # nousseiden osuus sekä ennakkokertoimen value Kambin pelipäivän reilua tn:ää vastaan.
    # Kummastakin jaksosta käytetään viimeisintä kuvaa.
    kuvat = lue_kaikki_kuvat()
    alut = ottelujen_alut()
    havainnot = {}        # (avain, yhtiö, pelaaja, tyyppi) -> {"ennakko": kerroin, "pelipaiva": kerroin}
    kambi_reilu = {}      # (avain, pelaaja, tyyppi) -> Kambin reilu tn viimeisimmässä pelipäivän kuvassa
    jaksot = {}           # avain -> jaksot, joista on kuva
    for avain, lista in kuvat.items():
        for kuva in lista:
            alkaa = kuva.get("alkaa") or alut.get(avain)
            if not alkaa or not jatkoaika_mukana(kuva) or kuva.get("ajat"):
                continue
            tunnit = (aikaleima(alkaa) - aikaleima(kuva["aika"])).total_seconds() / 3600
            jakso = "ennakko" if tunnit > ENNAKKO_TUNNIT else \
                "pelipaiva" if 0 < tunnit < PELIPAIVA_TUNNIT else None
            if jakso is None:
                continue
            jaksot.setdefault(avain, set()).add(jakso)
            for yhtio, kertoimet in [(kuva["yhtio"], kuva["kertoimet"]), (KAMBI_NIMI, kuva.get("kambi") or {})]:
                for pid, tyypit in kertoimet.items():
                    for tyyppi, (kerroin, reilu) in tyypit.items():
                        havainnot.setdefault((avain, yhtio, pid, tyyppi), {})[jakso] = kerroin
                        if yhtio == KAMBI_NIMI and jakso == "pelipaiva" and reilu:
                            kambi_reilu[(avain, pid, tyyppi)] = reilu

    molemmat = [a for a, j in jaksot.items() if len(j) == 2]
    print()
    print("===== KERTOIMIEN MUUTOS ENNAKOSTA PELIPÄIVÄÄN =====")
    print(f"Otteluita, joista sekä ennakkokuva (yli {ENNAKKO_TUNNIT} h ennen alkua) että pelipäivän kuva"
          f" (alle {PELIPAIVA_TUNNIT} h): {len(molemmat)}")
    if len(molemmat) < ENNAKKO_RAPORTTI_MIN:
        print(f"Ei vielä tarpeeksi dataa: raportti tulostetaan, kun tällaisia otteluita on vähintään"
              f" {ENNAKKO_RAPORTTI_MIN}.")
        return

    ryhmat = {}
    for (avain, yhtio, pid, tyyppi), h in havainnot.items():
        if "ennakko" not in h or "pelipaiva" not in h:
            continue
        r = ryhmat.setdefault((yhtio, tyyppi), {"n": 0, "muutos": 0.0, "laski": 0, "nousi": 0,
                                                 "v_n": 0, "value": 0.0, "v_yli": 0})
        r["n"] += 1
        r["muutos"] += h["pelipaiva"] / h["ennakko"] - 1
        r["laski"] += h["pelipaiva"] < h["ennakko"]
        r["nousi"] += h["pelipaiva"] > h["ennakko"]
        reilu = kambi_reilu.get((avain, pid, tyyppi))
        if reilu:
            value = h["ennakko"] * reilu - 1
            r["v_n"] += 1
            r["value"] += value
            r["v_yli"] += value >= VALUE_RAJA
    print("Muutos = pelipäivän kerroin / ennakkokerroin − 1. Value = ennakkokerroin × Kambin pelipäivän reilu tn − 1.")
    print(f"{'yhtiö':15} {'tyyppi':10} {'n':>5}  muutos  laski  nousi   value (n)   value ≥5 %")
    for (yhtio, tyyppi), r in sorted(ryhmat.items()):
        value = f"{r['value'] / r['v_n'] * 100:+5.1f} % ({r['v_n']})" if r["v_n"] else "–"
        osuus = f"{r['v_yli'] / r['v_n']:.0%}" if r["v_n"] else "–"
        print(f"{yhtio:15} {tyyppi:10} {r['n']:5}  {r['muutos'] / r['n'] * 100:+5.1f} %  {r['laski'] / r['n']:4.0%}"
              f"  {r['nousi'] / r['n']:4.0%}  {value:>13}  {osuus:>6}")


# ===== SULKEUTUVA KERROIN (pelaajatulokset.py) =====
def sulkeutuva_kerroin(veto, kuvat):
    # Ennakkovedon sulkeutuva kerroin: samalta yhtiöltä viimeisin kerroinkuva ennen ottelun alkua
    # (ja vedon kirjaamisen jälkeen). Unibetin, Pafin ja LeoVegasin kerroin = Kambin kerroin. Jos
    # samalta yhtiöltä ei ole kuvaa, käytetään Kambin viimeistä reilua kerrointa (1 / reilu tn).
    # CLV = vedon kerroin / sulkeutuva kerroin − 1 (plus = saatiin parempi hinta kuin lopuksi).
    alkaa = aikaleima(veto["alkaa"])
    kirjattu = aikaleima(veto["kirjattu"]) if veto.get("kirjattu") else None
    pid = str(veto["pelaaja_id"])
    tyyppi = veto["tyyppi"] + "_" + str(veto["raja"])
    oma = reilu = None
    for kuva in kuvat.get(veto["avain"], []):
        aika = aikaleima(kuva["aika"])
        if aika >= alkaa or (kirjattu and aika <= kirjattu):
            continue
        kambi = (kuva.get("kambi") or {}).get(pid, {}).get(tyyppi)
        if veto["yhtio"] in KAMBI_PERHE:
            if kambi:
                oma = (kambi[0], kuva["aika"])
        elif kuva["yhtio"] == veto["yhtio"] and kuva.get("ja") is not False:
            k = kuva["kertoimet"].get(pid, {}).get(tyyppi)
            if k:
                oma = (k[0], kuva["aika"])
        if kambi and kambi[1]:
            reilu = (round(1 / kambi[1], 3), kuva["aika"])
    if oma:
        (kerroin, aika), lahde = oma, "yhtio"
    elif reilu:
        (kerroin, aika), lahde = reilu, "kambi_reilu"
    else:
        return None
    return {"kerroin": kerroin, "lahde": lahde, "aika": aika,
            "clv": round((veto["kerroin"] / kerroin - 1) * 100, 1)}


if __name__ == "__main__":
    # Testi: Veikkauksen vedot ilman yhdistämistä (esim. NHL ennen Liigan ottelupäivää)
    import sys
    tagi = int(sys.argv[1]) if len(sys.argv) > 1 else VEIKKAUS_LIIGA
    lista = hae_json(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=" + str(tagi)
                     + "&eventSortsIncluded=MTCH&orderEventsBy=startTime&excludeExpiredMarkets=true"
                       "&excludeResultedEvents=true&channel=I&lang=fi-FI")
    for t in ((lista or {}).get("data") or {}).get("events", [])[:3]:
        data = hae_json(VEIKKAUS_OSOITE + "events-by-ids?eventIds=" + str(t["id"])
                        + "&includeChildMarkets=true&channel=I&lang=fi-FI")
        vedot = veikkaus_vedot(data["data"]["events"][0].get("markets"))
        esim = [f"{n} / {ty} / {k[0]}" for n, tyypit in list(vedot.items())[:2] for ty, k in tyypit.items()][:3]
        print(f"Veikkaus {t['name']} {t['startTime']}: {len(vedot)} pelaajaa | esim. {'; '.join(esim)}")
        time.sleep(TAUKO)
