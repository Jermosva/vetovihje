import glob
import json
import math
import random
import sys
from datetime import datetime, timezone

import pelaajakertoimet
from hae_maalivahdit import lue
from pelaajamalli import MARKKINA_PAINO, sido_markkinaan, sinetti, varjon_versiot
from pelaajatulokset import PERUS_SARAKKEET, osuiko, toteutuneet

# Pelaajamallien automaattinen seuranta. Lukee varjokirjanpidot, joihin jokainen ennuste on tallennettu ennen
# peliä, ja kertoo sarjan, malliversion ja vetotyypin mukaan:
#   - osuvuus (Brier ja log loss) mallille, markkinalle ja niiden yhdistelmälle samoilla vedoilla
#   - käytössä olevan ja rinnalla lasketun malliversion ero samoilla ennusteilla (varjon "verrokki")
#   - systemaattinen yli- tai aliarvio
#   - ennen peliä tallennettujen vihjeiden tuotto kirjatuilla kertoimilla ja kertoimen muutos ennen peliä (CLV)
#   - ehdotus markkinan painon tai marginaalin poiston vaihtamisesta, jos näyttö riittää
#
# Mitään ei muuteta: tuotantomallin vaihto on aina käyttäjän päätös. Epävarmuus lasketaan arpomalla kokonaisia
# otteluita, koska saman ottelun pelaajien tulokset riippuvat toisistaan.
#
# Ajo: python mallien_seuranta.py

# ===== ASETUKSET =====
SARJAT = {"Liiga": "pelaajavarjo.json", "NHL": "nhl_pelaajavarjo.json"}
NHL_ARKISTO = "nhl_varjoarkisto_*.json"      # ratkaistujen pelien vanhat versiot (nhl_paivitys.arkistoi)
TULOSTIEDOSTO = "mallien_seuranta.json"
PAINOT = [0, 0.25, 0.5, 0.75, 0.9, 1]
TAVAT = ["suhde", "tasan"]   # marginaalin poisto, ks. reilu_tn
NYKYINEN = (MARKKINA_PAINO, "suhde")
OTOKSIA = 1000               # arvontoja 95 %:n väliin
MIN_PELIT = 30               # tätä vähemmästä ei päätellä mitään
VALINTAOSUUS = 0.6           # vaihtoehto valitaan vanhimmista peleistä, ja uusimmat varmistavat sen
MIN_VARMISTUS = 60           # varmistavia pelejä ennen kuin vaihtoa ehdotetaan


# ===== LASKENTA =====
def reilu_tn(kerroin, suhde_tn, tapa):
    # Kambin todennäköisyys ilman marginaalia. Varjossa on kerroin ja suhteessa poistettu tn, joista myös
    # vastakkaisen vaihtoehdon hinta saadaan takaisin.
    #   suhde: marginaali poistetaan molemmista suhteessa hintaan (nykyinen tapa)
    #   tasan: marginaali jaetaan tasan molemmille. Kahden vaihtoehdon markkinassa sama kuin Shinin menetelmä,
    #          ja se laskee epätodennäköisen vaihtoehdon osuutta enemmän
    if tapa == "suhde":
        return suhde_tn
    kylla = 1 / kerroin
    ei = kylla / suhde_tn - kylla
    return min(max(kylla - (kylla + ei - 1) / 2, 0.005), 0.995)


def log_loss(tn, osui):
    tn = min(max(tn, 0.001), 0.999)
    return -math.log(tn if osui else 1 - tn)


def vali(rivit, arvo):
    # -> (keskiarvo, ala, ylä): 95 %:n väli, jossa arvotaan kokonaisia otteluita
    pelit = {}
    for r in rivit:
        s = pelit.setdefault(r["avain"], [0.0, 0])
        s[0] += arvo(r)
        s[1] += 1
    summat = list(pelit.values())
    arpa = random.Random(1)
    tulokset = []
    for _ in range(OTOKSIA):
        otos = arpa.choices(summat, k=len(summat))
        tulokset.append(sum(s for s, _ in otos) / sum(n for _, n in otos))
    tulokset.sort()
    keski = sum(s for s, _ in summat) / sum(n for _, n in summat)
    return tuple(round(x, 5) for x in (keski, tulokset[int(0.025 * OTOKSIA)], tulokset[int(0.975 * OTOKSIA) - 1]))


def muutetut(varjo):
    # Pelit, joiden kirjattu ennuste, kerroin tai vihjepäätös ei enää vastaa sinettiään. Ennen 23.12.2026
    # kirjatuilla riveillä sinettiä ei ole, joten niiden muuttumattomuuden näyttää vain Git-historia.
    return [avain for avain, peli in varjo.items()
            if any(v.get("sinetti") and v["sinetti"] != sinetti(v) for v in varjon_versiot(peli))]


