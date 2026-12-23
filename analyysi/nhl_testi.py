"""NHL-pelaajamallin walk-forward-testi: nykyinen malli vastaan uudet muuttujat yksi kerrallaan ja yhdessä.

python analyysi/nhl_testi.py    (ensin nhl_lataa.py ja nhl_aineisto.py, vaatii numpyn)

Säätökausi 2025–26: tästä sovitetaan muuttujien painot. Varmistuskausi 2026–27: tällä mitataan hyöty, eikä sitä
käytetä valintaan. Perusmalli on nhl_pelaajamalli.pelaajan_odotus_v1 (versio 1). Uusi muuttuja kertoo
perusmallin odotuksen (exp(paino × muuttuja)), joten samaa tietoa ei lasketa kahteen kertaan: paino mittaa vain
sen, mitä perusmallista puuttuu.

python analyysi/nhl_testi.py --yksittain    myös jokaisen muuttujan hyöty erikseen (noin 40 s lisää)
"""
import json
import pickle
import sys
from datetime import date
from pathlib import Path

import numpy as np

JUURI = Path(__file__).resolve().parent
sys.path.insert(0, str(JUURI.parent))
import nhl_pelaajamalli as nhl  # noqa: E402

VEDOT = {"maalit_1": ("m", 1), "syotot_1": ("s", 1), "pisteet_1": ("p", 1), "pisteet_2": ("p", 2),
         "laukaukset_2": ("l", 2), "laukaukset_3": ("l", 3), "laukaukset_4": ("l", 4)}
VARMISTUS = date(2026, 9, 1)
ARPA = np.random.default_rng(1)


# ===== AINEISTO TAULUKOIKSI =====
class Aineisto:
    def __init__(self, polku):
        with open(polku, "rb") as tiedosto:
            data = pickle.load(tiedosto)
        self.i = {k: n for n, k in enumerate(data["summat"])}
        r = data["rivit"]
        self.n = len(r)
        self.rivit = r
        self.pitka = np.array([x["pitka"] for x in r])
        self.muistit = np.concatenate([self.pitka[:, None], np.array([x["muistit"] for x in r])], axis=1)
        self.paivat = np.array([x["pvm"].toordinal() for x in r])
        self.perus = np.array([x["perus"] for x in r])
        self.pelit = np.array([x["n"] for x in r])
        self.viime = np.full((self.n, 20, len(self.i)), np.nan)          # uusin viimeisenä
        for j, x in enumerate(r):
            if len(x["viime"]):
                self.viime[j, -len(x["viime"]):] = x["viime"]
        for k in ("m", "s", "l", "toi", "kerroin", "lepo", "lepo_v", "tiheys", "tauko", "puuttuu"):
            setattr(self, "t_" + k if k in ("m", "s", "l", "toi") else k, np.array([x[k] for x in r], float))
        for k in ("koti", "edellisessa", "sama_joukkue", "vahti_tuttu"):
            setattr(self, k, np.array([x[k] for x in r], bool))
        for k in ("oma", "muu", "liiga", "vahti"):
            setattr(self, k, np.array([x[k] for x in r]))
        self.pp = np.array([x["pp"] for x in r])
        self.peli = np.array([x["peli"] for x in r])
        self.varmistus = np.array([x["pvm"] >= VARMISTUS for x in r])
        self.t_p = self.t_m + self.t_s

    def w(self, k):
        return self.pitka[:, self.i[k]]

    def q(self, k):
        # Pelipaikan keskitaso sekuntia kohti
        return self.perus[:, self.i[k]] / self.perus[:, 0]

    def ka(self, k, pelia):
        # Viimeisten pelien keskiarvo, puuttuvilla pelipaikan keskiarvo
        x = self.viime[:, -pelia:, self.i[k]]
        maara = (~np.isnan(x)).sum(1)
        return np.where(maara == 0, self.perus[:, self.i[k]] / self.perus[:, -1], np.nansum(x, 1) / np.maximum(maara, 1))


