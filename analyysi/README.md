# Analyysit (ei osa tuotantoajoa)

Erillisiä testejä, joilla on päätetty, mitä malleihin lisätään ja mitä ei. GitHub Actions ei aja näitä.
Raakadata (noin 320 Mt) ei ole repossa. `lataa.py` hakee sen liiga.fi:stä kansioon `analyysi/data/`.

## Ajo

```
python analyysi/lataa.py      # liiga.fi: otteluohjelmat + /games/{kausi}/{id} + /games/stats/{kausi}/{id}, kaudet 2024–2027 (noin 10 min)
python analyysi/rakenna.py    # -> pelit.json (1 652 peliä), rivit.json (pelaaja-pelit), mv.json (maalivahtipelit)
python analyysi/matkat.py     # pelimatkat ja yöpymiset
python analyysi/mv.py         # maalivahdin tasomittari
python analyysi/testi1.py     # pelaajamalli: peliaika ja xG
python analyysi/testi2.py     # testi1:n kutistusten haku
python analyysi/testi3.py     # testi1:n malli tuotannon päälle + Kambi-vertailu (lukee ../pelaajavarjo.json)
```

Kaikki testit ovat walk-forward-testejä: ennuste lasketaan vain ottelua edeltävästä datasta, ja arviointi alkaa 1.9.2025.

## Tulokset (6.–7.12.2026)

**Pelimatkat ja yöpymiset (`matkat.py`)**
Mittari: joukkueen xG suhteessa odotukseen. Odotus lasketaan joukkueiden kauden xG-vahvuuksista niin, että arvioitava peli jätetään itse pois.
- Matkan pituudella ei vaikutusta: 0–450 km kaikki 0,99–1,01 (450–900 km: n = 81, pelkkää kohinaa).
- Vieras pelasi eilen: 0,949 (±0,028). Vieras pelasi eilen ja matka yli 250 km: 0,933 (±0,048), eli ei lisävaikutusta.
- Päätös: uutta ominaisuutta ei tehdä, väsymys on mallissa jo.

**Maalivahdin tasomittari (`mv.py`)**
Aloittajan päästämät maalit, 1 374 peliä (Poisson log loss, pienempi = parempi). Molemmat mittarit on skaalattu liigan maalit/xG-suhteella aiemmista peleistä.
- Uusi mittari (maalia kohti menneiden laukausten xG), K = 6, paino 0,5: 1,78112
- Vanha mittari (joukkueen xG vastaan), K = 6, paino 0,5: 1,78121
- Ei korjausta: 1,79078
- Päätös: maalivahdin taso auttaa, mutta uusi mittari ei ole vanhaa parempi. Nykyinen menetelmä pidetään.

**Maalivahti Liigan ottelumallissa (24.12.2026, `poisson_malli.py`, `TESTAA`)**
Vanha testi laski maalivahtien tasot kaikista peleistä, myös arvioitavan pelin jälkeisistä. Siksi korjaus näytti
hyödylliseltä. Korjattu testi, 767 peliä 1.9.2025 alkaen, log lossin muutos × 1000 (miinus = parempi, 95 %:n väli):
- Paino 0,5 ja kutistus 5 (versiot 4–10), tulevat pelit mukana (virhe): 1X2 −5,7 (±5,1), voittaja −5,7 (±4,9)
- Sama ilman tulevia pelejä, aloittaja tiedossa: 1X2 +5,3 (±6,6), voittaja +5,1 (±6,5), yli 5,5 +1,0 (±6,7)
- Sama, aloittaja arvattu 10 viime pelistä: 1X2 +7,2 (±4,9), voittaja +6,5 (±4,8), yli 5,5 +3,2 (±5,0)
- Suurempi kutistus (20, 60) pienentää haittaa, mutta hyötyä ei löytynyt millään asetuksella.
- Päätös: ottelumalli ei käytä maalivahtia (`laske_value.py` versio 11). Yllä oleva `mv.py`-tulos koskee eri kysymystä:
  siinä pelin oma xG on jo tiedossa. Pelaajamallin maalivahtikorjausta ei muutettu.

