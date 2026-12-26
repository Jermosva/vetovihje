import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import kohdeanalyysi as ka
import pelaajakertoimet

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
    aika = (NYT - timedelta(hours=tuntia_sitten)).isoformat()
    return {"NHL_1": [{"aika": aika, "haettu": aika, "kambi_haettu": aika, "yhtio": "Veikkaus", "ja": True,
                       "kertoimet": {"1": {"pisteet_1": [kerroin, None], "maalit_1": [3.0, None]}},
                       "kambi": {"1": {"pisteet_1": [1.9, 0.5]}}}]}


def kohteet():
    return ka.etsi_kohteet("NHL", testiennusteet(), {}, kerroinkuva(), NYT)


def vastaus(arvio="ei kantaa", havainnot=(), **muut):
    return dict({"arvio": arvio, "havainnot": list(havainnot)}, **muut)


def tekoaly(arvio="ei kantaa", havainnot=()):
    # Tekoäly, joka antaa saman vastauksen jokaiselle kehotteen kohteelle
    def kysy(kehote):
        nippu = json.loads(kehote.split("AINEISTO:\n", 1)[1])
        return json.dumps({"kohteet": {tunnus: vastaus(arvio, havainnot) for tunnus in nippu["kohteet"]}})
    return kysy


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

    def test_tulevaisuuteen_paivattya_kuvaa_ei_kayteta(self):
        self.assertEqual(ka.etsi_kohteet("NHL", testiennusteet(), {}, kerroinkuva(tuntia_sitten=-1), NYT), [])
        # Tuleva kuva ei myöskään peitä kelvollista
        kuvat = {"NHL_1": kerroinkuva()["NHL_1"] + kerroinkuva(tuntia_sitten=-1, kerroin=9.0)["NHL_1"]}
        self.assertEqual(ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT)[0]["kerroin"], 2.1)

    def test_varjon_kertoimen_ika_tarkistetaan(self):
        def maara(haettu):
            peli = {"kertoimet": {"1": {"pisteet_1": [2.1, 0.5]}}, "kirjattu": NYT.isoformat()}
            if haettu:
                peli["kertoimet_haettu"] = haettu.isoformat()
            return len(ka.etsi_kohteet("NHL", testiennusteet(), {"NHL_1": peli}, {}, NYT))
        for tuntia_sitten, odotettu in [(1, 1), (3, 1), (3.1, 0), (-0.1, 0)]:
            self.assertEqual(maara(NYT - timedelta(hours=tuntia_sitten)), odotettu, tuntia_sitten)
        self.assertEqual(maara(None), 0)                 # hakuaikaa ei tiedetä

    def test_varjosta_luetaan_uusin_versio(self):
        # Seurattava rivi on lukittu aiemmin, mutta analyysi tarvitsee tuoreen hinnan
        def versio(tuntia_sitten, kerroin):
            aika = (NYT - timedelta(hours=tuntia_sitten)).isoformat()
            return {"kertoimet": {"1": {"pisteet_1": [kerroin, 0.5]}}, "kirjattu": aika, "kertoimet_haettu": aika}
        for lukittu in (5, 2):
            peli = dict(versio(lukittu, 9.0), versiot=[versio(1, 2.1)])
            self.assertEqual([k["kerroin"] for k in ka.etsi_kohteet("NHL", testiennusteet(), {"NHL_1": peli}, {}, NYT)], [2.1])

    def test_kasin_syotetty_laukauskerroin_on_kohde(self):
        ennusteet = testiennusteet()
        ennusteet["ottelut"][0]["pelaajat"][0]["tn"] = {"laukaukset_3": 0.5, "pisteet_1": 0.5}

        def kohteet_(laukaus_h, piste_h):
            ajat = {t: (NYT - timedelta(hours=h)).isoformat() for t, h in [("laukaukset_3", laukaus_h), ("pisteet_1", piste_h)]}
            kuva = {"aika": NYT.isoformat(), "yhtio": "oma", "ja": True, "kambi": {}, "ajat": {"1": ajat},
                    "kertoimet": {"1": {"laukaukset_3": [2.2, None], "pisteet_1": [2.1, None]}}}
            return [(k["tyyppi"], k["kerroin"], k["yhtio"], k["kerroin_haettu"])
                    for k in ka.etsi_kohteet("NHL", ennusteet, {}, {"NHL_1": [kuva]}, NYT)]
        # Vanhentunut tai tulevaisuuteen päivätty syöttö ei kelpaa eikä vie muita mukanaan
        for piste_h in (4, -1):
            self.assertEqual(kohteet_(1, piste_h), [("laukaukset_3", 2.2, "oma", "2026-12-23T11:00:00+00:00")])
        self.assertEqual([k[0] for k in kohteet_(1, 2)], ["laukaukset_3", "pisteet_1"])
        self.assertEqual({k[0]: k[3][11:13] for k in kohteet_(1, 2)}, {"laukaukset_3": "11", "pisteet_1": "10"})
        self.assertEqual(kohteet_(4, 5), [])

    def test_uusin_oma_kerroin_valitaan_vedoittain(self):
        # Uudemmassa kuvassa on mukana vanha syöttö: se ei saa pudottaa samassa kuvassa olevaa uutta hintaa
        ennusteet = testiennusteet()
        ennusteet["ottelut"][0]["pelaajat"][0]["tn"] = {"pisteet_1": 0.5, "maalit_1": 0.3}

        def kuva(tuntia_sitten, **vedot):                    # veto = (kerroin, syötetty tuntia sitten)
            return {"aika": (NYT - timedelta(hours=tuntia_sitten)).isoformat(), "yhtio": "oma", "ja": True, "kambi": {},
                    "kertoimet": {"1": {t: [k, None] for t, (k, _) in vedot.items()}},
                    "ajat": {"1": {t: (NYT - timedelta(hours=h)).isoformat() for t, (_, h) in vedot.items()}}}
        vanha = kuva(1.9, pisteet_1=(2.6, 2), maalit_1=(3.6, 2.8))
        uusi = kuva(0.5, pisteet_1=(2.1, 0.5), maalit_1=(3.6, 2.8))
        vain_maali = kuva(0.2, maalit_1=(3.4, 0.2))          # osittainen kuva ei poista muita hintoja
        for kuvat, odotettu in [([vanha, uusi], {"pisteet_1": 2.1, "maalit_1": 3.6}),
                                ([uusi, vanha], {"pisteet_1": 2.1, "maalit_1": 3.6}),
                                ([vanha, uusi, vain_maali], {"pisteet_1": 2.1, "maalit_1": 3.4})]:
            lista = ka.etsi_kohteet("NHL", ennusteet, {}, {"NHL_1": kuvat}, NYT)
            self.assertEqual({k["tyyppi"]: k["kerroin"] for k in lista}, odotettu)

    def test_sivun_kuvasta_luetaan_hakuaika(self):
        # Kuva tallennettiin äsken, mutta kertoimet haettiin yli kolme tuntia sitten
        kuvat = kerroinkuva()
        kuvat["NHL_1"][0]["haettu"] = (NYT - timedelta(hours=4)).isoformat()
        self.assertEqual([k["yhtio"] for k in ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT)], ["Unibet"])
        kuvat["NHL_1"][0]["kambi_haettu"] = kuvat["NHL_1"][0]["haettu"]
        self.assertEqual(ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT), [])

    def test_kuvaa_ilman_hakuaikaa_ei_kayteta(self):
        # Tallennusaika ei todista, milloin kerroin haettiin
        for puuttuu, yhtiot in [(["haettu"], ["Unibet"]), (["haettu", "kambi_haettu"], [])]:
            kuvat = kerroinkuva()
            for kentta in puuttuu:
                del kuvat["NHL_1"][0][kentta]
            self.assertEqual([k["yhtio"] for k in ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT)], yhtiot)

    def test_suljettu_markkina_ei_ole_kohde(self):
        def aika(tuntia_sitten):
            return (NYT - timedelta(hours=tuntia_sitten)).isoformat()
        def yhtiot(varjo, kuvat):
            return [k["yhtio"] for k in ka.etsi_kohteet("NHL", testiennusteet(), {"NHL_1": varjo}, {"NHL_1": kuvat}, NYT)]
        auki = {"kertoimet": {"1": {"pisteet_1": [2.1, 0.5]}}, "kirjattu": aika(2), "kertoimet_haettu": aika(2)}
        suljettu = {"kertoimet": {}, "kirjattu": aika(1), "kertoimet_haettu": aika(1)}
        hakuvirhe = {"kertoimet": {}, "kirjattu": aika(1), "kertoimet_haettu": None}
        self.assertEqual(yhtiot(dict(auki, versiot=[hakuvirhe]), []), ["Unibet"])
        self.assertEqual(yhtiot(dict(auki, versiot=[suljettu]), []), [])
        # Sama kerroinkuvissa: Kambin ja kuvan oman yhtiön sulkeutuminen
        kuva = kerroinkuva(2)["NHL_1"][0]
        def myohempi(**muutos):
            return dict({"aika": aika(1), "yhtio": "Veikkaus", "ja": True, "kertoimet": {}, "kambi": {}}, **muutos)
        self.assertEqual(yhtiot({}, [kuva, myohempi()]), ["Veikkaus"])
        self.assertEqual(yhtiot({}, [kuva, myohempi(haettu=aika(1))]), ["Unibet"])
        self.assertEqual(yhtiot({}, [kuva, myohempi(haettu=aika(1), kambi_haettu=aika(1))]), [])

    def test_vahvistamaton_jatkoaika_ei_ole_kohde(self):
        # EpicBetin säännön käyttäjä vahvisti 24.12.2026, ja Coolbetin hän otti mukaan 26.12.2026
        for yhtio, ja, yhtiot in [("Veikkaus", True, ["Veikkaus"]), ("Veikkaus", None, ["Unibet"]),
                                  ("Veikkaus", False, ["Unibet"]), ("Coolbet", None, ["Unibet"]), ("Coolbet", True, ["Coolbet"]),
                                  ("EpicBet", None, ["Unibet"]), ("EpicBet", True, ["EpicBet"])]:
            kuvat = kerroinkuva()
            kuvat["NHL_1"][0].update(yhtio=yhtio, ja=ja)
            self.assertEqual([k["yhtio"] for k in ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT)],
                             yhtiot, (yhtio, ja))
        # Vanhoissa sivun kuvissa ja = True oli pelkkä oletus: yhtiön vahvistamaton sääntö kumoaa sen
        kuvat = kerroinkuva()
        kuvat["NHL_1"][0].update(yhtio="Coolbet", ja=True)
        with mock.patch.dict(pelaajakertoimet.JATKOAIKA_MUKAAN, {"Coolbet": None}):
            self.assertEqual([k["yhtio"] for k in ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, NYT)], ["Unibet"])

    def test_markkinapaino_luetaan_ennusteista(self):
        def tn(malli):
            ennusteet = dict(testiennusteet(), **malli)
            ennusteet["ottelut"][0]["pelaajat"][0]["tn"] = {"pisteet_1": 0.6}
            return ka.etsi_kohteet("NHL", ennusteet, {}, kerroinkuva(), NYT)[0]["tn"]
        self.assertAlmostEqual(tn({"malli": {"markkina_paino": 0}}), 0.6)            # pelkkä malli
        self.assertAlmostEqual(tn({"malli": {"markkina_paino": 1}}), 0.5)            # pelkkä markkina
        self.assertEqual(tn({}), tn({"malli": {"markkina_paino": ka.MARKKINA_PAINO}}))

    def test_kertoimen_hakuaika_tallentuu(self):
        self.assertEqual(kohteet()[0]["kerroin_haettu"], "2026-12-23T11:00:00+00:00")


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

    def test_poissaolouutinen_vanhenee_kun_pelaaja_on_pelannut(self):
        # Oletettu kokoonpano on joukkueen edellisestä pelistä, joten pelaaja pelasi silloin
        def uutiset(pohja, otsikko="Matti Meikäläinen ruled out", julkaistu="2026-12-20T18:00:00+00:00"):
            ennusteet = testiennusteet()
            if pohja:
                ennusteet["ottelut"][0]["oletettu_pohja"] = pohja
            kohde = ka.etsi_kohteet("NHL", ennusteet, {}, kerroinkuva(), NYT)[0]
            uutinen = {"otsikko": otsikko, "osoite": "https://esimerkki.test/9", "julkaistu": julkaistu}
            paluu = {"otsikko": "Matti Meikäläinen returns", "osoite": "https://esimerkki.test/8",
                     "julkaistu": "2026-12-22T18:00:00+00:00"}
            return [(u["vanhentunut"], u["ristiriita"]) for u in ka.kohteen_uutiset(kohde, [uutinen, paluu], NYT)
                    if u["osoite"].endswith("9")][0]
        self.assertEqual(uutiset(["2026-12-21", "2026-12-10"]), (True, False))
        self.assertEqual(uutiset(["2026-12-21T16:30:00Z", "2026-12-10T16:30:00Z"]), (True, False))   # Liigan muoto
        self.assertEqual(uutiset(["2026-12-20", "2026-12-22"]), (False, True))       # sama päivä: järjestystä ei tiedetä
        self.assertEqual(uutiset(None), (False, True))
        self.assertEqual(uutiset(["2026-12-21", None], julkaistu=None), (False, False))
        self.assertEqual(uutiset(["2026-12-21", None], otsikko="Matti Meikäläinen scores twice"), (False, False))

    def test_paivaamaton_uutinen_ei_tee_ristiriitaa(self):
        uutiset = ka.lue_syote(RSS, LAHDE, NYT)
        uutiset[0]["julkaistu"] = None
        tulos = ka.kohteen_uutiset(kohteet()[0], uutiset, NYT)
        self.assertEqual([u["aihe"] for u in tulos[:2]], ["poissa", "palaa"])
        self.assertFalse(any(u["ristiriita"] for u in tulos))

    def test_tulevaisuuteen_paivatty_uutinen_suljetaan_pois(self):
        def loytyy(julkaistu):
            uutinen = {"otsikko": "Matti Meikäläinen ruled out", "osoite": "https://esimerkki.test/9",
                       "julkaistu": julkaistu and julkaistu.isoformat()}
            return len(ka.kohteen_uutiset(kohteet()[0], [uutinen], NYT))
        for julkaistu, maara in [(NYT + timedelta(minutes=1), 0), (NYT + timedelta(days=30), 0), (NYT, 1), (None, 1)]:
            self.assertEqual(loytyy(julkaistu), maara, julkaistu)
        # Väärin päivätty uutinen ei myöskään peitä samaa oikein päivättyä
        uutiset = ka.lue_syote(RSS, LAHDE, NYT)
        kopio = dict(uutiset[0], julkaistu=(NYT + timedelta(days=1)).isoformat())
        self.assertEqual(ka.kohteen_uutiset(kohteet()[0], [kopio] + uutiset, NYT),
                         ka.kohteen_uutiset(kohteet()[0], uutiset, NYT))

    def test_kielteinen_tai_epaselva_otsikko_on_avoin(self):
        def suunta(otsikko):
            return ka.uutishavainto({"otsikko": otsikko, "julkaistu": NYT.isoformat(), "lahde": "Testilehti",
                                     "koskee": "pelaaja", "vanhentunut": False, "ristiriita": False})["suunta"]
        for otsikko, odotettu in [
                ("Matti Meikäläinen palaa kokoonpanoon", "puolesta"), ("Matti Meikäläinen returns to lineup", "puolesta"),
                ("Matti Meikäläinen on sivussa", "riski"), ("Matti Meikäläinen ruled out", "riski"),
                ("Pelaaja ei palaa kokoonpanoon", "avoin"), ("Meikäläinen ja Virtanen eivät ole pelikunnossa", "avoin"),
                ("Meikäläisen paluu viivästyy", "avoin"), ("Meikäläisen paluu epävarma", "avoin"),
                ("Palaako Meikäläinen? Paluu lähellä", "avoin"), ("Meikäläinen ei ole loukkaantunut", "avoin"),
                ("Matti Meikäläinen not cleared to play", "avoin"), ("Matti Meikäläinen won't be activated", "avoin"),
                ("Matti Meikäläinen isn’t recovered", "avoin"), ("Matti Meikäläinen has yet to be cleared", "avoin"),
                ("Matti Meikäläinen could be activated", "avoin"), ("Matti Meikäläinen is not injured", "avoin")]:
            self.assertEqual(suunta(otsikko), odotettu, otsikko)

    def hae(self, palat, tila=200):
        # -> (tulos, montako palaa ehdittiin lukea, haun parametrit)
        luettu = []

        def lue_palat(_):
            for pala in palat:
                luettu.append(pala)
                yield pala
        haku = mock.MagicMock(status_code=tila)
        haku.__enter__.return_value = haku
        haku.iter_content.side_effect = lue_palat
        with mock.patch.object(ka.requests, "get", return_value=haku) as get, mock.patch.object(ka.time, "sleep"), \
                mock.patch.object(ka, "SYOTE_MAX", 10):
            tulos = ka.hae_syote("https://esimerkki.test/rss")
        haku.__exit__.assert_called_once()               # yhteys suljetaan aina
        return tulos, len(luettu), get.call_args[1]

    def test_syotteen_lataus_keskeytyy_kokorajaan(self):
        tulos, luettu, asetukset = self.hae([b"x" * 6] * 100)
        self.assertEqual((tulos, luettu), (None, 2))
        self.assertTrue(asetukset["stream"])
        self.assertEqual(self.hae([b"x" * 6, b"y" * 4])[0], b"xxxxxxyyyy")      # täsmälleen rajalla
        self.assertEqual(self.hae([b"x"], tila=404)[:2], (None, 0))

    def test_syotteen_lukuvirhe_ei_kaada(self):
        haku = mock.MagicMock(status_code=200)
        haku.__enter__.return_value = haku
        haku.__exit__.return_value = False
        haku.iter_content.side_effect = ka.requests.exceptions.ChunkedEncodingError("katkesi")
        with mock.patch.object(ka.requests, "get", return_value=haku), mock.patch.object(ka.time, "sleep"):
            self.assertIsNone(ka.hae_syote("https://esimerkki.test/rss"))

    def test_valimuisti(self):
        valimuisti = {}
        with mock.patch.object(ka, "UUTISLAHTEET", [LAHDE]), \
                mock.patch.object(ka, "hae_syote", side_effect=[RSS, None]) as haku:
            uutiset, virheet = ka.hae_uutiset("NHL", valimuisti, NYT)
            self.assertEqual((len(uutiset), virheet), (5, []))
            self.assertEqual(ka.hae_uutiset("NHL", valimuisti, NYT + timedelta(minutes=59)), (uutiset, []))
            self.assertEqual(haku.call_count, 1)
            # Haku epäonnistuu: vanhat uutiset ja niiden tarkistusaika säilyvät, ja virhe kerrotaan
            uutiset, virheet = ka.hae_uutiset("NHL", valimuisti, NYT + timedelta(minutes=60))
            self.assertEqual(haku.call_count, 2)
            self.assertEqual(uutiset[0]["tarkistettu"], NYT.isoformat())
            self.assertEqual(virheet, [{"lahde": "Testilehti", "viimeksi": NYT.isoformat()}])
            self.assertEqual(ka.hae_uutiset("Liiga", valimuisti, NYT), (None, []))          # ei lähteitä

    def test_vanha_valimuisti_ei_kelpaa_rajattomasti(self):
        # Myös tyhjä vanha lista: "ei uutisia" ei saa näyttää tuoreelta tarkistukselta
        raja = timedelta(hours=ka.UUTISIKA_MAX_H)
        for ika, odotettu in [(raja, []), (raja + timedelta(minutes=1), None), (-timedelta(hours=1), None)]:
            haettu = (NYT - ika).isoformat()
            valimuisti = {LAHDE["osoite"]: {"haettu": haettu, "uutiset": []}}
            with mock.patch.object(ka, "UUTISLAHTEET", [LAHDE]), mock.patch.object(ka, "hae_syote", return_value=None):
                self.assertEqual(ka.hae_uutiset("NHL", valimuisti, NYT),
                                 (odotettu, [{"lahde": "Testilehti", "viimeksi": haettu}]), ika)
        with mock.patch.object(ka, "UUTISLAHTEET", [LAHDE]), mock.patch.object(ka, "hae_syote", return_value=None):
            self.assertEqual(ka.hae_uutiset("NHL", {}, NYT), (None, [{"lahde": "Testilehti", "viimeksi": None}]))

    def test_tarkistuksen_virhe_tallentuu_analyysiin(self):
        virheet = {"NHL": [{"lahde": "Testilehti", "viimeksi": None}]}
        kohde = ka.analysoi(kohteet(), {"NHL": []}, {}, NYT, virheet)["NHL_1"]["kohteet"]["1|pisteet_1"]
        self.assertEqual(kohde["uutisvirheet"], virheet["NHL"])
        havainto = json.loads(ka.tee_aineisto(kohde, []))["havainnot"]["uutiset_osin_tarkistamatta"]
        self.assertEqual(havainto["suunta"], "avoin")
        self.assertIn("Testilehti", havainto["teksti"])