def perusmalli(d, a=nhl.ASETUKSET_V1, peliaika=None, xg_paino=0.0):
    # Sama laskenta kuin nhl_pelaajamalli.pelaajan_odotus_v1, kaikille riveille kerralla
    aika = d.w("toi")
    tahti = {}
    for k in "msl":
        kutistus = a["kutistus_" + k] * 3600
        tahti[k] = (d.w(k) + kutistus * d.q(k)) / (aika + kutistus)
    laukauksista = tahti["l"] * d.q("m") / d.q("l")
    tahti["m"] = (1 - a["laukaus_paino"]) * tahti["m"] + a["laukaus_paino"] * laukauksista
    if xg_paino:
        kutistus = a["kutistus_m"] * 3600
        xg = (d.w("xg") + kutistus * d.q("xg")) / (aika + kutistus) * d.q("m") / d.q("xg")
        tahti["m"] = (1 - xg_paino) * tahti["m"] + xg_paino * xg
    toi = d.ka("toi", nhl.PELIAIKA_PELIT) if peliaika is None else peliaika
    ok = d.kerroin ** a["ottelukerroin"]
    return {"m": tahti["m"] * toi * ok, "s": tahti["s"] * toi * ok, "l": tahti["l"] * toi}


def odotettu_aika(d, k, lyhyt, pitka, paino, kutistus=0.0):
    # Peliaika: lyhyen ja pitkän keskiarvon sekoitus. kutistus = peliä pelipaikan keskiarvoa
    x = (1 - paino) * d.ka(k, lyhyt) + paino * d.ka(k, pitka)
    maara = np.minimum(d.pelit, pitka)
    return (x * maara + kutistus * d.perus[:, d.i[k]] / d.perus[:, -1]) / np.maximum(maara + kutistus, 1e-9)


# Lähtöarvot rakenteelle, jossa ylivoima ja muu peli ovat erikseen. Säädetään vain säätökaudella (saada)
RAKENNE = {"muisti": 0, "k_tk_m": 5.0, "k_tk_s": 5.0, "k_tk_l": 3.0, "k_yv_m": 2.0, "k_yv_s": 2.0, "k_yv_l": 1.0,
           "laukaus": 0.3, "xg": 0.0, "lyhyt": 5, "pitka": 10, "aika_paino": 0.5, "aika_kutistus": 0.0, "ottelu": 0.75}
VAIHTOEHDOT = {"muisti": [0, 1, 2, 3, 4], "k_tk_m": [3.0, 5.0, 8.0, 12.0, 20.0, 30.0], "k_tk_s": [3.0, 5.0, 8.0, 12.0, 20.0],
               "k_tk_l": [1.0, 2.0, 3.0, 5.0, 8.0], "k_yv_m": [1.0, 2.0, 4.0, 8.0, 15.0], "k_yv_s": [0.5, 1.0, 2.0, 4.0, 8.0],
               "k_yv_l": [0.5, 1.0, 2.0, 4.0, 8.0], "laukaus": [0.0, 0.15, 0.3, 0.5, 0.7, 0.85],
               "xg": [0.0, 0.2, 0.4, 0.6, 0.8, 1.0], "lyhyt": [3, 4, 5, 7], "pitka": [10, 15, 20],
               "aika_paino": [0.0, 0.25, 0.5, 0.75, 1.0], "aika_kutistus": [0.0, 0.5, 1.0, 2.0],
               "ottelu": [0.0, 0.25, 0.5, 0.75, 1.0, 1.25]}


