import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import kohdeanalyysi as ka

# Ei verkkoa eikä oikeaa tekoälyä: syötteet ja vastaukset ovat käsin tehtyjä

NYT = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
ALKANUT = datetime(2026, 12, 24, 0, 0, tzinfo=timezone.utc)
LAHDE = {"nimi": "Testilehti", "osoite": "https://esimerkki.test/rss", "luotettavuus": "testi", "sarja": "NHL"}

RSS = """<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Uutiset</title>
<item><title>Matti Meikäläinen ruled out for Leafs</title><link>https://esimerkki.test/1</link>
<pubDate>Wed, 23 Dec 2026 08:00:00 +0200</pubDate></item>
<item><title>Matti Meikalainen returns to practice</title><link>https://esimerkki.test/2</link>
<pubDate>Tue, 22 Dec 2026 08:00:00 +0000</pubDate></item>
<item><title>Matti Meikäläinen ruled out for Leafs</title><link>https://esimerkki.test/kopio</link></item>
<item><title>Bruins make a trade</title><link>https://esimerkki.test/3</link>
<pubDate>Tue, 01 Dec 2026 08:00:00 +0000</pubDate></item>
<item><title>Rangers win again</title><link>https://esimerkki.test/4</link></item>
<item><title>Leafs vaarallinen linkki</title><link>javascript:alert(1)</link></item>
</channel></rss>""".encode("utf-8")


def testiennusteet():
    return {"versio": 1, "ottelut": [{
        "avain": "NHL_1", "alkaa": "2026-12-24T00:00:00Z", "koti": "Toronto Maple Leafs", "vieras": "Boston Bruins",
        "pelaajat": [{"id": 1, "nimi": "Matti Meikäläinen", "joukkue": "Toronto Maple Leafs",
                      "tn": {"pisteet_1": 0.5, "maalit_1": 0.3}}]}]}


def kerroinkuva(tuntia_sitten=1, kerroin=2.1):
    return {"NHL_1": [{"aika": (NYT - timedelta(hours=tuntia_sitten)).isoformat(), "yhtio": "Veikkaus", "ja": True,
                       "kertoimet": {"1": {"pisteet_1": [kerroin, None], "maalit_1": [3.0, None]}},
                       "kambi": {"1": {"pisteet_1": [1.9, 0.5]}}}]}


def kohteet():
    return ka.etsi_kohteet("NHL", testiennusteet(), {}, kerroinkuva(), NYT)


def vastaus(arvio="varoittaa", perustelu="Uutisen mukaan pelaaja on sivussa.", lahteet=(), **muut):
    return json.dumps(dict({"arvio": arvio, "perustelu": perustelu, "lahteet": list(lahteet)}, **muut))


class KohdeTesti(unittest.TestCase):
    def test_value_ja_paras_kerroin(self):
        lista = kohteet()
        self.assertEqual([k["tyyppi"] for k in lista], ["pisteet_1"])      # maali: 0,3 × 3,0 − 1 = −10 %
        self.assertEqual((lista[0]["kerroin"], lista[0]["yhtio"]), (2.1, "Veikkaus"))
        self.assertAlmostEqual(lista[0]["value"], 0.05)
        self.assertEqual(lista[0]["vastustaja"], "Boston Bruins")

    def test_raja_on_miinus_viisi_prosenttia(self):
        for kerroin, maara in [(1.9, 1), (1.88, 0)]:
            kuvat = kerroinkuva(kerroin=kerroin)
            kuvat["NHL_1"][0]["kambi"] = {"1": {"pisteet_1": [1.8, 0.5]}}
            self.assertEqual(len(ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT)), maara, kerroin)

    def test_vanhaa_kuvaa_tai_alkanutta_ottelua_ei_kayteta(self):
        self.assertEqual(ka.etsi_kohteet("NHL", testiennusteet(), {}, kerroinkuva(tuntia_sitten=5), NYT), [])
        self.assertEqual(ka.etsi_kohteet("NHL", testiennusteet(), {}, kerroinkuva(), ALKANUT), [])


