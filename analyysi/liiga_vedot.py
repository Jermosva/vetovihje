"""Miksi Liigan pelaajavedot ovat olleet tappiolla? Lukee vain kirjatut vedot, tulokset ja varjokirjanpidon.

python analyysi/liiga_vedot.py

Odotettu tuotto lasketaan kahdella tavalla: vedon kirjaushetken oman todennäköisyyden ja Kambin marginaalista
puhdistetun todennäköisyyden mukaan. Toteutuneen ja odotetun ero on sattumaa vain, jos se mahtuu väliin.
"""
import json
import math
import random
from datetime import datetime
from pathlib import Path

JUURI = Path(__file__).resolve().parent.parent
PAINOT = [0, 0.25, 0.5, 0.7, 0.8, 0.9, 1.0]
SARAKKEET = ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2"]


def lue(nimi):
    return json.loads((JUURI / nimi).read_text(encoding="utf-8"))


def aika(teksti):
    return datetime.fromisoformat(teksti.replace("Z", "+00:00"))


def vali(ryhmat, laske, kertoja=2000):
    # 95 %:n väli: arvotaan kokonaisia ryhmiä (otteluita), koska saman ottelun vedot riippuvat toisistaan
    arpa = random.Random(1)
    ryhmat = list(ryhmat)
    tulokset = sorted(laske([x for r in arpa.choices(ryhmat, k=len(ryhmat)) for x in r]) for _ in range(kertoja))
    return tulokset[int(0.025 * kertoja)], tulokset[int(0.975 * kertoja)]


def ryhmittele(rivit, avain):
    ryhmat = {}
    for r in rivit:
        ryhmat.setdefault(avain(r), []).append(r)
    return ryhmat


def sido(malli, markkina, paino):
    # Sama sekoitus kuin pelaajamalli.sido_markkinaan
    def logit(p):
        p = min(max(p, 0.001), 0.999)
        return math.log(p / (1 - p))
    return 1 / (1 + math.exp(-((1 - paino) * logit(malli) + paino * logit(markkina))))


def vedot():
    tulokset, varjo = lue("pelaajavedot_tulokset.json"), lue("pelaajavarjo.json")
    rivit = []
    for v in lue("pelaajavedot.json"):
        tulos = tulokset.get(v["id"])
        if not tulos or tulos["tila"] == "mitätöity":
            continue
        kambi = ((varjo.get(v["avain"]) or {}).get("kertoimet") or {}).get(str(v["pelaaja_id"]), {}).get(
            v["tyyppi"] + "_" + str(v["raja"]))
        reilu = v.get("kambi_reilu") or (kambi or [None, None])[1]
        rivit.append(dict(v, osui=int(tulos["tila"] == "osui"), reilu=reilu,
                          myohassa=bool(v.get("kirjattu")) and aika(v["kirjattu"]) >= aika(v["alkaa"])))
    return rivit


def roi(rivit):
    return sum(r["kerroin"] * r["osui"] - 1 for r in rivit) / len(rivit)


def tulosta_vedot(nimi, rivit):
    if not rivit:
        return
    omat = sum(r["kerroin"] * r["tn"] - 1 for r in rivit) / len(rivit)
    reilut = [r for r in rivit if r["reilu"]]
    markkina = sum(r["kerroin"] * r["reilu"] - 1 for r in reilut) / len(reilut) if reilut else None
    ala, yla = vali(ryhmittele(rivit, lambda r: r["avain"]).values(), roi)
    print(f"  {nimi:34} n {len(rivit):3} | oma odotus {omat:+7.1%} | markkinan odotus "
          f"{'–' if markkina is None else format(markkina, '+7.1%'):>7} (n {len(reilut):2}) | toteutui {roi(rivit):+7.1%} [{ala:+.0%}, {yla:+.0%}]")


def varjorivit():
    # Kaikki varjon ennusteet, joille on markkinan todennäköisyys, ei vain pelatut vedot
    rivit = []
    for avain, peli in lue("pelaajavarjo.json").items():
        if peli.get("tulokset") is None:
            continue
        toteumat = {r[0]: r for r in peli["tulokset"]}
        for ennuste in peli["ennusteet"]:
            tulos = toteumat.get(ennuste[0])
            if tulos is None:
                continue
            maarat = {"maalit": tulos[1], "syotot": tulos[2], "pisteet": tulos[1] + tulos[2]}
            for i, tyyppi in enumerate(peli.get("sarakkeet") or SARAKKEET, 1):
                kambi = ((peli.get("kertoimet") or {}).get(str(ennuste[0])) or {}).get(tyyppi)
                laji, raja = tyyppi.split("_")
                rivit.append({"avain": avain, "tyyppi": tyyppi, "versio": peli.get("versio"), "malli": ennuste[i],
                              "kerroin": kambi and kambi[0], "reilu": kambi and kambi[1], "osui": int(maarat[laji] >= int(raja))})
    return rivit