def rakennemalli(d, a):
    # Tasakenttä (ja alivoima) ja ylivoima erikseen: oma tahti, oma kutistus ja oma peliaika
    w = {k: d.muistit[:, a["muisti"], n] for k, n in d.i.items()}
    q = {k: d.perus[:, n] for k, n in d.i.items()}
    for t in (w, q):
        t["s_yv"] = t["p_yv"] - t["m_yv"]
        t["ei_yv"] = t["toi"] - t["yv"]
        for k in "msl":
            t[k + "_tk"] = t[k] - t[k + "_yv"]
    aika = {"yv": odotettu_aika(d, "yv", a["lyhyt"], a["pitka"], a["aika_paino"], a["aika_kutistus"])}
    aika["tk"] = np.maximum(odotettu_aika(d, "toi", a["lyhyt"], a["pitka"], a["aika_paino"], a["aika_kutistus"]) - aika["yv"], 0)
    tahti = {}
    for osa, kesto in (("tk", "ei_yv"), ("yv", "yv")):
        for k in "msl":
            c = a[f"k_{osa}_{k}"] * 3600
            tahti[osa, k] = (w[f"{k}_{osa}"] + c * q[f"{k}_{osa}"] / q[kesto]) / (w[kesto] + c)
        # Maalitahti sekoittaa maalit, laukaukset (× pelipaikan maalit/laukaus) ja xG:n (jaettu samassa suhteessa)
        laukauksista = tahti[osa, "l"] * q["m_" + osa] / q["l_" + osa]
        m = (1 - a["laukaus"]) * tahti[osa, "m"] + a["laukaus"] * laukauksista
        if a["xg"]:
            c = a["k_tk_m"] * 3600
            xg_suhde = (w["xg"] + c * q["xg"] / q["toi"]) / (w["l"] + c * q["l"] / q["toi"]) / (q["xg"] / q["l"])
            m = (1 - a["xg"]) * m + a["xg"] * laukauksista * xg_suhde
        tahti[osa, "m"] = m
    ok = d.kerroin ** a["ottelu"]
    lam = {k: tahti["tk", k] * aika["tk"] + tahti["yv", k] * aika["yv"] for k in "msl"}
    return {"m": lam["m"] * ok, "s": lam["s"] * ok, "l": lam["l"]}


def mitta(d, a, joukko):
    # Kaikkien vetojen keskimääräinen log loss annetuilla riveillä
    lam = rakennemalli(d, a)
    return np.mean([tappio(tn(lam, v)[joukko], havainnot(d, v)[joukko]).mean() for v in VEDOT])


def saada(d, joukko, a=RAKENNE, kierroksia=2, kiinni=()):
    # Yksi asetus kerrallaan. kiinni = asetukset, joita ei muuteta
    a, paras = dict(a), mitta(d, a, joukko)
    for _ in range(kierroksia):
        ennen = paras
        for avain, arvot in VAIHTOEHDOT.items():
            for arvo in arvot if avain not in kiinni else ():
                if arvo != a[avain] and (x := mitta(d, dict(a, **{avain: arvo}), joukko)) < paras - 1e-7:
                    paras, a = x, dict(a, **{avain: arvo})
        if ennen - paras < 1e-6:
            break
    return a


# ===== MITTARIT =====
def vahintaan(lam, k, hajonta=None):
    termi = np.exp(-lam) if hajonta is None else (hajonta / (hajonta + lam)) ** hajonta
    summa = np.zeros_like(lam)
    for i in range(k):
        summa = summa + termi
        termi = termi * lam / (i + 1) if hajonta is None else termi * (i + hajonta) / (i + 1) * lam / (hajonta + lam)
    return 1 - summa


def tn(lam, veto, hajonta=None):
    laji, raja = VEDOT[veto]
    x = lam["m"] + lam["s"] if laji == "p" else lam[laji]
    return vahintaan(x, raja, hajonta if laji == "l" else None)


def havainnot(d, veto):
    laji, raja = VEDOT[veto]
    return getattr(d, "t_" + laji) >= raja


def tappio(p, y):
    p = np.clip(p, 0.001, 0.999)
    return -np.where(y, np.log(p), np.log(1 - p))


def vali(pelit, ero, kertoja=1000):
    # Keskiarvon 95 %:n väli, kun arvotaan kokonaisia otteluita
    _, ryhma = np.unique(pelit, return_inverse=True)
    summat, maarat = np.bincount(ryhma, ero), np.bincount(ryhma)
    otokset = ARPA.integers(0, len(summat), (kertoja, len(summat)))
    x = summat[otokset].sum(1) / maarat[otokset].sum(1)
    return ero.mean(), np.quantile(x, 0.025), np.quantile(x, 0.975)


