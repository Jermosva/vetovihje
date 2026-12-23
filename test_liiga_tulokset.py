import json
import os
import runpy
import tempfile
import unittest
from datetime import date
from unittest import mock

import hae_maalivahdit
import pelaajatulokset

# Liigan tilastojen haku ja ratkaisu. Ei verkkoa: vastaukset ovat käsin tehtyjä.

OHJELMA = os.path.abspath(hae_maalivahdit.__file__)


def maali(tekija, syottajat=(), era=1, tyypit=()):
    return {"scorerPlayerId": tekija, "assistantPlayerIds": list(syottajat), "period": era, "goalTypes": list(tyypit)}


def ottelu(maalit):
    def pelaaja(pelaaja_id, rooli="CENTER"):
        return {"id": pelaaja_id, "firstName": "P", "lastName": str(pelaaja_id), "role": rooli, "roleCode": "KH", "line": 1}
    return {"game": {"ended": True, "homeTeam": {"goalEvents": maalit}, "awayTeam": {"goalEvents": []}},
            "homeTeamPlayers": [pelaaja(1), pelaaja(2), pelaaja(3), pelaaja(90, "GOALIE")],
            "awayTeamPlayers": [pelaaja(4), pelaaja(91, "GOALIE")]}


class HakuTesti(unittest.TestCase):
    def test_jatkoaika_lasketaan_mutta_voittolaukaus_ja_hylatty_ei(self):
        data = ottelu([maali(1, [2]), maali(1, [3], era=4), maali(2, era=5, tyypit=["VL"]), maali(3, tyypit=["VT0"])])
        rivit, hyvaksytyt, _ = hae_maalivahdit.pelaajarivit(data, "K", {})
        self.assertEqual({r[0]: (r[5], r[6]) for r in rivit}, {1: (2, 0), 2: (0, 1), 3: (0, 1)})
        self.assertEqual(hyvaksytyt, 2)

    def aja(self, kansio, data, tanaan):
        # Ajetaan koko ohjelma: ohjelmassa on yksi pelattu peli
        def hae(osoite, **_):
            vastaus = mock.Mock(status_code=200 if data else 500)
            vastaus.json.return_value = data
            if "schedule" in osoite:
                vastaus.status_code = 200
                vastaus.json.return_value = [{
                    "ended": True, "season": 2027, "id": 1, "start": "2026-12-01T16:30:00Z", "homeTeamName": "Ilves",
                    "awayTeamName": "TPS", "homeTeamGoals": 1, "awayTeamGoals": 0,
                    "finishedType": "ENDED_DURING_REGULAR_GAME_TIME"}] if osoite.endswith("2027") else []
            else:
                self.haut += 1
            return vastaus
        self.haut = 0
        class Paiva(date):
            today = classmethod(lambda _: date.fromisoformat(tanaan))
        vanha = os.getcwd()
        os.chdir(kansio)
        try:
            with mock.patch("requests.get", side_effect=hae), mock.patch("time.sleep"), mock.patch("builtins.print"), \
                    mock.patch("datetime.date", Paiva):
                runpy.run_path(OHJELMA, run_name="__main__")
            with open("liiga_pelaajat.json", encoding="utf-8") as tiedosto:
                peli = json.load(tiedosto)["pelit"]["2027_1"]
        finally:
            os.chdir(vanha)
        return {r[0]: (r[5], r[6]) for r in peli["pelaajat"]}, self.haut

    def test_korjattu_tilasto_haetaan_uudelleen(self):
        ensin, korjattu = ottelu([maali(1, [2])]), ottelu([maali(3, [2])])
        with tempfile.TemporaryDirectory() as kansio:
            for tanaan, data, tekija, haut in [
                    ("2026-12-02", ensin, 1, 1), ("2026-12-03", korjattu, 1, 0),      # haettu juuri: ei uutta hakua
                    ("2026-12-05", None, 1, 1),                                       # hakuvirhe ei hävitä tietoja
                    ("2026-12-05", dict(korjattu, homeTeamPlayers=[]), 1, 1),         # vajaa vastaus ei kelpaa
                    ("2026-12-05", korjattu, 3, 1), ("2026-12-06", ensin, 3, 0),
                    ("2027-01-20", ensin, 3, 0)]:                                     # vanhaa peliä ei enää haeta
                rivit, haettu = self.aja(kansio, data, tanaan)
                self.assertEqual((rivit[tekija][0], haettu), (1, haut), tanaan)


