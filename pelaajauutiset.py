from datetime import datetime

from pelaajamalli import pelaajan_kertoimet, vertailunimi

# Poissaolotiedot (loukkaantuneet, sairaat, pelikiellossa olevat) NHL-ennusteiden rinnalle.
# Tieto on vain sanallinen varoitus: todennäköisyyksiä ei muuteta, koska vaikutuksen suuruutta
# ei ole mitattu. Merkinnät tallennetaan varjokirjanpitoon, jotta vaikutus voidaan mitata myöhemmin.
#
# Lähde on ESPN:n julkinen mutta dokumentoimaton rajapinta (ei joukkueen oma tiedote). Koko sarjan
# lista tulee yhdellä haulla. Muoto voi muuttua: tuntematon vastaus = "ei tarkistettu", ei koskaan
# "ei poissaoloja". Vain tosiasiat (tila, syy, aika) tallennetaan, ei uutistekstejä.

# ===== ASETUKSET =====
# POIS PÄÄLTÄ: lista sisältää nimettyjen pelaajien terveystietoja, ja rajapinnan käyttöehdot ovat
# tarkistamatta. Käyttöönotto on erillinen päätös (ks. docs/kayttoonotto.md).
POISSAOLOT_KAYTOSSA = False
POISSAOLOT_OSOITE = "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/injuries"
LAHDE = {"nimi": "ESPN", "osoite": "https://www.espn.com/nhl/injuries",
         "luotettavuus": "toimituksen ylläpitämä lista, ei joukkueen oma tiedote"}


def julkaisuaika(teksti):
    # Kelvollinen ISO-aika sellaisenaan, muuten None
    try:
        datetime.fromisoformat(teksti.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return teksti


def lue_poissaolot(data):
    # -> [(joukkueen nimi, [{"nimi", "tila", "syy", "julkaistu"}])]. None = vastausta ei tunnistettu.
    # Koko sarjan tyhjä lista on kauden aikana epäuskottava, joten sekin on None.
    try:
        joukkueet = []
        for joukkue in data["injuries"]:
            pelaajat = [{"nimi": rivi["athlete"]["displayName"], "tila": rivi["status"],
                         "syy": (rivi.get("details") or {}).get("type"),
                         "julkaistu": julkaisuaika(rivi.get("date"))} for rivi in joukkue["injuries"]]
            joukkueet.append((joukkue["displayName"], pelaajat))
    except (KeyError, TypeError, AttributeError):
        return None
    return joukkueet if any(pelaajat for _, pelaajat in joukkueet) else None


def lisaa_poissaolot(ennusteet, data, samat, nyt):
    # Lisää ennusteisiin lähteen, otteluihin joukkueiden poissaolot [koti, vieras] ja pelaajalle
    # oman merkinnän. samat = joukkuenimien vertailu. Palauttaa False, jos tietoja ei saatu.
    # Joukkueen poissaolot: [] = tarkistettu, ei merkintöjä. None = joukkuetta ei tarkistettu.
    joukkueet = lue_poissaolot(data) if POISSAOLOT_KAYTOSSA else None
    if joukkueet is None:
        return False
    ennusteet["poissaololahde"] = dict(LAHDE, tarkistettu=nyt.isoformat(timespec="seconds"))
    for ottelu in ennusteet["ottelut"]:
        ottelu["poissaolot"] = []
        for i, nimi in enumerate([ottelu["koti"], ottelu["vieras"]]):
            listat = [pelaajat for muu, pelaajat in joukkueet if samat(nimi, muu)]
            if len(listat) != 1:
                # Joukkue puuttuu vastauksesta (tai nimi ei ole yksiselitteinen): ei tiedetä mitään
                ottelu["poissaolot"].append(None)
                continue
            poissa = listat[0]
            ottelu["poissaolot"].append(poissa)
            merkinnat = {vertailunimi(p["nimi"]): p for p in poissa}
            omat = [p for p in ottelu["pelaajat"] if p["joukkue"] == nimi]
            omat_nimet = {vertailunimi(p["nimi"]) for p in omat}
            pohja = (ottelu.get("oletettu_pohja") or [None, None])[i]
            for pelaaja in omat:
                merkinta = pelaajan_kertoimet(merkinnat, pelaaja["nimi"], omat_nimet)
                if merkinta:
                    # Pelaaja on oletetussa kokoonpanossa, eli hän pelasi pohjana olevan pelin. Sitä
                    # vanhempi merkintä on ristiriidassa pelaamisen kanssa ja todennäköisesti vanhentunut.
                    ristiriita = bool(merkinta["julkaistu"] and pohja and merkinta["julkaistu"][:10] < pohja[:10])
                    pelaaja["poissaolo"] = dict(merkinta, ristiriita=ristiriita)
    return True