def vedot_joista(lam):
    # Liigan aineistossa ei ennusteta laukauksia
    return [v for v, (laji, _) in VEDOT.items() if laji == "p" or laji in lam]


def vertaa(d, nimi, uusi, vanha, joukko, vedot=None, hajonta=None):
    # Log loss -ero × 10 000 (negatiivinen = uusi parempi). * = 95 %:n väli ei sisällä nollaa
    osat = []
    for veto in vedot or vedot_joista(uusi):
        y = havainnot(d, veto)[joukko]
        ero = tappio(tn(uusi, veto, hajonta)[joukko], y) - tappio(tn(vanha, veto)[joukko], y)
        keski, ala, yla = vali(d.peli[joukko], ero * 1e4, 400)
        osat.append(f"{veto} {keski:+6.1f}{'*' if ala > 0 or yla < 0 else ' '}")
    print(f"  {nimi:32} " + "  ".join(osat), flush=True)


# ===== MUUTTUJAT =====
def muuttujat(d, lam):
    i = d.i
    toi5 = d.ka("toi", 5)
    pelattu = d.pelit > 0
    f = {}

    def suhde(osoittaja, nimittaja, k=0.0):
        return np.log((osoittaja + k) / (nimittaja + k))

    for a in (3, 10, 20):
        f[f"peliaika {a} vs 5 peliä"] = suhde(d.ka("toi", a), toi5, 60)
    yv5, yv_pitka = d.ka("yv", 5), np.where(pelattu, d.w("yv") / np.maximum(d.w("toi"), 1) * toi5, 0)
    f["ylivoima-aika 5 vs pitkä"] = suhde(yv5, yv_pitka, 30)
    f["ylivoima-aika 3 vs 20"] = suhde(d.ka("yv", 3), d.ka("yv", 20), 30)
    f["ylivoima-aika vs paikka"] = suhde(yv5, d.perus[:, i["yv"]] / d.perus[:, -1], 30)
    # Joukkueen ylivoima noin 5 min / peli: ykkösylivoima yli puolet, kakkonen loput
    f["YV1 (yli 2:30)"] = (yv5 >= 150).astype(float)
    f["YV2 (0:45–2:30)"] = ((yv5 >= 45) & (yv5 < 150)).astype(float)
    k = 5 * 3600
    f["oma xG vs maalit"] = suhde((d.w("xg") + k * d.q("xg")) * d.q("m") / d.q("xg"), d.w("m") + k * d.q("m"))
    f["yritykset vs laukaukset"] = suhde((d.w("yritykset") + k * d.q("yritykset")) * d.q("l") / d.q("yritykset"), d.w("l") + k * d.q("l"))
    f["1. syöttöjen osuus"] = suhde((d.w("s1") + k * d.q("s1")) * d.q("s") / d.q("s1"), d.w("s") + k * d.q("s"))
    for a in (5, 10, 20):
        x = d.viime[:, -a:, :]
        aika = np.nansum(x[:, :, i["toi"]], 1)
        odotus_p = aika * (lam["m"] + lam["s"]) / np.maximum(toi5 * d.kerroin ** 0.75, 1)
        odotus_l = aika * lam["l"] / np.maximum(toi5, 1)
        f[f"vire {a}: pisteet"] = suhde(np.nansum(x[:, :, i["m"]] + x[:, :, i["s"]], 1), odotus_p, 3)
        f[f"vire {a}: laukaukset"] = suhde(np.nansum(x[:, :, i["l"]], 1), odotus_l, 5)
        f[f"vire {a}: xG"] = suhde(np.nansum(x[:, :, i["xg"]], 1), aika * d.w("xg") / np.maximum(d.w("toi"), 1), 0.7)

    def joukkue(taulu, sarake, k=15):
        # Joukkueen taso peliä kohti suhteessa liigaan, kutistus k peliä
        ka = d.liiga[:, sarake] / d.liiga[:, 8]
        return np.log((taulu[:, sarake] + k * ka) / (taulu[:, 8] + k) / ka)
    yv_osuus = yv5 / np.maximum(toi5, 1)
    f["vastustaja: päästetyt laukaukset"] = joukkue(d.muu, 4)
    f["vastustaja: päästetty xG"] = joukkue(d.muu, 5)
    f["vastustajan jäähyt × YV-osuus"] = joukkue(d.muu, 2) * yv_osuus * 5
    f["vastustajan alivoima × YV-osuus"] = (joukkue(d.muu, 7) - joukkue(d.muu, 2)) * yv_osuus * 5
    f["oma joukkue: laukaukset"] = joukkue(d.oma, 0)
    f["oma joukkue: xG"] = joukkue(d.oma, 1)
    kv = 25.0
    f["vastustajan maalivahti (toteutunut)"] = np.log((d.vahti[:, 0] + kv) / (d.vahti[:, 1] + kv))
    f["koti"] = d.koti - 0.5
    f["pelasi eilen"] = (d.lepo == 1).astype(float)
    f["vastustaja pelasi eilen"] = (d.lepo_v == 1).astype(float)
    f["lepo vähintään 3 pv"] = (d.lepo >= 3).astype(float)
    f["pelejä 6 päivässä"] = d.tiheys - 2.0
    f["paluu yli 10 pv tauolta"] = (pelattu & (d.tauko > 10)).astype(float)
    f["ei edellisessä pelissä"] = (pelattu & ~d.edellisessa).astype(float)
    f["uusi joukkue"] = (pelattu & ~d.sama_joukkue).astype(float)
    f["poissaolijoiden pisteet"] = d.puuttuu / 3
    f["puolustaja"] = (d.pp == "P").astype(float) - 0.33
    f["vähän pelejä (alle 20)"] = (d.pelit < 20).astype(float)
    return f


