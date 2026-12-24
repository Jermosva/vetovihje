import copy
import json
import math
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import nhl_pelaajamalli as nhl
import pelaajamalli
import pelaajatulokset
import poisson_malli

# Testit eivät käytä verkkoa: kaikki haut korvataan valmiilla vastauksilla

NIMET = {"TOR": "Toronto Maple Leafs", "BOS": "Boston Bruins"}

TAHDIT = {"m": 0.0003, "s": 0.0005, "l": 0.002}
PERUS = dict(TAHDIT, toi=1000, yv_toi=100, tk=TAHDIT, yv=TAHDIT)
HETKI = date(2026, 12, 23)


def rivi(peli_id, pelaaja_id, puoli, pvm="2026-12-21", m=0, s=0, l=2, toi=1000.0, paikka="C", yv=(0, 0, 0, 0)):
    # Rivi kuten hae_jakso: NHL:n skater/summary ja skater/powerplay yhdessä. yv = (aika, maalit, syötöt, laukaukset)
    oma, muu = ("TOR", "BOS") if puoli == "H" else ("BOS", "TOR")
    return {"gameId": peli_id, "playerId": pelaaja_id, "homeRoad": puoli, "teamAbbrev": oma,
            "opponentTeamAbbrev": muu, "gameDate": pvm, "positionCode": paikka, "goals": m,
            "assists": s, "shots": l, "timeOnIcePerGame": toi, "ppPoints": yv[1] + yv[2],
            "ppTimeOnIce": yv[0], "ppGoals": yv[1], "ppAssists": yv[2], "ppShots": yv[3],
            "skaterFullName": "Pelaaja " + str(pelaaja_id)}


def testidata(paivat, viimeisen_maalit=1):
    data = {"nimet": {}, "pelit": {}}
    for i, pvm in enumerate(paivat):
        m = viimeisen_maalit if i == len(paivat) - 1 else 1
        nhl.lisaa_pelit(data, [rivi(i + 1, 1, "H", pvm, m=m, s=1), rivi(i + 1, 2, "H", pvm, s=1, paikka="D"),
                               rivi(i + 1, 3, "R", pvm, m=1), rivi(i + 1, 4, "R", pvm, m=1, s=1, paikka="D")])
    return data


def historia(*pelit):
    # Pelejä vanhimmasta uusimpaan kuten nhl.historiarivi: (maalit, syötöt, laukaukset, aika, yv-aika, yv-m, yv-s, yv-l)
    return [(HETKI - timedelta(days=len(pelit) - i), 2027) + tuple(p) + (0,) * (8 - len(p)) for i, p in enumerate(pelit)]


def joukkuetulokset(paivat, viimeisen_maalit=3, jatkoaika=False):
    # Samat muunnokset kuin poisson_malli.hae_pelit("NHL")
    pelit = [poisson_malli.muunna_nhl({"teamFullName": NIMET["TOR"], "opponentTeamAbbrev": "BOS", "gameDate": pvm,
                                       "goalsFor": viimeisen_maalit if pvm == paivat[-1] else 3, "goalsAgainst": 2,
                                       "wins": 1, "winsInRegulation": 0 if jatkoaika else 1, "otLosses": 0},
                                      NIMET) for pvm in paivat]
    poisson_malli.aseta_xg(pelit, 0)
    return pelit


