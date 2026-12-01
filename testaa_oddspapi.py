import os
import time
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv

# Testi: tuoko OddsPapi (v4) Liigan pelaajavetojen kertoimet?
# Etenee etsien: lajit -> jääkiekko -> sarjat -> Liiga -> lähin ottelu -> kertoimet.
# Raakavastaukset tallennetaan kansioon testidata/ (ei GitHubiin).

# ===== ASETUKSET =====
OSOITE = "https://api.oddspapi.io/v4/"
KANSIO = "testidata"
TAUKO = 2.1                  # sekuntia hakujen välillä (fixtures-rajapinnan raja 2 s)
MAX_HAKUJA = 15              # ilmaisella tasolla 250 hakua/kk: testi pysyy tämän alla
AIKAKATKAISU = 30

# Seuratut yhtiöt (vertailuun käytetään pieniä kirjaimia ilman välilyöntejä ja pisteitä)
SEURATUT = ["Unibet", "Paf", "LeoVegas", "Expekt", "ComeOn", "Betsson", "NordicBet", "Betsafe",
            "Veikkaus", "Epicbet", "Pinnacle", "bet365", "Coolbet", "1xBet"]

load_dotenv()
AVAIN = os.getenv("ODDSPAPI_KEY")
hakuja = 0


def piilota(teksti):
    # Avain ei saa näkyä tulosteessa eikä tiedostoissa
    teksti = str(teksti)
    return teksti.replace(AVAIN, "***") if AVAIN else teksti


def hae(polku, parametrit, vaihe):
    # Yksi haku: tallentaa raakavastauksen ja palauttaa JSONin tai None
    global hakuja
    if hakuja >= MAX_HAKUJA:
        print("Hakuraja", MAX_HAKUJA, "täynnä, lopetetaan")
        return None
    if hakuja > 0:
        time.sleep(TAUKO)
    hakuja += 1
    try:
        vastaus = requests.get(OSOITE + polku, params=dict(parametrit, apiKey=AVAIN), timeout=AIKAKATKAISU)
    except requests.RequestException as virhe:
        print("VIRHE:", polku, piilota(virhe))
        return None
    with open(os.path.join(KANSIO, "oddspapi_" + vaihe + ".json"), "w", encoding="utf-8") as tiedosto:
        tiedosto.write(piilota(vastaus.text))
    if vastaus.status_code != 200:
        print("VIRHE:", polku, vastaus.status_code, piilota(vastaus.text[:300]))
        return None
    try:
        return vastaus.json()
    except ValueError:
        print("VIRHE:", polku, "vastaus ei ole JSONia")
        return None


def tiivis(nimi):
    return "".join(merkki for merkki in str(nimi).lower() if merkki.isalnum())


def aja():
    # 1. Lajit -> jääkiekko
    lajit = hae("sports", {}, "1_lajit")
    if not lajit:
        return None
    # Tarkka haku: lajeissa on myös "field-hockey" ja "rink-hockey"
    kiekko = None
    for laji in lajit:
        if tiivis(laji.get("slug", "")) == "icehockey":
            kiekko = laji
    if kiekko is None:
        print("Jääkiekkoa ei löytynyt. Lajit:", ", ".join(l.get("sportName", "?") for l in lajit))
        return None
    print("Jääkiekko:", kiekko.get("sportName"), "| sportId", kiekko.get("sportId"))

    # 2. Sarjat -> Liiga
    sarjat = hae("tournaments", {"sportId": kiekko["sportId"]}, "2_sarjat")
    if not sarjat:
        return None
    # Tarkka haku: Suomessa on myös naisten Auroraliiga ("naisten-liiga-women")
    liiga = None
    for sarja in sarjat:
        if tiivis(sarja.get("tournamentName")) == "liiga" and "finland" in tiivis(sarja.get("categoryName")):
            liiga = sarja
    if liiga is None:
        print("Liigaa ei löytynyt. Jääkiekkosarjat (" + str(len(sarjat)) + "):")
        for sarja in sarjat:
            print("  ", sarja.get("categoryName"), "-", sarja.get("tournamentName"),
                  "| id", sarja.get("tournamentId"))
        return {"liiga": None}
    print("Liiga:", liiga.get("categoryName"), "-", liiga.get("tournamentName"),
          "| tournamentId", liiga.get("tournamentId"))

    # 3. Liigan tulevat ottelut -> lähin
    ottelut = hae("fixtures", {"tournamentId": liiga["tournamentId"], "statusId": 0}, "3_ottelut")
    nyt = datetime.now(timezone.utc).isoformat()
    tulevat = sorted([o for o in (ottelut or []) if str(o.get("startTime", "")) > nyt],
                     key=lambda o: o["startTime"])
    if not tulevat:
        print("Liigalle ei löytynyt tulevia otteluita")
        return {"liiga": liiga}
    ottelu = tulevat[0]
    nimi = f"{ottelu.get('participant1Name')} - {ottelu.get('participant2Name')} {ottelu.get('startTime')}"
    print("Testattava ottelu:", nimi, "| fixtureId", ottelu.get("fixtureId"))

    # 4. Ottelun kertoimet kaikilta yhtiöiltä, 5. markkinoiden nimet (mikä on pelaajavetoa)
    kertoimet = hae("odds", {"fixtureId": ottelu["fixtureId"], "oddsFormat": "decimal"}, "4_kertoimet")
    markkinat = hae("markets", {}, "5_markkinat")
    return {"liiga": liiga, "ottelu": nimi, "kertoimet": kertoimet, "markkinat": markkinat}