**Pelaajamalli: peliaika ja xG (`testi1.py`, `testi3.py`)**
27 190 pelaaja-peliä, log loss maali / syöttö / piste.
- Perustaso (pelipaikan keskiarvo): 0,3770 / 0,5256 / 0,6172
- Per peli, kutistus 10 peliä: 0,3664 / 0,5071 / 0,5897
- Per 60 min × 5 viime pelin peliaika (50 % illan ketjun peliaika), maalit 50 % xG, K = 2 h: 0,3625 / 0,5041 / 0,5846
- Tuotannon päälle suhteena (2 120 varjon pelaaja-peliä) tulos oli huonompi: tuotanto 0,36265 / 0,50367 / 0,58665, yhdistelmä 0,36582 / 0,50557 / 0,59051.
- Kambin reilu todennäköisyys on parempi kuin kumpikaan: 1+ piste Kambi 0,63617 vs tuotanto 0,64700 (n = 718), 1+ syöttö 0,62328 vs 0,63510 (n = 470).
- Päätös: pelaajavedot sidotaan Kambiin (pelaajamalli VERSIO 5). Peliaika ja xG testataan myöhemmin tuotantomallin omassa `testaa()`-ajossa.

**Valmentajat:** ei testattu. Liiga.fi:n rajapinnassa ei ole valmentajatietoa (Elite Prospects olisi lähde). Pelaajavedoissa valmentajan linja näkyy peliajassa, joka on jo `liiga_pelitilastot.json`:ssa.

## Miksi Liigan pelaajavedot olivat tappiolla (`liiga_vedot.py`, 23.12.2026)

82 kirjattua vetoa tasapanoksin: ROI −11,3 %, 95 %:n väli −46…+35 %. Otos on niin pieni, ettei tappiota voi erottaa
sattumasta. Neljä syytä selittää kuitenkin, miksi odotettu +15 % ei ollut todellinen:

1. **Value tuli pelkästä mallista.** Kun malli näki valueta Kambin hinnalla (428 varjovetoa), se odotti +10,7 %, mutta
   toteuma oli −7,3 % eli lähes sama kuin Kambin marginaali (−8,2 %). Kun malli odotti yli 10 %, toteuma oli −20,3 %
   (n 177, väli −45…+4 %). Mallin ja markkinan erimielisyys ei siis ole tähän mennessä ollut etu.
2. **Kambin "reilu" todennäköisyys on liian korkea.** Marginaali poistetaan suhteessa hintaan, jolloin
   epätodennäköinen vaihtoehto jää liian todennäköiseksi: keskimäärin 31,2 %, toteuma 27,8 % (ero 1,1–6,0 %-yks.).
   Vedossa 2+ pistettä 15,7 % ja toteuma 11,5 %. Kun marginaali jaetaan tasan (Shinin menetelmä), log loss paranee
   painolla 0,9 arvosta 0,5468 arvoon 0,5446 (ero −0,0023, väli −0,0046…+0,0001).
3. **Osa vedoista kirjattiin pelin alettua.** Aikaleimatuista 27 vedosta 14. Niiden ROI (+64,7 %) ei kerro mallista mitään.
4. **Yhtiön sääntö on avoin.** 76 vetoa 82:sta on EpicBetissä, jonka jatkoaikasääntöä ei ole vahvistettu.

Markkinan paino 0,9 valittiin 29 ottelusta. Nyt otteluita on 74, ja painot 0,25–0,75 ovat olleet parempia. Vanhimmista
peleistä valittu "paino 0,75, tasan" oli nykyistä parempi myös 30 uusimmassa pelissä (−0,0046, väli −0,0088…−0,0001).
Tuotantoa ei vaihdettu: `mallien_seuranta.py` ehdottaa vaihtoa vasta, kun varmistavia pelejä on 60.

Ei syy: mallin kalibraatio (ennuste ja toteuma eroavat enintään 1,1 %-yks., nolla mahtuu väliin), jatkoaikamaalit (mukana
oikein) ja kokoonpanossa olleet, jotka eivät pelanneet (1,1 % riveistä, lähes kaikki 13. hyökkääjiä tai 7. puolustajia,
joista ei tule vihjeitä).

## NHL-pelaajamallin versio 2 (`nhl_*.py`, 23.12.2026)

```
python analyysi/nhl_lataa.py tapahtumat peliajat vaihdot   # NHL:n rajapinta, kaudet 2024–25, 2025–26 ja 2026–27 (yli tunti)
python analyysi/nhl_aineisto.py                            # -> data/nhl/aineisto.pkl
python analyysi/nhl_testi.py [--yksittain]                 # muuttujien valinta ja tulos
python analyysi/nhl_ketjut.py                              # ketjukaverit vaihtodatasta
```

