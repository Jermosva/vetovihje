"""Lataa NHL:n pelikohtaiset tiedot mallin testausta varten kansioon analyysi/data/nhl (ei GitHubiin).

python analyysi/nhl_lataa.py tapahtumat  maalit, syötöt, laukaukset paikkoineen, jäähyt ja kokoonpanot (play-by-play)
python analyysi/nhl_lataa.py peliajat    pelaajien peliaika tasakentin, yli- ja alivoimalla
python analyysi/nhl_lataa.py vaihdot     kuka oli jäällä kenen kanssa (vaihtodata)

Osat voi antaa samaan ajoon. Kaikki kolme kestävät noin tunnin, koska NHL rajoittaa hakujen tahtia.

Lähde on NHL:n julkinen rajapinta. Haku jatkuu siitä, mihin edellinen jäi: valmista tiedostoa ei haeta uudelleen.
"""
import gzip
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import requests

DATA = Path(__file__).resolve().parent / "data" / "nhl"
TILASTOT = "https://api.nhle.com/stats/rest/en/"
VERKKO = "https://api-web.nhle.com/v1/"
KAUDET = [(date(2024, 10, 1), date(2025, 4, 20)), (date(2025, 10, 1), date(2026, 4, 20)), (date(2026, 9, 28), None)]
PELIAIKAKENTAT = ["gameId", "playerId", "evTimeOnIce", "ppTimeOnIce", "shTimeOnIce", "otTimeOnIce", "shifts"]


class Tahti:
    # Yhteinen tahti kaikille hauille. NHL rajoittaa hakuja (429): odotetaan pyydetty aika ja hidastetaan
    def __init__(self, vali):
        self.vali, self.seuraava, self.lukko = vali, 0.0, threading.Lock()

    def odota(self):
        with self.lukko:
            hetki = max(self.seuraava, time.monotonic())
            self.seuraava = hetki + self.vali
        time.sleep(max(0.0, hetki - time.monotonic()))

    def rajoitettu(self, sekuntia):
        with self.lukko:
            if self.seuraava < time.monotonic() + sekuntia - 5:       # vain kerran samasta rajoituksesta
                self.vali = min(self.vali * 1.15, 2.0)
                self.seuraava = time.monotonic() + sekuntia
                print(f"Rajoitus: odotetaan {sekuntia} s, uusi väli {self.vali:.2f} s", flush=True)


TAHTI = Tahti(0.25)


def hae(osoite, parametrit=None):
    # None = tietoa ei ole
    for _ in range(12):
        TAHTI.odota()
        try:
            vastaus = requests.get(osoite, params=parametrit, timeout=40)
        except requests.RequestException:
            TAHTI.rajoitettu(10)
            continue
        if vastaus.status_code == 200:
            return vastaus.json()
        if vastaus.status_code == 404:
            return None
        TAHTI.rajoitettu(int(vastaus.headers.get("Retry-After") or 20) + 1)
    raise RuntimeError("Haku epäonnistui: " + osoite)


def tallenna(polku, sisalto):
    polku.parent.mkdir(parents=True, exist_ok=True)
    apu = polku.with_suffix(".tmp")
    with gzip.open(apu, "wt", encoding="utf-8") as tiedosto:
        json.dump(sisalto, tiedosto, ensure_ascii=False, separators=(",", ":"))
    apu.replace(polku)


def viikot():
    eilen = date.today() - timedelta(days=1)
    for alku, loppu in KAUDET:
        while alku <= (loppu or eilen):
            yield alku, min(alku + timedelta(days=6), loppu or eilen)
            alku += timedelta(days=7)


def lataa_peliajat(viikko):
    alku, loppu = viikko
    polku = DATA / "peliajat" / f"{alku}.json.gz"
    if polku.exists():
        return
    rivit = []
    while True:
        data = hae(TILASTOT + "skater/timeonice", {
            "isAggregate": "false", "isGame": "true", "start": len(rivit), "limit": 100,
            "sort": '[{"property":"gameId","direction":"ASC"},{"property":"playerId","direction":"ASC"}]',
            "factCayenneExp": "gamesPlayed>=1",
            "cayenneExp": f'gameDate<="{loppu} 23:59:59" and gameDate>="{alku}" and gameTypeId=2'})
        rivit += [[r[k] for k in PELIAIKAKENTAT] for r in data["data"]]
        if len(rivit) >= data["total"] or not data["data"]:
            break
    if len(rivit) != data["total"] or len({(r[0], r[1]) for r in rivit}) != len(rivit):
        raise RuntimeError(f"Vajaa vastaus: {alku}")
    tallenna(polku, {"kentat": PELIAIKAKENTAT, "rivit": rivit})
    print("peliajat", alku, len(rivit), flush=True)


def lataa_peliajat_kaikki():
    with ThreadPoolExecutor(2) as suoritin:
        list(suoritin.map(lataa_peliajat, viikot()))
    print("peliajat valmis", flush=True)


def pelitunnukset():
    # Pelatut runkosarjapelit otteluohjelmasta
    polku = DATA / "pelit.json.gz"
    if not polku.exists():
        pelit = {p["id"] for alku, _ in viikot() for paiva in hae(f"{VERKKO}schedule/{alku}")["gameWeek"]
                 for p in paiva["games"] if p["gameType"] == 2 and p["gameState"] in ("OFF", "FINAL")}
        tallenna(polku, sorted(pelit))
    return json.load(gzip.open(polku, "rt", encoding="utf-8"))


