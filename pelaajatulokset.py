import json
import math
import os
import sys
import time
from datetime import datetime, timezone

import requests

from hae_maalivahdit import TAUKO, lue, pelaajarivit

# Ratkaisee pelaajavedot (pelaajavedot.json) ja pelaajien varjokirjanpidon
# (pelaajavarjo.json) Liigan ottelutiedoista. Sääntö: jatkoaika mukaan,
# voittolaukaukset ja hylätyt maalit ei (hoituu hae_maalivahdit.py:n pelaajarivit-funktiolla).

PELAAJAVEDOT = "pelaajavedot.json"           # sivu kirjoittaa, täällä vain luetaan
TULOKSET = "pelaajavedot_tulokset.json"      # vain tämä tiedosto kirjoittaa
VARJO = "pelaajavarjo.json"
PELAAJADATA = "liiga_pelaajat.json"          # jo haetut pelit (hae_maalivahdit.py)
TYYPIT = ["maalit", "syotot", "pisteet", "laukaukset", "yvpisteet"]
VAIN_NHL = ("laukaukset", "yvpisteet")
NHL_PELAAJADATA = "nhl_pelaajat.json"        # ylivoimapisteet: ottelupöytäkirjassa ei ole ylivoimasyöttöjä
NHL_ETULIITE = "NHL_"                        # NHL-ottelun avain: "NHL_2026020500"
# Varjon ennusterivin sarakkeet id:n jälkeen, kun pelillä ei ole omaa "sarakkeet"-kenttää (vanhat rivit)
PERUS_SARAKKEET = ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2"]

# Jokainen peli haetaan korkeintaan kerran ajon aikana: avain -> tilasto tai None
valimuisti = {}
tiedoston_pelit = None     # liiga_pelaajat.json:n pelit, luetaan vasta kun tarvitaan


def tilasto_riveista(rivit):
    # pelaajarivit-muoto: [id, puoli, pelipaikka, rooli, ketju, maalit, syötöt, yv-pisteet]
    return {rivi[0]: (rivi[5], rivi[6]) for rivi in rivit}


def tiedostosta(avain):
    global tiedoston_pelit
    if tiedoston_pelit is None:
        try:
            tiedoston_pelit = lue(PELAAJADATA, {"pelit": {}})["pelit"]
        except ValueError:
            print("VIRHE:", PELAAJADATA, "ei ole kelvollista JSONia, haetaan pelit verkosta")
            tiedoston_pelit = {}

    peli = tiedoston_pelit.get(avain)
    if peli is None:
        return None            # ei tiedostossa: haetaan verkosta
    # Molempien joukkueiden kokoonpano pitää olla, muuten vedot mitätöityisivät väärin
    puolet = {rivi[1] for rivi in peli["pelaajat"]}
    if "K" not in puolet or "V" not in puolet:
        return None            # kokoonpano puuttuu: kokeillaan verkosta
    return tilasto_riveista(peli["pelaajat"])


def verkosta(avain):
    # "2027_2701458" -> kausi 2027, peli 2701458
    kausi, peli_id = avain.split("_")
    osoite = "https://liiga.fi/api/v2/games/" + kausi + "/" + peli_id
    try:
        vastaus = requests.get(osoite, timeout=30)
        time.sleep(TAUKO)
        if vastaus.status_code != 200:
            print("VIRHE: peli", avain, vastaus.status_code)
            return None
        data = vastaus.json()
        if not data["game"]["ended"]:
            return None        # peli kesken tai ei vielä alkanut
    except (requests.RequestException, ValueError, KeyError) as virhe:
        # Verkkovirhe ei saa kaataa ajoa: yritetään uudestaan seuraavalla kerralla
        print("VIRHE: peli", avain, virhe)
        return None

    koti, _, _ = pelaajarivit(data, "K", {})
    vieras, _, _ = pelaajarivit(data, "V", {})
    if not koti or not vieras:
        # Ilman kokoonpanoa kaikki vedot mitätöityisivät väärin, joten odotetaan
        print("VAROITUS: peli", avain, "on päättynyt, mutta kokoonpano puuttuu")
        return None
    return tilasto_riveista(koti + vieras)


