import json
import os
import re
import shutil
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import ai_arviot as ai

# Tekoälyn arviot (ai_arviot.py, ai_kohteet.cjs) ja niiden näyttäminen. Ei verkkoa eikä tekoälykutsuja.

KANSIO = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
NYT = datetime(2026, 12, 25, 3, 0, tzinfo=timezone.utc)
LINKKI = "https://hifk.fi/uutinen/"


def vastaus(**muutos):
    return dict({"numero": 1, "arvio": "varoittaa", "varmuus": "keskitaso", "miksi": ["Pelaaja on tehnyt 1 maalin 30 pelissä."],
                 "malli": "Malli ei tiedä ketjua.", "uutiset": [{"otsikko": "Uutinen", "osoite": LINKKI, "pvm": "2026-12-24"}]}, **muutos)


def pelaaja(tunnus="a|1|maalit_1", **muutos):
    return dict({"tunnus": tunnus, "sarja": "Liiga", "alkaa": "2026-12-26T15:00:00Z", "koti": "HIFK", "vieras": "KalPa", "nimi": "Matti",
                 "joukkue": "HIFK", "veto": "Maali 1+", "kerroin": 4.0, "yhtio": "Veikkaus", "tn": 0.3, "malli": 0.3, "markkina": None,
                 "value": 20.0, "kokoonpano": False, "ketju": 1, "kausi": {"ottelut": 30, "maalit": 1, "syotot": 2}, "viime": None,
                 "tausta": None, "odotetut_maalit": [2.5, 3.0], "vahdit": [None, {"nimi": "Vahti", "tila": "oletettu", "torjunta": None}],
                 "plussat": [], "riskit": []}, **muutos)


TN = {"Maali 1+": 0.2, "Piste 1+": 0.55}
KAUSI = {"ottelut": 30, "maalit": 12, "syotot": 9}


def peli(avain="a", **muutos):
    return dict({"avain": avain, "sarja": "Liiga", "alkaa": "2026-12-26T15:00:00Z", "koti": "HIFK", "vieras": "KalPa", "kokoonpano": False,
                 "vahdit": [None, {"nimi": "Vahti", "tila": "oletettu"}],
                 "pelaajat": [{"id": "1", "nimi": "Matti Mäki", "joukkue": "HIFK", "tutki": True, "tn": TN, "kausi": KAUSI},
                              {"id": "2", "nimi": "Jiří Novák", "joukkue": "KalPa", "tutki": False, "tn": TN}],
                 "vedot": [pelaaja(f"{avain}|1|maalit_1")]}, **muutos)


def loyto(**muutos):
    return dict({"nimi": "Matti Mäki", "suunta": "huono", "uutinen": "Mäki on poissa.", "selitys": ["Mäki teki 12 maalia."], "otsikko": "Uutinen",
                 "osoite": LINKKI, "pvm": "2026-12-24"}, **muutos)


