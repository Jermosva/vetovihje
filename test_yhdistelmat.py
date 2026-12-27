import json
import math
import os
import re
import shutil
import subprocess
import unittest
from unittest import mock

import yhdistelmatiedot as yt

# Yhdistelmä pelaajat -välilehden (yhdistelmat.js) ja sen taustatietojen (yhdistelmatiedot.py) testit. Ei verkkoa.

KANSIO = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")


def lue(nimi):
    with open(os.path.join(KANSIO, nimi), encoding="utf-8") as tiedosto:
        return tiedosto.read()


ALKU = """
const Y = YHDISTELMAT, fs = require("fs");
const koodi = fs.readFileSync(process.argv[2] + "/pelaajat.js", "utf8");
const NYT = Date.now(), alkaa = new Date(NYT + 6 * 36e5).toISOString();
const A = Object.assign({}, Y.OLETUKSET);
const js = x => console.log(JSON.stringify(x));
// Valmis osa ilman moottoria: peli, id, tn, kerroin, varovainen
const osa = (peli, id, tn, kerroin, varovainen = tn, lisa = {}) => ({ sarja: "Liiga", ottelu: { avain: peli, alkaa, koti: "Tappara", vieras: "Ilves" },
  pelaaja: { id, nimi: "P" + id, joukkue: "Tappara", pp: "H", ketju: 1 }, avain: "pisteet_1", tn, malli: tn, markkina: tn, varovainen, yhtio: "EpicBet",
  kerroin, value: (tn * kerroin - 1) * 100, ...lisa });
const pelaaja = (id, nimi, tn, joukkue = "Tappara", lisa = {}) => ({ id, nimi, joukkue, pp: "H", ketju: 1, kausi: { ottelut: 20, maalit: 5, syotot: 5, pisteet: 10 },
  viime: { ottelut: 10, maalit: 3, syotot: 3, pisteet: 6 }, lambda: { maalit: 0.3, syotot: 0.4 }, tn: { pisteet_1: tn }, ...lisa });
const peli = (avain, koti, vieras, pelaajat) => ({ avain, alkaa, koti, vieras, paattynyt: false, kokoonpano: true, ennakko: false, pelaajat });
// Liigan moottori: hinnat = {yhtiö: {ottelu: {nimi: [kerroin, markkina]}}}
const liiga = (ottelut, hinnat) => {
  const m = Y.luoMoottori(koodi, "Liiga"), haettu = new Date(NYT).toISOString();
  const kartta = h => Object.fromEntries(Object.entries(h || {}).map(([a, p]) => [a, Object.fromEntries(Object.entries(p)
    .map(([n, [kerroin, markkina]]) => [n, { pisteet_1: { kerroin, markkina } }]))]));
  m.data.ennusteet = { ottelut, malli: { markkina_paino: 0.9 } };
  Object.assign(m.data, { kambi: kartta(hinnat.Unibet), kambiTila: "ok", kambiHaettu: haettu });
  for (const y of ["EpicBet", "Veikkaus"]) Object.assign(m.data.muut[y], { tila: "ok", haettu, kertoimet: kartta(hinnat[y]) });
  return m;
};
"""