def nhl_verkosta(avain):
    # NHL:n ottelupöytäkirja -> {pelaaja_id: (maalit, syötöt, laukaukset)}. Jatkoaika on mukana,
    # voittolaukauskisa ei. Pelaaja ilman peliaikaa ei ole pelannut: veto mitätöityy.
    osoite = "https://api-web.nhle.com/v1/gamecenter/" + avain[len(NHL_ETULIITE):] + "/boxscore"
    try:
        vastaus = requests.get(osoite, timeout=30)
        time.sleep(TAUKO)
        if vastaus.status_code != 200:
            print("VIRHE: peli", avain, vastaus.status_code)
            return None
        data = vastaus.json()
        if data["gameState"] not in ["OFF", "FINAL"]:
            return None
        tilasto = {}
        for puoli in ["homeTeam", "awayTeam"]:
            joukkue = data["playerByGameStats"][puoli]
            pelaajat = [p for p in joukkue["forwards"] + joukkue["defense"] if p["toi"] != "00:00"]
            if not pelaajat:
                print("VAROITUS: peli", avain, "on päättynyt, mutta pelaajat puuttuvat")
                return None
            for p in pelaajat:
                tilasto[p["playerId"]] = (p["goals"], p["assists"], p["sog"])
        return tilasto
    except (requests.RequestException, ValueError, KeyError, TypeError) as virhe:
        print("VIRHE: peli", avain, repr(virhe))
        return None


def nhl_ylivoimapisteet(avain, pelaaja_id):
    # None = peliä ei ole vielä haettu (nhl_paivitys.py). Pelaajarivin kentät: nhl_pelaajamalli.lisaa_pelit
    if NHL_PELAAJADATA not in valimuisti:
        valimuisti[NHL_PELAAJADATA] = lue(NHL_PELAAJADATA, {"pelit": {}})["pelit"]
    peli = valimuisti[NHL_PELAAJADATA].get(avain[len(NHL_ETULIITE):])
    return next((r[7] for r in peli["pelaajat"] if r[0] == pelaaja_id), None) if peli else None


def pelin_tilasto(avain):
    # None = peli ei ole päättynyt (tai tietoja ei saatu).
    # Muuten {pelaaja_id: (maalit, syötöt)} kaikille kokoonpanon kenttäpelaajille
    # (NHL:ssä lisäksi laukaukset).
    if avain not in valimuisti:
        if avain.startswith(NHL_ETULIITE):
            tilasto = nhl_verkosta(avain)
        else:
            tilasto = tiedostosta(avain)
            if tilasto is None:
                tilasto = verkosta(avain)
        valimuisti[avain] = tilasto
    return valimuisti[avain]


def tulevaisuudessa(pvm):
    # Suomen pelipäivä on aina sama tai myöhempi kuin UTC-päivä, joten jos pvm on
    # UTC-päivää myöhäisempi, peli ei ole voinut vielä alkaa (ei turhia hakuja)
    return pvm > datetime.now(timezone.utc).strftime("%Y-%m-%d")


def tallenna_peleittain(tiedosto, pelit):
    # Yksi peli per rivi (kuten liiga_pelaajat.json): git-muutokset pysyvät selkeinä
    rivit = []
    for avain in sorted(pelit):
        rivit.append(json.dumps(avain) + ": " + json.dumps(pelit[avain], ensure_ascii=False))
    with open(tiedosto, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(rivit) + "\n}\n")


