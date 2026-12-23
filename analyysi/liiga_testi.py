"""Liigan pelaajamallin walk-forward-testi: auttavatko peliaika, laukaukset, xG, ylivoima ja ketjukaverit?

python analyysi/liiga_testi.py    (ensin liiga_aineisto.py, vaatii numpyn)

Säätökaudet 2024–25 ja 2025–26: muuttujien valinta ja painot. Varmistuskausi 2026–27: vain tulos. Nykyisen mallin
(versio 7) asetukset on aikoinaan valittu samoilta kolmelta kaudelta, joten vertailu on hieman nykyisen mallin eduksi.
"""
import json
import pickle
import sys
from datetime import date

import numpy as np

from nhl_testi import JUURI, kalibraatio, laajenna, taulukko, valitse, vertaa

sys.path.insert(0, str(JUURI.parent))
import mallien_seuranta as ms  # noqa: E402
import pelaajamalli as pm  # noqa: E402

VARMISTUS = date(2026, 9, 1)


class Aineisto:
    def __init__(self):
        with open(JUURI / "data" / "liiga" / "aineisto.pkl", "rb") as tiedosto:
            data = pickle.load(tiedosto)
        r = self.rivit = data["rivit"]
        self.n = len(r)
        self.i = {k: n for n, k in enumerate(data["summat"])}
        self.kertymat = np.array([x["kertymat"] for x in r])
        self.odotetut = np.array([x["odotetut"] for x in r])
        rooli = np.array([x["roolitaso"] for x in r])
        self.rooli = rooli / np.maximum(rooli[:, :1], 1e-9)               # roolin keskiarvo peliä kohti
        self.viime = np.full((self.n, 20, len(self.i)), np.nan)
        self.viime_rooli = np.full((self.n, 20), np.nan)
        for j, x in enumerate(r):
            if len(x["viime"]):
                self.viime[j, -len(x["viime"]):] = x["viime"]
                self.viime_rooli[j, -len(x["viime"]):] = x["viime_rooli"]
        for k in ("oma", "muu", "liiga"):
            setattr(self, k, np.array([x[k] for x in r]))
        self.t_m, self.t_s, self.toi = [np.array([x[k] for x in r], float) for k in ("m", "s", "toi")]
        self.t_p = self.t_m + self.t_s
        self.lam = {"m": np.array([x["lam_m"] for x in r]), "s": np.array([x["lam_s"] for x in r])}
        self.pelit = np.array([x["n"] for x in r])
        self.peli = np.array([x["avain"] for x in r])
        self.paivat = np.array([x["pvm"].toordinal() for x in r])
        self.varmistus = np.array([x["pvm"] >= VARMISTUS for x in r])


