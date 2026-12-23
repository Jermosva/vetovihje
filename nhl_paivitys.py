"""Päivitä vain NHL-aineisto. Julkaise tarkistetut tiedostot yhdessä Git-commitissa."""
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import nhl_hinnat as hinnat
import nhl_pelaajamalli as nhl
from pelaajamalli import vertailunimi

JUURI = Path(__file__).resolve().parent
HISTORIA = "nhl_hintahistoria.json"
TIEDOSTOT = (nhl.PELAAJADATA, nhl.VARJO, HISTORIA, nhl.ENNUSTEET)


def lue(nimi, oletus):
    p = Path(nimi)
    return json.loads(p.read_text("utf8")) if p.exists() else oletus


def kirjoita(nimi, data):
    Path(nimi).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", "utf8")


def tarkista(ennusteet, ohjelma, nyt):
    if not ennusteet or ohjelma is None:
        raise ValueError("NHL-ennuste tai ohjelma puuttuu")
    odotetut = {nhl.NHL_ETULIITE + str(p["id"]) for p in ohjelma
                if p["gameState"] in ("FUT", "PRE") and
                nyt < hinnat.aika(p["startTimeUTC"]) <= nyt + timedelta(hours=nhl.ENNAKKO_TUNNIT)}
    pelit = ennusteet["ottelut"]
    if {o["avain"] for o in pelit} != odotetut or len(pelit) != len(odotetut):
        raise ValueError("Ennuste ei kata tulevia pelejä")
    for o in pelit:
        if not o["pelaajat"] or any(not 0 <= p["tn"][f"{t}_{r}"] <= 1
                                    for p in o["pelaajat"] for t, rajat in nhl.RAJAT.items() for r in rajat):
            raise ValueError("Puutteellinen ennuste")


def kambi_idt(pelit, tarjoukset):
    tulos = {}
    for o in pelit:
        nimet = [vertailunimi(p["nimi"]) for p in o["pelaajat"]]
        for p, nimi in zip(o["pelaajat"], nimet):
            k = tarjoukset.get(o["avain"], {}).get(nimi)
            if k and nimet.count(nimi) == 1:
                tulos.setdefault(o["avain"], {})[str(p["id"])] = {
                    a: [r["kerroin"], r["markkina"]] for a, r in k.items()}
    return tulos


def muodosta():
    nyt = datetime.now(timezone.utc)
    suomi = ZoneInfo("Europe/Helsinki")
    nhl.ENNAKKO_TUNNIT = 96
    nhl.DATA_ALKAA = (nhl.nhl_paiva(nyt) - timedelta(days=28)).isoformat()
    data, valmis = nhl.paivita_data(nyt)
    if not valmis or not data["pelit"]:
        raise ValueError("Tilastohaku jäi kesken")
    ohjelma = nhl.hae_ohjelma(nyt)
    e = nhl.tee_ennusteet(data, lue(JUURI / "poisson.json", {})["NHL"], nyt)
    tarkista(e, ohjelma, nyt)
    vanha = lue(nhl.ENNUSTEET, {})
    if not e["ottelut"] and any(hinnat.aika(o["alkaa"]) > nyt for o in vanha.get("ottelut", [])):
        raise ValueError("Tulevat ottelut katosivat")
    h = hinnat.paivita(e["ottelut"])
    loppu = datetime.now(timezone.utc)
    historia = hinnat.historia(lue(HISTORIA, []), h, loppu, e["ottelut"])
    kirjoita(HISTORIA, historia)
    varjo = lue(nhl.VARJO, {})
    muutokset = nhl.ratkaise_varjo(varjo, data, loppu)
    k = h.get("Unibet", {})
    nhl.paivita_varjo(varjo, e, kambi_idt(e["ottelut"], k.get("kertoimet", {})), loppu,
                      hinnat.aika(k["haettu"]) if k else loppu)
    nhl.tallenna_peleittain(nhl.VARJO, varjo)
    e.update(hinnat=h, kertoimet_kaytossa=True, paivitetty=loppu.astimezone(suomi).isoformat(timespec="seconds"))
    e["pvm"] = min((hinnat.aika(o["alkaa"]).astimezone(suomi).date() for o in e["ottelut"]),
                   default=loppu.astimezone(suomi).date()).isoformat()
    kirjoita(nhl.ENNUSTEET, e)
    print("Päivitetty", e["paivitetty"], "otteluita", len(e["ottelut"]), "tuloksia", muutokset,
          "hintalähteet", list(h))


def aja(kansio=JUURI):
    alku = Path.cwd()
    with tempfile.TemporaryDirectory(dir=kansio) as tmp:
        for nimi in TIEDOSTOT:
            if (kansio / nimi).exists():
                shutil.copyfile(kansio / nimi, Path(tmp) / nimi)
        try:
            os.chdir(tmp)
            muodosta()
            for nimi in TIEDOSTOT:
                json.loads(Path(nimi).read_text("utf8"))
        finally:
            os.chdir(alku)
        for nimi in TIEDOSTOT:
            os.replace(Path(tmp) / nimi, kansio / nimi)


if __name__ == "__main__":
    aja()