def ilmoita_korjauksista(vedot, tulokset):
    # Liiga voi korjata tilastoa vedon ratkaisun jälkeen. Yhtiö päättää itse, muuttuuko sen maksu, joten
    # kirjanpitoa ei muuteta: ajo vain kertoo, mitkä vedot kannattaa tarkistaa.
    for veto in vedot:
        tulos = tulokset.get(veto["id"])
        if not tulos or tulos["toteuma"] is None or veto["avain"].startswith(NHL_ETULIITE):
            continue
        maalit, syotot = (tiedostosta(veto["avain"]) or {}).get(int(veto["pelaaja_id"]), (None, None))
        nyt = {"maalit": maalit, "syotot": syotot, "pisteet": None if maalit is None else maalit + syotot}.get(veto["tyyppi"])
        if nyt is not None and nyt != tulos["toteuma"]:
            print("HUOM: tilasto muuttui vedon ratkaisun jälkeen:", veto["ottelu"], "|", veto["pelaaja"], veto["tyyppi"],
                  str(veto["raja"]) + "+", "| kirjattu", tulos["toteuma"], "-> nyt", nyt, "| tarkista yhtiön ratkaisu")


def ratkaise_vedot(*, vain_nhl=False):
    if not os.path.exists(PELAAJAVEDOT):
        return
    vedot = lue(PELAAJAVEDOT, [])
    if vain_nhl:
        vedot = [v for v in vedot if v["avain"].startswith(NHL_ETULIITE)]
    tulokset = lue(TULOKSET, {})

    uusia = 0
    kuvat = None              # kerroinkuvat luetaan vasta, kun ennakkoveto ratkaistaan
    for veto in vedot:
        if veto["id"] in tulokset or tulevaisuudessa(veto["pvm"]):
            continue
        if veto["tyyppi"] not in TYYPIT:
            print("VAROITUS: tuntematon vetotyyppi", veto["tyyppi"], "vedossa", veto["id"])
            continue

        tilasto = pelin_tilasto(veto["avain"])
        if tilasto is None:
            continue

        pelaaja_id = int(veto["pelaaja_id"])
        if veto["tyyppi"] in VAIN_NHL and not veto["avain"].startswith(NHL_ETULIITE):
            print("VAROITUS: vetotyyppiä", veto["tyyppi"], "ei voi ratkaista tästä sarjasta:", veto["id"])
            continue
        if pelaaja_id not in tilasto:
            # Pelaaja ei ollut kokoonpanossa: veto mitätöidään
            tila = "mitätöity"
            toteuma = None
            voitto = 0
        else:
            maalit, syotot = tilasto[pelaaja_id][:2]
            if veto["tyyppi"] == "maalit":
                toteuma = maalit
            elif veto["tyyppi"] == "syotot":
                toteuma = syotot
            elif veto["tyyppi"] == "laukaukset":
                toteuma = tilasto[pelaaja_id][2]
            elif veto["tyyppi"] == "yvpisteet":
                toteuma = nhl_ylivoimapisteet(veto["avain"], pelaaja_id)
                if toteuma is None:
                    continue             # jää avoimeksi seuraavaan ajoon
            else:
                toteuma = maalit + syotot

            if toteuma >= veto["raja"]:
                tila = "osui"
                voitto = round(veto["panos"] * veto["kerroin"] - veto["panos"], 2)
            else:
                tila = "ei osunut"
                voitto = -veto["panos"]

        tulokset[veto["id"]] = {"tila": tila, "toteuma": toteuma, "voitto": voitto}
        # Ennakkoveto (kirjattu ennen kokoonpanon julkaisua): sulkeutuva kerroin ja CLV kerroinkuvista
        if veto.get("ennakko"):
            try:
                import pelaajakertoimet
                if kuvat is None:
                    kuvat = pelaajakertoimet.lue_kaikki_kuvat(
                        [pelaajakertoimet.KUVAT, pelaajakertoimet.KUVAT_NHL, pelaajakertoimet.KUVAT_SELAIN])
                tulokset[veto["id"]]["sulkeutuva"] = pelaajakertoimet.sulkeutuva_kerroin(veto, kuvat)
            except Exception as virhe:
                print("VIRHE: sulkeutuva kerroin:", veto["id"], repr(virhe))
        uusia += 1
        print(veto["ottelu"], "|", veto["pelaaja"], veto["tyyppi"], str(veto["raja"]) + "+",
              "| toteuma", toteuma, "->", tila)

    ilmoita_korjauksista(vedot, tulokset)
    if uusia > 0:
        with open(TULOKSET, "w", encoding="utf-8") as tiedosto:
            json.dump(tulokset, tiedosto, ensure_ascii=False, indent=1)

    # Yhteenveto tyypeittäin: [vetoja, osuneita, panokset, saldo]
    yhteenveto = {}
    for veto in vedot:
        tulos = tulokset.get(veto["id"])
        if tulos is None:
            continue
        rivi = yhteenveto.setdefault(veto["tyyppi"], [0, 0, 0, 0])
        rivi[0] += 1
        if tulos["tila"] == "osui":
            rivi[1] += 1
        if tulos["tila"] != "mitätöity":
            rivi[2] += veto["panos"]      # mitätöity panos palautetaan, ei lasketa ROI:hin
        rivi[3] += tulos["voitto"]

    print()
    print("Pelaajavetoja nyt ratkaistu:", uusia)
    for tyyppi in TYYPIT:
        if tyyppi not in yhteenveto:
            continue
        vetoja, osuneita, panokset, saldo = yhteenveto[tyyppi]
        roi = saldo / panokset * 100 if panokset > 0 else 0
        print(f"  {tyyppi:10} vetoja {vetoja:3} | osuneita {osuneita:3}"
              f" | saldo {saldo:8.2f} € | ROI {roi:6.1f} %")


