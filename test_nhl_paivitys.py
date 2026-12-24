import json
import os
import re
import tempfile
import mallien_seuranta
import pelaajamalli
import pelaajatulokset
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timedelta, timezone

import nhl_esikatselu
import nhl_paivitys as ajo


class Tyonkulku(unittest.TestCase):
    def test_nhl_ajo_kaynnistyy_olemassa_olevien_ajojen_perassa(self):
        # Väärä nimi ei aiheuttaisi GitHubissa virhettä: ajo jäisi vain käynnistymättä
        kansio = Path(__file__).parent / ".github" / "workflows"
        lista = re.search(r"workflows: \[(.+)\]", (kansio / "nhl.yml").read_text(encoding="utf-8")).group(1)
        nimet = {re.search(r"^name: (.+)$", (kansio / f).read_text(encoding="utf-8"), re.M).group(1).strip()
                 for f in ("vetovihje.yml", "pelaajaennusteet.yml")}
        self.assertEqual({n.strip() for n in lista.split(",")}, nimet)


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

    def test_rajoitettu_haku(self):
        ennen = ajo.nhl.hae_json
        with patch("nhl_paivitys.requests.Session") as session, patch("nhl_paivitys.time.sleep") as tauko:
            from unittest.mock import Mock
            haku = session.return_value.__enter__.return_value.get
            haku.side_effect = [Mock(status_code=429, headers={"Retry-After":"73"}),Mock(status_code=200)]
            with ajo.rauhallinen_haku():
                eka = ajo.nhl.hae_json("testi")
                self.assertIs(eka, ajo.nhl.hae_json("testi"))
            self.assertEqual(haku.call_count,2)
            tauko.assert_any_call(73)
        self.assertIs(ennen,ajo.nhl.hae_json)

    def test_joukkuemalli_lasketaan_kerran_pelipaivassa(self):
        nyt = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as kansio, patch.object(
                ajo, "JOUKKUEMALLI", str(Path(kansio) / "malli.json")), patch.object(
                ajo.poisson_malli, "tallennettava_malli", side_effect=lambda s, p, n: {"laskettu": n.isoformat()}), patch.object(
                ajo.poisson_malli, "hae_pelit", side_effect=[[], [1], [], []]) as hae:
            with self.assertRaises(ValueError):                              # ei mallia eikä pelejä
                ajo.joukkuemalli(nyt)
            self.assertEqual(ajo.joukkuemalli(nyt)["laskettu"], nyt.isoformat())
            ajo.joukkuemalli(nyt + timedelta(hours=5))                       # sama pelipäivä: ei uutta hakua
            self.assertEqual(hae.call_count, 2)
            # Haku epäonnistuu: eilinen malli kelpaa, viikon vanha ei
            self.assertEqual(ajo.joukkuemalli(nyt + timedelta(days=1))["laskettu"], nyt.isoformat())
            with self.assertRaises(ValueError):
                ajo.joukkuemalli(nyt + timedelta(days=7))

    def test_esikatselu_alkaa_julkaistuista_tiedostoista(self):
        with tempfile.TemporaryDirectory() as kansio:
            repo, oma = Path(kansio) / "repo", Path(kansio) / "oma"
            repo.mkdir(), oma.mkdir()
            for nimi in ajo.TIEDOSTOT:
                (repo / nimi).write_text("pitkä julkaistu")
            (oma / ajo.nhl.PELAAJADATA).write_text("lyhyt")
            (oma / ajo.nhl.VARJO).write_text("oma")
            with patch.object(nhl_esikatselu, "ROOT", repo), patch.object(nhl_esikatselu, "CACHE", oma):
                nhl_esikatselu.pohjusta()
            self.assertEqual((oma / ajo.nhl.PELAAJADATA).read_text(), "pitkä julkaistu")
            self.assertEqual((oma / ajo.nhl.VARJO).read_text(), "oma")                 # oma seuranta säilyy
            self.assertEqual((oma / ajo.JOUKKUEMALLI).read_text(), "pitkä julkaistu")

    def test_historia_kattaa_kaikki_kaudet(self):
        # 28 päivän historialla malli oli selvästi heikompi (analyysi/README.md)
        data = json.loads((ajo.JUURI / ajo.nhl.PELAAJADATA).read_text("utf8"))
        self.assertGreaterEqual(len(data["pelit"]), 3224)
        self.assertTrue(all(len(r) == ajo.nhl.RIVIN_PITUUS for p in data["pelit"].values() for r in p["pelaajat"]))

    def test_puuttuva_peli(self):
        nyt = datetime(2026, 12, 26, 22, tzinfo=timezone.utc)
        ohjelma = [dict(gameState="FUT", startTimeUTC="2026-12-26T23:00:00Z", id=1)]
        with self.assertRaises(ValueError):
            ajo.tarkista({"ottelut":[]}, ohjelma, nyt)
        ajo.tarkista({"ottelut":[]}, [], nyt)

    def test_varjo_ei_kasva_joka_ajossa(self):
        # Ajo käynnistyy lähes joka tunti. Kaikkien versioiden tallennus kasvattaisi tiedoston yli GitHubin rajan
        alku = datetime(2026, 12, 27, tzinfo=timezone.utc)
        peli, kirjatut = None, []
        for tunteja in range(30, 0, -1):
            nyt, hinnoiteltu = alku - timedelta(hours=tunteja), tunteja <= 25
            if ajo.kirjataan_varjoon(peli, hinnoiteltu, alku, nyt):
                kirjatut.append(tunteja)
                uusi = {"kirjattu": nyt.isoformat(), "kertoimet": {"1": {}} if hinnoiteltu else {}}
                peli = dict(uusi, versiot=(peli or {}).get("versiot", []) + ([peli] if peli else []))
        self.assertEqual(kirjatut, [30, 25, 19, 13, 7, 2, 1])

    def test_vanhat_versiot_arkistoidaan(self):
        nyt = datetime(2027, 1, 10, tzinfo=timezone.utc)
        def peli(alkaa, tulokset, n):
            rivi = {"pvm": alkaa[:10], "alkaa": alkaa, "ennusteet": [n], "tulokset": tulokset, "versiot": [{"n": n}]}
            return dict(rivi, sinetti=pelaajamalli.sinetti(rivi))
        varjo = {"NHL_1": peli("2026-12-27T00:00:00Z", [], 1), "NHL_2": peli("2027-01-02T00:00:00Z", [], 2),
                 "NHL_3": peli("2027-01-09T00:00:00Z", [], 3), "NHL_4": peli("2027-01-02T00:00:00Z", None, 4)}
        ennen = json.loads(json.dumps(varjo))
        kansio = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                ajo.arkistoi(varjo, nyt)
                self.assertEqual([a for a, p in varjo.items() if "versiot" in p], ["NHL_3", "NHL_4"])  # tuore ja ratkaisematon
                self.assertEqual(ajo.kaikki_tiedostot(".")[len(ajo.TIEDOSTOT):],
                                 ["nhl_varjoarkisto_2026-12.json", "nhl_varjoarkisto_2027-01.json"])
                self.assertEqual(mallien_seuranta.liita_arkisto(json.loads(json.dumps(varjo))), ennen)   # mitään ei katoa
                varjo["NHL_1"]["versiot"] = [{"n": 9}]
                ajo.arkistoi(varjo, nyt)                                # myöhempi lisäys ei korvaa aiempaa
                self.assertEqual(ajo.lue("nhl_varjoarkisto_2026-12.json", {}), {"NHL_1": [{"n": 1}, {"n": 9}]})
            finally:
                os.chdir(kansio)
        self.assertEqual(mallien_seuranta.muutetut(varjo), [])

    def test_arkisto_julkaistaan(self):
        tyonkulku = (ajo.JUURI / ".github" / "workflows" / "nhl.yml").read_text(encoding="utf-8")
        self.assertIn(ajo.nhl.VARJOARKISTO.format("*"), tyonkulku)
        self.assertEqual(ajo.nhl.VARJOARKISTO.format("*"), mallien_seuranta.NHL_ARKISTO)
        for nimi in ajo.TIEDOSTOT:
            self.assertIn(nimi, tyonkulku)

    def test_samannimisia_ei_yhdisteta(self):
        peli = dict(avain="a", pelaajat=[dict(nimi="A B", id=1), dict(nimi="A B", id=2)])
        self.assertEqual(ajo.kambi_idt([peli], {"a":{"a b":{"pisteet_1":{}}}}), {})