class TekoalyTesti(unittest.TestCase):
    def arvioi(self, tekoalyt, vanhat=None, kutsuja=5):
        uutiset = ka.kohteen_uutiset(kohteet()[0], ka.lue_syote(RSS, LAHDE, NYT), NYT)
        with mock.patch.object(ka, "TEKOALYT", tekoalyt):
            arviot, tehty = ka.arvioi({"1|a": ka.tee_aineisto(kohteet()[0], uutiset)}, {"1|a": vanhat or {}}, kutsuja, NYT)
        return arviot["1|a"], tehty

    def test_keksitty_tieto_hylataan(self):
        aineisto = ka.tee_aineisto(kohteet()[0], [])
        hinta = "hinta_yli_markkinan"
        self.assertIsNotNone(ka.lue_vastaus(vastaus("tukee", [hinta]), aineisto))
        for teksti in (None, "ei json", [], vastaus("varma", [hinta]), vastaus(todennakoisyys=0.7),
                       vastaus("tukee", [hinta], perustelu="Pelasi 23 peliä putkeen."),    # oma teksti
                       vastaus("tukee", ["https://keksitty.test"]), vastaus("tukee", [hinta, hinta]),
                       vastaus("tukee", [["lista"]]), vastaus("tukee", [2.1]), vastaus("tukee", [hinta] * 6),
                       {"arvio": "tukee", "havainnot": hinta}, {"arvio": "ei kantaa"},
                       vastaus("varoittaa", ["markkina_puuttuu"])):                     # ei pidä paikkaansa
            self.assertIsNone(ka.lue_vastaus(teksti, aineisto), teksti)

    def test_havainnot_todetaan_aineistosta(self):
        def tunnukset(**muutokset):
            return set(json.loads(ka.tee_aineisto(dict(kohteet()[0], **muutokset), []))["havainnot"])
        self.assertEqual(tunnukset(), {"hinta_yli_markkinan"})             # malli = markkina = 50 %
        self.assertEqual(tunnukset(kerroin=2.0), set())
        self.assertEqual(tunnukset(kerroin=1.9, malli_tn=0.6), {"hinta_alle_markkinan", "malli_yli_markkinan"})
        self.assertEqual(tunnukset(malli_tn=0.4), {"hinta_yli_markkinan", "malli_alle_markkinan"})
        self.assertEqual(tunnukset(markkina_tn=None, poissaolo={"tila": "Out"}), {"markkina_puuttuu", "poissaololista"})

    def test_perustelun_luvut_ja_teksti_tulevat_ohjelmasta(self):
        uutiset = ka.kohteen_uutiset(kohteet()[0], ka.lue_syote(RSS, LAHDE, NYT), NYT)
        osoite = "https://esimerkki.test/1"
        tulos = ka.lue_vastaus(vastaus("varoittaa", ["hinta_yli_markkinan", osoite]), ka.tee_aineisto(kohteet()[0], uutiset))
        self.assertIn("kannattavuusraja 47,6 %, markkinan arvio 50,0 %", tulos["perustelu"])
        self.assertIn('"Matti Meikäläinen ruled out for Leafs" (Testilehti, 2026-12-23, ristiriitainen)', tulos["perustelu"])
        self.assertEqual(tulos["lahteet"], [osoite])
        self.assertTrue(ka.lue_vastaus(vastaus(), ka.tee_aineisto(kohteet()[0], uutiset))["perustelu"])

    def test_arvion_suunta_vaatii_samansuuntaisen_havainnon(self):
        def uutinen(numero, otsikko, koskee="pelaaja", vanhentunut=False, julkaistu=NYT.isoformat()):
            return {"otsikko": otsikko, "osoite": "https://esimerkki.test/" + str(numero), "julkaistu": julkaistu,
                    "lahde": "Testilehti", "luotettavuus": "testi", "koskee": koskee, "vanhentunut": vanhentunut,
                    "ristiriita": False}
        uutiset = [uutinen(1, "Matti Meikäläinen ruled out"), uutinen(2, "Matti Meikäläinen returns"),
                   uutinen(3, "Bruins goalie injured", "vastustaja"), uutinen(4, "Matti Meikäläinen injured", vanhentunut=True),
                   uutinen(5, "Matti Meikäläinen returns to injured list"),
                   uutinen(6, "Matti Meikäläinen out with flu", julkaistu=None),
                   uutinen(7, "Matti Meikäläinen cleared to play", julkaistu=None)]
        aineisto = ka.tee_aineisto(kohteet()[0], uutiset)
        # Suunnaltaan avoin (3, 5), vanha (4) tai päiväämätön (6, 7) havainto ei yksin riitä kumpaankaan kantaan
        for numero, tukee, varoittaa in [(1, False, True), (2, True, False), (3, False, False), (4, False, False),
                                         (5, False, False), (6, False, False), (7, False, False)]:
            for arvio, kelpaa in [("tukee", tukee), ("varoittaa", varoittaa), ("ei kantaa", True)]:
                tulos = ka.lue_vastaus(vastaus(arvio, ["https://esimerkki.test/" + str(numero)]), aineisto)
                self.assertEqual(tulos is not None, kelpaa, (numero, arvio))
        for arvio in ("tukee", "varoittaa"):
            self.assertIsNone(ka.lue_vastaus(vastaus(arvio), aineisto))         # kanta ilman havaintoa

    def test_poissaolohavainto_vaatii_listan(self):
        kohde = dict(kohteet()[0], poissaolo={"tila": "Out"})
        teksti = vastaus("varoittaa", ["poissaololista"])
        self.assertIsNotNone(ka.lue_vastaus(teksti, ka.tee_aineisto(kohde, None)))
        self.assertIsNone(ka.lue_vastaus(teksti, ka.tee_aineisto(kohteet()[0], None)))
        # Pelaaja on pelannut merkinnän jälkeen: merkintä ei yksin riitä varoitukseen
        kohde["poissaolo"]["ristiriita"] = True
        self.assertIsNone(ka.lue_vastaus(teksti, ka.tee_aineisto(kohde, None)))

    def test_usea_tekoaly_ja_virheen_eristys(self):
        kaatuva = mock.Mock(side_effect=RuntimeError("salainen avain"))
        arviot, tehty = self.arvioi({
            "a": tekoaly("varoittaa", ["https://esimerkki.test/1"]),
            "b": tekoaly("tukee", ["hinta_yli_markkinan"]), "c": kaatuva})
        self.assertEqual({n: a["arvio"] for n, a in arviot.items()}, {"a": "varoittaa", "b": "tukee"})
        self.assertEqual(tehty, 3)

    def test_samaa_aineistoa_ei_kysyta_uudelleen(self):
        kysy = mock.Mock(side_effect=tekoaly())
        arviot, _ = self.arvioi({"a": kysy})
        toinen, tehty = self.arvioi({"a": kysy}, arviot)
        self.assertEqual((toinen, tehty, kysy.call_count), (arviot, 0, 1))
        self.assertEqual(self.arvioi({"a": kysy}, kutsuja=0), ({}, 0))

    def test_analyysi_ei_muuta_ennustetta(self):
        lista = kohteet()
        ennen = copy.deepcopy(lista)
        with mock.patch.object(ka, "TEKOALYT", {"a": tekoaly()}):
            uudet = ka.analysoi(lista, {"NHL": None}, {}, NYT)
        kohde = uudet["NHL_1"]["kohteet"]["1|pisteet_1"]
        self.assertEqual(lista, ennen)
        self.assertEqual({k: kohde[k] for k in ennen[0]}, ennen[0])
        self.assertIsNone(kohde["uutiset"])              # ei tarkistettu, eri asia kuin []

    def test_ottelun_kohteet_kysytaan_yhdella_kutsulla(self):
        def kohde(avain, pelaaja_id, value):
            return dict(kohteet()[0], avain=avain, pelaaja_id=pelaaja_id, pelaaja="Pelaaja " + str(pelaaja_id), value=value)
        lista = [kohde("A", 1, -0.04), kohde("B", 2, 0.02), kohde("A", 3, 0.10), kohde("C", 4, -0.01)]
        kehotteet = []

        def kysy(kehote):
            kehotteet.append(json.loads(kehote.split("AINEISTO:\n", 1)[1]))
            return tekoaly("tukee", ["hinta_yli_markkinan"])(kehote)
        with mock.patch.object(ka, "TEKOALYT", {"a": kysy}), mock.patch.object(ka, "MAX_KUTSUT", 2):
            uudet = ka.analysoi(lista, {"NHL": []}, {}, NYT)
            # Kiintiö riittää kahteen otteluun: ne, joissa on paras value
            self.assertEqual([list(k["kohteet"]) for k in kehotteet], [["1|pisteet_1", "3|pisteet_1"], ["2|pisteet_1"]])
            self.assertEqual({a: [bool(k["tekoaly"]) for k in p["kohteet"].values()] for a, p in uudet.items()},
                             {"A": [True, True], "B": [True], "C": [False]})
            # Yhteinen havainto kirjoitetaan kerran, mutta se kelpaa jokaisen kohteen näytöksi
            self.assertEqual(set(kehotteet[0]["yhteiset_havainnot"]), {"hinta_yli_markkinan"})
            self.assertEqual(kehotteet[0]["kohteet"]["1|pisteet_1"]["havainnot"], {})
            self.assertEqual(kehotteet[0]["kohteet"]["3|pisteet_1"]["pelaaja"], "Pelaaja 3")
            # Vain muuttunut kohde kysytään uudelleen
            analyysit = {}
            ka.lisaa_analyysit(analyysit, uudet, NYT)
            lista[0] = dict(lista[0], kerroin=2.2)
            kehotteet.clear()
            ka.analysoi(lista[:3], {"NHL": []}, analyysit, NYT)
            self.assertEqual([list(k["kohteet"]) for k in kehotteet], [["1|pisteet_1"]])
        with mock.patch.object(ka, "TEKOALYT", {"a": kysy}), mock.patch.object(ka, "NIPPU_MAX", 1):
            kehotteet.clear()
            ka.analysoi(lista, {"NHL": []}, {}, NYT)
            self.assertEqual([list(k["kohteet"]) for k in kehotteet],
                             [["3|pisteet_1"], ["2|pisteet_1"], ["4|pisteet_1"], ["1|pisteet_1"]])

    def test_virhe_hylkaa_vain_yhden_kohteen(self):
        aineistot = {t: ka.tee_aineisto(kohteet()[0], []) for t in ("1", "2", "3")}
        hyva = vastaus("tukee", ["hinta_yli_markkinan"])

        def tulos(teksti):
            with mock.patch.object(ka, "TEKOALYT", {"a": lambda kehote: teksti}):
                return [t for t, a in ka.arvioi(aineistot, {}, 5, NYT)[0].items() if a]
        osin = json.dumps({"kohteet": {"1": hyva, "2": vastaus("tukee", ["keksitty"]), "99": hyva}})
        self.assertEqual(tulos(osin), ["1"])
        self.assertEqual(tulos("```json\n" + osin + "\n```"), ["1"])
        for teksti in (None, "", "[]", "Tässä arvio: " + osin, json.dumps({"kohteet": [hyva]}),
                       json.dumps({"kohteet": {"1": hyva}, "tn": 0.9}), json.dumps(hyva)):
            self.assertEqual(tulos(teksti), [], teksti)


