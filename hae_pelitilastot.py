import json
import os
import time
import requests

from hae_maalivahdit import hae_kauden_pelit

# Hakee jokaisesta pelatusta Liigan runkosarjapelistä pelaajien pelikohtaiset tilastot
# (peliaika, laukaukset, syötöt, xG, corsi, aloitukset...) liiga.fi:n tilastorajapinnasta.
# Erät lasketaan yhteen pelaajakohtaisesti (jatkoaika mukaan). Pelaajamalli käyttää peliaikaa,
# laukauksia, xG:tä ja Corsia (pelaajamalli.py: tasokorjaus).

# ===== ASETUKSET =====
KAUDET = [2024, 2025, 2026, 2027]
TIEDOSTO = "liiga_pelitilastot.json"
NIMITIEDOSTO = "liiga_pelaajat.json"       # pelaajien nimet tarkistustulosteeseen
OSOITE = "https://liiga.fi/api/v2/games/stats/"
TAUKO = 0.2                  # sekuntia hakujen välillä, ettei kuormiteta palvelinta
AIKAKATKAISU = 30
TALLENNUSVALI = 100          # tallennetaan välillä joka 100. pelin jälkeen
MIN_PELIT_LISTAAN = 5        # tarkistuslistoihin vain pelaajat, joilla vähintään näin monta peliä

# Pelaajarivin kentät tallennusjärjestyksessä (tiedoston alussa "kentat")
KENTAT = ["playerId", "puoli", "timeofice", "goals", "assists", "shots", "blockedShots",
          "powerplayGoals", "powerplayAssists", "faceoffsTotal", "faceoffsWon", "corsiFor",
          "corsiAgainst", "fsZoneStartsOz", "fsZoneStartsDz", "expectedGoalsPlayer",
          "expectedGoalsTeam", "expectedGoalsAgainst", "totalPasses", "successfulPasses",
          "playerPassesUnderPressure", "playerSuccessfulPassesUnderPressure", "distance",
          "topSpeed", "hardestShot"]
MV_KENTAT = ["playerId", "puoli", "timeofice", "shotsOnGoal", "saves", "goalsAllowed",
             "expectedGoalsAgainstShotOnGoal"]
JOUKKUE_KENTAT = ["laukaukset", "ylivoimat", "jaahyminuutit", "aloitusvoitot", "matka"]

# Erän kentät, jotka ovat pelaajarivin "period"-osassa (muut ovat rivin ylätasolla)
ERAN_KENTAT = {"timeofice", "goals", "assists", "shots", "blockedShots", "powerplayGoals",
               "powerplayAssists", "faceoffsTotal", "faceoffsWon", "corsiFor", "corsiAgainst",
               "fsZoneStartsOz", "fsZoneStartsDz", "shotsOnGoal", "saves", "goalsAllowed"}


def summaa(rivit, kentat):
    # Laskee pelaajan erärivit yhteen. null = puuttuva: jos kentällä ei ole yhtään
    # arvoa missään erässä, tulos on None, muuten puuttuvat lasketaan nollana.
    tulos = {}
    for kentta in kentat:
        arvot = []
        for rivi in rivit:
            lahde = (rivi.get("period") or {}) if kentta in ERAN_KENTAT else rivi
            arvo = lahde.get(kentta)
            if isinstance(arvo, (int, float)) and not isinstance(arvo, bool):
                arvot.append(arvo)
        if arvot:
            summa = sum(arvot)
            tulos[kentta] = round(summa, 3) if isinstance(summa, float) else summa
        else:
            tulos[kentta] = None
    return tulos


