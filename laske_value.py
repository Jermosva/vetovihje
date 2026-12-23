import json
import os
import requests
from datetime import date, datetime, timezone, timedelta

# Oman Poisson-mallin funktiot (poisson_malli.py samassa kansiossa)
from poisson_malli import maaliodotukset, malli_vanhentunut, todennakoisyydet, vasymyskorjaus

# ===== ASETUKSET =====
MAX_MARGINAALI = 10          # yhtiöt, joiden marginaali on tätä suurempi, eivät vaikuta "oikeaan" arvioon
MIN_VALUE = 3                # kerroinvertailun value vähintään 3 %
MAX_VALUE = 10               # tätä suurempi value on todennäköisesti virhe -> merkitään tarkistettavaksi
MIN_YHTIOT = 3               # "oikea" todennäköisyys vähintään 3 yhtiön perusteella
VERTAILUYHTIO = "Pinnacle"   # jos tämä yhtiö on mukana, sen arvio on "oikea"
MAX_POIKKEAMA = 0.05         # jos Pinnacle poikkeaa keskiarvosta yli 5 %-yksikköä, käytetään keskiarvoa
MAX_TUNNIT = 24              # vain seuraavan 24 tunnin ottelut
PANOS = 10                   # leikkieuroa per veto
KIRJANPITO = "kirjanpito.json"   # oikeat leikkirahavedot
VARJO = "varjo.json"             # kaikki ehdokkaat tilastoa varten
LIIGA_KAUSI = 2027              # liiga.fi:n kausitunnus (päättymisvuosi)
VERSIO = 10                      # 6 = Poisson-malli NHL:ään, 9 = NHL:n yli/alle ja tasoitus pois,
                                 # 10 = potenssimenetelmä, malli tarkistaa kerroinvertailun, kerroinkatto

# Yhtiöt, joilta paras kerroin saa tulla (nimet täsmälleen kuten tulosteessa)
KAYTETTAVAT_YHTIOT = [
    "Betsson",
    "Nordic Bet",
    "Unibet (FI)",
    "LeoVegas (FI)",
    "Veikkaus (FI)",
    "Coolbet",
    "William Hill",
    "888sport",
    "Tipico",
    "Marathon Bet",
    "Bet Victor",
    "1xBet",
]

# Yli/alle- ja tasoitusvedot lasketaan varsinaisen peliajan (60 min) mukaan.
# Niissä käytetään VAIN näitä yhtiöitä. Tarkista säännöt ja karsi lista!
YHTIOT_60MIN = [
    "Betsson",
    "Nordic Bet",
    "Unibet (FI)",
    "LeoVegas (FI)",
    "Veikkaus (FI)",
    "Coolbet",
    "888sport",
    "Tipico",
    "1xBet",
]

# Sarjat, joissa yli/alle ja tasoitus sisältävät yhtiöillä jatkoajan: niitä ei
# voi verrata 60 minuutin malliin, joten ne ohitetaan (888sport, 1xBet ym. NHL:ssä)
SARJAT_JATKOAIKA_MUKAAN = ["NHL"]

# Oma Poisson-malli (Liiga, SHL, NHL): kaikki vetotyypit
MALLIN_PAINO = 0.2       # yhdistetty arvio = 80 % markkina + 20 % malli
MALLI_MIN_VALUE = 4      # yhdistetyn arvion alaraja
MALLI_MAX_VALUE = 10     # tätä suurempi = epäilyttävä, ei kirjata
MALLI_MAX_POIKKEAMA = 0.08   # malli saa poiketa markkinasta enintään 8 %-yksikköä
# Kerroinvertailun veto kirjataan vain, jos malli ei ole yli 3 %-yksikköä markkinaa
# pessimistisempi (koskee sarjoja, joilla on malli). Näin väsymys, maalivahti ja xG
# estävät vedon, jonka markkinan keskiarvo yksin näyttäisi hyvältä.
MALLI_TUKI_RAJA = 0.03
# Voittaja- ja 1X2-vetoja yli tämän kertoimen ei kirjata: isoissa kertoimissa ei ole
# toistaiseksi näkynyt arvoa (varjossa 16 vetoa alle 20 %:n todennäköisyydellä, 0 osumaa)
MAX_KERROIN_VOITTAJA = 5.0

