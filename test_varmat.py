import json
import os
import re
import shutil
import subprocess
import unittest

# Varmat voitot -välilehden (varmat.js) ja sen kirjanmerkin testit Nodella. Ei verkkoa. Ilman Nodea ohitetaan.

KANSIO = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
NYT = 'Date.parse("2026-12-26T10:00:00Z")'

ALKU = """
const NYT = """ + NYT + """;
const laji = avain => VARMAT.LAJIT.find(l => l.avain === avain);
const rivi = (yhtio, lajinimi, a, b, ka, kb, alkaa = "2026-12-26T18:00:00Z", sarja = "") =>
  ({ yhtio, laji: lajinimi, sarja, nimet: [a, b], alkaa: Date.parse(alkaa), kertoimet: [ka, kb], haettu: NYT });
// Kambin ottelu: vaihtoehdot [tyyppi, nimi, kerroin, tila]
const kambi = (koti, vieras, vaihtoehdot, lisa = {}, veto = {}) => ({ event: Object.assign({ id: 1, homeName: koti, awayName: vieras,
  start: "2026-12-26T18:00:00Z", state: "NOT_STARTED", path: [{ name: "Laji" }, { name: "Sarja" }] }, lisa),
  betOffers: [Object.assign({ eventId: 1, betOfferType: { id: 2 }, criterion: { englishLabel: "Match Odds" },
    outcomes: vaihtoehdot.map(([type, participant, odds, status = "OPEN"]) => ({ type, participant, label: participant, odds, status })) }, veto)] });
const veikkaus = (koti, vieras, vaihtoehdot, lisa = {}, markkina = {}) => ({ name: koti + " vs " + vieras, startTime: "2026-12-26T18:00:00Z",
  started: false, resulted: false, active: true, displayed: true, class: { name: "Luokka" }, type: { name: "Sarja" },
  teams: [{ side: "HOME", name: koti }, { side: "AWAY", name: vieras }],
  markets: [Object.assign({ groupCode: "MATCH_WINNER", outcomeCount: vaihtoehdot.length, active: true, displayed: true, status: "ACTIVE",
    outcomes: vaihtoehdot.map(([subType, name, decimal, status = "ACTIVE"]) => ({ subType, name, active: true, displayed: true, status, prices: [{ decimal }] })) }, markkina)],
  ...lisa });
const kr = (ottelut, lajinimi = "tennis", lisa) => VARMAT.kambiRivit({ events: ottelut }, laji(lajinimi), "Paf", NYT, lisa);
const vr = (ottelut, lajinimi = "tennis") => VARMAT.veikkausRivit({ data: { events: ottelut } }, laji(lajinimi), NYT);
"""


