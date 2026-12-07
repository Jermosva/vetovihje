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