# Kerroinpalvelun nimi -> malliin tallennettu nimi (liiga.fi / shl.se), sarjoittain
MALLIN_NIMET = {
    "Liiga": {
        "Kiekko-Espoo": "K-Espoo",
    },
    "SHL": {
        "Luleå HF": "Luleå Hockey",
        "Örebro HK": "Örebro Hockey",
        "IF Björklöven": "Björklöven",
    },
    "NHL": {
        "St Louis Blues": "St. Louis Blues",
    },
}

# Luetaan mallit: {"Liiga": {...}, "SHL": {...}, "NHL": {...}}
if os.path.exists("poisson.json"):
    with open("poisson.json", "r", encoding="utf-8") as tiedosto:
        PMALLIT = json.load(tiedosto)
    for sarja in PMALLIT:
        if malli_vanhentunut(PMALLIT[sarja]):
            print("VAROITUS:", sarja, "- joukkuemalli on vanhentunut, vetoja ei kirjata")
else:
    PMALLIT = {}

loydetyt = []     # vedot, jotka ylittävät rajat -> oikeaan kirjanpitoon
ehdokkaat = []    # kaikki positiiviset valuet -> varjokirjanpitoon
nykyiset = {}     # (ottelun id, vetotyyppi, valinta) -> markkinan todennäköisyys nyt
valimuisti = {}   # liiga.fi:n otteluohjelma ja kokoonpanot haetaan vain kerran per ajo
odotukset = {}    # ottelun id -> mallin odotetut maalit (koti, vieras) tai None

# ===== FUNKTIOT =====
def markkinan_tyyppi(markkina, ottelu):
    vaihtoehdot = markkina["outcomes"]

    if markkina["key"] == "h2h":
        if len(vaihtoehdot) == 3:
            return "1X2"
        return "Voittaja"

    if markkina["key"] == "totals":
        return "Yli/alle " + str(vaihtoehdot[0]["point"])

    if markkina["key"] == "spreads":
        # Nimetään kotijoukkueen tasoituksen mukaan, esim. "Tasoitus koti -1.5"
        for v in vaihtoehdot:
            if v["name"] == ottelu["home_team"]:
                return "Tasoitus koti " + str(v["point"])

    # Tuntematon markkina: ei käytetä
    return None


def reilut_todennakoisyydet(vaihtoehdot):
    # Marginaalin poisto potenssimenetelmällä: todennäköisyys = (1/kerroin)^k, jossa k
    # valitaan niin, että todennäköisyydet summautuvat yhteen. Vetoyhtiöt laittavat
    # marginaalin painottuneesti altavastaajiin, ja tasan jakaminen arvioi niiden
    # todennäköisyyden liian suureksi (näennäistä valueta isoihin kertoimiin).
    summa = 0
    for v in vaihtoehdot:
        summa = summa + 1 / v["price"]

    # Puolitushaku: k väliltä 0,5–3, jolla Σ (1/kerroin)^k = 1
    alku, loppu = 0.5, 3.0
    for _ in range(60):
        k = (alku + loppu) / 2
        if sum((1 / v["price"]) ** k for v in vaihtoehdot) > 1:
            alku = k            # summa liian suuri -> isompi k pienentää sitä
        else:
            loppu = k
    k = (alku + loppu) / 2

    potenssit = {v["name"]: (1 / v["price"]) ** k for v in vaihtoehdot}
    yhteensa = sum(potenssit.values())
    reilut = {nimi: arvo / yhteensa for nimi, arvo in potenssit.items()}

    marginaali = (summa - 1) * 100
    return reilut, marginaali

def aloittaja_id(pelaajat):
    # Aloittava maalivahti = maalivahti, jonka "line" on 1
    for pelaaja in pelaajat:
        if pelaaja.get("role") == "GOALIE" and pelaaja.get("line") == 1:
            return pelaaja["id"]
    return None