def lue_rivit(varjo, kuvat):
    # Ratkaistut varjoennusteet vanhimmasta uusimpaan: yksi rivi / pelaaja / vetotyyppi. Seurattava versio on
    # lukittu ennen peliä. Pelaaja, joka ei pelannut, jää pois (veto olisi mitätöity).
    rivit = []
    for avain, peli in sorted(varjo.items(), key=lambda x: (x[1]["pvm"], x[0])):
        if peli.get("tulokset") is None:
            continue
        toteumat = toteutuneet(peli["tulokset"])
        viimeiset = viimeiset_kertoimet(peli, kuvat.get(avain, []))
        verrokki = peli.get("verrokki") or {}
        vanhat = {e[0]: e for e in verrokki.get("ennusteet", [])}
        for ennuste in peli["ennusteet"]:
            pid = str(ennuste[0])
            if ennuste[0] not in toteumat:
                continue
            for i, tyyppi in enumerate(peli.get("sarakkeet") or PERUS_SARAKKEET, 1):
                osui = osuiko(toteumat[ennuste[0]], tyyppi)
                if osui is None:
                    continue
                kerroin, reilu = (peli.get("kertoimet") or {}).get(pid, {}).get(tyyppi) or (None, None)
                rivit.append({"avain": avain, "pvm": peli["pvm"], "versio": peli.get("versio"), "tyyppi": tyyppi,
                              "malli": ennuste[i], "verrokin_versio": verrokki.get("versio"),
                              "verrokki": vanhat[ennuste[0]][i] if ennuste[0] in vanhat else None, "kerroin": kerroin, "reilu": reilu, "osui": osui,
                              "vihje": tyyppi in (peli.get("vihjeet") or {}).get(pid, {}),
                              "viimeinen": viimeiset.get((pid, tyyppi))})
    return rivit


def viimeiset_kertoimet(peli, kuvat):
    # Kambin viimeinen tallennettu hinta ennen peliä: {(pelaaja_id, vetotyyppi): [kerroin, reilu]}. Mukana vain
    # seurattavan version jälkeen haetut, muuten muutosta ei ole voitu mitata.
    alku = pelaajakertoimet.aikaleima(peli["kertoimet_haettu"]) if peli.get("kertoimet_haettu") else None
    if alku is None:
        return {}
    haut = [(v["kertoimet_haettu"], v.get("kertoimet")) for v in varjon_versiot(peli) if v.get("kertoimet_haettu")]
    haut += [(k["kambi_haettu"], k.get("kambi")) for k in kuvat if k.get("kambi_haettu")
             and not (k.get("alkaa") and pelaajakertoimet.aikaleima(k["aika"]) >= pelaajakertoimet.aikaleima(k["alkaa"]))]
    tulos = {}
    for haettu, kertoimet in sorted(haut, key=lambda x: pelaajakertoimet.aikaleima(x[0])):
        if pelaajakertoimet.aikaleima(haettu) > alku:
            for pid, tyypit in (kertoimet or {}).items():
                for tyyppi, veto in tyypit.items():
                    tulos[(pid, tyyppi)] = veto
    return tulos


def osuvuus(rivit):
    # Yhden ryhmän tunnusluvut. poikkeama = ennuste − toteuma: väli kokonaan yli nollan = malli yliarvioi
    keski, ala, yla = vali(rivit, lambda r: r["malli"] - r["osui"])
    tulos = {"n": len(rivit), "peleja": len({r["avain"] for r in rivit}), "poikkeama": [keski, ala, yla],
             "brier": round(sum((r["malli"] - r["osui"]) ** 2 for r in rivit) / len(rivit), 5),
             "log_loss": round(sum(log_loss(r["malli"], r["osui"]) for r in rivit) / len(rivit), 5)}
    tulos["arvio"] = "ei tarpeeksi pelejä" if tulos["peleja"] < MIN_PELIT else \
        "yliarvioi" if ala > 0 else "aliarvioi" if yla < 0 else "ei todettua vinoumaa"
    return tulos


