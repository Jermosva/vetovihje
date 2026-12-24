import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import poisson_malli as pm

# Testit eivät käytä verkkoa: NHL:n vastaukset ovat käsin tehtyjä

NYT = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
JOUKKUEET = {"TOR": "Toronto Maple Leafs", "BOS": "Boston Bruins", "UTA": "Utah Hockey Club"}


def rivi(peli_id=1, k=4, v=2, voitto=1, varsinainen=1, jatkoaikatappio=0, pvm="2026-12-21", vieras="BOS"):
    # Kotijoukkueen rivi kuten rajapinnan team/summary-raportissa
    return {"gameId": peli_id, "gameDate": pvm, "homeRoad": "H", "teamFullName": "Toronto Maple Leafs",
            "opponentTeamAbbrev": vieras, "goalsFor": k, "goalsAgainst": v, "wins": voitto,
            "winsInRegulation": varsinainen, "otLosses": jatkoaikatappio}


def vastaus(koodi=200, data=(), yhteensa=None, otsakkeet=None):
    v = mock.Mock(status_code=koodi, headers=otsakkeet or {}, text="virhe")
    v.json.return_value = {"data": list(data), "total": len(data) if yhteensa is None else yhteensa}
    return v


class NhlHakuTesti(unittest.TestCase):
    def setUp(self):
        self.uni = mock.patch.object(pm.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def hae(self, *vastaukset):
        self.haku = mock.patch.object(pm.requests, "get", side_effect=vastaukset).start()
        return pm.hae_nhl_kausi(20262027, NYT)

    def test_60_minuutin_tulos(self):
        for r, odotettu in [
                (rivi(k=4, v=2), (4, 2, True, False)),
                (rivi(k=1, v=3, voitto=0, varsinainen=0), (1, 3, False, False)),
                (rivi(k=3, v=2, varsinainen=0), (2, 2, True, True)),                           # jatkoaikavoitto
                (rivi(k=2, v=3, voitto=0, varsinainen=0, jatkoaikatappio=1), (2, 2, False, True)),
                (rivi(k=2, v=2, varsinainen=0), (2, 2, True, True)),                           # voittolaukausvoitto
                (rivi(k=2, v=2, voitto=0, varsinainen=0, jatkoaikatappio=1), (2, 2, False, True))]:
            p = pm.muunna_nhl(r, JOUKKUEET)
            self.assertEqual((p["k60"], p["v60"], p["koti_voitti"], p["jatkoaika"]), odotettu)
        p = pm.muunna_nhl(rivi(vieras="UTA"), JOUKKUEET)
        self.assertEqual((p["koti"], p["vieras"], p["paiva"].date()), ("Toronto Maple Leafs", "Utah Mammoth", date(2026, 12, 21)))

    def test_sivut_ja_kesken_oleva_pelipaiva(self):
        rivit = self.hae(vastaus(data=[rivi(1), rivi(2)], yhteensa=3), vastaus(data=[rivi(3, pvm="2026-12-23")], yhteensa=3))
        self.assertEqual([r["gameId"] for r in rivit], [1, 2])       # tämän pelipäivän pelit voivat olla kesken
        self.assertEqual([k.kwargs["params"]["start"] for k in self.haku.call_args_list], [0, 2])
        self.assertIn("seasonId>=20262027", self.haku.call_args.kwargs["params"]["cayenneExp"])

    def test_vajaa_haku_hylataan(self):
        self.assertIsNone(self.hae(vastaus(400)))
        self.assertIsNone(self.hae(vastaus(data=[rivi(1)], yhteensa=3), vastaus(data=[], yhteensa=3)))

    def test_hidastuspyyntoa_noudatetaan(self):
        rivit = self.hae(vastaus(429, otsakkeet={"Retry-After": "49"}), vastaus(data=[rivi(1)]))
        self.assertEqual(len(rivit), 1)
        self.uni.assert_called_once_with(50)
        self.assertIsNone(self.hae(*[vastaus(429)] * 3))             # luovutetaan kolmen yrityksen jälkeen

    def test_yhden_kauden_virhe_ei_tuota_vajaata_mallia(self):
        with mock.patch.object(pm, "hae_nhl_joukkueet", return_value=JOUKKUEET), \
                mock.patch.object(pm, "hae_nhl_kausi", side_effect=[[rivi(1)], None, [rivi(2)], [rivi(3)]]):
            self.assertEqual(pm.hae_pelit("NHL"), [])

    def test_liigan_ja_shln_yhden_kauden_virhe_ei_tuota_vajaata_mallia(self):
        for sarja, haku, muunto in [("Liiga", "hae_kausi", "muunna"), ("SHL", "hae_shl_kausi", "muunna_shl")]:
            with mock.patch.object(pm, haku, side_effect=[[1], [2], [3], None]), mock.patch.object(pm, muunto):
                self.assertEqual(pm.hae_pelit(sarja), [])

    def test_yhden_sarjan_katkos_ei_kaada_ajoa(self):
        for virhe in [pm.requests.ConnectionError("poikki"), KeyError("uusi muoto")]:
            with mock.patch.object(pm, "hae_nhl_joukkueet", side_effect=virhe), mock.patch("builtins.print"):
                self.assertEqual(pm.hae_pelit("NHL"), [])


class VanhentuminenTesti(unittest.TestCase):
    def test_vanhentunut_malli(self):
        def malli(tuntia):
            return {"laskettu": (NYT - timedelta(hours=tuntia)).isoformat()}
        self.assertFalse(pm.malli_vanhentunut(malli(1), NYT))
        self.assertFalse(pm.malli_vanhentunut(malli(48), NYT))
        self.assertTrue(pm.malli_vanhentunut(malli(49), NYT))
        self.assertTrue(pm.malli_vanhentunut({"hyok": {}}, NYT))     # laskenta-aikaa ei tiedetä

    def test_tallennettava_malli(self):
        self.haku = mock.patch.object(pm.requests, "get", side_effect=[vastaus(data=[
            {"triCode": "TOR", "fullName": "Toronto Maple Leafs"}, {"triCode": "BOS", "fullName": "Boston Bruins"}])]
            + [vastaus(data=[rivi(i, pvm=f"2026-12-{10 + i}") for i in range(4)])] * len(pm.NHL_KAUDET)).start()
        malli = pm.tallennettava_malli("NHL", pm.hae_pelit("NHL"), NYT)
        self.assertEqual(malli["laskettu"], "2026-12-23T12:00:00+00:00")
        self.assertEqual(malli["viimeisin_peli"], {"Toronto Maple Leafs": "2026-12-13", "Boston Bruins": "2026-12-13"})
        self.assertAlmostEqual(malli["koti_ka"], 4)         # kaikki pelit 4–2
        self.assertAlmostEqual(malli["vieras_ka"], 2)
        self.assertFalse(pm.malli_vanhentunut(malli, NYT))

    def aja_value(self, sarja, malli, koti, vieras, laskettu=None):
        # laske_value.py on skripti: se ajetaan omassa kansiossaan valmiilla kertoimilla. Palauttaa kirjatut vedot,
        # varjon ja tulosteen. Verkko on estetty: vetoja ei saa jäädä kirjaamatta puuttuvan haun takia.
        alkaa = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(timespec="seconds").replace("+00:00", "Z")

        def yhtio(nimi, hinnat):
            return {"key": nimi, "title": nimi, "last_update": alkaa, "markets": [{"key": "h2h", "outcomes": [
                {"name": koti, "price": hinnat[0]}, {"name": vieras, "price": hinnat[1]}]}]}
        ottelu = {"id": "x", "sport_title": sarja, "commence_time": alkaa, "home_team": koti, "away_team": vieras,
                  "bookmakers": [yhtio("Pinnacle", (1.95, 1.95))] + [yhtio("Yhtio" + str(i), (1.93, 1.93)) for i in range(5)]
                  + [yhtio("Coolbet", (2.10, 1.80))]}
        juuri = os.path.dirname(os.path.abspath(__file__))
        malli = dict(malli, laskettu=(laskettu or datetime.now(timezone.utc)).isoformat())
        with tempfile.TemporaryDirectory() as kansio:
            for tiedosto, sisalto in [("poisson.json", {sarja: malli}), ("ottelut.json", [ottelu]),
                                      ("kirjanpito.json", []), ("varjo.json", [])]:
                with open(os.path.join(kansio, tiedosto), "w", encoding="utf-8") as f:
                    json.dump(sisalto, f)
            ajo = subprocess.run([sys.executable, "-c", "import runpy, socket, sys\n"
                                  "def esto(*a, **k): raise OSError('verkko on estetty testissä')\n"
                                  "socket.socket.connect = socket.getaddrinfo = esto\n"
                                  "runpy.run_path(sys.argv[1], run_name='__main__')", os.path.join(juuri, "laske_value.py")],
                                 cwd=kansio, text=True, encoding="utf-8", capture_output=True,
                                 env=dict(os.environ, PYTHONPATH=juuri, PYTHONUTF8="1"))
            self.assertEqual(ajo.returncode, 0, ajo.stderr)
            luetut = []
            for tiedosto in ("kirjanpito.json", "varjo.json"):
                with open(os.path.join(kansio, tiedosto), encoding="utf-8") as f:
                    luetut.append(json.load(f))
        return (*luetut, ajo.stdout)

    def test_liigan_vedot_kirjataan_ilman_maalivahtitietoja(self):
        # Versio 10 odotti kokoonpanoa, jota ei julkaista ennen ajoja: yhtään Liigan vetoa ei kirjattu 1.12.2026 jälkeen
        malli = {"koti_ka": 2.8, "vieras_ka": 2.6, "hyok": {"K-Espoo": 1.0, "Ilves": 1.0}, "puol": {"K-Espoo": 1.0, "Ilves": 1.0},
                 "tasapelikerroin": 1.3, "vasymys": 0.02, "viimeisin_peli": {}, "mv_paino": 0.5, "mv_tasot": {"1": 0.2}}
        vedot, varjo, tuloste = self.aja_value("Liiga", malli, "Kiekko-Espoo", "Ilves")
        self.assertEqual([(v["sarja"], v["versio"], v["odotetut"]) for v in vedot], [("Liiga", 11, [2.8, 2.6])])
        self.assertTrue(varjo)
        self.assertNotIn("::warning::", tuloste)

    def test_varoitus_kun_malli_puuttuu_kaikilta(self):
        malli = {"koti_ka": 2.8, "vieras_ka": 2.6, "hyok": {"Ilves": 1.0}, "puol": {"Ilves": 1.0},
                 "tasapelikerroin": 1.3, "vasymys": 0.02, "viimeisin_peli": {}}
        vedot, varjo, tuloste = self.aja_value("Liiga", malli, "Tuntematon", "Ilves")
        self.assertEqual((vedot, {v["esto"] for v in varjo}), ([], {"malli_ei_tiedossa"}))
        self.assertIn("::warning::Liiga", tuloste)

    def test_vanhentuneella_mallilla_ei_kirjata_vetoja(self):
        koti, vieras = "Toronto Maple Leafs", "Boston Bruins"
        malli = {"koti_ka": 3.1, "vieras_ka": 2.9, "hyok": {koti: 1.0, vieras: 1.0}, "puol": {koti: 1.0, vieras: 1.0},
                 "tasapelikerroin": 1.7, "vasymys": 0.04, "viimeisin_peli": {}, "mv_paino": 0.0, "mv_tasot": {}}
        maarat = {}
        for nimi, laskettu in [("tuore", None), ("vanha", datetime.now(timezone.utc) - timedelta(days=60))]:
            vedot, _, tuloste = self.aja_value("NHL", malli, koti, vieras, laskettu)
            maarat[nimi] = len(vedot)
            self.assertEqual("vanhentunut" in tuloste, nimi == "vanha")
        self.assertEqual(maarat["vanha"], 0, maarat)
        self.assertGreater(maarat["tuore"], 0, maarat)


class TakautuvaTesti(unittest.TestCase):
    def test_ennuste_ei_nae_tulevia_peleja(self):
        # Maalivahtien tasot laskettiin aiemmin kaikista peleistä, myös arvioitavan pelin jälkeisistä
        def peli(paivia, k60, kxg):
            return {"koti": "A", "vieras": "B", "k60": k60, "v60": 2, "koti_voitti": k60 > 2, "jatkoaika": k60 == 2,
                    "paiva": pm.ARVIOINTI_ALKAA + timedelta(days=paivia), "kausi": 2026, "kxg": kxg, "vxg": 2.0,
                    "koti_mv": 1, "vieras_mv": 2, "koti_eilen": False, "vieras_eilen": False, "k_malli": k60, "v_malli": 2}
        alku = [peli(-9, 3, 2.5), peli(-6, 1, 3.0), peli(-3, 4, 3.5), peli(0, 3, 3.0)]
        ennusteet = [pm.keraa_ennusteet(alku + [peli(3, *tuleva)])[0] for tuleva in ((0, 6.0), (9, 1.0))]
        self.assertEqual(ennusteet[0], ennusteet[1])
        self.assertIsNotNone(ennusteet[0]["vieras_mv"])


if __name__ == "__main__":
    unittest.main()