def liigan_aloittajat(ottelu, m_koti, m_vieras):
    # Palauttaa (kotivahdin id, vierasvahdin id) liiga.fi:n kokoonpanosta,
    # tai None, jos kokoonpanoa ei ole vielä julkaistu.
    if ottelu["id"] in valimuisti:
        return valimuisti[ottelu["id"]]

    if "ohjelma" not in valimuisti:
        osoite = ("https://liiga.fi/api/v2/schedule?tournament=runkosarja&season="
                  + str(LIIGA_KAUSI))
        vastaus = requests.get(osoite)
        valimuisti["ohjelma"] = vastaus.json() if vastaus.status_code == 200 else []

    tulos = None
    for peli in valimuisti["ohjelma"]:
        if peli["homeTeamName"] != m_koti or peli["awayTeamName"] != m_vieras:
            continue
        if peli["start"][:10] != ottelu["commence_time"][:10]:
            continue

        osoite = "https://liiga.fi/api/v2/games/" + str(peli["season"]) + "/" + str(peli["id"])
        vastaus = requests.get(osoite)
        if vastaus.status_code == 200:
            data = vastaus.json()
            koti = aloittaja_id(data.get("homeTeamPlayers", []))
            vieras = aloittaja_id(data.get("awayTeamPlayers", []))
            if koti is not None and vieras is not None:
                tulos = (koti, vieras)
        break

    valimuisti[ottelu["id"]] = tulos
    return tulos


def mallin_odotukset(ottelu):
    # Joukkueiden odotetut maalit (60 min) ottelussa: (koti, vieras).
    # None = malli ei osaa arvioida. Lasketaan kerran per ottelu (tulosteet vain kerran).
    if ottelu["id"] not in odotukset:
        odotukset[ottelu["id"]] = laske_odotukset(ottelu)
    return odotukset[ottelu["id"]]


def laske_odotukset(ottelu):
    sarja = ottelu["sport_title"]
    if sarja not in PMALLIT:
        return None
    pmalli = PMALLIT[sarja]
    # Vanhentunut malli antaisi uskottavan näköisiä mutta vääriä arvioita. Sarja jää listaan, joten myös
    # kerroinvertailun vedot estetään ("malli_ei_tiedossa")
    if malli_vanhentunut(pmalli):
        return None
    nimet = MALLIN_NIMET.get(sarja, {})

    koti = ottelu["home_team"]
    vieras = ottelu["away_team"]
    m_koti = nimet.get(koti, koti)
    m_vieras = nimet.get(vieras, vieras)

    # Jos joukkuetta ei löydy mallista, ei arvata. Tulostetaan, jotta puuttuva
    # nimimuunnos huomataan heti.
    if m_koti not in pmalli["hyok"] or m_vieras not in pmalli["hyok"]:
        print("    (malli ei tunne joukkuetta:", m_koti, "/", m_vieras, ")")
        return None

    lk, lv = maaliodotukset(pmalli, m_koti, m_vieras)

    # Väsymys: pelasiko joukkue ottelupäivää edeltävänä päivänä?
    alkaa = datetime.fromisoformat(ottelu["commence_time"].replace("Z", "+00:00"))
    # Pelipäivä Pohjois-Amerikan aikaan: UTC miinus 6 tuntia. NHL-peli, joka alkaa
    # klo 00.30 UTC, on siellä vielä edellistä päivää. Liigaan ja SHL:ään tämä
    # ei vaikuta, koska niiden pelit alkavat iltapäivällä UTC-aikaa.
    pelipaiva = (alkaa - timedelta(hours=6)).date()
    eilen = (pelipaiva - timedelta(days=1)).isoformat()
    viimeisimmat = pmalli.get("viimeisin_peli", {})
    koti_eilen = viimeisimmat.get(m_koti) == eilen
    vieras_eilen = viimeisimmat.get(m_vieras) == eilen
    lk, lv = vasymyskorjaus(lk, lv, koti_eilen, vieras_eilen, pmalli.get("vasymys", 0))

    if koti_eilen or vieras_eilen:
        print("    (väsymyskorjaus:", m_koti if koti_eilen else "", m_vieras if vieras_eilen else "",
              "pelasi eilen)")

    # Maalivahdit: jos sarjalla on maalivahtien tasot, aloittajat on oltava tiedossa
    mv_paino = pmalli.get("mv_paino", 0)
    if mv_paino > 0:
        aloittajat = liigan_aloittajat(ottelu, m_koti, m_vieras)
        if aloittajat is None:
            print("    (aloittajat eivät vielä tiedossa: ei mallin vetoa)")
            return None
        tasot = pmalli.get("mv_tasot", {})
        koti_taso = tasot.get(str(aloittajat[0]), 0)    # tuntematon vahti = keskitaso
        vieras_taso = tasot.get(str(aloittajat[1]), 0)
        lk *= 1 - mv_paino * vieras_taso
        lv *= 1 - mv_paino * koti_taso
        print(f"    (maalivahdit: koti {koti_taso:+.3f}, vieras {vieras_taso:+.3f})")
    return lk, lv