class TiivistelmaTesti(unittest.TestCase):
    TAUSTA = {"kokoonpano": False, "kausi": {"ottelut": 30, "pisteet": 15}, "viime": {"ottelut": 15, "pisteet": 12},
              "luottamus": {"peliaika_muuttunut": True, "sama_ketju_3": False}, "eilen": [False, True]}

    def tiivista(self, uutiset=(), **muutokset):
        uutiset = None if uutiset is None else list(uutiset)
        return ka.tiivistelma(ka.tee_aineisto(dict(kohteet()[0], **muutokset), uutiset))

    def test_faktat_tulkinnat_ja_epavarmuudet_erikseen(self):
        t = self.tiivista(None, malli_tn=0.6, tausta=self.TAUSTA)
        self.assertIn("Pisteitä peliä kohti: viimeiset 15 peliä 0,80, koko kausi 0,50 (jo mallissa).", t["faktat"])
        self.assertIn("Vastustaja pelasi myös edellisenä päivänä (jo mallissa).", t["faktat"])
        self.assertEqual(t["tulkinnat"], ["Malli on 10,0 %-yks. markkinaa korkeammalla. Mahdollisia syitä: peliaika on "
                                          "muuttunut, ketju on vaihtunut, kokoonpano on vasta oletettu."])
        self.assertCountEqual(t["epavarmuudet"], ["Uutisia ei ole tarkistettu.",
                                                  "Kokoonpano on oletettu edellisestä pelistä."])

    def test_ero_ilman_syyta_sanotaan_suoraan(self):
        self.assertEqual(self.tiivista(malli_tn=0.6)["tulkinnat"],
                         ["Malli on 10,0 %-yks. markkinaa korkeammalla. Aineistosta ei löydy syytä: markkina voi "
                          "tietää jotain, mitä malli ei tiedä."])
        self.assertIn("matalammalla", self.tiivista(malli_tn=0.4)["tulkinnat"][0])
        self.assertEqual(self.tiivista(malli_tn=0.52)["tulkinnat"], ["Malli ja markkina ovat lähes samaa mieltä."])
        puuttuu = self.tiivista(markkina_tn=None)
        self.assertEqual(puuttuu["tulkinnat"], [])
        self.assertIn("Markkinan arvio puuttuu: value perustuu vain malliin.", puuttuu["epavarmuudet"])

    def test_uutisen_suunta_on_tulkinta(self):
        def uutinen(otsikko, **muut):
            return dict({"otsikko": otsikko, "osoite": "https://esimerkki.test/" + otsikko[-3:], "julkaistu": NYT.isoformat(),
                         "lahde": "Testilehti", "luotettavuus": "testi", "koskee": "pelaaja", "vanhentunut": False,
                         "ristiriita": False}, **muut)
        poissa = self.tiivista([uutinen("Matti Meikäläinen ruled out")], malli_tn=0.6)
        self.assertTrue(any('"Matti Meikäläinen ruled out"' in f for f in poissa["faktat"]))
        self.assertIn("pelaaja voi olla poissa", poissa["tulkinnat"][0])
        self.assertIn("poissa tai loukkaantunut", poissa["tulkinnat"][1])
        # Ristiriitaisista uutisista ei tehdä tulkintaa kumpaankaan suuntaan
        risti = self.tiivista([uutinen("Matti Meikäläinen ruled out", ristiriita=True),
                               uutinen("Matti Meikäläinen returns", ristiriita=True)])
        self.assertEqual(len(risti["tulkinnat"]), 1)
        self.assertIn("Pelaajasta on ristiriitaisia uutisia.", risti["epavarmuudet"])
        # Vanha tai muuta kuin pelaajaa koskeva uutinen ei kuulu tiivistelmään, ja tyhjä haku ei todista pelaamista
        for muu in (uutinen("Matti Meikäläinen ruled out", vanhentunut=True), uutinen("Bruins goalie out", koskee="vastustaja")):
            t = self.tiivista([muu])
            self.assertEqual((len(t["tulkinnat"]), [f for f in t["faktat"] if "Uutinen" in f]), (1, []))
        self.assertIn("ei todista", self.tiivista()["epavarmuudet"][0])

    def test_tiivistelma_tehdaan_ilman_tekoalya(self):
        kohde = ka.analysoi(kohteet(), {"NHL": []}, {}, NYT)["NHL_1"]["kohteet"]["1|pisteet_1"]
        self.assertEqual(set(kohde["tiivistelma"]), {"faktat", "tulkinnat", "epavarmuudet"})
        self.assertEqual(kohde["tekoaly"], {})


