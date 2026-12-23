import json
import tempfile
import pelaajatulokset
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timezone

import nhl_paivitys as ajo


class Paivitys(unittest.TestCase):
    def test_epaonnistunut_ajo_ei_muuta_julkaisua(self):
        def keskeyta():
            Path(ajo.nhl.ENNUSTEET).write_text("kesken")
            raise ValueError()

        with tempfile.TemporaryDirectory() as kansio, patch.object(ajo, "muodosta", keskeyta):
            polku = Path(kansio) / ajo.nhl.ENNUSTEET
            polku.write_text("edellinen")
            with self.assertRaises(ValueError):
                ajo.aja(Path(kansio))
            self.assertEqual(polku.read_text(), "edellinen")

    def test_tulosajo_ohittaa_liigan(self):
        with tempfile.TemporaryDirectory() as kansio:
            vedot = Path(kansio) / "vedot.json"
            tulokset = Path(kansio) / "tulokset.json"
            vedot.write_text(json.dumps([{"avain": "liiga", "id": "l"},
                                         {"avain":"NHL_1", "id":"n", "pvm":"2020-01-01", "tyyppi":"maalit"}]))
            tulokset.write_text('{"l":{"tila":"osui"}}')
            with patch.object(pelaajatulokset, "PELAAJAVEDOT", vedot), patch.object(
                    pelaajatulokset, "TULOKSET", tulokset), patch.object(
                    pelaajatulokset, "pelin_tilasto", return_value=None) as hae:
                pelaajatulokset.ratkaise_vedot(vain_nhl=True)
                hae.assert_called_once_with("NHL_1")
            self.assertEqual(json.loads(tulokset.read_text()), {"l":{"tila":"osui"}})

    def test_puuttuva_peli(self):
        nyt = datetime(2026, 12, 26, 22, tzinfo=timezone.utc)
        ohjelma = [dict(gameState="FUT", startTimeUTC="2026-12-26T23:00:00Z", id=1)]
        with self.assertRaises(ValueError):
            ajo.tarkista({"ottelut":[]}, ohjelma, nyt)
        ajo.tarkista({"ottelut":[]}, [], nyt)

    def test_samannimisia_ei_yhdisteta(self):
        peli = dict(avain="a", pelaajat=[dict(nimi="A B", id=1), dict(nimi="A B", id=2)])
        self.assertEqual(ajo.kambi_idt([peli], {"a":{"a b":{"pisteet_1":{}}}}), {})