def mallin_arviot(ottelu, tyyppi):
    # Palauttaa mallin todennäköisyydet tämän vetotyypin vaihtoehdoille,
    # esim. {"Ilves": 0.55, "Sport": 0.45}. None = malli ei osaa arvioida.
    maalit = mallin_odotukset(ottelu)
    if maalit is None:
        return None
    lk, lv = maalit
    koti = ottelu["home_team"]
    vieras = ottelu["away_team"]
    t = todennakoisyydet(lk, lv, PMALLIT[ottelu["sport_title"]]["tasapelikerroin"])
    jakauma = t["jakauma"]

    if tyyppi == "Voittaja":
        return {koti: t["koti_voittaja"], vieras: 1 - t["koti_voittaja"]}

    if tyyppi == "1X2":
        return {koti: t["koti60"], vieras: t["vieras60"], "Draw": t["tasan"]}

    if tyyppi.startswith("Yli/alle"):
        raja = float(tyyppi.split(" ")[1])
        yli = sum(tn for (k, v), tn in jakauma.items() if k + v > raja)
        ali = sum(tn for (k, v), tn in jakauma.items() if k + v < raja)
        # Tasan rajalla = panos palautetaan, joten se jätetään pois
        return {"Over": yli / (yli + ali), "Under": ali / (yli + ali)}

    if tyyppi.startswith("Tasoitus"):
        raja = float(tyyppi.split(" ")[2])     # kotijoukkueen tasoitus
        koti_ok = sum(tn for (k, v), tn in jakauma.items() if k + raja - v > 0)
        vieras_ok = sum(tn for (k, v), tn in jakauma.items() if k + raja - v < 0)
        return {koti: koti_ok / (koti_ok + vieras_ok),
                vieras: vieras_ok / (koti_ok + vieras_ok)}

    return None


def tee_veto(ottelu, tyyppi, valinta, kerroin, yhtio, value, lahde,
             markkina_tn=None, malli_tn=None, esto=None):
    veto = {
        "sarja": ottelu["sport_title"],
        "id": ottelu["id"],
        "alkaa": ottelu["commence_time"],
        "ottelu": ottelu["home_team"] + " - " + ottelu["away_team"],
        "tyyppi": tyyppi,
        "valinta": valinta,
        "kerroin": kerroin,
        "yhtio": yhtio,
        "value": round(value, 1),
        "lahde": lahde,
        # Korjausten rajojen testaamista varten (versio 10)
        "markkina_tn": None if markkina_tn is None else round(markkina_tn, 4),
        "malli_tn": None if malli_tn is None else round(malli_tn, 4),
        "esto": esto,           # miksi ei kirjattu oikeaan kirjanpitoon (None = ei estoa)
    }
    # Mallin odotetut maalit (60 min) sivulle, jos malli osaa arvioida ottelun
    maalit = mallin_odotukset(ottelu)
    if maalit is not None:
        veto["odotetut"] = [round(maalit[0], 2), round(maalit[1], 2)]
    return veto

def paivita_clv(vedot):
    # CLV = kuinka hyvä saamamme kerroin on markkinan UUSIMMAN arvion mukaan.
    # Päivitetään vain avoimet vedot, joiden ottelu on yhä tulossa.
    # Viimeisin päivitys ennen pelin alkua jää voimaan.
    paivitettyja = 0
    for veto in vedot:
        if veto["tila"] != "avoin":
            continue
        avain = (veto["id"], veto["tyyppi"], veto["valinta"])
        if avain not in nykyiset:
            continue        # ottelu jo alkanut tai valintaa ei löydy enää

        tn_nyt = nykyiset[avain]
        veto["reilu_nyt"] = round(tn_nyt, 4)
        veto["clv"] = round((tn_nyt * veto["kerroin"] - 1) * 100, 1)
        veto["clv_aika"] = nyt.isoformat()
        paivitettyja += 1
    return paivitettyja


# ===== OTTELUIDEN KÄSITTELY =====
with open("ottelut.json", "r", encoding="utf-8") as tiedosto:
    ottelut = json.load(tiedosto)

