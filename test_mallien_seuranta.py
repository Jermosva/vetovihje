import copy
import json
import math
import random
import unittest
from datetime import datetime, timedelta, timezone

import mallien_seuranta as ms
import pelaajamalli

# Ei verkkoa: varjokirjanpito on käsin tehty tai arvottu tunnetusta todennäköisyydestä


def peli(ennusteet, tulokset, kertoimet=None, **muut):
    return dict({"pvm": "2026-12-01", "versio": 7, "ennusteet": ennusteet, "tulokset": tulokset,
                 "kertoimet": kertoimet or {}, "sarakkeet": ["pisteet_1"]}, **muut)


def arvottu_varjo(peleja, malli):
    # Kambi tietää oikean todennäköisyyden ja lisää marginaalin tasan molemmille. malli(tn, arpa) = mallin arvio
    arpa = random.Random(7)
    varjo = {}
    for i in range(peleja):
        ennusteet, tulokset, kertoimet = [], [], {}
        for pid in range(1, 21):
            tn = arpa.uniform(0.08, 0.6)
            kylla, ei = tn + 0.045, 1 - tn + 0.045
            ennusteet.append([pid, malli(tn, arpa)])
            tulokset.append([pid, int(arpa.random() < tn), 0])
            kertoimet[str(pid)] = {"pisteet_1": [1 / kylla, kylla / (kylla + ei)]}
        pvm = (datetime(2026, 1, 1) + timedelta(days=i)).date().isoformat()
        varjo[f"p{i:04}"] = peli(ennusteet, tulokset, kertoimet, pvm=pvm)
    return varjo


class LaskentaTesti(unittest.TestCase):
    def test_tasan_jaettu_marginaali_on_shinin_menetelma(self):
        def shin(a, b):
            summa, ala, yla = a + b, 0.0, 0.5
            def osuus(z, x):
                return (math.sqrt(z * z + 4 * (1 - z) * x * x / summa) - z) / (2 * (1 - z))
            for _ in range(60):
                z = (ala + yla) / 2
                ala, yla = (z, yla) if osuus(z, a) + osuus(z, b) > 1 else (ala, z)
            return osuus(z, a)
        for kylla, ei in [(1.85, 1.82), (3.8, 1.21), (9.5, 1.01)]:
            suhde = (1 / kylla) / (1 / kylla + 1 / ei)
            self.assertAlmostEqual(ms.reilu_tn(kylla, suhde, "tasan"), shin(1 / kylla, 1 / ei), places=6)
            self.assertEqual(ms.reilu_tn(kylla, suhde, "suhde"), suhde)
            self.assertLessEqual(ms.reilu_tn(kylla, suhde, "tasan"), suhde)

    def test_vali_arpoo_otteluita(self):
        # Saman ottelun rivit ovat samat: 5 riippumatonta havaintoa, ei 500
        rivit = [{"avain": a, "x": a % 2} for a in range(5) for _ in range(100)]
        keski, ala, yla = ms.vali(rivit, lambda r: r["x"])
        self.assertEqual(keski, 0.4)
        self.assertGreater(yla - ala, 0.5)


class RivitTesti(unittest.TestCase):
    def test_pelaamaton_ja_ratkaisematon_jaavat_pois(self):
        varjo = {"a": peli([[1, 0.4], [2, 0.3]], [[1, 0, 1]]), "b": peli([[1, 0.4]], None)}
        self.assertEqual([(r["avain"], r["osui"], r["malli"]) for r in ms.lue_rivit(varjo, {})], [("a", 1, 0.4)])

    def test_clv_vain_ennen_pelia_myohemmin_haetusta_hinnasta(self):
        def aika(tunti):
            return datetime(2026, 12, 1, tunti, tzinfo=timezone.utc).isoformat()
        def kuva(tunti, kerroin):
            return {"aika": aika(tunti), "alkaa": aika(16), "kambi_haettu": aika(tunti), "kambi": {"1": {"pisteet_1": [kerroin, 0.5]}}}
        varjo = {"a": peli([[1, 0.5]], [[1, 1, 0]], {"1": {"pisteet_1": [2.2, 0.45]}}, kirjattu=aika(12), kertoimet_haettu=aika(12),
                           vihjeet={"1": {"pisteet_1": ["varma", False]}})}
        for kuvat, clv in [([kuva(11, 9.0)], None), ([kuva(17, 9.0)], None), ([kuva(15, 2.0), kuva(14, 2.1)], 0.1)]:
            tuotto = ms.vihjeiden_tuotto(ms.lue_rivit(varjo, {"a": kuvat}))
            self.assertEqual((tuotto["n"], tuotto["osui"], round(tuotto["roi"][0], 3)), (1, 1, 1.2))
            self.assertEqual(tuotto["clv"] and round(tuotto["clv"]["keski"][0], 3), clv)

    def test_malliversiot_erikseen_eika_varjo_muutu(self):
        varjo = {"a": peli([[1, 0.4]], [[1, 1, 0]]), "b": peli([[1, 0.4]], [[1, 0, 0]], versio=8)}
        ennen = copy.deepcopy(varjo)
        tulos = ms.seuraa(varjo, {})
        self.assertEqual({v: t["osuvuus"]["pisteet_1"]["n"] for v, t in tulos["versiot"].items()}, {"7": 1, "8": 1})
        self.assertEqual(tulos["versiot"]["7"]["osuvuus"]["pisteet_1"]["arvio"], "ei tarpeeksi pelejä")
        self.assertEqual(varjo, ennen)
        json.dumps(tulos)

    def test_jalkikateen_muutettu_ennuste_paljastuu(self):
        varjo = {}
        for tunti, tn in [(10, 0.4), (12, 0.5)]:
            pelaajamalli.lisaa_versio(varjo, "a", {"pvm": "2026-12-01", "versio": 7, "kirjattu": f"2026-12-01T{tunti}:00:00+00:00",
                                                   "kertoimet": {}, "ennusteet": [[1, tn]], "sarakkeet": ["pisteet_1"]})
        varjo["a"]["tulokset"] = [[1, 1, 0]]                            # tulos ja sen korjaus kuuluvat asiaan
        varjo["a"]["tuloshistoria"] = []
        varjo = json.loads(json.dumps(varjo))
        self.assertEqual(ms.muutetut(varjo), [])
        self.assertEqual(len(ms.lue_rivit(varjo, {})), 1)
        for muutos in ({"ennusteet": [[1, 0.9]]}, {"vihjeet": {"1": {"pisteet_1": ["varma", False]}}},
                       {"versiot": [dict(varjo["a"]["versiot"][0], kirjattu="2026-12-01T13:00:00+00:00")]}):
            tulos = ms.seuraa({"a": dict(varjo["a"], **muutos)}, {})
            self.assertEqual((tulos["muutetut"], tulos["versiot"]), (["a"], {}), muutos)


