import json
import math
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import pelaajamalli as pm

# Liigan pelaajamallin haastaja (versio 8): tasokorjaus laukauksista, xG:stä, peliajasta ja Corsista. Ei verkkoa.

HETKI = date(2026, 12, 23)
# m, s, peliaika, laukaukset, xG peliä kohti
ROOLIT = {"H1": [0.2, 0.3, 1000, 2.0, 0.2], "H2": [0.1, 0.2, 800, 1.5, 0.1]}
TAHDIT = {"H1": (0.2, 0.3), "H2": (0.1, 0.2)}


def historia(n=20, rooli="H1", m=0, s=0, tilasto=(1000, 2, 0.2, 10, 10)):
    return [(HETKI - timedelta(days=2 * (n - i)), 2027, rooli, m, s, tilasto) for i in range(n)]


class TasokorjausTesti(unittest.TestCase):
    def test_ilman_tietoa_ei_korjausta(self):
        self.assertEqual(pm.tasokorjaus([], HETKI, ROOLIT), (1.0, 1.0))
        self.assertEqual(pm.tasokorjaus(historia(tilasto=None), HETKI, ROOLIT), (1.0, 1.0))
        self.assertEqual(pm.tasokorjaus(historia(), HETKI, {}), (1.0, 1.0))

    def test_laukaukset_ja_xg_nostavat_maaleja_mutta_eivat_syottoja(self):
        perus = pm.tasokorjaus(historia(), HETKI, ROOLIT)
        laukoja = pm.tasokorjaus(historia(tilasto=(1000, 4, 0.2, 10, 10)), HETKI, ROOLIT)
        paikat = pm.tasokorjaus(historia(tilasto=(1000, 2, 0.4, 10, 10)), HETKI, ROOLIT)
        self.assertGreater(laukoja[0], perus[0])
        self.assertGreater(paikat[0], perus[0])
        self.assertEqual(laukoja[1], perus[1])
        self.assertEqual(paikat[1], perus[1])

    def test_peliaika_verrataan_pelattuun_rooliin(self):
        # 1000 s on ykkösketjussa tavallista, kakkosketjussa paljon
        ykkonen, kakkonen = [pm.tasokorjaus(historia(rooli=r), HETKI, {
            "H1": ROOLIT["H1"], "H2": [*ROOLIT["H1"][:2], 800, *ROOLIT["H1"][3:]]})[1] for r in ("H1", "H2")]
        self.assertAlmostEqual(kakkonen / ykkonen, (1000 * 5 + 1600) ** 0.781 / (800 * 5 + 1600) ** 0.781, places=6)
        # Vain 5 viime peliä: kasvanut peliaika näkyy heti
        kasvanut = historia()[:-5] + [h[:5] + ((1300, 2, 0.2, 10, 10),) for h in historia()[-5:]]
        self.assertGreater(pm.tasokorjaus(kasvanut, HETKI, ROOLIT)[1], pm.tasokorjaus(historia(), HETKI, ROOLIT)[1])

    def test_peli_ilman_tilastoja_ohitetaan(self):
        # Tilastojen haku voi olla jäljessä: puuttuva peli ei ole nolla laukausta eikä nolla minuuttia
        vajaa = historia() + [(HETKI - timedelta(days=1), 2027, "H1", 0, 0, None)]
        self.assertEqual(pm.tasokorjaus(vajaa, HETKI, ROOLIT), pm.tasokorjaus(historia(), HETKI, ROOLIT))

    def test_roolin_keskiarvo_vain_aiemmista_peleista(self):
        def peli(paiva, laukaukset, t=True):
            return {"paiva": paiva, "kausi": 2027, "rivit": [
                {"id": 1, "rooli": "H1", "m": 1, "s": 0, "t": (900, laukaukset, 0.3, 5, 5) if t else None}]}
        ennen = [peli(HETKI - timedelta(days=3), 3)]
        self.assertEqual(pm.roolien_tilastot(ennen, HETKI), {"H1": [1.0, 0.0, 900.0, 3.0, 0.3]})
        for lisa in (peli(HETKI, 99), peli(HETKI + timedelta(days=1), 99), peli(HETKI - timedelta(days=1), 0, t=False)):
            self.assertEqual(pm.roolien_tilastot(ennen + [lisa], HETKI), pm.roolien_tilastot(ennen, HETKI))


