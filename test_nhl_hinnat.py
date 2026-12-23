import unittest
from datetime import datetime, timezone

import nhl_hinnat as h


class Hinnat(unittest.TestCase):
    def test_tasmaottelu(self):
        o = dict(koti="Boston Bruins", vieras="Florida Panthers", alkaa="2026-12-27T00:00:00Z")
        self.assertTrue(h.vastaa(o, o["koti"], o["vieras"], "2026-12-27T02:00:00+02:00"))
        self.assertFalse(h.vastaa(o, o["vieras"], o["koti"], o["alkaa"]))
        self.assertFalse(h.vastaa(o, o["koti"], o["vieras"], "2026-12-27T01:00:00Z"))

    def test_osavirhe(self):
        def hae(url):
            if "veikkaus" in url:
                raise ValueError()
            return {"events": []}
        nyt = datetime.now(timezone.utc)
        hinnat = h.hae_hinnat([], nyt, hae)
        self.assertEqual(list(hinnat), ["Unibet"])
        self.assertEqual(h.historia([], hinnat, nyt), [])
