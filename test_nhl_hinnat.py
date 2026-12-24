import unittest
from datetime import datetime, timedelta, timezone

import nhl_hinnat as h


class Hinnat(unittest.TestCase):
    def test_tasmaottelu(self):
        o = dict(koti="Boston Bruins", vieras="Florida Panthers", alkaa="2026-12-27T00:00:00Z")
        self.assertTrue(h.vastaa(o, o["koti"], o["vieras"], "2026-12-27T02:00:00+02:00"))
        self.assertFalse(h.vastaa(o, o["vieras"], o["koti"], o["alkaa"]))
        # Veikkaus ilmoitti alun 5 minuuttia myöhemmin (23.12.2026). Eri päivän ottelu ei kelpaa
        self.assertTrue(h.vastaa(o, o["koti"], o["vieras"], "2026-12-27T00:05:00Z"))
        self.assertFalse(h.vastaa(o, o["koti"], o["vieras"], "2026-12-27T03:00:00Z"))

    def test_hintaseuranta(self):
        nyt = datetime.now(timezone.utc)
        o = dict(avain="a", alkaa="2999-01-01T00:00:00Z", koti="A", vieras="B",
                 pelaajat=[dict(nimi="Pelaaja A",id=4)])
        d = {"Unibet":dict(haettu=nyt.isoformat(), kertoimet={"a":{"pelaaja a":{"maalit_1":{"kerroin":2}}}})}
        historia = h.historia([],d,nyt,[o])
        self.assertEqual(historia[0]["pelit"]["a"]["pelaajat"][0]["id"],4)

    def test_hintahistoriaan_vain_muutokset(self):
        alku = datetime(2026, 12, 27, 0, tzinfo=timezone.utc)
        o = dict(avain="a", alkaa="2026-12-27T00:00:00Z", koti="A", vieras="B", pelaajat=[dict(nimi="Pelaaja A", id=4)])
        rivit, maarat = [], []
        for tunteja, hinta in [(10, 2), (9, 2), (8, 2.1), (7, 2.1), (2.9, 2.1), (2, 2.1), (1, 2.2), (-1, 3)]:
            nyt = alku - timedelta(hours=tunteja)
            hinnat = {"Unibet": dict(haettu=nyt.isoformat(), kertoimet={"a": {"pelaaja a": {
                "maalit_1": {"kerroin": hinta, "markkina": 0.4}, "pisteet_1": {"kerroin": 1.5, "markkina": None}}}})}
            rivit = h.historia(rivit, hinnat, nyt, [o])
            maarat.append(len(rivit))
        # Muuttumaton hinta ei kasvata tiedostoa. Kolmen viime tunnin aikana tallentuu yksi loppuhinta
        self.assertEqual(maarat, [1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual([r["kertoimet"]["a"]["pelaaja a"] for r in rivit], [
            {"maalit_1": {"kerroin": 2}, "pisteet_1": {"kerroin": 1.5}}, {"maalit_1": {"kerroin": 2.1}},
            {"maalit_1": {"kerroin": 2.1}, "pisteet_1": {"kerroin": 1.5}}, {"maalit_1": {"kerroin": 2.2}}])
        self.assertEqual(h.historia(rivit, {}, alku + timedelta(days=h.SAILYTYS_PV + 1)), [])

    def test_osavirhe(self):
        def hae(url):
            if "veikkaus" in url:
                raise ValueError()
            return {"events": []}
        nyt = datetime.now(timezone.utc)
        hinnat = h.hae_hinnat([], nyt, hae)
        self.assertEqual(list(hinnat), ["Unibet"])
        self.assertEqual(h.historia([], hinnat, nyt), [])
