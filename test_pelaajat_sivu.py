import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone

import pelaajakertoimet

# Sivun laskennan (pelaajat.js) testit ajetaan Nodella. Ilman Nodea ne ohitetaan. Ei verkkoa.

KANSIO = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")

# Yksi ottelu ja pelaaja: malli 50 %, Kambin reilu 50 % kertoimella 1,90
ALKU = """
const pelaaja = { id: 1, nimi: "Matti Meikäläinen", joukkue: "Ilves", pp: "H", ketju: 1, tn: { pisteet_1: 0.5 },
                  kausi: { ottelut: 30, pisteet: 15 }, viime: { ottelut: 15, pisteet: 8 } };
const ottelu = { avain: "a", alkaa: "2999-01-01T00:00:00Z", koti: "Ilves", vieras: "TPS", kokoonpano: true,
                 pelaajat: [pelaaja] };
pelaajaData.ennusteet = { pvm: "2999-01-01", malli: { markkina_paino: 0.9 }, ottelut: [ottelu] };
const aseta = (kerroin, markkina) => {
  pelaajaData.kambi = { a: { "matti meikalainen": { pisteet_1: { kerroin, markkina } } } };
};
aseta(1.9, 0.5);
const analyysi = (kerroin, lahde) => analysoiKohde(ottelu, pelaaja, "pisteet_1", kerroin, lahde);
"""


@unittest.skipUnless(NODE, "Node puuttuu")
class SivuTesti(unittest.TestCase):
    def aja(self, koodi):
        # koodi asettaa muuttujan tulos, joka palautetaan Pythonille
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        ajo = subprocess.run([NODE, "-"], input=sivu + ALKU + koodi + "\nconsole.log(JSON.stringify(tulos));",
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        return json.loads(ajo.stdout)

    def test_value_tulee_hinnasta(self):
        a = self.aja('const tulos = analyysi(2.1, "Veikkaus");')
        self.assertEqual(a["luokka"], "plus")
        self.assertAlmostEqual(a["value"], 5.0)
        self.assertAlmostEqual(a["markkinaValue"], 5.0)
        self.assertAlmostEqual(a["marginaali"], (1 / 0.95 - 1) * 100)

    def test_value_vain_mallin_varassa(self):
        a = self.aja('aseta(1.9, null); const tulos = analyysi(2.5, "Veikkaus");')
        self.assertEqual(a["luokka"], "epavarma")
        self.assertIsNone(a["markkinaValue"])
        self.assertIn("vain malliin", a["johtopaatos"])

    def test_malli_optimistisempi_kuin_markkina(self):
        a = self.aja('pelaaja.tn.pisteet_1 = 0.62; const tulos = [analyysi(2.0, "Unibet"), analyysi(1.95, "Unibet")];')
        self.assertGreater(a[0]["value"], 0)
        self.assertEqual(a[0]["luokka"], "epavarma")
        self.assertIn("optimistisempi", a[0]["johtopaatos"])
        self.assertEqual(a[1]["luokka"], "miinus")
        self.assertIn("markkina ei", a[1]["johtopaatos"])
        self.assertIn("kääntyisi plussalle", a[1]["johtopaatos"])
        self.assertTrue(any("%-yks. markkinaa korkeammalla" in r for r in a[1]["riskit"]))

    def test_perustelu_ei_muuta_ennustetta_ja_suojaa_nimet(self):
        html, tn = self.aja("""
            pelaaja.nimi = "<b>Matti"; ottelu.kokoonpano = false;
            const html = perusteluHtml(ottelu, pelaaja, "pisteet_1", 2.1, "");
            const tulos = [html, pelaaja.tn.pisteet_1];""")
        self.assertEqual(tn, 0.5)
        self.assertIn("&lt;b&gt;Matti", html)
        self.assertIn("itse syötetty", html)
        self.assertIn("Kokoonpano on oletettu", html)
        for virhe in ("undefined", "NaN", "null"):
            self.assertNotIn(virhe, html)

    def test_alkanut_ottelu_ei_ole_vihje(self):
        ennen, jalkeen, a = self.aja("""
            aseta(2.2, 0.5);
            const ennen = laskeVihjeet().length;
            ottelu.alkaa = "2020-01-01T00:00:00Z";
            const tulos = [ennen, laskeVihjeet().length, analyysi(2.2, "Unibet")];""")
        self.assertEqual((ennen, jalkeen), (1, 0))
        self.assertEqual(a["luokka"], "epavarma")
        self.assertIn("alkanut", a["johtopaatos"])

    def test_vetojen_luokat(self):
        luokat = dict(self.aja("""
            const vedot = [];
            for (let i = 0; i < 20; i++) {
              vedot.push({ tyyppi: "pisteet", raja: 1, kerroin: 2.2, panos: 10, tn: 0.5, value: 10,
                           tila: i < 10 ? "osui" : "ei osunut", voitto: i < 10 ? 12 : -10 });
            }
            vedot.push({ sarja: "NHL", tyyppi: "maalit", raja: 1, kerroin: 4, panos: 10, tn: 0.3, value: 20,
                         kambi_reilu: null, tunnit_alkuun: -1.6, tila: "ei osunut", voitto: -10 });
            vedot.push({ tyyppi: "maalit", raja: 1, kerroin: 4, panos: 10, tn: 0.3, tila: "mitätöity", voitto: 0 });
            const tulos = laskeLuokat(vedot);"""))
        sarjat = {r["nimi"]: r for r in luokat["Sarja ja vetotyyppi"]}
        self.assertEqual({nimi: r["n"] for nimi, r in sarjat.items()}, {"Liiga · Piste 1+": 20, "NHL · Maali 1+": 1})
        piste = sarjat["Liiga · Piste 1+"]
        self.assertAlmostEqual(piste["roi"], 10.0)
        self.assertAlmostEqual(piste["odotetut"], 10.0)
        self.assertAlmostEqual(piste["virhe"], 49.46, places=1)
        self.assertIsNone(sarjat["NHL · Maali 1+"]["virhe"])
        self.assertEqual([r["nimi"] for r in luokat["Kirjausaika"]], ["Ottelun alettua", "Ei tiedossa (vanha veto)"])
        self.assertEqual([r["nimi"] for r in luokat["Valuen peruste"]], ["Vain malli", "Ei tiedossa (vanha veto)"])
        self.assertEqual([r["nimi"] for r in luokat["Value kirjattaessa"]], ["10–20 %", "20 % tai yli"])


class KerroinkuvaTesti(unittest.TestCase):
    def test_live_kertoimista_ei_tule_kuvaa(self):
        kertoimet = {"a": {"1": {"pisteet_1": [2.0, None]}}}
        alut = {"a": "2026-12-23T16:30:00Z"}
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "kuvat.json")
            for tunti, lisatty in [(17, 0), (15, 1)]:
                aika = datetime(2026, 12, 23, tunti, tzinfo=timezone.utc)
                self.assertEqual(pelaajakertoimet.lisaa_kerroinkuvat(polku, "Veikkaus", kertoimet, {}, aika, alut), lisatty)


if __name__ == "__main__":
    unittest.main()