def muuttujat(d):
    f = {}
    w, e, i = d.kertymat[:, 0], d.odotetut, d.i
    pelattu = d.pelit > 0
    # Pelaajan pelaamien roolien keskitaso peliä kohti. Ei riipu illan roolista, joten kerroin sopii tuotannossa
    # pelaajan tasoon (pelaajan_tasot), jonka sivu kertoo illan roolilla
    pelatut = np.where(pelattu[:, None], e / np.maximum(e[:, :1], 1e-9), d.rooli)

    def taso(k, kutistus):
        # Pelaajan taso roolin keskitasoon nähden tilastolla k. kutistus = keskivertopelejä
        lisa = kutistus * pelatut[:, i[k]]
        return np.log((w[:, i[k]] + lisa + 1e-9) / (e[:, i[k]] + lisa + 1e-9))

    def viime(k, pelia):
        x = d.viime[:, -pelia:, i[k]]
        maara = (~np.isnan(x)).sum(1)
        return np.nansum(x, 1), maara
    maalit, syotot = taso("m", 20), taso("s", 20)
    f["xG-taso"] = taso("xg", 10)
    f["xG-taso − maalitaso"] = taso("xg", 10) - maalit
    f["laukaustaso"] = taso("l", 5)
    f["laukaustaso − maalitaso"] = taso("l", 5) - maalit
    f["maalitaso"], f["syöttötaso"] = maalit, syotot
    f["peliaikataso"] = taso("toi", 2)
    # Vakio 1 piste: joissakin rooleissa ylivoimapisteitä ei ole lainkaan
    f["yv-pisteiden taso"] = np.log((w[:, i["m_yv"]] + w[:, i["s_yv"]] + 1) / (e[:, i["m_yv"]] + e[:, i["s_yv"]] + 1))
    f["Corsi-osuus"] = (w[:, i["cf"]] + 100) / (w[:, i["cf"]] + w[:, i["ca"]] + 200) - 0.5
    f["hyökkäysalueen aloitukset"] = (w[:, i["oz"]] + 50) / (w[:, i["oz"]] + w[:, i["dz"]] + 100) - 0.5
    f["blokatut laukaukset"] = taso("sulj", 10)
    for a in (3, 5, 10):
        s, n = viime("toi", a)
        f[f"peliaika {a} viime peliä vs pelatut roolit"] = np.log(
            (s + 2 * pelatut[:, 1]) / (np.nansum(d.viime_rooli[:, -a:], 1) + 2 * pelatut[:, 1]))
    s3, n3 = viime("toi", 3)
    s20, n20 = viime("toi", 20)
    f["peliaika 3 vs 20 peliä"] = np.where(pelattu, np.log((s3 / np.maximum(n3, 1) + 60) / (s20 / np.maximum(n20, 1) + 60)), 0)
    for a in (5, 10, 20):
        for nimi, sarakkeet, k in (("pisteet", ("m", "s"), 3), ("xG", ("xg",), 0.7), ("laukaukset", ("l",), 5)):
            s = sum(viime(c, a)[0] for c in sarakkeet)
            n = viime("m", a)[1]
            pitka = sum(w[:, i[c]] for c in sarakkeet) / np.maximum(w[:, 0], 1e-9) * n
            f[f"vire {a}: {nimi}"] = np.where(pelattu, np.log((s + k) / (pitka + k)), 0)
    yv, _ = viime("m_yv", 20)
    yvs, n = viime("s_yv", 20)
    f["yv-pisteitä 20 viime pelissä"] = (yv + yvs) / np.maximum(n, 1)

    def joukkue(taulu, sarake, k=15):
        ka = d.liiga[:, sarake] / d.liiga[:, 8]
        return np.log((taulu[:, sarake] + k * ka) / (taulu[:, 8] + k) / ka)
    yv_osuus = f["yv-pisteitä 20 viime pelissä"] * 5
    f["vastustaja: päästetyt laukaukset"] = joukkue(d.muu, 4)
    f["vastustaja: päästetty xG"] = joukkue(d.muu, 5)
    f["vastustajan antamat ylivoimat"] = joukkue(d.muu, 6)
    f["vastustajan ylivoimat × yv-osuus"] = joukkue(d.muu, 6) * yv_osuus
    f["vastustajan alivoima × yv-osuus"] = joukkue(d.muu, 7) * yv_osuus
    f["oma joukkue: xG"] = joukkue(d.oma, 1)
    f["oma joukkue: laukaukset"] = joukkue(d.oma, 0)
    f["oma joukkue: ylivoimat"] = joukkue(d.oma, 2)

    def ka(nimi):
        return np.array([np.log(np.mean(x[nimi])) if x[nimi] else 0.0 for x in d.rivit])
    f["ketjukaverien taso"] = ka("kaverit")
    f["puolustusparin tai ketjun taso"] = ka("toinen_osa")
    f["samoja ketjukavereita"] = np.array([x["samat_kaverit"] / x["kavereita"] if x["kavereita"] else 0.5 for x in d.rivit])
    f["rooli vaihtui"] = np.array([float(bool(x["ed_rooli"]) and x["ed_rooli"] != x["rooli"]) for x in d.rivit])

    def nousu(x):
        if not x["ed_rooli"] or x["ed_rooli"][0] != x["rooli"][0]:
            return 0.0
        return float(np.clip(int(x["ed_rooli"][1:]) - int(x["rooli"][1:]), -3, 3))
    f["nousi ylempään ketjuun"] = np.array([nousu(x) for x in d.rivit])
    f["koti"] = np.array([x["koti"] for x in d.rivit]) - 0.5
    tauko = np.array([x["tauko"] for x in d.rivit])
    f["pelasi eilen"] = (tauko == 1).astype(float)
    f["paluu yli 10 pv tauolta"] = (pelattu & (tauko > 10)).astype(float)
    f["uusi joukkue"] = np.array([float(x["n"] > 0 and not x["sama_joukkue"]) for x in d.rivit])
    f["vähän pelejä (alle 20)"] = (d.pelit < 20).astype(float)
    f["puolustaja"] = np.array([float(x["pp"] == "P") for x in d.rivit]) - 0.35
    f["ykkösketju"] = np.array([float(x["rooli"] in ("H1", "P1")) for x in d.rivit])
    f["ottelukerroin"] = np.log(np.array([x["kerroin"] for x in d.rivit]))
    return f