class SeurantaTesti(unittest.TestCase):
    def test_analyysi_lukittuu_pelin_alkaessa(self):
        uudet = ka.analysoi(kohteet(), {}, {}, NYT)
        analyysit = {}
        ka.lisaa_analyysit(analyysit, uudet, ALKANUT)
        self.assertEqual(analyysit, {})
        ka.lisaa_analyysit(analyysit, uudet, NYT)
        ennen = copy.deepcopy(analyysit)
        uudet["NHL_1"]["ottelu"] = "muutettu"
        uudet["NHL_1"]["kohteet"]["1|pisteet_1"]["kerroin"] = 9.0
        ka.lisaa_analyysit(analyysit, uudet, ALKANUT)
        self.assertEqual(analyysit, ennen)

    def test_analyysiversiot_sailyvat(self):
        def aja(analyysit, kerroin, tunti):
            # Kerroinkuva on tunnin vanha, joten kertoimen hakuaika muuttuu joka ajolla
            nyt = NYT + timedelta(hours=tunti)
            kuvat = {"NHL_1": [dict(kerroinkuva(1 - tunti, kerroin)["NHL_1"][0], kambi={"1": {"pisteet_1": [1.8, 0.5]}},
                                    kambi_haettu=(nyt - timedelta(hours=1)).isoformat())]}
            lista = ka.etsi_kohteet("NHL", testiennusteet(), {}, kuvat, nyt)
            ka.lisaa_analyysit(analyysit, ka.analysoi(lista, {}, analyysit, nyt), nyt)
            return len(lista)
        analyysit = {}
        self.assertEqual(aja(analyysit, 2.1, 0), 1)
        eka = copy.deepcopy(analyysit["NHL_1"]["kohteet"]["1|pisteet_1"][0])
        self.assertEqual(eka["kirjattu"], NYT.isoformat())
        aja(analyysit, 2.1, 1)                           # vain aikaleimat muuttuivat: ei uutta versiota
        self.assertEqual(analyysit["NHL_1"]["kohteet"]["1|pisteet_1"], [eka])
        aja(analyysit, 2.2, 2)
        versiot = analyysit["NHL_1"]["kohteet"]["1|pisteet_1"]
        self.assertEqual([v["kerroin"] for v in versiot], [2.1, 2.2])
        self.assertEqual(versiot[0], eka)
        # Value laskee alle −5 %:n: kohde ei katoa historiasta
        ennen = copy.deepcopy(analyysit)
        self.assertEqual(aja(analyysit, 1.85, 3), 0)
        self.assertEqual(analyysit, ennen)

    def test_uusi_kohde_ei_poista_ottelun_vanhoja(self):
        analyysit = {}
        ka.lisaa_analyysit(analyysit, ka.analysoi(kohteet(), {}, {}, NYT), NYT)
        toinen = [dict(kohteet()[0], pelaaja_id=2)]
        ka.lisaa_analyysit(analyysit, ka.analysoi(toinen, {}, analyysit, NYT), NYT)
        self.assertEqual(set(analyysit["NHL_1"]["kohteet"]), {"1|pisteet_1", "2|pisteet_1"})

    def test_seurattava_versio_on_ensimmainen(self):
        analyysit = {}
        for kerroin in (2.1, 3.0):
            lista = [dict(kohteet()[0], kerroin=kerroin)]
            ka.lisaa_analyysit(analyysit, ka.analysoi(lista, {}, analyysit, NYT), NYT)
        varjot = {"NHL": {"NHL_1": {"tulokset": [[1, 1, 0, 3]]}}}
        with mock.patch.object(ka, "SEURATTAVA", -1):    # myöhempi säännön muutos ei koske vanhaa ottelua
            ryhma = ka.vertaa_tekoalya(analyysit, varjot)[("NHL", "kaikki", "")]
        self.assertEqual(ryhma["n"], 1)
        self.assertAlmostEqual(ryhma["voitto"], 1.1)

    def test_tekoalyn_vaikutus_mitataan(self):
        def kohde(pelaaja_id, arvio):
            return [{"pelaaja_id": pelaaja_id, "tyyppi": "pisteet_1", "tn": 0.5, "kerroin": 2.1,
                     "tekoaly": {"a": {"arvio": arvio}} if arvio else {}}]
        analyysit = {"NHL_1": {"sarja": "NHL", "seurattava": 0, "kohteet": {
            "1": kohde(1, "tukee"), "2": kohde(2, "varoittaa"), "3": kohde(3, None), "9": kohde(9, "tukee")}},
            "NHL_2": {"sarja": "NHL", "seurattava": 0, "kohteet": {"1": kohde(1, "tukee")}}}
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

    def test_valmis_lahde_vain_valitsimella(self):
        with mock.patch.object(ka, "UUTISLAHTEET", []), mock.patch.object(ka, "TEKOALYT", {}):
            self.assertFalse(ka.ota_kayttoon(["--yle", "--tuntematon"]))
            self.assertEqual((ka.UUTISLAHTEET, ka.TEKOALYT), ([], {}))         # väärä valitsin ei avaa mitään
            self.assertTrue(ka.ota_kayttoon(["--yle", "--claude", "--yle"]))
            self.assertEqual([u["nimi"] for u in ka.UUTISLAHTEET], ["Yle Urheilu"])
            self.assertEqual(list(ka.TEKOALYT), ["Claude"])

    def test_claude_saa_vain_kehotteen(self):
        ajo = mock.Mock(return_value=mock.Mock(returncode=0, stdout="{}"))
        ymparisto = {"CLAUDE_BIN": "claude", "PATH": "x", "ODDS_API_KEY": "salainen", "GITHUB_TOKEN": "salainen"}
        with mock.patch.object(ka.subprocess, "run", ajo), mock.patch.dict(ka.os.environ, ymparisto, clear=True):
            self.assertEqual(ka.kysy_claude("kehote"), "{}")
        komento, asetukset = ajo.call_args.args[0], ajo.call_args.kwargs
        self.assertEqual(komento[komento.index("--tools") + 1], "")
        for valitsin in ("--restricted", "--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(valitsin, komento)
        self.assertNotIn("kehote", komento)                  # kehote vain syötteenä, ei prosessilistalla
        self.assertEqual((asetukset["input"], set(asetukset["env"])), ("kehote", {"CLAUDE_BIN", "PATH"}))
        self.assertNotEqual(asetukset["cwd"], ka.os.getcwd())
        ajo.return_value.returncode = 1
        with mock.patch.object(ka.subprocess, "run", ajo), mock.patch.dict(ka.os.environ, ymparisto, clear=True):
            self.assertRaises(RuntimeError, ka.kysy_claude, "kehote")


if __name__ == "__main__":
    unittest.main()
