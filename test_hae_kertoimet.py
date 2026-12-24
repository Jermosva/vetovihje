import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import requests

import hae_kertoimet as haku

PAIVA = datetime(2026, 12, 5, 10, 45, tzinfo=timezone.utc)
ILTA = datetime(2026, 12, 5, 20, 45, tzinfo=timezone.utc)


class Vastaus:
    def __init__(self, data=None, koodi=200, jaljella="480", teksti=""):
        self.status_code, self.text, self._data = koodi, teksti, data or []
        self.headers = {} if jaljella is None else {"x-requests-remaining": jaljella}

    def json(self):
        return self._data


class KerroinhakuTesti(unittest.TestCase):
    def aja(self, vastaukset, nyt=PAIVA):
        # -> (haut [(polku, ehdot)], tallennetut ottelut, tuloste). Avain on valheellinen, eikä verkkoa käytetä
        kansio, tuloste = os.getcwd(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ODDS_API_KEY": "salainen"}), \
                mock.patch.object(haku.requests, "get", side_effect=vastaukset) as get, contextlib.redirect_stdout(tuloste):
            try:
                os.chdir(tmp)
                haku.aja(nyt)
                ottelut = json.loads(Path("ottelut.json").read_text(encoding="utf-8"))
            finally:
                os.chdir(kansio)
        self.assertNotIn("salainen", tuloste.getvalue())
        return [(k.args[0][len(haku.OSOITE):], k.kwargs["params"]) for k in get.call_args_list], ottelut, tuloste.getvalue()

    def test_vain_seuraavan_vuorokauden_ottelut(self):
        haut, ottelut, tuloste = self.aja([Vastaus(), Vastaus([{"id": 1}]), Vastaus([{"id": 2}], jaljella="468.0")])
        self.assertEqual([h[0] for h in haut], ["", "icehockey_liiga/odds/", "icehockey_nhl/odds/"])
        self.assertEqual({h[1]["commenceTimeTo"] for h in haut[1:]}, {"2026-12-06T10:45:00Z"})
        self.assertEqual(ottelut, [{"id": 1}, {"id": 2}])
        self.assertIn("Kiintiötä jäljellä: 468", tuloste)
        self.assertNotIn("::warning::", tuloste)
        # Sama raja kuin vetojen laskennassa: myöhempiä otteluita ei käytetä
        laskenta = (Path(__file__).parent / "laske_value.py").read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"^MAX_TUNNIT = (\d+)", laskenta, re.M).group(1)), haku.MAX_TUNNIT)

    def test_niukka_kiintio_riittaa_kuun_loppuun(self):
        liiga = "h2h,totals,spreads"
        self.assertEqual((haku.ajoja_jaljella(PAIVA), haku.ajoja_jaljella(ILTA)), (54, 53))
        self.assertEqual(haku.ajoja_jaljella(datetime(2026, 12, 31, 20, 45, tzinfo=timezone.utc)), 1)
        self.assertEqual([haku.hakuaika(liiga, n, ILTA) for n in (428, 427, 5, None)], [24, 12, 12, 24])
        self.assertEqual(haku.hakuaika("h2h", 5, ILTA), 24)
        # Pahin kuukausi: molemmissa sarjoissa on otteluita joka päivä. Liigan ottelut alkavat klo 15 UTC
        jaljella, ilman = 500, 0
        for paiva in range(1, 32):
            for tunti in (10, 20):
                nyt = datetime(2026, 12, paiva, tunti, 45, tzinfo=timezone.utc)
                seuraava = 15 - tunti if tunti < 15 else 24 + 15 - tunti
                hinta = (9 if seuraava <= haku.hakuaika(liiga, jaljella, nyt) else 0) + 3
                ilman += tunti == 10 and hinta < 12
                jaljella -= hinta
        self.assertGreaterEqual(jaljella, 0)
        self.assertEqual(ilman, 0)              # pelipäivän ajossa Liiga haetaan aina

    def test_puuttuvista_kertoimista_varoitetaan(self):
        loppu = Vastaus(koodi=401, jaljella="0", teksti='{"message":"...","error_code":"OUT_OF_USAGE_CREDITS"}')
        haut, ottelut, tuloste = self.aja([Vastaus(jaljella="0"), loppu, requests.ConnectionError("https://x/?apiKey=salainen")])
        self.assertEqual((len(haut), ottelut), (3, []))
        self.assertIn("::warning::Ottelukertoimia puuttuu (icehockey_liiga: koodi 401 OUT_OF_USAGE_CREDITS; "
                      "icehockey_nhl: yhteysvirhe ConnectionError). Kiintiötä jäljellä: 0", tuloste)


if __name__ == "__main__":
    unittest.main()
