import os
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv

# Testi: tuoko odds-api.io (v3) Liigan pelaajavetojen kertoimet?
# Ilman avainta: lajit, jääkiekon markkinat ja yhtiöt (eivät vaadi avainta).
# Avaimella lisäksi: sarjat -> Liiga -> lähin ottelu -> kertoimet seuratuilta yhtiöiltä.
# Raakavastaukset tallennetaan kansioon testidata/ (ei GitHubiin).

# ===== ASETUKSET =====
OSOITE = "https://api.odds-api.io/v3/"
KANSIO = "testidata"
AIKAKATKAISU = 30
PELAAJASANAT = ["player", "goal", "assist", "point", "scorer", "shot"]   # pelaajamarkkinoiden tunnistus
JOUKKUESANAT = ["team", "total", "both"]   # esim. "Team Total (Goals...)" on joukkuemarkkina

# Seuratut yhtiöt (vertailuun käytetään pieniä kirjaimia ilman välilyöntejä ja pisteitä)
SEURATUT = ["Unibet", "Paf", "LeoVegas", "Expekt", "ComeOn", "Betsson", "NordicBet", "Betsafe",
            "Veikkaus", "Epicbet", "Pinnacle", "bet365", "Coolbet", "1xBet"]

load_dotenv()
AVAIN = os.getenv("ODDSAPIIO_KEY")
hakuja = 0


def piilota(teksti):
    # Avain ei saa näkyä tulosteessa eikä tiedostoissa
    teksti = str(teksti)
    return teksti.replace(AVAIN, "***") if AVAIN else teksti


def hae(polku, parametrit, vaihe, avain=False):
    # Yksi haku: tallentaa raakavastauksen ja palauttaa JSONin tai None
    global hakuja
    hakuja += 1
    if avain:
        parametrit = dict(parametrit, apiKey=AVAIN)
    try:
        vastaus = requests.get(OSOITE + polku, params=parametrit, timeout=AIKAKATKAISU)
    except requests.RequestException as virhe:
        print("VIRHE:", polku, piilota(virhe))
        return None
    with open(os.path.join(KANSIO, "oddsapiio_" + vaihe + ".json"), "w", encoding="utf-8") as tiedosto:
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


def onko_pelaajamarkkina(nimi):
    nimi = str(nimi).lower()
    return any(sana in nimi for sana in PELAAJASANAT) and not any(sana in nimi for sana in JOUKKUESANAT)


def aja():
    tulos = {}

    # 1. Lajit -> jääkiekon tunniste (ei vaadi avainta)
    lajit = hae("sports", {}, "1_lajit") or []
    kiekko = next((l["slug"] for l in lajit if "hockey" in tiivis(l.get("slug")) and "ice" in tiivis(l.get("slug"))),
                  "ice-hockey")
    print("Jääkiekon tunniste:", kiekko)

    # 2. Jääkiekon markkinat (ei vaadi avainta). Vastaus on joko lista tai {"markets": [...]}.
    markkinat = hae("markets", {"sport": kiekko}, "2_markkinat") or []
    if isinstance(markkinat, dict):
        markkinat = markkinat.get("markets", [])
    nimet = [m.get("name") if isinstance(m, dict) else str(m) for m in markkinat]
    print("Jääkiekon markkinat (" + str(len(nimet)) + "):", "; ".join(str(n) for n in nimet))
    pelaajamarkkinat = [n for n in nimet if onko_pelaajamarkkina(n)]
    print("Niistä pelaajiin liittyvät:", "; ".join(pelaajamarkkinat) if pelaajamarkkinat else "ei yhtään")
    tulos["pelaajamarkkinat"] = pelaajamarkkinat

    # 3. Yhtiöt (ei vaadi avainta): mitkä seuratuista ovat palvelussa
    yhtiot = [y.get("name") for y in (hae("bookmakers", {}, "3_yhtiot") or []) if isinstance(y, dict)]
    loydetyt = {}
    for seurattu in SEURATUT:
        osumat = [y for y in yhtiot if tiivis(seurattu) in tiivis(y)]
        if osumat:
            loydetyt[seurattu] = osumat
    tulos["palvelun_yhtiot"] = loydetyt

    if not AVAIN:
        print()
        print("ODDSAPIIO_KEY puuttuu .env-tiedostosta: tehtiin vain avaimettomat haut")
        print("(lajit, markkinat, yhtiöt). Sarjat, ottelut ja kertoimet vaativat avaimen.")
        return tulos

    # 4. Sarjat -> Liiga
    sarjat = hae("leagues", {"sport": kiekko}, "4_sarjat", avain=True) or []
    liiga = next((s for s in sarjat if "liiga" in tiivis(s.get("name")) and "finland" in tiivis(s.get("name"))), None)
    if liiga is None:
        liiga = next((s for s in sarjat if "liiga" in tiivis(s.get("slug"))), None)
    if liiga is None:
        print("Liigaa ei löytynyt. Jääkiekkosarjat (" + str(len(sarjat)) + "):")
        for sarja in sarjat:
            print("  ", sarja.get("name"), "|", sarja.get("slug"))
        return tulos
    tulos["liiga"] = liiga
    print("Liiga:", liiga.get("name"), "| slug", liiga.get("slug"))

    # 5. Liigan tulevat ottelut -> lähin
    ottelut = hae("events", {"sport": kiekko, "league": liiga["slug"], "status": "pending"},
                  "5_ottelut", avain=True) or []
    nyt = datetime.now(timezone.utc).isoformat()
    tulevat = sorted([o for o in ottelut if str(o.get("date", "")) > nyt], key=lambda o: o["date"])
    if not tulevat:
        print("Liigalle ei löytynyt tulevia otteluita")
        return tulos
    ottelu = tulevat[0]
    tulos["ottelu"] = f"{ottelu.get('home')} - {ottelu.get('away')} {ottelu.get('date')}"
    print("Testattava ottelu:", tulos["ottelu"], "| id", ottelu.get("id"))

    # 6. Kertoimet seuratuilta yhtiöiltä, jotka palvelu tuntee (enintään 30)
    pyydetyt = [nimi for osumat in loydetyt.values() for nimi in osumat][:30] or ["Unibet", "Bet365"]
    tulos["kertoimet"] = hae("odds", {"eventId": ottelu["id"], "bookmakers": ",".join(pyydetyt)},
                             "6_kertoimet", avain=True)
    return tulos


