"""NHL:n avoimet ennakkohinnat. Selain ja palvelin käyttävät samaa markkinajäsennintä."""
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from pelaajamalli import KAMBI_OSOITE, vertailunimi
from pelaajakertoimet import VEIKKAUS_OSOITE
from nhl_pelaajamalli import KAMBI_POLKU

SAILYTYS_PV = 30
LOPPUHINTA_H = 3        # sivu laskee CLV:n vain, jos viimeinen havainto on enintään 3 h ennen alkua


def aika(arvo):
    return datetime.fromisoformat(arvo.replace("Z", "+00:00"))


def vastaa(o, koti, vieras, alkaa):
    # Yhtiö voi ilmoittaa alun muutaman minuutin eri aikaan kuin NHL (Veikkaus 23.12.2026: 5 min). Samat joukkueet
    # eivät pelaa kahta ottelua kolmen tunnin sisällä. Sama raja kuin sivulla (ALKU_ERO_MS, pelaajat.js).
    return (vertailunimi(o["koti"]) == vertailunimi(koti)
            and vertailunimi(o["vieras"]) == vertailunimi(vieras)
            and abs(aika(o["alkaa"]) - aika(alkaa)) < timedelta(hours=3))


def tapahtumat(yhtio, hae):
    if yhtio == "Unibet":
        lista = hae(KAMBI_OSOITE + "listView/" + KAMBI_POLKU + "/matches.json?lang=en_GB&market=FI")
        for r in lista["events"]:
            e = r["event"]
            yield e["homeName"], e["awayName"], e["start"], e["id"]
    else:
        lista = hae(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=944&eventSortsIncluded=MTCH"
                    "&orderEventsBy=startTime&excludeExpiredMarkets=true&excludeResultedEvents=true&channel=I&lang=fi-FI")
        for e in lista["data"]["events"]:
            nimet = e["name"].split(" - ")
            if len(nimet) == 2:
                yield *nimet, e["startTime"], e["id"]


def markkinat(yhtio, tunnus, hae):
    if yhtio == "Unibet":
        data = hae(KAMBI_OSOITE + f"betoffer/event/{tunnus}.json?lang=en_GB&market=FI")
        return [r for r in data["betOffers"] if str(r.get("eventId")) == str(tunnus)]
    data = hae(VEIKKAUS_OSOITE + f"events-by-ids?eventIds={tunnus}&includeChildMarkets=true&channel=I&lang=fi-FI")
    e = data["data"]["events"][0]
    if str(e["id"]) != str(tunnus):
        raise ValueError("Veikkauksen tapahtumatunnus ei täsmää")
    return e["markets"]


def hae_hinnat(ottelut, nyt, hae):
    aineisto = {}
    raportti = {}
    pelaajat = {o["avain"]: [{"nimi": p["nimi"]} for p in o["pelaajat"]] for o in ottelut}
    for y in ("Unibet", "Veikkaus"):
        try:
            lista = list(tapahtumat(y, hae))
            pelit = {}
            for o in ottelut:
                if aika(o["alkaa"]) <= nyt:
                    continue
                parit = [t for *nimet, t in lista if vastaa(o, *nimet)]
                if y == "Unibet":
                    raportti[o["avain"]] = {"tila": "Tapahtuma puuttuu" if not parit else "Tapahtuma epäselvä"}
                    if len(parit) == 1:
                        raportti[o["avain"]] = {"id": parit[0], "tila": "Rajapinta ei vastaa"}
                if len(parit) == 1:
                    try:
                        pelit[o["avain"]] = markkinat(y, parit[0], hae)
                    except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as virhe:
                        print("Markkinahaku epäonnistui", y, o["avain"], type(virhe).__name__)
            aineisto[y] = pelit
        except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as virhe:
            print("Ottelulista ei saatavilla", y, type(virhe).__name__)
    ajo = subprocess.run(["node", str(Path(__file__).with_name("pelaajat.js"))],
                         input=json.dumps(dict(aineisto=aineisto, pelaajat=pelaajat, raportti=raportti)), capture_output=True, encoding="utf8", check=True, timeout=60)
    data = json.loads(ajo.stdout)
    tulos = {y: {"haettu": nyt.isoformat(), "kertoimet": pelit} for y, pelit in data["tulos"].items()}
    if "Unibet" in tulos:
        tulos["Unibet"]["raportti"] = data["raportti"]
    return tulos


def paivita(ottelut):
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=Retry(total=2, backoff_factor=1,
                      status_forcelist=(429, 500, 502, 503, 504))))

        def hae(url):
            vastaus = session.get(url, timeout=12)
            vastaus.raise_for_status()
            return vastaus.json()

        return hae_hinnat(ottelut, datetime.now(timezone.utc), hae)


def historia(vanhat, hinnat, nyt, ottelut=()):
    # Uusi rivi sisältää vain hinnat, jotka ovat uusia tai muuttuneet edellisestä tallennuksesta, ja lisäksi yhden
    # loppuhinnan (LOPPUHINTA_H), vaikka hinta ei olisi muuttunut. Ajo käynnistyy lähes joka tunti: koko hintalista
    # joka ajosta kasvattaisi tiedoston yli GitHubin 100 Mt:n rajan muutamassa viikossa.
    rivit = [r for r in vanhat if nyt - timedelta(days=SAILYTYS_PV) <= aika(r["haettu"]) <= nyt]
    viimeiset = {}
    for r in sorted(rivit, key=lambda r: aika(r["haettu"])):
        for avain, pelaajat in r["kertoimet"].items():
            alkaa = r.get("pelit", {}).get(avain, {}).get("alkaa")
            for nimi, hinta in pelaajat.items():
                for tyyppi, k in hinta.items():
                    viimeiset[(r["yhtio"], avain, alkaa, nimi, tyyppi)] = (k["kerroin"], aika(r["haettu"]))
    for y, h in hinnat.items():
        kertoimet, tiedot = {}, {}
        for o in ottelut:
            avain, alkaa = o["avain"], aika(o["alkaa"])
            if avain not in h["kertoimet"] or alkaa <= nyt:
                continue
            loppu = alkaa - timedelta(hours=LOPPUHINTA_H)
            nimet = [vertailunimi(p["nimi"]) for p in o["pelaajat"]]
            for n, p in zip(nimet, o["pelaajat"]):
                if nimet.count(n) != 1:
                    continue
                uudet = {}
                for tyyppi, k in h["kertoimet"][avain].get(n, {}).items():
                    vanha = viimeiset.get((y, avain, o["alkaa"], n, tyyppi))
                    if vanha is None or vanha[0] != k["kerroin"] or vanha[1] < loppu <= nyt:
                        uudet[tyyppi] = {"kerroin": k["kerroin"]}
                if uudet:
                    kertoimet.setdefault(avain, {})[n] = uudet
                    tiedot.setdefault(avain, dict({x: o[x] for x in ("avain", "alkaa", "koti", "vieras")}, pelaajat=[]))
                    tiedot[avain]["pelaajat"].append(dict(id=p["id"], nimi=p["nimi"], nimiavain=n))
        if kertoimet:
            rivit.append({"yhtio": y, "haettu": h["haettu"], "kertoimet": kertoimet, "pelit": tiedot})
    return rivit