def toteutuneet(tulokset):
    # Varjon tulosrivit [id, maalit, syötöt(, laukaukset, ylivoimapisteet)] -> {id: {tyyppi: määrä}}
    maarat = {}
    for rivi in tulokset:
        maarat[rivi[0]] = {"maalit": rivi[1], "syotot": rivi[2], "pisteet": rivi[1] + rivi[2]}
        maarat[rivi[0]].update(zip(VAIN_NHL, rivi[3:]))
    return maarat


def osuiko(maarat, avain):
    # Pelaajan määrät ja vetotyyppi "pisteet_2" -> 1 tai 0. None = määrää ei ole tilastoitu
    tyyppi, raja = avain.split("_")
    if tyyppi not in maarat:
        return None
    return 1 if maarat[tyyppi] >= int(raja) else 0


def vertaa_malleja(varjo):
    # Matemaattinen malli, markkina (Kambin reilu tn) ja näiden yhdistelmä SAMOILLA vedoilla:
    # {vetotyyppi: {"n": n, "malli": (Brier, log loss), "markkina": ..., "yhdistetty": ...}}.
    # Mukana vain ennen peliä tallennetut arvot, mitään ei lasketa jälkikäteen uudelleen.
    summat = {}
    for peli in varjo.values():
        if peli.get("tulokset") is None:
            continue
        toteumat = toteutuneet(peli["tulokset"])
        for rivi in peli["ennusteet"]:
            if rivi[0] not in toteumat:
                continue                     # ei pelannut: veto olisi mitätöity
            kertoimet = (peli.get("kertoimet") or {}).get(str(rivi[0]), {})
            yhdistetyt = (peli.get("markkina_tn") or {}).get(str(rivi[0]), {})
            for sarake, avain in enumerate(peli.get("sarakkeet") or PERUS_SARAKKEET, 1):
                kerroin = kertoimet.get(avain)
                osui = osuiko(toteumat[rivi[0]], avain)
                if not kerroin or kerroin[1] is None or avain not in yhdistetyt or osui is None:
                    continue
                s = summat.setdefault(avain, {"n": 0, "malli": [0.0, 0.0], "markkina": [0.0, 0.0],
                                              "yhdistetty": [0.0, 0.0]})
                s["n"] += 1
                for nimi, tn in [("malli", rivi[sarake]), ("markkina", kerroin[1]),
                                 ("yhdistetty", yhdistetyt[avain])]:
                    x = min(max(tn, 0.001), 0.999)      # log(0) ei onnistu
                    s[nimi][0] += (tn - osui) ** 2
                    s[nimi][1] -= math.log(x if osui else 1 - x)
    return {avain: {"n": s["n"], **{nimi: (s[nimi][0] / s["n"], s[nimi][1] / s["n"])
                                    for nimi in ["malli", "markkina", "yhdistetty"]}}
            for avain, s in summat.items()}