# Nykyhetki UTC-aikana ja raja MAX_TUNNIT päähän
nyt = datetime.now(timezone.utc)
aikaraja = nyt + timedelta(hours=MAX_TUNNIT)

for ottelu in ottelut:
    alkaa = datetime.fromisoformat(ottelu["commence_time"].replace("Z", "+00:00"))

    # Ohitetaan jo alkaneet ja liian kaukana olevat ottelut
    if alkaa < nyt or alkaa > aikaraja:
        continue

    print()
    aika_fi = alkaa.astimezone().strftime("%d.%m. klo %H:%M")
    print("[" + ottelu["sport_title"] + "]", ottelu["home_team"], "vs", ottelu["away_team"], "|", aika_fi)

    # Kerätään saman vetotyypin markkinat samaan ryhmään:
    # tyyppi -> lista pareja (yhtiön nimi, vaihtoehdot)
    ryhmat = {}
    for yhtio in ottelu["bookmakers"]:
        for markkina in yhtio["markets"]:
            tyyppi = markkinan_tyyppi(markkina, ottelu)
            if tyyppi is None:
                continue
            if tyyppi not in ryhmat:
                ryhmat[tyyppi] = []
            ryhmat[tyyppi].append((yhtio["title"], markkina["outcomes"]))

    for tyyppi in ryhmat:
        reilut = {}
        parhaat = {}
        parhaan_yhtio = {}
        vertailu = None
        vaatii_60min = tyyppi.startswith("Yli/alle") or tyyppi.startswith("Tasoitus")
        if vaatii_60min and ottelu["sport_title"] in SARJAT_JATKOAIKA_MUKAAN:
            continue

        for yhtio_nimi, vaihtoehdot in ryhmat[tyyppi]:
            # Ohitetaan yhtiöt, joiden säännöt voivat sisältää jatkoajan
            if vaatii_60min and yhtio_nimi not in YHTIOT_60MIN:
                continue
            yhtion_reilut, marginaali = reilut_todennakoisyydet(vaihtoehdot)

            if yhtio_nimi == VERTAILUYHTIO:
                vertailu = yhtion_reilut

            for v in vaihtoehdot:
                nimi = v["name"]

                # Paras kerroin vain yhtiöiltä, joita voi oikeasti käyttää
                if yhtio_nimi in KAYTETTAVAT_YHTIOT:
                    if nimi not in parhaat or v["price"] > parhaat[nimi]:
                        parhaat[nimi] = v["price"]
                        parhaan_yhtio[nimi] = yhtio_nimi

                # "Oikeaan" arvioon kaikki pienen marginaalin yhtiöt
                if marginaali <= MAX_MARGINAALI:
                    if nimi not in reilut:
                        reilut[nimi] = []
                    reilut[nimi].append(yhtion_reilut[nimi])

        # Mallin arviot lasketaan ennen kerroinvertailua, jotta malli voi tarkistaa
        # myös kerroinvertailun vedot (None = malli ei osaa arvioida)
        arviot = mallin_arviot(ottelu, tyyppi)
        sarjalla_malli = ottelu["sport_title"] in PMALLIT
        voittajatyyppi = tyyppi in ["Voittaja", "1X2"]

        # --- Kerroinvertailu ---
        markkinan_tn = {}   # vaihtoehto -> markkinan reilu todennäköisyys

        for nimi in parhaat:
            if nimi not in reilut:
                continue

            yhtioita = len(reilut[nimi])

            # Pinnacle voittaa, jos se on mukana. Muuten keskiarvo.
            if vertailu is not None:
                oikea = vertailu[nimi]
                lahde = "Pinnacle"
                # Jos Pinnacle on yksin eri mieltä kuin muut, käytetään keskiarvoa
                keskiarvo = sum(reilut[nimi]) / yhtioita
                if abs(oikea - keskiarvo) > MAX_POIKKEAMA:
                    oikea = keskiarvo
                    lahde = "keskiarvo (Pinnacle poikkesi)"
            else:
                oikea = sum(reilut[nimi]) / yhtioita
                lahde = "keskiarvo"

            markkinan_tn[nimi] = oikea
            nykyiset[(ottelu["id"], tyyppi, nimi)] = oikea

            paras = parhaat[nimi]
            value = (oikea * paras - 1) * 100

            # Riittävän luotettava: Pinnacle mukana TAI tarpeeksi monta yhtiötä
            luotettava = (vertailu is not None) or (yhtioita >= MIN_YHTIOT)

            # Estääkö jokin vedon kirjaamisen oikeaan kirjanpitoon?
            malli_tn = arviot.get(nimi) if arviot is not None else None
            esto = None
            if sarjalla_malli and malli_tn is None:
                esto = "malli_ei_tiedossa"
            elif sarjalla_malli and malli_tn < oikea - MALLI_TUKI_RAJA:
                esto = "malli_ei_tue"
            elif voittajatyyppi and paras > MAX_KERROIN_VOITTAJA:
                esto = "kerroinkatto"

            merkki = ""
            if value >= MIN_VALUE and luotettava:
                if value > MAX_VALUE:
                    merkki = "  <-- TARKISTA (liian hyvä?)"
                elif esto == "malli_ei_tiedossa":
                    merkki = "  <-- EI KIRJATA (malli ei vielä tiedossa)"
                elif esto == "malli_ei_tue":
                    merkki = f"  <-- EI KIRJATA (malli ei tue: {malli_tn * 100:.1f} %)"
                elif esto == "kerroinkatto":
                    merkki = "  <-- EI KIRJATA (kerroinkatto)"
                else:
                    merkki = "  <-- VALUE"
                    loydetyt.append(tee_veto(ottelu, tyyppi, nimi, paras, parhaan_yhtio[nimi],
                                             value, lahde, oikea, malli_tn, esto))

            # Varjokirjanpitoon kaikki positiiviset (myös yli 10 % ja estetyt, analyysiä varten)
            if value > 0 and luotettava:
                ehdokkaat.append(tee_veto(ottelu, tyyppi, nimi, paras, parhaan_yhtio[nimi],
                                          value, lahde, oikea, malli_tn, esto))

            print("   ", tyyppi, "|", nimi,
                  "| oikea", round(oikea * 100, 1), "%", "(" + lahde + ")",
                  "| paras", paras, "(" + parhaan_yhtio[nimi] + ")",
                  "| value", round(value, 1), "%",
                  "| yhtiöitä", yhtioita,
                  merkki)

        # --- Oma Poisson-malli: Liiga, SHL ja NHL ---
        if arviot is not None:
            for nimi in parhaat:
                # Tarvitaan sekä mallin että markkinan arvio
                if nimi not in arviot or nimi not in markkinan_tn:
                    continue

                malli_tn = arviot[nimi]
                markkina_tn = markkinan_tn[nimi]
                yhdistetty = (1 - MALLIN_PAINO) * markkina_tn + MALLIN_PAINO * malli_tn

                paras = parhaat[nimi]
                malli_value = (yhdistetty * paras - 1) * 100
                esto = "kerroinkatto" if voittajatyyppi and paras > MAX_KERROIN_VOITTAJA else None

                merkki = ""
                if abs(malli_tn - markkina_tn) > MALLI_MAX_POIKKEAMA:
                    # Malli ei näe kokoonpanoja eikä kesän siirtoja: iso ero = mallin sokea piste
                    merkki = "  <-- OHITETAAN (malli liian eri mieltä kuin markkina)"
                elif malli_value > MALLI_MAX_VALUE:
                    merkki = "  <-- TARKISTA (malli ja markkina liian eri mieltä)"
                elif malli_value >= MALLI_MIN_VALUE and esto == "kerroinkatto":
                    merkki = "  <-- EI KIRJATA (kerroinkatto)"
                elif malli_value >= MALLI_MIN_VALUE:
                    merkki = "  <-- MALLIN YLIKERROIN"
                    loydetyt.append(tee_veto(ottelu, tyyppi, nimi, paras, parhaan_yhtio[nimi],
                                             malli_value, "Poisson-malli", markkina_tn, malli_tn, esto))

                if malli_value > 0:
                    ehdokkaat.append(tee_veto(ottelu, tyyppi, nimi, paras, parhaan_yhtio[nimi],
                                              malli_value, "Poisson-malli", markkina_tn, malli_tn, esto))

                print("    MALLI", tyyppi, "|", nimi,
                      "| markkina", round(markkina_tn * 100, 1), "%",
                      "| malli", round(malli_tn * 100, 1), "%",
                      "| yhdistetty", round(yhdistetty * 100, 1), "%",
                      "| paras", paras, "(" + parhaan_yhtio[nimi] + ")",
                      "| value", round(malli_value, 1), "%",
                      merkki)


