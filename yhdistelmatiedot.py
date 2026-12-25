import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import pelaajatulokset
from hae_maalivahdit import lue
from verkko import TAUKO, hae_json

# Yhdistelmät-välilehden taustatiedot. NHL-työnkulku ajaa tämän kerran tunnissa, ja vain se kirjoittaa näitä tiedostoja.
#   1. Maalivahtien tilastot molemmista sarjoista ja NHL-joukkueen todennäköinen aloittaja -> yhdistelmatiedot.json
#   2. Tallennettujen yhdistelmävetojen (yhdistelmavedot.json, sivu kirjoittaa) ratkaisu -> yhdistelmavedot_tulokset.json
# Ei Odds API -hakuja. Ajo: python yhdistelmatiedot.py

TIEDOT = "yhdistelmatiedot.json"
VEDOT = "yhdistelmavedot.json"
TULOKSET = "yhdistelmavedot_tulokset.json"
PELITILASTOT = "liiga_pelitilastot.json"
NHL_TILASTOT = "https://api.nhle.com/stats/rest/en/"
NHL_KAUSI_ALKAA = "2026-09-15"
NHL_VALI_H = 3               # NHL:n maalivahdit haetaan uudelleen enintään näin usein
VIIME = 5                    # "viimeiset pelit"
ALOITUSPELIT = 20            # NHL:n aloittaja arvataan joukkueen näin monesta viime pelistä


# ===== MAALIVAHDIT =====
def vahtirivi(nimi, joukkue, pelit):
    # pelit = [(pvm, aloitti, laukaukset, päästetyt, sekunnit)] vanhimmasta uusimpaan
    def torjunta(rivit):
        laukaukset = sum(p[2] for p in rivit)
        return round(1 - sum(p[3] for p in rivit) / laukaukset, 4) if laukaukset else None
    aika = sum(p[4] for p in pelit)
    return {"nimi": nimi, "joukkue": joukkue, "pelit": len(pelit), "aloitukset": sum(1 for p in pelit if p[1]),
            "torjunta": torjunta(pelit), "torjunta_viime": torjunta(pelit[-VIIME:]),
            "paastetyt_60": round(3600 * sum(p[3] for p in pelit) / aika, 2) if aika else None, "viimeksi": pelit[-1][0]}


def liigan_vahdit():
    # Kuluvan kauden maalivahdit jo haetuista pelitilastoista: {pelaajan id: tilastot}
    data = lue(PELITILASTOT, {"pelit": {}, "mv_kentat": []})
    nimet = {}
    for peli in lue("liiga_maalivahdit.json", {}).values():
        for puoli in ("koti", "vieras"):
            vahti = peli.get(puoli) or {}
            if vahti.get("id"):
                nimet[vahti["id"]] = vahti.get("nimi")
    kaudet = [avain.split("_")[0] for avain in data["pelit"]]
    if not kaudet:
        return {}
    kausi = max(kaudet)
    kentta = {k: i for i, k in enumerate(data["mv_kentat"])}
    pelit = {}
    for avain, peli in sorted(data["pelit"].items(), key=lambda x: x[1]["alkaa"]):
        if not avain.startswith(kausi + "_"):
            continue
        for r in peli["maalivahdit"]:
            if not r[kentta["timeofice"]]:
                continue
            joukkue = peli["koti"] if r[kentta["puoli"]] == "K" else peli["vieras"]
            tieto = pelit.setdefault(r[kentta["playerId"]], {"joukkue": None, "pelit": []})
            tieto["joukkue"] = joukkue
            torjutut, paastetyt = r[kentta["saves"]] or 0, r[kentta["goalsAllowed"]] or 0
            tieto["pelit"].append((peli["alkaa"][:10], r[kentta["timeofice"]] > 1800, torjutut + paastetyt, paastetyt,
                                   r[kentta["timeofice"]]))
    return {str(i): vahtirivi(nimet.get(i), t["joukkue"], t["pelit"]) for i, t in pelit.items()}