def sovita(x, y, lam, rangaistus=20.0):
    # Poisson-regressio, jossa perusmallin odotus on lähtötaso. Rangaistus vetää painoja nollaan
    x = np.column_stack([np.ones(len(y)), x])
    b = np.zeros(x.shape[1])
    r = np.full(x.shape[1], rangaistus)
    r[0] = 0.0
    for _ in range(25):
        mu = lam * np.exp(np.clip(x @ b, -3, 3))
        askel = np.linalg.solve((x * mu[:, None]).T @ x + np.diag(r), x.T @ (y - mu) - r * b)
        b += askel
        if np.abs(askel).max() < 1e-7:
            break
    return b


def sovella(lam, b, x):
    return lam * np.exp(np.clip(b[0] + x @ b[1:], -3, 3))


def laajenna(d, lam, f, nimet, saato):
    uusi = {}
    painot = {}
    for laji in lam:
        x = np.column_stack([f[n] for n in nimet[laji]]) if nimet[laji] else np.zeros((d.n, 0))
        b = sovita(x[saato], getattr(d, "t_" + laji)[saato], lam[laji][saato])
        uusi[laji] = sovella(lam[laji], b, x)
        painot[laji] = b
    return uusi, painot


def kalibraatio(d, lam, joukko, hajonta=None):
    for veto in vedot_joista(lam):
        p, y = tn(lam, veto, hajonta)[joukko], havainnot(d, veto)[joukko]
        lokerot = []
        for ala in np.arange(0, 1, 0.1):
            m = (p >= ala) & (p < ala + 0.1)
            if m.sum() >= 100:
                lokerot.append(f"{p[m].mean():.0%}→{y[m].mean():.0%} ({m.sum()})")
        print(f"  {veto:13} ennuste {p.mean():.1%} toteuma {y.mean():.1%} | " + "  ".join(lokerot))


# Tiedot, joita ohjelma ei saa ennen peliä: hyöty mitataan ylärajana, mutta niitä ei valita malliin
EI_ENNAKKOON = {"vastustajan maalivahti (toteutunut)", "poissaolijoiden pisteet", "ei edellisessä pelissä",
                "paluu yli 10 pv tauolta"}


