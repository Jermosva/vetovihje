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

    def test_vanhentuneella_mallilla_ei_kirjata_vetoja(self):
        # laske_value.py on skripti: se ajetaan omassa kansiossaan valmiilla kertoimilla
        koti, vieras = "Toronto Maple Leafs", "Boston Bruins"
        malli = {"koti_ka": 3.1, "vieras_ka": 2.9, "hyok": {koti: 1.0, vieras: 1.0}, "puol": {koti: 1.0, vieras: 1.0},
                 "tasapelikerroin": 1.7, "vasymys": 0.04, "viimeisin_peli": {}, "mv_paino": 0.0, "mv_tasot": {}}
        alkaa = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(timespec="seconds").replace("+00:00", "Z")

        def yhtio(nimi, hinnat):
            return {"key": nimi, "title": nimi, "last_update": alkaa, "markets": [{"key": "h2h", "outcomes": [
                {"name": koti, "price": hinnat[0]}, {"name": vieras, "price": hinnat[1]}]}]}
        ottelu = {"id": "x", "sport_title": "NHL", "commence_time": alkaa, "home_team": koti, "away_team": vieras,
                  "bookmakers": [yhtio("Pinnacle", (1.95, 1.95))] + [yhtio("Yhtio" + str(i), (1.93, 1.93)) for i in range(5)]
                  + [yhtio("Coolbet", (2.10, 1.80))]}
        juuri = os.path.dirname(os.path.abspath(__file__))
        maarat = {}
        for nimi, laskettu in [("tuore", datetime.now(timezone.utc)), ("vanha", datetime.now(timezone.utc) - timedelta(days=60))]:
            with tempfile.TemporaryDirectory() as kansio:
                for tiedosto, sisalto in [("poisson.json", {"NHL": dict(malli, laskettu=laskettu.isoformat())}),
                                          ("ottelut.json", [ottelu]), ("kirjanpito.json", []), ("varjo.json", [])]:
                    with open(os.path.join(kansio, tiedosto), "w", encoding="utf-8") as f:
                        json.dump(sisalto, f)
                ajo = subprocess.run([sys.executable, os.path.join(juuri, "laske_value.py")], cwd=kansio, text=True, encoding="utf-8",
                                     capture_output=True, env=dict(os.environ, PYTHONPATH=juuri, PYTHONUTF8="1"))
                self.assertEqual(ajo.returncode, 0, ajo.stderr)
                with open(os.path.join(kansio, "kirjanpito.json"), encoding="utf-8") as f:
                    maarat[nimi] = len(json.load(f))
                self.assertEqual("vanhentunut" in ajo.stdout, nimi == "vanha")
        self.assertEqual(maarat["vanha"], 0, maarat)
        self.assertGreater(maarat["tuore"], 0, maarat)


if __name__ == "__main__":
    unittest.main()