def joukkueen_tilastot(erat, pelin_tilastot, puoli):
    # Palauttaa (joukkueen luvut, kenttäpelaajien rivit, maalivahtien rivit)
    eraluvut = {"laukaukset": 0, "ylivoimat": 0, "jaahyminuutit": 0, "aloitusvoitot": 0, "matka": 0.0}
    pelaajat = {}            # playerId -> [erärivit]
    maalivahdit = {}
    for era in erat or []:
        eraluvut["laukaukset"] += era.get("shots") or 0
        eraluvut["ylivoimat"] += len(era.get("powerPlayInstances") or [])
        eraluvut["jaahyminuutit"] += era.get("penaltyMinutes") or 0
        eraluvut["aloitusvoitot"] += era.get("faceOffWins") or 0
        eraluvut["matka"] += era.get("totalDistanceTravelled") or 0
        for rivi in era.get("periodPlayerStats") or []:
            pelaajat.setdefault(rivi.get("playerId"), []).append(rivi)
        for rivi in era.get("goaliePeriodStats") or []:
            maalivahdit.setdefault(rivi.get("playerId"), []).append(rivi)

    # Huippunopeus ja kovin laukaus ovat koko pelin lukuja omassa listassaan
    koko_peli = {r.get("playerId"): r for r in pelin_tilastot or []}

    kenttapelaajat = []
    for pelaaja_id, rivit in pelaajat.items():
        if pelaaja_id is None:
            continue
        s = summaa(rivit, [k for k in KENTAT if k not in ("playerId", "puoli", "topSpeed", "hardestShot")])
        s["playerId"] = pelaaja_id
        s["puoli"] = puoli
        s["topSpeed"] = (koko_peli.get(pelaaja_id) or {}).get("topSpeed")
        s["hardestShot"] = (koko_peli.get(pelaaja_id) or {}).get("hardestShot")
        kenttapelaajat.append([s[k] for k in KENTAT])

    vahdit = []
    for pelaaja_id, rivit in maalivahdit.items():
        s = summaa(rivit, [k for k in MV_KENTAT if k not in ("playerId", "puoli")])
        if not s["timeofice"]:
            continue                 # varamaalivahti, joka ei pelannut
        s["playerId"] = pelaaja_id
        s["puoli"] = puoli
        vahdit.append([s[k] for k in MV_KENTAT])

    eraluvut["matka"] = round(eraluvut["matka"], 1)
    return [eraluvut[k] for k in JOUKKUE_KENTAT], kenttapelaajat, vahdit


def valmis(data):
    # Tilastot ovat valmiit, kun kenttäpelaajia on ja joku on saanut peliaikaa
    for puoli in ["homeTeam", "awayTeam"]:
        erat = data.get(puoli) or []
        rivit = [r for era in erat for r in (era.get("periodPlayerStats") or [])]
        if not rivit or not any(((r.get("period") or {}).get("timeofice") or 0) > 0 for r in rivit):
            return False
    return True


def muunna(peli, data):
    koti, koti_pelaajat, koti_vahdit = joukkueen_tilastot(data.get("homeTeam"), data.get("homeTeamGamePlayerStats"), "K")
    vieras, vieras_pelaajat, vieras_vahdit = joukkueen_tilastot(data.get("awayTeam"), data.get("awayTeamGamePlayerStats"), "V")
    return {
        "alkaa": peli["start"],
        "koti": peli["homeTeamName"],
        "vieras": peli["awayTeamName"],
        "joukkueet": {"K": koti, "V": vieras},
        "pelaajat": koti_pelaajat + vieras_pelaajat,
        "maalivahdit": koti_vahdit + vieras_vahdit,
    }


def lue():
    if os.path.exists(TIEDOSTO):
        with open(TIEDOSTO, "r", encoding="utf-8") as tiedosto:
            return json.load(tiedosto)
    return {"kentat": KENTAT, "mv_kentat": MV_KENTAT, "joukkue_kentat": JOUKKUE_KENTAT, "pelit": {}}


def tallenna(tiedot):
    # Yksi peli per rivi: tiedosto pysyy tiiviinä ja git-muutokset selkeinä
    rivit = [json.dumps(avain) + ": " + json.dumps(tiedot["pelit"][avain], ensure_ascii=False,
                                                    separators=(",", ":"))
             for avain in sorted(tiedot["pelit"])]
    with open(TIEDOSTO, "w", encoding="utf-8") as tiedosto:
        tiedosto.write('{"kentat": ' + json.dumps(KENTAT) + ',\n"mv_kentat": ' + json.dumps(MV_KENTAT)
                       + ',\n"joukkue_kentat": ' + json.dumps(JOUKKUE_KENTAT) + ',\n"pelit": {\n')
        tiedosto.write(",\n".join(rivit))
        tiedosto.write("\n}}\n")