def logloss(p, osui):
    p = min(max(p, 0.001), 0.999)
    return -math.log(p if osui else 1 - p)


def main():
    rivit = vedot()
    print("===== KIRJATUT VEDOT (tasapanos) =====")
    tulosta_vedot("kaikki", rivit)
    tulosta_vedot("kirjattu ennen version 5 sidontaa", [r for r in rivit if "markkina_tn" not in r])
    tulosta_vedot("kirjattu sidonnan jälkeen", [r for r in rivit if "markkina_tn" in r])
    tulosta_vedot("  näistä kirjattu pelin alettua", [r for r in rivit if r["myohassa"]])
    for tyyppi, joukko in sorted(ryhmittele(rivit, lambda r: r["tyyppi"] + "_" + str(r["raja"])).items()):
        tulosta_vedot(tyyppi, joukko)
    for nimi, ehto in [("kerroin alle 3", lambda k: k < 3), ("kerroin 3–5", lambda k: 3 <= k < 5), ("kerroin vähintään 5", lambda k: k >= 5)]:
        tulosta_vedot(nimi, [r for r in rivit if ehto(r["kerroin"])])

    kaikki = varjorivit()
    print("\n===== MALLIN KALIBRAATIO VARJOSSA (kaikki pelanneet) =====")
    for tyyppi, joukko in sorted(ryhmittele(kaikki, lambda r: r["tyyppi"]).items()):
        ero = vali(ryhmittele(joukko, lambda r: r["avain"]).values(), lambda x: sum(r["osui"] - r["malli"] for r in x) / len(x), 500)
        print(f"  {tyyppi:10} n {len(joukko):5} | malli {sum(r['malli'] for r in joukko) / len(joukko):6.1%}"
              f" | toteutui {sum(r['osui'] for r in joukko) / len(joukko):6.1%} | ero 95 % [{ero[0]:+.1%}, {ero[1]:+.1%}]")

    print("\n===== MARKKINAN PAINO (log loss, sama joukko, pienempi = parempi) =====")
    markkinalliset = [r for r in kaikki if r["reilu"]]
    for tyyppi, joukko in [("kaikki", markkinalliset)] + sorted(ryhmittele(markkinalliset, lambda r: r["tyyppi"]).items()):
        summat = [sum(logloss(sido(r["malli"], r["reilu"], w), r["osui"]) for r in joukko) / len(joukko) for w in PAINOT]
        ero = vali(ryhmittele(joukko, lambda r: r["avain"]).values(),
                   lambda x: sum(logloss(r["malli"], r["osui"]) - logloss(r["reilu"], r["osui"]) for r in x) / len(x), 500)
        print(f"  {tyyppi:10} n {len(joukko):5} | " + "  ".join(f"{w}: {s:.4f}" for w, s in zip(PAINOT, summat))
              + f" | malli − markkina [{ero[0]:+.4f}, {ero[1]:+.4f}]")

    print("\n===== TUOTTO KAMBIN OMILLA HINNOILLA, jos pelattaisiin kaikki, joissa pelkkä malli näkee valueta =====")
    for raja in (0.0, 0.05, 0.10, 0.20):
        joukko = [r for r in markkinalliset if r["malli"] * r["kerroin"] - 1 >= raja]
        if joukko:
            ala, yla = vali(ryhmittele(joukko, lambda r: r["avain"]).values(), roi, 500)
            print(f"  mallin value ≥ {raja:4.0%} | n {len(joukko):4} | mallin odotus "
                  f"{sum(r['malli'] * r['kerroin'] - 1 for r in joukko) / len(joukko):+6.1%} | markkinan odotus "
                  f"{sum(r['reilu'] * r['kerroin'] - 1 for r in joukko) / len(joukko):+6.1%} | toteutui {roi(joukko):+6.1%} [{ala:+.0%}, {yla:+.0%}]")


if __name__ == "__main__":
    main()
