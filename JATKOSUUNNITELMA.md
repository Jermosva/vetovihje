# NHL-pelaajavedot: tila ja jatko

## Toteutettu koodiin (kierros 1)

- `nhl_pelaajamalli.py`: NHL:n pelaajadata, ennusteet, kertoimet (Kambi, Veikkaus), varjokirjanpito ja walk-forward-testi.
- `pelaajatulokset.py`: NHL-vetojen ratkaisu sekä malli / markkina / yhdistelmä -vertailu samoilla vedoilla.
- Sivu: sarjavalinta Liiga / NHL, laukausvedot, 80 %:n väli, value- ja nimisuodatin ennakko-osiossa, saldo sarjoittain.
- "Miksi?"-nappi pelaajarivillä: sääntöpohjainen perustelu (malli, markkina, marginaali, puolesta, riskit, johtopäätös).
  Ei tekoälyä eikä uutisia, eikä ennustetta muuteta.
- Statsit, "Mistä tulos tulee?": ROI virhemarginaaleineen, odotetut osumat ja CLV sarjoittain, vetotyypeittäin sekä
  kertoimen, valuen, valuen perusteen ja kirjausajan mukaan.
- Alkaneet ottelut eivät ole enää vihjeitä, eikä niistä tallenneta kerroinkuvia Actionsissa (live-kertoimet).
- `pelaajauutiset.py`: NHL:n poissaololista (ESPN) varoituksena pelaajarivillä ja "Miksi?"-osiossa sekä varjossa.
  Todennäköisyyksiä ei muuteta. Pelaamista vanhempi merkintä näytetään ristiriitaisena.
- Ennakko-osion suodattimet myös todennäköisyydelle, kertoimelle ja luotettavuudelle.
- Vihjeiden seuranta käyttää ennen peliä tallennettua todennäköisyyttä, jos se on varjossa: `MARKKINA_PAINO`n
  muutos ei enää muuta historiaa.
- Sivun laskennan testit (`test_pelaajat_sivu.py`) tarvitsevat Noden. Ilman sitä ne ohitetaan.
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
4. ESPN:n `nhl/injuries`: rajapinta on dokumentoimaton. Tarkista kenttien nimet (`pelaajauutiset.py`) ja käyttöehdot.
   Jos muoto on eri, ajo tulostaa "NHL-poissaolot: ei saatu" ja sivu näyttää "ei tarkistettu".
5. Mallin tarkkuus: `python nhl_pelaajamalli.py --testaa`. Kutistukset ja laukauspaino ovat lähtöarvoja.

## Seuraavat vaiheet

1. Aja walk-forward ja vaihda `ASETUKSET` vain, jos muutos voittaa myös varmistuskaudella.
2. Liigan tappiot: vertaa `vertaa_malleja`-tulostetta ja vetojen CLV:tä. Hypoteesi: vanhoissa vedoissa (ennen versiota 5)
   value laskettiin pelkällä mallilla, joka oli Kambia epätarkempi (`analyysi/README.md`: 1+ piste 0,647 vs 0,636).
   Lisäksi 27 vedosta, joissa on aikatieto, 14 on kirjattu ottelun alettua, ja 27 vedosta, joissa on Kambin tieto, 22:lta
   puuttui markkinan reilu todennäköisyys (value vain mallista). Katso näiden ROI kohdasta "Mistä tulos tulee?".
3. Epicbetin NHL-sarjatunnus ja Pinnaclen pelaajakertoimet: etsi luotettava lähde.
4. Aloittava maalivahti: etsi luotettava maksuton lähde. Liigan poissaolot: selvitä, täyttääkö liiga.fi tulevan
   ottelun `injured`- ja `suspended`-kentät ennen kokoonpanon julkaisua.
5. Uutisartikkelit ja tekoälyanalyysi (tehtävän kohdat 5–6): aloittamatta. Vaatii päätöksen
   käytettävästä tekoäly-yhteydestä ja uutislähteistä. Tekoälyn arvio tallennetaan varjoon omaan kenttäänsä,
   alkuperäistä ennustetta ei korvata.
6. Poissaolojen vaikutus: vertaa varjosta, kuinka usein listalla ollut pelaaja pelasi ja osuiko ennuste.