def vertaa_versioita(rivit):
    # Uudempi ja vanhempi malliversio samoilla vedoilla: log loss -ero, negatiivinen = uudempi on parempi.
    # Molemmat on tallennettu ennen peliä samasta datasta, joten ero johtuu vain laskentatavasta. "hinnoitellut" =
    # vain vedot, joille vetoyhtiö antoi kertoimen: version pitää olla parempi niissä, joita voi pelata
    ryhmat = {}
    for r in rivit:
        if r["verrokki"] is not None:
            uusi, vanha = sorted([(r["versio"], r["malli"]), (r["verrokin_versio"], r["verrokki"])], reverse=True)
            r = {"avain": r["avain"], "kerroin": r["kerroin"], "tyyppi": r["tyyppi"],
                 "ero": log_loss(uusi[1], r["osui"]) - log_loss(vanha[1], r["osui"])}
            ryhmat.setdefault((uusi[0], vanha[0]), {}).setdefault(r["tyyppi"], []).append(r)
    tulos = {}
    for (uusi, vanha), tyypit in ryhmat.items():
        for tyyppi, joukko in tyypit.items():
            tulos.setdefault(f"{uusi} vs {vanha}", {})[tyyppi] = {
                nimi: versioero(rivit_, uusi, vanha) for nimi, rivit_ in [
                    ("kaikki", joukko), ("hinnoitellut", [r for r in joukko if r["kerroin"]])] if rivit_}
    return tulos


def versioero(rivit, uusi, vanha):
    ero = vali(rivit, lambda r: r["ero"])
    peleja = len({r["avain"] for r in rivit})
    return {"n": len(rivit), "peleja": peleja, "log_loss_ero": ero,
            "arvio": "ei tarpeeksi pelejä" if peleja < MIN_PELIT else f"versio {uusi} parempi" if ero[2] < 0
            else f"versio {vanha} parempi" if ero[1] > 0 else "ei todettua eroa"}


def yhdistetty(r, vaihtoehto):
    paino, tapa = vaihtoehto
    return sido_markkinaan(r["malli"], reilu_tn(r["kerroin"], r["reilu"], tapa), paino)


def vertaa_vaihtoehtoja(rivit):
    # Markkinan paino ja marginaalin poisto samoilla vedoilla. Vaihtoehto valitaan vanhimmista peleistä ja
    # testataan uudemmilla, joita valinnassa ei käytetty: muuten monesta vaihtoehdosta löytyisi sattumalta "paras".
    rivit = [r for r in rivit if r["reilu"]]
    pelit = list(dict.fromkeys(r["avain"] for r in rivit))
    if len(pelit) < MIN_PELIT:
        return {"peleja": len(pelit), "ehdotus": None, "syy": f"pelejä {len(pelit)}, tarvitaan vähintään {MIN_PELIT}"}
    vaihtoehdot = [(paino, tapa) for tapa in TAVAT for paino in PAINOT]

    def tulos(joukko, v):
        return sum(log_loss(yhdistetty(r, v), r["osui"]) for r in joukko) / len(joukko)

    vanhat = set(pelit[:int(len(pelit) * VALINTAOSUUS)])
    valinta = [r for r in rivit if r["avain"] in vanhat]
    varmistus = [r for r in rivit if r["avain"] not in vanhat]
    paras = min(vaihtoehdot, key=lambda v: tulos(valinta, v))
    ero = vali(varmistus, lambda r: log_loss(yhdistetty(r, paras), r["osui"]) - log_loss(yhdistetty(r, NYKYINEN), r["osui"]))
    varmistavia = len(pelit) - len(vanhat)
    if paras == NYKYINEN:
        ehdotus, syy = None, "nykyinen on paras"
    elif varmistavia < MIN_VARMISTUS:
        ehdotus, syy = None, f"varmistavia pelejä {varmistavia}, tarvitaan {MIN_VARMISTUS}"
    elif ero[2] >= 0:
        ehdotus, syy = None, "ero voi olla sattumaa"
    else:
        ehdotus, syy = list(paras), "parempi myös varmistavissa peleissä"
    return {"peleja": len(pelit), "varmistavia": varmistavia, "n": len(rivit), "nykyinen": list(NYKYINEN),
            "valittu": list(paras), "ero_varmistuksessa": ero, "ehdotus": ehdotus, "syy": syy,
            "log_loss": [[paino, tapa, round(tulos(rivit, (paino, tapa)), 5)] for paino, tapa in vaihtoehdot]}


def vihjeiden_tuotto(rivit):
    # Vain ennen peliä tallennetut vihjepäätökset ja silloin kirjattu Kambin kerroin
    vihjeet = [r for r in rivit if r["vihje"] and r["kerroin"]]
    if not vihjeet:
        return None
    muutokset = [r for r in vihjeet if r["viimeinen"]]
    return {"n": len(vihjeet), "peleja": len({r["avain"] for r in vihjeet}), "osui": sum(r["osui"] for r in vihjeet),
            "roi": vali(vihjeet, lambda r: r["kerroin"] * r["osui"] - 1),
            "clv": dict(n=len(muutokset), keski=vali(muutokset, lambda r: r["kerroin"] / r["viimeinen"][0] - 1))
            if muutokset else None}