def hae_nhl_vahdit(nyt):
    # Kauden maalivahtirivit peleittäin. None = haku jäi vajaaksi
    rivit = []
    while True:
        data = hae_json(NHL_TILASTOT + "goalie/summary?" + urlencode({
            "isAggregate": "false", "isGame": "true", "start": len(rivit), "limit": 100,
            "sort": '[{"property":"gameId","direction":"ASC"},{"property":"playerId","direction":"ASC"}]',
            "factCayenneExp": "gamesPlayed>=1",
            "cayenneExp": f'gameDate<="{nyt.date()} 23:59:59" and gameDate>="{NHL_KAUSI_ALKAA}" and gameTypeId=2'}))
        if not data or "total" not in data:
            return None
        rivit += data["data"]
        if len(rivit) >= data["total"]:
            return rivit
        if not data["data"]:
            return None
        time.sleep(TAUKO)


def nhl_joukkueet(rivit, nimet):
    # {joukkueen nimi: {"vahdit": [tilastot, eniten aloittanut ensin], "aloitukset": [[pvm, id], ...] uusin viimeisenä}}
    joukkueet = {}
    for r in sorted(rivit, key=lambda r: (r["gameDate"], r["gameId"])):
        nimi = nimet.get(r["teamAbbrev"], r["teamAbbrev"])
        j = joukkueet.setdefault(nimi, {"pelit": {}, "nimet": {}, "aloitukset": []})
        j["nimet"][r["playerId"]] = r["goalieFullName"]
        j["pelit"].setdefault(r["playerId"], []).append(
            (r["gameDate"], r["gamesStarted"] == 1, r["shotsAgainst"] or 0, r["goalsAgainst"] or 0, r["timeOnIce"] or 0))
        if r["gamesStarted"] == 1:
            j["aloitukset"].append([r["gameDate"], r["playerId"]])
    return {nimi: {"vahdit": sorted((dict(vahtirivi(j["nimet"][i], nimi, p), id=i) for i, p in j["pelit"].items()),
                                    key=lambda v: -v["aloitukset"]),
                   "aloitukset": j["aloitukset"][-ALOITUSPELIT:]} for nimi, j in joukkueet.items()}


def nhl_aloittaja(joukkue, eilen):
    # Eniten aloittanut viime peleistä. Jos joukkue pelasi eilen, aloittaja oletetaan vaihtuvaksi. Kaudella 2026–27
    # arvaus osui 64 %:ssa peleistä (n 880): 79 %, kun joukkue oli pelannut eilen, ja 61 % muulloin.
    maarat = Counter(i for _, i in joukkue["aloitukset"][-ALOITUSPELIT:]).most_common()
    if not maarat:
        return None
    if eilen and len(maarat) > 1:
        viimeksi = joukkue["aloitukset"][-1][1]
        return next(i for i, _ in maarat if i != viimeksi)
    return maarat[0][0]


def aloittajat(ottelut, joukkueet):
    # Todennäköinen aloittaja tuleviin otteluihin. Pelkkä arvaus: NHL ei vahvista aloittajaa ennen lämmittelyä
    return {o["avain"]: [nhl_aloittaja(joukkueet[o[puoli]], (o.get("eilen") or [False, False])[i])
                         if o[puoli] in joukkueet else None for i, puoli in enumerate(("koti", "vieras"))]
            for o in ottelut}


def maalivahdit(vanhat, nyt):
    import nhl_pelaajamalli
    nhl = dict((vanhat or {}).get("NHL") or {})
    if not nhl.get("haettu") or nyt - datetime.fromisoformat(nhl["haettu"]) >= timedelta(hours=NHL_VALI_H):
        nimet = nhl_pelaajamalli.hae_joukkuenimet()
        rivit = hae_nhl_vahdit(nyt) if nimet else None
        if rivit is None:
            print("VAROITUS: NHL:n maalivahtien haku epäonnistui, vanhat tiedot jäävät")
        else:
            nhl = {"haettu": nyt.isoformat(timespec="seconds"), "joukkueet": nhl_joukkueet(rivit, nimet)}
    # Aloittajat joka ajolla: ennusteisiin tulee uusia otteluita useammin kuin tilastoja haetaan
    nhl["aloittajat"] = aloittajat(lue(nhl_pelaajamalli.ENNUSTEET, {"ottelut": []})["ottelut"], nhl.get("joukkueet", {}))
    return {"Liiga": liigan_vahdit(), "NHL": nhl}


