"""NHL:n ylivoimapisteet: tasokorjauksen sovitus ja kalibraatio.

python analyysi/ylivoimapisteet.py    (noin minuutti, hakee joukkuepelien tulokset samasta paikasta kuin --testaa)

Jokainen odotus on laskettu vain aiempien pelipäivien datasta (nhl_pelaajamalli.keraa_testiin). Korjaus
a + b·ln(x / 0,2) + c·(x − 0,2) sovitetaan kaudella 2025–26 ja tarkistetaan kaudella 2026–27. Tulokset: README.md.
"""
import json
import math
import sys
from pathlib import Path

JUURI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(JUURI))
import nhl_pelaajamalli as nhl  # noqa: E402
import poisson_malli  # noqa: E402
from mallien_seuranta import log_loss  # noqa: E402
from pelaajamalli import vahintaan  # noqa: E402

ILMAN = dict(nhl.ASETUKSET, yvpisteet=[0.0, 0.0, 0.0])
LOKEROT = [0, 0.02, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 1]


def ratkaise(matriisi, vektori):
    # Gaussin eliminointi: numpya ei tarvita
    n = len(vektori)
    m = [rivi[:] + [vektori[i]] for i, rivi in enumerate(matriisi)]
    for i in range(n):
        m[i] = [x / m[i][i] for x in m[i]]
        for j in range(n):
            if j != i:
                m[j] = [a - m[j][i] * b for a, b in zip(m[j], m[i])]
    return [rivi[n] for rivi in m]


def sovita(rivit):
    # Poisson-regressio Newtonin menetelmällä. rivit = [(ylivoimaosuus x, ottelukerroin, toteuma)]
    b = [0.0, 0.0, 0.0]
    piirteet = [((1.0, math.log(max(x, 1e-4) / 0.2), x - 0.2), x * ok, y) for x, ok, y in rivit]
    for _ in range(8):
        hesse = [[0.0] * 3 for _ in range(3)]
        gradientti = [0.0] * 3
        for f, pohja, y in piirteet:
            odotus = pohja * math.exp(sum(p * q for p, q in zip(b, f)))
            for i in range(3):
                gradientti[i] += f[i] * (y - odotus)
                for j in range(3):
                    hesse[i][j] += f[i] * f[j] * odotus
        b = [p + q for p, q in zip(b, ratkaise(hesse, gradientti))]
    return b


def main():
    pelit = nhl.lue_pelit(json.loads((JUURI / nhl.PELAAJADATA).read_text(encoding="utf-8")))
    ennusteet, _ = nhl.keraa_testiin(pelit, nhl.SAATO_ALKAA, poisson_malli.hae_pelit("NHL"), nhl.hae_joukkuenimet())
    kaudet = {"Säätökausi": [], "Varmistuskausi": []}
    for e in ennusteet:
        if e["pelasi"]:
            lam, _ = nhl.pelaajan_odotus(e["historia"][:e["n"]], e["paiva"], e["perus"], e["kerroin"], e["laukaustaso"], ILMAN)
            ok = e["kerroin"] ** nhl.ASETUKSET["ottelukerroin"]
            kaudet["Säätökausi" if e["paiva"] < nhl.VARMISTUS_ALKAA else "Varmistuskausi"].append((lam["yv"] / ok, ok, e["yv"]))
    print("Käytössä oleva korjaus:", nhl.ASETUKSET["yvpisteet"])
    for kausi, rivit in kaudet.items():
        print(f"{kausi}: {len(rivit)} riviä, sovitettu korjaus {[round(x, 3) for x in sovita(rivit)]}")
        for k in (1, 2):
            vakio = sum(y >= k for *_, y in rivit) / len(rivit)
            tulos = {nimi: [(vahintaan(f(x) * ok, k), y >= k) for x, ok, y in rivit]
                     for nimi, f in [("vakio", None), ("ilman korjausta", lambda x: x), ("käytössä", nhl.yvpisteiden_taso)]
                     if f} | {"vakio": [(vakio, y >= k) for *_, y in rivit]}
            print(f"  {k}+ log loss: " + "  ".join(f"{nimi} {sum(log_loss(p, o) for p, o in t) / len(t):.5f}" for nimi, t in tulos.items()))
            for nimi in ("ilman korjausta", "käytössä"):
                osat = []
                for ala, yla in zip(LOKEROT, LOKEROT[1:]):
                    lokero = [(p, o) for p, o in tulos[nimi] if ala <= p < yla]
                    if len(lokero) >= 100:
                        osat.append(f"{sum(p for p, _ in lokero) / len(lokero):.1%}→{sum(o for _, o in lokero) / len(lokero):.1%} ({len(lokero)})")
                print(f"     {nimi:15} " + "  ".join(osat))


if __name__ == "__main__":
    main()