def seuraa(varjo, kuvat):
    hylatyt = muutetut(varjo)
    rivit = lue_rivit({a: p for a, p in varjo.items() if a not in hylatyt}, kuvat)
    versiot = {}
    for r in rivit:
        versiot.setdefault(str(r["versio"]), []).append(r)
    tulos = {}
    for versio, joukko in versiot.items():
        tyypit = {}
        for r in joukko:
            tyypit.setdefault(r["tyyppi"], []).append(r)
        tulos[versio] = {"osuvuus": {t: osuvuus(j) for t, j in tyypit.items()}, "vihjeet": vihjeiden_tuotto(joukko)}
    return {"versiot": tulos, "versiovertailu": vertaa_versioita(rivit), "vaihtoehdot": vertaa_vaihtoehtoja(rivit), "muutetut": hylatyt}


# ===== TULOSTUS =====
def tulosta(sarja, tulos):
    def pros(x):
        return f"{x * 100:+.1f}"

    print(f"\n===== {sarja}: PELAAJAMALLIN SEURANTA =====")
    if tulos["muutetut"]:
        print("VAROITUS: kirjattua ennustetta on muutettu jälkikäteen, pelit jätettiin pois:", ", ".join(tulos["muutetut"]))
    if not tulos["versiot"]:
        print("Ei ratkaistuja varjoennusteita.")
        return
    for versio, v in tulos["versiot"].items():
        print(f"Malliversio {versio}")
        for tyyppi, o in v["osuvuus"].items():
            print(f"  {tyyppi:13} n {o['n']:5} ({o['peleja']} peliä) | Brier {o['brier']:.4f} | log loss {o['log_loss']:.4f}"
                  f" | ennuste − toteuma {pros(o['poikkeama'][0])} %-yks. [{pros(o['poikkeama'][1])}, {pros(o['poikkeama'][2])}]"
                  f" | {o['arvio']}")
        t = v["vihjeet"]
        if t:
            clv = f"CLV {pros(t['clv']['keski'][0])} % (n {t['clv']['n']})" if t["clv"] else "CLV: ei myöhempiä hintoja"
            print(f"  Vihjeet: n {t['n']}, osui {t['osui']}, ROI {pros(t['roi'][0])} % [{pros(t['roi'][1])}, {pros(t['roi'][2])}] | {clv}")
    for pari, tyypit in tulos["versiovertailu"].items():
        print(f"Malliversio {pari}, log loss -ero × 10 000 samoilla vedoilla (negatiivinen = uudempi parempi):")
        for tyyppi, ryhmat in tyypit.items():
            for nimi, o in ryhmat.items():
                keski, ala, yla = [x * 10000 for x in o["log_loss_ero"]]
                print(f"  {tyyppi:13} {nimi:12} n {o['n']:5} ({o['peleja']} peliä) | {keski:+.1f} [{ala:+.1f}, {yla:+.1f}]"
                      f" | {o['arvio']}")
    v = tulos["vaihtoehdot"]
    if "log_loss" in v:
        print(f"Markkinan paino ja marginaalin poisto, log loss {v['n']} vedosta ({v['peleja']} peliä), pienempi = parempi:")
        for tapa in TAVAT:
            print(f"  {tapa:6} " + "  ".join(f"{paino}: {x:.4f}" for paino, t, x in v["log_loss"] if t == tapa))
        print(f"  Vanhimmista peleistä valittu: paino {v['valittu'][0]}, {v['valittu'][1]}. Ero nykyiseen uusimmissa"
              f" {v['varmistavia']} pelissä {v['ero_varmistuksessa'][0]:+.4f} [{v['ero_varmistuksessa'][1]:+.4f}, {v['ero_varmistuksessa'][2]:+.4f}]")
    print("  Ehdotus: " + (f"markkinan paino {v['ehdotus'][0]}, marginaalin poisto \"{v['ehdotus'][1]}\"" if v["ehdotus"]
                           else "ei muutosta") + f" ({v['syy']})")


def liita_arkisto(varjo):
    for tiedosto in sorted(glob.glob(NHL_ARKISTO)):
        for avain, versiot in lue(tiedosto, {}).items():
            if avain in varjo:
                varjo[avain]["versiot"] = versiot + varjo[avain].get("versiot", [])
    return varjo


def aja():
    kuvat = pelaajakertoimet.lue_kaikki_kuvat(
        [pelaajakertoimet.KUVAT, pelaajakertoimet.KUVAT_NHL, pelaajakertoimet.KUVAT_SELAIN])
    tulos = {sarja: seuraa(liita_arkisto(lue(tiedosto, {})), kuvat) for sarja, tiedosto in SARJAT.items()}
    for sarja, t in tulos.items():
        tulosta(sarja, t)
    with open(TULOSTIEDOSTO, "w", encoding="utf-8") as tiedosto:
        json.dump(dict(tulos, laskettu=datetime.now(timezone.utc).isoformat(timespec="seconds")), tiedosto,
                  ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    aja()