class PeliTesti(unittest.TestCase):
    LAHTEET = LINKKI + " Matti Mäki out, Jiri Novak returns"

    def lue(self, pelaajat=(), uutiset=(), lahteet=LAHTEET):
        return ai.lue_joukkue({"pelaajat": list(pelaajat), "uutiset": list(uutiset)}, peli(), "12 maalia", lahteet, NYT)

    def test_loyto_pelaajasta(self):
        p = self.lue([loyto(), loyto(nimi="Jiri Novak", suunta="hyvä", uutinen="Novák palaa 26.12.")])[1]
        self.assertEqual({i: (x["nimi"], x["arvio"]) for i, x in p.items()}, {"1": ("Matti Mäki", "varoittaa"), "2": ("Jiří Novák", "tukee")})
        self.assertEqual((p["1"]["teksti"], p["1"]["selitys"]), ("Mäki on poissa.", ["Mäki teki 12 maalia."]))
        self.assertFalse({"tn", "value", "kerroin"} & set(p["1"]))

    def test_vain_todennettu_loyto_kelpaa(self):
        # Hylätyn uutisen mukana lähtee myös selitys: se voi nojata samaan tietoon
        for huono in (loyto(nimi="Joku Muu"), loyto(osoite="https://keksitty.fi/"), loyto(pvm="2026-10-01"), loyto(uutinen="Mäki laukoo 47 kertaa."),
                      loyto(suunta="varma")):
            self.assertEqual(self.lue([huono])[1], {}, huono)
        self.assertEqual(self.lue([loyto()], lahteet=LINKKI + " Mäkinen out")[1], {})       # sukunimeä ei ole lähteissä
        uutinen = dict(teksti="Mäki on poissa.", otsikko="Uutinen", osoite=LINKKI, pvm="2026-12-24")
        self.assertEqual(len(self.lue(uutiset=[uutinen, dict(uutinen, osoite="https://keksitty.fi/")])[0]), 1)

    def test_selitys_ilman_uutista(self):
        # Pelkkä selitys kelpaa ilman lähdettä, mutta silloin suunta on neutraali eikä poissaoloa saa väittää
        tyhja = dict(uutinen="", osoite="", otsikko="", pvm="")
        p = self.lue([loyto(**tyhja, selitys=["Mäki on loukkaantunut.", "Mäki teki 12 maalia.", "Mäki teki 47 maalia."])])[1]["1"]
        self.assertEqual((p["arvio"], p["selitys"], "teksti" in p), ("ei kantaa", ["Mäki teki 12 maalia."], False))
        self.assertEqual(self.lue([loyto(**tyhja, selitys=["Mäki palaa kokoonpanoon."])])[1], {})

    def kysy(self, kaytto=0.1, pelaajat=None, paikka=()):
        # paikka = vastaus kutsuun, jolla haetaan puuttuvat selitykset ilman verkkoa
        self.kutsut, self.paikat = [], []

        def vastaa(kehote, kaava, tyokalut="WebSearch,WebFetch"):
            if not tyokalut:
                self.paikat.append(kehote)
                return {"pelaajat": list(paikka)}, "", {}
            self.kutsut.append(kehote)
            return ({"uutiset": [dict(loyto(), teksti="Mäki on poissa.")], "pelaajat": [loyto()] if pelaajat is None else pelaajat, "arviot": [vastaus()]},
                    self.LAHTEET, {"five_hour": kaytto, "seven_day": 0.1})
        return vastaa

    def test_jokainen_peli_tutkitaan_ja_tuoretta_ei_uudelleen(self):
        pelit = [peli(x) for x in "abc"] + [peli("d", vedot=[])]             # pelistä haetaan uutiset, vaikka vetoja ei ole
        uutiset, arviot = ai.tutki_pelit(pelit, {}, NYT, self.kysy())
        self.assertEqual((sorted(uutiset), sorted(arviot)), (list("abcd"), ["a|1|maalit_1", "b|1|maalit_1", "c|1|maalit_1"]))
        self.assertEqual((len(self.kutsut), len(uutiset["a"]["uutiset"]), uutiset["a"]["puuttuu"]), (8, 2, 0))      # kumpikin joukkue erikseen
        self.assertIn('mode "extended"', self.kutsut[0])
        self.assertIn("- Matti Mäki: Maali 1+ 20 %, Piste 1+ 55 %; kausi 30 peliä, 12 maalia, 9 syöttöä", self.kutsut[0])
        self.assertIn("Tutki verkosta perusteellisesti joukkue KalPa", "".join(self.kutsut))
        self.assertEqual(ai.tutki_pelit(pelit, uutiset, NYT + timedelta(hours=1), self.kysy()), ({}, {}))
        self.assertEqual(list(ai.tutki_pelit([peli("a", kokoonpano=True)], uutiset, NYT + timedelta(hours=1), self.kysy())[0]), ["a"])
        self.assertEqual(list(ai.tutki_pelit([peli("a")], uutiset, NYT + timedelta(hours=6), self.kysy())[0]), ["a"])

    def test_puuttuva_selitys_haetaan_tilastoista(self):
        for pelaajat in ([], [loyto(osoite="https://keksitty.fi/")]):        # unohtui tai uutinen hylättiin
            uutiset, _ = ai.tutki_pelit([peli()], {}, NYT, self.kysy(pelaajat=pelaajat, paikka=[{"nimi": "Matti Mäki", "selitys": ["Mäki teki 12 maalia."]}]))
            self.assertEqual((uutiset["a"]["pelaajat"]["1"]["selitys"], uutiset["a"]["puuttuu"]), (["Mäki teki 12 maalia."], 0))
            self.assertNotIn("teksti", uutiset["a"]["pelaajat"]["1"])
            self.assertEqual(len(self.paikat), 1)                            # KalPalla ei ole tutkittavia
        uutiset, _ = ai.tutki_pelit([peli()], {}, NYT, self.kysy(pelaajat=[]))
        self.assertEqual(uutiset["a"]["puuttuu"], 1)
        self.assertEqual(list(ai.tutki_pelit([peli()], uutiset, NYT + timedelta(hours=1), self.kysy())[0]), ["a"])      # yritetään uudelleen

    def test_julkaistu_ketju_kerrotaan_tekoalylle(self):
        pelaajat = [dict(peli()["pelaajat"][0], ketju=2)]
        for julkaistu in (True, False):
            ai.tutki_pelit([peli(kokoonpano=julkaistu, pelaajat=pelaajat)], {}, NYT, self.kysy())
            self.assertEqual("ketju 2" in self.kutsut[0], julkaistu)
        self.assertEqual(list(self.lue([loyto(nimi="Matti Mäki (ketju 2)")])[1]), ["1"])

    def test_kiintio_ja_virhe(self):
        # Kiintiö täyttyy ensimmäisestä hausta: vierasjoukkueen vanhat tiedot säilyvät omalla ajallaan
        vanha = {"a": {"aika": "2026-12-24T03:00:00+00:00", "kokoonpano": False, "pelaajat": {
            "1": {"joukkue": "HIFK", "selitys": ["Vanha."]}, "2": {"joukkue": "KalPa", "selitys": ["Vanha."]}}}}
        uutiset, _ = ai.tutki_pelit([peli(x) for x in "abc"], vanha, NYT, self.kysy(0.95))
        self.assertEqual((list(uutiset), len(self.kutsut)), (["a"], 1))
        self.assertEqual({i: (p["selitys"][0], p.get("aika")) for i, p in uutiset["a"]["pelaajat"].items()},
                         {"1": ("Mäki teki 12 maalia.", None), "2": ("Vanha.", "2026-12-24T03:00:00+00:00")})
        self.assertGreater(uutiset["a"]["puuttuu"], 0)
        with self.assertRaisesRegex(RuntimeError, "kirjautuminen"):          # ajo näkyy GitHubissa epäonnistuneena
            ai.tutki_pelit([peli()], {}, NYT, mock.Mock(side_effect=RuntimeError("x")))


