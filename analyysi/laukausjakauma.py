"""Laukausten jakauma: Poisson vastaan negatiivinen binomijakauma eri hajonnoilla, rajat 1+…8+.

python analyysi/laukausjakauma.py    (noin minuutti, hakee joukkuepelien tulokset samasta paikasta kuin --testaa)

Jokainen odotus on laskettu vain aiempien pelipäivien datasta (nhl_pelaajamalli.keraa_testiin). Hajonta valitaan
kaudella 2025–26 ja tarkistetaan kaudella 2026–27. Tulokset: README.md.
"""
import json
import sys
from pathlib import Path

JUURI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(JUURI))
import nhl_pelaajamalli as nhl  # noqa: E402
import poisson_malli  # noqa: E402
from mallien_seuranta import log_loss  # noqa: E402

RAJAT = range(1, 9)
HAJONNAT = [60, 30, 20, 15, 12, 10, 8, 6]


def erot(rivit):
    # -> {hajonta: [log loss -ero Poissoniin × 10 000 rajoittain]}
    poisson = [[log_loss(nhl.laukauksia_vahintaan(x, k, None), n >= k) for k in RAJAT] for x, n in rivit]
    tulos = {}
    for hajonta in HAJONNAT:
        summat = [0.0] * len(RAJAT)
        for (x, n), vanhat in zip(rivit, poisson):
            for i, k in enumerate(RAJAT):
                summat[i] += log_loss(nhl.laukauksia_vahintaan(x, k, hajonta), n >= k) - vanhat[i]
        tulos[hajonta] = [1e4 * s / len(rivit) for s in summat]
    return tulos


def kalibraatio(rivit, hajonta):
    for k in RAJAT:
        lokerot = {}
        for x, n in rivit:
            tn = nhl.laukauksia_vahintaan(x, k, hajonta)
            lokero = lokerot.setdefault(min(int(tn * 10), 9), [0, 0.0, 0])
            lokero[0] += 1
            lokero[1] += tn
            lokero[2] += n >= k
        print(f"    {k}+  " + "  ".join(f"{summa / n:.1%}→{osui / n:.1%}" for _, (n, summa, osui) in sorted(lokerot.items())
                                       if n >= 100))


def main():
    pelit = nhl.lue_pelit(json.loads((JUURI / nhl.PELAAJADATA).read_text(encoding="utf-8")))
    ennusteet, _ = nhl.keraa_testiin(pelit, nhl.SAATO_ALKAA, poisson_malli.hae_pelit("NHL"), nhl.hae_joukkuenimet())
    kaudet = {"Säätökausi": [], "Varmistuskausi": []}
    for e in ennusteet:
        if e["pelasi"]:
            lam, _ = nhl.pelaajan_odotus(e["historia"][:e["n"]], e["paiva"], e["perus"], e["kerroin"], e["laukaustaso"])
            kaudet["Säätökausi" if e["paiva"] < nhl.VARMISTUS_ALKAA else "Varmistuskausi"].append((lam["l"], e["l"]))
    for kausi, rivit in kaudet.items():
        print(f"{kausi}: {len(rivit)} riviä. Log loss -ero Poissoniin × 10 000 (negatiivinen = parempi)")
        print("  hajonta " + "".join(f"{k}+".rjust(8) for k in RAJAT) + "   yht. 1–7+")
        for hajonta, ero in erot(rivit).items():
            print(f"  {hajonta:7} " + "".join(f"{x:+8.1f}" for x in ero) + f"  {sum(ero[:7]):+8.1f}")
        for hajonta in (None, nhl.LAUKAUS_HAJONTA):
            print(f"  Kalibraatio (ennuste→toteuma), {'Poisson' if hajonta is None else 'hajonta ' + str(hajonta)}:")
            kalibraatio(rivit, hajonta)


if __name__ == "__main__":
    main()