@unittest.skipUnless(NODE, "Node puuttuu")
class SivunTesti(unittest.TestCase):
    def aja(self, koodi):
        lahde = "".join(lue(n).replace("require.main === module", "false") + "\n" for n in ("pelaajat.js", "yhdistelmat.js"))
        # Oma lohko: pelaajat.js:n nimet eivät törmää testin apunimiin
        ajo = subprocess.run([NODE, "-", KANSIO], input=lahde + "{" + ALKU + koodi + "}", capture_output=True,
                             encoding="utf-8", timeout=60)
        self.assertEqual(ajo.returncode, 0, ajo.stderr)
        return json.loads(ajo.stdout)

    def test_yhdesta_pelista_vain_yksi_pelaaja(self):
        # Käyttäjän sääntö 25.12.2026: ei kahta pelaajaa samasta pelistä, ei myöskään vastakkaisista joukkueista
        tulos = self.aja("""
          const a = osa("1", 1, 0.5, 2.2), oma = osa("1", 2, 0.5, 2.2), vastus = osa("1", 3, 0.5, 2.2, 0.5, { pelaaja: { id: 3, nimi: "V", joukkue: "Ilves" } });
          const toinen = osa("2", 4, 0.5, 2.2), nhl = osa("1", 1, 0.5, 2.2, 0.5, { sarja: "NHL" }), sama = osa("3", 1, 0.5, 2.2);
          js([[a, oma], [a, vastus], [a, sama], [a, toinen], [a, nhl], [a, toinen, nhl], [a, toinen, vastus]].map(o => [Y.sopivat(o), Y.laskeLappu(o, null) !== null]));""")
        self.assertEqual(tulos, [[x, x] for x in (False, False, False, True, True, True, False)])

    def test_liigan_ja_nhln_pelaaja_samalle_lapulle(self):
        tulos = self.aja("""
          const l = osa("1", 1, 0.57, 2.0), n = osa("9", 7, 0.45, 2.9, 0.45, { sarja: "NHL" });
          js(Y.rakenna([l, n], A).lista.map(y => [y.osat.map(o => o.sarja).sort(), y.tn, y.value, y.luokka]));""")
        self.assertEqual([tulos[0][0], tulos[0][3]], [["Liiga", "NHL"], "paras"])
        self.assertAlmostEqual(tulos[0][1], 0.57 * 0.45)
        self.assertAlmostEqual(tulos[0][2], (0.57 * 2.0 * 0.45 * 2.9 - 1) * 100)

    def test_melkein_valueinen_lasketaan_mutta_ei_ehdoteta(self):
        # Käyttäjän esimerkki: 57 % ja value -5 %, toinen 45 % ja value 30 %. Lappu on plussalla, mutta toinen on yksin parempi
        tulos = self.aja("""
          const a = osa("1", 1, 0.57, 0.95 / 0.57), b = osa("2", 2, 0.45, 1.3 / 0.45), kaukana = osa("3", 3, 0.57, 0.9 / 0.57);
          const y = Y.laske([a, b]), v = Y.vertaaYksin(y), r = Y.rakenna([a, b, kaukana], A), t = Y.tuplausvertailu([a, b, kaukana], A);
          js([y.tn, y.value, v.kylla, v.syy, v.paras.pelaaja.id, v.heikko.pelaaja.id, r.lista.length, r.laskettu,
              t.map(x => [x.yksin.pelaaja.id, x.tupla, x.lahin.osat[1].pelaaja.id, x.kokeiltu])]);""")
        self.assertAlmostEqual(tulos[0], 0.2565)
        self.assertAlmostEqual(tulos[1], 23.5)
        self.assertEqual(tulos[2:], [False, "heikko", 2, 1, 0, 1, [[2, None, 1, 1]]])

    def test_kayttajan_osumaraja(self):
        self.assertEqual(self.aja("js([[0.2, 5, null], [0.19, 40, 0.19], [0.19, 41, 0.18], [0.19, 200, null], [0.5, 1, null]].map(([tn, value, varovainen]) => Y.kelpaa({ tn, value, varovainen })));"),
                         [True, False, True, False, True])
        tulos = self.aja("""
          const pieni = Y.rakenna([osa("1", 1, 0.35, 3.2), osa("2", 2, 0.35, 3.2)], A).lista;      // 12 %, value 25 %
          const arvokas = Y.rakenna([osa("1", 1, 0.35, 3.6), osa("2", 2, 0.35, 3.6)], A).lista;    // 12 %, value 59 %
          js([pieni.length, arvokas.length, arvokas[0].luokka]);""")
        self.assertEqual(tulos, [0, 1, "paras"])

    def test_jokainen_veto_kannattava_ja_eri_ottelusta(self):
        tulos = self.aja("""
          const lista = Y.rakenna([osa("1", 1, 0.6, 1.8), osa("1", 2, 0.6, 1.8), osa("2", 3, 0.6, 1.9), osa("3", 4, 0.6, 1.85), osa("4", 5, 0.6, 1.6)], A).lista;
          js(lista.map(y => [y.osat.map(o => o.pelaaja.id).sort(), y.kerroin, y.tn, y.value, y.luokka]));""")
        idt = [r[0] for r in tulos]
        self.assertFalse(any(5 in i or {1, 2} <= set(i) for i in idt))
        self.assertEqual(sorted(len(i) for i in idt), [2] * 5 + [3] * 2)
        tupla = next(r for r in tulos if r[0] == [1, 3])
        self.assertAlmostEqual(tupla[1], 1.8 * 1.9)
        self.assertAlmostEqual(tupla[2], 0.36)
        self.assertAlmostEqual(tupla[3], (0.36 * 3.42 - 1) * 100)

    def test_varovainen_arvio_erottaa_epavarmat(self):
        self.assertEqual(self.aja("""js([[0.6, 0.6], [0.6, 0.5], [0.6, null]].map(([v1, v2]) =>
          Y.rakenna([osa("1", 1, 0.6, 1.8, v1), osa("2", 2, 0.6, 1.8, v2)], A).lista[0].luokka));"""), ["paras", "epavarma", "epavarma"])
        # Marginaali tasan molemmille puolille: 1/2,0 + 1/1,8 -> 47,2 %
        reilu = (1 / 2.0) / (1 / 2.0 + 1 / 1.8)
        self.assertAlmostEqual(self.aja(f"js(Y.tasanReilu(2.0, {reilu}));"), 0.5 - (0.5 + 1 / 1.8 - 1) / 2)

    def test_tuplausvertailu(self):
        tulos = self.aja("""
          const osat = [osa("1", 1, 0.6, 1.8), osa("2", 2, 0.8, 1.35), osa("3", 3, 0.5, 2.4), osa("1", 4, 0.9, 1.3)];
          const r = Y.tuplausvertailu(osat, A).find(x => x.yksin.pelaaja.id === 1);
          const heikko = Y.tuplausvertailu([osat[0], osa("2", 2, 0.8, 1.35, 0.7)], A).find(x => x.yksin.pelaaja.id === 1);
          js([r.tupla.osat[1].pelaaja.id, r.yksin.tn - r.tupla.tn, r.tupla.value > r.yksin.value, heikko.tupla]);""")
        # Vedon 3 pari laskisi osumaa 30 %-yksikköä, vedon 4 on samasta ottelusta
        self.assertEqual(tulos[0], 2)
        self.assertAlmostEqual(tulos[1], 0.12)
        self.assertEqual(tulos[2:], [True, None])

    def test_epicbet_ensin_ja_sama_yhtio(self):
        tulos = self.aja("""
          const ottelut = [peli("1", "Tappara", "Ilves", [pelaaja(1, "Aku Ankka", 0.6)]), peli("2", "HIFK", "TPS", [pelaaja(2, "Iines Ankka", 0.6, "HIFK")])];
          const unibet = { "1": { "aku ankka": [1.7, 0.56] }, "2": { "iines ankka": [1.7, 0.56] } };
          const kaikki = liiga(ottelut, { Unibet: unibet, EpicBet: { "1": { "aku ankka": [2.0] }, "2": { "iines ankka": [2.0] } }, Veikkaus: { "1": { "aku ankka": [2.2] } } });
          const ilman = liiga(ottelut, { Unibet: unibet, Veikkaus: { "1": { "aku ankka": [2.1] }, "2": { "iines ankka": [2.1] } } });
          const a = Y.ehdotukset({ Liiga: kaikki }, A, NYT), b = Y.ehdotukset({ Liiga: ilman }, A, NYT);
          const c = Y.ehdotukset({ Liiga: kaikki }, { ...A, yhtio: "Veikkaus" }, NYT);
          js([a.yhtiot, a.tuplat.map(y => [y.yhtio, y.kerroin, y.tn]), Y.muutHinnat(a.tuplat[0], a.osat).map(h => h.yhtio), b.yhtiot, b.tuplat.map(y => y.yhtio), c.tuplat.length,
              a.osat[0].tn, a.osat[0].varovainen]);""")
        self.assertEqual(tulos[0], ["EpicBet"])
        self.assertEqual([r[:2] for r in tulos[1]], [["EpicBet", 4]])
        self.assertAlmostEqual(tulos[1][0][2], tulos[6] ** 2)
        self.assertEqual(tulos[2:6], [["Unibet"], ["Unibet", "Veikkaus"], ["Veikkaus"], 0])
        # Sama tn kuin pelaajavedoissa: markkina painolla 0,9
        logit = lambda p: math.log(p / (1 - p))
        self.assertAlmostEqual(tulos[6], 1 / (1 + math.exp(-(0.9 * logit(0.56) + 0.1 * logit(0.6)))), 9)
        # Suosikilla tasan jaettu marginaali antaisi suuremman arvion: varovainen ei koskaan ylitä perusarviota
        self.assertEqual(tulos[7], tulos[6])

    def test_pitka_kerroin_saa_pienemman_varovaisen_arvion(self):
        tulos = self.aja("""
          const m = liiga([peli("1", "Tappara", "Ilves", [pelaaja(1, "Aku Ankka", 0.2)])], { Unibet: { "1": { "aku ankka": [4.5, 0.21] } }, EpicBet: { "1": { "aku ankka": [5.0] } } });
          const o = Y.ehdotukset({ Liiga: m }, A, NYT).osat[0]; js([o.tn, o.varovainen]);""")
        self.assertLess(tulos[1], tulos[0] - 0.005)

    def test_ajat_kokoonpanot_ja_poissaolot(self):
        tulos = self.aja("""
          const hinnat = { EpicBet: Object.fromEntries("123456".split("").map(i => [i, { "aku ankka": [2.0] }])) };
          const p = (i, lisa) => ({ ...peli(String(i), "Tappara", "Ilves", [pelaaja(1, "Aku Ankka", 0.6)]), ...lisa });
          const m = liiga([p(1), p(2, { alkaa: new Date(NYT - 6e4).toISOString() }), p(3, { alkaa: new Date(NYT + 60 * 36e5).toISOString() }),
            p(4, { kokoonpano: false, ennakko: true }), p(5, { paattynyt: true }), p(6, { pelaajat: [pelaaja(1, "Aku Ankka", 0.6, "Tappara", { poissaolo: { tyyppi: "loukkaantunut" } })] })], hinnat);
          const pelit = a => Y.ehdotukset({ Liiga: m }, { ...A, ...a }, NYT).osat.map(o => o.ottelu.avain);
          js([pelit({}), pelit({ vahvistetut: true }), pelit({ tunnit: 0 }), pelit({ sarja: "NHL" })]);""")
        self.assertEqual(tulos, [["1", "4"], ["1"], ["1", "3", "4"], []])

    def test_uusi_hinta_nakyy_heti(self):
        # Laskennan aikainen hakumuisti ei saa jäädä päälle
        self.assertEqual(self.aja("""
          const hinnat = { EpicBet: { "1": { "aku ankka": [2.0] } } }, m = liiga([peli("1", "Tappara", "Ilves", [pelaaja(1, "Aku Ankka", 0.6)])], hinnat);
          const kerroin = () => Y.ehdotukset({ Liiga: m }, A, NYT).osat[0].kerroin, a = kerroin();
          m.data.muut.EpicBet.kertoimet["1"]["aku ankka"].pisteet_1.kerroin = 2.4;
          const b = kerroin(); m.data.muut.EpicBet.kertoimet["1"] = { "ankka aku": { pisteet_1: { kerroin: 2.6 } } };
          js([a, b, kerroin(), m.kaikkiKertoimet(m.data.ennusteet.ottelut[0], m.data.ennusteet.ottelut[0].pelaajat[0], "pisteet_1")[0].kerroin]);"""), [2.0, 2.4, 2.6, 2.6])

    def test_lappu(self):
        tulos = self.aja("""
          const a = osa("1", 1, 0.5, 2.2), b = osa("2", 2, 0.5, 2.2), ilman = { ...b, kerroin: null, value: null };
          const y = [Y.laskeLappu([a, b], null), Y.laskeLappu([a, b], 5), Y.laskeLappu([a, ilman], null), Y.laskeLappu([a, ilman], 4)];
          const v = Y.rakennaVeto([a, b], y[0], "EpicBet", 10, NYT);
          js([y.map(x => x.kerroin), Y.vertaaYksin(y[0]).kylla, Y.vertaaYksin(y[2]).syy, v]);""")
        self.assertAlmostEqual(tulos[0][0], 4.84)
        self.assertEqual(tulos[0][1:], [5, None, 4])
        self.assertEqual(tulos[1:3], [True, "hinta puuttuu"])
        veto = tulos[3]
        self.assertEqual((veto["kerroin"], veto["panos"], veto["tn"], veto["value"]), (4.84, 10, 0.25, 21))
        self.assertEqual((veto["osat"][0]["tyyppi"], veto["osat"][0]["raja"], veto["osat"][0]["avain"]), ("pisteet", 1, "1"))

    def test_moottorit_erillaan_ja_tallennus_omaan_tiedostoon(self):
        tulos = self.aja("""
          const l = Y.luoMoottori(koodi, "Liiga"), n = Y.luoMoottori(koodi, "NHL");
          l.data.ennusteet = { ottelut: [] };
          let virhe = ""; try { Y.luoTallentaja("ei osoitetta"); } catch (v) { virhe = v.message; }
          js([l.valinnat.sarja, n.valinnat.sarja, n.data.ennusteet === l.data.ennusteet, typeof Y.luoTallentaja(koodi).muokkaaVetoja, virhe]);""")
        self.assertEqual(tulos, ["Liiga", "NHL", False, "function", "Tallennusosoitetta ei löytynyt."])

    def test_maalivahdit_ja_vaihtelu(self):
        tulos = self.aja("""
          const tiedot = { maalivahdit: { Liiga: { "7": { nimi: "Veini V", pelit: 9 }, "8": { nimi: "Oma O", pelit: 5 } },
            NHL: { joukkueet: { X: { vahdit: [{ id: 5, nimi: "Goalie" }] } }, aloittajat: { n: [5, null] } } } };
          const o = { avain: "1", koti: "Tappara", vieras: "Ilves", vahdit: { "7": 0.2, "8": -0.1 }, oletetut_vahdit: ["Oma O", "Veini V"] };
          const e = { malli: { mv_paino: 0.5, ottelukerroin_paino: 1 } };
          const x = [osa("1", 1, 0.6, 1.8), osa("2", 2, 0.6, 1.8), osa("3", 3, 0.6, 1.8), osa("4", 4, 0.6, 1.8), osa("5", 5, 0.6, 1.8)];
          const lista = Y.vaihtele([[0, 1], [0, 2], [0, 3], [0, 4], [1, 2], [3, 4]].map(p => ({ osat: p.map(i => x[i]) })));
          js([Y.ottelunVahdit("Liiga", o, e, tiedot).map(v => [v.nimi, v.tila, v.vaikutus]),
            Y.ottelunVahdit("Liiga", { ...o, aloittavat_vahdit: [{ id: 8, nimi: "Oma O" }, null] }, e, tiedot).map(v => v.tila),
            Y.ottelunVahdit("NHL", { avain: "n", koti: "X", vieras: "Y" }, e, tiedot), Y.ottelunVahdit("NHL", { avain: "n", koti: "X", vieras: "Y" }, e, null),
            lista.map(y => y.osat.map(q => q.pelaaja.id).join(""))]);""")
        self.assertEqual([r[:2] for r in tulos[0]], [["Oma O", "oletettu"], ["Veini V", "oletettu"]])
        self.assertAlmostEqual(tulos[0][0][2], 5)
        self.assertAlmostEqual(tulos[0][1][2], -10)
        self.assertEqual(tulos[1], ["vahvistettu", "oletettu"])
        self.assertEqual((tulos[2][0]["nimi"], tulos[2][0]["tila"], tulos[2][1]), ("Goalie", "arvio", None))
        self.assertEqual(tulos[3], [None, None])
        self.assertEqual(tulos[4], ["12", "13", "23", "45", "14", "15"])

    def test_jokaisella_lapulla_on_selitys(self):
        # Tekoälyn lause, kun sellainen on, muuten tilastot. Luvut tulevat lapusta, ja teksti suojataan
        tupla, tripla, huono = self.aja("""
          const kausi = { kausi: { ottelut: 20, maalit: 5, syotot: 7 }, viime: { ottelut: 10, maalit: 3, syotot: 2 } };
          const a = osa("1", 1, 0.5, 2.2), b = osa("2", 2, 0.4, 2.75), c = osa("3", 3, 0.5, 2.2);
          a.pelaaja.nimi = "A <b>"; Object.assign(b.pelaaja, kausi); Object.assign(c.pelaaja, kausi);
          aiData = { vedot: {}, pelit: { 1: { aika: "x", uutiset: [], pelaajat: { 1: { arvio: "tukee", teksti: "Nousi <i> ykköseen.", selitys: ["Saa ylivoimaa.", "Kolmas."] } } },
                                         3: { aika: "x", uutiset: [], pelaajat: {} } } };
          js([Y.selitys(Y.laske([a, b])), Y.selitys(Y.laske([a, b, c])), Y.selitys(Y.laske([a, osa("2", 2, 0.4, 2)]))]);""")
        for html in (tupla, tripla, huono):
            self.assertNotRegex(html, r"<i>|A <b>|undefined|NaN|null")
            for merkinta in ("div", "ul", "li", "p"):
                self.assertEqual(len(re.findall(rf"<{merkinta}[ >]", html)), html.count(f"</{merkinta}>"), merkinta)
            self.assertIn("Miksi yhdessä", html)
        self.assertIn("🤖: Nousi &lt;i&gt; ykköseen. Saa ylivoimaa.</li>", tupla)
        self.assertNotIn("Kolmas.", tupla)
        self.assertIn("Kaudella 20 peliä, 5 maalia, 7 syöttöä ja viimeiset 10 peliä 3 maalia, 2 syöttöä.", tupla)
        self.assertIn("50 % × 40 % = 20 %", tupla)
        self.assertIn("helpoimmin P2, joka osuu 40 %", tupla)
        self.assertIn("hyvä veto myös yksin", tupla)
        self.assertEqual(tripla.count("Kaudella 20 peliä"), 2)               # "ei omaa uutista" ei riitä selitykseksi
        self.assertIn("kaikkien kolmen", tripla)
        self.assertNotIn("hyvä veto myös yksin", huono)                       # miinusvetoa ei kehuta

    def test_sivun_tunnisteet(self):
        html, koodi = lue("index.html"), lue("yhdistelmat.js")
        for tunnus in set(re.findall(r'el\("([^"]+)"\)', koodi)):
            self.assertEqual(html.count(f'id="{tunnus}"'), 1, tunnus)
        self.assertLess(html.index("pelaajat.js?v="), html.index("yhdistelmat.js?v="))


