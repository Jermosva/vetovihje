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