Oma xG sovitettiin kauteen 2024–25, muuttujat ja painot kauteen 2025–26 (1 312 peliä), ja tulos on kaudelta 2026–27
(600 peliä, 21 599 pelaajariviä), jota valinnoissa ei käytetty. Kokoonpano on illan todellinen. Log loss × 10 000,
negatiivinen = parempi, * = 95 %:n väli (arvottu kokonaisia pelejä) ei sisällä nollaa:

| Muutos | 1+ maali | 1+ syöttö | 1+ piste | 2+ pist. | 2+ lauk. | 3+ lauk. | 4+ lauk. |
|---|---|---|---|---|---|---|---|
| **Versio 2 vs versio 1** | −9,9* | −13,5* | −22,4* | −9,1 | −27,3* | −17,2* | −6,4 |
| siitä ylivoima erikseen | −4,1 | −6,4 | −9,5* | −3,1 | −7,6* | −7,4* | −2,9 |
| Ketjukaverit (3 viime peliä) version 2 päälle ¹ | −1,1 | −5,1* | −5,1* | −3,7 | −1,5 | −1,1 | +1,0 |
| Laukausyritykset, oma xG ja laukausvire version 2 päälle | 0,0 | 0,0 | 0,0 | 0,0 | −7,6* | −5,4* | −4,7 |

¹ Mitattu ennen kuin ylivoimarooli lisättiin syöttöihin. Rooli voi selittää osan samasta hyödystä.

Ylivoiman määritelmä korjattiin 23.12.2026: 6–5-peli oma maali tyhjänä ei ole ylivoimaa. Korjauksen jälkeen kertyneet
tilastot vastaavat NHL:n raportteja (1 260 riviä, ylivoiman aika ja tapahtumat samat, 2 rivillä yhden laukauksen ero). Säätökausi
valitsi korjatusta datasta ylivoimaroolin myös syöttöihin: tuotantokoodilla 1+ syöttö −8,7 ja 1+ piste −6,8 lisää.

- Mukaan otettiin: ylivoima ja muu peli erikseen, laukausten suurempi paino maaleissa, peliaika 3 ja 20 viime pelistä,
  ylivoimarooli ja vastustajan päästämät laukaukset. Tuotantokoodi antaa saman tuloksen (tarkistettu samoilla peleillä).
- Ei hyötyä: vire 5, 10 ja 20 pelistä, lepo, pelitiheys, joukkueen xG, vastustajan alivoima ja jäähyt × ylivoimarooli,
  poissa olevien pisteet. Edes todellinen aloittava maalivahti ei auttanut pelaajavedoissa (−0,1…−0,4).
- Ketjukavereita ei otettu: hyöty on pieni, haku vaatii pyynnön jokaisesta pelistä, ja vaihtodata puuttuu 10 %:sta pelejä.
- Kalibraatio, 1+ piste: ennuste 45 % → toteuma 45 %, 55 % → 53 %, 64 % → 66 %, 74 % → 79 % (n 296).
- Historian pituus: 28 päivän historialla 1+ pisteen log loss joulukuun peleissä oli 0,6054, koko historialla 0,5998.
  Ero on kolme kertaa niin suuri kuin versioiden 1 ja 2 ero, joten malli tarvitsee koko historian.
- NHL:lle ei voi laskea ROI:ta: vanhoja pelaajakertoimia ei ole. Kertoimet kertyvät varjokirjanpitoon.

## NHL-pelaajamallin versio 3: laukausten jakauma (`laukausjakauma.py`, 24.12.2026)

Uusia rajoja varten (1+, 6+ ja 7+) verrattiin Poisson-jakaumaa leveämpään negatiiviseen binomijakaumaan. Odotettu
laukausmäärä on sama kuin versiossa 2. Hajonta valittiin kaudella 2025–26 (44 263 riviä) ja tarkistettiin kaudella
2026–27 (20 163 riviä). Log loss -ero Poissoniin × 10 000, negatiivinen = parempi:

| Hajonta 20 | 1+ | 2+ | 3+ | 4+ | 5+ | 6+ | 7+ | yht. |
|---|---|---|---|---|---|---|---|---|
| Säätökausi | −7,0 | +1,0 | +1,7 | −4,1 | −9,4 | −8,5 | −7,5 | −33,7 |
| Varmistuskausi | −6,1 | +1,5 | +0,8 | −2,7 | −3,0 | −6,1 | −4,9 | −20,6 |