def yhteenveto(tulos):
    print()
    print("===== YHTEENVETO: OddsPapi =====")
    if not tulos or not tulos.get("liiga"):
        print("Liiga löytyi: ei")
        return
    liiga = tulos["liiga"]
    print(f"Liiga löytyi: kyllä ({liiga.get('tournamentName')}, tournamentId {liiga.get('tournamentId')})")
    print("Testattu ottelu:", tulos.get("ottelu", "-"))
    kertoimet = tulos.get("kertoimet")
    if not kertoimet:
        print("Kertoimia ei saatu")
        return

    # Markkinoiden nimet ja pelaajavetotieto markkinalistasta
    markkinatiedot = {}
    for markkina in tulos.get("markkinat") or []:
        markkinatiedot[str(markkina.get("marketId"))] = markkina
    yhtiot = kertoimet.get("bookmakerOdds") or {}
    print("Yhtiöt, joilta kertoimia (" + str(len(yhtiot)) + "):", ", ".join(sorted(yhtiot)))
    for seurattu in SEURATUT:
        osumat = [y for y in yhtiot if tiivis(seurattu) in tiivis(y)]
        print(f"  {seurattu:10} {'KYLLÄ (' + ', '.join(osumat) + ')' if osumat else 'ei'}")

    # Pelaajamarkkinat: markkinalistan playerProp tai kerroinrivin playerName
    print("Pelaajamarkkinat yhtiöittäin:")
    esimerkit = []
    nimet = set()
    for yhtio, tiedot in sorted(yhtiot.items()):
        maarat = {}
        for markkina_id, markkina in (tiedot.get("markets") or {}).items():
            maaritys = markkinatiedot.get(str(markkina_id), {})
            for vaihtoehto_id, vaihtoehto in (markkina.get("outcomes") or {}).items():
                for pelaaja in (vaihtoehto.get("players") or {}).values():
                    if not (maaritys.get("playerProp") or pelaaja.get("playerName")):
                        continue
                    markkinan_nimi = maaritys.get("marketName", "markkina " + str(markkina_id))
                    maarat[markkinan_nimi] = maarat.get(markkinan_nimi, 0) + 1
                    if pelaaja.get("playerName"):
                        nimet.add(pelaaja["playerName"])
                    if len(esimerkit) < 5:
                        esimerkit.append((pelaaja.get("playerName"), markkinan_nimi, maaritys.get("handicap"),
                                          pelaaja.get("price"), yhtio))
        if maarat:
            print("  " + yhtio + ":", "; ".join(f"{n} ({m})" for n, m in sorted(maarat.items())))
    if not esimerkit:
        print("  ei pelaajamarkkinoita")
        return
    print("Esimerkkirivit (pelaaja | markkina | raja | kerroin | yhtiö):")
    for rivi in esimerkit:
        print("  " + " | ".join(str(x) for x in rivi))
    print("Pelaajanimien muoto, esim.:", "; ".join(sorted(nimet)[:5]))


if __name__ == "__main__":
    os.makedirs(KANSIO, exist_ok=True)
    if not AVAIN:
        print("ODDSPAPI_KEY puuttuu .env-tiedostosta: OddsPapi vaatii avaimen kaikkiin hakuihin.")
        print("Lisää rivi ODDSPAPI_KEY=... tiedostoon .env ja aja uudelleen.")
    else:
        # Odottamaton vastauksen muoto ei saa kaataa testiä: raakadata on silti tallessa
        try:
            yhteenveto(aja())
        except (KeyError, TypeError, ValueError, AttributeError) as virhe:
            print("VIRHE: odottamaton vastauksen muoto:", piilota(repr(virhe)))
    print()
    print("Hakuja käytetty:", hakuja, "(ilmaisella tasolla 250/kk)")
