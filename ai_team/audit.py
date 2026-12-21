"""Read-only measurements from the tracked betting ledgers."""
import json
import math
from collections import defaultdict
from statistics import mean
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ledger(bets, results):
    seen = set()
    rows = []
    for b in bets:
        key = b["id"]
        if key in seen:
            raise ValueError(f"Sama veto kahdesti: {key}")
        seen.add(key)
        r = results.get(key, {})
        if r.get("tila") not in ("osui", "ei osunut"):
            continue
        won = int(r["tila"] == "osui")
        profit = round(b["panos"] * (won * b["kerroin"] - 1), 2)
        if abs(profit - r["voitto"]) > .011 or not 0 <= b["tn"] <= 1:
            raise ValueError(f"Tarkista tulos tai tn: {key}")
        rows.append((b, won, profit))
    lines = [f"Ratkaistuja {len(rows)}/{len(bets)}. Avoimet ja mitätöidyt jätetty pois.",
             "Ryhmä | n | Osui | Odotettu | Panos | Netto | ROI",
             "---|---:|---:|---:|---:|---:|---:"]
    for label, subset in [
        ("Kaikki", rows),
        ("EV > 0", [x for x in rows if x[0]["tn"] * x[0]["kerroin"] > 1]),
        ("EV <= 0", [x for x in rows if x[0]["tn"] * x[0]["kerroin"] <= 1])
    ]:
        if not subset:
            continue
        stake = sum(x["panos"] for x, _, _ in subset)
        net = sum(p for _, _, p in subset)
        lines.append(f"{label} | {len(subset)} | {sum(y for _,y,_ in subset)} | "
                     f"{sum(x['tn'] for x,_,_ in subset):.2f} | {stake:.2f} | "
                     f"{net:.2f} | {net/stake:.2%}")
    return lines[:1] + [""] + lines[1:]


def shadow(games):
    groups = defaultdict(list)
    for game in games.values():
        if not game.get("tulokset"):
            continue
        stats = {str(i): (g, a) for i, g, a in game["tulokset"]}
        for pid, *probs in game["ennusteet"]:
            pid = str(pid)
            if pid not in stats:
                continue
            g, a = stats[pid]
            for t, p, hit in zip(("maalit_1","syotot_1","pisteet_1","pisteet_2"),
                                 probs, (g>=1,a>=1,g+a>=1,g+a>=2), strict=True):
                market = (game.get("kertoimet") or {}).get(pid, {}).get(t, [None,None])[1]
                mixed = (game.get("markkina_tn") or {}).get(pid, {}).get(t)
                if market is None or mixed is None:
                    continue
                def loss(x):
                    if not 0 <= x <= 1:
                        raise ValueError("Virheellinen todennäköisyys")
                    return -math.log(max(1e-12, x if hit else 1-x))
                groups[game["versio"],t].append(tuple(map(loss,(p,market,mixed))))
    lines = ["Versio | Kohde | n | Oma | Kambi | Yhdistelmä",
             "---|---|---:|---:|---:|---:"]
    for (v,t), rows in sorted(groups.items()):
        lines.append(f"V{v} | {t} | {len(rows)} | " +
                     " | ".join(f"{mean(col):.5f}" for col in zip(*rows)))
    return lines if groups else ["Ei vertailukelpoisia rivejä."]


def report():
    def read(name):
        return json.loads((ROOT / (name+".json")).read_text(encoding="utf-8-sig"))
    return "\n".join(["# Pelaajamallin paikallinen auditointi", "",
        *ledger(read("pelaajavedot"), read("pelaajavedot_tulokset")), "",
        "EV perustuu kirjattuun tn-arvoon ja kertoimeen. Kirjaukset voivat olla eri malliversioista.",
        "", "## Varjodatan log loss", "",
        "Pienempi on parempi. Mukana vain samat pelaaja-ottelut kaikille kolmelle arviolle.",
        "", *shadow(read("pelaajavarjo")), "",
        "Ajankohtaa ei voi todentaa kaikille ennusteille. Päivitys pelin alettua on mahdollinen.",
        "Rivit voivat liittyä samaan peliin. Erot eivät yksin todista ennuste-etua tai kannattavuutta."])


if __name__ == "__main__":
    print(report())
