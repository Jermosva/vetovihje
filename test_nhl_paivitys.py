import tempfile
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

    def test_puuttuva_peli(self):
        nyt = datetime(2026, 12, 26, 22, tzinfo=timezone.utc)
        ohjelma = [dict(gameState="FUT", startTimeUTC="2026-12-26T23:00:00Z", id=1)]
        with self.assertRaises(ValueError):
            ajo.tarkista({"ottelut":[]}, ohjelma, nyt)
        ajo.tarkista({"ottelut":[]}, [], nyt)

    def test_samannimisia_ei_yhdisteta(self):
        peli = dict(avain="a", pelaajat=[dict(nimi="A B", id=1), dict(nimi="A B", id=2)])
        self.assertEqual(ajo.kambi_idt([peli], {"a":{"a b":{"pisteet_1":{}}}}), {})