def tulosta_vertailu(varjo):
    vertailu = vertaa_malleja(varjo)
    if not vertailu:
        return
    print("Malli vs. markkina samoilla vedoilla (Brier / log loss, pienempi = parempi):")
    for avain, v in vertailu.items():
        osat = " | ".join(f"{nimi} {v[nimi][0]:.4f} / {v[nimi][1]:.4f}"
                          for nimi in ["malli", "markkina", "yhdistetty"])
        print(f"  {avain:10} n {v['n']:5} | {osat}")


def ratkaise_varjo():
    if not os.path.exists(VARJO):
        return
    varjo = lue(VARJO, {})

    ratkaistuja = 0
    korjattuja = 0
    for avain, peli in varjo.items():
        vanhat = peli.get("tulokset")
        if vanhat is None and tulevaisuudessa(peli["pvm"]):
            continue
        # Jo ratkaistu peli luetaan vain tiedostosta: hae_maalivahdit.py hakee sinne Liigan korjaukset
        tilasto = pelin_tilasto(avain) if vanhat is None else tiedostosta(avain)
        if tilasto is None:
            continue
        tulokset = [[pelaaja_id, m, s] for pelaaja_id, (m, s) in tilasto.items()]
        if vanhat is None:
            ratkaistuja += 1
        elif sorted(vanhat) == sorted(tulokset):
            continue
        else:
            peli.setdefault("tuloshistoria", []).append(
                {"korvattu": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tulokset": vanhat})
            korjattuja += 1
        peli["tulokset"] = tulokset

    if ratkaistuja or korjattuja:
        tallenna_peleittain(VARJO, varjo)
    print("Pelaajavarjosta ratkaistu:", ratkaistuja, "peliä, korjattu:", korjattuja)

    # Kalibraatio: osuuko mallin pisteet_1-todennäköisyys keskimäärin oikeaan?
    # Mukana vain kokoonpanossa olleet pelaajat (muut olisivat mitätöityjä).
    ennuste = 0
    toteutui = 0
    pelaajia = 0
    peleja = 0
    for peli in varjo.values():
        if peli.get("tulokset") is None:
            continue
        peleja += 1
        pisteet = {rivi[0]: rivi[1] + rivi[2] for rivi in peli["tulokset"]}
        # ennusteet: [id, tn_maalit_1, tn_syotot_1, tn_pisteet_1, tn_pisteet_2]
        for rivi in peli["ennusteet"]:
            if rivi[0] not in pisteet:
                continue
            ennuste += rivi[3]
            if pisteet[rivi[0]] >= 1:
                toteutui += 1
            pelaajia += 1
    if pelaajia > 0:
        print(f"Kalibraatio pisteet_1: ennuste {ennuste / pelaajia:.3f}"
              f" | toteutunut {toteutui / pelaajia:.3f} ({pelaajia} pelaajaa, {peleja} peliä)")
    tulosta_vertailu(varjo)


def paivita():
    # Virhe pelaajapuolella ei saa kaataa GitHub Actionsin ajoa
    # Windowsissa tulostus ei osaa kaikkia nimien kirjaimia (esim. Ř): korvataan ne ?-merkillä
    sys.stdout.reconfigure(errors="replace")
    print()
    try:
        ratkaise_vedot()
    except Exception as virhe:
        print("VIRHE: pelaajavetojen ratkaisu:", repr(virhe))
    try:
        ratkaise_varjo()
    except Exception as virhe:
        print("VIRHE: pelaajavarjon ratkaisu:", repr(virhe))
    try:
        import mallien_seuranta        # vasta täällä: se käyttää tämän tiedoston funktioita
        mallien_seuranta.aja()
    except Exception as virhe:
        print("VIRHE: mallien seuranta:", repr(virhe))


if __name__ == "__main__":
    paivita()