@unittest.skipUnless(NODE, "Node puuttuu")
class VarmatTesti(unittest.TestCase):
    def aja(self, koodi):
        lahde = ""
        for nimi in ("pelaajat.js", "varmat.js"):
            with open(os.path.join(KANSIO, nimi), encoding="utf-8") as tiedosto:
                lahde += tiedosto.read().replace("require.main === module", "false") + "\n"
        ajo = subprocess.run([NODE, "-"], input=lahde + ALKU + "\n(async () => {" + koodi + "})();",
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        return json.loads(ajo.stdout)

    def tulosta(self, lauseke):
        return self.aja("console.log(JSON.stringify(" + lauseke + "));")

    def test_kerroin_yhdistetaan_nimeen_eika_jarjestykseen(self):
        # Oikea tapaus 24.12.2026: Kambi listasi LEGIONin ensin. Järjestyksen mukaan luettuna 1,3 % "varma voitto".
        tulos = self.aja("""
          const a = kr([kambi("Yellow Submarine", "LEGION", [["OT_TWO", "LEGION", 1760], ["OT_ONE", "Yellow Submarine", 1950]])], "esports");
          const b = vr([veikkaus("Yellow Submarine", "LEGION", [["A", "LEGION", 1.67], ["H", "Yellow Submarine", 2.11]])], "esports");
          const [k] = VARMAT.ryhmittele([...a, ...b]);
          console.log(JSON.stringify([k.hinnat.Paf.kertoimet, k.hinnat.Veikkaus.kertoimet, VARMAT.analysoi(k).tuotto]));""")
        self.assertEqual(tulos[:2], [[1.95, 1.76], [2.11, 1.67]])
        self.assertAlmostEqual(tulos[2], 1 / (1 / 2.11 + 1 / 1.76) - 1)
        self.assertLess(tulos[2], 0)

    def test_toisin_pain_listattu_ottelu_kaannetaan(self):
        self.assertEqual(self.tulosta("""VARMAT.ryhmittele([rivi("Paf", "tennis", "Iga Swiatek", "Coco Gauff", 1.5, 2.6),
            rivi("Veikkaus", "tennis", "Gauff C", "Swiatek I", 3.2, 1.4)]).map(k => k.hinnat.Veikkaus.kertoimet)"""), [[1.4, 3.2]])

    def test_vain_kaksi_vaihtoehtoa_ja_koko_ottelu(self):
        self.assertEqual(self.tulosta("""[
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "A Aho", 1900], ["OT_TWO", "B Bo", 1900]])]).length,
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "A Aho", 1900], ["OT_TWO", "B Bo", 1900]], {}, { criterion: { englishLabel: "Draw No Bet - Regular Time" } })]).length,
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "A Aho", 1900], ["OT_TWO", "B Bo", 1900]], {}, { criterion: { englishLabel: "Regular Time" } })]).length,
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "A Aho", 1900], ["OT_CROSS", "Draw", 9000], ["OT_TWO", "B Bo", 1900]])]).length,
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "A Aho", 1900], ["OT_TWO", "B Bo", 1900]], { state: "STARTED" })]).length,
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "A Aho", 1900], ["OT_TWO", "B Bo", 1900, "SUSPENDED"]])]).length,
            kr([kambi("A Aho", "B Bo", [["OT_ONE", "B Bo", 1900], ["OT_TWO", "A Aho", 1900]])]).length]"""), [1, 0, 0, 0, 0, 0, 0])
        self.assertEqual(self.tulosta("""[
            vr([veikkaus("A Aho", "B Bo", [["H", "A Aho", 1.9], ["A", "B Bo", 1.9]])]).length,
            vr([veikkaus("A Aho", "B Bo", [["H", "A Aho", 1.9], ["A", "B Bo", 1.9]], {}, { groupCode: "MONEY_LINE_1ST_HALF" })]).length,
            vr([veikkaus("A Aho", "B Bo", [["H", "A Aho", 1.9], ["A", "B Bo", 1.9]], {}, { outcomeCount: 3 })]).length,
            vr([veikkaus("A Aho", "B Bo", [["H", "A Aho", 1.9], ["A", "B Bo", 1.9]], { started: true })]).length,
            vr([veikkaus("A Aho", "B Bo", [["H", "A Aho", 1.9], ["A", "B Bo", 1.9, "SUSPENDED"]])]).length,
            vr([veikkaus("A Aho", "B Bo", [["H", "B Bo", 1.9], ["A", "A Aho", 1.9]])]).length]"""), [1, 0, 0, 0, 0, 0])

    def test_jaakiekon_voittajaveto_tulee_lisahausta(self):
        self.assertEqual(self.tulosta("""[
            kr([kambi("Ilves", "TPS", [["OT_ONE", "Ilves", 2100], ["OT_TWO", "TPS", 1700]], {}, { criterion: { englishLabel: "Match Odds - Regular Time" } })], "jaakiekko", {}),
            kr([kambi("Ilves", "TPS", [])], "jaakiekko", { 1: [
              kambi("Ilves", "TPS", [["OT_ONE", "Ilves", 2500], ["OT_TWO", "TPS", 1500]], {}, { criterion: { englishLabel: "Draw No Bet - Regular Time" } }).betOffers[0],
              kambi("Ilves", "TPS", [["OT_ONE", "Ilves", 2100], ["OT_TWO", "TPS", 1700]], {}, { criterion: { englishLabel: "Moneyline - Including Overtime and penalty shootout" } }).betOffers[0]] })
          ].map(r => r.map(x => x.kertoimet))"""), [[], [[2.1, 1.7]]])

    def test_nimien_tunnistus(self):
        henkilot = [("C. Alcaraz", "Carlos Alcaraz", True), ("Alcaraz Carlos", "Carlos Alcaraz", True), ("Cam Crabtree", "Cameron Crabtree", True),
                    ("Mukund Sasikumar", "Sasikumar Mukund", True), ("(9) Bogdan Guskov", "Bogdan Guskov", True),
                    ("Mischa Zverev", "Alexander Zverev", False), ("Jaroslav Strnad (1961)", "Jaroslav Strnad", False),
                    ("Yiru Chen/Ke Ren", "Ren K / Chen Y", True), ("Yiru Chen/Ke Ren", "Chen Y / Wang K", False),
                    ("Jannik Sinner", "Sinner J / Musetti L", False)]
        joukkueet = [("Tulane Green Wave", "Tulane", True), ("Kiekko-Espoo", "K-Espoo", True), ("Linköping HC", "Linkopings HC", True),
                     ("HC Sparta Praha", "HC Sparta Prague", True), ("LA Kings", "Los Angeles Kings", True),
                     ("USA U20", "USA", False), ("USA U20", "USA U18", False), ("Maccabi Ashdod (W)", "Maccabi Ashdod", False),
                     ("Maccabi Ashdod (W)", "Maccabi Ashdod Women", True), ("Real Madrid B", "Real Madrid", False),
                     ("Miami Heat (lucker)", "Miami Heat (rema)", False), ("Miami Heat (lucker)", "Miami Heat", False),
                     ("Hapoel Tel Aviv", "Maccabi Tel Aviv", False), ("New York Rangers", "New York Islanders", False),
                     ("K Tampere", "Kiekko Espoo", False)]
        for parit, yksilo in ((henkilot, "true"), (joukkueet, "false")):
            saatu = self.tulosta(json.dumps(parit) + ".map(([a, b]) => [VARMAT.samaNimi(a, b, " + yksilo + "), VARMAT.samaNimi(b, a, " + yksilo + ")])")
            for (a, b, odotus), tulos in zip(parit, saatu):
                self.assertEqual(tulos, [odotus, odotus], (a, b))

    def test_samaan_aikaan_alkava_ottelu_riittaa_yhdella_tarkalla_nimella(self):
        koodi = """VARMAT.ryhmittele([rivi("Paf", "koripallo", "Tochigi Brex", "Nishinomiya Storks", 1.3, 3.2),
            rivi("Veikkaus", "koripallo", "Utsunomiya Brex", "Nishinomiya Storks", 1.3, 3.4, "%s")]).length"""
        self.assertEqual(self.tulosta(koodi % "2026-12-26T18:05:00Z"), 1)
        self.assertEqual(self.tulosta(koodi % "2026-12-26T20:00:00Z"), 2)
        # Eri vastustaja samaan aikaan ei ole sama ottelu
        self.assertEqual(self.tulosta("""VARMAT.ryhmittele([rivi("Paf", "koripallo", "Hapoel Holon", "Hapoel Eilat", 1.3, 3.2),
            rivi("Veikkaus", "koripallo", "Hapoel Haifa", "Hapoel Jerusalem", 1.3, 3.4)]).length"""), 2)

    def test_sama_pari_kahdesti_paivassa_yhdistyy_oikeaan_aikaan(self):
        tulos = self.tulosta("""VARMAT.ryhmittele([rivi("Paf", "poytatennis", "A Aho", "B Bo", 1.8, 1.9, "2026-12-26T12:00:00Z"),
            rivi("Paf", "poytatennis", "A Aho", "B Bo", 1.5, 2.4, "2026-12-26T15:00:00Z"),
            rivi("Veikkaus", "poytatennis", "A Aho", "B Bo", 1.55, 2.3, "2026-12-26T15:05:00Z"),
            rivi("Veikkaus", "poytatennis", "A Aho", "B Bo", 9, 9, "2026-12-26T20:00:00Z")]).map(k => [k.hinnat.Paf?.kertoimet, k.hinnat.Veikkaus?.kertoimet])""")
        self.assertEqual(tulos, [[[1.8, 1.9], None], [[1.5, 2.4], [1.55, 2.3]], [None, [9, 9]]])
        # Dartsissa yhtiöiden alkuajat erosivat 24.12.2026 jopa 10 tuntia
        self.assertEqual(self.tulosta("""VARMAT.ryhmittele([rivi("Paf", "darts", "A Aho", "B Bo", 1.8, 1.9, "2026-12-28T12:30:00Z"),
            rivi("Veikkaus", "darts", "A Aho", "B Bo", 1.8, 1.9, "2026-12-28T20:45:00Z")]).length"""), 1)

    def test_kayttajan_esimerkit(self):
        # NHL 2,14 / 2,06 ja tennis 2,9 / 2,4. Kertoimet 1,50 / 3,20 ovat varma voitto vain oikein jaetuilla panoksilla.
        for a, b, tuotto, tasatuotto in ((2.14, 2.06, 0.0496, 0.03), (2.9, 2.4, 0.3132, 0.2), (1.5, 3.2, 0.0213, -0.25)):
            saatu = self.tulosta("""VARMAT.analysoi({ hinnat: { Paf: { kertoimet: [%s, 1.5] }, EpicBet: { kertoimet: [1.2, %s] } } })""" % (a, b))
            self.assertAlmostEqual(saatu["tuotto"], tuotto, places=4)
            self.assertAlmostEqual(saatu["tasatuotto"], tasatuotto, places=4)
        self.assertEqual(self.tulosta("[VARMAT.panokset([1.5, 3.2], 400, 1, false), VARMAT.panokset([1.5, 3.2], 400, 1, true)]"), [
            {"panokset": [272.34, 127.66], "yhteensa": 400, "voitot": [8.51, 8.51]},
            {"panokset": [200, 200], "yhteensa": 400, "voitot": [-100, 240]}])

    def test_pyoristys_ei_havita_voittoa(self):
        tulos = self.aja("""
          const viat = [];
          for (let a = 1.05; a < 12; a += 0.13) for (let b = 1.05; b < 12; b += 0.17) {
            if (1 / a + 1 / b >= 0.9995) continue;
            for (const yksikko of [1, 100, 500]) for (const summa of [20, 100, 1000]) {
              const p = VARMAT.panokset([a, b], summa, yksikko, false);
              if (!(Math.min(...p.voitot) >= 0) || Math.abs(p.panokset[0] + p.panokset[1] - p.yhteensa) > 1e-9 ||
                  Math.abs(p.yhteensa - summa) > yksikko / 100 + 1e-9) viat.push([a, b, yksikko, summa, p]);
              if (!p.tarkka && p.panokset.some(x => Math.abs(x * 100 / yksikko - Math.round(x * 100 / yksikko)) > 1e-6)) viat.push(["yksikko", p]);
            }
          }
          console.log(JSON.stringify(viat.slice(0, 3)));""")
        self.assertEqual(tulos, [])

    def test_vaadittu_kerroin_tuo_voiton_ja_sentin_pienempi_ei(self):
        self.assertEqual(self.tulosta("""[2, 1.5, 2.06, 1.95, 4.35, 1.05].filter(a => {
            const b = VARMAT.vaadittuKerroin(a); return !(1 / a + 1 / b < 1 && 1 / a + 1 / (b - 0.01) >= 1 - 1e-9); })"""), [])

    def test_listat(self):
        tulos = self.aja("""
          const kohteet = VARMAT.ryhmittele([
            rivi("Paf", "tennis", "Aa Aho", "Bb Bo", 2.14, 1.7), rivi("Veikkaus", "tennis", "Aa Aho", "Bb Bo", 1.7, 2.06),
            rivi("Paf", "tennis", "Cc Co", "Dd Do", 1.9, 1.9), rivi("Veikkaus", "tennis", "Cc Co", "Dd Do", 1.95, 1.85),
            rivi("Paf", "tennis", "Ee Eo", "Ff Fo", 9, 1.02), rivi("Veikkaus", "tennis", "Ee Eo", "Ff Fo", 1.02, 9),
            rivi("Paf", "tennis", "Gg Go", "Hh Ho", 3, 3),
            rivi("Paf", "tennis", "Ii Io", "Jj Jo", 2.2, 2.2, "2026-12-26T09:00:00Z"), rivi("Veikkaus", "tennis", "Ii Io", "Jj Jo", 2.2, 2.2, "2026-12-26T18:00:00Z"),
            rivi("Paf", "tennis", "Kk Ko", "Ll Lo", 1.5, 1.3), rivi("Veikkaus", "tennis", "Kk Ko", "Ll Lo", 1.3, 3.2),
            rivi("Paf", "amjalkapallo", "Bears", "Packers", 2.1, 1.7, undefined, "NFL"), rivi("Veikkaus", "amjalkapallo", "Bears", "Packers", 1.7, 2.1),
            rivi("Paf", "amjalkapallo", "Tulane", "Wyoming", 2.1, 1.7, undefined, "NCAAF"), rivi("Veikkaus", "amjalkapallo", "Tulane", "Wyoming", 1.7, 2.1),
            rivi("Paf", "mma", "Mm Mo", "Nn No", 2.1, 1.7), rivi("Veikkaus", "mma", "Mm Mo", "Nn No", 1.7, 2.1),
            rivi("Paf", "darts", "Oo Oo", "Pp Po", 2.1, 1.7, "2027-01-20T18:00:00Z"), rivi("Veikkaus", "darts", "Oo Oo", "Pp Po", 1.7, 2.1, "2027-01-20T18:00:00Z")]);
          const nimet = x => Object.fromEntries(Object.entries(x).map(([k, r]) => [k, r.map(y => y.kohde.nimet[0])]));
          console.log(JSON.stringify([{ tunnit: 168 }, { tunnit: null, harvinaiset: true }, { tunnit: 168, samatPanokset: true }]
            .map(a => nimet(VARMAT.lajittele(kohteet, a, NYT)))));""")
        self.assertEqual(tulos[0], {"varmat": ["Tulane", "Aa Aho", "Kk Ko"], "epailyttavat": ["Ee Eo"], "lahimmat": ["Cc Co"]})
        self.assertEqual(sorted(tulos[1]["varmat"]), ["Aa Aho", "Bears", "Kk Ko", "Mm Mo", "Oo Oo", "Tulane"])
        self.assertNotIn("Kk Ko", tulos[2]["varmat"])          # 1,50 on alle 2: samat panokset tuottaisivat tappion

    def test_pienin_voitto_euroina(self):
        # 24.12.2026 löytynyt kohde: 1,25 % eli 100 eurolla noin euro. 5 euroon tarvitaan noin 400 euroa.
        koodi = """
          const lista = VARMAT.lajittele(VARMAT.ryhmittele([rivi("Paf", "poytatennis", "Piotr Strus", "Dawid Kotwica", 2.7, 1.4),
            rivi("Veikkaus", "poytatennis", "Piotr Strus", "Dawid Kotwica", 2.1, 1.62)]), { tunnit: null }, NYT).varmat;
          console.log(JSON.stringify([[100, 5], [100, 0], [410, 5], [100, 1.06], [100, 1.07]].map(([panos, minVoitto]) => {
            const j = VARMAT.jaaVoitonMukaan(lista, { panos, minVoitto, yksikko: 100, samatPanokset: false });
            return [j.riittavat.length, j.pienet.length, [...j.riittavat, ...j.pienet][0].varma, [...j.riittavat, ...j.pienet][0].tarvittava]; })));"""
        tulos = self.aja(koodi)
        self.assertEqual(tulos[0], [0, 1, 1.06, 400])
        # 410 €: tasan jaettuna 5,12 €, mutta täysiin euroihin pyöristettynä 4,80 €
        self.assertEqual([t[:3] for t in tulos], [[0, 1, 1.06], [1, 0, 1.06], [0, 1, 4.8], [1, 0, 1.06], [0, 1, 1.06]])

    def test_tarvittava_panos_tuo_luvatun_voiton(self):
        tulos = self.aja("""
          const viat = []; let n = 0;
          for (const [a, b] of [[2.7, 1.62], [2.47, 1.77], [2.02, 2.0], [3.05, 1.62], [1.22, 6.1], [2.14, 2.06]])
            for (const yksikko of [1, 100, 500]) for (const panos of [20, 100, 410]) for (const minVoitto of [1, 5, 25]) {
              const r = [{ tuotto: 1 / (1 / a + 1 / b) - 1, parhaat: [{ kerroin: a }, { kerroin: b }] }];
              const jaa = summa => VARMAT.jaaVoitonMukaan(r, { panos: summa, minVoitto, yksikko, samatPanokset: false });
              const [pieni] = jaa(panos).pienet;
              if (!pieni) continue;
              n++;
              if (!(pieni.tarvittava >= panos) || jaa(pieni.tarvittava).riittavat.length !== 1) viat.push([a, b, yksikko, panos, minVoitto, pieni.tarvittava]);
            }
          console.log(JSON.stringify([n > 50, viat]));""")
        self.assertEqual(tulos, [True, []])

    def test_haku_kasaa_yhtiot_ja_kestaa_virheen(self):
        tulos = self.aja("""
          const osoitteet = [];
          const hae = async osoite => {
            osoitteet.push(osoite);
            if (osoite.includes("group.json")) return { group: { groups: ["tennis", "ice_hockey", "darts", "football"].map(termKey => ({ termKey })) } };
            if (osoite.includes("darts")) throw new Error("HTTP 500");
            if (osoite.includes("listView/tennis")) return { events: [kambi("Aa Aho", "Bb Bo", [["OT_ONE", "Aa Aho", 2140], ["OT_TWO", "Bb Bo", 1700]])] };
            if (osoite.includes("listView/ice_hockey")) return { events: [kambi("Ilves", "TPS", [])] };
            if (osoite.includes("betoffer/event/1.json")) return { betOffers: kambi("Ilves", "TPS", [["OT_ONE", "Ilves", 2100], ["OT_TWO", "TPS", 1700]], {},
              { criterion: { englishLabel: "Moneyline - Including Overtime and penalty shootout" } }).betOffers };
            if (osoite.includes("drilldownTagIds=12&")) return { data: { events: [veikkaus("Aa Aho", "Bb Bo", [["H", "Aa Aho", 1.7], ["A", "Bb Bo", 2.06]])] } };
            return { data: { events: [] } };
          };
          const tulos = {};
          await VARMAT.haeKaikki(["Paf", "Unibet", "Veikkaus"], { tunnit: 24 }, NYT, async o => {
            if (o.includes("/ub/")) throw new Error("ei vastausta"); return hae(o); }, (nimi, t, virhe) => { tulos[nimi] = t || virhe.message; });
          console.log(JSON.stringify([[...tulos.Paf.rivit, ...tulos.Veikkaus.rivit].map(r => [r.yhtio, r.laji]), tulos.Paf.virheet, tulos.Unibet,
            osoitteet.filter(o => o.includes("listView")).length, osoitteet.some(o => /the-odds-api|epicbet|tonybet/.test(o)),
            osoitteet.filter(o => o.includes("veikkaus")).every(o => o.includes("marketSortsIncluded=HH") && o.includes("startTimeTo=2026-12-27T10:00:00Z"))]));""")
        self.assertEqual(sorted(tulos[0]), [["Paf", "jaakiekko"], ["Paf", "tennis"], ["Veikkaus", "tennis"]])
        self.assertEqual(tulos[1:], [["Darts: HTTP 500"], "ei vastausta", 3, False, True])

    def test_muut_kambi_yhtiot_haetaan_vain_lajeista_joissa_hinta_eroaa(self):
        # 24.12.2026 kolme täyttä Kambi-hakua peräkkäisillä sivulatauksilla johti estoon (429)
        tulos = self.aja("""
          const jarjestys = [], hae = async o => { const [, op, loput] = o.match(/v2018\\/(\\w+)\\/(.*?)\\.json/); jarjestys.push(op + " " + loput.split("/").slice(0, 2).join("/"));
            await new Promise(r => setTimeout(r, 1));
            return loput === "group" ? { group: { groups: ["tennis", "darts", "ice_hockey", "american_football"].map(termKey => ({ termKey })) } } : { events: [] }; };
          const kaikki = {};
          const aja = async (yhtiot, paaKambi) => { jarjestys.length = 0; await VARMAT.haeKaikki(yhtiot, { tunnit: 24, paaKambi }, NYT, hae, (n, t) => { kaikki[n] = t.kaikkiLajit; }); return jarjestys.map(x => x.split(" ")[0]); };
          const eka = await aja(["Paf", "Unibet", "LeoVegas"], "Paf"), liput = Object.assign({}, kaikki), toka = await aja(["Unibet"], "Unibet");
          console.log(JSON.stringify([eka, liput, toka.length]));""")
        self.assertEqual(tulos, [["paf"] * 5 + ["ub"] * 3 + ["leo"] * 3, {"Paf": True, "Unibet": False, "LeoVegas": False}, 5])

    TONY = """
          const tony = (nimet, markkinat, lisa = {}, sarja = "Sarja") => ({ status: "ok", data: { totalCount: 1,
            items: [Object.assign({ id: 5, leagueId: 9, competitor1Id: 1, competitor2Id: 2, status: 0, time: "2026-12-26 18:00:00", isHomeAwayReversed: false }, lisa)],
            relations: { league: [{ id: 9, name: sarja }], competitors: nimet.map((n, i) => Object.assign({ id: i + 1, gender: 1, ageGroup: null }, typeof n === "string" ? { name: n } : n)),
              odds: { 5: markkinat.map(([vendorMarketId, a, b, m = {}]) => Object.assign({ vendorMarketId, status: 1, specifiers: null,
                outcomes: [{ id: 5, active: 1, odds: b }, { id: 4, active: 1, odds: a }] }, m)) } } } });
          const tr = (d, l = "tennis") => VARMAT.tonybetRivit(d, laji(l), NYT);
    """

    def test_tonybet(self):
        tulos = self.aja(self.TONY + """
          const [r] = tr(tony(["Swiatek, Iga", "Gauff, Cori"], [[189, 9, 9], [186, 1.5, 2.6]]));
          const k = VARMAT.ryhmittele([rivi("Paf", "tennis", "Cori Gauff", "Iga Swiatek", 2.7, 1.45), r]);
          console.log(JSON.stringify([r, k.length, k[0].hinnat.TonyBet.kertoimet]));""")
        self.assertEqual(tulos[0]["kertoimet"], [1.5, 2.6])          # vaihtoehto 4 = ensimmäinen, järjestyksestä riippumatta
        self.assertEqual(tulos[0]["alkaa"], 1798308000000)           # aika on UTC: 26.12.2026 18.00
        self.assertEqual(tulos[1:], [1, [2.6, 1.5]])
        # Panoksen palauttava tasapeli (11), keskeytetty veto, alkanut ottelu, erän voittaja ja peruttu ottelu eivät kelpaa
        self.assertEqual(self.aja(self.TONY + """const n = ["A Aho", "B Bo"]; console.log(JSON.stringify([
            tony(n, [[406, 2, 1.8]]), tony(n, [[11, 2, 1.8]]), tony(n, [[186, 2, 1.8, { status: 0 }]]), tony(n, [[186, 2, 1.8, { specifiers: "setnr=1" }]]),
            tony(n, [[186, 2, 1]]), tony(n, [[186, 2, 1.8, { outcomes: [{ id: 4, active: 1, odds: 2 }, { id: 5, active: 0, odds: 1.8 }] }]]),
            tony(n, [[186, 2, 1.8]], { time: "2026-12-26 09:00:00" }), tony(n, [[186, 2, 1.8]], { status: 2 }), tony(n, [[186, 2, 1.8]], { isHomeAwayReversed: true }),
            { data: { items: [] } }, {}].map(d => tr(d).length)));"""), [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])

    def test_tonybetin_naiset_ja_juniorit_eivat_yhdisty_miesten_otteluun(self):
        self.assertEqual(self.aja(self.TONY + """
          const pari = (lisa, nimet) => { const [r] = tr(tony(["Crvena Zvezda", "Shandong"].map(name => Object.assign({ name }, lisa)), [[219, 2, 1.8]]), "koripallo");
            return [r.nimet[0], VARMAT.ryhmittele([rivi("Paf", "koripallo", ...nimet, 2, 1.8), r]).length]; };
          console.log(JSON.stringify([pari({}, ["Crvena Zvezda", "Shandong"]), pari({ gender: 2 }, ["Crvena Zvezda", "Shandong"]),
            pari({ gender: 2 }, ["Crvena Zvezda (W)", "Shandong (W)"]), pari({ ageGroup: "U20" }, ["Crvena Zvezda", "Shandong"])]));"""),
            [["Crvena Zvezda", 1], ["Crvena Zvezda (W)", 2], ["Crvena Zvezda (W)", 1], ["Crvena Zvezda U20", 2]])

    def test_tonybetin_haku_on_saastelias(self):
        # 24.12.2026 TonyBet esti tiheät haut (429). Tyhjät lajit ohitetaan puoli tuntia, ja ensimmäinen virhe lopettaa haut.
        tulos = self.aja(self.TONY + """
          const muisti = {}; globalThis.localStorage = { getItem: a => muisti[a] ?? null, setItem: (a, v) => { muisti[a] = v; } };
          let osoitteet = [], yrityksia = new Set();
          const hae = async (o, y) => { osoitteet.push(new URL(o).searchParams); yrityksia.add(y);
            const id = new URL(o).searchParams.get("sportId_eq");
            if (id === "3") return tony(["A Aho", "B Bo"], [[186, 2, 1.8]]);
            if (id === "2") { const d = tony(["A Aho", "B Bo"], [[219, 2, 1.8]]); d.data.totalCount = 151; return d; }
            return { status: "ok", data: { totalCount: 0, items: [] } }; };
          const aja = async (tunnit, nyt, h = hae) => { osoitteet = []; const t = await VARMAT.haeYhtio("TonyBet", { tunnit }, nyt, h); return [t.rivit.length, t.virheet, t.huomautus, osoitteet.length]; };
          const eka = await aja(24, NYT), ajat = osoitteet.every(o => o.get("time_lt") === "2026-12-27 10:00:00"), toka = await aja(24, NYT + 60000);
          const eriRaja = await aja(168, NYT + 60000), myohemmin = await aja(24, NYT + 31 * 60000);
          let n = 0; const osittain = await aja(null, NYT, async o => { if (++n > 2) throw new Error("yhteysvirhe"); return hae(o, 1); });
          let virhe = null, m = 0; await VARMAT.haeYhtio("TonyBet", { tunnit: 72 }, NYT, async () => { m++; throw new Error("yhteysvirhe"); }).catch(e => { virhe = e.message; });
          console.log(JSON.stringify({ eka, ajat, toka: toka[3], eriRaja: eriRaja[3], myohemmin: myohemmin[3], osittain: [osittain[1], n], virhe: [virhe, m], yrityksia: [...yrityksia] }));""")
        lajeja = tulos["eka"][3]
        self.assertGreater(lajeja, 25)
        self.assertEqual(tulos["eka"][:3], [2, [], "Vain 150 ottelua lajista: Koripallo (sis. jatkoaika)."])
        self.assertEqual([tulos[k] for k in ("ajat", "toka", "eriRaja", "myohemmin", "yrityksia")], [True, 2, lajeja, lajeja, [1]])
        self.assertEqual(tulos["osittain"][0], ["osa lajeista, yhteysvirhe, yritä uudelleen noin 5 minuutin kuluttua"])
        self.assertLessEqual(tulos["osittain"][1], 4)
        self.assertIn("yhteysvirhe, yritä uudelleen noin 5 minuutin kuluttua", tulos["virhe"][0])
        self.assertLessEqual(tulos["virhe"][1], 2)

    def test_odds_api(self):
        # Kolme vaihtoehtoa, pörssi ja toisen maan versio jäävät pois. Hinta yhdistetään nimeen, ja aika on yhtiön oma päivitysaika.
        tulos = self.aja("""
          const b = (key, outcomes, last_update = "2026-12-26T09:58:00Z") => ({ key, last_update, markets: [{ key: "h2h", outcomes: outcomes.map(([name, price]) => ({ name, price })) }] });
          const peli = (sport_key, bookmakers) => ({ id: "x", sport_key, sport_title: "NHL", commence_time: "2026-12-26T18:00:00Z", home_team: "Boston Bruins", away_team: "Dallas Stars", bookmakers });
          const kaksi = [["Dallas Stars", 1.8], ["Boston Bruins", 2.1]];
          const r = VARMAT.oddsApiRivit([peli("icehockey_nhl", [b("pinnacle", kaksi), b("betsson", kaksi, "2026-12-26T10:05:00Z"), b("coolbet", [...kaksi, ["Draw", 4]]),
            b("betfair_ex_eu", kaksi), b("winamax_fr", kaksi)]), peli("icehockey_liiga", [b("pinnacle", kaksi)]), peli("soccer_epl", [b("pinnacle", kaksi)])], NYT);
          const k = VARMAT.ryhmittele([rivi("Paf", "jaakiekko", "Boston Bruins", "Dallas Stars", 2.0, 1.85), ...r]);
          console.log(JSON.stringify([r.map(x => [x.yhtio, x.laji, x.kertoimet, NYT - x.haettu]), k.length, Object.keys(k[0].hinnat)]));""")
        self.assertEqual(tulos, [[["Pinnacle", "jaakiekko", [2.1, 1.8], 120000], ["Betsson", "jaakiekko", [2.1, 1.8], 0]], 1, ["Paf", "Pinnacle", "Betsson"]])

    def test_saman_yhtion_uudempi_hinta_jaa(self):
        koodi = """const v = rivi("Coolbet", "koripallo", "Boston Celtics", "Miami Heat", 1.5, 2.5), u = rivi("Coolbet", "koripallo", "Boston Celtics", "Miami Heat", 1.6, 2.4);
          v.haettu -= 60000; console.log(JSON.stringify([[v, u], [u, v]].map(x => VARMAT.ryhmittele(x).map(k => [k.hinnat.Coolbet.kertoimet, k.ajat.length]))));"""
        self.assertEqual(self.aja(koodi), [[[[1.6, 2.4], 1]], [[[1.6, 2.4], 1]]])
        # E-urheilussa sama pari voi pelata uudelleen puolen tunnin päästä: hinnat eivät saa sekoittua
        self.assertEqual(self.tulosta("""VARMAT.ryhmittele([rivi("Paf", "esports", "Team Aa", "Team Bb", 1.5, 2.5, "2026-12-26T12:00:00Z"),
            rivi("Paf", "esports", "Team Aa", "Team Bb", 2.5, 1.5, "2026-12-26T12:40:00Z"), rivi("Veikkaus", "esports", "Team Aa", "Team Bb", 2.6, 1.45, "2026-12-26T12:40:00Z")])
            .map(k => Object.keys(k.hinnat).length)"""), [1, 2])

    def test_pienin_kerroin(self):
        # Raja koskee pienempää kerrointa: 1,50 / 3,20 on varma voitto mutta alle rajan
        tulos = self.aja("""
          const kohteet = VARMAT.ryhmittele([rivi("Paf", "tennis", "Aa Aho", "Bb Bo", 1.5, 2.4), rivi("Veikkaus", "tennis", "Aa Aho", "Bb Bo", 1.3, 3.2),
            rivi("Paf", "tennis", "Cc Co", "Dd Do", 1.8, 1.9), rivi("Veikkaus", "tennis", "Cc Co", "Dd Do", 1.6, 2.4),
            rivi("Paf", "tennis", "Ee Eo", "Ff Fo", 1.3, 3.4), rivi("Veikkaus", "tennis", "Ee Eo", "Ff Fo", 1.31, 3.3)]);
          console.log(JSON.stringify([1.8, 1.81, 0].map(minKerroin => { const as = { panos: 100, minVoitto: 0, minKerroin, yksikko: 1, tunnit: null };
            const l = VARMAT.lajittele(kohteet, as, NYT), j = VARMAT.jaaVoitonMukaan(l.varmat, as);
            return [j.riittavat, j.matalat, l.lahimmat].map(x => x.map(r => r.kohde.nimet[0])); })));""")
        self.assertEqual(tulos, [[["Cc Co"], ["Aa Aho"], []], [[], ["Cc Co", "Aa Aho"], []], [["Cc Co", "Aa Aho"], [], ["Ee Eo"]]])

    EPIC_SIVU = """
          const muisti = {}; globalThis.localStorage = { getItem: a => muisti[a] ?? null, setItem: (a, v) => { muisti[a] = v; } };
          const lista = (markets, alkaa = "2026-12-26T18:00:00Z") => ({ result: { data: { matches: [{ id: 1, homeTeamName: "Aa Aho", awayTeamName: "Bb Bo", startDate: alkaa, markets }] } } });
          const voittaja = { id: 7, name: "Voittaja", outcomes: [{ id: 71, name: "Bb Bo" }, { id: 72, name: "Aa Aho" }] };
          const kysytyt = [];
          const epic = lista => VARMAT.haeYhtio("EpicBet", { tunnit: 24 }, NYT, async o => { kysytyt.push(o); return o.includes("activeOdds") ?
            { result: { data: [{ outcomeId: 71, status: "open", value: 2.2 }, { outcomeId: 72, status: "open", value: 1.7 }] } } : lista; });
    """

    def test_epicbet_haetaan_suoraan_opituilta_listoilta(self):
        tulos = self.aja(self.EPIC_SIVU + """
          muisti.varmat_epicbet_v1 = JSON.stringify([{ osoite: "/s/core-proxy/public/sport-base/match.getFoByLeague?input=x", sivu: "/fi/urheilu/tennis/atp" }, { osoite: "https://muu.example/match.getFo?x", sivu: "x" }]);
          const t = await epic(lista([voittaja]));
          console.log(JSON.stringify([t.rivit.map(r => [r.laji, r.nimet, r.kertoimet]), t.nayte, kysytyt.filter(o => o.includes("getFo")).map(o => [o.startsWith("https://epicbet.com/s/"), o.includes("2419")])]));""")
        # Liiga ja NHL tunnetaan etukäteen, tennis opittiin kirjanmerkillä
        jaakiekko = ["jaakiekko", ["Aa Aho", "Bb Bo"], [1.7, 2.2]]
        self.assertEqual(tulos, [[jaakiekko, jaakiekko, ["tennis", ["Aa Aho", "Bb Bo"], [1.7, 2.2]]], None, [[True, True], [True, False], [True, False]]])

    def test_epicbetin_tuntematon_muoto_antaa_naytteen(self):
        tulos = self.aja(self.EPIC_SIVU + """const t = await epic(lista([{ id: 8, name: "1X2", outcomes: [1, 2, 3].map(id => ({ id })) }, { id: 9, name: "Yli/alle", outcomes: [{ id: 1, name: "Yli" }, { id: 2, name: "Alle" }] }]));
          console.log(JSON.stringify([t.rivit, t.huomautus, JSON.parse(t.nayte.ottelu).homeTeamName, kysytyt.length]));""")
        self.assertEqual(tulos, [[], "Listoilla oli 2 ottelua, mutta voittajan kertoimia ei tunnistettu (muut vedot: Yli/alle).", "Aa Aho", 2])

    def test_liitos_opettaa_vain_epicbetin_ottelulistat(self):
        hyva = "/s/core-proxy/public/sport-base/match.getFoByLeague?input=%7B%22leagueCategoryId%22%3A5%7D"
        listat = [hyva, "https://muu.example/s/core-proxy/public/match.getFo?x", "//muu.example/match.getFo?x", "/s/core-proxy/public/../../account/match.getFo?x",
                  "/s/core-proxy/private/match.getFo?x", 5, None]
        koodi = "console.log(JSON.stringify(VARMAT.lueLiitos(%s, NYT).listat));"
        self.assertEqual(self.aja(koodi % self.liitos(listat=listat)), [{"osoite": hyva, "sivu": "/fi/urheilu/tennis/atp"}])
        self.assertEqual(self.aja(koodi % self.liitos(listat=listat, yhtio="Coolbet")), [])

    def liitos(self, **muutokset):
        data = {"yhtio": "EpicBet", "tyyppi": "varmat", "haettu": "2026-12-26T09:50:00Z", "sivu": "/fi/urheilu/tennis/atp",
                "kohteet": [{"koti": "Bb Bo", "vieras": "Aa Aho", "alkaa": "2026-12-26T18:00:00Z", "k1": 1.7, "k2": 2.2}]}
        data.update(muutokset)
        return json.dumps(json.dumps(data))

    def test_liitos_yhdistyy_haettuun_otteluun(self):
        koodi = """
          const liitos = VARMAT.lueLiitos(%s, NYT);
          const k = VARMAT.ryhmittele([rivi("Paf", "tennis", "Aa Aho", "Bb Bo", 1.9, 1.95), ...liitos.rivit]);
          console.log(JSON.stringify([liitos.rivit.map(r => r.laji), k.map(x => x.hinnat.EpicBet && x.hinnat.EpicBet.kertoimet)]));"""
        self.assertEqual(self.aja(koodi % self.liitos()), [["tennis"], [[2.2, 1.7]]])
        # Tuntematon laji: yhdistyy löydettyyn otteluun, mutta ei luo uutta
        self.assertEqual(self.aja(koodi % self.liitos(sivu="/fi/kaikki")), [[None], [[2.2, 1.7]]])
        self.assertEqual(self.aja(koodi % self.liitos(sivu="/fi/kaikki", kohteet=[
            {"koti": "Zz Zo", "vieras": "Yy Yo", "alkaa": "2026-12-26T18:00:00Z", "k1": 3, "k2": 3}])), [[None], [None]])
        for sivu, laji in (("/fi/sports/table-tennis", "poytatennis"), ("/fi/e-urheilu/tennis", "esports"), ("/fi/urheilu/jaakiekko/nhl", "jaakiekko"),
                           ("/fi/urheilu/rantalentopallo", "rantalentopallo"), ("/fi/urheilu/lentopallo", "lentopallo"), ("/fi/urheilu/jalkapallo", None),
                           ("/en/live-sports/darts", "darts")):
            self.assertEqual(self.aja(koodi % self.liitos(sivu=sivu))[0], [laji], sivu)

    def test_vanha_tai_vaara_liitos_hylataan(self):
        for liitos in (self.liitos(haettu="2026-12-26T09:00:00Z"), self.liitos(haettu="2026-12-26T12:00:00Z"), self.liitos(yhtio="Joku"),
                       self.liitos(tyyppi="pelaajat"), json.dumps("ei jsonia")):
            self.assertEqual(self.aja("try { VARMAT.lueLiitos(" + liitos + ", NYT); console.log('false'); } catch (e) { console.log('true'); }"), True)


@unittest.skipUnless(NODE, "Node puuttuu")
class KirjanmerkkiTesti(unittest.TestCase):
    def aja(self, sivu, haut, lista, hinnat):
        with open(os.path.join(KANSIO, "varmat_kirjanmerkki.js"), encoding="utf-8") as tiedosto:
            koodi = VarmatTesti().tulosta("VARMAT.kirjanmerkinKoodi(" + json.dumps(tiedosto.read()) + ")")
        self.assertNotIn("__POIMI", koodi)
        self.assertNotRegex(re.sub(r"https?://", "", koodi), r"(^|\s)//")       # rivikommentti rikkoisi kirjanmerkin
        ajo = subprocess.run([NODE, "-"], input="""
            const viestit = [], pyynnot = []; let leike = null;
            const aseta = (nimi, arvo) => Object.defineProperty(globalThis, nimi, { value: arvo, configurable: true });
            aseta("location", new URL(""" + json.dumps(sivu) + """));
            aseta("performance", { getEntriesByType: () => """ + json.dumps([{"name": h} for h in haut]) + """ });
            aseta("document", { createElement: () => ({ style: {}, remove: () => {} }), body: { appendChild: l => viestit.push(l.textContent) } });
            aseta("navigator", { clipboard: { writeText: async t => { leike = JSON.parse(t); } } });
            aseta("setTimeout", () => {});
            aseta("fetch", async osoite => { pyynnot.push(osoite); return { ok: true, json: async () =>
              /sb-odds|activeOdds/.test(osoite) ? """ + json.dumps(hinnat) + " : " + json.dumps(lista) + """ }; });
            (async () => { await """ + koodi.strip() + "\nconsole.log(JSON.stringify([leike, viestit, pyynnot])); })();",
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        return json.loads(ajo.stdout)

    # Sivujen todellista muotoa ei ole nähty: nämä perustuvat pelaajavetojen hauissa todettuihin kenttiin
    def epic(self, nimi="Voittaja", **markkina):
        return {"result": {"data": {"matches": [{"id": 1, "homeTeamName": "Aa Aho", "awayTeamName": "Bb Bo", "startDate": "2999-01-01T00:00:00Z",
                "markets": [dict({"id": 7, "name": nimi, "line": None,
                                  "outcomes": [{"id": 71, "name": "Bb Bo"}, {"id": 72, "name": "Aa Aho"}]}, **markkina)]}]}}}

    EPIC_HINNAT = {"result": {"data": [{"outcomeId": 71, "status": "open", "value": 2.2}, {"outcomeId": 72, "status": "open", "value": 1.7}]}}
    EPIC_HAKU = "https://epicbet.com/s/core-proxy/public/sport-base/match.getFoByLeague?input=x"

    def test_epicbet_kerroin_nimen_mukaan(self):
        leike, viestit, _ = self.aja("https://epicbet.com/fi/urheilu/tennis", ["https://muu.example/match.getFoByLeague", self.EPIC_HAKU],
                                     self.epic(), self.EPIC_HINNAT)
        self.assertEqual([(k["koti"], k["vieras"], k["k1"], k["k2"]) for k in leike["kohteet"]], [("Aa Aho", "Bb Bo", 1.7, 2.2)])
        self.assertEqual((leike["yhtio"], leike["tyyppi"], leike["sivu"]), ("EpicBet", "varmat", "/fi/urheilu/tennis"))
        self.assertIn("Kopioitu 1 ottelua", viestit[-1])
        self.assertEqual(leike["listat"], ["/s/core-proxy/public/sport-base/match.getFoByLeague?input=x"])

    def test_coolbet(self):
        lista = {"categories": [{"matches": [{"id": 5, "home_team_name": "Ilves", "away_team_name": "TPS", "match_start": "2999-01-01T00:00:00Z",
                 "markets": [{"id": 9, "market_type_name": "Ottelun voittaja (sis. jatkoaika)",
                              "outcomes": [{"id": 91, "result_key": "[Home]"}, {"id": 92, "result_key": "[Away]"}]}]}]}]}
        leike, _, pyynnot = self.aja("https://www.coolbet.com/fi/vedonlyonti/jaakiekko", ["https://www.coolbet.com/s/sbgate/sports/fo-category/?categoryId=1"],
                                     lista, {"91": {"value": 2.104, "status": "OPEN"}, "92": {"value": 1.7, "status": "OPEN"}})
        self.assertEqual([(k["k1"], k["k2"]) for k in leike["kohteet"]], [(2.1, 1.7)])
        self.assertEqual(pyynnot[-1], "/s/sb-odds/odds/current/fo")
        self.assertEqual(leike["listat"], [])

    def test_vaara_markkina_ei_kelpaa_ja_nayte_kopioituu(self):
        for markkina in ({"nimi": "1. erän voittaja"}, {"nimi": "Voittaja, varsinainen peliaika"}, {"nimi": "Voittaja (tasapeli: ei vetoa)"},
                         {"nimi": "Voittaja", "line": -1.5}, {"nimi": "Pelit yli/alle"}, {"nimi": "Joku uusi"},
                         {"nimi": "Voittaja", "outcomes": [{"id": 1, "name": "Kyllä"}, {"id": 2, "name": "Ei"}]}):
            leike, viestit, _ = self.aja("https://epicbet.com/fi/urheilu/tennis", [self.EPIC_HAKU], self.epic(**markkina), self.EPIC_HINNAT)
            self.assertEqual(leike["kohteet"], [], markkina)
            self.assertIn("homeTeamName", leike["nayte"]["ottelu"])
            self.assertIn("ei tunnistettu", viestit[-1])

    def test_vaara_sivu_tai_puuttuva_lista(self):
        self.assertIn("Avaa ensin", self.aja("https://example.com/", [], {}, {})[1][-1])
        leike, viestit, pyynnot = self.aja("https://epicbet.com/fi", ["https://epicbet.com/muu"], {}, {})
        self.assertEqual((leike, pyynnot), (None, []))
        self.assertIn("Ottelulistaa ei löytynyt", viestit[-1])


if __name__ == "__main__":
    unittest.main()