class RatkaisuTesti(unittest.TestCase):
    PELI = {"pvm": "2026-12-01", "ennusteet": [[1, 0.3, 0.3, 0.5, 0.2]], "vihjeet": {"1": {"maalit_1": ["varma", False]}},
            "tulokset": [[1, 1, 0], [4, 0, 0]]}

    def tiedosto(self, maalit):
        return {"2027_1": {"pelaajat": [[1, "K", "H", "KH", 1, maalit, 0, 0], [4, "V", "H", "KH", 1, 0, 0, 0]]}}

    def test_korjattu_tilasto_paivittyy_varjoon(self):
        # Sama kuin NHL:n varjossa: uusi toteuma korvaa vanhan, ja vanha jää historiaan
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "varjo.json")
            for maalit, historia in [(1, 0), (0, 1), (0, 1)]:
                if not os.path.exists(polku):
                    pelaajatulokset.tallenna_peleittain(polku, {"2027_1": self.PELI})
                with mock.patch.object(pelaajatulokset, "VARJO", polku), mock.patch("builtins.print"), \
                        mock.patch.object(pelaajatulokset, "tiedoston_pelit", self.tiedosto(maalit)), \
                        mock.patch.object(pelaajatulokset, "valimuisti", {}), \
                        mock.patch.object(pelaajatulokset.requests, "get") as haku:
                    pelaajatulokset.ratkaise_varjo()
                haku.assert_not_called()
                peli = pelaajatulokset.lue(polku, {})["2027_1"]
                self.assertEqual(peli["tulokset"], [[1, maalit, 0], [4, 0, 0]])
                self.assertEqual([h["tulokset"] for h in peli.get("tuloshistoria", [])], [[[1, 1, 0], [4, 0, 0]]] * historia)
                self.assertEqual((peli["ennusteet"], peli["vihjeet"]), (self.PELI["ennusteet"], self.PELI["vihjeet"]))

    def test_korjaus_ei_muuta_ratkaistua_vetoa_mutta_siita_kerrotaan(self):
        vedot = [{"id": "a", "pvm": "2026-12-01", "avain": "2027_1", "ottelu": "Ilves - TPS", "pelaaja": "P", "pelaaja_id": 1,
                  "tyyppi": "maalit", "raja": 1, "kerroin": 3.0, "panos": 10}]
        tulokset = {"a": {"tila": "osui", "toteuma": 1, "voitto": 20.0}}
        with tempfile.TemporaryDirectory() as kansio:
            polut = [os.path.join(kansio, nimi) for nimi in ("vedot.json", "tulokset.json")]
            for polku, sisalto in zip(polut, (vedot, tulokset)):
                with open(polku, "w", encoding="utf-8") as tiedosto:
                    json.dump(sisalto, tiedosto)
            for maalit, ilmoituksia in [(1, 0), (0, 1)]:
                with mock.patch.object(pelaajatulokset, "PELAAJAVEDOT", polut[0]), \
                        mock.patch.object(pelaajatulokset, "TULOKSET", polut[1]), \
                        mock.patch.object(pelaajatulokset, "tiedoston_pelit", self.tiedosto(maalit)), \
                        mock.patch("builtins.print") as tuloste:
                    pelaajatulokset.ratkaise_vedot()
                rivit = [" ".join(map(str, k[0])) for k in tuloste.call_args_list]
                self.assertEqual(sum("tilasto muuttui" in r for r in rivit), ilmoituksia)
                self.assertEqual(pelaajatulokset.lue(polut[1], {}), tulokset)


if __name__ == "__main__":
    unittest.main()