class TaustatiedotTesti(unittest.TestCase):
    def veto(self, osat, kerroin=4.0):
        return {"id": "a", "panos": 10, "kerroin": kerroin, "osat": [
            {"avain": a, "alkaa": "2026-12-20T17:00:00Z", "pelaaja_id": p, "tyyppi": t, "raja": r, "kerroin": k} for a, p, t, r, k in osat]}

    def ratkaise(self, osat):
        tilastot = {"g1": {1: (1, 0, 3), 2: (0, 0, 1)}, "g2": {3: (0, 2, 5)}}
        with mock.patch.object(yt.pelaajatulokset, "tulevaisuudessa", return_value=False), \
                mock.patch.object(yt.pelaajatulokset, "pelin_tilasto", side_effect=tilastot.get):
            return yt.ratkaise(self.veto(osat))

    def test_ratkaisu(self):
        maali, syotot = ("g1", 1, "maalit", 1, 2.0), ("g2", 3, "syotot", 2, 2.0)
        r = self.ratkaise([maali, syotot])
        self.assertEqual((r["tila"], r["voitto"], r["osat"]), ("osui", 30.0, [["osui", 1], ["osui", 2]]))
        self.assertEqual(self.ratkaise([maali, ("g2", 3, "laukaukset", 6, 2.0)])["voitto"], -10)
        self.assertIsNone(self.ratkaise([maali, ("g3", 9, "maalit", 1, 2.0)]))
        self.assertEqual(self.ratkaise([("g1", 2, "pisteet", 1, 2.0), ("g3", 9, "maalit", 1, 2.0)])["tila"], "ei osunut")

    def test_pelaamaton_pelaaja(self):
        maali = ("g1", 1, "maalit", 1, 2.0)
        r = self.ratkaise([maali, ("g2", 99, "maalit", 1, 2.0)])
        self.assertEqual((r["tila"], r["kerroin"], r["voitto"]), ("osui", 2.0, 10.0))
        # Samassa ottelussa säännöt vaihtelevat: tarkistetaan yhtiöltä, myös kun toinen veto meni ohi
        self.assertEqual(self.ratkaise([maali, ("g1", 99, "maalit", 1, 2.0)])["tila"], "tarkista")
        self.assertEqual(self.ratkaise([("g1", 2, "maalit", 1, 2.0), ("g1", 99, "maalit", 1, 2.0)])["tila"], "tarkista")
        self.assertEqual(self.ratkaise([("g1", 98, "maalit", 1, 2.0), ("g2", 99, "maalit", 1, 2.0)])["voitto"], 0)

    def test_nhl_aloittaja(self):
        j = {"aloitukset": [["2026-12-0%d" % i, v] for i, v in enumerate([1, 1, 2, 1, 1], 1)]}
        self.assertEqual([yt.nhl_aloittaja(j, False), yt.nhl_aloittaja(j, True), yt.nhl_aloittaja({"aloitukset": []}, True)], [1, 2, None])
        ottelut = [{"avain": "x", "koti": "A", "vieras": "B", "eilen": [True, False]}]
        self.assertEqual(yt.aloittajat(ottelut, {"A": j}), {"x": [2, None]})

    def test_nhl_tilastot(self):
        rivi = {"gameId": 1, "gameDate": "2026-12-01", "teamAbbrev": "AAA", "playerId": 5, "goalieFullName": "G", "gamesStarted": 1,
                "shotsAgainst": 30, "goalsAgainst": 3, "timeOnIce": 3600}
        j = yt.nhl_joukkueet([dict(rivi, gameId=2, gameDate="2026-12-03", goalsAgainst=0), rivi], {"AAA": "Aat"})
        v = j["Aat"]["vahdit"][0]
        self.assertEqual((v["torjunta"], v["paastetyt_60"], v["viimeksi"], v["aloitukset"]), (0.95, 1.5, "2026-12-03", 2))

    def test_tuoretta_tilastoa_ei_haeta_uudelleen(self):
        nyt = yt.datetime(2026, 12, 25, 12, tzinfo=yt.timezone.utc)
        vanha = {"NHL": {"haettu": "2026-12-25T10:30:00+00:00", "joukkueet": {}}}
        with mock.patch.object(yt, "hae_nhl_vahdit", side_effect=AssertionError("haku")):
            self.assertEqual(yt.maalivahdit(vanha, nyt)["NHL"]["haettu"], vanha["NHL"]["haettu"])


if __name__ == "__main__":
    unittest.main()