# Nämä vaatisivat tuotannossa jokaisen pelin tapahtumien lataamisen (oma xG, ohi menneet laukaukset)
VAATII_TAPAHTUMAT = {"oma xG vs maalit", "yritykset vs laukaukset", "1. syöttöjen osuus", "vire 5: xG", "vire 10: xG",
                     "vire 20: xG", "vastustaja: päästetty xG", "oma joukkue: xG", "vastustajan jäähyt × YV-osuus",
                     "vastustajan alivoima × YV-osuus"}


def poikkeama(y, mu):
    # Poisson-poikkeama riviä kohti (pienempi parempi)
    return 2 * (np.where(y > 0, y * np.log(np.maximum(y, 1) / mu), 0) - (y - mu))


def valitse(d, lam, f, saato, raja=6e-4, enintaan=8, pois=EI_ENNAKKOON):
    # Muuttujat lajeittain eteenpäin valiten. raja = pienin hyöty (poikkeama), jolla uusi muuttuja kannattaa ottaa. Vain säätökausi, ja siinäkin aina myöhemmillä peleillä mitattuna:
    # sovitus alkukaudesta -> mittaus seuraavasta jaksosta. Muuttujan pitää auttaa molemmissa jaksoissa.
    rajat = np.quantile(d.paivat[saato], [0.4, 0.7])
    jaksot = [(saato & (d.paivat < rajat[0]), saato & (d.paivat >= rajat[0]) & (d.paivat < rajat[1])),
              (saato & (d.paivat < rajat[1]), saato & (d.paivat >= rajat[1]))]
    nimet = [n for n in f if n not in pois]
    valitut = {}
    for laji in lam:
        y, perus = getattr(d, "t_" + laji), lam[laji]

        def mitta(joukko_nimet):
            x = np.column_stack([f[n] for n in joukko_nimet]) if joukko_nimet else np.zeros((d.n, 0))
            tulos = []
            for sovitus, mittaus in jaksot:
                b = sovita(x[sovitus], y[sovitus], perus[sovitus])
                tulos.append(poikkeama(y[mittaus], sovella(perus[mittaus], b, x[mittaus])).mean())
            return np.array(tulos)
        omat, taso = [], mitta([])
        while len(omat) < enintaan:
            kokeet = {n: mitta(omat + [n]) for n in nimet if n not in omat}
            sopivat = {n: m for n, m in kokeet.items() if (m < taso).all()}
            if not sopivat:
                break
            paras = min(sopivat, key=lambda n: sopivat[n].mean())
            if taso.mean() - sopivat[paras].mean() < raja:
                break
            print(f"  {laji}: + {paras:34} poikkeama {(sopivat[paras].mean() - taso.mean()) * 1e4:+.1f} × 10⁻⁴", flush=True)
            omat.append(paras)
            taso = sopivat[paras]
        valitut[laji] = omat
    return valitut


def taulukko(d, mallit, joukko):                        # Brier ja log loss samoilla riveillä
    print(f"  {'':13} " + "  ".join(f"{n:>17}" for n in mallit) + "    (Brier / log loss)")
    for veto in vedot_joista(next(iter(mallit.values()))):
        y = havainnot(d, veto)[joukko]
        osat = []
        for lam in mallit.values():
            p = tn(lam, veto)[joukko]
            osat.append(f"{np.mean((p - y) ** 2):.4f} / {tappio(p, y).mean():.4f}")
        print(f"  {veto:13} " + "  ".join(f"{o:>17}" for o in osat))