def markkina(d, korjaus):
    # Versiot 7 ja 8 yksin ja Kambin reiluun todennäköisyyteen sidottuna. Mukana vedot, joista Kambin hinta on
    # tallennettu varjokirjanpitoon ennen peliä. Kerroin on oikea, ei arvio
    with open(JUURI.parent / pm.VARJO, encoding="utf-8") as tiedosto:
        varjo = json.load(tiedosto)
    paikat = {(x["avain"], x["id"]): i for i, x in enumerate(d.rivit)}
    rivit = []
    for avain, peli in varjo.items():
        for r in ms.lue_rivit({avain: dict(peli, ennusteet=[[e[0]] + [e[0]] * (len(e) - 1) for e in peli["ennusteet"]])}, {}):
            i = paikat.get((avain, r["malli"]))            # malli-kentässä kulkee tässä pelaajan id
            if r["reilu"] and i is not None:
                lam = [[d.lam[x][i] * (korjaus[i, j] if versio == 8 else 1) for j, x in enumerate("ms")] for versio in (7, 8)]
                r["v7"], r["v8"] = [pm.todennakoisyydet(*x)[r["tyyppi"]] for x in lam]
                rivit.append(r)
    print(f"\nMARKKINA: {len(rivit)} vetoa, {len({r['avain'] for r in rivit})} peliä. Log loss, markkinan paino:")
    painot = [0, 0.25, 0.5, 0.75, 0.9, 1]

    def ll(r, versio, w, tapa="tasan"):
        return ms.log_loss(pm.sido_markkinaan(r[versio], ms.reilu_tn(r["kerroin"], r["reilu"], tapa), w), r["osui"])
    for versio in ("v7", "v8"):
        for tapa in ms.TAVAT:
            print(f"  {versio}, marginaali {tapa:6}" + "  ".join(
                f"{w}: {np.mean([ll(r, versio, w, tapa) for r in rivit]):.4f}" for w in painot))
    for w in painot[:-1]:
        ero = ms.vali(rivit, lambda r: ll(r, "v8", w) - ll(r, "v7", w))
        mark = ms.vali(rivit, lambda r: ll(r, "v8", w) - ll(r, "v8", 1))
        print(f"  paino {w}: versio 8 − versio 7 {ero[0] * 1e4:+.0f} [{ero[1] * 1e4:+.0f}, {ero[2] * 1e4:+.0f}]"
              f" | versio 8 − pelkkä markkina {mark[0] * 1e4:+.0f} [{mark[1] * 1e4:+.0f}, {mark[2] * 1e4:+.0f}]  (× 10 000)")
    print("  Kaikki vedot, joilla mallin oma value on yli rajan, Kambin tallennetulla kertoimella:")
    for versio in ("v7", "v8"):
        for raja in (0, 0.08):
            v = [r for r in rivit if r[versio] * r["kerroin"] - 1 >= raja]
            roi = ms.vali(v, lambda r: r["osui"] * r["kerroin"] - 1)
            print(f"    {versio} value ≥ {raja:.0%}: n {len(v)}, odotus {np.mean([r[versio] * r['kerroin'] - 1 for r in v]):+.1%},"
                  f" ROI {roi[0]:+.1%} [{roi[1]:+.0%}, {roi[2]:+.0%}]")
    kaikki = ms.vali(rivit, lambda r: r["osui"] * r["kerroin"] - 1)
    print(f"    vertailu, kaikki vedot: ROI {kaikki[0]:+.1%} [{kaikki[1]:+.0%}, {kaikki[2]:+.0%}]")


def main():
    d = Aineisto()
    saato, varm = ~d.varmistus, d.varmistus
    print(f"Säätökaudet {saato.sum()} riviä, {len(set(d.peli[saato]))} peliä | varmistuskausi {varm.sum()} riviä, {len(set(d.peli[varm]))} peliä")
    f = muuttujat(d)
    print("\nMUUTTUJIEN VALINTA, vain säätökaudet")
    valitut = valitse(d, d.lam, f, saato)
    laaja, painot = laajenna(d, d.lam, f, valitut, saato)
    for laji in "ms":
        print(f"  {laji}: taso {painot[laji][0]:+.3f}", {n: round(float(b), 3) for n, b in zip(valitut[laji], painot[laji][1:])})
    print("\nVARMISTUSKAUSI 2026–27 (ei käytetty valintoihin)")
    korjaus = np.array([x["korjaus"] for x in d.rivit])
    v8 = {"m": d.lam["m"] * korjaus[:, 0], "s": d.lam["s"] * korjaus[:, 1]}        # tuotantokoodin versio 8
    taulukko(d, {"versio 7": d.lam, "sovitettu": laaja, "versio 8": v8}, varm)
    print("\nEROT varmistuskaudella: log loss × 10 000, negatiivinen = parempi, * = 95 %:n väli ei sisällä nollaa")
    vertaa(d, "sovitettu vs versio 7", laaja, d.lam, varm)
    vertaa(d, "versio 8 vs versio 7", v8, d.lam, varm)
    for raja, nimi in [(date(2025, 7, 1), "2024–25"), (VARMISTUS, "2025–26")]:
        kausi = saato & (d.paivat < raja.toordinal()) & (d.paivat >= raja.toordinal() - 365)
        vertaa(d, f"versio 8, säätökausi {nimi}", v8, d.lam, kausi)
    markkina(d, korjaus)
    print("\nKALIBRAATIO varmistuskaudella: versio 7")
    kalibraatio(d, d.lam, varm)
    print("KALIBRAATIO varmistuskaudella: versio 8")
    kalibraatio(d, v8, varm)
    print("\nMUUTTUJAT YKSI KERRALLAAN, varmistuskausi (vain raportti, ei valintaperuste)")
    taso, _ = laajenna(d, d.lam, f, {k: [] for k in "ms"}, saato)
    vertaa(d, "pelkkä tasokorjaus", taso, d.lam, varm)
    for nimi in f:
        uusi, _ = laajenna(d, d.lam, f, {k: [nimi] for k in "ms"}, saato)
        vertaa(d, nimi, uusi, taso, varm)
    with open(JUURI / "data" / "liiga" / "tulos.pkl", "wb") as tiedosto:
        pickle.dump({"valitut": valitut, "painot": painot}, tiedosto)


if __name__ == "__main__":
    main()