# ===== TULOKSET =====
def osan_tulos(osa):
    # -> "avoin", "osui", "ei osunut" tai "mitätöity" (pelaaja ei pelannut) ja toteutunut määrä
    if pelaajatulokset.tulevaisuudessa(osa["alkaa"][:10]):
        return "avoin", None
    tilasto = pelaajatulokset.pelin_tilasto(osa["avain"])
    if tilasto is None:
        return "avoin", None
    pelaaja = int(osa["pelaaja_id"])
    if pelaaja not in tilasto:
        return "mitätöity", None
    luvut = tilasto[pelaaja]
    if osa["tyyppi"] == "yvpisteet":
        maara = pelaajatulokset.nhl_ylivoimapisteet(osa["avain"], pelaaja)
    elif osa["tyyppi"] == "laukaukset":
        maara = luvut[2]
    else:
        maara = {"maalit": luvut[0], "syotot": luvut[1], "pisteet": luvut[0] + luvut[1]}[osa["tyyppi"]]
    if maara is None:
        return "avoin", None
    return ("osui" if maara >= osa["raja"] else "ei osunut"), maara


def ratkaise(veto):
    # None = osa peleistä on kesken. Yksikin huti riittää. Mitätöidyn osan kerroin on 1,00 (yleinen sääntö eri otteluiden
    # yhdistelmissä). Saman ottelun yhdistelmässä säännöt vaihtelevat: silloin veto jää tarkistettavaksi yhtiön sivulta.
    osat = [osan_tulos(osa) for osa in veto["osat"]]
    tilat = [tila for tila, _ in osat]
    tulos = {"osat": [list(o) for o in osat]}
    sama_ottelu = len({osa["avain"] for osa in veto["osat"]}) < len(veto["osat"])
    if sama_ottelu and "mitätöity" in tilat and "avoin" not in tilat:
        return {**tulos, "tila": "tarkista", "voitto": 0}
    if "ei osunut" in tilat:
        return {**tulos, "tila": "ei osunut", "voitto": -veto["panos"]}
    if "avoin" in tilat:
        return None
    if tilat.count("mitätöity") == len(tilat):
        return {**tulos, "tila": "mitätöity", "voitto": 0}
    kerroin = veto["kerroin"]
    if "mitätöity" in tilat:
        for osa, tila in zip(veto["osat"], tilat):
            if tila == "mitätöity":
                kerroin /= osa["kerroin"]
    return {**tulos, "tila": "osui", "kerroin": round(kerroin, 3), "voitto": round(veto["panos"] * (kerroin - 1), 2)}


def ratkaise_vedot():
    vedot = lue(VEDOT, [])
    tulokset = lue(TULOKSET, {})
    uusia = 0
    for veto in vedot:
        if veto["id"] in tulokset:
            continue
        try:
            tulos = ratkaise(veto)
        except (KeyError, TypeError, ValueError) as virhe:
            print("VAROITUS: yhdistelmää", veto.get("id"), "ei voitu ratkaista:", repr(virhe))
            continue
        if tulos:
            tulokset[veto["id"]] = tulos
            uusia += 1
            print(veto["id"], "->", tulos["tila"], tulos["voitto"], "€")
    print("Yhdistelmiä ratkaistu nyt:", uusia, "/ kirjattu yhteensä", len(vedot))
    if uusia or not os.path.exists(TULOKSET):
        kirjoita(TULOKSET, tulokset)


def kirjoita(tiedosto, data):
    with open(tiedosto + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tiedosto + ".tmp", tiedosto)


def aja():
    nyt = datetime.now(timezone.utc)
    ratkaise_vedot()
    vanha = lue(TIEDOT, {})
    tiedot = maalivahdit(vanha.get("maalivahdit"), nyt)
    if tiedot != vanha.get("maalivahdit"):           # turhaa committia ei tehdä joka tunti
        kirjoita(TIEDOT, {"paivitetty": nyt.isoformat(timespec="seconds"), "maalivahdit": tiedot})
    print("Maalivahteja: Liiga", len(tiedot["Liiga"]), "| NHL-joukkueita", len(tiedot["NHL"].get("joukkueet", {})))


if __name__ == "__main__":
    aja()