class EnnusteTesti(unittest.TestCase):
    def tasot(self, **muut):
        return pm.pelaajan_tasot(historia(m=1, **muut), HETKI, TAHDIT, 2027, ROOLIT)

    def test_haastaja_ei_muuta_kaytossa_olevaa_mallia(self):
        t = self.tasot(tilasto=(1200, 4, 0.5, 12, 8))
        vanha = pm.tasot(*pm.pelaajan_summat(historia(m=1), HETKI, TAHDIT))
        self.assertEqual(t["taso"], [round(x, 4) for x in vanha])
        korjaus = pm.tasokorjaus(historia(m=1, tilasto=(1200, 4, 0.5, 12, 8)), HETKI, ROOLIT)
        for uusi, v, k in zip(t["haastaja"], vanha, korjaus):
            self.assertAlmostEqual(uusi, v * k, places=3)

    def test_ennuste_ja_varjo_sisaltavat_molemmat_versiot(self):
        t = self.tasot(tilasto=(1200, 4, 0.5, 12, 8))
        p = {"id": 5, "firstName": "A", "lastName": "B", "line": 1, "role": "CENTER", "roleCode": "KH"}
        with mock.patch.object(pm, "pelipaikka", return_value="H"):
            rivi = pm.pelaajan_ennuste(p, "Ässät", 1.1, TAHDIT, t, (0.9, 0.95))
        self.assertAlmostEqual(rivi["tn"]["maalit_1"], 1 - math.exp(-t["taso"][0] * 0.2 * 1.1 * 0.9), places=4)
        self.assertAlmostEqual(rivi["tn_verrokki"]["maalit_1"], 1 - math.exp(-t["haastaja"][0] * 0.2 * 1.1 * 0.9), places=4)
        ennusteet = {"ottelut": [{"avain": "2027_1", "alkaa": "2026-12-23T16:30:00Z", "koti": "Ässät", "vieras": "HPK",
                                  "kokoonpano": True, "pelaajat": [rivi]}]}
        with tempfile.TemporaryDirectory() as kansio, \
                mock.patch.object(pm, "VARJO", os.path.join(kansio, "varjo.json")):
            pm.paivita_varjo(ennusteet, {}, datetime(2026, 12, 23, 12, tzinfo=timezone.utc))
            peli = pm.lue_varjo()["2027_1"]
        self.assertEqual((peli["versio"], peli["verrokki"]["versio"]), (7, 8))
        for lahde, tn in [(peli, rivi["tn"]), (peli["verrokki"], rivi["tn_verrokki"])]:
            self.assertEqual(lahde["ennusteet"], [[5] + [round(tn[t], 4) for t in pm.VARJO_SARAKKEET]])


class DataTesti(unittest.TestCase):
    def test_tilastot_liitetaan_pelaajariveihin(self):
        pelaajat = {"nimet": {}, "pelit": {a: {"alkaa": "2026-12-01T16:30:00Z", "koti": "K", "vieras": "V", "pelaajat": [
            [1, "K", "H", "KH", 1, 1, 0, 0], [2, "V", "H", "KH", 1, 0, 0, 0]]} for a in ("a", "b")}}
        tilastot = {"kentat": ["playerId", "shots", "timeofice", "expectedGoalsPlayer", "corsiFor", "corsiAgainst"],
                    "pelit": {"a": {"alkaa": "x", "pelaajat": [[1, 3, 900, None, 7, 8]]}}}
        with tempfile.TemporaryDirectory() as kansio:
            polut = [os.path.join(kansio, n) for n in ("p.json", "t.json")]
            for polku, sisalto in zip(polut, (pelaajat, tilastot)):
                with open(polku, "w", encoding="utf-8") as tiedosto:
                    json.dump(sisalto, tiedosto)
            with mock.patch.object(pm, "PELAAJADATA", polut[0]), mock.patch.object(pm, "PELITILASTOT", polut[1]):
                pelit, _ = pm.lue_pelit()
        rivit = {(p["avain"], r["id"]): r["t"] for p in pelit for r in p["rivit"]}
        self.assertEqual(rivit, {("a", 1): (900, 3, 0, 7, 8), ("a", 2): (0, 0, 0, 0, 0), ("b", 1): None, ("b", 2): None})


if __name__ == "__main__":
    unittest.main()
