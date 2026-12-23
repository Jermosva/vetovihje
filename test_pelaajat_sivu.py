import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import kohdeanalyysi
import pelaajakertoimet
import pelaajamalli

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
  pelaajaData.kambiHaettu = new Date().toISOString();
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

    def test_kambi_raportti(self):
        tulos = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const nimi = "Total Shots on Goal - Including Overtime";
            const tee = (label=nimi,participant="Meikalainen Matti",status="OPEN",line=1500) =>
              ({criterion:{englishLabel:label},outcomes:[{participant,status,line,type:"OT_OVER",odds:1950}]});
            const tulos = [[], [tee()], [tee(nimi,"M Meikäläinen")], [tee(nimi,undefined,"CLOSED")],
              [tee(nimi+" and Penalty Shootout")], [tee("Total Power Play Points - Including Overtime")],
              [tee(nimi,undefined,"OPEN",2000)]].map(a=>nhlKambiRaportti(a,[pelaaja]).raportti.tila);
        """)
        self.assertEqual(tulos, ["Pelaajakertoimia ei ole julkaistu", "Hintoja saatavilla",
            "Pelaajien nimet eivät täsmää", "Markkina suljettu"] + ["Markkinoita ei tunnisteta"]*3)

    def test_epic_vertailu_molemmat_sarjat(self):
        tulos = self.aja("""
            const tulos = [];
            for (const sarja of ["Liiga","NHL"]) {
              pelaajaValinnat.sarja = sarja;
              const y = pelaajaData.muut.EpicBet;
              y.haettu = new Date().toISOString();
              y.kertoimet = {a:{"matti meikalainen":{pisteet_1:{kerroin:2.20}}}};
              const f = {vain:true,parempi:true,kerroin:true,tn:.4,value:"10",haku:"matti"};
              const rivit = () => vertailurivit([ottelu],f);
              tulos.push(rivit()[0].epicValue);
              f.vahvistettu = true;
              ottelu.kokoonpano = false;
              tulos.push(rivit().length);
              ottelu.kokoonpano = true;
              aseta(2.30,.5);
              tulos.push(rivit().length);
              f.vain = f.parempi = false;
              tulos.push(rivit()[0].paras.yhtio);
              aseta(1.9,.5);
            }
        """)
        self.assertEqual(tulos, [10,0,0,"Unibet"]*2)

    def test_hintahistoria_ja_clv(self):
        tulos = self.aja("""
            const alku = Date.now()-60000;
            ottelu.alkaa = new Date(alku).toISOString();
            const hinnat = {};
            const lisaa = (min,h,y="EpicBet") => lisaaHintapiste(hinnat,ottelu,pelaaja,"maalit_1",y,
              new Date(alku-min*60000).toISOString(),h);
            lisaa(10,2); lisaa(60,2.2); lisaa(0,5); lisaa(180,1.9,"Unibet");
            lisaa(300,2.1,"Coolbet"); lisaa(250,1.6,"Coolbet");
            const rivit = Object.values(hinnat);
            const tulos = [rivit.length,rivit[0].pisteet.length,...rivit.map(r=>hintayhteenveto(r).clv)];
        """)
        self.assertEqual(tulos[:2], [3,2])
        self.assertAlmostEqual(tulos[2], 10)
        self.assertEqual(tulos[3:], [None,None])

    def test_epic_tuonti(self):
        tulos = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const lue = t => tulkitseEpic(t,ottelu,"laukaukset_3");
            const nimi = pelaaja.nimi;
            const ok = nimi+" Yli 2,5 1,89";
            const tulos = [lue(ok).kelpaa[0].kerroin,lue(nimi+" 3+ 2.00").kelpaa.length,
              lue([ok,ok,nimi+" Alle 2,5 1,99",nimi+" Yli 1,5 2,00","Tuntematon 3+ 2,00",
                nimi+" 1. erä 3+ 2,10"].join("\\n")).hylatyt.length];
        """)
        self.assertEqual(tulos, [1.89,1,6])

    def test_nhl_tuoreus_ja_paras(self):
        tulos = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const r = {aika:new Date().toISOString(), yhtio:"EpicBet", ottelu:"a", alkaa:ottelu.alkaa,
              id:"1", tyyppi:"pisteet_1", kerroin:2.4, jatkoaika:true, voittolaukaukset:false};
            const tulos = [lisaaNhlHinta({...r,jatkoaika:false}),lisaaNhlHinta({...r,voittolaukaukset:true}),
              lisaaNhlHinta({...r,aika:"2020-01-01"}),lisaaNhlHinta({...r,aika:"2999-01-01"}),
              lisaaNhlHinta(r),lisaaNhlHinta({...r,yhtio:"Coolbet",kerroin:2.5})];
            tulos.push(pelaajanKerroin(ottelu,pelaaja,r.tyyppi).lahde);
            const nyt = Date.now();
            Date.now = () => nyt + 10800001;
            tulos.push(pelaajanKerroin(ottelu,pelaaja,r.tyyppi));
        """)
        self.assertEqual(tulos, [False,False,False,False,True,True,"Coolbet",None])

    def test_nhl_markkinan_saanto(self):
        tulos = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const v = {active:true,displayed:true,groupCode:"PLAYER_TOTAL_GOALS",
                outcomes:[{active:true,displayed:true,name:"A B",prices:[{decimal:2}]}]};
            const tulos = ["sis. JA","60 min","sis. JA ja voittolaukaukset"].map(ja =>
              Object.keys(veikkausVedot([{...v,name:"Pelaaja 1+ maalia ("+ja+")"}])).length);
            const k = {criterion:{englishLabel:"Total Shots on Goal - Including Overtime"}};
            for (const line of [1500,2000]) tulos.push(Object.keys(luePelaajakertoimet([{...k,
              outcomes:[{participant:"A B",status:"OPEN",type:"OT_OVER",line,odds:2000}]}])).length);
        """)
        self.assertEqual(tulos, [1,0,0,1,0])

    def test_nhl_rajat_ja_suodattimet(self):
        tulos = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const v = {...pelaajaValinnat.ennakko, minValue:"miinus", haku:"matti", ottelu:"a"};
            const testi = () => ennakkoSuodatin(ottelu, pelaaja, v);
            const tulos = [testi()];
            v.ottelu = "b";
            tulos.push(testi());
            v.ottelu = "";
            v.haku = "pekka";
            tulos.push(testi());
            for (const a of sarjanVetotyypit()) {
              pelaaja.tn[a] = .5;
              asetaOmaKerroin(kerroinAvain(1,a,ottelu), "2.50");
            }
            tulos.push(laskeVihjeet().length, vihjeLuokka("laukaukset_4", .15));
        """)
        self.assertEqual(tulos, [True, False, False, 12, "iso"])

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

    def test_nhl_ilman_kertoimia_nayttaa_vain_malliarvion(self):
        vastaus = self.aja("""
            pelaajaValinnat.sarja = pelaajaData.ennusteet.sarja = "NHL";
            pelaajaData.kambi = {};
            ottelu.kokoonpano = false;
            ottelu.ennakko = true;
            const html = nhlArviot();
            const tulos = [html.includes(pelaaja.nimi), html.includes("2,00"),
                           html.includes("50 %"), laskeVihjeet().length];
            ottelu.paattynyt = true;
            tulos.push(nhlArviot());""")
        self.assertEqual(vastaus, [True, True, True, 0, ""])

    def test_nhl_ennakko_vihjekortteihin_mutta_ei_liigassa(self):
        vastaus = self.aja("""
            ottelu.kokoonpano = false;
            ottelu.ennakko = true;
            aseta(2.2, 0.5);
            const tulos = [laskeVihjeet().length];
            pelaajaValinnat.sarja = pelaajaData.ennusteet.sarja = "NHL";
            const osio = {};
            globalThis.document = { getElementById: () => osio };
            const ohje = html => html;
            naytaVihjeet();
            tulos.push(laskeVihjeet().length, osio.innerHTML.includes(pelaaja.nimi),
                       osio.innerHTML.includes("NHL · ennakkovihjeet"));
            pelaaja.poissaolo = {tila: "out"};
            tulos.push(laskeVihjeet().length);
            delete pelaaja.poissaolo;
            pelaajaData.kambi = {};
            pelaajaData.kambiTila = "virhe";
            tulos.push(laskeVihjeet().length);
            asetaOmaKerroin(kerroinAvain(pelaaja.id, "pisteet_1", ottelu), "2.20");
            naytaVihjeet();
            tulos.push(osio.innerHTML.includes(pelaaja.nimi));
            for (const aika of ["", "virhe", "2020-01-01T00:00:00Z"]) {
                ottelu.alkaa = aika;
                tulos.push(laskeVihjeet().length);
            }""")
        self.assertEqual(vastaus, [0, 1, True, True, 0, 0, True, 0, 0, 0])

    def test_alkanut_ottelu_ei_ole_vihje(self):
        ennen, jalkeen, a = self.aja("""
            aseta(2.2, 0.5);
            const ennen = laskeVihjeet().length;
            ottelu.alkaa = "2020-01-01T00:00:00Z";
            const tulos = [ennen, laskeVihjeet().length, analyysi(2.2, "Unibet")];""")
        self.assertEqual((ennen, jalkeen), (1, 0))
        self.assertEqual(a["luokka"], "epavarma")
        self.assertIn("alkanut", a["johtopaatos"])
        self.assertEqual((a["value"], a["malliValue"], a["markkinaValue"]), (None, None, None))

    def test_alkaneelle_ottelulle_ei_lasketa_valueta(self):
        ennen, jalkeen, html, nakyy, kuvia = self.aja("""
            const luokat = { add: () => {}, remove: () => {} };
            const solut = () => {
              const osat = { ".kerroin-syotto": { value: "2,2", classList: luokat },
                             ".value-solu": { textContent: "", classList: luokat },
                             ".tallenna-solu": { innerHTML: "", querySelector: () => null } };
              paivitaValue({ dataset: { avain: "a", id: "1", tyyppi: "pisteet_1" }, nextElementSibling: null,
                             querySelector: s => osat[s] });
              return [osat[".value-solu"].textContent, osat[".tallenna-solu"].innerHTML];
            };
            const ennen = solut();
            Object.assign(pelaajaData.muut.EpicBet, { haettu: "2026-12-23T09:00:00.000Z",
              kertoimet: { a: { "matti meikalainen": { pisteet_1: { kerroin: 2, markkina: null } } } } });
            ottelu.alkaa = "2020-01-01T00:00:00Z";
            const tulos = [ennen, solut(), perusteluHtml(ottelu, pelaaja, "pisteet_1", 2.2, ""),
              ennakkoSuodatin(ottelu, pelaaja, Object.assign({}, pelaajaValinnat.ennakko, { minValue: "-5" })),
              teeKerroinkuvat(["a"]).length];""")
        self.assertEqual(ennen[0], "+10,0 %")
        self.assertIn("Tallenna veto", ennen[1])
        self.assertEqual(jalkeen[0], "alkanut")
        self.assertIn("Kirjaa jälkikäteen", jalkeen[1])
        self.assertNotIn("Miksi?", jalkeen[1])
        self.assertIn("alkanut", html)
        self.assertNotIn(" %", html)
        self.assertEqual((nakyy, kuvia), (False, 0))

    def test_jalkikirjaus_erotetaan_ennusteseurannasta(self):
        ennen, jalkeen, saldo, erittely, luokat = self.aja("""
            const tee = () => rakennaVeto(pelaajaData.ennusteet, ottelu, pelaaja, "pisteet_1", 2.2, "Unibet", 10);
            const ennen = tee();
            ottelu.alkaa = "2020-01-01T00:00:00Z";
            ottelu.kokoonpano = false;
            ottelu.ennakko = true;                 // NHL:n ottelut ovat aina ennakko-otteluita
            const jalkeen = tee();
            const vedot = [ennen, jalkeen].map(v => Object.assign({}, v, { tila: "osui", voitto: 12 }));
            const tulos = [ennen, jalkeen, laskePelaajasaldo(vedot), laskeEnnakkoErittely(vedot), laskeLuokat(vedot)];""")
        self.assertEqual((ennen["jalkikirjaus"], ennen["tn"], ennen["value"]), (False, 0.5, 10.0))
        self.assertEqual((jalkeen["jalkikirjaus"], jalkeen["ennakko"], jalkeen["kerroin"]), (True, False, 2.2))
        for kentta in ("tn", "value", "malli_tn", "markkina_tn", "kambi_kerroin", "kambi_reilu"):
            self.assertIsNone(jalkeen[kentta], kentta)
        # Raha näkyy saldossa, mutta hintavertailussa ja ennustevertailussa on vain ennen peliä kirjattu veto
        self.assertEqual(saldo["Yhteensä"]["vedot"], 2)
        self.assertEqual(saldo["Ei Kambin kerrointa"]["vedot"], 0)
        self.assertEqual(erittely["Pelipäivän vedot"]["vetoja"], 1)
        for osio, rivit in luokat:
            self.assertEqual(sum(r["n"] for r in rivit), 2 if osio == "Kirjausaika" else 1, osio)
        self.assertEqual({r["nimi"]: r["odotetut"] for r in dict(luokat)["Kirjausaika"]},
                         {"Ennen ottelua": 0.5, "Ottelun alettua": None})

    def test_pieni_value_ei_vaita_virhemarginaalia(self):
        a = self.aja('const tulos = analyysi(2.05, "Veikkaus");')
        self.assertEqual(a["luokka"], "epavarma")
        self.assertIn("alle 5 %:n korostusrajan", a["johtopaatos"])
        self.assertNotIn("virhemarginaali", a["johtopaatos"])

    def test_poissaolo_varoittaa_mutta_ei_muuta_lukuja(self):
        ennen, poissa, vanha, value, html = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const ennen = analyysi(2.2, "Veikkaus");
            pelaaja.poissaolo = { nimi: "x", tila: "<i>Out", syy: "Knee", julkaistu: "2026-12-22T18:30Z", ristiriita: false };
            aseta(2.2, 0.5);
            const value = onValuePelaaja(ottelu, pelaaja, "pisteet_1");
            aseta(1.9, 0.5);
            const poissa = analyysi(2.2, "Veikkaus");
            ottelu.poissaolot = [[pelaaja.poissaolo], []];
            pelaajaData.ennusteet.poissaololahde = { nimi: "ESPN", osoite: "https://www.espn.com/nhl/injuries",
              luotettavuus: "lista", tarkistettu: "2026-12-23T12:00:00+00:00" };
            const html = perusteluHtml(ottelu, pelaaja, "pisteet_1", 2.2, "Veikkaus");
            pelaaja.poissaolo.ristiriita = true;
            const tulos = [ennen, poissa, analyysi(2.2, "Veikkaus"), value, html];""")
        self.assertEqual((ennen["luokka"], poissa["luokka"], vanha["luokka"]), ("plus", "epavarma", "plus"))
        self.assertEqual((ennen["tn"], ennen["value"]), (poissa["tn"], poissa["value"]))
        self.assertIn("poissaololistalla", poissa["johtopaatos"])
        self.assertIn("vanhentunut", vanha["riskit"][0])
        self.assertFalse(value)
        self.assertIn("Vastustaja: ei merkintöjä", html)
        self.assertNotIn("<i>Out", html)

    def test_tarkistamaton_joukkue_erotetaan_tyhjasta_listasta(self):
        html = self.aja("""
            pelaajaData.ennusteet.poissaololahde = { nimi: "ESPN", osoite: "https://www.espn.com/nhl/injuries",
              luotettavuus: "lista", tarkistettu: "2026-12-23T12:00:00+00:00" };
            ottelu.poissaolot = [[], null];
            const tulos = poissaolotHtml(ottelu, pelaaja);""")
        self.assertIn("Oma joukkue: ei merkintöjä", html)
        self.assertIn("Vastustaja: ei tarkistettu", html)

    def test_ennakon_suodattimet(self):
        tulos = self.aja("""
            const nakyy = muutos => ennakkoSuodatin(ottelu, pelaaja, Object.assign({}, pelaajaValinnat.ennakko, muutos));
            const tulos = [{}, { minTn: "0.5" }, { minTn: "0.35" }, { kerroin: "1-2" }, { kerroin: "2-3" },
                           { minValue: "-5" }, { minValue: "0" }, { varoitukset: "ei" }].map(nakyy);
            aseta(3.5, null);
            tulos.push(nakyy({ kerroin: "3-Infinity" }), nakyy({ varoitukset: "ei" }));
            pelaajaData.kambi = {};
            tulos.push(nakyy({}), nakyy({ kerroin: "1-2" }));""")
        self.assertEqual(tulos, [True, True, True, True, False, True, False, True, True, False, True, False])

    def test_seuranta_kayttaa_ennen_pelia_tallennettua_todennakoisyytta(self):
        # Painon muutos (tässä 0 = pelkkä malli) ei saa muuttaa vanhojen vihjeiden joukkoa
        # eikä tallentamatonta arviota saa laskea nykyisellä painolla: vanha rivi menee omaan ryhmäänsä
        tulokset = self.aja("""
            const peli = { tulokset: [[1, 1, 0]], ennusteet: [[1, 0.1, 0.1, 0.9, 0.1]],
                           kertoimet: { 1: { pisteet_1: [2.0, 0.5] } }, markkina_tn: { 1: { pisteet_1: 0.5 } } };
            const maarat = p => {
              const r = laskeSeuranta({ a: p });
              return ["Kaikki vihjeet", VANHAT_VIHJEET].map(nimi => (r[nimi] || { n: 0 }).n);
            };
            const vanha = Object.assign({}, peli, { markkina_tn: undefined });
            const eiMarkkinaa = Object.assign({}, peli, { kertoimet: { 1: { pisteet_1: [2.0, null] } }, markkina_tn: {},
                                                          vihjeet: { 1: { pisteet_1: ["varma", false] } } });
            const tulos = [0, 0.5, 1].map(paino => {
              pelaajaData.ennusteet.malli.markkina_paino = paino;
              return [maarat(peli), maarat(vanha), maarat(eiMarkkinaa)];
            });""")
        for tulos in tulokset:
            self.assertEqual(tulos, [[0, 0], [0, 1], [1, 0]])

    def test_vihjesaantojen_muutos_ei_muuta_historiaa(self):
        ennen, jalkeen = self.aja("""
            const peli = { tulokset: [[1, 1, 0], [2, 0, 0]], ennusteet: [[1, 0.1, 0.1, 0.5, 0.1], [2, 0.1, 0.1, 0.5, 0.1]],
                           kertoimet: { 1: { pisteet_1: [2.2, 0.5] }, 2: { pisteet_1: [2.2, 0.5] } },
                           markkina_tn: { 1: { pisteet_1: 0.5 }, 2: { pisteet_1: 0.5 } } };
            // Pelaajan 2 vetoa ei kirjattu vihjeeksi, vaikka se nykyisillä säännöillä olisi sellainen
            const kirjattu = Object.assign({}, peli, { vihjeet: { 1: { pisteet_1: ["varma", true] } } });
            const tyhja = Object.assign({}, peli, { vihjeet: {} });
            const laske = () => [kirjattu, tyhja, peli].map(p => laskeSeuranta({ a: p }));
            const ennen = laske();
            VARMA_RAJA.pisteet_1 = 0.95;
            const tulos = [ennen, laske()];""")
        self.assertEqual(ennen, jalkeen)
        kirjattu, tyhja, vanha = ennen
        self.assertEqual({nimi: r["n"] for nimi, r in kirjattu.items()},
                         {"Varmat value": 1, "Piste 1+": 1, "Kaikki vihjeet": 1, "Vain ⚠-vihjeet": 1})
        self.assertEqual(tyhja, {})
        self.assertEqual({nimi: (r["n"], r["osui"]) for nimi, r in vanha.items()}, {"Vanhat (malli ja markkina)": (2, 1)})

    def test_vihjepaatos_on_sama_kuin_pythonissa(self):
        vedot = [[avain, tn, kerroin] for avain in pelaajamalli.VARMA_RAJA
                 for tn in (0.05, 0.08, 0.15, 0.2, 0.25, 0.3, 0.35, 0.6) for kerroin in (1.7, 2.9, 3.5, 4.5, 6.0, 14.0, 25.0)]
        sivu = self.aja("const tulos = " + json.dumps(vedot) + """.map(([avain, tn, kerroin]) =>
            tn * kerroin < 1 + vaadittuValue(avain, tn) ? null : vihjeLuokka(avain, tn));""")
        for (avain, tn, kerroin), luokka in zip(vedot, sivu):
            paatos = pelaajamalli.vihjepaatokset([{"id": 1, "tn": {avain: tn}}], {"1": {avain: [kerroin, None]}}, {})
            self.assertEqual(paatos, {"1": {avain: [luokka, False]}} if luokka else {}, (avain, tn, kerroin))
        self.assertEqual({"varma", "iso", None}, set(sivu))
        self.assertEqual(self.aja("const tulos = VIHJE_RISTIRIITA;"), pelaajamalli.VIHJE_RISTIRIITA)

    def test_nhl_kertoimia_ei_haeta_ilman_kayttoonottoa(self):
        # Haut jäävät kesken (lupaus ei täyty): vain osoitteet kiinnostavat
        tulokset = self.aja("""
            const osoitteet = [];
            globalThis.fetch = osoite => { osoitteet.push(osoite); return new Promise(() => {}); };
            naytaYhtiot = () => {};
            naytaOttelut = () => {};
            const tulos = [["NHL", undefined], ["NHL", false], ["NHL", true], ["Liiga", undefined]].map(([sarja, kaytossa]) => {
              osoitteet.length = 0;
              pelaajaValinnat.sarja = sarja;
              pelaajaData.ennusteet.kertoimet_kaytossa = kaytossa;
              pelaajaData.kambiTila = "haetaan";
              pelaajaData.muut = tyhjatMuut(sarja);
              paivitaKambi();
              paivitaMuut();
              return [osoitteet.length, pelaajaData.kambiTila, pelaajaData.muut.Veikkaus.tila];
            });""")
        self.assertEqual(tulokset, [[0, "pois", "pois"], [0, "pois", "pois"], [2, "haetaan", "haetaan"],
                                    [3, "haetaan", "haetaan"]])

    def test_kambin_tulkinta_on_sama_kuin_pythonissa(self):
        def tarjous(nimi, *vaihtoehdot):
            return {"criterion": {"englishLabel": nimi + " - Including Overtime"}, "outcomes": [
                {"participant": pelaaja, "type": tyyppi, "line": linja, "odds": kerroin, "status": tila}
                for pelaaja, tyyppi, linja, kerroin, tila in vaihtoehdot]}
        auki = "OPEN"
        tarjoukset = [
            tarjous("Player to score at least 2 points", ("A", "OT_YES", 2000, 3500, auki), ("A", "OT_NO", 2000, 1280, auki)),
            tarjous("Total Points", ("B", "OT_OVER", 500, 1900, auki), ("B", "OT_UNDER", 500, 1800, auki)),
            tarjous("Total Points", ("C", "OT_OVER", 1000, 1900, auki), ("C", "OT_UNDER", 1000, 1800, auki)),  # palautus
            tarjous("Total Points", ("D", "OT_MUU", 500, 1900, auki)),                    # tuntematon tyyppi
            tarjous("To Score", ("E", "OT_MUU", None, 3000, auki), ("F", "OT_YES", None, 4000, auki)),
            tarjous("To Score", ("G", "OT_MUU", None, 3000, auki), ("G", "OT_NO", None, 1300, "SUSPENDED")),
            tarjous("To Score First Goal", ("H", "OT_YES", None, 9000, auki)),
            tarjous("Total Points and Assists", ("I", "OT_YES", 1000, 2000, auki)),
            tarjous("Player to score at least 2 points", ("J", "OT_YES", 1000, 2000, auki)),    # ristiriita
            tarjous("Total Assists", ("K", "OT_NO", 1000, 1500, auki)),
            tarjous("Total Power Play Points by the Player", ("M", "OT_OVER", 500, 4000, auki)),
            tarjous("Player to score at least 1 power-play point", ("N", "OT_YES", 1000, 4000, auki)),
            tarjous("To Score a Power Play Goal", ("O", "OT_YES", None, 9000, auki)),
            tarjous("To Score or Assist", ("P", "OT_YES", None, 2000, auki)),
            {"outcomes": [{"participant": "L", "type": "OT_YES", "odds": 2000, "status": auki}]},
        ]
        python = pelaajamalli.lue_pelaajakertoimet(tarjoukset)
        sivu = self.aja("const tulos = luePelaajakertoimet(" + json.dumps(tarjoukset) + ");")
        self.assertEqual({nimi: list(k) for nimi, k in python.items()},
                         {"a": ["pisteet_2"], "b": ["pisteet_1"], "f": ["maalit_1"]})
        self.assertEqual({nimi: {t: [k["kerroin"], k["markkina"] and round(k["markkina"], 4)] for t, k in tyypit.items()}
                          for nimi, tyypit in sivu.items()}, python)

    def test_markkinaan_sidonta_on_sama_kuin_pythonissa(self):
        parit = [[0.5, 0.4], [0.05, 0.1], [0.9, 0.7], [0.3, None]]
        sivu = self.aja("const tulos = " + json.dumps(parit) + ".map(([m, k]) => sidoMarkkinaan(m, k, 0.9));")
        for (malli, kambi), tn in zip(parit, sivu):
            self.assertAlmostEqual(tn, pelaajamalli.sido_markkinaan(malli, kambi, 0.9))

    def test_epicbetin_palautusraja_ohitetaan(self):
        self.assertEqual(self.aja("""const tulos = [0.5, "1.5", 1, undefined].map(
            raja => epicbetVetotyyppi("Pelaajan Pisteet", raja));"""), ["pisteet_1", "pisteet_2", None, None])

    def test_epicbetin_markkinan_koko_nimi_tasmaa(self):
        nimet = ["Pelaajan Maalit", "Pelaajan Pisteet", "Pelaajan syötöt", "PELAAJAN MAALIT", "Pelaajan maalit 1. erä",
                 "Pelaajan pisteet ylivoimalla", "Pelaajan Maalit (varsinainen peliaika)", "Pelaajan maalit ja syötöt",
                 "Joukkueen maalit", "", None]
        tulos = self.aja("const tulos = " + json.dumps(nimet) + ".map(nimi => epicbetVetotyyppi(nimi, 0.5));")
        self.assertEqual(tulos, ["maalit_1", "pisteet_1", "syotot_1", "maalit_1"] + [None] * 7)

    def test_itse_syotetty_kerroin_paatyy_analyysiin(self):
        kuva, lisatyt, ika = self.aja("""
            const avain = kerroinAvain(pelaaja.id, "pisteet_1", ottelu);
            asetaOmaKerroin(avain, "2,6");
            kertoimet[kerroinAvain(pelaaja.id, "maalit_1", ottelu)] = "5";      // vanha muisti: ei syöttöaikaa
            const kuvat = teeKerroinkuvat(["a"]);
            const kaikki = {};
            const lisatyt = [lisaaKuviin(kaikki, kuvat), lisaaKuviin(kaikki, teeKerroinkuvat(["a"]))];
            asetaOmaKerroin(avain, "2,7");                                      // muuttunut: ei odoteta 30 minuuttia
            lisatyt.push(lisaaKuviin(kaikki, teeKerroinkuvat(["a"])));
            asetaOmaKerroin(avain, "");
            lisatyt.push(teeKerroinkuvat(["a"]).length);
            const tulos = [kuvat[0].kuva, lisatyt, KERROIN_IKA_H];""")
        self.assertEqual((kuva["yhtio"], kuva["kertoimet"]), ("oma", {"1": {"pisteet_1": [2.6, None]}}))
        self.assertEqual(lisatyt, [1, 0, 1, 0])
        self.assertEqual(ika, pelaajamalli.KERROIN_IKA_H)
        # Sama kuva luettuna kohdeanalyysissa
        ennusteet = {"ottelut": [{"avain": "a", "alkaa": "2999-01-01T00:00:00Z", "koti": "Ilves", "vieras": "TPS", "pelaajat": [
            {"id": 1, "nimi": "Matti Meikäläinen", "joukkue": "Ilves", "tn": {"pisteet_1": 0.5}}]}]}
        syotetty = pelaajakertoimet.aikaleima(kuva["ajat"]["1"]["pisteet_1"])
        for tunnit, maara in [(1, 1), (4, 0)]:
            lista = kohdeanalyysi.etsi_kohteet("Liiga", ennusteet, {}, {"a": [kuva]}, syotetty + timedelta(hours=tunnit))
            self.assertEqual([(k["kerroin"], k["yhtio"]) for k in lista], [(2.6, "oma")] * maara)

    def test_epaonnistunut_uutistarkistus_nakyy(self):
        ilman, vanha, puuttuu = self.aja("""
            const html = (uutiset, uutisvirheet) => {
              pelaajaData.analyysit = { a: { seurattava: 0, kohteet: { "1|pisteet_1": [{ kirjattu: "2026-12-23T12:00:00+00:00",
                kerroin: 2.1, yhtio: "Veikkaus", uutiset, uutisvirheet, tekoaly: {} }] } } };
              return uutisanalyysiHtml(ottelu, pelaaja, "pisteet_1");
            };
            const tulos = [html([], []), html([], [{ lahde: "<b>Lehti", viimeksi: "2026-12-23T08:00:00+00:00" }]),
                           html(null, [{ lahde: "Lehti", viimeksi: null }])];""")
        self.assertNotIn("epäonnistui", ilman)
        self.assertIn("Tarkistetuista lähteistä ei löytynyt", ilman)
        self.assertIn("epäonnistui: &lt;b&gt;Lehti (viimeksi tarkistettu 23.12.2026", vanha)
        self.assertNotIn("Tarkistetuista lähteistä", vanha)
        self.assertIn("ei tarkistettu aiemmin", puuttuu)
        self.assertIn("Uutisia ei ole tarkistettu", puuttuu)

    def test_kerroinkuvaan_tallentuu_hakuaika(self):
        kuva = self.aja("""
            pelaajaData.kambiHaettu = "2026-12-23T08:00:00.000Z";
            Object.assign(pelaajaData.muut.EpicBet, { haettu: "2026-12-23T09:00:00.000Z",
              kertoimet: { a: { "matti meikalainen": { pisteet_1: { kerroin: 2, markkina: null } } } } });
            const tulos = teeKerroinkuvat(["a"])[0].kuva;""")
        self.assertEqual((kuva["haettu"], kuva["kambi_haettu"]), ("2026-12-23T09:00:00.000Z", "2026-12-23T08:00:00.000Z"))

    def test_tulevaisuuteen_paivatty_coolbet_hylataan(self):
        viestit = self.aja("""
            const tulos = [1, -1, -4].map(tuntia => {
              const haettu = new Date(Date.now() + tuntia * 3600000).toISOString();
              try { kaytaCoolbet(JSON.stringify({ yhtio: "Coolbet", haettu, ottelut: [] })); return "ok"; }
              catch (virhe) { return "hylätty"; }
            });""")
        self.assertEqual(viestit, ["hylätty", "ok", "hylätty"])

    def test_vetojen_luokat(self):
        luokat = dict(self.aja("""
            const vedot = [];
            for (let i = 0; i < 20; i++) {
              vedot.push({ tyyppi: "pisteet", raja: 1, kerroin: 2.2, panos: 10, tn: 0.5, value: 10,
                           tila: i < 10 ? "osui" : "ei osunut", voitto: i < 10 ? 12 : -10 });
            }
            vedot.push({ sarja: "NHL", tyyppi: "maalit", raja: 1, kerroin: 4, panos: 10, tn: 0.3, value: 20,
                         kambi_reilu: null, tunnit_alkuun: 1.6, tila: "ei osunut", voitto: -10 });
            // Vanha veto ottelun alettua: mukana vain osiossa Kirjausaika
            vedot.push({ sarja: "NHL", tyyppi: "syotot", raja: 1, kerroin: 4, panos: 10, tn: 0.3, value: 3,
                         kambi_reilu: 0.3, tunnit_alkuun: -1.6, tila: "ei osunut", voitto: -10 });
            vedot.push({ tyyppi: "maalit", raja: 1, kerroin: 4, panos: 10, tn: 0.3, tila: "mitätöity", voitto: 0 });
            const tulos = laskeLuokat(vedot);"""))
        sarjat = {r["nimi"]: r for r in luokat["Sarja ja vetotyyppi"]}
        self.assertEqual({nimi: r["n"] for nimi, r in sarjat.items()}, {"Liiga · Piste 1+": 20, "NHL · Maali 1+": 1})
        piste = sarjat["Liiga · Piste 1+"]
        self.assertAlmostEqual(piste["roi"], 10.0)
        self.assertAlmostEqual(piste["odotetut"], 10.0)
        self.assertAlmostEqual(piste["virhe"], 49.46, places=1)
        self.assertIsNone(sarjat["NHL · Maali 1+"]["virhe"])
        self.assertEqual([r["nimi"] for r in luokat["Kirjausaika"]],
                         ["Ennen ottelua", "Ottelun alettua", "Ei tiedossa (vanha veto)"])
        self.assertEqual([r["nimi"] for r in luokat["Valuen peruste"]], ["Vain malli", "Ei tiedossa (vanha veto)"])
        self.assertEqual([r["nimi"] for r in luokat["Value kirjattaessa"]], ["10–20 %", "20 % tai yli"])


    def test_roin_virhemarginaali_painotetaan_panoksilla(self):
        # 10 osumaa panoksella 10 ja 10 hutia panoksella 30, kerroin 2: ROI = (100 − 300) / 400 = −50 %.
        # Jokainen jäännös on ±15, joten virhe = 1,96 × √(20/19 × 20 × 15²) / 400 = 33,7 %
        luokat = dict(self.aja("""
            const vedot = [];
            for (let i = 0; i < 20; i++) {
              vedot.push({ tyyppi: "pisteet", raja: 1, kerroin: 2, panos: i < 10 ? 10 : 30, tn: 0.5, value: 0,
                           tila: i < 10 ? "osui" : "ei osunut", voitto: i < 10 ? 10 : -30 });
            }
            const tulos = laskeLuokat(vedot);"""))
        rivi = luokat["Sarja ja vetotyyppi"][0]
        self.assertAlmostEqual(rivi["roi"], -50.0)
        self.assertAlmostEqual(rivi["virhe"], 33.72, places=1)

    def test_saman_ottelun_vedot_kasvattavat_virhemarginaalia(self):
        # 10 ottelua, joissa molemmat vedot osuvat tai eivät: ryväskeskivirhe on noin √2-kertainen
        erilliset, parit, harvat = self.aja("""
            const virhe = avain => {
              const vedot = [];
              for (let i = 0; i < 20; i++) {
                vedot.push({ avain: avain(i), tyyppi: "pisteet", raja: 1, kerroin: 2, panos: 10, tn: 0.5,
                             tila: i < 10 ? "osui" : "ei osunut", voitto: i < 10 ? 10 : -10 });
              }
              return laskeLuokat(vedot)[0][1][0].virhe;
            };
            const tulos = [virhe(i => "o" + i), virhe(i => "o" + Math.floor(i / 2)), virhe(i => "o" + i % 5)];""")
        self.assertAlmostEqual(erilliset, 44.97, places=1)
        self.assertAlmostEqual(parit, 65.33, places=1)
        self.assertIsNone(harvat)                        # liian vähän otteluita

    def test_uutiset_ja_tekoalyjen_erimielisyys(self):
        ilman, html, tn = self.aja("""
            const ilman = uutisanalyysiHtml(ottelu, pelaaja, "pisteet_1");
            const uutinen = { otsikko: "<b>Matti sivussa", osoite: "https://esimerkki.test/1", lahde: "Testilehti",
              luotettavuus: "testi", koskee: "pelaaja", julkaistu: null, tarkistettu: "2026-12-23T12:00:00+00:00",
              ristiriita: true, vanhentunut: false };
            // Kaksi versiota: uusin näytetään, ensimmäinen on seurannassa
            pelaajaData.analyysit = { a: { seurattava: 0, kohteet: { "1|pisteet_1": [
              { kirjattu: "2026-12-23T10:00:00+00:00", kerroin: 7.77, yhtio: "Veikkaus", uutiset: null, tekoaly: {} }, {
              kirjattu: "2026-12-23T12:00:00+00:00", kerroin: 2.1, yhtio: "Veikkaus", uutiset: [uutinen, Object.assign({}, uutinen, { osoite: "javascript:alert(1)" })],
              tekoaly: { eka: { arvio: "tukee", perustelu: "Hinta." }, toka: { arvio: "varoittaa", perustelu: "<i>Uutinen." } }
            }] } } };
            const tulos = [ilman, perusteluHtml(ottelu, pelaaja, "pisteet_1", 2.1, ""), pelaaja.tn.pisteet_1];""")
        self.assertIn("ei ole tarkistettu", ilman)
        self.assertIn("Tekoälyt ovat eri mieltä", html)
        self.assertIn("ristiriitaisia tietoja, julkaisuaika puuttuu", html)
        self.assertIn("Tulosseurannassa on ensimmäinen analyysi", html)
        self.assertNotIn("7,77", html)
        self.assertEqual(tn, 0.5)
        for virhe in ("<b>Matti sivussa", "<i>Uutinen", "javascript:", "undefined", "NaN", "null"):
            self.assertNotIn(virhe, html)


class KerroinkuvaTesti(unittest.TestCase):
    def test_kuvaan_tallentuu_hakuaika(self):
        def aika(minuutti):
            return datetime(2026, 12, 23, 15, minuutti, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "kuvat.json")
            pelaajakertoimet.lisaa_kerroinkuvat(polku, "Veikkaus", {"a": {"1": {"pisteet_1": [2.0, None]}}}, {}, aika(9),
                                                haettu=aika(5), kambi_haettu=aika(1))
            kuva = pelaajakertoimet.lue_kuvat(polku)["a"][0]
        self.assertEqual((kuva["aika"], kuva["haettu"], kuva["kambi_haettu"]),
                         tuple(aika(m).isoformat() for m in (9, 5, 1)))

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