- Säätökaudella hajonta 15 oli yhteensä hieman parempi (−34,5), mutta se heikensi päärajoja 2+ ja 3+ kaksinkertaisesti.
  Siksi valittiin 20.
- Poisson aliarvioi korkeat rajat: 5+ varmistuskaudella 2,3 % → 2,7 % ja 7+ 0,4 % → 0,7 %. Hajonnalla 20 luvut ovat
  2,5 % → 2,5 % ja 0,6 % → 0,6 %.
- Raja 1+ on yhä liian todennäköinen vähän laukovilla: 55,8 % → 53,0 % ja 65,3 % → 63,3 %. Hinta näkyy vertailussa, mutta
  vedosta ei tehdä vihjettä (`EI_VIHJEITA`, pelaajat.js).
- 3+ syöttöä: ennuste 0,6 % ja toteuma 0,6 % säätökaudella. Yli 10 %:n ennusteita on vain 29, joten kärki on todentamatta.

## NHL:n ylivoimapisteet (`ylivoimapisteet.py`, 24.12.2026)

Uusi vetotyyppi (1+ ja 2+). Odotus on ylivoiman osuus samasta laskusta, josta maalit ja syötöt tulevat, joten muiden vetojen
todennäköisyydet eivät muuttuneet. Tasokorjaus sovitettiin kaudella 2025–26 ja tarkistettiin kaudella 2026–27:

| 1+ ylivoimapiste, log loss | Kaikille sama arvio | Ilman korjausta | Käytössä |
|---|---|---|---|
| Säätökausi (44 263 riviä) | 0,3065 | 0,2441 | 0,2430 |
| Varmistuskausi (20 163 riviä) | 0,3179 | 0,2489 | 0,2480 |

- Ilman korjausta kärki oli liian optimistinen. Kutistuksen lisääminen (2–10 h) huononsi tulosta molemmilla kausilla.
- Varmistuskauden kalibraatio 1+: 12,3 % → 12,4 %, 17,6 % → 17,9 %, 22,4 % → 21,0 %, 27,4 % → 29,8 % ja 32,3 % → 37,0 %.
  Kärjessä arvio on siis varovainen. Suurin mahdollinen arvio on noin 35 %.
- 2+ on harvinainen (noin 1 %). Yli 5 %:n arvioita on varmistuskaudella vain 864.
- Yhtiöiden jatkoaikasääntö on tarkistamatta, joten hinta tulee vertailuun vasta käyttäjän vahvistuksen jälkeen.

## Liigan haastaja, versio 8 (`liiga_*.py`, 23.12.2026)

`liiga_aineisto.py` ja `liiga_testi.py`. Mukana `liiga_pelitilastot.json`:n peliaika, laukaukset, xG ja Corsi. Muuttujat ja
painot kausista 2024–25 ja 2025–26 (960 peliä), tulos kaudelta 2026–27 (287 peliä, 11 434 riviä). Muuttujien muoto
vaihdettiin kerran tuotantoon sopivaksi (peliaika verrataan pelattuihin rooleihin) sen jälkeen, kun varmistuskausi oli jo
nähty. Versio 7 on aikoinaan säädetty samoilla kolmella kaudella, mikä suosii sitä.

| Versio 8 vs versio 7, log loss × 10 000 | 1+ maali | 1+ syöttö | 1+ piste | 2+ pist. |
|---|---|---|---|---|
| Kaikki pelaajat, kausi 2026–27 | −15,1* | −12,9* | −17,4* | −8,0 |
| 1+ piste alle 35 % (n 7 518) | −15,6* | −21,5* | −31,9* | −15,1* |
| 1+ piste vähintään 35 % (n 3 916) | −14,2 | +3,5 | +10,3 | +5,6 |

Vedoissa, joista Kambin hinta on tallennettu (3 870 vetoa, 74 peliä), versio 8 ei ollut parempi: +11, väli −13…+38.
Sen omat valuevedot (n 395) tuottivat Kambin hinnoilla −14,8 % (−31…+2 %), version 7 (n 330) −2,6 % (−23…+19 %).
Kaikkien vetojen tuotto oli −21,5 %.