def tarkistustuloste(tiedot, puuttuvat, uusia):
    pelit = tiedot["pelit"]
    print()
    print("Uusia haettu:", uusia, "| pelejä tiedostossa:", len(pelit))
    kausittain = {}
    for avain in pelit:
        kausittain[avain[:4]] = kausittain.get(avain[:4], 0) + 1
    print("Pelejä kausittain:", ", ".join(f"{k}: {v}" for k, v in sorted(kausittain.items())))
    print("Tilastot puuttuivat (haetaan uudelleen seuraavalla kerralla):", len(puuttuvat),
          ("(" + ", ".join(puuttuvat[:10]) + ")") if puuttuvat else "")

    nimet = {}
    if os.path.exists(NIMITIEDOSTO):
        with open(NIMITIEDOSTO, "r", encoding="utf-8") as tiedosto:
            nimet = json.load(tiedosto).get("nimet", {})

    # Kuluvan kauden pelaajakohtaiset summat
    if not kausittain:
        return
    kausi = max(kausittain)
    i = {k: n for n, k in enumerate(KENTAT)}
    summat = {}                 # id -> [pelit, sekunnit, laukaukset, joukkue]
    for avain, peli in pelit.items():
        if avain[:4] != kausi:
            continue
        for rivi in peli["pelaajat"]:
            s = summat.setdefault(rivi[i["playerId"]], [0, 0, 0, ""])
            s[0] += 1
            s[1] += rivi[i["timeofice"]] or 0
            s[2] += rivi[i["shots"]] or 0
            s[3] = peli["koti"] if rivi[i["puoli"]] == "K" else peli["vieras"]
    ehdokkaat = {k: v for k, v in summat.items() if v[0] >= MIN_PELIT_LISTAAN}

    print(f"\nKauden {kausi} eniten peliaikaa per ottelu (vähintään {MIN_PELIT_LISTAAN} peliä):")
    for pid in sorted(ehdokkaat, key=lambda p: ehdokkaat[p][1] / ehdokkaat[p][0], reverse=True)[:10]:
        o, sek, lauk, joukkue = ehdokkaat[pid]
        print(f"  {nimet.get(str(pid), pid):25} {joukkue:10} {o:3} o  {sek / o / 60:5.1f} min/o")
    print(f"\nKauden {kausi} eniten laukauksia:")
    for pid in sorted(summat, key=lambda p: summat[p][2], reverse=True)[:10]:
        o, sek, lauk, joukkue = summat[pid]
        print(f"  {nimet.get(str(pid), pid):25} {joukkue:10} {o:3} o  {lauk:4} laukausta")
    print(f"\nTiedoston koko: {os.path.getsize(TIEDOSTO) / 1024 / 1024:.1f} Mt")


if __name__ == "__main__":
    tiedot = lue()
    uusia = 0
    puuttuvat = []
    for kausi in KAUDET:
        pelit = hae_kauden_pelit(kausi)
        print("Kausi", kausi, ":", len(pelit), "pelattua peliä")
        for peli in pelit:
            avain = str(peli["season"]) + "_" + str(peli["id"])
            if avain in tiedot["pelit"]:
                continue                     # haettu jo aiemmin
            try:
                vastaus = requests.get(OSOITE + str(peli["season"]) + "/" + str(peli["id"]),
                                       timeout=AIKAKATKAISU)
            except requests.RequestException as virhe:
                print("  VIRHE: peli", avain, virhe)
                puuttuvat.append(avain)
                continue
            time.sleep(TAUKO)
            if vastaus.status_code != 200:
                print("  VIRHE: peli", avain, vastaus.status_code)
                puuttuvat.append(avain)
                continue
            # Poikkeava data ei saa kaataa ajoa: peli haetaan uudelleen seuraavalla kerralla
            try:
                data = vastaus.json()
                if not valmis(data):
                    puuttuvat.append(avain)
                    continue
                tiedot["pelit"][avain] = muunna(peli, data)
            except (ValueError, KeyError, TypeError, AttributeError) as virhe:
                print("  VIRHE: pelin tilastot", avain, virhe)
                puuttuvat.append(avain)
                continue
            uusia += 1
            if uusia % TALLENNUSVALI == 0:
                print("  haettu", uusia, "peliä...")
                tallenna(tiedot)

    tallenna(tiedot)
    tarkistustuloste(tiedot, puuttuvat, uusia)
