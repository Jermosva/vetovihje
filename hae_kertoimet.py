import json
import os
import re
from calendar import monthrange
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

# ===== ASETUKSET =====
# Haettavat sarjat: uuden sarjan saa mukaan lisäämällä tunnuksen tähän listaan.
# Tunnukset löytyvät hae_sarjat.py:n tulosteesta.
# Arvo = haettavat markkinat. Jokainen markkina × alue kuluttaa yhden haun kiintiöstä.
SARJAT = {
    "icehockey_liiga": "h2h,totals,spreads",
    # NHL:ssä yli/alle ja tasoitus sisältävät yhtiöillä yleensä jatkoajan, mutta malli ja
    # tulosten tarkistus laskevat ne 60 minuutin mukaan -> näennäisiä ylikertoimia.
    # Siksi NHL:stä haetaan vain voittajavedot (h2h).
    "icehockey_nhl": "h2h",
    # SHL pois toistaiseksi kiintiön säästämiseksi. Palautetaan myöhemmin:
    # "icehockey_sweden_hockey_league": "h2h,totals,spreads",
}
ALUEET = "fi,eu,se"

# Vain nämä tunnit eteenpäin: laske_value.py ei käytä myöhempiä otteluita (MAX_TUNNIT, testi vertaa). Haku, johon
# ei osu yhtään ottelua, ei kuluta kiintiötä. Ennen 24.12.2026 haettiin aina kaikki: 24 hakua päivässä, joten
# ilmaisen kiintiön 500 hakua loppuivat 22.12. eikä vetoja syntynyt loppukuussa.
MAX_TUNNIT = 24
# Jos kiintiötä on jäljellä alle näin monta hakua kuukauden loppuajoja kohti, kalliimmat haut (yli yksi markkina)
# tehdään vain otteluista, jotka alkavat LAHELLA_TUNNIT sisällä. Iltapäivän ottelut haetaan silloin vain päivän ajossa.
HAKUJA_AJOA_KOHTI = 8
AJOJA_PAIVASSA = 2
LAHELLA_TUNNIT = 12

OSOITE = "https://api.the-odds-api.com/v4/sports/"
AIKAKATKAISU = 30


def hae(polku, **ehdot):
    # -> (vastaus tai None, virheen kuvaus tai None). Virheestä ei tulosteta osoitetta, koska avain on siinä
    try:
        vastaus = requests.get(OSOITE + polku, params=dict(ehdot, apiKey=os.getenv("ODDS_API_KEY")), timeout=AIKAKATKAISU)
    except requests.RequestException as virhe:
        return None, "yhteysvirhe " + type(virhe).__name__
    if vastaus.status_code == 200:
        return vastaus, None
    koodi = re.search(r'"error_code"\s*:\s*"([A-Z_]+)"', vastaus.text or "")
    return vastaus, "koodi " + str(vastaus.status_code) + (" " + koodi.group(1) if koodi else "")


def kiintio(vastaus):
    # Jäljellä olevat haut otsakkeesta. None = ei tiedossa
    try:
        return int(float(vastaus.headers["x-requests-remaining"]))
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def ajoja_jaljella(nyt):
    # Tämän kuun ajot tämä mukaan lukien. Kiintiön oletetaan nollautuvan kuukauden vaihtuessa
    paivia = monthrange(nyt.year, nyt.month)[1] - nyt.day
    return paivia * AJOJA_PAIVASSA + (AJOJA_PAIVASSA if nyt.hour < 18 else 1)


def hakuaika(markkinat, jaljella, nyt):
    # Kuinka monen tunnin päähän sarjan ottelut haetaan. jaljella = kiintiö ennen ajon ensimmäistä hakua
    if "," not in markkinat or jaljella is None:
        return MAX_TUNNIT
    koko_ajo = sum(len(m.split(",")) for m in SARJAT.values()) * len(ALUEET.split(","))
    riittaa = jaljella - koko_ajo >= (ajoja_jaljella(nyt) - 1) * HAKUJA_AJOA_KOHTI
    return MAX_TUNNIT if riittaa else LAHELLA_TUNNIT


def aja(nyt=None):
    nyt = nyt or datetime.now(timezone.utc)
    # Sarjalistan haku on ilmainen ja kertoo jäljellä olevan kiintiön
    vastaus, virhe = hae("")
    jaljella = alussa = kiintio(vastaus)
    virheet = ["kiintiön tarkistus: " + virhe] if virhe else []
    kaikki_ottelut = []
    for sarja, markkinat in SARJAT.items():
        tunnit = hakuaika(markkinat, alussa, nyt)
        vastaus, virhe = hae(sarja + "/odds/", regions=ALUEET, markets=markkinat, oddsFormat="decimal",
                             commenceTimeTo=(nyt + timedelta(hours=tunnit)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        if kiintio(vastaus) is not None:
            jaljella = kiintio(vastaus)
        if virhe:
            print("VIRHE sarjassa", sarja, "-", virhe)
            virheet.append(sarja + ": " + virhe)
            continue
        ottelut = vastaus.json()
        print(sarja, "-", len(ottelut), "ottelua seuraavan", tunnit, "tunnin aikana")
        kaikki_ottelut.extend(ottelut)

    with open("ottelut.json", "w", encoding="utf-8") as tiedosto:
        json.dump(kaikki_ottelut, tiedosto, ensure_ascii=False, indent=2)
    print()
    print("Tallennettu", len(kaikki_ottelut), "ottelua tiedostoon ottelut.json")
    print("Kiintiötä jäljellä:", "ei tiedossa" if jaljella is None else jaljella)
    if virheet:
        # Näkyy GitHubissa ajon etusivulla. Ilman tätä ajo näyttäisi onnistuneelta, vaikka vetoja ei voi syntyä
        print("::warning::Ottelukertoimia puuttuu (" + "; ".join(virheet) + "). Kiintiötä jäljellä:",
              "ei tiedossa" if jaljella is None else jaljella)


if __name__ == "__main__":
    load_dotenv()
    aja()
