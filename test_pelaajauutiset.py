import copy
import unittest
from datetime import datetime, timezone
from unittest import mock

import nhl_pelaajamalli as nhl
import pelaajauutiset

# Ei verkkoa: vastaus on käsin tehty ESPN:n oletetussa muodossa

NYT = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def merkinta(nimi, tila="Out", aika="2026-12-22T18:30Z"):
    return {"athlete": {"displayName": nimi}, "status": tila, "date": aika, "details": {"type": "Knee"}}


def vastaus(*toronto):
    return {"injuries": [{"displayName": "Toronto Maple Leafs", "injuries": list(toronto)},
                         {"displayName": "Boston Bruins", "injuries": [merkinta("Toisen Joukkueen Mies")]}]}


def testiennusteet():
    tn = {t + "_" + str(k): 0.4 for t, rajat in nhl.RAJAT.items() for k in rajat}
    pelaajat = [{"id": i, "nimi": nimi, "joukkue": joukkue, "tn": dict(tn)} for i, nimi, joukkue in [
        (1, "Matti Meikäläinen", "Toronto Maple Leafs"), (2, "Teppo Testi", "Toronto Maple Leafs"),
        (3, "Matti Meikäläinen", "Boston Bruins")]]
    return {"ottelut": [{"avain": "NHL_1", "alkaa": "2026-12-24T00:00:00Z", "koti": "Toronto Maple Leafs",
                         "vieras": "Boston Bruins", "oletettu_pohja": ["2026-12-21", "2026-12-21"],
                         "pelaajat": pelaajat}]}


class PoissaoloTesti(unittest.TestCase):
    def setUp(self):
        kaytossa = mock.patch.object(pelaajauutiset, "POISSAOLOT_KAYTOSSA", True)
        kaytossa.start()
        self.addCleanup(kaytossa.stop)

    def test_terveystietoja_ei_kasitella_ilman_kayttoonottoa(self):
        with mock.patch.object(pelaajauutiset, "POISSAOLOT_KAYTOSSA", False):
            ennusteet, saatiin = self.lisaa(vastaus(merkinta("Matti Meikäläinen")))
        self.assertFalse(saatiin)
        self.assertEqual(ennusteet, testiennusteet())

    def lisaa(self, data):
        ennusteet = testiennusteet()
        return ennusteet, pelaajauutiset.lisaa_poissaolot(ennusteet, data, nhl.nhl_sama_joukkue, NYT)

    def test_merkinta_vain_oikean_joukkueen_pelaajalle(self):
        ennusteet, saatiin = self.lisaa(vastaus(merkinta("Matti Meikalainen")))
        self.assertTrue(saatiin)
        ottelu = ennusteet["ottelut"][0]
        self.assertEqual([p["id"] for p in ottelu["pelaajat"] if "poissaolo" in p], [1])
        self.assertEqual(ottelu["pelaajat"][0]["poissaolo"],
                         {"nimi": "Matti Meikalainen", "tila": "Out", "syy": "Knee",
                          "julkaistu": "2026-12-22T18:30Z", "ristiriita": False})
        self.assertEqual([len(x) for x in ottelu["poissaolot"]], [1, 1])
        self.assertEqual(ennusteet["poissaololahde"]["tarkistettu"], "2026-12-23T12:00:00+00:00")

    def test_todennakoisyydet_eivat_muutu(self):
        ennusteet, _ = self.lisaa(vastaus(merkinta("Matti Meikäläinen")))
        self.assertEqual([p["tn"] for p in ennusteet["ottelut"][0]["pelaajat"]],
                         [p["tn"] for p in testiennusteet()["ottelut"][0]["pelaajat"]])

    def test_merkintaa_vanhempi_kuin_viime_peli_on_ristiriitainen(self):
        for aika, ristiriita in [("2026-12-20T18:00Z", True), ("2026-12-21T18:00Z", False), ("eilen", False)]:
            ennusteet, _ = self.lisaa(vastaus(merkinta("Teppo Testi", aika=aika)))
            self.assertEqual(ennusteet["ottelut"][0]["pelaajat"][1]["poissaolo"]["ristiriita"], ristiriita, aika)

    def test_tuntematon_vastaus_ei_tarkoita_ettei_poissaoloja_ole(self):
        for data in (None, [], {}, {"injuries": None}, {"injuries": []}, {"injuries": [{"displayName": "X"}]},
                     {"injuries": [{"displayName": "X", "injuries": [{"athlete": None, "status": "Out"}]}]}):
            ennusteet, saatiin = self.lisaa(data)
            self.assertFalse(saatiin, data)
            self.assertEqual(ennusteet, testiennusteet())

    def test_varjo_sailyttaa_tarkistetut_poissaolot(self):
        ennusteet, _ = self.lisaa(vastaus(merkinta("Teppo Testi")))
        varjo = {}
        nhl.paivita_varjo(varjo, ennusteet, {}, NYT)
        poissaolot = copy.deepcopy(varjo["NHL_1"]["poissaolot"])
        self.assertEqual([list(p["pelaajat"]) for p in poissaolot], [["2"], []])
        # Seuraavalla ajolla listaa ei saada: aiemmin tarkistettu tieto jää voimaan
        nhl.paivita_varjo(varjo, testiennusteet(), {}, NYT)
        self.assertEqual(varjo["NHL_1"]["poissaolot"], poissaolot)
        uusi = {}
        nhl.paivita_varjo(uusi, testiennusteet(), {}, NYT)
        self.assertEqual(uusi["NHL_1"]["poissaolot"], [None, None])

    def test_puuttuva_joukkue_ei_ole_tyhja_lista(self):
        # Boston puuttuu vastauksesta kokonaan, Toronto on mukana ilman merkintöjä
        data = {"injuries": [{"displayName": "Toronto Maple Leafs", "injuries": []},
                             {"displayName": "New York Rangers", "injuries": [merkinta("Joku Muu")]}]}
        ennusteet, saatiin = self.lisaa(data)
        self.assertTrue(saatiin)
        self.assertEqual(ennusteet["ottelut"][0]["poissaolot"], [[], None])
        varjo = {}
        nhl.paivita_varjo(varjo, ennusteet, {}, NYT)
        self.assertEqual(varjo["NHL_1"]["poissaolot"][0]["pelaajat"], {})
        self.assertIsNone(varjo["NHL_1"]["poissaolot"][1])

    def test_osittainen_vastaus_ei_poista_aiempaa_tietoa(self):
        varjo = {}
        nhl.paivita_varjo(varjo, self.lisaa(vastaus(merkinta("Teppo Testi")))[0], {}, NYT)
        aiempi = copy.deepcopy(varjo["NHL_1"]["poissaolot"][0])
        ilman_torontoa = {"injuries": vastaus()["injuries"][1:]}
        nhl.paivita_varjo(varjo, self.lisaa(ilman_torontoa)[0], {}, NYT)
        self.assertEqual(varjo["NHL_1"]["poissaolot"][0], aiempi)


if __name__ == "__main__":
    unittest.main()