class MalliTesti(unittest.TestCase):
    def test_uusi_pelaaja_on_pelipaikan_keskitasoa(self):
        lam, _ = nhl.pelaajan_odotus([], HETKI, PERUS)
        vanha, _ = nhl.pelaajan_odotus_v1([], HETKI, PERUS)
        for avain, odotettu in [("m", 0.3), ("s", 0.5), ("l", 2.0)]:
            self.assertAlmostEqual(vanha[avain], odotettu)
            self.assertAlmostEqual(lam[avain], odotettu * math.exp(nhl.ASETUKSET["taso"][avain]))

    def test_tahti_kutistuu_kohti_keskitasoa(self):
        pelit = historia(*[(1, 0, 4, 1000, 100)] * 5)
        for malli in (nhl.pelaajan_odotus, nhl.pelaajan_odotus_v1):
            lam, _ = malli(pelit, HETKI, PERUS)
            self.assertGreater(lam["m"], 0.3)
            self.assertLess(lam["m"], 1.0)       # raaka tahti olisi 1 maali per peli
            self.assertLess(lam["s"], 0.5)

    def test_ottelukerroin_ei_koske_laukauksia(self):
        for malli, a in [(nhl.pelaajan_odotus, nhl.ASETUKSET), (nhl.pelaajan_odotus_v1, nhl.ASETUKSET_V1)]:
            tavallinen, _ = malli([], HETKI, PERUS)
            lam, _ = malli([], HETKI, PERUS, kerroin=1.2)
            for avain in "ms":
                self.assertAlmostEqual(lam[avain], tavallinen[avain] * 1.2 ** a["ottelukerroin"])
            self.assertAlmostEqual(lam["l"], tavallinen["l"])

    def test_ylivoima_lasketaan_erikseen(self):
        # Samat tehot ja sama kokonaisaika. Ylivoimalla syntyneet maalit eivät nosta muun pelin tahtia
        perus = dict(PERUS, yv={"m": 0.0015, "s": 0.0025, "l": 0.006})
        ylivoimalla = historia(*[(1, 0, 3, 1000, 200, 1, 0, 1)] * 20)
        tasakentin = historia(*[(1, 0, 3, 1000, 200, 0, 0, 1)] * 20)
        yv, tk = [nhl.pelaajan_odotus(h, HETKI, perus)[0]["m"] for h in (ylivoimalla, tasakentin)]
        self.assertLess(yv, tk)        # vähemmän ylivoima-aikaa -> osa maaleista on tuuria
        self.assertEqual(*[nhl.pelaajan_odotus_v1(h, HETKI, perus)[0]["m"] for h in (ylivoimalla, tasakentin)])
        # Ylivoiman menetys viime peleissä laskee odotusta heti, vaikka kokonaisaika ei muutu
        pudonnut = ylivoimalla[:-5] + [h[:6] + (0, 0, 0, 0) for h in ylivoimalla[-5:]]
        self.assertLess(nhl.pelaajan_odotus(pudonnut, HETKI, perus)[0]["s"],
                        nhl.pelaajan_odotus(ylivoimalla, HETKI, perus)[0]["s"])

    def test_odotettu_peliaika_painottaa_viime_peleja(self):
        a = nhl.ASETUKSET
        self.assertEqual(nhl.odotettu_aika([], 900, a), 900)
        self.assertAlmostEqual(nhl.odotettu_aika([1000] * 30, 1000, a), 1000)
        nousussa = nhl.odotettu_aika([800] * 17 + [1100] * 3, 900, a)
        self.assertGreater(nousussa, 900)
        self.assertLess(nousussa, 1100)

    def test_vastustajan_paastamat_laukaukset(self):
        def peli(i, koti, vieras, k, v):
            return {"paiva": HETKI - timedelta(days=i), "kausi": 2027, "koti": koti, "vieras": vieras,
                    "laukaukset": {koti: k, vieras: v}}
        pelit = [peli(i, "TOR", "BOS", 40, 20) for i in range(1, 21)]
        tasot = nhl.laukaustasot(pelit, HETKI)
        self.assertGreater(tasot["BOS"], 0)        # Boston päästää 40 laukausta
        self.assertLess(tasot["TOR"], 0)
        self.assertLess(tasot["BOS"], math.log(40 / 30))         # kutistuu kohti keskitasoa
        # Ennustettava päivä ja sitä myöhemmät pelit eivät vaikuta
        self.assertEqual(nhl.laukaustasot(pelit + [peli(0, "TOR", "BOS", 0, 90)], HETKI), tasot)
        self.assertEqual(nhl.laukaustasot([], HETKI), {})
        lam, _ = nhl.pelaajan_odotus([], HETKI, PERUS)
        helppo, _ = nhl.pelaajan_odotus([], HETKI, PERUS, vastustajan_laukaukset=tasot["BOS"])
        self.assertGreater(helppo["l"], lam["l"])
        self.assertEqual((helppo["m"], helppo["s"]), (lam["m"], lam["s"]))

    def test_todennakoisyydet(self):
        tn = nhl.todennakoisyydet({"m": 0.3, "s": 0.5, "l": 2.0})
        self.assertAlmostEqual(tn["maalit_1"], 1 - math.exp(-0.3))
        self.assertAlmostEqual(tn["pisteet_1"], 1 - math.exp(-0.8))
        # Laukaukset leveämmästä jakaumasta (versio 3), vanhat versiot Poisson-jakaumasta
        self.assertAlmostEqual(nhl.todennakoisyydet({"m": 0.3, "s": 0.5, "l": 2.0}, None)["laukaukset_2"], 1 - math.exp(-2) * 3)
        self.assertAlmostEqual(tn["laukaukset_1"], 1 - (nhl.LAUKAUS_HAJONTA / (nhl.LAUKAUS_HAJONTA + 2)) ** nhl.LAUKAUS_HAJONTA)
        self.assertGreater(tn["laukaukset_6"], nhl.todennakoisyydet({"m": 0.3, "s": 0.5, "l": 2.0}, None)["laukaukset_6"])
        self.assertGreater(tn["maalit_1"], tn["maalit_2"])
        self.assertGreater(tn["maalit_2"], tn["maalit_3"])

    def test_negatiivinen_binomi_lahestyy_poissonia(self):
        self.assertAlmostEqual(nhl.vahintaan_nb(2.0, 3, 1e6), pelaajamalli.vahintaan(2.0, 3), places=4)
        self.assertLess(nhl.vahintaan_nb(2.0, 1, 3), pelaajamalli.vahintaan(2.0, 1))

    def test_ylivoimapisteet(self):
        perus = dict(PERUS, yv={"m": 0.0015, "s": 0.0025, "l": 0.006})
        kentalla = historia(*[(1, 1, 3, 1000, 200, 1, 1, 1)] * 20)
        lam = nhl.pelaajan_odotus(kentalla, HETKI, perus)[0]
        self.assertTrue(0 < lam["yv"] < lam["m"] + lam["s"])
        sivussa = [h[:6] + (0, 0, 0, 0) for h in kentalla]
        self.assertLess(nhl.pelaajan_odotus(sivussa, HETKI, perus)[0]["yv"], 0.1 * lam["yv"])
        self.assertAlmostEqual(nhl.todennakoisyydet(lam)["yvpisteet_1"], 1 - math.exp(-lam["yv"]))
        self.assertNotIn("yvpisteet_1", nhl.todennakoisyydet(nhl.pelaajan_odotus_v1(kentalla, HETKI, perus)[0], None))
        # Suurempi odotus ei koskaan pienennä arviota, ja kärki kutistuu
        taso = [nhl.yvpisteiden_taso(x / 100) for x in range(0, 200)]
        self.assertEqual(taso, sorted(taso))
        self.assertEqual(taso[0], 0)
        self.assertLess(taso[60], 0.5)

    def test_vali_sisaltaa_ennusteen_ja_kapenee_datan_myota(self):
        lam = {"m": 0.3, "s": 0.5, "l": 2.0, "yv": 0.2}
        tn = nhl.todennakoisyydet(lam)
        leveat = nhl.epavarmuusvalit(lam, dict.fromkeys(lam, 5))
        kapeat = nhl.epavarmuusvalit(lam, dict.fromkeys(lam, 50))
        for avain, (ala, yla) in leveat.items():
            self.assertLess(ala, tn[avain])
            self.assertGreater(yla, tn[avain])
            self.assertLessEqual(kapeat[avain][1] - kapeat[avain][0], yla - ala)

    def test_joukkueiden_nimet(self):
        self.assertTrue(nhl.nhl_sama_joukkue("Toronto Maple Leafs", "TOR Maple Leafs"))
        self.assertTrue(nhl.nhl_sama_joukkue("Montréal Canadiens", "Montreal Canadiens"))
        self.assertFalse(nhl.nhl_sama_joukkue("New York Rangers", "New York Islanders"))
        self.assertFalse(nhl.nhl_sama_joukkue("New York Rangers", None))


class WalkForwardTesti(unittest.TestCase):
    PAIVAT = ["2026-12-0" + str(i) for i in range(1, 8)]

    def odotukset(self, viimeisen_maalit):
        pelit = nhl.lue_pelit(testidata(self.PAIVAT, viimeisen_maalit))
        ennusteet, _ = nhl.keraa_testiin(pelit, date(2026, 12, 3), joukkuetulokset(self.PAIVAT, viimeisen_maalit), NIMET)
        return ennusteet, [nhl.pelaajan_odotus(e["historia"][:e["n"]], e["paiva"], e["perus"], e["kerroin"],
                                               e["laukaustaso"])[0] for e in ennusteet]

    def test_tulos_ei_vuoda_ennusteeseen(self):
        ennusteet, tavallinen = self.odotukset(1)
        _, muutettu = self.odotukset(5)
        self.assertEqual(len(ennusteet), 5 * 4)
        self.assertEqual(tavallinen, muutettu)
        self.assertEqual([e["n"] for e in ennusteet[::4]], [2, 3, 4, 5, 6])

    def test_joukkuemalli_saa_60_minuutin_tulokset(self):
        # Jatkoajalla 3–2 päättynyt peli oli 60 minuutin jälkeen 2–2, vaikka pelaajien maaleja on enemmän
        with mock.patch.object(poisson_malli, "sovita", wraps=poisson_malli.sovita) as sovita:
            nhl.keraa_testiin(nhl.lue_pelit(testidata(self.PAIVAT)), date(2026, 12, 3),
                              joukkuetulokset(self.PAIVAT, jatkoaika=True), NIMET)
        self.assertEqual(sovita.call_count, 5)
        for kutsu in sovita.call_args_list:
            aiemmat, hetki = kutsu[0]
            self.assertTrue(aiemmat)
            for p in aiemmat:
                self.assertEqual((p["k60"], p["v60"], p["k_malli"], p["v_malli"]), (2, 2, 2, 2))
                self.assertLess(p["paiva"].date(), hetki.date())        # vain aiemmat pelipäivät

    def test_tuntemattomalle_joukkueelle_ei_ennustetta(self):
        # Kuten tuotannossa: joukkue puuttuu joukkuemallista
        ennusteet, ennustamatta = nhl.keraa_testiin(nhl.lue_pelit(testidata(self.PAIVAT)), date(2026, 12, 3),
                                                    joukkuetulokset(self.PAIVAT), {})
        self.assertEqual((ennusteet, ennustamatta), ([], 5 * 4))

    def test_vajaalla_tulosdatalla_ei_testata(self):
        pelit = nhl.lue_pelit(testidata(self.PAIVAT))
        tulokset = joukkuetulokset(self.PAIVAT)
        self.assertEqual(nhl.puuttuvat_joukkuepelit(pelit, tulokset, NIMET), [])
        self.assertEqual(nhl.puuttuvat_joukkuepelit(pelit, tulokset[1:], NIMET),
                         [(date(2026, 12, 1), NIMET["TOR"], NIMET["BOS"])])
        with mock.patch.object(nhl, "hae_joukkuenimet", return_value=NIMET), \
                mock.patch.object(poisson_malli, "hae_pelit", return_value=tulokset[1:]), \
                mock.patch.object(nhl, "keraa_testiin") as keraa:
            nhl.testaa(pelit)
        keraa.assert_not_called()

    def test_toteutunut_kokoonpano_ei_vuoda_ennusteeseen(self):
        # Viimeisessä pelissä pelaaja 1 puuttuu, pelaaja 5 on uusi ja pelaajan 2 pelipaikka on eri
        data = testidata(self.PAIVAT)
        tulokset = joukkuetulokset(self.PAIVAT)
        ennen, _ = nhl.keraa_testiin(nhl.lue_pelit(data), date(2026, 12, 7), tulokset, NIMET)
        pelaajat = data["pelit"]["7"]["pelaajat"]
        pelaajat[0][0] = 5
        pelaajat[1][2] = "H"
        jalkeen, ennustamatta = nhl.keraa_testiin(nhl.lue_pelit(data), date(2026, 12, 7), tulokset, NIMET)
        self.assertEqual([(e["id"], e["perus"], e["n"]) for e in jalkeen], [(e["id"], e["perus"], e["n"]) for e in ennen])
        self.assertEqual([e["id"] for e in jalkeen if not e["pelasi"]], [1])
        self.assertEqual(ennustamatta, 1)
        self.assertEqual(nhl.pisteyta(jalkeen)["maalit_1"]["n"], 3)      # pelaamattoman veto mitätöityy

    def test_vain_logloss_rajataan(self):
        ennusteet, _ = self.odotukset(1)
        rivi = dict(next(e for e in ennusteet if e["pelasi"]), m=0)
        with mock.patch.object(nhl, "todennakoisyydet", return_value=dict.fromkeys(nhl.TESTIVEDOT, 1.0)):
            tulos = nhl.pisteyta([rivi])["maalit_1"]
        self.assertEqual(tulos["brier"], 1.0)
        self.assertEqual(tulos["lokerot"][9][1], 1.0)
        self.assertTrue(math.isfinite(tulos["logloss"]))

    def test_pisteytys(self):
        ennusteet, _ = self.odotukset(1)
        tulos = nhl.pisteyta(ennusteet)
        self.assertEqual(tulos["maalit_1"]["n"], 20)
        self.assertEqual(sum(l[0] for l in tulos["maalit_1"]["lokerot"].values()), 20)
        self.assertGreater(tulos["maalit_1"]["logloss"], 0)
        # Vertailuversiot pisteytetään samoista ennusteista
        maarat = {malli: nhl.pisteyta(ennusteet, malli)["pisteet_1"] for malli in (0, nhl.VERROKKI, nhl.VERSIO)}
        self.assertEqual({t["n"] for t in maarat.values()}, {20})
        self.assertEqual(len({t["logloss"] for t in maarat.values()}), 3)