**Päätös: versio 7 jää käyttöön.** Versio 8 lasketaan ja kirjataan varjoon ennen peliä, ja `mallien_seuranta.py` vertaa
niitä erikseen vedoissa, joille on kerroin. Kärkipelaajien yliarvio johtuu kauden matalasta pistetasosta. Kävelevä
tasokorjaus auttoi kaudella 2026–27 mutta heikensi säätökausia, joten sitä ei lisätty.

Pelkkään markkinaan verrattuna (marginaali tasan) version 8 ja markkinan yhdistelmä oli parempi painoilla 0,5–0,9.
Paras paino oli 0,25–0,5, mutta näyttö on samoista 74 pelistä kuin yllä, eikä painoa vaihdettu.

## Yhdistelmävedot (`yhdistelmat.py`, 25.12.2026)

Mitattiin, miten kahden pelaajan vedot riippuvat toisistaan ja pitääkö kertolasku paikkansa eri otteluissa. Aineisto on 29 614
Liigan ja 64 426 NHL:n pelaaja-ottelua. Riippuvuus laskettiin kaudesta 2025–26 ja tarkistettiin kaudella 2026–27.
`python yhdistelmat.py kokoa` kirjoittaa tulokset tiedostoon `data/yhdistelma_malli.json`. Sivu ei käytä sitä: käyttäjän mukaan
yhtiöt hyväksyvät yhdestä pelistä vain yhden pelaajan samalle lapulle (25.12.2026).

| Sama ottelu | Korrelaatio | Osuu yhdessä / kertolasku |
|---|---|---|
| Liiga, sama ketju: piste + piste | 0,50 | 1,43 |
| Liiga, sama ketju: maali + syöttö | 0,47 | 1,88 |
| Liiga, sama joukkue, eri ketju | 0,04–0,17 | – |
| NHL, molemmilla paljon ylivoimaa: piste + piste | 0,25 | 1,10 |
| NHL, molemmilla paljon ylivoimaa: yv-piste + yv-piste | 0,53 | 2,03 |
| Vastustajat | noin 0 | – |

| Eri ottelut, kausi 2026–27 | Laskettu → toteutunut |
|---|---|
| NHL, tuplat | 15,2 → 15,2 %, 24,1 → 24,4 %, 34,0 → 35,0 %, 43,9 → 46,6 % |
| NHL, triplat | 13,3 → 13,8 %, 23,3 → 25,8 % |
| Liiga, tuplat | 14,4 → 13,2 %, 23,0 → 19,8 % |
| Liiga, triplat | 5,8 → 5,3 %, 11,6 → 9,9 % |

Taulukossa on pelkkä malli ilman markkinaa. Liigan yliarvio on sama kärkipelaajien yliarvio kuin versiossa 8 yllä.

**Oikeat hinnat:** EpicBetin tallennetuissa valuevedoissa (n 83) odotettu tuotto oli nykyisellä laskutavalla +9,9 %, varovaisella
(marginaali tasan) −2,6 % ja toteutunut −8,4 %. Tuplia, joiden osuma on vähintään 20 %, kertyi vain 19 kahdelta päivältä.
Tuplien kannattavuudesta ei siis voi päätellä mitään.

**Päätökset:**
- Jokaisen vedon on oltava kannattava yksinään. "Parhaat tuplat" vaatii sen myös varovaisella arviolla, muut ovat "Epävarmat".
- Yhdestä pelistä vain yksi pelaaja, joten todennäköisyydet kerrotaan. Saman pelin parit poistettiin sivulta.
- Vedot, joiden value on vähintään −5 %, lasketaan mukaan. Miinusvalueinen veto ei silti voi parantaa lappua: yhdistelmän
  value on (1 + a)(1 + b) − 1, joten se jää aina paremman vedon oman valuen alle. Sivu näyttää tämän vertailun.
- Järjestys on Kelly-kasvu varovaisella arviolla: se painottaa sekä osumaa että valueta.
- NHL:n aloittava maalivahti arvataan viime peleistä. Arvaus osui 64 %:ssa peleistä (n 880), joten se vain näytetään.

Taustaa: [yhdistelmävetojen osien valinta](https://arxiv.org/abs/2603.26620), [saman ketjun riippuvuus](https://arxiv.org/pdf/1604.01455),
[yhdistelmävetojen marginaali](https://www.karlwhelan.com/Papers/Parlays.pdf).