# ===== YHTEENVETO =====
print()
print("===== PÄIVÄN VALUE-VEDOT =====")

if len(loydetyt) == 0:
    print("Ei value-vetoja näillä rajoilla.")
else:
    for veto in loydetyt:
        print("[" + veto["sarja"] + "]", veto["ottelu"], "|", veto["tyyppi"], veto["valinta"],
              "@", veto["kerroin"], "(" + veto["yhtio"] + ")",
              "| value", veto["value"], "% |", veto["lahde"])


# ===== OIKEA KIRJANPITO =====
# Valitaan jokaisesta ottelusta veto, jolla on suurin value
parhaat_vedot = {}   # ottelun id -> veto
for veto in loydetyt:
    oid = veto["id"]
    if oid not in parhaat_vedot or veto["value"] > parhaat_vedot[oid]["value"]:
        parhaat_vedot[oid] = veto

if os.path.exists(KIRJANPITO):
    with open(KIRJANPITO, "r", encoding="utf-8") as tiedosto:
        kirjanpito = json.load(tiedosto)
else:
    kirjanpito = []

clv_kirjanpito = paivita_clv(kirjanpito)

kirjatut = []
for rivi in kirjanpito:
    kirjatut.append(rivi["id"])

uusia = 0
for oid in parhaat_vedot:
    if oid in kirjatut:
        continue          # tämä ottelu on jo kirjattu

    veto = parhaat_vedot[oid]
    veto["pvm"] = str(date.today())
    veto["panos"] = PANOS
    veto["tila"] = "avoin"            # myöhemmin: osui / ei osunut / mitätöity
    veto["versio"] = VERSIO
    kirjanpito.append(veto)
    uusia += 1

