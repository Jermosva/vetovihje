"""Päivitä vain NHL-aineisto. Julkaise tarkistetut tiedostot yhdessä Git-commitissa."""
import json
import os
import shutil
import tempfile
import time
import requests
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import nhl_hinnat as hinnat
import nhl_pelaajamalli as nhl
import poisson_malli
from pelaajamalli import vertailunimi

JUURI = Path(__file__).resolve().parent
HISTORIA = "nhl_hintahistoria.json"
JOUKKUEMALLI = "nhl_joukkuemalli.json"
TIEDOSTOT = (nhl.PELAAJADATA, nhl.VARJO, HISTORIA, JOUKKUEMALLI, nhl.ENNUSTEET)
# Ajo käynnistyy lähes joka tunti. Uusi versio ennusteesta kirjataan varjoon enintään näin usein, mutta viime tunteina
# ennen peliä joka ajossa, jotta loppuhinta tallentuu (test_nhl_paivitys.py)
VARJO_VALI_H = 6
VARJO_LOPPU_H = 2
ARKISTOI_PV = 4              # NHL korjaa tilastoja pelin jälkeen (nhl.UUSINTA_PAIVAT)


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


def kirjataan_varjoon(peli, on_kertoimia, alkaa, nyt):
    # Kirjataanko ottelun ennusteesta uusi versio? Ensimmäinen ja ensimmäinen hinnoiteltu aina: jälkimmäistä seurataan
    if not peli or (on_kertoimia and not peli.get("kertoimet")):
        return True
    viimeisin = hinnat.aika(nhl.varjon_versiot(peli)[-1]["kirjattu"])
    return alkaa - nyt <= timedelta(hours=VARJO_LOPPU_H) or nyt - viimeisin >= timedelta(hours=VARJO_VALI_H)


def arkistoi(varjo, nyt):
    # Sivu lukee varjosta vain seurattavan version. Ratkaistujen pelien muut versiot siirretään sellaisinaan
    # kuukausitiedostoon, jotta sivun lataama tiedosto pysyy pienenä. mallien_seuranta.py lukee ne takaisin.
    siirrettavat = {}
    for avain, peli in varjo.items():
        if peli.get("tulokset") is not None and peli.get("versiot") and \
                hinnat.aika(peli["alkaa"]) < nyt - timedelta(days=ARKISTOI_PV):
            siirrettavat.setdefault(peli["pvm"][:7], {})[avain] = peli.pop("versiot")
    for kuukausi, pelit in siirrettavat.items():
        tiedosto = nhl.VARJOARKISTO.format(kuukausi)
        arkisto = lue(tiedosto, {})
        for avain, versiot in pelit.items():
            arkisto[avain] = arkisto.get(avain, []) + versiot
        nhl.tallenna_peleittain(tiedosto, arkisto)


def odotus(arvo, yritys):
    if arvo:
        if arvo.isdigit():
            return max(1, int(arvo))
        try:
            return max(1, (parsedate_to_datetime(arvo) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return 60 * (yritys + 1)


@contextmanager
def rauhallinen_haku():
    # Mallin laskenta pysyy ennallaan. Rajoita vain tämän päivitysajon NHL-kutsuja.
    alkuperainen = nhl.hae_json
    valimuisti = {}
    with requests.Session() as istunto:
        def hae(url):
            if url in valimuisti:
                return valimuisti[url]
            for yritys in range(3):
                time.sleep(2.5)
                try:
                    r = istunto.get(url, timeout=30)
                except requests.RequestException:
                    print("VIRHE:", url.split("?")[0], "yhteysvirhe")
                    return None
                if r.status_code == 200:
                    valimuisti[url] = r.json()
                    return valimuisti[url]
                print("VIRHE:", url.split("?")[0], r.status_code)
                if r.status_code not in (429, 500, 502, 503, 504) or yritys == 2:
                    return None
                time.sleep(odotus(r.headers.get("Retry-After"), yritys))
        try:
            nhl.hae_json = hae
            yield
        finally:
            nhl.hae_json = alkuperainen


def joukkuemalli(nyt):
    # Repon poisson.json ei päivity: muut työnkulut laskevat sen vain omaan ajoonsa. NHL-malli lasketaan siksi
    # täällä kerran pelipäivässä ja tallennetaan omaan tiedostoonsa.
    malli = lue(JOUKKUEMALLI, {})
    if malli and nhl.nhl_paiva(hinnat.aika(malli["laskettu"])) == nhl.nhl_paiva(nyt):
        return malli
    pelit = poisson_malli.hae_pelit("NHL")
    if pelit:
        malli = poisson_malli.tallennettava_malli("NHL", pelit, nyt)
        kirjoita(JOUKKUEMALLI, malli)
        print("NHL-joukkuemalli laskettu,", len(pelit), "peliä")
    if not malli or poisson_malli.malli_vanhentunut(malli, nyt):
        raise ValueError("NHL-joukkuemalli on vanhentunut")
    return malli


def muodosta():
    nyt = datetime.now(timezone.utc)
    suomi = ZoneInfo("Europe/Helsinki")
    nhl.ENNAKKO_TUNNIT = 96
    data, valmis = nhl.paivita_data(nyt)
    if not valmis or not data["pelit"]:
        raise ValueError("Tilastohaku jäi kesken")
    ohjelma = nhl.hae_ohjelma(nyt)
    e = nhl.tee_ennusteet(data, joukkuemalli(nyt), nyt)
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
    kambi = kambi_idt(e["ottelut"], k.get("kertoimet", {}))
    kirjattavat = [o for o in e["ottelut"] if kirjataan_varjoon(
        varjo.get(o["avain"]), bool(kambi.get(o["avain"])), hinnat.aika(o["alkaa"]), loppu)]
    nhl.paivita_varjo(varjo, dict(e, ottelut=kirjattavat), kambi, loppu, hinnat.aika(k["haettu"]) if k else loppu)
    arkistoi(varjo, loppu)
    nhl.tallenna_peleittain(nhl.VARJO, varjo)
    e.update(hinnat=h, kertoimet_kaytossa=True, paivitetty=loppu.astimezone(suomi).isoformat(timespec="seconds"))
    e["pvm"] = min((hinnat.aika(o["alkaa"]).astimezone(suomi).date() for o in e["ottelut"]),
                   default=loppu.astimezone(suomi).date()).isoformat()
    kirjoita(nhl.ENNUSTEET, e)
    print("Päivitetty", e["paivitetty"], "otteluita", len(e["ottelut"]), "tuloksia", muutokset,
          "hintalähteet", list(h))


def kaikki_tiedostot(kansio):
    return [*TIEDOSTOT, *sorted(p.name for p in Path(kansio).glob(nhl.VARJOARKISTO.format("*")))]


def aja(kansio=JUURI):
    alku = Path.cwd()
    with tempfile.TemporaryDirectory(dir=kansio) as tmp:
        for nimi in kaikki_tiedostot(kansio):
            if (kansio / nimi).exists():
                shutil.copyfile(kansio / nimi, Path(tmp) / nimi)
        try:
            os.chdir(tmp)
            with rauhallinen_haku():
                muodosta()
            for nimi in kaikki_tiedostot("."):
                json.loads(Path(nimi).read_text("utf8"))
        finally:
            os.chdir(alku)
        for nimi in kaikki_tiedostot(tmp):
            os.replace(Path(tmp) / nimi, kansio / nimi)


if __name__ == "__main__":
    aja()
