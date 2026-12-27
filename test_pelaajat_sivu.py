import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.parse import quote

import kohdeanalyysi
import nhl_pelaajamalli
import pelaajakertoimet
import pelaajamalli
import pelaajatulokset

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
              [tee(nimi+" and Penalty Shootout")], [tee("Power Play Goals - Including Overtime")],
              [tee(nimi,undefined,"OPEN",2000)], [tee("Total Power Play Points by the Player - Including Overtime")]].map(a=>nhlKambiRaportti(a,[pelaaja]).raportti.tila);
        """)
        self.assertEqual(tulos, ["Pelaajakertoimia ei ole julkaistu", "Hintoja saatavilla",
            "Pelaajien nimet eivät täsmää", "Markkina suljettu"] + ["Markkinoita ei tunnisteta"]*3 + ["Hintoja saatavilla"])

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
              // Ilman vahvistettua jatkoaikasääntöä yhtiö ei ole vertailussa kummassakaan sarjassa
              JATKOAIKA_MUKAAN.EpicBet = null;
              tulos.push(rivit().length);
              JATKOAIKA_MUKAAN.EpicBet = true;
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
        self.assertEqual(tulos, [0, 10,0,0,"Unibet", 0, 10,0,0,"Unibet"])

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
        # 18 vetotyyppiä, joista laukaus 1+ ei kelpaa vihjeeksi (EI_VIHJEITA)
        self.assertEqual(tulos, [True, False, False, 17, "iso"])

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
                       osio.innerHTML.includes("kokoonpano arvattu"));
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

    def test_vihjelistat_osuman_ja_vertailuhinnan_mukaan(self):
        listat, html = self.aja("""
            const osio = {};
            globalThis.document = { getElementById: () => osio };
            globalThis.ohje = html => html;
            const luvut = () => { naytaVihjeet();
              return [...osio.innerHTML.matchAll(/class="lukumaara">(\\d+)</g)].map(m => Number(m[1])); };
            const listat = [];
            pelaajaData.kambiTila = "ok";
            for (const [tn, kerroin, markkina] of [[0.5, 2.4, 0.5], [0.36, 3.4, 0.36], [0.5, 2.6, null]]) {
              pelaaja.tn.pisteet_1 = tn;
              aseta(kerroin, markkina);
              listat.push(luvut());
            }
            const tulos = [listat, osio.innerHTML];""")
        self.assertEqual(listat, [[1, 0, 0], [0, 1, 0], [0, 0, 1]])     # usein, isot kertoimet, epävarmat
        self.assertIn("50 kertaa sadasta", html)
        self.tarkista_tagit(html)

    def test_ennakkotaulukon_tagit_ovat_ehjat(self):
        html = self.aja("""
            ottelu.kokoonpano = false;
            ottelu.ennakko = true;
            const osio = { querySelector: () => null, querySelectorAll: () => [] };
            globalThis.document = { getElementById: () => osio };
            globalThis.ohje = html => html;
            naytaEnnakko();
            const tulos = osio.innerHTML;""")
        self.assertIn("Matti Meikäläinen", html)
        self.assertTrue(html.strip().startswith("<div"), html[:40])
        self.tarkista_tagit(html)

    def tarkista_tagit(self, html):
        for tagi in ("div", "details", "ul", "li", "table", "select", "label", "span", "b"):
            self.assertEqual(len(re.findall(rf"<{tagi}[\s>]", html)), html.count(f"</{tagi}>"), tagi)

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
        # Otsikko ei saa näyttää tyhjää, kun vain vanhoja vihjeitä on ratkaistu
        uusi, vanhat, ei = self.aja("""
            const peli = { tulokset: [[1, 1, 0], [2, 0, 0]], ennusteet: [[1, 0.1, 0.1, 0.5, 0.1], [2, 0.1, 0.1, 0.5, 0.1]],
                           kertoimet: { 1: { pisteet_1: [2.2, 0.5] }, 2: { pisteet_1: [2.2, 0.5] } },
                           markkina_tn: { 1: { pisteet_1: 0.5 }, 2: { pisteet_1: 0.5 } } };
            const kirjattu = Object.assign({}, peli, { vihjeet: { 1: { pisteet_1: ["varma", true] } } });
            // Nämä ovat sovellus.js:ssä
            Object.assign(globalThis, { avattavaKortti: (otsikko, info) => info, ohje: () => "", prosenttina: x => String(x) });
            const tulos = [{ a: kirjattu, b: peli }, { b: peli }, {}].map(seurantaKortti);""")
        self.assertIn("(1/1)", uusi)
        self.assertNotIn("Vanhat vihjeet", uusi)
        self.assertIn("Vanhat vihjeet", vanhat)
        self.assertIn("(1/2)", vanhat)
        self.assertIn("ei vielä ratkaistuja", ei)
        kirjattu, tyhja, vanha = ennen
        self.assertEqual({nimi: r["n"] for nimi, r in kirjattu.items()},
                         {"Varmat value": 1, "Piste 1+": 1, "Kaikki vihjeet": 1, "Vain ⚠-vihjeet": 1})
        self.assertEqual(tyhja, {})
        self.assertEqual({nimi: (r["n"], r["osui"]) for nimi, r in vanha.items()}, {"Vanhat (malli ja markkina)": (2, 1)})

    def test_vihjepaatos_on_sama_kuin_pythonissa(self):
        nhl_vedot = [t for t in nhl_pelaajamalli.VARJO_SARAKKEET if t not in pelaajamalli.VARMA_RAJA]
        vedot = [[avain, tn, kerroin] for avain in [*pelaajamalli.VARMA_RAJA, *nhl_vedot]
                 for tn in (0.05, 0.08, 0.15, 0.2, 0.25, 0.3, 0.35, 0.6) for kerroin in (1.7, 2.9, 3.5, 4.5, 6.0, 14.0, 25.0)]
        sivu = self.aja("pelaajaValinnat.sarja = 'NHL'; const tulos = " + json.dumps(vedot) + """.map(([avain, tn, kerroin]) =>
            tn * kerroin < 1 + vaadittuValue(avain, tn) ? null : vihjeLuokka(avain, tn));""")
        for (avain, tn, kerroin), luokka in zip(vedot, sivu):
            nhl = (nhl_pelaajamalli.MUUT_VARMA_RAJA, nhl_pelaajamalli.EI_VIHJEITA) if avain in nhl_vedot else ()
            paatos = pelaajamalli.vihjepaatokset([{"id": 1, "tn": {avain: tn}}], {"1": {avain: [kerroin, None]}}, {}, *nhl)
            self.assertEqual(paatos, {"1": {avain: [luokka, False]}} if luokka else {}, (avain, tn, kerroin))
        self.assertEqual({"varma", "iso", None}, set(sivu))
        self.assertEqual(self.aja("const tulos = VIHJE_RISTIRIITA;"), pelaajamalli.VIHJE_RISTIRIITA)

    def test_nhl_laukaukset_ja_ylivoimapisteet_mukana_seurannassa(self):
        ryhmat, valit, liiga = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const peli = { tulokset: [[1, 0, 0, 3, 0]], sarakkeet: ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2", "laukaukset_3", "yvpisteet_1"],
                           ennusteet: [[1, 0.1, 0.1, 0.2, 0.05, 0.6, 0.35]],
                           kertoimet: { 1: { laukaukset_3: [2.0, null], yvpisteet_1: [4.0, null], pisteet_1: [2.0, null] } },
                           vihjeet: { 1: { laukaukset_3: ["varma", false], yvpisteet_1: ["varma", false] } } };
            const n = o => Object.fromEntries(Object.entries(o).map(([k, r]) => [k, [r.n, r.osui]]));
            const lokerot = v => Object.fromEntries(Object.entries(v.valit).map(([k, l]) => [k, l.reduce((s, x) => s + x.osui, 0)]));
            const nhl = lokerot(laskeKalibraatio({ a: peli }));
            pelaajaValinnat.sarja = "Liiga";
            const tulos = [n(laskeSeuranta({ a: peli })), nhl, Object.keys(laskeKalibraatio({}).valit)];""")
        self.assertEqual(ryhmat, {"Varmat value": [2, 1], "Laukaus 3+": [1, 1], "Ylivoimapiste 1+": [1, 0], "Kaikki vihjeet": [2, 1],
                                  "Ilman ⚠-vihjeitä": [2, 1]})
        self.assertEqual({k: v for k, v in valit.items() if v}, {"laukaukset_3": 1})
        self.assertEqual(liiga, pelaajatulokset.PERUS_SARAKKEET)
        self.assertEqual(self.aja("const tulos = EI_VIHJEITA;"), list(nhl_pelaajamalli.EI_VIHJEITA))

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
        self.assertEqual(tulokset, [[0, "pois", "pois"], [0, "pois", "pois"], [3, "haetaan", "haetaan"],
                                    [3, "haetaan", "haetaan"]])

    def test_nhl_epicbet_ja_coolbet_kuten_liigassa(self):
        # Sarjanumero luetaan kirjanmerkin tekstistä, ja sen jälkeen NHL:n EpicBet-hinnat haetaan kuten Liigassa.
        # Coolbet liitetään samasta kentästä. Tunnistamaton markkina näkyy nimellä, eikä hintaa arvata.
        tulos = self.aja("""
            const muisti = {};
            globalThis.localStorage = { getItem: a => muisti[a] ?? null, setItem: (a, x) => { muisti[a] = x; } };
            pelaajaValinnat.sarja = "NHL";
            Object.assign(ottelu, { alkaa: new Date(Date.now() + 5 * 3600000).toISOString(), ennakko: true,
              koti: "New York Rangers", vieras: "Boston Bruins" });
            Object.assign(pelaajaData.ennusteet, { sarja: "NHL", kertoimet_kaytossa: true, hinnat: {} });
            pelaajaData.muut = tyhjatMuut("NHL");
            const alkutila = yhtionTila("EpicBet", pelaajaData.muut.EpicBet, 0);
            naytaYhtiot = naytaOttelut = () => {};
            const pyynnot = [];
            const mk = (id, line, playerName = "Meikäläinen Matti") => ({ id, line, playerName, outcomes: [{ id: id * 10 }] });
            const alku5min = new Date(Date.parse(ottelu.alkaa) + 300000).toISOString();
            haeJson = async osoite => {
              const syote = JSON.parse(decodeURIComponent(osoite.split("input=")[1]));
              pyynnot.push(osoite.split("?")[0].split(".").pop() + (syote.leagueCategoryId || ""));
              return { result: { data: osoite.includes("getFoByLeague")
                ? { matches: syote.leagueCategoryId === 77 ? [
                    { id: 1, homeTeamName: "NY Rangers", awayTeamName: "Boston Bruins", startDate: alku5min, hasPlayersMarkets: true },
                    { id: 2, homeTeamName: "Outo Joukkue", awayTeamName: "Vegas Golden Knights", startDate: alku5min }]
                  : [{ id: 3, homeTeamName: "Ilves", awayTeamName: "Tappara", startDate: alku5min }] }
                : osoite.includes("getSidebets") ? { marketGroups: [
                    { name: "Pelaajan Syötöt", markets: [mk(1, 0.5)] },
                    { name: "Pelaajan laukaukset maalia kohti", markets: [mk(2, 2.5)] },
                    { name: "Pelaajan Blokkaukset", markets: [mk(3, 1.5)] }] }
                : [10, 20, 30].map(outcomeId => ({ outcomeId, status: "open", value: 2.5 })) } };
            };
            const coolbet = JSON.stringify({ yhtio: "Coolbet", versio: 2, haettu: new Date().toISOString(),
              markkinat: ["Laukaukset maalia kohti Yli/Alle 2.5", "Taklaukset Yli/Alle 1.5"],
              ottelut: [{ koti: "New York Rangers", vieras: "Boston Bruins", alkaa: ottelu.alkaa,
                          vedot: [["Matti Meikäläinen", 0, null, [["OVER", 2.2], ["UNDER", 1.65]]], ["Matti Meikäläinen", 1, null, [["OVER", 2], ["UNDER", 1.7]]]] }] });
            console.log = (alkuperainen => () => (async () => {
              const virhe = await liitaTeksti("5").catch(v => v.message);
              const itse = await liitaTeksti("javascript:(async()%20=>%20{})()").catch(v => v.message);
              const viesti = await liitaTeksti('{"yhtio":"EpicBet","sarjat":[2419,77]}');
              const liitetty = await liitaTeksti(coolbet);
              const yhtiot = a => kaikkiKertoimet(ottelu, pelaaja, a).map(k => [k.yhtio, k.kerroin]);
              const ennen = [yhtiot("syotot_1"), yhtiot("laukaukset_3")];
              vahvistaSaanto("EpicBet_laukaukset", true);
              vahvistaSaanto("Coolbet_laukaukset", true);
              alkuperainen(JSON.stringify([alkutila, itse, virhe, viesti, liitetty, pyynnot, ennen, yhtiot("laukaukset_3"),
                yhtioidenHuomautukset(), epicbetSarja("NHL"), tyhjatMuut("NHL").EpicBet.tila]));
            })())(console.log);
            const tulos = null;""")
        alkutila, itse, virhe, viesti, liitetty, pyynnot, ennen, jalkeen, huomautukset, numero, tila = tulos
        self.assertEqual(alkutila, "EpicBet: haetaan...")
        self.assertIn("Tämä on itse kirjanmerkki", itse)
        self.assertIn("ei löytynyt", virhe)                                  # sarja 5 ei ole NHL
        self.assertIn("77", viesti)
        self.assertEqual((numero, tila), (77, "haetaan"))
        self.assertEqual(liitetty, "Liitetty 1 pelaajaa.")
        self.assertEqual(pyynnot[:3], ["getFoByLeague5", "getFoByLeague2419", "getFoByLeague77"])
        self.assertEqual(ennen, [[["EpicBet", 2.5]], []])                    # laukausten sääntö on vahvistamatta
        self.assertEqual(jalkeen, [["EpicBet", 2.5], ["Coolbet", 2.2]])
        for teksti in ("Pelaajan Blokkaukset", "Taklaukset Yli/Alle 1.5", "Outo Joukkue – Vegas Golden Knights"):
            self.assertIn(teksti, huomautukset)

    def test_haettu_ja_itse_syotetty_nhl_hinta(self):
        # Uudempi voittaa. Vahvistamaton haettu hinta ei syrjäytä käyttäjän tarkistamaa
        tulos = self.aja("""
            pelaajaValinnat.sarja = "NHL";
            const nyt = Date.now(), hetki = min => new Date(nyt - min * 60000).toISOString();
            const y = pelaajaData.muut.EpicBet;
            const laske = (tyyppi, haettuMin, omaMin) => {
              y.haettu = hetki(haettuMin);
              y.kertoimet = { a: { "meikalainen matti": { [tyyppi]: { kerroin: 2, markkina: null, aika: hetki(haettuMin) } } } };
              lisaaNhlHinta({ aika: hetki(omaMin), yhtio: "EpicBet", ottelu: "a", alkaa: ottelu.alkaa, id: "1", tyyppi,
                              kerroin: 3, jatkoaika: true, voittolaukaukset: false });
              return kaikkiKertoimet(ottelu, pelaaja, tyyppi).map(k => k.kerroin).filter(k => k !== 1.9);
            };
            const tulos = [laske("pisteet_1", 10, 60), laske("pisteet_1", 60, 10), laske("laukaukset_3", 10, 60), laske("pisteet_1", 10, 200)];
            tulos.push(yhtionTila("EpicBet", Object.assign(y, { tila: "ok" }), 1));
            laske("pisteet_1", 10, 60);
            tulos.push(yhtionTila("EpicBet", y, 2));
            y.kertoimet.a["meikalainen matti"].pisteet_1.aika = hetki(181);
            poistaVanhatHinnat();
            tulos.push(Object.keys(y.kertoimet.a));
            // Kaksi pelaajaa samoilla nimen osilla: hintaa ei anneta kummallekaan
            ottelu.pelaajat = [pelaaja, { ...pelaaja, id: 2, nimi: "Meikäläinen Matti" }];
            tulos.push(etsiPelaajanKertoimet({ "matti meikalainen": { pisteet_1: { kerroin: 2 } } }, ottelu, pelaaja, "EpicBet"));""")
        self.assertEqual(tulos[:4], [[2], [3], [3], [2]])
        self.assertRegex(tulos[4], r"^EpicBet: 1 kerrointa, haettu [\d.:]+$")
        self.assertRegex(tulos[5], r"^EpicBet: 1 kerrointa, haettu [\d.:]+ · itse lisättyjä 1$")
        self.assertEqual(tulos[6:], [["id:1"], {}])

    def test_selaimen_hintahistoria_ei_tayta_muistia(self):
        pituus, uusin, vanhin = self.aja("""
            const kartta = {};
            for (let i = 0; i < 20000; i++) kartta["x".repeat(80) + i] = { alku: i, pisteet: [[i, 2]] };
            const jaljella = JSON.parse(seurantaTekstiksi(kartta));
            const tulos = [seurantaTekstiksi(kartta).length <= SEURANTA_MAX, "x".repeat(80) + 19999 in jaljella, "x".repeat(80) + 0 in jaljella];""")
        self.assertEqual((pituus, uusin, vanhin), (True, True, False))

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

    def test_epicbetin_nimen_vaaraton_lisays_kelpaa(self):
        # 26.12.2026: EpicBetiltä näkyi 0 kerrointa. Koko nimen vaatiminen hylkäsi nimet, jotka 21.12. koodi vielä tunnisti.
        nimet = ["Pelaajan Maalit (sis. jatkoaika)", "Pelaajan Pisteet - Yli/Alle", "Pelaajan syötöt yhteensä (sis. JA) 0,5",
                 "Pelaajan Maalit: 1+", "Pelaajan maalit: 1. erä 1+", "Pelaajan maalit (ei sis. jatkoaikaa)", "Pelaajan pisteet 1. erä yli/alle 0.5",
                 "Pelaajan pisteet (sis. jatkoaika ja voittolaukaukset)", "Pelaajan maalitilanteet"]
        tulos = self.aja("const tulos = " + json.dumps(nimet) + ".map(nimi => epicbetVetotyyppi(nimi, 0.5));")
        self.assertEqual(tulos, ["maalit_1", "pisteet_1", "syotot_1", "maalit_1"] + [None] * 5)

    def test_epicbetin_nhl_joukkueet(self):
        # EpicBetin ottelulista 26.12.2026. Loput kymmenen joukkuetta tavallisilla lyhenteillä
        lyhyet = """FLA Panthers, TB Lightning, NSH Predators, DET Red Wings, MIN Wild, WPG Jets, BOS Bruins, NY Islanders, BUF Sabres,
            NJ Devils, CAR Hurricanes, PIT Penguins, MTL Canadiens, TOR Maple Leafs, WAS Capitals, CLB Blue Jackets, LA Kings, UTA Mammoth,
            CGY Flames, VAN Canucks, SJ Sharks, VGS Golden Knights, ANA Ducks, CHI Blackhawks, COL Avalanche, DAL Stars, EDM Oilers,
            NY Rangers, OTT Senators, PHI Flyers, SEA Kraken, STL Blues"""
        lyhyet = [n.strip() for n in lyhyet.split(",")]
        koot = ["Florida Panthers", "Tampa Bay Lightning", "Nashville Predators", "Detroit Red Wings", "Minnesota Wild", "Winnipeg Jets",
                "Boston Bruins", "New York Islanders", "Buffalo Sabres", "New Jersey Devils", "Carolina Hurricanes", "Pittsburgh Penguins",
                "Montréal Canadiens", "Toronto Maple Leafs", "Washington Capitals", "Columbus Blue Jackets", "Los Angeles Kings",
                "Utah Mammoth", "Calgary Flames", "Vancouver Canucks", "San Jose Sharks", "Vegas Golden Knights", "Anaheim Ducks",
                "Chicago Blackhawks", "Colorado Avalanche", "Dallas Stars", "Edmonton Oilers", "New York Rangers", "Ottawa Senators",
                "Philadelphia Flyers", "Seattle Kraken", "St. Louis Blues"]
        osumat = self.aja("pelaajaValinnat.sarja = 'NHL'; const lyhyet = " + json.dumps(lyhyet) + ", koot = " + json.dumps(koot) + """;
            const tulos = [lyhyet.map(l => koot.filter(k => samaJoukkue(k, l))), koot.map(k => koot.filter(m => samaJoukkue(k, m))),
              ["SJ Barracuda", "Panthers", "Rangers", "Outo Panthers", ""].filter(n => koot.some(k => samaJoukkue(k, n))), epicbetSarja("NHL")];""")
        self.assertEqual(osumat, [[[k] for k in koot], [[k] for k in koot], [], 193])

    def test_epicbetin_oikea_vastaus(self):
        # Kentät ja nimet EpicBetin oikeasta vastauksesta 26.12.2026. Listan ensimmäinen "ottelu" on päivän erikoiskohde.
        kertoimet, tila = self.aja("""
            const mk = (id, nimi, line, playerName) => ({ id, marketGroupId: 542582, line, sequence: 0, playerName, playerId: 139510, teamName: null,
              lineRating: null, shouldHideSuspendedOdds: true, name: nimi, outcomes: [{ id: id + 1000, line: null, playerId: null, playerName: null, name: playerName }] });
            const ryhma = (nimi, id) => ({ id, viewType: "PlayerOutrightList", groups: [{ name: nimi.split(":")[0] }], name: nimi,
              markets: [mk(id * 10, nimi, 0.5, "Matti Meikäläinen"), mk(id * 10 + 1, nimi, 1.5, "Matti Meikäläinen")] });
            haeJson = async osoite => ({ result: { data: osoite.includes("getFoByLeague")
              ? { matches: [
                  { id: 2564210, homeTeamName: "Liiga", awayTeamName: "Päivän Erikoiset", startDate: "2999-12-26 14:58:00+00", hasPlayersMarkets: false },
                  { id: 1, homeTeamName: "Ilves", awayTeamName: "TPS", startDate: "2999-12-26 15:00:00+00", hasPlayersMarkets: true }] }
              : osoite.includes("getSidebets") ? { marketGroups: ["Pelaajan Maalit: 1+", "Pelaajan Pisteet: 1+", "Pelaajan syötöt: 1+"].map((n, i) => ryhma(n, i + 1)) }
              : [10, 11, 20, 21, 30, 31].map(id => ({ outcomeId: id + 1000, status: "open", value: id / 10 + 1 })) } });
            ottelu.alkaa = "2999-12-26T15:00:00Z";
            // Safari lukee vain ISO-muodon
            const lue = Date.parse;
            Date.parse = x => /^\d{4}-\d\d-\d\dT[\d:.]+(Z|[+-]\d\d:\d\d)$/.test(x) ? lue(x) : NaN;
            console.log = (alkuperainen => () => paivitaEpicBet().then(() => { const y = pelaajaData.muut.EpicBet; alkuperainen(JSON.stringify(
              [Object.fromEntries(Object.entries(y.kertoimet.a["matti meikalainen"]).map(([a, k]) => [a, k.kerroin])), [y.syy, y.nayte, y.ohitetut]])); }))(console.log);
            const tulos = null;""")
        self.assertEqual(kertoimet, {"maalit_1": 2, "maalit_2": 2.1, "pisteet_1": 3, "pisteet_2": 3.1, "syotot_1": 4, "syotot_2": 4.1})
        self.assertEqual(tila, ["", None, []])

    def test_epicbetin_hinta_paatyy_vihjeeseen(self):
        vihjeet = self.aja("""
            haeJson = async osoite => ({ result: { data: osoite.includes("getFoByLeague")
              ? { matches: [{ id: 1, homeTeamName: "Ilves", awayTeamName: "TPS", startDate: ottelu.alkaa, hasPlayersMarkets: true }] }
              : osoite.includes("getSidebets") ? { marketGroups: [{ name: "Pelaajan Pisteet (sis. jatkoaika)",
                  markets: [{ id: 1, line: 0.5, playerName: "Meikäläinen Matti", outcomes: [{ id: 10 }] }] }] }
              : [{ outcomeId: 10, status: "open", value: 2.6 }] } });
            paivitaVeikkaus = async () => {};
            naytaYhtiot = naytaOttelut = () => {};
            globalThis.localStorage = { getItem: () => null, setItem() {} };
            console.log = (alkuperainen => () => paivitaMuut().then(() => alkuperainen(JSON.stringify(
              [laskeVihjeet().length, pelaajanKerroin(ottelu, pelaaja, "pisteet_1")]))))(console.log);
            const tulos = null;""")
        self.assertEqual(vihjeet[0], 1)
        self.assertEqual((vihjeet[1]["lahde"], vihjeet[1]["kerroin"]), ("EpicBet", 2.6))

    def test_epicbetin_nolla_kertoo_syyn(self):
        # Pelkkä "0 kerrointa, haettu 14.33" ei kertonut, epäonnistuiko haku vai puuttuivatko vedot
        rivit = self.aja("""
            console.warn = () => {};
            const pian = new Date(Date.now() + 2 * 3600000).toISOString(), myohemmin = new Date(Date.now() + 60 * 3600000).toISOString();
            const ryhma = name => ({ name, markets: [{ id: 1, line: 0.5, playerName: "Matti Meikäläinen", outcomes: [{ id: 10 }] }] });
            const kokeet = [
              { ryhmat: [ryhma("Pelaajan Pisteet (sis. jatkoaika)")] },
              { ryhmat: [ryhma("Pelaajan Pisteet")], lippu: false },
              { ryhmat: [ryhma("Pelaajan <b>Uusi</b>")] },
              { ryhmat: [] },
              { ryhmat: [], lippu: false, alkaa: myohemmin },
              { ryhmat: [ryhma("Pelaajan Pisteet")], status: "suspended" },
              { ryhmat: [{ name: "1X2 (60min)", markets: [{ id: 1, outcomes: [{ id: 10 }] }] }] },
              { ryhmat: [{ name: "Pelaajan Pisteet", markets: [{ id: 1, line: 0.5, outcomes: [{ id: 10 }] }] }] },
              { ryhmat: null },
              { koti: "Tuntematon", alkaa: new Date(Date.now() - 60000).toISOString() },
              { koti: "Tuntematon" },
              { lista: [] },
              { lista: null }];
            const ajaKoe = async k => {
              ottelu.alkaa = k.alkaa || pian;
              haeJson = async osoite => {
                if (osoite.includes("getSidebets") && k.ryhmat === null) throw new Error("Failed to fetch");
                return { result: { data: osoite.includes("getFoByLeague")
                  ? { matches: "lista" in k ? k.lista : [{ id: 1, homeTeamName: k.koti || "Ilves", awayTeamName: "TPS", startDate: ottelu.alkaa,
                                                           hasPlayersMarkets: k.lippu ?? true }] }
                  : osoite.includes("getSidebets") ? { marketGroups: k.ryhmat }
                  : [{ outcomeId: 10, status: k.status || "open", value: 2.5 }] } };
              };
              pelaajaData.muut = tyhjatMuut("Liiga");
              await paivitaMuut();
              const y = pelaajaData.muut.EpicBet;
              return [yhtionTila("EpicBet", y, kertoimiaYhteensa(y.kertoimet)), !!y.nayte];
            };
            naytaYhtiot = naytaOttelut = () => {};
            paivitaVeikkaus = async () => {};
            globalThis.localStorage = { getItem: () => null, setItem() {} };
            console.log = (alkuperainen => () => (async () => {
              const rivit = [];
              for (const k of kokeet) rivit.push(await ajaKoe(k));
              alkuperainen(JSON.stringify(rivit));
            })())(console.log);
            const tulos = null;""")
        for (teksti, nayte), odotettu in zip(rivit, [
                ("1 kerrointa", False), ("1 kerrointa", False), ("nimet: Pelaajan &lt;b&gt;Uusi", True), ("ei antanut pelaajavetoja", True),
                ("ei ole vielä avannut", False), ("tila: suspended", True),
                ("ei ole vielä avannut pelaajavetoja, vain joukkuevedot (1 ottelua)", False),       # käyttäjän viesti 27.12.2026
                ("ei tunnista niitä", True),                                                        # pelaajan nimi puuttuu: muoto on muuttunut
                ("ei saatu (pelaajavetojen haku epäonnistui: Failed to fetch", True), ("ottelulista oli tyhjä", True),                  # alkanutta ottelua ei lasketa
                ("yksikään ei ole ennusteissa (esim. Tuntematon – TPS)", True), ("ottelulista oli tyhjä", True), ("muoto on muuttunut", False)],
                strict=True):
            with self.subTest(odotettu[0]):
                self.assertIn(odotettu[0], teksti)
                self.assertEqual(nayte, odotettu[1])

    def test_epicbetin_markkinan_koko_nimi_tasmaa(self):
        nimet = ["Pelaajan Maalit", "Pelaajan Pisteet", "Pelaajan syötöt", "PELAAJAN MAALIT", "Pelaajan maalit 1. erä",
                 "Pelaajan pisteet ylivoimalla", "Pelaajan Maalit (varsinainen peliaika)", "Pelaajan maalit ja syötöt",
                 "Joukkueen maalit", "", None]
        tulos = self.aja("const tulos = " + json.dumps(nimet) + ".map(nimi => epicbetVetotyyppi(nimi, 0.5));")
        self.assertEqual(tulos, ["maalit_1", "pisteet_1", "syotot_1", "maalit_1"] + [None] * 7)

    def test_vahvistamaton_jatkoaikasaanto_ei_ole_ev_vertailussa(self):
        vahvistamatta, kuva, tila, vahvistettu, vahvistettu_kuva = self.aja("""
            JATKOAIKA_MUKAAN.Coolbet = null;                              // kuin sääntöä ei tiedettäisi
            aseta(1.9, 0.5);
            const tieto = kerroin => ({ a: { "matti meikalainen": { pisteet_1: { kerroin, markkina: null } } } });
            const haettu = new Date().toISOString();
            Object.assign(pelaajaData.muut.Veikkaus, { tila: "ok", kertoimet: tieto(1.95), haettu });
            Object.assign(pelaajaData.muut.Coolbet, { tila: "ok", kertoimet: tieto(3), haettu });
            const laske = () => [laskeVihjeet().length, pelaajanKerroin(ottelu, pelaaja, "pisteet_1").lahde,
                                 kerroinSarakkeet(ottelu, pelaaja, "pisteet_1").yhtioSolut];
            const ennen = laske();
            const kuva = teeKerroinkuvat(["a"])[0].kuva;
            const tila = yhtionTila("Coolbet", pelaajaData.muut.Coolbet, 1);
            const muisti = {};
            globalThis.localStorage = { getItem: a => muisti[a] ?? null, setItem: (a, x) => { muisti[a] = x; } };
            vahvistaSaanto("Coolbet", true);
            const jalkeen = laske();
            const vahvistettuKuva = teeKerroinkuvat(["a"])[0].kuva;
            vahvistaSaanto("Coolbet_laukaukset", true);
            vahvistaSaanto("Coolbet", false);
            if (laske()[0] !== ennen[0] || !saantoVahvistettu("Coolbet_laukaukset") || saantoVahvistettu("Coolbet")) throw Error("peruutus");
            const tulos = [ennen, kuva, tila, jalkeen, vahvistettuKuva];""")
        self.assertEqual(vahvistamatta[:2], [0, "Veikkaus"])
        self.assertIn("(3,00)", vahvistamatta[2])                 # hinta näkyy, mutta ei vertailussa
        self.assertIn("ei mukana vertailussa", vahvistamatta[2])
        self.assertEqual((kuva["ja"], kuva["ja_vahvistettu"]), (None, False))
        # Käyttäjän vahvistama kuva kelpaa myös uutistarkistukseen, vanha oletus ei
        with mock.patch.dict(pelaajakertoimet.JATKOAIKA_MUKAAN, {"Coolbet": None}):
            self.assertFalse(pelaajakertoimet.jatkoaika_mukana(kuva))
            self.assertTrue(pelaajakertoimet.jatkoaika_mukana(vahvistettu_kuva))
            self.assertFalse(pelaajakertoimet.jatkoaika_mukana({"yhtio": "Coolbet", "ja": True}))
        self.assertIn("jatkoaikasääntöä ei ole vahvistettu", tila)
        self.assertEqual(vahvistettu[:2], [1, "Coolbet"])
        self.assertNotIn("(3,00)", vahvistettu[2])
        self.assertEqual(self.aja("const tulos = JATKOAIKA_MUKAAN;"), pelaajakertoimet.JATKOAIKA_MUKAAN)
        # EpicBetin säännön käyttäjä vahvisti 24.12.2026: maalit, syötöt ja pisteet, ei laukauksia
        self.assertTrue(pelaajakertoimet.jatkoaika_mukana({"yhtio": "EpicBet", "ja": True}))
        self.assertEqual(self.aja("""const tulos = ["maalit_1", "syotot_2", "pisteet_3", "laukaukset_3"].map(
            a => jatkoaikaVahvistettu("EpicBet", a));"""), [True, True, True, False])

    def test_coolbet_on_vertailussa_kuten_epicbet(self):
        # Käyttäjä 26.12.2026: suurempi Coolbet-kerroin näytetään parhaana samalla tavalla kuin EpicBetin. Luvut hänen kuvastaan.
        for sarja in ("Liiga", "NHL"):
            paras, solut, epic, vihjeet = self.aja("pelaajaValinnat.sarja = " + json.dumps(sarja) + """;
                const tieto = kerroin => ({ a: { "matti meikalainen": { pisteet_1: { kerroin, markkina: null } } } });
                const haettu = new Date().toISOString(), aseta2 = (yhtio, kerroin) => Object.assign(pelaajaData.muut[yhtio], { tila: "ok", kertoimet: tieto(kerroin), haettu });
                aseta(1.83, 0.5);
                aseta2("Veikkaus", 1.68); aseta2("EpicBet", 1.92); aseta2("Coolbet", 1.93);
                const p = () => { const k = pelaajanKerroin(ottelu, pelaaja, "pisteet_1"); return [k.lahde, k.kerroin]; };
                const paras = p(), solut = kerroinSarakkeet(ottelu, pelaaja, "pisteet_1").yhtioSolut;
                aseta2("EpicBet", 1.94);
                const epic = p();
                aseta2("Coolbet", 2.6);
                const tulos = [paras, solut, epic, laskeVihjeet().map(v => (v.kerroin || v.paras || v).lahde || v.lahde || JSON.stringify(v).includes("Coolbet"))];""")
            self.assertEqual((paras, epic), (["Coolbet", 1.93], ["EpicBet", 1.94]))
            self.assertIn("1,93", solut)
            self.assertNotIn("(1,93)", solut)
            self.assertEqual(len(vihjeet), 1)
            self.assertTrue(vihjeet[0])

    def test_epicbetin_saantoa_ei_yleisteta_markkinasta_toiseen(self):
        kertoimet, ohitetut, yhtiot = self.aja("""
            const varoitukset = [];
            console.warn = (...osat) => varoitukset.push(osat.join(" "));
            const mk = (id, line) => ({ id, line, playerName: "Matti Meikäläinen", outcomes: [{ id: id * 10 }] });
            haeJson = async osoite => ({ result: { data: osoite.includes("getFoByLeague")
              ? { matches: [{ id: 1, homeTeamName: "Ilves", awayTeamName: "TPS", startDate: ottelu.alkaa, hasPlayersMarkets: true }] }
              : osoite.includes("getSidebets") ? { marketGroups: [
                  { name: "Pelaajan Maalit (varsinainen peliaika)", markets: [mk(1, 0.5)] },
                  { name: "Pelaajan Pisteet", markets: [mk(2, 0.5)] }] }
              : [{ outcomeId: 10, status: "open", value: 4 }, { outcomeId: 20, status: "open", value: 2 }] } });
            pelaajaData.muut.EpicBet.haettu = new Date().toISOString();       // paivitaMuut asettaa haun jälkeen
            console.log = (alkuperainen => () => paivitaEpicBet().then(() => alkuperainen(JSON.stringify(
              [pelaajaData.muut.EpicBet.kertoimet.a, varoitukset,
               kaikkiKertoimet(ottelu, pelaaja, "pisteet_1").map(k => k.yhtio)]))))(console.log);
            const tulos = null;""")
        self.assertEqual(yhtiot, ["Unibet", "EpicBet"])           # pistevedon sääntö ei muuttunut
        kertoimet["matti meikalainen"]["pisteet_1"].pop("aika")
        self.assertEqual(kertoimet, {"matti meikalainen": {"pisteet_1": {"kerroin": 2, "markkina": None}}})
        self.assertIn("varsinainen peliaika", ohitetut[0])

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

    def test_vedon_tallennus_lahettaa_vain_kirjatun_kertoimen(self):
        # Muut käsin syötetyt kertoimet lähtevät vain painikkeella "Tallenna kerroinkuva"
        veto, painike, toinen = self.aja("""
            pelaaja.tn = { pisteet_1: 0.5, maalit_1: 0.3 };
            const kaveri = { ...pelaaja, id: 2, nimi: "Teppo Testaaja" };
            ottelu.pelaajat.push(kaveri);
            asetaOmaKerroin(kerroinAvain(1, "pisteet_1", ottelu), "2,6");
            asetaOmaKerroin(kerroinAvain(1, "maalit_1", ottelu), "3,6");
            asetaOmaKerroin(kerroinAvain(2, "pisteet_1", ottelu), "2,2");
            const tallenna = async tyyppi => {
              const rivi = { dataset: { avain: "a", id: "1", tyyppi }, querySelector: () => ({ value: "2,6" }) };
              const solu = { innerHTML: "", querySelector: () => ({ addEventListener() {} }) };
              const lomake = { panos: { value: "1" }, yhtio: { value: "Muu" }, querySelector: () => ({}), querySelectorAll: () => [],
                               closest: () => ({ previousElementSibling: rivi, querySelector: () => solu }) };
              kuvat.length = 0;
              await tallennaLomake(lomake);
              return kuvat.map(k => k.kuva.kertoimet);
            };
            const kuvat = [];
            naytaKopioitava = () => {};
            lisaaKuviin = (kaikki, uudet) => { kuvat.push(...uudet); return uudet.length; };
            console.log = (alkuperainen => async () => {
              const veto = await tallenna("pisteet_1");
              const toinen = await tallenna("syotot_1");          // kertoimella ei ole syöttöaikaa: ei kuvaa
              kuvat.length = 0;
              await tallennaKerroinkuvat(["a"]);
              alkuperainen(JSON.stringify([veto, kuvat.map(k => k.kuva.kertoimet), toinen]));
            })(console.log);
            const tulos = null;""")
        self.assertEqual(veto, [{"1": {"pisteet_1": [2.6, None]}}])
        self.assertEqual(painike, [{"1": {"pisteet_1": [2.6, None], "maalit_1": [3.6, None]}, "2": {"pisteet_1": [2.2, None]}}])
        self.assertEqual(toinen, [])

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

    def test_analyysin_tiivistelma_nakyy(self):
        html = self.aja("""
            pelaajaData.analyysit = { a: { seurattava: 0, kohteet: { "1|pisteet_1": [{ kirjattu: "2026-12-23T12:00:00+00:00",
              kerroin: 2.1, yhtio: "Veikkaus", uutiset: [], uutisvirheet: [], tekoaly: {},
              tiivistelma: { faktat: ["Fakta <b>1"], tulkinnat: ["Tulkinta 1"], epavarmuudet: [] } }] } } };
            const tulos = uutisanalyysiHtml(ottelu, pelaaja, "pisteet_1");""")
        self.assertIn("<b>Faktat</b></p><div>• Fakta &lt;b&gt;1</div>", html)
        self.assertLess(html.index("Fakta &lt;"), html.index("Tulkinta 1"))
        self.assertNotIn("Epävarmaa", html)                  # tyhjää osiota ei näytetä

    def test_kerroinkuvaan_tallentuu_hakuaika(self):
        kuva, hakuvirhe = self.aja("""
            pelaajaData.kambiHaettu = "2026-12-23T08:00:00.000Z";
            Object.assign(pelaajaData.muut.EpicBet, { haettu: "2026-12-23T09:00:00.000Z",
              kertoimet: { a: { "matti meikalainen": { pisteet_1: { kerroin: 2, markkina: null } } } } });
            pelaajaData.kambi = {};
            const hakuvirhe = teeKerroinkuvat(["a"])[0].kuva;
            pelaajaData.kambi = { a: {} };
            const tulos = [teeKerroinkuvat(["a"])[0].kuva, hakuvirhe];""")
        self.assertEqual((kuva["haettu"], kuva["kambi_haettu"]), ("2026-12-23T09:00:00.000Z", "2026-12-23T08:00:00.000Z"))
        # Jos ottelun Kambi-haku epäonnistui, kuva ei väitä, ettei Kambilla ole vetoja
        self.assertNotIn("kambi_haettu", hakuvirhe)

    def test_tulevaisuuteen_paivatty_coolbet_hylataan(self):
        viestit = self.aja("""
            const tulos = [1, -1, -4].map(tuntia => {
              const haettu = new Date(Date.now() + tuntia * 3600000).toISOString();
              try { kaytaCoolbet(JSON.stringify({ yhtio: "Coolbet", versio: 2, haettu, ottelut: [] })); return "ok"; }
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
        self.assertNotIn("Faktat", html)                 # vanhassa analyysissä ei ole tiivistelmää
        self.assertIn("Tekoälyt ovat eri mieltä", html)
        self.assertIn("ristiriitaisia tietoja, julkaisuaika puuttuu", html)
        self.assertIn("Tulosseurannassa on ensimmäinen analyysi", html)
        self.assertNotIn("7,77", html)
        self.assertEqual(tn, 0.5)
        for virhe in ("<b>Matti sivussa", "<i>Uutinen", "javascript:", "undefined", "NaN", "null"):
            self.assertNotIn(virhe, html)


@unittest.skipUnless(NODE, "Node puuttuu")
class RakenneTesti(unittest.TestCase):
    """index.html: jokainen välilehden osa näkyy jostakin napista, ja koodin käyttämät tunnisteet ovat sivulla."""
    def setUp(self):
        with open(os.path.join(KANSIO, "index.html"), encoding="utf-8") as tiedosto:
            self.sivu = tiedosto.read()

    def test_jokaisella_osalla_on_nappi_ja_sisalto(self):
        nakymat = re.split(r'<div id="nakyma-(?=\w)', self.sivu)[1:]
        self.assertEqual([n.split('"')[0] for n in nakymat], ["vedot", "pelaajat", "yhdistelmat", "varmat", "statsit"])
        for nakyma in nakymat:
            napit = re.findall(r'data-osio="([^"]+)"', nakyma)
            osat = {osa for arvo in re.findall(r'data-osiossa="([^"]+)"', nakyma) for osa in arvo.split()}
            self.assertEqual(set(napit), osat, nakyma[:30])
            self.assertEqual(len(napit), len(set(napit)))

    def test_tunnisteet_ovat_yksilollisia_ja_tiedostot_olemassa(self):
        tunnisteet = re.findall(r'\bid="([^"]+)"', self.sivu)
        self.assertEqual(len(tunnisteet), len(set(tunnisteet)))
        for nimi in re.findall(r'(?:src|href)="([\w]+\.(?:js|css))\?v=\d+"', self.sivu):
            self.assertTrue(os.path.exists(os.path.join(KANSIO, nimi)), nimi)
        with open(os.path.join(KANSIO, "ulkoasu.js"), encoding="utf-8") as tiedosto:
            for tunniste in re.findall(r'getElementById\("([^"]+)"\)', tiedosto.read()):
                self.assertIn(tunniste, tunnisteet)


class KirjanmerkkiTesti(unittest.TestCase):
    def aja(self, markkinat, sivu="www.coolbet.com", haut=(), polku="/fi", alku=""):
        # Koko kirjanmerkki ajetaan valeselaimessa. markkinat = [(markkinan nimi, pelaaja)], jokaisella
        # yli 2,00 ja alle 1,70. haut = osoitteet, joita avattu sivu on itse hakenut. Kategoria 99 on NHL.
        # -> (näytetty viesti). Vietävä teksti jää kenttään self.leike ja avattu osoite kenttään self.osoite
        with open(os.path.join(KANSIO, "coolbet_kirjanmerkki.js"), encoding="utf-8") as tiedosto:
            koodi = tiedosto.read()
        sivuvedot = {"markets": [{"name": "", "markets": [
            {"id": i, "market_type_name": nimi, "player_names": [pelaaja],
             "outcomes": [{"id": i * 10 + 1, "result_key": "over"}, {"id": i * 10 + 2, "result_key": "under"}]}
            for i, (nimi, pelaaja) in enumerate(markkinat, 1)]}]}
        hinnat = {str(i * 10 + j): {"value": arvo, "status": "OPEN"}
                  for i in range(1, len(markkinat) + 1) for j, arvo in ((1, 2.0), (2, 1.7))}
        lista = {"categories": [{"matches": [{"id": 5, "home_team_name": "Ilves", "away_team_name": "TPS",
                                              "match_start": "2999-01-01T00:00:00Z"}]}]}
        nhl = {"categories": [{"matches": [
            {"id": 6, "home_team_name": "Calgary Flames", "away_team_name": "Dallas Stars", "match_start": "2020-01-01T00:00:00Z"},
            {"id": 7, "home_team_name": "Dallas Stars", "away_team_name": "Calgary Flames", "match_start": "2999-01-01T00:00:00Z"}]}]}
        ajo = subprocess.run([NODE, "-"], input=alku + """
            const viestit = [];
            let leike = null;
            const aseta = (nimi, arvo) => Object.defineProperty(globalThis, nimi, { value: arvo, configurable: true });
            aseta("location", { hostname: """ + json.dumps(sivu) + """, href: """ + json.dumps("https://" + sivu + polku) + """ });
            const alussa = location.href;
            aseta("performance", { getEntriesByType: () => """ + json.dumps([{"name": h} for h in haut]) + """ });
            const muisti = {};
            aseta("localStorage", { getItem: a => muisti[a] ?? null, setItem: (a, x) => { muisti[a] = x; } });
            aseta("document", { createElement: () => ({ style: {}, remove: () => {}, appendChild: () => {} }),
                                body: { appendChild: laatikko => viestit.push(laatikko.textContent) } });
            aseta("navigator", { clipboard: { writeText: async teksti => { leike = JSON.parse(teksti); } } });
            aseta("setTimeout", () => {});
            aseta("fetch", async osoite => ({ ok: true, json: async () => osoite.includes("fo-category") ? """ +
            "(osoite.includes(\"categoryId=99&\") ? " + json.dumps(nhl) + " : " + json.dumps(lista) + ") : osoite.includes(\"sidebets\") ? " + json.dumps(sivuvedot) + " : " + json.dumps(hinnat) +
            " }));\n(async () => { await " + koodi.strip() +
            """
            const osa = location.href === alussa ? null : location.href.split("#coolbet=")[1], raaka = osa && Buffer.from(osa.slice(1), "base64url");
            if (osa) leike = JSON.parse(osa[0] === "z" ? require("zlib").gunzipSync(raaka) : raaka);
            console.log(JSON.stringify([leike, viestit, muisti, osa && location.href])); })();""",
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        self.leike, viestit, self.muisti, self.osoite = json.loads(ajo.stdout)
        return viestit[-1]

    def tulkitse(self, leike, sarja="Liiga"):
        # Kopioitu teksti sivun tulkintaan -> ({(pelaaja, tyyppi): kerroin}, yhtiön tiedot)
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        ajo = subprocess.run([NODE, "-"], input=sivu + """
            pelaajaValinnat.sarja = """ + json.dumps(sarja) + """;
            pelaajaData.ennusteet = { ottelut: [{ avain: "a", koti: "Ilves", vieras: "TPS", alkaa: "2999-01-01T00:00:00Z", pelaajat: [] }] };
            const pelaajia = kaytaCoolbet(JSON.stringify(""" + json.dumps(leike) + """)), y = pelaajaData.muut.Coolbet;
            console.log(JSON.stringify([y.kertoimet.a || {}, { pelaajia, syy: y.syy, nayte: y.nayte, ohitetut: y.ohitetut }]));""",
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        kertoimet, tiedot = json.loads(ajo.stdout)
        return {(p, t): k["kerroin"] for p, vedot in kertoimet.items() for t, k in vedot.items()}, tiedot

    def test_kopioitu_veto_tulkitaan_sivulla(self):
        oikeat = [("Pisteet Yli/Alle 0.5", "A", "pisteet_1"), ("Syöttöpisteet Yli/Alle 1.5", "B", "syotot_2"),
                  ("Maalit Yli/Alle 0.5", "C", "maalit_1"), ("Tekee / Ei tee maalia", "D", "maalit_1"),
                  ("Matti Meikäläinen Pisteet Yli/Alle 1.5", "Matti Meikäläinen", "pisteet_2"),
                  ("Pelaajan pisteet yli/alle 0.5", "F", "pisteet_1"), ("Pelaajan Maalit: 1+", "G", "maalit_1"),
                  ("Pelaajan Pisteet: 2+", "H", "pisteet_2"), ("Pelaajan syötöt (sis. jatkoaika) 0,5", "I", "syotot_1")]
        vaarat = ["Ylivoimamaalit Yli/Alle 0.5", "Pisteet ylivoimalla Yli/Alle 0.5", "1. erän Pisteet Yli/Alle 0.5",
                  "Pisteet Yli/Alle 0.5 (varsinainen peliaika)", "Maalit ja syöttöpisteet Yli/Alle 0.5",
                  "Joukkueen Maalit Yli/Alle 0.5", "Tekee / Ei tee maalia 1. erässä", "Tekee / Ei tee maalia ylivoimalla",
                  "Pisteet Yli/Alle 1", "Pisteet", "Toinen Pelaaja Pisteet Yli/Alle 0.5", "Laukaukset Yli/Alle 2.5",
                  "Blokatut laukaukset Yli/Alle 1.5"]
        self.assertIn("Haettu 10 pelaajan hinnat", self.aja([o[:2] for o in oikeat] + [(nimi, "X") for nimi in vaarat]))
        kertoimet, tiedot = self.tulkitse(self.leike | {"haettu": datetime.now(timezone.utc).isoformat()})
        self.assertEqual(kertoimet, {(p.lower().replace("ä", "a"), tyyppi): 2.0 for _, p, tyyppi in oikeat})
        self.assertEqual((tiedot["ohitetut"], tiedot["syy"], tiedot["nayte"]), (vaarat, "", None))

    def test_coolbetin_oikeat_nimet(self):
        # Käyttäjän Coolbetistä 26.12.2026. Laukausten raja ei ole nimessä vaan omassa kentässä.
        nimet = {"[player] Pisteet Yli/Alle 0.5": "pisteet_1", "[player] Pisteet Yli/Alle 1.5": "pisteet_2",
                 "[player] Pisteet Yli/Alle 2.5": "pisteet_3", "Tekee / Ei tee maalia: [player] ": "maalit_1",
                 "[player] Maalit Yli/Alle 1.5": "maalit_2", "[player] Maalit Yli/Alle 2.5": None, "Ensimmäisen maalin tekijä": None,
                 "[player] Syöttöpisteet Yli/Alle 0.5": "syotot_1", "[player] Syöttöpisteet Yli/Alle 1.5": "syotot_2",
                 "[player] Syöttöpisteet Yli/Alle 2.5": "syotot_3", "[player] Laukaukset maalia kohti Yli/Alle": None}
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        ajo = subprocess.run([NODE, "-"], input=sivu + "const nimet = " + json.dumps(list(nimet)) + """;
            const tulkinta = (sarja, raja) => { pelaajaValinnat.sarja = sarja; return nimet.map(n => coolbetVetotyyppi(n, raja, "Matti Meikäläinen")); };
            console.log(JSON.stringify([tulkinta("NHL", null), tulkinta("Liiga", null), tulkinta("NHL", 2.5).at(-1), pelaajavetoTyypit()]));""",
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        nhl, liiga, laukaukset, _ = json.loads(ajo.stdout)
        self.assertEqual(nhl[:4] + nhl[6:9], [t for t in nimet.values()][:4] + [t for t in nimet.values()][6:9])
        self.assertEqual(liiga, [t if t and not t.endswith("_3") else None for t in nimet.values()])
        self.assertEqual((nhl[4], nhl[-1], laukaukset), ("maalit_2", None, "laukaukset_3"))

    def test_raja_ja_puoli_kentista(self):
        def leike(markkina, raja, *puolet):
            return {"yhtio": "Coolbet", "versio": 2, "haettu": datetime.now(timezone.utc).isoformat(), "markkinat": [markkina],
                    "ottelut": [{"koti": "Ilves", "vieras": "TPS", "alkaa": "2999-01-01T00:00:00Z", "vedot": [["A", 0, raja, list(puolet)]]}]}
        for markkina, raja, puolet, odotettu in [
                ("Pelaajan pisteet", 0.5, [["OVER", 2.1], ["UNDER", 1.7]], {("a", "pisteet_1"): 2.1}),
                ("Pelaajan pisteet: 1+", 1.5, [["1+", 5]], {("a", "pisteet_2"): 5}),
                ("Pelaajan pisteet: 1+", None, [["A", 2.1]], {("a", "pisteet_1"): 2.1}),
                ("Pelaajan pisteet", 0.5, [["Yli", None], ["Alle", 1.7]], {}),            # vain alle-puoli auki
                ("Pelaajan pisteet", 0.5, [["x", 2.1], ["y", 1.7]], {}),                  # puolta ei tiedetä: ei arvata
                ("Pelaajan pisteet", 1, [["OVER", 2.1], ["UNDER", 1.7]], {})]:
            with self.subTest(markkina=markkina, raja=raja, puolet=puolet):
                self.assertEqual(self.tulkitse(leike(markkina, raja, *puolet))[0], odotettu)

    def test_nimenmuutos_ei_nayta_tyhjalta_kierrokselta(self):
        self.assertIn("Haettu 1 pelaajan", self.aja([("Pistemäärä 0.5", "A")]))
        leike = self.leike | {"haettu": datetime.now(timezone.utc).isoformat()}
        kertoimet, tiedot = self.tulkitse(leike)
        self.assertEqual((kertoimet, tiedot["pelaajia"]), ({}, 0))
        self.assertIn("ei tunnista Coolbetin pelaajavetoja (nimet: Pistemäärä 0.5)", tiedot["syy"])
        self.assertIn("market_type_name", tiedot["nayte"])                    # vikatiedoissa on Coolbetin oikea vastaus
        leike["ottelut"][0]["koti"] = "Dallas Stars"
        self.assertIn("ei ole tämän sarjan otteluita (esim. Dallas Stars – TPS)", self.tulkitse(leike, "NHL")[1]["syy"])
        self.assertIn("ei vielä ole", self.aja([]))

    def test_nhl_kategoria_luetaan_avatulta_sivulta(self):
        pohja = "https://www.coolbet.com/s/sbgate/sports/fo-category/?country=FI&categoryId="
        viesti = self.aja([("Pisteet Yli/Alle 0.5", "A")], haut=[pohja + "18747&limit=6", pohja + "55&limit=6"])
        self.assertEqual([o["koti"] for o in self.leike["ottelut"]], ["Ilves"])      # 55 ei ole NHL
        self.assertFalse(self.leike["nhl"])                  # Vetovihje kertoo, että NHL puuttuu
        self.assertEqual(self.muisti, {})
        viesti = self.aja([("Pisteet Yli/Alle 0.5", "A")], haut=[pohja + "99&limit=6", pohja + "18747&limit=6"])
        # Yli kahden vuorokauden päässä alkava NHL-ottelu jää pois
        self.assertEqual([o["koti"] for o in self.leike["ottelut"]], ["Ilves", "Calgary Flames"])
        self.assertTrue(self.leike["nhl"])
        self.assertEqual(self.muisti, {"vetovihje_nhl": "99"})

    def test_vetovihje_aukeaa_hinnat_mukana(self):
        # Kirjanmerkki -> osoite -> sivu. Sarja on se, jota käyttäjä katsoi, ja vanha selain vie tekstin pakkaamatta
        nhl = ["https://www.coolbet.com/s/sbgate/sports/fo-category/?country=FI&categoryId=99&limit=6"]
        veto = [("Pisteet Yli/Alle 0.5", "Äijä Öhman")]
        for polku, alku, osoite in (("/fi", "", "https://jermosva.github.io/vetovihje/#coolbet=z"),
                                    ("/fi/nhl", "", "https://jermosva.github.io/vetovihje/?sarja=NHL#coolbet=z"),
                                    ("/fi/nhl", "delete globalThis.CompressionStream;", "https://jermosva.github.io/vetovihje/?sarja=NHL#coolbet=t")):
            self.aja(veto, haut=nhl, polku=polku, alku=alku)
            self.assertTrue(self.osoite.startswith(osoite), self.osoite[:80])
            self.assertRegex(self.osoite.split("#coolbet=")[1], r"^[zt][\w-]+$")
            tulokset = self.vastaanota([self.osoite, "https://x/#coolbet=zrikki", "https://x/#pelaajat"])
            self.assertEqual([t[:2] for t in tulokset], [["/#pelaajat", True], ["/#pelaajat", False], [None, False]])
            self.assertIn("tulivat perille", tulokset[0][2])
            self.assertIn("eivät tulleet perille", tulokset[1][2])
            self.assertIsNone(tulokset[2][2])
        self.aja([], polku="/fi/nhl")
        self.assertIsNone(self.osoite)                       # hintoja ei ole: Coolbetin sivu jää auki

    def vastaanota(self, osoitteet):
        # -> [[siistitty osoite, tallentuiko, viesti]] jokaisesta osoitteesta
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        ajo = subprocess.run([NODE, "-"], input=sivu + """
            (async () => {
              const tulos = [];
              for (const osoite of """ + json.dumps(osoitteet) + """) {
                const muisti = {}, hash = new URL(osoite).hash;
                let siisti = null;
                siirtoViesti = null;
                siirtoValmis = null;
                const aseta = (nimi, arvo) => Object.defineProperty(globalThis, nimi, { value: arvo, configurable: true });
                aseta("localStorage", { getItem: a => muisti[a] ?? null, setItem: (a, x) => { muisti[a] = x; } });
                aseta("location", { hash, pathname: "/", search: "" });
                aseta("history", { replaceState: (a, b, c) => { siisti = c; } });
                vastaanotaSiirto();
                await siirtoValmis;
                tulos.push([siisti, !!muisti[COOLBET_AVAIN] && JSON.parse(muisti[COOLBET_AVAIN]).ottelut[0].vedot[0][0] === "Äijä Öhman", siirtoViesti && siirtoViesti.teksti]);
              }
              console.log(JSON.stringify(tulos));
            })();""", capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        return json.loads(ajo.stdout)

    def test_kirjanmerkin_koodi_lyhenee_ja_toimii(self):
        with open(os.path.join(KANSIO, "pelaajat.js"), encoding="utf-8") as sivu, open(os.path.join(KANSIO, "coolbet_kirjanmerkki.js"), encoding="utf-8") as koodi:
            ajo = subprocess.run([NODE, "-"], input=sivu.read() + "const k = kirjanmerkiksi(" + json.dumps(koodi.read()) + """);
                const purettu = decodeURIComponent(k.slice("javascript:".length));
                new Function(purettu.replace(/\\n/g, " "));             // selain voi poistaa rivinvaihdot
                console.log(JSON.stringify([k.slice(0, 11), k.length, purettu.includes("/*")]));""", capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        alku, pituus, kommentti = json.loads(ajo.stdout)
        self.assertEqual((alku, kommentti), ("javascript:", False))
        self.assertLess(pituus, 16000)

    def test_epicbetin_sarjanumero_kopioituu(self):
        def osoite(numero):
            return "https://epicbet.com/s/core-proxy/public/sport-base/match.getFoByLeague?input=" + quote(
                json.dumps({"country": "FI", "leagueCategoryId": numero}))
        viesti = self.aja([], sivu="epicbet.com", haut=[osoite(2419), "https://epicbet.com/kuva%.png", osoite(77), osoite(77)])
        self.assertEqual(self.leike, {"yhtio": "EpicBet", "sarjat": [77, 2419]})
        self.assertIn("Sarjanumero kopioitu", viesti)
        self.assertIn("ei löytynyt", self.aja([], sivu="epicbet.com"))
        self.assertIn("Avaa ensin", self.aja([], sivu="epicbet.com.huijaus.fi"))
        self.assertIsNone(self.leike)


class KerroinkuvaTesti(unittest.TestCase):
    def test_kuvaan_tallentuu_hakuaika(self):
        def aika(minuutti):
            return datetime(2026, 12, 23, 15, minuutti, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "kuvat.json")
            pelaajakertoimet.lisaa_kerroinkuvat(polku, "Veikkaus", {"a": {"1": {"pisteet_1": [2.0, None]}},
                                                                   "b": {"1": {"pisteet_1": [2.0, None]}}}, {"a": {}}, aika(9),
                                                haettu=aika(5), kambi_haettu=aika(1))
            kuvat = pelaajakertoimet.lue_kuvat(polku)
        self.assertEqual([kuvat["a"][0][k] for k in ("aika", "haettu", "kambi_haettu")],
                         [aika(m).isoformat() for m in (9, 5, 1)])
        self.assertNotIn("kambi_haettu", kuvat["b"][0])      # ottelun Kambi-haku epäonnistui

    def test_suljetusta_markkinasta_jaa_yksi_kuva(self):
        def aika(tunti):
            return datetime(2026, 12, 23, tunti, tzinfo=timezone.utc)
        auki = {"a": {"1": {"pisteet_1": [2.0, None]}}}
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "kuvat.json")
            for tunti, kertoimet, lisatty in [(9, {"a": {}}, 0), (10, auki, 1), (11, {}, 0), (12, {"a": {}}, 1),
                                              (13, {"a": {}}, 0), (14, auki, 1)]:
                self.assertEqual(pelaajakertoimet.lisaa_kerroinkuvat(polku, "Veikkaus", kertoimet, {}, aika(tunti),
                                                                     haettu=aika(tunti)), lisatty, tunti)
            kuvat = pelaajakertoimet.lue_kuvat(polku)["a"]
        self.assertEqual([k["kertoimet"] for k in kuvat], [auki["a"], {}, auki["a"]])
        # Sulkeutuva kerroin on viimeinen tarjottu hinta, ei tyhjä kuva
        veto = {"avain": "a", "pelaaja_id": 1, "tyyppi": "pisteet", "raja": 1, "kerroin": 2.2, "yhtio": "Veikkaus",
                "alkaa": "2026-12-23T13:30:00Z"}
        self.assertEqual(pelaajakertoimet.sulkeutuva_kerroin(veto, {"a": kuvat})["kerroin"], 2.0)

    def test_veikkauksen_suljettu_markkina_erotetaan_hakuvirheesta(self):
        ottelut = [{"avain": "a", "alkaa": "2026-12-23T16:30:00Z", "koti": "Ilves", "vieras": "TPS",
                    "pelaajat": [{"id": 1, "nimi": "Matti Meikäläinen"}]}]
        def vastaus(*tapahtumat):
            return {"data": {"events": list(tapahtumat)}}
        peli = {"id": 7, "name": "Ilves - TPS", "startTime": "2026-12-23T16:30:00Z", "markets": []}
        for nimi, vastaukset, odotettu in [
                ("markkina poistettu", [vastaus(peli), vastaus(peli)], {"a": {}}),
                ("ottelu poistettu", [vastaus()], {"a": {}}), ("listan haku epäonnistui", [None], {}),
                ("ottelun haku epäonnistui", [vastaus(peli), None], {}), ("vajaa lista", [{}], {}),
                ("vajaa vastaus", [vastaus(peli), {}], {})]:
            with mock.patch.object(pelaajakertoimet, "hae_json", side_effect=vastaukset), mock.patch("time.sleep"):
                self.assertEqual(pelaajakertoimet.hae_veikkaus_kertoimet(
                    ottelut, samat=lambda a, b: a == b), odotettu, nimi)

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