class ArvioTesti(unittest.TestCase):
    def lue(self, v, aineisto="1 maali 30 pelissä", lahteet=LINKKI):
        return ai.lue_arvio(v, aineisto, lahteet, NYT)

    def test_kelvollinen_arvio(self):
        a = self.lue(vastaus())
        self.assertEqual((a["arvio"], a["varmuus"], len(a["miksi"]), len(a["uutiset"])), ("varoittaa", "keskitaso", 1, 1))
        # Arviossa ei ole kenttää, jolla tekoäly voisi muuttaa lukuja
        self.assertFalse({"tn", "value", "kerroin", "todennakoisyys"} & set(self.lue(vastaus(tn=0.9, value=50))))

    def test_linkki_jota_ei_ole_luettu_hylataan(self):
        for osoite in ("https://keksitty.fi/", "http://hifk.fi/uutinen/", "javascript:alert(1)", LINKKI + '"onclick="x'):
            a = self.lue(vastaus(uutiset=[{"otsikko": "x", "osoite": osoite, "pvm": "2026-12-24"}]), lahteet=LINKKI + " javascript:alert(1)")
            self.assertEqual(a["uutiset"], [], osoite)

    def test_aakkoset_koodataan_linkkiin(self):
        a = self.lue(vastaus(uutiset=[{"otsikko": "x", "osoite": LINKKI + "kärpät", "pvm": ""}]), lahteet=LINKKI + "kärpät")
        self.assertEqual(a["uutiset"][0]["osoite"], LINKKI + "k%C3%A4rp%C3%A4t")

    def test_vanha_tai_tuleva_uutinen_hylataan(self):
        for pvm, maara in (("2026-12-24", 1), ("2026-10-01", 0), ("2026-12-30", 0), ("ei tietoa", 1)):
            self.assertEqual(len(self.lue(vastaus(uutiset=[{"otsikko": "x", "osoite": LINKKI, "pvm": pvm}]))["uutiset"]), maara, pvm)

    def test_keksitty_luku_poistaa_lauseen(self):
        a = self.lue(vastaus(miksi=["Pelaaja osuu 47 % ajasta.", "Hän teki 1 maalin."], malli="Oikea arvio on 55 %."))
        self.assertEqual((a["miksi"], a["malli"]), (["Hän teki 1 maalin."], ""))

    def test_ilman_perustelua_ei_kantaa(self):
        a = self.lue(vastaus(arvio="tukee", varmuus="korkea", miksi=["Osuu 99 %."]))
        self.assertEqual((a["arvio"], a["varmuus"]), ("ei kantaa", "matala"))
        for huono in (None, "teksti", vastaus(arvio="pelaa heti"), vastaus(varmuus="täysi")):
            self.assertIsNone(self.lue(huono))

    def test_virrasta_luetaan_vastaus_lahteet_ja_kaytto(self):
        virta = "\n".join(json.dumps(r) for r in (
            {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"five_hour": {"utilization": 0.2}}}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "Links: " + LINKKI}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "https://vain-tekoalyn-teksti.fi/"}]}},
            {"type": "result", "is_error": False, "structured_output": {"arviot": []}})) + "\nei json"
        v, lahteet, kaytto = ai.lue_virta(virta)
        self.assertEqual((v, kaytto), ({"arviot": []}, {"five_hour": 0.2}))
        self.assertIn(LINKKI, lahteet)
        self.assertNotIn("vain-tekoalyn", lahteet)

    def test_avaimet_ja_tyokalut_rajataan(self):
        valmis = mock.Mock(returncode=0, stdout=json.dumps({"type": "result", "structured_output": {}}))
        with mock.patch.dict(os.environ, {"ODDS_API_KEY": "x", "GITHUB_TOKEN": "x", "CLAUDE_CODE_OAUTH_TOKEN": "oma"}), \
                mock.patch.object(ai, "claude_ohjelma", return_value="claude"), mock.patch.object(ai.subprocess, "run", return_value=valmis) as ajo:
            ai.kysy_claude("kysymys", ai.ARVIOKAAVA)
        komento, ymparisto = ajo.call_args.args[0], ajo.call_args.kwargs["env"]
        self.assertEqual(komento[komento.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertTrue({"--restricted", "--safe-mode", "--strict-mcp-config"} <= set(komento))
        self.assertNotIn("ODDS_API_KEY", ymparisto)
        self.assertNotIn("GITHUB_TOKEN", ymparisto)
        self.assertEqual(ymparisto["CLAUDE_CODE_OAUTH_TOKEN"], "oma")


class AjoTesti(unittest.TestCase):
    def kysy(self, kaytto=0.1):
        def vastaa(kehote, kaava, tyokalut=""):
            self.kutsut.append(kehote)
            return {"arviot": [vastaus(numero=n) for n in range(1, 4)]}, LINKKI, {"five_hour": kaytto}
        self.kutsut = []
        return vastaa

    def test_tuoretta_arviota_ei_tehda_uudelleen(self):
        kohteet = [pelaaja(f"a|{i}|maalit_1") for i in range(5)]
        arviot = ai.tee_arviot(kohteet, {}, NYT, self.kysy())
        self.assertEqual((len(arviot), len(self.kutsut)), (5, 2))
        self.assertEqual(ai.tee_arviot(kohteet, arviot, NYT + timedelta(hours=1), self.kysy()), {})
        for muutos, aika in (({"kerroin": 5.0}, 1), ({"kokoonpano": True}, 1), ({}, 6)):
            uudet = ai.tee_arviot([pelaaja("a|1|maalit_1", **muutos)], arviot, NYT + timedelta(hours=aika), self.kysy())
            self.assertEqual(list(uudet), ["a|1|maalit_1"], muutos)

    def test_kiintion_raja_pysayttaa_mutta_sailyttaa_tehdyt(self):
        arviot = ai.tee_arviot([pelaaja(f"a|{i}|maalit_1") for i in range(9)], {}, NYT, self.kysy(0.85))
        self.assertEqual((len(arviot), len(self.kutsut)), (3, 1))

    def test_virhe_ei_kaada_ajoa(self):
        self.assertEqual(ai.tee_arviot([pelaaja()], {}, NYT, mock.Mock(side_effect=RuntimeError("x"))), {})

    def test_vain_tulevat_pelit_sivulle_ja_historiaan_ensimmainen(self):
        a = ai.tee_arviot([pelaaja()], {}, NYT, self.kysy())
        self.assertEqual(list(ai.yhdista(a, {}, NYT)), ["a|1|maalit_1"])
        self.assertEqual(ai.yhdista(a, {}, NYT + timedelta(days=3)), {})
        self.assertEqual(ai.yhdista(None, a, NYT), a)
        toinen = {"a|1|maalit_1": dict(a["a|1|maalit_1"], arvio="tukee")}
        self.assertEqual(ai.lisaa_historia(ai.lisaa_historia({}, a), toinen)["a|1|maalit_1"]["arvio"], "varoittaa")

    def test_joukkuevedot(self):
        veto = {"id": "x", "tila": "avoin", "alkaa": "2026-12-26T15:00:00Z", "tyyppi": "1X2", "valinta": "Draw", "value": 5.0, "kerroin": 4.2,
                "ottelu": "A - B", "sarja": "NHL", "yhtio": "Y", "malli_tn": 0.25, "markkina_tn": 0.24, "odotetut": [3.1, 2.9]}
        kohteet = ai.hae_joukkuevedot([veto, dict(veto, tila="osui"), dict(veto, alkaa="2026-12-24T15:00:00Z")], NYT)
        self.assertEqual([k["tunnus"] for k in kohteet], ["joukkue|x|1X2|Draw"])
        self.assertIn("26.12.2026 klo 17.00", ai.kuvaa(1, kohteet[0]))
        self.assertEqual(ai.suomeksi(datetime(2026, 7, 1, 12, tzinfo=timezone.utc)).hour, 15)

    def test_mallin_arvio_ei_keksi_lukuja(self):
        kysy = mock.Mock(return_value=({"hyvaa": ["Osui 40 %."], "heikkoa": ["Tuotto oli -11 %.", "Tuotto oli -90 %."], "neuvo": ["Varo."]}, "", {}))
        a = ai.arvioi_malli("osui 40 %, tuotto -11 %", NYT, kysy)
        self.assertEqual((a["hyvaa"], a["heikkoa"]), (["Osui 40 %."], ["Tuotto oli -11 %."]))
        self.assertEqual(kysy.call_args.args[2], "")          # ei työkaluja


@unittest.skipUnless(NODE, "Node puuttuu")
class SivuTesti(unittest.TestCase):
    def aja(self, koodi):
        ajo = subprocess.run([NODE, "-"], input=koodi, capture_output=True, encoding="utf-8", timeout=60, cwd=KANSIO)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        return json.loads(ajo.stdout)

    def test_valinta(self):
        tulos = self.aja("""
            const { valitse, pelinKuvaus } = require("./ai_kohteet.cjs");
            const osa = (id, markkina = 0.5, value = 10, kerroin = 2.2) => ({ sarja: "Liiga", ottelu: { avain: "p1" }, pelaaja: { id }, tn: 0.5,
              varovainen: markkina, markkina, kerroin, value });
            const osat = [osa(5, null, 90, 9), osa(1), osa(1, 0.5, 20, 2.4), osa(3, 0.5, -3), osa(4)];
            const ottelu = { avain: "p2", koti: "A", vieras: "B", alkaa: "x", pelaajat: [{ id: 7, nimi: "N", joukkue: "A" }, { id: 8, nimi: "M", joukkue: "A" }] };
            const m = { data: {}, VIHJE_TYYPIT: ["maalit_1", "pisteet_1", "pisteet_2"], VETOTYYPIT: { maalit_1: "Maali", pisteet_1: "Piste", pisteet_2: "2p" },
              pelaajanTn: (o, p, avain) => ({ tn: { 7: { pisteet_1: 0.26 }, 8: { pisteet_1: 0.25 } }[p.id][avain] ?? 0.1 }) };
            console.log(JSON.stringify([valitse(osat, 10).map(o => [o.pelaaja.id, o.value]), valitse(osat, 1).length, pelinKuvaus(m, "Liiga", ottelu, osat, 8, {})]));""")
        self.assertEqual(tulos[:2], [[[1, 20], [4, 10], [5, 90]], 1])       # pelaaja kerran, pelkkä malli viimeisenä, miinusvedot pois
        self.assertEqual((tulos[2]["vedot"], tulos[2]["kokoonpano"]), ([], False))
        # Yli 25 %:n osuma vaatii selityksen, tasan 25 % ei
        self.assertEqual([(p["id"], p["tutki"], p["tn"]) for p in tulos[2]["pelaajat"]],
                         [("7", True, {"Maali": 0.1, "Piste": 0.26}), ("8", False, {"Maali": 0.1, "Piste": 0.25})])

    def test_pelin_uutiset_kattavat_kaikki_pelaajat(self):
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        with open(os.path.join(KANSIO, "sovellus.js"), encoding="utf-8") as tiedosto:
            kortti = re.search(r"^function avattavaKortti.*?^}", tiedosto.read(), re.S | re.M).group()
        lahde = {"otsikko": "<i>o", "osoite": LINKKI, "pvm": "2026-12-24"}
        pelin = {"sarja": "NHL", "koti": "<b>K", "vieras": "V", "alkaa": "2026-12-26T23:00:00Z", "aika": "2026-12-26T14:00:00+00:00", "kokoonpano": False,
                 "uutiset": [dict(lahde, teksti="Vahti <x> aloittaa.")], "pelaajat": {"1": dict(lahde, nimi="Matti", joukkue="K", arvio="varoittaa", teksti="Matti on poissa.", selitys=["Selitys <s>."]),
                                                                                    "4": {"nimi": "Neljäs", "joukkue": "K", "arvio": "ei kantaa", "selitys": ["Pelaa <u> paljon."]}}}
        loydetty, muu, arvio, merkki, tuntematon, lista, liiga, mennyt, vainselitys = self.aja(sivu + kortti + """
            aiData = { tekija: "Claude", malli: null, pelit: { a: %s }, vedot: { "a|3|maalit_1": { arvio: "tukee", varmuus: "matala", miksi: ["Syy."], malli: "",
              uutiset: [], aika: "2026-12-26T14:00:00+00:00", kerroin: 4, veto: "Maali 1+" } } };
            const nyt = Date.parse("2026-12-26T15:00:00Z");
            console.log(JSON.stringify([aiLaatikko("a|1|maalit_1"), aiLaatikko("a|2|syotot_1"), aiLaatikko("a|3|maalit_1"), aiMerkki("a|1|pisteet_1"),
              aiArvio("b|1|maalit_1"), aiPelitHtml("NHL", nyt), aiPelitHtml("Liiga", nyt), aiPelitHtml("NHL", nyt + 86400000), aiLaatikko("a|4|maalit_1")]));""" % json.dumps(pelin))
        self.assertIn("Selitys &lt;s&gt;.", loydetty)
        self.assertIn("Pelaa &lt;u&gt; paljon.", vainselitys)
        self.assertNotIn("Lähteet", vainselitys)
        self.assertIn("uutta 1 pelaajasta", lista)
        self.assertIn("Neljäs", lista.split("selitys tilastoista")[1])
        self.assertIn("Matti on poissa.", loydetty)
        self.assertIn("varoittaa", merkki)
        self.assertIn("ei löytynyt omaa uutista", muu)
        self.assertIn("Syy.", arvio)
        for html in (loydetty, muu, arvio, lista, vainselitys):
            self.assertIn("Vahti &lt;x&gt; aloittaa.", html)
            self.assertIn(f'href="{LINKKI}"', html)
            self.assertNotRegex(html, r"<x>|<i>|<s>|<u>|<b>K|undefined|NaN|null")
            for merkinta in ("div", "ul", "li", "p"):
                self.assertEqual(len(re.findall(rf"<{merkinta}[ >]", html)), html.count(f"</{merkinta}>"), merkinta)
        self.assertEqual((tuntematon, liiga, mennyt), (None, "", ""))

    def test_arvio_nakyy_ja_teksti_suojataan(self):
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        arvio = {"arvio": "varoittaa", "varmuus": "matala", "miksi": ["<img src=x onerror=1>"], "malli": "<b>x", "aika": "2026-12-25T03:00:00+00:00",
                 "kerroin": 4, "veto": "Maali 1+", "uutiset": [{"otsikko": "<i>o", "osoite": "javascript:1"}, {"otsikko": "<i>hyvä", "osoite": LINKKI, "pvm": "2026-12-24"}]}
        html, muu, puuttuu, lappu, malli = self.aja(sivu + """
            aiData = { tekija: "Claude", vedot: { "a|1|maalit_1": %s }, malli: null };
            const osa = id => ({ ottelu: { avain: "a" }, pelaaja: { id, nimi: "Matti <M>" }, avain: "maalit_1" });
            console.log(JSON.stringify([aiLaatikko("a|1|maalit_1"), aiLaatikko("a|1|pisteet_1"), aiLaatikko("a|2|maalit_1"), aiYhteenveto([osa(2), osa(1)]), aiMalliHtml()]));"""
                                               % json.dumps(arvio))
        self.assertNotRegex(html, r"<img|<i>|javascript:")
        self.assertIn(f'href="{LINKKI}"', html)
        self.assertIn("varoittaa", html)
        self.assertIn("veto Maali 1+", muu)
        self.assertIn("ei ole lukenut", puuttuu)
        self.assertIn("varoittaa: Matti &lt;M&gt;", lappu)
        self.assertEqual(malli, "")
        for teksti in (html, muu):
            self.assertNotRegex(teksti, r"undefined|NaN|null")
            self.assertEqual(len(re.findall(r"<div[ >]", teksti)), teksti.count("</div>"))


if __name__ == "__main__":
    unittest.main()