with open(KIRJANPITO, "w", encoding="utf-8") as tiedosto:
    json.dump(kirjanpito, tiedosto, ensure_ascii=False, indent=2)

print()
print("Kirjanpitoon lisätty", uusia, "uutta vetoa. Yhteensä", len(kirjanpito), "vetoa.")


# ===== VARJOKIRJANPITO =====
if os.path.exists(VARJO):
    with open(VARJO, "r", encoding="utf-8") as tiedosto:
        varjo = json.load(tiedosto)
else:
    varjo = []
clv_varjo = paivita_clv(varjo)

# set = joukko, jossa sama arvo voi olla vain kerran
avaimet = set()
for rivi in varjo:
    avaimet.add(rivi["id"] + rivi["tyyppi"] + rivi["valinta"] + rivi["lahde"])

uusia_varjo = 0
for ehdokas in ehdokkaat:
    avain = ehdokas["id"] + ehdokas["tyyppi"] + ehdokas["valinta"] + ehdokas["lahde"]
    if avain in avaimet:
        continue            # sama ehdokas on jo kirjattu aiemmalla ajolla
    ehdokas["pvm"] = str(date.today())
    ehdokas["panos"] = PANOS
    ehdokas["tila"] = "avoin"
    ehdokas["versio"] = VERSIO
    varjo.append(ehdokas)
    avaimet.add(avain)
    uusia_varjo += 1

with open(VARJO, "w", encoding="utf-8") as tiedosto:
    json.dump(varjo, tiedosto, ensure_ascii=False, indent=2)

print("Varjokirjanpitoon lisätty", uusia_varjo, "ehdokasta. Yhteensä", len(varjo), ".")

# ===== CLV-YHTEENVETO =====
print()
print("CLV päivitetty: kirjanpito", clv_kirjanpito, "| varjo", clv_varjo)

clv_ryhmat = {}   # menetelmä -> lista CLV-arvoja
for rivi in varjo:
    if "clv" not in rivi:
        continue
    nimi = "Poisson-malli" if rivi["lahde"] == "Poisson-malli" else "Kerroinvertailu"
    if nimi not in clv_ryhmat:
        clv_ryhmat[nimi] = []
    clv_ryhmat[nimi].append(rivi["clv"])

for nimi in clv_ryhmat:
    lista = clv_ryhmat[nimi]
    print("  Keskimääräinen CLV,", nimi + ":", round(sum(lista) / len(lista), 1),
          "% (" + str(len(lista)), "vetoa)")