TAPAHTUMAT = {"goal": "M", "shot-on-goal": "L", "missed-shot": "O", "blocked-shot": "B", "penalty": "J"}


def tiivista_tapahtumat(data):
    # Laukaus: [laji, erä, aika, tilanne, joukkue, laukoja, maalivahti, x, y, tyyppi, kotijoukkueen puoli, syöttäjät]
    # Jäähy: ["J", erä, aika, tilanne, joukkue, rikkoja, aiheuttaja, minuutit]
    rivit = []
    for t in data["plays"]:
        laji = TAPAHTUMAT.get(t["typeDescKey"])
        if laji is None or t["periodDescriptor"]["periodType"] == "SO":
            continue
        d = t.get("details") or {}
        alku = [laji, t["periodDescriptor"]["number"], t["timeInPeriod"], t.get("situationCode"), d.get("eventOwnerTeamId")]
        if laji == "J":
            rivit.append(alku + [d.get("committedByPlayerId"), d.get("drawnByPlayerId"), d.get("duration")])
        else:
            rivit.append(alku + [d.get("shootingPlayerId") or d.get("scoringPlayerId"), d.get("goalieInNetId"),
                                 d.get("xCoord"), d.get("yCoord"), d.get("shotType"), t.get("homeTeamDefendingSide"),
                                 [d[k] for k in ("assist1PlayerId", "assist2PlayerId") if d.get(k)]])
    return {"id": data["id"], "pvm": data["gameDate"], "koti": [data["homeTeam"]["id"], data["homeTeam"]["abbrev"]],
            "vieras": [data["awayTeam"]["id"], data["awayTeam"]["abbrev"]], "tulos": [data["homeTeam"]["score"], data["awayTeam"]["score"]],
            "paattyi": data["gameOutcome"]["lastPeriodType"], "tapahtumat": rivit,
            # [id, joukkue, pelipaikka, nimi]. Mukana myös pukeissa olleet, jotka eivät pelanneet
            "pelaajat": [[p["playerId"], p["teamId"], p["positionCode"], p["firstName"]["default"] + " " + p["lastName"]["default"]]
                         for p in data["rosterSpots"]]}


def sekunteina(teksti):
    minuutit, sekunnit = teksti.split(":")
    return int(minuutit) * 60 + int(sekunnit)


def yhteisaika(rivit):
    # Vaihdot -> {joukkue: {pelaaja: {kaveri: yhteiset sekunnit}}}
    joukkueet = {}
    for r in rivit:
        if r.get("typeCode") != 517 or not r.get("startTime") or not r.get("endTime"):
            continue
        alku, loppu = sekunteina(r["startTime"]), sekunteina(r["endTime"])
        if loppu > alku:
            joukkueet.setdefault(r["teamAbbrev"], []).append((r["period"], alku, loppu, r["playerId"]))
    tulos = {}
    for joukkue, vaihdot in joukkueet.items():
        vaihdot.sort()
        yhteiset = {}
        for i, (era, alku, loppu, pelaaja) in enumerate(vaihdot):
            for era2, alku2, loppu2, kaveri in vaihdot[i + 1:]:
                if era2 != era or alku2 >= loppu:
                    break
                if kaveri != pelaaja:
                    aika = min(loppu, loppu2) - alku2
                    for a, b in ((pelaaja, kaveri), (kaveri, pelaaja)):
                        yhteiset.setdefault(a, {})[b] = yhteiset.get(a, {}).get(b, 0) + aika
        tulos[joukkue] = yhteiset
    return tulos


def lataa_pelit(kansio, tee, tyontekijoita):
    # Yksi tiedosto / 50 peliä
    ryhmat = {}
    for tunnus in pelitunnukset():
        ryhmat.setdefault(tunnus // 50, []).append(tunnus)

    def ryhma(numero):
        polku = DATA / kansio / f"{numero}.json.gz"
        vanhat = json.load(gzip.open(polku, "rt", encoding="utf-8")) if polku.exists() else {}
        puuttuvat = [t for t in ryhmat[numero] if str(t) not in vanhat]
        for tunnus in puuttuvat:
            vanhat[str(tunnus)] = tee(tunnus)
        if puuttuvat:
            tallenna(polku, vanhat)
            print(kansio, numero, len(vanhat), flush=True)

    with ThreadPoolExecutor(tyontekijoita) as suoritin:
        list(suoritin.map(ryhma, sorted(ryhmat)))
    print(kansio, "valmis", flush=True)


def main():
    osat = {"tapahtumat": lambda: lataa_pelit("tapahtumat", lambda t: tiivista_tapahtumat(hae(f"{VERKKO}gamecenter/{t}/play-by-play")), 3),
            "peliajat": lambda: lataa_peliajat_kaikki(),
            "vaihdot": lambda: lataa_pelit("vaihdot", lambda t: yhteisaika(
                hae(TILASTOT + "shiftcharts", {"cayenneExp": f"gameId={t}"})["data"]), 3)}
    valitut = sys.argv[1:]
    if not valitut or set(valitut) - set(osat):
        raise SystemExit(__doc__)
    with ThreadPoolExecutor(len(valitut)) as suoritin:       # sama tahti kaikille
        for tehtava in [suoritin.submit(osat[osa]) for osa in valitut]:
            tehtava.result()


if __name__ == "__main__":
    main()
