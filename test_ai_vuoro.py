import re
import unittest
from datetime import datetime
from pathlib import Path

import ai_vuoro

KANSIO = Path(__file__).resolve().parent


def aika(paiva, kello):
    return datetime.strptime(f"2026-12-{paiva} {kello}", "%Y-%m-%d %H.%M")


class VuoroTesti(unittest.TestCase):
    def test_kaksi_ajoa_paivassa(self):
        # NHL-päivitys käynnistää tarkistuksen tunneittain ja välillä useammin. Läpi pääsee kaksi ajoa päivässä
        edellinen, ajot = None, []
        for paiva in (27, 28, 29):
            for kello in ("00.30", "05.30", "12.50", "13.20", "14.30", "17.20", "20.30", "21.30", "22.20", "22.50", "23.30"):
                if ai_vuoro.onko_vuoro(aika(paiva, kello), edellinen):
                    edellinen = aika(paiva, kello)
                    ajot.append(edellinen.strftime("%d %H.%M"))
        self.assertEqual(ajot, [f"{p} {k}" for p in (27, 28, 29) for k in ("14.30", "21.30")])

    def test_myohastynyt_ja_epaonnistunut_ajo(self):
        self.assertTrue(ai_vuoro.onko_vuoro(aika(27, "17.20"), aika(26, "21.30")))        # klo 14.30 jäi väliin tai epäonnistui
        self.assertTrue(ai_vuoro.onko_vuoro(aika(27, "23.59"), aika(27, "17.20")))
        self.assertFalse(ai_vuoro.onko_vuoro(aika(27, "19.00"), None))
        self.assertFalse(ai_vuoro.onko_vuoro(aika(27, "15.00"), aika(27, "14.12")))

    def test_ajastus(self):
        yml = (KANSIO / ".github/workflows/ai_arviot.yml").read_text(encoding="utf-8")
        nhl = re.search(r"^name: (.+)$", (KANSIO / ".github/workflows/nhl.yml").read_text(encoding="utf-8"), re.M).group(1)
        self.assertIn(f"workflows: [{nhl}]", yml)
        self.assertIn("TZ: Europe/Helsinki", yml)
        # Tunnus annetaan vain kahdelle askeleelle: tarkistukseen ja hakuun
        self.assertEqual(yml.count("secrets.CLAUDE_CODE_OAUTH_TOKEN"), 2)
        self.assertNotRegex(yml, r"sk-ant|force")


if __name__ == "__main__":
    unittest.main()
