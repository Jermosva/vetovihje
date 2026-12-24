"""Käynnistä paikallinen NHL-näkymä. Ei julkaise dataa eikä muuta Liigan asetuksia."""
import json
import os
import shutil
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import nhl_paivitys
import nhl_pelaajamalli as nhl

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".nhl-esikatselu"
STATIC = {"index.html", "tyyli.css", "sovellus.js", "pelaajat.js", "coolbet_kirjanmerkki.js", "pelaajaennusteet.json",
          "pelaajavarjo.json", "pelaajavedot_tulokset.json", "pelaaja_analyysit.json"}
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json"}


class Sivu(BaseHTTPRequestHandler):
    def do_GET(self):
        nimi = urlsplit(self.path).path.removeprefix("/") or "index.html"
        if nimi in STATIC:
            polku = ROOT / nimi
        elif nimi in ("nhl_pelaajaennusteet.json", "nhl_pelaajavarjo.json"):
            polku = CACHE / nimi
        else:
            return self.send_error(404)
        if polku.is_symlink() or not polku.is_file():
            return self.send_error(404)
        data = polku.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TYPES[polku.suffix] + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def pohjusta():
    # Repon julkaistut tiedostot lähtökohdaksi. Oma seuranta säilyy. Pelihistoriasta käytetään pidempää
    for nimi in nhl_paivitys.TIEDOSTOT:
        lahde, kohde = ROOT / nimi, CACHE / nimi
        if lahde.exists() and (not kohde.exists() or (
                nimi == nhl.PELAAJADATA and lahde.stat().st_size > kohde.stat().st_size)):
            shutil.copyfile(lahde, kohde)


def main():
    CACHE.mkdir(exist_ok=True)
    os.chdir(CACHE)
    if "--nayta" not in sys.argv:
        print("Päivitetään NHL-tilastot ja kertoimet. Haku kestää muutaman minuutin.", flush=True)
        pohjusta()
        try:
            nhl_paivitys.aja(CACHE)          # sama laskenta kuin julkaistavalla sivulla
        except Exception as virhe:
            raise SystemExit(f"Haku epäonnistui: {virhe!r}. Vanhoja ennusteita ei avata. Yritä myöhemmin uudelleen.")
    elif not Path(nhl.ENNUSTEET).exists():
        raise SystemExit("Aja ensin python nhl_esikatselu.py ilman --nayta-valintaa.")
    ennusteet = json.loads(Path(nhl.ENNUSTEET).read_text(encoding="utf-8"))
    pelit = ennusteet["ottelut"]
    print(f"NHL-ennusteet {ennusteet['paivitetty']}: {len(pelit)} ottelua, {sum(len(p['pelaajat']) for p in pelit)} pelaajariviä.")
    with ThreadingHTTPServer(("127.0.0.1", 0), Sivu) as palvelin:
        print(f"Avaa http://127.0.0.1:{palvelin.server_port}/?sarja=NHL#pelaajat", flush=True)
        print("Pysäytä Ctrl+C. Uusi ajo päivittää ennusteet.")
        try:
            palvelin.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
