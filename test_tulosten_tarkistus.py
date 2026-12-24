import contextlib
import io
import json
import os
import runpy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import requests

import pelaajatulokset
import verkko

# Vetojen ratkaisu ja verkkohaun virheet. Ei verkkoa: vastaukset ovat käsin tehtyjä.

OHJELMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tarkista_tulokset.py")
ALKAA = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(days=1)


def vastaus(data=None, koodi=200):
    v = mock.Mock(status_code=koodi)
    v.json.return_value = data
    return v


def veto(sarja="NHL", ottelu="Tampa Bay Lightning - Florida Panthers", valinta="Tampa Bay Lightning", alkaa=ALKAA):
    return {"sarja": sarja, "id": "x", "alkaa": alkaa.strftime("%Y-%m-%dT%H:%M:%SZ"), "ottelu": ottelu,
            "tyyppi": "Voittaja", "valinta": valinta, "kerroin": 2.0, "panos": 10, "tila": "avoin"}


def nhl_peli(alkaa, koti=3, vieras=2):
    return {"startTimeUTC": alkaa.strftime("%Y-%m-%dT%H:%M:%SZ"), "gameState": "OFF",
            "gameOutcome": {"lastPeriodType": "REG"},
            "homeTeam": {"name": {"default": "Lightning"}, "score": koti},
            "awayTeam": {"name": {"default": "Panthers"}, "score": vieras}}


class VerkkoTesti(unittest.TestCase):
    def hae(self, *vastaukset):
        with mock.patch.object(verkko.requests, "get", side_effect=vastaukset) as self.haku, \
                mock.patch.object(verkko.time, "sleep"), mock.patch("builtins.print"):
            return verkko.hae_json("https://testi")

    def test_ohimeneva_virhe_yritetaan_uudelleen(self):
        self.assertEqual(self.hae(requests.ConnectionError(), vastaus(koodi=503), vastaus([1])), [1])
        self.assertEqual(self.haku.call_args.kwargs["timeout"], verkko.AIKAKATKAISU)
        self.assertIsNone(self.hae(*[requests.Timeout()] * 3))

    def test_pysyvaa_virhetta_ei_toisteta(self):
        self.assertIsNone(self.hae(vastaus(koodi=403)))
        self.assertEqual(self.haku.call_count, 1)


class TarkistusTesti(unittest.TestCase):
    def aja(self, vedot, hae):
        # Ajetaan koko ohjelma tyhjässä kansiossa: palauttaa kirjanpidon ja tulosteen
        vanha, tuloste = os.getcwd(), io.StringIO()
        with tempfile.TemporaryDirectory() as kansio:
            os.chdir(kansio)
            try:
                with open("kirjanpito.json", "w", encoding="utf-8") as tiedosto:
                    json.dump(vedot, tiedosto)
                with mock.patch("requests.get", side_effect=hae) as self.haku, mock.patch("time.sleep"), \
                        mock.patch.object(pelaajatulokset, "paivita"), contextlib.redirect_stdout(tuloste):
                    runpy.run_path(OHJELMA, run_name="__main__")
                with open("kirjanpito.json", encoding="utf-8") as tiedosto:
                    return json.load(tiedosto), tuloste.getvalue()
            finally:
                os.chdir(vanha)

    def test_verkkokatkos_jattaa_vedot_avoimiksi(self):
        def poikki(*_, **__):
            raise requests.ConnectionError("poikki")
        vedot = [veto(), veto("Liiga", "Ilves - TPS", "Ilves"), veto("SHL", "A - B", "A")]
        self.assertEqual(self.aja(vedot, poikki)[0], vedot)

    def test_oikea_paiva_ja_yhteinen_haku(self):
        # Samat joukkueet pelaavat samassa hallissa myös seuraavana päivänä: vain oma ottelu ratkaisee vedon
        pelit = {"games": [nhl_peli(ALKAA + timedelta(days=1), 0, 5), nhl_peli(ALKAA)]}
        vedot, _ = self.aja([veto(), veto(valinta="Florida Panthers")], lambda *_, **__: vastaus(pelit))
        self.assertEqual([(v["tila"], v["voitto"]) for v in vedot], [("osui", 10.0), ("ei osunut", -10)])
        self.assertEqual(self.haku.call_count, 1)

    def test_muuttunut_rajapinta_ei_esta_muita_ja_vanhasta_vedosta_varoitetaan(self):
        def hae(osoite, **_):
            return vastaus({"games": [nhl_peli(ALKAA)]} if "nhle" in osoite else [{"uusi": "muoto"}])
        vanha = veto("Liiga", "Ilves - TPS", "Ilves", ALKAA - timedelta(days=5))
        vedot, tuloste = self.aja([vanha, veto()], hae)
        self.assertEqual([v["tila"] for v in vedot], ["avoin", "osui"])
        self.assertEqual(tuloste.count("::warning::"), 1)
        self.assertIn("Tulos puuttuu yli 3 päivää: Ilves - TPS", tuloste)


if __name__ == "__main__":
    unittest.main()