def yhteenveto(tulos):
    print()
    print("===== YHTEENVETO: odds-api.io =====")
    print("Seuratut yhtiöt palvelussa:",
          ", ".join(f"{k} ({', '.join(v)})" for k, v in tulos.get("palvelun_yhtiot", {}).items()) or "ei yhtään")
    print("Jääkiekon pelaajamarkkinat palvelussa:", "; ".join(tulos.get("pelaajamarkkinat", [])) or "ei yhtään")
    if not AVAIN:
        print("Liiga löytyi: ei tarkistettu (avain puuttuu)")
        return
    liiga = tulos.get("liiga")
    if not liiga:
        print("Liiga löytyi: ei")
        return
    print(f"Liiga löytyi: kyllä ({liiga.get('name')}, slug {liiga.get('slug')})")
    print("Testattu ottelu:", tulos.get("ottelu", "-"))
    kertoimet = tulos.get("kertoimet")
    if not kertoimet:
        print("Kertoimia ei saatu")
        return

    yhtiot = kertoimet.get("bookmakers") or {}
    print("Yhtiöt, joilta kertoimia (" + str(len(yhtiot)) + "):", ", ".join(sorted(yhtiot)))
    for seurattu in SEURATUT:
        osumat = [y for y in yhtiot if tiivis(seurattu) in tiivis(y)]
        print(f"  {seurattu:10} {'KYLLÄ' if osumat else 'ei'}")

    # Pelaajamarkkinat: nimestä tunnistetut tai rivit, joissa on label (pelaajan nimi)
    print("Pelaajamarkkinat yhtiöittäin:")
    esimerkit = []
    nimet = set()
    for yhtio, markkinalista in sorted(yhtiot.items()):
        maarat = {}
        for markkina in markkinalista or []:
            for rivi in markkina.get("odds") or []:
                if not (onko_pelaajamarkkina(markkina.get("name")) or rivi.get("label")):
                    continue
                maarat[markkina.get("name")] = maarat.get(markkina.get("name"), 0) + 1
                if rivi.get("label"):
                    nimet.add(rivi["label"])
                hinnat = {k: rivi[k] for k in ["over", "under", "odds", "yes", "no", "home", "away"] if k in rivi}
                if len(esimerkit) < 5:
                    esimerkit.append((rivi.get("label"), markkina.get("name"), rivi.get("hdp"), hinnat, yhtio))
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
    # Odottamaton vastauksen muoto ei saa kaataa testiä: raakadata on silti tallessa
    try:
        yhteenveto(aja())
    except (KeyError, TypeError, ValueError, AttributeError) as virhe:
        print("VIRHE: odottamaton vastauksen muoto:", piilota(repr(virhe)))
    print()
    print("Hakuja käytetty:", hakuja)
