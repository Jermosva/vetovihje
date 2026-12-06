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
TYYPIT = ["maalit_1", "maalit_2", "syotot_1", "syotot_2", "pisteet_1", "pisteet_2"]
KUVAT = "pelaajakertoimet.json"            # Actions: Veikkaus + Kambi
KUVAT_SELAIN = "pelaajakertoimet_selain.json"   # sivu: EpicBet / Coolbet + Kambi
KUVA_VALI_MIN = 30              # samalle ottelulle ja yhtiölle korkeintaan yksi kuva 30 minuutissa
KUVA_SAILYTYS_PV = 60           # yli 60 päivää vanhat kuvat poistetaan
RAPORTTI_MIN_OTTELUT = 20       # testaa()-raportti, kun kuvia on vähintään näin monesta ottelusta
VALUE_RAJA = 0.05               # raportin "value ≥ 5 %" -kertoimet (Kambin reilua tn:ää vastaan)


# ===== VEIKKAUS =====
def veikkaus_vedot(markkinat):
    # Ottelun markkinat -> {pelaajan vertailunimi: {vetotyyppi: [kerroin, None]}}.
    # Veikkauksen pelaajavedot ovat yksipuolisia (vain "kyllä"), joten reilua tn:ää ei ole.
    # Kaikki käytetyt vedot sisältävät jatkoajan ("sis. JA" / "sisältää jatkoajan").
    tulos = {}
    for m in markkinat or []:
        koodi = m.get("groupCode") or ""
        nimi = m.get("name") or ""
        if koodi.endswith("_1ST_PERIOD") or koodi.startswith("GOALSCORER_"):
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


def hae_veikkaus_kertoimet(ottelut, tagi=VEIKKAUS_LIIGA):
    # -> {ottelun avain: {"pelaaja_id": {vetotyyppi: [kerroin, None]}}}
    lista = hae_json(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=" + str(tagi)
                     + "&eventSortsIncluded=MTCH&orderEventsBy=startTime&excludeExpiredMarkets=true"
                       "&excludeResultedEvents=true&channel=I&lang=fi-FI")
    if lista is None:
        return {}
    tapahtumat = (lista.get("data") or {}).get("events") or []
    tulos = {}
    for ottelu in ottelut:
        if not ottelu.get("kokoonpano"):
            continue
        alkaa = datetime.fromisoformat(ottelu["alkaa"].replace("Z", "+00:00"))
        pari = None
        for t in tapahtumat:
            osat = (t.get("name") or "").split(" - ")
            if len(osat) != 2 or not t.get("startTime"):
                continue
            t_alkaa = datetime.fromisoformat(t["startTime"].replace("Z", "+00:00"))
            if veikkaus_sama_joukkue(ottelu["koti"], osat[0]) and veikkaus_sama_joukkue(ottelu["vieras"], osat[1]) \
                    and abs((t_alkaa - alkaa).total_seconds()) < 3 * 3600:
                pari = t["id"]
        if pari is None:
            continue
        data = hae_json(VEIKKAUS_OSOITE + "events-by-ids?eventIds=" + str(pari)
                        + "&includeChildMarkets=true&channel=I&lang=fi-FI")
        time.sleep(TAUKO)
        tapahtuma = ((data or {}).get("data") or {}).get("events") or []
        if not tapahtuma:
            continue
        vedot = veikkaus_vedot(tapahtuma[0].get("markets"))
        if not vedot:
            print(f"Veikkaus {ottelu['koti']} - {ottelu['vieras']}: ei vielä pelaajavetoja")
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
def lue_kuvat(tiedosto):
    if os.path.exists(tiedosto):
        with open(tiedosto, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def tallenna_kuvat(tiedosto, kuvat):
    # Yksi ottelu per rivi, kuten muissa kirjanpidoissa
    rivit = [json.dumps(avain) + ": " + json.dumps(kuvat[avain], ensure_ascii=False, separators=(",", ":"))
             for avain in sorted(kuvat)]
    with open(tiedosto, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(rivit) + "\n}\n")


def lisaa_kerroinkuvat(tiedosto, yhtio, kertoimet, kambi, aika=None):
    # Lisää jokaiselle ottelulle kuvan: yhtiön kertoimet + samalla hetkellä haetut Kambin kertoimet.
    # Korkeintaan yksi kuva / ottelu / yhtiö / KUVA_VALI_MIN, yli KUVA_SAILYTYS_PV vanhat poistetaan.
    aika = aika or datetime.now(timezone.utc)
    kuvat = lue_kuvat(tiedosto)
    lisatty = 0
    for avain, pelaajat in kertoimet.items():
        if not pelaajat:
            continue
        lista = kuvat.setdefault(avain, [])
        viimeisin = max((datetime.fromisoformat(k["aika"]) for k in lista if k["yhtio"] == yhtio), default=None)
        if viimeisin and aika - viimeisin < timedelta(minutes=KUVA_VALI_MIN):
            continue
        lista.append({"aika": aika.isoformat(timespec="seconds"), "yhtio": yhtio, "ja": True,
                      "kertoimet": pelaajat, "kambi": kambi.get(avain, {})})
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
    kuvat = {}
    for tiedosto in [KUVAT, KUVAT_SELAIN]:
        for avain, lista in lue_kuvat(tiedosto).items():
            kuvat.setdefault(avain, []).extend(lista)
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
        for kuva in sorted(lista, key=lambda k: k["aika"]):
            if kuva.get("ja") is False:
                continue          # vain varsinainen peliaika: ei verrata suoraan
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
