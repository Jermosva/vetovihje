# NHL-pelaajavedot: tila ja jatko

## Toteutettu koodiin (kierros 1)

- `nhl_pelaajamalli.py`: NHL:n pelaajadata, ennusteet, kertoimet (Kambi, Veikkaus), varjokirjanpito ja walk-forward-testi.
- `pelaajatulokset.py`: NHL-vetojen ratkaisu sekä malli / markkina / yhdistelmä -vertailu samoilla vedoilla.
- Sivu: sarjavalinta Liiga / NHL, laukausvedot, 80 %:n väli, value- ja nimisuodatin ennakko-osiossa, saldo sarjoittain.
- Testit: `python -m unittest discover -p "test_*.py"` (ei verkkoa). Älä aja pelkkää `python -m unittest`: se lataisi
  myös `testaa_*.py`-skriptit, jotka tekevät verkkohakuja.

## Käyttöönotto

`.github`-kansiota ei muutettu, joten NHL-malli ei vielä käynnisty itsestään. Molempiin työnkulkuihin
(`pelaajaennusteet.yml`, `vetovihje.yml`) tarvitaan Poisson-mallin jälkeen vaihe:

```yaml
      - name: NHL-pelaajaennusteet
        run: python nhl_pelaajamalli.py
        continue-on-error: true
```

ja tallennusvaiheen tiedostolistaan:
`nhl_pelaajat.json nhl_pelaajaennusteet.json nhl_pelaajavarjo.json nhl_pelaajakertoimet.json`

Ensimmäinen ajo hakee kaudet 2024–25 alkaen sivu kerrallaan, joten se tekee yli tuhat hakua. Aja se ensin omalla koneella:
`python poisson_malli.py` ja sitten `python nhl_pelaajamalli.py`.

## Tarkistettava oikealla datalla

Rajapintojen vastauksia ei päästy kokeilemaan, joten nämä ovat vahvistamatta:

1. NHL:n `skater/summary` (pelikohtaiset rivit, sivutus), `schedule`, `roster` ja `boxscore`: kenttien nimet.
2. Kambin NHL-polku `ice_hockey/nhl/all/all` ja pelaajamarkkinoiden nimet. Laukausmarkkinoita ei tulkita ennen
   kuin niiden oikea nimi on nähty.
3. Veikkauksen NHL-ottelujen joukkuenimet (tagi 944).
4. Mallin tarkkuus: `python nhl_pelaajamalli.py --testaa`. Kutistukset ja laukauspaino ovat lähtöarvoja.

## Seuraavat vaiheet

1. Aja walk-forward ja vaihda `ASETUKSET` vain, jos muutos voittaa myös varmistuskaudella.
2. Liigan tappiot: vertaa `vertaa_malleja`-tulostetta ja vetojen CLV:tä. Hypoteesi: vanhoissa vedoissa (ennen versiota 5)
   value laskettiin pelkällä mallilla, joka oli Kambia epätarkempi (`analyysi/README.md`: 1+ piste 0,647 vs 0,636).
3. Epicbetin NHL-sarjatunnus ja Pinnaclen pelaajakertoimet: etsi luotettava lähde.
4. Aloittava maalivahti ja loukkaantumiset: etsi luotettava maksuton lähde.
5. Uutis- ja tekoälyanalyysi sekä pelaajakohtaiset yhteenvedot (tehtävän kohdat 5–8): aloittamatta. Vaatii päätöksen
   käytettävästä tekoäly-yhteydestä ja uutislähteistä. Tekoälyn arvio tallennetaan varjoon omaan kenttäänsä,
   alkuperäistä ennustetta ei korvata.
6. ROI ja CLV kerroin- ja value-luokittain.
