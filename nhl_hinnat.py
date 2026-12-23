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


def aika(arvo):
    return datetime.fromisoformat(arvo.replace("Z", "+00:00"))


def vastaa(o, koti, vieras, alkaa):
    return (vertailunimi(o["koti"]) == vertailunimi(koti)
            and vertailunimi(o["vieras"]) == vertailunimi(vieras)
            and aika(o["alkaa"]) == aika(alkaa))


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
    rivit = [r for r in vanhat if nyt - timedelta(days=60) <= aika(r["haettu"]) <= nyt]
    for y, h in hinnat.items():
        pelit = {k: v for k, v in h["kertoimet"].items() if v}
        if pelit:
            tiedot = {}
            for o in ottelut:
                if o["avain"] not in pelit or aika(o["alkaa"]) <= nyt:
                    continue
                nimet = [vertailunimi(p["nimi"]) for p in o["pelaajat"]]
                pelaajat = [dict(id=p["id"], nimi=p["nimi"], nimiavain=n)
                            for n,p in zip(nimet,o["pelaajat"]) if nimet.count(n) == 1 and n in pelit[o["avain"]]]
                tiedot[o["avain"]] = {k:o[k] for k in ("avain","alkaa","koti","vieras")}
                tiedot[o["avain"]]["pelaajat"] = pelaajat
            rivit.append({"yhtio": y, "haettu": h["haettu"], "kertoimet": pelit, "pelit": tiedot})
    return rivit