class DataTesti(unittest.TestCase):
    def setUp(self):
        uni = mock.patch("time.sleep")
        uni.start()
        self.addCleanup(uni.stop)

    def test_pelipaiva_vaihtuu_klo_10_utc(self):
        self.assertEqual(nhl.nhl_paiva(datetime(2026, 12, 23, 8, tzinfo=timezone.utc)), date(2026, 12, 22))
        self.assertEqual(nhl.nhl_paiva(datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)), HETKI)

    def test_sivutus(self):
        sivut = [{"total": 3, "data": [rivi(1, 1, "H"), rivi(1, 2, "H")]}, {"total": 3, "data": [rivi(1, 3, "R")]}]
        with mock.patch.object(nhl, "hae", side_effect=sivut) as hae:
            self.assertEqual(len(nhl.hae_rivit("2026-12-21", "2026-12-21")), 3)
        self.assertIn("start=2", hae.call_args[0][0])
        from urllib.parse import parse_qs, urlsplit
        haku = parse_qs(urlsplit(hae.call_args[0][0]).query)
        self.assertEqual(haku["cayenneExp"], [
            'gameDate<="2026-12-21 23:59:59" and gameDate>="2026-12-21" and gameTypeId=2'])

    def test_vajaa_tai_tuplattu_haku_hylataan(self):
        for sivut in ([{"total": 3, "data": [rivi(1, 1, "H")]}, None],
                      [{"total": 3, "data": [rivi(1, 1, "H")]}, {"total": 3, "data": []}],
                      [{"total": 2, "data": [rivi(1, 1, "H"), rivi(1, 1, "H")]}]):
            with mock.patch.object(nhl, "hae", side_effect=sivut):
                self.assertIsNone(nhl.hae_rivit("2026-12-21", "2026-12-21"))

    def test_ylivoima_yhdistetaan_samalle_riville(self):
        yv_kentat = ("ppTimeOnIce", "ppGoals", "ppAssists", "ppShots")
        rivit = [rivi(1, 1, "H", m=1, yv=(200.4, 1, 0, 3)), rivi(1, 3, "R")]
        perus = [{k: v for k, v in r.items() if k not in yv_kentat} for r in rivit]
        # Ylivoimaraportti voi olla eri järjestyksessä
        yv = [{k: r[k] for k in ("gameId", "playerId") + yv_kentat} for r in reversed(rivit)]

        def haku(vastaukset):
            def hae(osoite):
                sivu = vastaukset["powerplay" if "skater/powerplay" in osoite else "summary"]
                return None if sivu is None else {"total": len(sivu), "data": sivu}
            with mock.patch.object(nhl, "hae", side_effect=hae):
                return nhl.hae_jakso("2026-12-21", "2026-12-21")
        data = {"nimet": {}, "pelit": {}}
        nhl.lisaa_pelit(data, haku({"summary": perus, "powerplay": yv}))
        pelaajat = data["pelit"]["1"]["pelaajat"]
        self.assertEqual(pelaajat[0], [1, "K", "H", 1, 0, 2, 1000, 1, 200, 1, 0, 3])
        self.assertEqual({len(r) for r in pelaajat}, {nhl.RIVIN_PITUUS})
        # Puuttuva ylivoimatieto ei saa muuttua nollaksi
        self.assertIsNone(haku({"summary": perus, "powerplay": yv[:1]}))
        self.assertIsNone(haku({"summary": perus, "powerplay": None}))
        self.assertEqual(haku({"summary": [], "powerplay": None}), [])

    def test_vanhat_rivit_haetaan_uudelleen(self):
        data = testidata(["2026-12-01", "2026-12-10", "2026-12-20"])
        for r in data["pelit"]["2"]["pelaajat"]:
            del r[8:]                                    # version 1 rivi ilman ylivoimaa
        nyt = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        with mock.patch.object(nhl, "lue", return_value=data), mock.patch.object(nhl, "tallenna_data"), \
                mock.patch.object(nhl, "hae_rivit", return_value=[]) as haku:
            nhl.paivita_data(nyt)
        self.assertEqual(haku.call_args_list[0][0], (date(2026, 12, 10), date(2026, 12, 16)))

    def test_peli_ilman_toista_joukkuetta_ohitetaan(self):
        data = {"nimet": {}, "pelit": {}}
        nhl.lisaa_pelit(data, [rivi(1, 1, "H"), rivi(2, 1, "H"), rivi(2, 3, "R"), rivi(2, 5, "R", toi=0)])
        self.assertEqual(list(data["pelit"]), ["2"])
        self.assertEqual(len(data["pelit"]["2"]["pelaajat"]), 2)
        self.assertEqual((data["pelit"]["2"]["koti"], data["pelit"]["2"]["vieras"]), ("TOR", "BOS"))

    def test_virhe_katkaisee_haun_eika_jata_aukkoa(self):
        nyt = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        with mock.patch.object(nhl, "lue", return_value=testidata(["2026-12-01"])), \
                mock.patch.object(nhl, "tallenna_data"), \
                mock.patch.object(nhl, "hae_rivit", side_effect=[[], None]) as haku:
            _, onnistui = nhl.paivita_data(nyt)
        self.assertFalse(onnistui)
        self.assertEqual(haku.call_count, 2)
        self.assertEqual(haku.call_args_list[0][0], (date(2026, 11, 28), date(2026, 12, 4)))