class VersiovertailuTesti(unittest.TestCase):
    def varjo(self, peleja, uusi, vanha):
        varjo = arvottu_varjo(peleja, uusi)
        for avain, p in arvottu_varjo(peleja, vanha).items():
            varjo[avain]["verrokki"] = {"versio": 6, "ennusteet": p["ennusteet"]}
        return varjo

    def test_parempi_versio_tunnistetaan_samoista_vedoista(self):
        def oikea(tn, _):
            return round(tn, 4)

        def vino(tn, _):
            return round(tn + 0.12, 4)
        for uusi, vanha, peleja, odotettu in [(oikea, vino, 80, "versio 7 parempi"), (vino, oikea, 80, "versio 6 parempi"),
                                              (oikea, oikea, 80, "ei todettua eroa"), (oikea, vino, 20, "ei tarpeeksi pelejä")]:
            varjo = self.varjo(peleja, uusi, vanha)
            tulos = ms.seuraa(varjo, {})["versiovertailu"]["7 vs 6"]["pisteet_1"]
            self.assertEqual(tulos["kaikki"]["arvio"], odotettu)
            self.assertEqual((tulos["kaikki"]["n"], tulos["kaikki"]["peleja"]), (peleja * 20, peleja))
            # Sama tulos, kun uudempi versio on haastaja eikä käytössä
            for p in varjo.values():
                p["versio"], p["verrokki"]["versio"] = 6, 7
                p["ennusteet"], p["verrokki"]["ennusteet"] = p["verrokki"]["ennusteet"], p["ennusteet"]
            self.assertEqual(ms.seuraa(varjo, {})["versiovertailu"]["7 vs 6"]["pisteet_1"], tulos)

    def test_hinnoitellut_vedot_erikseen(self):
        varjo = self.varjo(40, lambda tn, _: tn, lambda tn, _: tn + 0.12)
        for p in varjo.values():
            p["kertoimet"] = {pid: k for pid, k in p["kertoimet"].items() if int(pid) <= 5}
        tulos = ms.seuraa(varjo, {})["versiovertailu"]["7 vs 6"]["pisteet_1"]
        self.assertEqual((tulos["kaikki"]["n"], tulos["hinnoitellut"]["n"]), (800, 200))

    def test_ilman_verrokkia_ei_vertailua(self):
        self.assertEqual(ms.seuraa(arvottu_varjo(40, lambda tn, _: tn), {})["versiovertailu"], {})


class EhdotusTesti(unittest.TestCase):
    def test_vinouma_todetaan(self):
        for lisa, arvio in [(0.08, "yliarvioi"), (-0.06, "aliarvioi"), (0.0, "ei todettua vinoumaa")]:
            tulos = ms.seuraa(arvottu_varjo(60, lambda tn, _: round(tn + lisa, 4)), {})
            self.assertEqual(tulos["versiot"]["7"]["osuvuus"]["pisteet_1"]["arvio"], arvio, lisa)

    def test_ehdotus_vaatii_varmistuksen(self):
        # Malli on oikeassa ja nykyinen tapa vino: selvä ero, mutta ehdotus vasta, kun varmistavia pelejä on tarpeeksi
        def oikea(tn, _):
            return round(tn, 4)
        lyhyt = ms.vertaa_vaihtoehtoja(ms.lue_rivit(arvottu_varjo(100, oikea), {}))
        self.assertIsNone(lyhyt["ehdotus"])
        self.assertIn("varmistavia pelejä 40", lyhyt["syy"])
        pitka = ms.vertaa_vaihtoehtoja(ms.lue_rivit(arvottu_varjo(500, oikea), {}))
        self.assertIsNotNone(pitka["ehdotus"], pitka)
        self.assertLess(pitka["ero_varmistuksessa"][2], 0)
        self.assertIsNone(ms.vertaa_vaihtoehtoja(ms.lue_rivit(arvottu_varjo(10, oikea), {}))["ehdotus"])

    def test_sattuma_ei_tuota_ehdotusta(self):
        # Kaikki vaihtoehdot yhtä hyviä: malli = markkina samalla marginaalin poistolla
        varjo = arvottu_varjo(200, lambda tn, _: round((tn + 0.045) / 1.09, 4))
        for p in varjo.values():
            for tyypit in p["kertoimet"].values():
                tyypit["pisteet_1"][0] = 1 / tyypit["pisteet_1"][1]     # ei marginaalia: tavat ovat samat
        tulos = ms.vertaa_vaihtoehtoja(ms.lue_rivit(varjo, {}))
        self.assertIsNone(tulos["ehdotus"], tulos)


if __name__ == "__main__":
    unittest.main()