def main():
    d = Aineisto(JUURI / "data" / "nhl" / "aineisto.pkl")
    saato, varm = ~d.varmistus, d.varmistus
    print(f"Säätökausi {saato.sum()} riviä, {len(set(d.peli[saato]))} peliä | varmistuskausi {varm.sum()} riviä, {len(set(d.peli[varm]))} peliä")
    nykyinen = perusmalli(d)
    keskitaso = {k: d.q(k) * d.perus[:, 0] / d.perus[:, -1] for k in "msl"}

    print("\nRAKENNE: ylivoima ja tasakenttä erikseen, asetukset vain säätökaudesta")
    xg_asetukset = saada(d, saato)
    asetukset = saada(d, saato, kiinni=("xg",))
    for nimi, a in (("oman xG:n kanssa", xg_asetukset), ("ilman xG:tä", asetukset)):
        print(f"  {nimi}: log loss {mitta(d, a, saato):.5f}, muutetut", {k: v for k, v in a.items() if v != RAKENNE[k]})
    print(f"  lähtöarvot {mitta(d, RAKENNE, saato):.5f}")
    xg_rakenne = rakennemalli(d, xg_asetukset)
    rakenne = rakennemalli(d, asetukset)
    f = muuttujat(d, rakenne)

    mallit = {}
    for nimi, pois in (("kaikki tiedot", EI_ENNAKKOON), ("tuotanto", EI_ENNAKKOON | VAATII_TAPAHTUMAT)):
        print(f"\nMUUTTUJIEN VALINTA, vain säätökausi: {nimi}")
        valitut = valitse(d, rakenne, f, saato, pois=pois)
        lam, painot = laajenna(d, rakenne, f, valitut, saato)
        mallit[nimi] = lam
        for laji in "msl":
            print(f"  {laji}: taso {painot[laji][0]:+.3f}", {n: round(float(b), 3) for n, b in zip(valitut[laji], painot[laji][1:])})
    kaikki, laaja = mallit["kaikki tiedot"], mallit["tuotanto"]

    print("\nVARMISTUSKAUSI 2026–27 (ei käytetty valintoihin)")
    taulukko(d, {"pelipaikan taso": keskitaso, "nykyinen": nykyinen, "rakenne": rakenne, "tuotanto": laaja, "kaikki tiedot": kaikki}, varm)
    print("\nEROT varmistuskaudella: log loss × 10 000, negatiivinen = parempi, * = 95 %:n väli ei sisällä nollaa")
    vertaa(d, "rakenne vs nykyinen", rakenne, nykyinen, varm)
    vertaa(d, "xG:n lisähyöty rakenteessa", xg_rakenne, rakenne, varm)
    vertaa(d, "tuotanto vs nykyinen", laaja, nykyinen, varm)
    vertaa(d, "tuotanto vs rakenne", laaja, rakenne, varm)
    vertaa(d, "kaikki tiedot vs tuotanto", kaikki, laaja, varm)
    for hajonta in (15.0, 30.0, 60.0):
        vertaa(d, f"laukausten NB-hajonta {hajonta:.0f}", laaja, laaja, varm, [v for v in VEDOT if v[0] == "l"], hajonta)
    print("\nKALIBRAATIO varmistuskaudella: nykyinen malli")
    kalibraatio(d, nykyinen, varm)
    print("KALIBRAATIO varmistuskaudella: tuotanto")
    kalibraatio(d, laaja, varm)
    with open(JUURI / "data" / "nhl" / "tuotanto.json", "w", encoding="utf-8") as tiedosto:
        json.dump({"asetukset": asetukset, "painot": {k: dict(zip(["taso"] + valitut[k], painot[k].tolist())) for k in "msl"}},
                  tiedosto, ensure_ascii=False, indent=1)
    if "--yksittain" not in sys.argv:
        return

    print("\nMUUTTUJAT YKSI KERRALLAAN rakenteen päällä, varmistuskausi (vain raportti, ei valintaperuste)")
    taso, _ = laajenna(d, rakenne, f, {k: [] for k in "msl"}, saato)
    for nimi in f:
        uusi, _ = laajenna(d, rakenne, f, {k: [nimi] for k in "msl"}, saato)
        vertaa(d, nimi + (" (ei ennakkoon)" if nimi in EI_ENNAKKOON else ""), uusi, taso, varm)


if __name__ == "__main__":
    main()