class UutisTesti(unittest.TestCase):
    def test_syote(self):
        uutiset = ka.lue_syote(RSS, LAHDE, NYT)
        self.assertEqual(len(uutiset), 5)                 # javascript-linkki hylätty
        self.assertEqual(uutiset[0]["julkaistu"], "2026-12-23T06:00:00+00:00")
        self.assertIsNone(uutiset[2]["julkaistu"])

    def test_atom(self):
        atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Otsikko</title>
            <link href="https://esimerkki.test/a"/><updated>2026-12-23T08:00:00Z</updated></entry></feed>"""
        self.assertEqual([(u["osoite"], u["julkaistu"]) for u in ka.lue_syote(atom, LAHDE, NYT)],
                         [("https://esimerkki.test/a", "2026-12-23T08:00:00+00:00")])

    def test_tuntematon_sisalto_ei_ole_tyhja_syote(self):
        for sisalto in (None, b"", b"<html></html>", b"ei xml", b'<!DOCTYPE x [<!ENTITY a "b">]><rss></rss>'):
            self.assertIsNone(ka.lue_syote(sisalto, LAHDE, NYT), sisalto)
        self.assertEqual(ka.lue_syote(b"<rss><channel></channel></rss>", LAHDE, NYT), [])

    def test_kohteen_uutiset(self):
        uutiset = ka.kohteen_uutiset(kohteet()[0], ka.lue_syote(RSS, LAHDE, NYT), NYT)
        self.assertEqual([u["osoite"][-1] for u in uutiset], ["1", "2", "3"])    # kopio ja Rangers pois
        self.assertEqual([u["aihe"] for u in uutiset], ["poissa", "palaa", "muu"])
        self.assertEqual([u["ristiriita"] for u in uutiset], [True, True, False])
        self.assertEqual([u["vanhentunut"] for u in uutiset], [False, False, True])
        self.assertEqual(uutiset[2]["koskee"], "vastustaja")

    def test_valimuisti(self):
        valimuisti = {}
        with mock.patch.object(ka, "UUTISLAHTEET", [LAHDE]), \
                mock.patch.object(ka, "hae_syote", side_effect=[RSS, None]) as haku:
            self.assertEqual(len(ka.hae_uutiset("NHL", valimuisti, NYT)), 5)
            ka.hae_uutiset("NHL", valimuisti, NYT + timedelta(minutes=59))
            self.assertEqual(haku.call_count, 1)
            # Haku epäonnistuu: vanhat uutiset ja niiden tarkistusaika säilyvät
            uutiset = ka.hae_uutiset("NHL", valimuisti, NYT + timedelta(minutes=60))
            self.assertEqual(haku.call_count, 2)
            self.assertEqual(uutiset[0]["tarkistettu"], NYT.isoformat())
            self.assertIsNone(ka.hae_uutiset("Liiga", valimuisti, NYT))          # ei lähteitä


class TekoalyTesti(unittest.TestCase):
    def arvioi(self, tekoalyt, vanhat=None, kutsuja=5):
        uutiset = ka.kohteen_uutiset(kohteet()[0], ka.lue_syote(RSS, LAHDE, NYT), NYT)
        with mock.patch.object(ka, "TEKOALYT", tekoalyt):
            return ka.arvioi(kohteet()[0], uutiset, vanhat or {}, kutsuja, NYT)

    def test_keksitty_tieto_hylataan(self):
        aineisto = ka.tee_aineisto(kohteet()[0], [])
        self.assertIsNotNone(ka.lue_vastaus(vastaus(perustelu="Kerroin 2,1 ja value 5.0 %."), aineisto))
        for teksti in (None, "ei json", "[]", vastaus(arvio="varma"), vastaus(todennakoisyys=0.7),
                       vastaus(perustelu="Todennäköisyys on 73 %."), vastaus(perustelu=""),
                       vastaus(lahteet=["https://keksitty.test"])):
            self.assertIsNone(ka.lue_vastaus(teksti, aineisto), teksti)

    def test_usea_tekoaly_ja_virheen_eristys(self):
        kaatuva = mock.Mock(side_effect=RuntimeError("salainen avain"))
        arviot, tehty = self.arvioi({
            "a": lambda kehote: vastaus(lahteet=["https://esimerkki.test/1"]),
            "b": lambda kehote: vastaus("tukee", "Hinta on hyvä."), "c": kaatuva})
        self.assertEqual({n: a["arvio"] for n, a in arviot.items()}, {"a": "varoittaa", "b": "tukee"})
        self.assertEqual(tehty, 3)

    def test_samaa_aineistoa_ei_kysyta_uudelleen(self):
        kysy = mock.Mock(return_value=vastaus())
        arviot, _ = self.arvioi({"a": kysy})
        toinen, tehty = self.arvioi({"a": kysy}, arviot)
        self.assertEqual((toinen, tehty, kysy.call_count), (arviot, 0, 1))
        self.assertEqual(self.arvioi({"a": kysy}, kutsuja=0), ({}, 0))

    def test_analyysi_ei_muuta_ennustetta(self):
        lista = kohteet()
        ennen = copy.deepcopy(lista)
        with mock.patch.object(ka, "TEKOALYT", {"a": lambda kehote: vastaus()}):
            uudet = ka.analysoi(lista, {"NHL": None}, {}, NYT)
        kohde = uudet["NHL_1"]["kohteet"]["1|pisteet_1"]
        self.assertEqual(lista, ennen)
        self.assertEqual({k: kohde[k] for k in ennen[0]}, ennen[0])
        self.assertIsNone(kohde["uutiset"])              # ei tarkistettu, eri asia kuin []


class SeurantaTesti(unittest.TestCase):
    def test_analyysi_lukittuu_pelin_alkaessa(self):
        uudet = ka.analysoi(kohteet(), {}, {}, NYT)
        analyysit = {}
        ka.lisaa_analyysit(analyysit, uudet, ALKANUT)
        self.assertEqual(analyysit, {})
        ka.lisaa_analyysit(analyysit, uudet, NYT)
        ennen = copy.deepcopy(analyysit)
        uudet["NHL_1"]["ottelu"] = "muutettu"
        ka.lisaa_analyysit(analyysit, uudet, ALKANUT)
        self.assertEqual(analyysit, ennen)

    def test_tekoalyn_vaikutus_mitataan(self):
        def kohde(pelaaja_id, arvio):
            return {"pelaaja_id": pelaaja_id, "tyyppi": "pisteet_1", "tn": 0.5, "kerroin": 2.1,
                    "tekoaly": {"a": {"arvio": arvio}} if arvio else {}}
        analyysit = {"NHL_1": {"sarja": "NHL", "kohteet": {
            "1": kohde(1, "tukee"), "2": kohde(2, "varoittaa"), "3": kohde(3, None), "9": kohde(9, "tukee")}},
            "NHL_2": {"sarja": "NHL", "kohteet": {"1": kohde(1, "tukee")}}}
        varjot = {"NHL": {"NHL_1": {"tulokset": [[1, 1, 0, 3], [2, 0, 0, 1], [3, 0, 1, 2]]},
                          "NHL_2": {"tulokset": None}}}
        ryhmat = ka.vertaa_tekoalya(analyysit, varjot)
        self.assertEqual({k: (r["n"], r["osumat"]) for k, r in ryhmat.items()},
                         {("NHL", "kaikki", ""): (3, 2), ("NHL", "a", "tukee"): (1, 1), ("NHL", "a", "varoittaa"): (1, 0)})
        self.assertAlmostEqual(ryhmat[("NHL", "a", "tukee")]["voitto"], 1.1)

    def test_oletuksena_pois_paalta(self):
        self.assertEqual((ka.UUTISLAHTEET, ka.TEKOALYT), ([], {}))
        with mock.patch.object(ka.requests, "get") as haku, mock.patch.object(ka, "lue") as luku, \
                mock.patch.object(ka, "tallenna_peleittain") as tallennus:
            ka.aja()
        for kutsu in (haku, luku, tallennus):
            kutsu.assert_not_called()


if __name__ == "__main__":
    unittest.main()