class EnnusteTesti(unittest.TestCase):
    NYT = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
    PMALLI = {"koti_ka": 3.1, "vieras_ka": 2.9, "vasymys": 0.04,
              "hyok": {"Toronto Maple Leafs": 1.1, "Boston Bruins": 1.0},
              "puol": {"Toronto Maple Leafs": 1.0, "Boston Bruins": 0.9}}

    def vastaus(self, osoite):
        if osoite.endswith("/team"):
            return {"data": [{"triCode": "TOR", "fullName": "Toronto Maple Leafs"},
                             {"triCode": "BOS", "fullName": "Boston Bruins"}]}
        if "/schedule/" in osoite:
            peli = {"id": 2026020500, "gameType": 2, "gameState": "FUT", "startTimeUTC": "2026-12-24T00:00:00Z",
                    "homeTeam": {"abbrev": "TOR"}, "awayTeam": {"abbrev": "BOS"}}
            return {"gameWeek": [{"date": "2026-12-23", "games": [
                peli, dict(peli, id=2026010001, gameType=1), dict(peli, id=2026020501, gameState="LIVE")]}]}
        if "/roster/TOR/" in osoite:
            return {"forwards": [{"id": 1}], "defensemen": []}        # pelaaja 2 on lähtenyt joukkueesta
        if "/roster/BOS/" in osoite:
            return {"forwards": [{"id": 3}], "defensemen": [{"id": 4}]}
        raise AssertionError("Odottamaton haku: " + osoite)

    def ennusteet(self):
        with mock.patch.object(nhl, "hae", side_effect=self.vastaus), mock.patch("time.sleep"):
            return nhl.tee_ennusteet(testidata(["2026-12-20", "2026-12-22"]), self.PMALLI, self.NYT)

    def test_ennusteet(self):
        ottelut = self.ennusteet()["ottelut"]
        self.assertEqual([o["avain"] for o in ottelut], ["NHL_2026020500"])
        self.assertEqual({p["id"] for p in ottelut[0]["pelaajat"]}, {1, 3, 4})
        self.assertEqual(ottelut[0]["eilen"], [True, True])
        self.assertTrue(ottelut[0]["ennakko"])
        self.assertFalse(ottelut[0]["kokoonpano"])
        for pelaaja in ottelut[0]["pelaajat"]:
            for tyyppi, tn in pelaaja["tn"].items():
                self.assertTrue(0 < tn < 1 or tyyppi.startswith("yvpisteet"), tyyppi)      # aineistossa ei ole ylivoimaa

    def test_haun_virhe_ei_tuota_ennusteita(self):
        with mock.patch.object(nhl, "hae", return_value=None):
            self.assertIsNone(nhl.tee_ennusteet(testidata(["2026-12-20"]), self.PMALLI, self.NYT))

    def test_varjo_lukittuu_pelin_alkaessa(self):
        ennusteet = self.ennusteet()
        varjo = {}
        kambi = {"NHL_2026020500": {"1": {"pisteet_1": [1.9, 0.5]}}}
        nhl.paivita_varjo(varjo, ennusteet, kambi, self.NYT)
        self.assertIn("pisteet_1", varjo["NHL_2026020500"]["markkina_tn"]["1"])
        ennen = copy.deepcopy(varjo)
        live = {"NHL_2026020500": {"1": {"pisteet_1": [9.0, 0.1]}}}
        nhl.paivita_varjo(varjo, ennusteet, live, datetime(2026, 12, 24, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(varjo, ennen)

    def test_vihjepaatos_tallentuu_ennen_pelia(self):
        ennusteet = self.ennusteet()
        varjo = {}
        kambi = {"NHL_2026020500": {"1": {"pisteet_1": [9.0, 0.5], "laukaukset_2": [9.0, None],
                                             "laukaukset_1": [9.0, None]}, "3": {"pisteet_1": [1.01, 0.5]}}}
        nhl.paivita_varjo(varjo, ennusteet, kambi, self.NYT)
        vihjeet = varjo["NHL_2026020500"]["vihjeet"]
        self.assertEqual({pid: list(v) for pid, v in vihjeet.items()}, {"1": ["pisteet_1", "laukaukset_2"]})     # EI_VIHJEITA
        self.assertEqual(vihjeet["1"]["pisteet_1"][0], "varma")
        # Säännöt muuttuvat ja peli alkaa: kirjattu päätös ei muutu
        ennen = copy.deepcopy(varjo)
        with mock.patch.object(pelaajamalli, "VARMA_MIN_VALUE", 99):
            nhl.paivita_varjo(varjo, ennusteet, kambi, datetime(2026, 12, 24, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(varjo, ennen)

    def test_kertoimien_kayttoonotto_valittyy_sivulle(self):
        self.assertIs(self.ennusteet()["kertoimet_kaytossa"], False)
        with mock.patch.object(nhl, "KERTOIMET_KAYTOSSA", True):
            self.assertIs(self.ennusteet()["kertoimet_kaytossa"], True)

    def test_varjoon_kaikki_rajat(self):
        varjo = {}
        nhl.paivita_varjo(varjo, self.ennusteet(), {}, self.NYT)
        peli = varjo["NHL_2026020500"]
        self.assertEqual(set(peli["sarakkeet"]), {t + "_" + str(k) for t, r in nhl.RAJAT.items() for k in r})
        # Sivu lukee neljä ensimmäistä paikan mukaan
        self.assertEqual(peli["sarakkeet"][:4], ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2"])
        self.assertEqual(pelaajamalli.VARJO_SARAKKEET[:4], pelaajatulokset.PERUS_SARAKKEET)
        for rivi_ in peli["ennusteet"] + peli["verrokki"]["ennusteet"]:
            self.assertEqual(len(rivi_), 1 + len(peli["sarakkeet"]))

    def test_varjoon_vanha_versio_vertailuun(self):
        varjo = {}
        nhl.paivita_varjo(varjo, self.ennusteet(), {}, self.NYT)
        peli = varjo["NHL_2026020500"]
        self.assertEqual((peli["versio"], peli["verrokki"]["versio"]), (nhl.VERSIO, nhl.VERROKKI))
        self.assertEqual([r[0] for r in peli["verrokki"]["ennusteet"]], [r[0] for r in peli["ennusteet"]])
        self.assertNotEqual(peli["verrokki"]["ennusteet"], peli["ennusteet"])

    def test_vanhentuneella_joukkuemallilla_ei_ennusteta(self):
        for laskettu, odotettu in [(self.NYT.isoformat(), 0), ("2026-10-20T10:00:00+00:00", 1), (None, 1)]:
            with tempfile.TemporaryDirectory() as kansio, mock.patch.object(nhl, "NHL_KAYTOSSA", True), \
                    mock.patch.object(nhl, "ENNUSTEET", os.path.join(kansio, "e.json")), \
                    mock.patch.object(nhl, "VARJO", os.path.join(kansio, "v.json")), \
                    mock.patch.object(nhl, "datetime", mock.Mock(wraps=datetime, now=lambda tz: self.NYT)), \
                    mock.patch.object(nhl, "lue", side_effect=lambda nimi, oletus: {
                        "NHL": {"laskettu": laskettu}} if nimi == nhl.POISSON else oletus), \
                    mock.patch.object(nhl, "paivita_data", return_value=({"nimet": {}, "pelit": {}}, True)), \
                    mock.patch.object(nhl, "tee_ennusteet", return_value=self.ennusteet()):
                self.assertEqual(nhl.aja(), odotettu)
                self.assertEqual(os.path.exists(nhl.ENNUSTEET), odotettu == 0)

    def test_rajapintojen_tarkistus_loytaa_puuttuvan_kentan(self):
        def hae(osoite):
            if "skater/summary" in osoite:
                return {"total": 1, "data": [{k: v for k, v in rivi(1, 1, "H").items() if k != "shots"}]}
            if "skater/powerplay" in osoite:
                return {"total": 1, "data": [rivi(1, 1, "H")]}
            if "listView" in osoite:
                return {"events": [{"event": {"id": 1, "homeName": "A", "awayName": "B", "start": "x"}}]}
            if "espn" in osoite:
                return None
            if "/roster/" in osoite:
                return {"forwards": [{"id": 1}], "defensemen": [{"id": 2}]}
            return self.vastaus(osoite)
        for kaytossa, odotettu in [(False, ["NHL pelaajarivit"]), (True, ["NHL pelaajarivit", "ESPN poissaolot"])]:
            with mock.patch.object(nhl, "hae", side_effect=hae) as haku, \
                    mock.patch.object(nhl.pelaajauutiset, "POISSAOLOT_KAYTOSSA", kaytossa), \
                    mock.patch.object(nhl, "nhl_verkosta", return_value={1: (0, 0, 1)}) as poytakirja:
                self.assertEqual(nhl.tarkista_rajapinnat(self.NYT), odotettu)
            self.assertEqual(any("espn" in kutsu[0][0] for kutsu in haku.call_args_list), kaytossa)
            poytakirja.assert_called_once_with("NHL_1")

    def test_integraatiot_ovat_oletuksena_pois_paalta(self):
        self.assertEqual((nhl.NHL_KAYTOSSA, nhl.KERTOIMET_KAYTOSSA, nhl.pelaajauutiset.POISSAOLOT_KAYTOSSA),
                         (False, False, False))
        with mock.patch.object(pelaajamalli.requests, "get") as haku, mock.patch.object(nhl, "lue") as luku:
            self.assertEqual(nhl.aja(), 0)
        haku.assert_not_called()
        luku.assert_not_called()

    def test_ennusteet_ilman_kertoimia_ja_poissaoloja(self):
        # Vain NHL:n tilastot päällä: kertoimia tai terveystietoja ei haeta eikä tallenneta
        ennusteet = self.ennusteet()
        with tempfile.TemporaryDirectory() as kansio:
            polku = os.path.join(kansio, "ennusteet.json")
            with mock.patch.object(nhl, "NHL_KAYTOSSA", True), mock.patch.object(nhl, "ENNUSTEET", polku), \
                    mock.patch.object(nhl, "VARJO", os.path.join(kansio, "varjo.json")), \
                    mock.patch.object(nhl, "lue", side_effect=lambda nimi, oletus: {
                        "NHL": {"laskettu": datetime.now(timezone.utc).isoformat()}} if nimi == nhl.POISSON else oletus), \
                    mock.patch.object(nhl, "paivita_data", return_value=({"nimet": {}, "pelit": {}}, True)), \
                    mock.patch.object(nhl, "tee_ennusteet", return_value=ennusteet), \
                    mock.patch.object(pelaajamalli.requests, "get") as haku:
                self.assertEqual(nhl.aja(), 0)
            haku.assert_not_called()
            with open(polku, encoding="utf-8") as tiedosto:
                tallennettu = json.load(tiedosto)
        self.assertEqual(len(tallennettu["ottelut"]), 1)
        self.assertNotIn("poissaololahde", tallennettu)

    def test_varjo_sailyttaa_kertoimen_alkuperaisen_hakuajan(self):
        varjo = {}
        kambi = {"NHL_2026020500": {"1": {"pisteet_1": [1.9, 0.5]}}}
        nhl.paivita_varjo(varjo, self.ennusteet(), kambi, self.NYT, self.NYT - timedelta(minutes=2))
        # Seuraavan ajon haku epäonnistuu ja ennuste muuttuu: kertoimet säilyvät, mutta ne eivät muutu tuoreiksi
        ennusteet = self.ennusteet()
        ennusteet["ottelut"][0]["pelaajat"][0]["tn"]["pisteet_1"] = 0.9
        nhl.paivita_varjo(varjo, ennusteet, {}, self.NYT + timedelta(hours=2))
        versio = varjo["NHL_2026020500"]["versiot"][-1]
        self.assertTrue(versio["kertoimet"])
        self.assertEqual(versio["kertoimet_haettu"], "2026-12-23T11:58:00+00:00")
        self.assertEqual(versio["kirjattu"], "2026-12-23T14:00:00+00:00")

    def test_vanhentunut_kerroin_ei_ole_vihje_uudella_ennusteella(self):
        varjo = {}
        kambi = {"NHL_2026020500": {"1": {"pisteet_1": [9.0, 0.5]}}}
        nhl.paivita_varjo(varjo, self.ennusteet(), kambi, self.NYT)
        ennen = copy.deepcopy(varjo["NHL_2026020500"])
        self.assertTrue(ennen["vihjeet"])
        # Haku epäonnistuu kahdesti: uusi versio jää ilman kertoimia (sama sisältö vain kerran)
        for tunnit in (5, 6):
            nhl.paivita_varjo(varjo, self.ennusteet(), {}, self.NYT + timedelta(hours=tunnit))
            versiot = varjo["NHL_2026020500"]["versiot"]
            self.assertEqual(len(versiot), 1)
            self.assertEqual((versiot[0]["kertoimet"], versiot[0]["kertoimet_haettu"], versiot[0]["markkina_tn"],
                              versiot[0]["vihjeet"]), ({}, None, {}, {}))
            self.assertTrue(versiot[0]["ennusteet"])
        # Uudet kertoimet: vihjepäätös tehdään taas. Seurattava rivi on yhä ensimmäinen
        nhl.paivita_varjo(varjo, self.ennusteet(), kambi, self.NYT + timedelta(hours=7))
        peli = varjo["NHL_2026020500"]
        self.assertEqual(len(peli["versiot"]), 2)
        self.assertTrue(peli["versiot"][-1]["vihjeet"])
        self.assertEqual({k: v for k, v in peli.items() if k != "versiot"}, ennen)

    def test_poissaololistan_pelaaja_ei_ole_vihje(self):
        # Sama sääntö kuin sivun vihjelistoilla. Pelannut merkinnän jälkeen (ristiriita) = merkintä ei ole voimassa
        kambi = {"NHL_2026020500": {"1": {"pisteet_1": [9.0, 0.5]}}}
        for poissaolo, vihje in [(None, True), ({"tila": "Out", "ristiriita": False}, False),
                                 ({"tila": "Out", "ristiriita": True}, True)]:
            ennusteet = self.ennusteet()
            next(p for p in ennusteet["ottelut"][0]["pelaajat"] if p["id"] == 1)["poissaolo"] = poissaolo
            varjo = {}
            nhl.paivita_varjo(varjo, ennusteet, kambi, self.NYT)
            peli = varjo["NHL_2026020500"]
            self.assertEqual(bool(peli["vihjeet"]), vihje, poissaolo)
            self.assertIn(1, [r[0] for r in peli["ennusteet"]])       # ennuste ja kerroin kirjataan silti
            self.assertEqual(peli["kertoimet"], kambi["NHL_2026020500"])

    def test_kirjattu_ennuste_ei_muutu_uudella_ajolla(self):
        def aja(varjo, tunnit, tn, kerroin):
            ennusteet = self.ennusteet()
            next(p for p in ennusteet["ottelut"][0]["pelaajat"] if p["id"] == 1)["tn"]["pisteet_1"] = tn
            kambi = {"NHL_2026020500": {"1": {"pisteet_1": [kerroin, 0.5]}}} if kerroin else {}
            nhl.paivita_varjo(varjo, ennusteet, kambi, self.NYT + timedelta(hours=tunnit))
            return copy.deepcopy(varjo["NHL_2026020500"])
        varjo = {}
        eka = aja(varjo, 0, 0.4, None)
        # Ensimmäinen versio, jossa on kertoimet, lukitaan seurattavaksi. Kerroton ennuste säilyy versiona
        toka = aja(varjo, 1, 0.5, 9.0)
        self.assertEqual(toka["versiot"], [{k: v for k, v in eka.items() if k != "tulokset"}])
        self.assertTrue(toka["vihjeet"])
        # Myöhemmät ajot eivät muuta ennustetta, kerrointa eikä vihjepäätöstä
        kolmas = aja(varjo, 2, 0.1, 1.05)
        self.assertEqual({k: v for k, v in kolmas.items() if k != "versiot"},
                         {k: v for k, v in toka.items() if k != "versiot"})
        self.assertEqual(kolmas["versiot"][0], toka["versiot"][0])
        self.assertEqual([v["kertoimet"] for v in pelaajamalli.varjon_versiot(kolmas)],
                         [{}, {"1": {"pisteet_1": [9.0, 0.5]}}, {"1": {"pisteet_1": [1.05, 0.5]}}])
        # Ratkaisu ja vertailu käyttävät lukittua versiota, vaikka uudempi on olemassa
        varjo["NHL_2026020500"]["tulokset"] = [[1, 1, 0, 2]]
        vertailu = pelaajatulokset.vertaa_malleja(varjo)
        self.assertEqual(vertailu["pisteet_1"]["n"], 1)
        self.assertAlmostEqual(vertailu["pisteet_1"]["malli"][0], 0.5 ** 2)

    def test_varjo_ratkaistaan_datasta(self):
        varjo = {"NHL_1": {"tulokset": None}, "NHL_99": {"tulokset": None}}
        self.assertEqual(nhl.ratkaise_varjo(varjo, testidata(["2026-12-20"]), self.NYT), 1)
        self.assertEqual(varjo["NHL_1"]["tulokset"][0], [1, 1, 1, 2, 0])
        self.assertIsNone(varjo["NHL_99"]["tulokset"])

    def test_korjattu_tilasto_paivittyy_varjoon(self):
        varjo = {"NHL_1": {"ennusteet": [[1, 0.3]], "vihjeet": {}, "tulokset": None}}
        nhl.ratkaise_varjo(varjo, testidata(["2026-12-20"]), self.NYT)
        alkuperainen = copy.deepcopy(varjo["NHL_1"]["tulokset"])
        # Sama tilasto eri järjestyksessä ei ole korjaus
        data = testidata(["2026-12-20"])
        data["pelit"]["1"]["pelaajat"].reverse()
        self.assertEqual(nhl.ratkaise_varjo(varjo, data, self.NYT), 0)
        self.assertNotIn("tuloshistoria", varjo["NHL_1"])
        # NHL siirtää maalin: pelaajalla 1 onkin kaksi maalia
        korjattu = testidata(["2026-12-20"], viimeisen_maalit=2)
        self.assertEqual(nhl.ratkaise_varjo(varjo, korjattu, self.NYT), 1)
        peli = varjo["NHL_1"]
        self.assertEqual(peli["tulokset"][0], [1, 2, 1, 2, 0])
        self.assertEqual(peli["tuloshistoria"], [{"korvattu": "2026-12-23T12:00:00+00:00", "tulokset": alkuperainen}])
        self.assertEqual((peli["ennusteet"], peli["vihjeet"]), ([[1, 0.3]], {}))
        self.assertEqual(nhl.ratkaise_varjo(varjo, korjattu, self.NYT), 0)
        self.assertEqual(len(peli["tuloshistoria"]), 1)


class TulosTesti(unittest.TestCase):
    def poytakirja(self, tila):
        def pelaaja(pelaaja_id, toi="15:00"):
            return {"playerId": pelaaja_id, "goals": 1, "assists": 0, "sog": 4, "toi": toi}
        return {"gameState": tila, "playerByGameStats": {
            "homeTeam": {"forwards": [pelaaja(1), pelaaja(2, "00:00")], "defense": []},
            "awayTeam": {"forwards": [], "defense": [pelaaja(3)]}}}

    def hae(self, tila):
        vastaus = mock.Mock(status_code=200)
        vastaus.json.return_value = self.poytakirja(tila)
        with mock.patch.object(pelaajatulokset.requests, "get", return_value=vastaus), mock.patch("time.sleep"):
            return pelaajatulokset.nhl_verkosta("NHL_2026020500")

    def test_poytakirja(self):
        self.assertEqual(self.hae("OFF"), {1: (1, 0, 4), 3: (1, 0, 4)})    # pelaaja 2 ei pelannut
        self.assertIsNone(self.hae("LIVE"))

    def test_nhl_vedot_ratkaistaan(self):
        def veto(tunnus, pelaaja_id, tyyppi, raja):
            return {"id": tunnus, "pvm": "2026-01-01", "avain": "NHL_1", "ottelu": "A - B", "pelaaja": "P",
                    "pelaaja_id": pelaaja_id, "tyyppi": tyyppi, "raja": raja, "kerroin": 2.0, "panos": 10}
        vedot = [veto("a", 1, "laukaukset", 4), veto("b", 1, "laukaukset", 5), veto("c", 1, "pisteet", 1),
                 veto("d", 2, "maalit", 1), veto("e", 1, "yvpisteet", 1), veto("f", 3, "yvpisteet", 1)]
        data = {"pelit": {"1": {"pelaajat": [[1, "K", "H", 1, 0, 4, 1000, 1, 100, 1, 0, 1]]}}}     # pelaaja 3: ei vielä haettu
        with tempfile.TemporaryDirectory() as kansio:
            polut = [os.path.join(kansio, nimi) for nimi in ("vedot.json", "tulokset.json")]
            with open(polut[0], "w", encoding="utf-8") as tiedosto:
                json.dump(vedot, tiedosto)
            with mock.patch.object(pelaajatulokset, "PELAAJAVEDOT", polut[0]), \
                    mock.patch.object(pelaajatulokset, "TULOKSET", polut[1]), \
                    mock.patch.object(pelaajatulokset, "valimuisti", {pelaajatulokset.NHL_PELAAJADATA: data["pelit"]}), \
                    mock.patch.object(pelaajatulokset, "pelin_tilasto", return_value={1: (1, 0, 4), 3: (1, 0, 4)}):
                pelaajatulokset.ratkaise_vedot()
            with open(polut[1], encoding="utf-8") as tiedosto:
                tulokset = json.load(tiedosto)
        self.assertEqual([tulokset[x]["tila"] for x in "abcde"], ["osui", "ei osunut", "osui", "mitätöity", "osui"])
        self.assertNotIn("f", tulokset)

    def test_mallien_vertailu_samoilla_vedoilla(self):
        varjo = {
            "x": {"tulokset": [[1, 1, 0], [2, 0, 0]],
                  "ennusteet": [[1, 0.3, 0.3, 0.6, 0.2], [2, 0.3, 0.3, 0.5, 0.2], [9, 0.3, 0.3, 0.5, 0.2]],
                  "kertoimet": {"1": {"pisteet_1": [1.5, 0.7], "maalit_1": [3.0, None]},
                                "2": {"pisteet_1": [2.0, 0.4]}, "9": {"pisteet_1": [2.0, 0.4]}},
                  "markkina_tn": {"1": {"pisteet_1": 0.69}, "2": {"pisteet_1": 0.41}, "9": {"pisteet_1": 0.41}}},
            "kesken": {"tulokset": None, "ennusteet": []},
        }
        vertailu = pelaajatulokset.vertaa_malleja(varjo)
        self.assertEqual(list(vertailu), ["pisteet_1"])
        self.assertEqual(vertailu["pisteet_1"]["n"], 2)
        self.assertAlmostEqual(vertailu["pisteet_1"]["malli"][0], (0.16 + 0.25) / 2)
        self.assertAlmostEqual(vertailu["pisteet_1"]["markkina"][0], (0.09 + 0.16) / 2)

    def test_mallien_vertailu_lukee_tallennetut_sarakkeet(self):
        tyypit = {"maalit_2": [9.0, 0.1], "laukaukset_3": [2.0, 0.5]}
        peli = {"tulokset": [[1, 2, 0, 2]], "sarakkeet": ["maalit_1", "laukaukset_3", "maalit_2"],
                "ennusteet": [[1, 0.5, 0.4, 0.2]], "kertoimet": {"1": tyypit},
                "markkina_tn": {"1": {"maalit_2": 0.1, "laukaukset_3": 0.5}}}
        vertailu = pelaajatulokset.vertaa_malleja({"x": peli})
        self.assertAlmostEqual(vertailu["maalit_2"]["malli"][0], 0.8 ** 2)            # osui
        self.assertAlmostEqual(vertailu["laukaukset_3"]["malli"][0], 0.4 ** 2)        # 2 laukausta, ei osunut
        # Liigan tuloksissa ei ole laukauksia: vetoa ei voi verrata
        peli["tulokset"] = [[1, 2, 0]]
        self.assertEqual(list(pelaajatulokset.vertaa_malleja({"x": peli})), ["maalit_2"])


class LiigaKorjauksetTesti(unittest.TestCase):
    def test_alle_kerroin_ei_ole_osumakerroin(self):
        def vaihtoehto(tyyppi, kerroin):
            return {"participant": "Matti Meikäläinen", "status": "OPEN", "type": tyyppi, "line": 500, "odds": kerroin}
        tarjous = {"criterion": {"englishLabel": "Total Points by the Player - Including Overtime"},
                   "outcomes": [vaihtoehto("OT_OVER", 2000), vaihtoehto("OT_UNDER", 1800)]}
        kerroin, markkina = pelaajamalli.lue_pelaajakertoimet([tarjous])["matti meikalainen"]["pisteet_1"]
        self.assertEqual(kerroin, 2.0)
        self.assertAlmostEqual(markkina, 0.4737)

    def test_tuntematon_vaihtoehtotyyppi_ohitetaan(self):
        # Ei vaadi Nodea: yksipuolinen maalimarkkina kelpaa vain vahvistetulla tyypillä
        for tyyppi, loytyy in [("OT_YES", True), ("OT_MUU", False), (None, False)]:
            tarjous = {"criterion": {"englishLabel": "To Score - Including Overtime"}, "outcomes": [
                {"participant": "Matti Meikäläinen", "status": "OPEN", "type": tyyppi, "odds": 3000}]}
            self.assertEqual(bool(pelaajamalli.lue_pelaajakertoimet([tarjous])), loytyy, tyyppi)

    def test_vain_vahvistetut_markkinat_hyvaksytaan(self):
        for nimi, tyyppi in [
                ("Player to score at least 2 points - Including Overtime", "pisteet"),
                ("Total Points by the Player - Including Overtime", "pisteet"),
                ("Total Assists by the Player - Including Overtime", "syotot"),
                ("To Score - Including Overtime", "maalit"),
                ("Total Power Play Points by the Player - Including Overtime", None),
                ("Total Power-play Assists - Including Overtime", None),
                ("Player to score at least 1 powerplay point - Including Overtime", None),
                ("To Score a Power Play Goal - Including Overtime", None),
                ("To Score or Assist - Including Overtime", None),
                ("To Score First Goal - Including Overtime", None),
                ("To Score 2 or more goals - Including Overtime", None),         # raja voisi jäädä lukematta
                ("Total Points and Assists - Including Overtime", None),
                ("Total Points - Period 1 - Including Overtime", None),
                ("Total Points - Including Overtime and Penalty Shootout", None),
                ("Total Points by the Player", None), ("", None)]:
            self.assertEqual(pelaajamalli.kambi_markkina(nimi), tyyppi, nimi)

    def test_sivulla_on_samat_markkinalausekkeet(self):
        # Ei vaadi Nodea
        polku = os.path.join(os.path.dirname(os.path.abspath(pelaajamalli.__file__)), "pelaajat.js")
        with open(polku, encoding="utf-8") as tiedosto:
            sivu = tiedosto.read()
        for tyyppi, muoto in pelaajamalli.KAMBI_MARKKINAT.items():
            self.assertIn(f"  {tyyppi}: /{muoto.pattern}/,", sivu)

    def test_kertoimen_ika_on_nollasta_kolmeen_tuntiin(self):
        nyt = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
        kertoimet = {"1": {"pisteet_1": [2.4, 0.5]}}
        for tunnit, kelpaa in [(0, True), (3, True), (3.1, False), (-0.1, False), (-48, False)]:
            haettu = nyt - timedelta(hours=tunnit)
            uusi = pelaajamalli.kertoimet_varjoon(kertoimet, {}, haettu, nyt)
            self.assertEqual(uusi["kertoimet"], kertoimet if kelpaa else {}, tunnit)
            vanha = {"kertoimet": kertoimet, "kertoimet_haettu": haettu.isoformat()}
            tulos = pelaajamalli.kertoimet_varjoon(None, vanha, nyt, nyt)
            self.assertEqual(tulos["kertoimet"], kertoimet if kelpaa else {}, tunnit)
            self.assertEqual(tulos["kertoimet_haettu"], haettu.isoformat() if kelpaa else None, tunnit)
        # Kelvoton uusi haku ei syrjäytä kelvollista vanhaa
        vanha = {"kertoimet": kertoimet, "kertoimet_haettu": nyt.isoformat()}
        tulos = pelaajamalli.kertoimet_varjoon({"1": {"pisteet_1": [9.0, 0.5]}}, vanha, nyt + timedelta(hours=1), nyt)
        self.assertEqual(tulos, vanha)

    def test_liigan_vihjepaatos_tallentuu(self):
        # Malli 45 %, markkina 50 %: kerroin 2,4 on vihje, 1,9 ei. Ristiriita, kun malli on yli 10 %-yks. yli markkinan
        nyt = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
        for kerroin, reilu, odotettu in [(2.4, 0.5, {"1": {"pisteet_1": ["varma", False]}}), (1.9, 0.5, {}),
                                         (4.0, 0.3, {"1": {"pisteet_1": ["iso", True]}})]:
            varjo = self.paivita({}, nyt, {"a": {"1": {"pisteet_1": [kerroin, reilu]}}})
            self.assertEqual(varjo["a"]["vihjeet"], odotettu, kerroin)

    def test_kambin_raja(self):
        for linja, raja in [(None, 1), (500, 1), (1000, 1), (1500, 2), (2000, 2), (2500, 3)]:
            self.assertEqual(pelaajamalli.kambi_raja({"line": linja}), raja)

    def test_palautusraja_ohitetaan(self):
        for linja, nimi, raja in [(1000, "Total Points", None), (None, "Total Points", None), (1250, "Total Points", None),
                                  (1500, "Total Points", 2), (2000, "Player to score at least 2 points", 2),
                                  (1000, "Player to score at least 2 points", None)]:
            self.assertEqual(pelaajamalli.kambi_raja({"line": linja, "type": "OT_OVER"}, nimi), raja, (linja, nimi))

    def test_suljettu_markkina_erotetaan_hakuvirheesta(self):
        # Avain puuttuu = haku epäonnistui. Tyhjä = haku onnistui, mutta vetoja ei tarjota
        ottelut = [{"avain": "a", "alkaa": "2026-12-23T16:30:00Z", "koti": "Ilves", "vieras": "TPS",
                    "pelaajat": [{"id": 1, "nimi": "Matti Meikäläinen"}]}]
        lista = {"events": [{"event": {"id": 7, "homeName": "Ilves", "awayName": "TPS", "start": "2026-12-23T16:30:00Z"}}]}
        veto = {"participant": "Matti Meikäläinen", "status": "OPEN", "type": "OT_YES", "odds": 3000}
        def tarjous(**muutos):
            return {"betOffers": [{"criterion": {"englishLabel": "To Score - Including Overtime"},
                                   "outcomes": [dict(veto, **muutos)]}]}
        for nimi, vastaukset, odotettu in [
                ("tarjolla", [lista, tarjous()], {"a": ["1"]}),
                ("keskeytetty", [lista, tarjous(status="SUSPENDED")], {"a": []}),
                ("markkina poistettu", [lista, {"betOffers": []}], {"a": []}),
                ("ottelu poistettu", [{"events": []}], {"a": []}),
                ("listan haku epäonnistui", [None], {}),
                ("ottelun haku epäonnistui", [lista, None], {}),
                ("vajaa lista", [{}], {}), ("vajaa vastaus", [lista, {}], {})]:
            with mock.patch.object(pelaajamalli, "hae_json", side_effect=vastaukset), mock.patch("time.sleep"):
                kertoimet = pelaajamalli.hae_kambi_kertoimet(ottelut)
            self.assertEqual({avain: list(pelaajat) for avain, pelaajat in kertoimet.items()}, odotettu, nimi)

    def test_suljettu_markkina_ei_ole_vihje(self):
        nyt = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
        def liiga(varjo, hetki, kambi):
            return self.paivita(varjo, hetki, kambi)["a"]
        def nhl_(varjo, hetki, kambi):
            ennusteet = {"ottelut": [{"avain": "a", "alkaa": "2026-12-23T16:30:00Z", "koti": "A", "vieras": "B",
                                      "pelaajat": [{"id": 1, "tn": dict.fromkeys(nhl.VARJO_SARAKKEET, 0.45)}]}]}
            nhl.paivita_varjo(varjo, ennusteet, kambi, hetki)
            return varjo["a"]
        for paivita in (liiga, nhl_):
            varjo = {}
            ennen = copy.deepcopy(paivita(varjo, nyt, {"a": {"1": {"pisteet_1": [2.4, 0.5]}}}))
            self.assertTrue(ennen["vihjeet"])
            # Markkina suljettiin tunnin päästä. Sen jälkeinen hakuvirhe ei tuo vanhaa hintaa takaisin
            for tunnit, kambi in [(1, {"a": {}}), (2, {})]:
                peli = paivita(varjo, nyt + timedelta(hours=tunnit), kambi)
                uusin = pelaajamalli.varjon_versiot(peli)[-1]
                self.assertEqual((uusin["kertoimet"], uusin["markkina_tn"], uusin["vihjeet"], uusin["kertoimet_haettu"]),
                                 ({}, {}, {}, "2026-12-23T13:00:00+00:00"), (paivita.__name__, tunnit))
            self.assertEqual({k: v for k, v in peli.items() if k != "versiot"}, ennen)     # seurattava rivi ei muutu

    def test_liigan_varjo_sailyttaa_kertoimen_hakuajan(self):
        nyt = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
        varjo = self.paivita({}, nyt)
        self.assertEqual(varjo["a"]["kertoimet_haettu"], "2026-12-23T15:00:00+00:00")
        self.paivita(varjo, nyt + timedelta(hours=1), {}, syotot=0.5)
        versio = varjo["a"]["versiot"][-1]
        self.assertTrue(versio["kertoimet"])
        self.assertEqual(versio["kertoimet_haettu"], "2026-12-23T15:00:00+00:00")

    def test_liigan_vanhentunut_kerroin_ei_ole_vihje(self):
        aamu = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)
        kambi = {"a": {"1": {"pisteet_1": [2.4, 0.5]}}}
        for tunnit, voimassa in [(3, True), (3.1, False)]:
            varjo = self.paivita({}, aamu, kambi)
            self.paivita(varjo, aamu + timedelta(hours=tunnit), {}, syotot=0.41)
            self.assertEqual(bool(varjo["a"]["versiot"][-1]["vihjeet"]), voimassa, tunnit)
            self.assertTrue(varjo["a"]["vihjeet"])       # ensimmäinen versio ei muutu
        # Vanhalla rivillä ei ole hakuaikaa: ikää ei tiedetä, joten kerrointa ei yhdistetä uuteen ennusteeseen
        varjo = self.paivita({}, aamu, kambi)
        del varjo["a"]["kertoimet_haettu"]
        self.paivita(varjo, aamu + timedelta(minutes=30), {})
        versio = varjo["a"]["versiot"][-1]
        self.assertEqual((versio["kertoimet"], versio["vihjeet"]), ({}, {}))
        self.assertEqual(varjo["a"]["kertoimet"], kambi["a"])

    def test_liigan_kirjattu_ennuste_ei_muutu_uudella_ajolla(self):
        nyt = datetime(2026, 12, 23, 10, tzinfo=timezone.utc)
        varjo = self.paivita({}, nyt, {"a": {"1": {"pisteet_1": [2.4, 0.5]}}})
        ennen = copy.deepcopy(varjo["a"])
        self.paivita(varjo, nyt + timedelta(hours=2), {"a": {"1": {"pisteet_1": [1.5, 0.6]}}}, syotot=0.8)
        self.assertEqual({k: v for k, v in varjo["a"].items() if k != "versiot"}, ennen)
        uusi = varjo["a"]["versiot"][0]
        self.assertEqual(uusi["kertoimet"], {"1": {"pisteet_1": [1.5, 0.6]}})
        self.assertNotEqual(uusi["ennusteet"], ennen["ennusteet"])

    def paivita(self, varjo, nyt, kambi=None, syotot=0.4):
        tn = pelaajamalli.todennakoisyydet(0.2, syotot)
        ennusteet = {"ottelut": [{"avain": "a", "alkaa": "2026-12-23T16:30:00Z", "koti": "Ilves", "vieras": "TPS",
                                  "kokoonpano": True, "pelaajat": [{"id": 1, "tn": tn}]}]}
        if kambi is None:
            kambi = {"a": {"1": {"pisteet_1": [1.9, 0.5]}}}
        with mock.patch.object(pelaajamalli, "lue_varjo", return_value=varjo), \
                mock.patch.object(pelaajamalli, "tallenna_varjo"):
            pelaajamalli.paivita_varjo(ennusteet, kambi, nyt)
        return varjo

    def test_liigan_varjo_ei_muutu_pelin_alettua(self):
        ennen = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
        jalkeen = datetime(2026, 12, 23, 17, tzinfo=timezone.utc)
        kirjattu = self.paivita({}, ennen)["a"]
        self.assertTrue(kirjattu["kertoimet"])
        self.assertEqual(kirjattu["kirjattu"], "2026-12-23T15:00:00+00:00")
        self.assertEqual(len(kirjattu["ennusteet"][0]), 1 + len(kirjattu["sarakkeet"]))
        vanha = {"a": {"tulokset": None, "ennusteet": "ennen peliä"}}
        self.assertEqual(self.paivita(copy.deepcopy(vanha), jalkeen), vanha)
        # Ensimmäinen ajo vasta pelin alettua (myös täsmälleen alkuhetkellä): mitään ei kirjata
        self.assertEqual(self.paivita({}, jalkeen), {})
        self.assertEqual(self.paivita({}, datetime(2026, 12, 23, 16, 30, tzinfo=timezone.utc)), {})


if __name__ == "__main__":
    unittest.main()
