# Käyttöönotto

## Paikallinen NHL-esikatselu

Asenna projektin requirements.txt-riippuvuudet. Aja projektikansiossa
`python nhl_esikatselu.py`. Komento hakee aluksi 28 päivän NHL-historian, seuraavan 96 tunnin
ottelut sekä Kambin ja Veikkauksen kertoimet. Käytä komentoa
`python nhl_esikatselu.py --nayta` avataksesi viimeksi lasketut ennusteet heti.
Seuraa päivämääriä terminaalissa. Avaa tulostettu
paikallinen osoite. Pysäytä Ctrl+C:llä ja päivitä tiedot ajamalla komento uudelleen.

Pelaajavedot-välilehden NHL-listat käyttävät Liigan vihjerajoja. NHL:n
kokoonpanot ovat arvioita. Jos kertoimia puuttuu, avaa ennakkotaulukko,
valitse vetotyyppi ja syötä oma kerroin. Vihjettä ei synny ilman riittävää
kerrointa. Vihjettä klikkaamalla avaat pelaajan rivin. Ennusteiden ja
toteumien paikallinen seuranta kertyy .nhl-esikatselu-kansioon. Tiedostot
eivät siirry GitHubiin. Älä kirjaa testivetoja oikeaan vetokirjanpitoon.

Alla olevat vaiheet koskevat erillistä tuotantokäyttöönottoa.

## 1. Testit ja rajapintojen tarkistus omalla koneella

```
python -m unittest discover -p "test_*.py"
python nhl_pelaajamalli.py --tarkista
```

`--tarkista` tekee muutaman haun NHL:n ja Kambin rajapintoihin (ESPN:ään vain, jos poissaololista on otettu käyttöön),
tulostaa puuttuvat kentät eikä tallenna mitään. Se toimii, vaikka alla olevat valinnat ovat pois päältä. Se ei tarkista Kambin pelaajamarkkinoiden nimiä eikä Veikkauksen joukkuenimiä: katso ne ensimmäisen
ajon tulosteesta (kertoimia 0 pelaajalle = nimet eivät täsmää). Katso myös Liigan ajosta rivi "Kambin ohitetut
pelaajamarkkinat": siinä pitää olla vain erikoismarkkinoita.

## 2. NHL-data ja mallin testi

Uudet ulkoiset haut ovat oletuksena pois päältä. Muuta arvoksi `True` vain ne, joiden käyttöehdot on tarkistettu:

| Valinta | Tiedosto | Mitä se avaa |
|---|---|---|
| `NHL_KAYTOSSA` | `nhl_pelaajamalli.py` | NHL:n tilastot, otteluohjelma ja ennusteet |
| `KERTOIMET_KAYTOSSA` | `nhl_pelaajamalli.py` | NHL-kertoimet Kambista ja Veikkaukselta |
| `POISSAOLOT_KAYTOSSA` | `pelaajauutiset.py` | ESPN:n poissaololista: nimettyjen pelaajien terveystietoja, jotka tallentuvat julkaistaviin tiedostoihin. Vaatii erillisen päätöksen |

`KERTOIMET_KAYTOSSA` tallentuu NHL-ennusteisiin, ja sivu hakee NHL-kertoimet selaimessa vain, jos se on `True`.
Muutos tulee voimaan seuraavassa NHL-ajossa.

```
python poisson_malli.py
python nhl_pelaajamalli.py
python nhl_pelaajamalli.py --testaa
```

Ensimmäinen ajo tekee yli tuhat hakua. `--testaa` hakee lisäksi joukkueiden 60 minuutin tulokset NHL:n rajapinnasta,
myös silloin, kun `NHL_KAYTOSSA` on `False`.

## 3. Työnkulut

`.github/workflows/pelaajaennusteet.yml` ja `vetovihje.yml`: lisää vaiheet vaiheen "Pelaajaennusteet" jälkeen.

```yaml
      - name: NHL-pelaajaennusteet
        run: python nhl_pelaajamalli.py
        continue-on-error: true

      # Ei tee mitään, ennen kuin uutislähteet tai tekoälyt on asetettu
      - name: Uutiset ja tekoälyarviot
        run: python kohdeanalyysi.py
        continue-on-error: true
```

Lisää molempien tallennusvaiheiden `for f in ...` -listaan:

```
nhl_pelaajat.json nhl_pelaajaennusteet.json nhl_pelaajavarjo.json nhl_pelaajakertoimet.json pelaaja_analyysit.json pelaaja_uutiset.json
```

Ajoajat: pelin alettua mitään ei kirjata varjoon. Liigan viimeinen ajo on klo 17.30, joten myöhästynyt ajo jättää
aikaisin alkavat pelit pois. NHL:n pelit alkavat yleensä Suomen yössä, ja klo 22.45:n ajo on viimeinen ennen niitä.

## 4. Uutislähteet (`kohdeanalyysi.py`, `UUTISLAHTEET`)

Valmis lähde Liigalle (ehdot luettu ja syöte kokeiltu 23.12.2026):

```
python kohdeanalyysi.py --yle
```

[Ylen RSS-ehdot](https://yle.fi/aihe/a/20-10008076) sallivat otsikon näyttämisen, kun linkki vie suoraan Ylen juttuun.
Syötettä ei saa liittää maksulliseen palveluun eikä mainoksiin, eikä juttujen sisältöä saa kopioida. Syötteessä on
kerrallaan 20 urheilu-uutista kaikista lajeista, joten yksittäisen liigapelaajan tietoja siinä on harvoin.

NHL-uutisille ei ole vielä lähdettä. NHL.comilla ei ole toimivaa RSS-syötettä, ja sen
[ehdot](https://www.nhl.com/info/terms-of-service) kieltävät luvattoman automaattisen keruun. Kokoonpanot ja aloittava
maalivahti eivät ole NHL:n rajapinnassa ennen peliä.

Muut lähteet: tarkista ensin syötteen käyttöehdot ja että osoite palauttaa RSS- tai Atom-syötteen. Muoto:

```python
UUTISLAHTEET = [{"nimi": "Lähteen nimi", "osoite": "https://...", "luotettavuus": "joukkueen oma tiedote", "sarja": "NHL"}]
```

Luotettavin lähde ensin. Haku lukee vain otsikot ja etsii koko nimen, joten taivutetut suomenkieliset nimet jäävät
löytymättä.

Itse syötetyt kertoimet (esim. NHL:n laukaukset) tulevat tarkistukseen kerroinkuvasta: syötä kerroin sivulla ja paina
"Tallenna kerroinkuva". Kuva tallentuu GitHubiin vain, jos token on asetettu, ja kerroin kelpaa 3 tuntia syötöstä.

Jokaiselle kohteelle tallentuu ohjelman kokoama tiivistelmä: faktat, tulkinta (miksi malli ja markkina eroavat) ja
epävarmuudet. Siihen ei tarvita tekoälyä.

## 5. Tekoälyt (`kohdeanalyysi.py`, `TEKOALYT`)

Valmis yhteys omalla koneella, kun Claude Code on asennettu ja kirjautunut:

```
python kohdeanalyysi.py --yle --claude
```

Kutsu käyttää omaa Claude-tilaustasi ja halvinta mallia (`CLAUDE_MALLI`). Claudella ei ole työkaluja eikä pääsyä
projektiin: se saa vain kohteiden luvut ja otsikot. Yhteys ei toimi GitHub Actionsissa. Muu tekoäly on funktio, joka
saa kehotteen ja palauttaa vastauksen tekstin:

```python
TEKOALYT = {"Nimi": kysy_nimi}      # def kysy_nimi(kehote): ... return vastauksen_teksti
```

Lue avain ympäristömuuttujasta, älä kirjoita sitä koodiin. Saman ottelun kohteet kysytään yhdellä kutsulla
(enintään `NIPPU_MAX`), paras value ensin, ja muuttumatonta kohdetta ei kysytä uudelleen. Yksi ajo tekee korkeintaan
`MAX_KUTSUT` kutsua. Vastaus
on vain kanta ja lista havainnoista, jotka ohjelma on todennut aineistosta. Tekoäly ei kirjoita tekstiä eikä lukuja:
perustelu kootaan valmiista lauseista ja uutisten omista otsikoista. Vastaus hylätään, jos havaintoa ei ole aineistossa,
siinä on ylimääräinen kenttä tai yksikään havainto ei ole kannan suuntainen. Avoin, vanha tai päiväämätön uutinen ei
riitä. Otsikon suunta (paluu / poissa) päätellään
sanalistasta, joten se voi olla väärä. Uutislähteet voivat sisältää terveystietoja: sama päätös kuin
poissaololistasta. Arvio ei muuta ennustetta.

## 6. Mallien seuranta (`mallien_seuranta.py`)

Käynnistyy itsestään tulosten tarkistuksen lopuksi (`tarkista_tulokset.py`) ja tulostaa ajon lokiin malliversioittain:
osuvuuden (Brier, log loss), yli- tai aliarvion, vihjeiden ROI:n ja CLV:n sekä ehdotuksen markkinan painosta.
Lisäksi ajo vertaa käytössä olevaa versiota rinnalla kirjattuun: Liigassa 7 ja haastaja 8, NHL:ssä 2 ja vanha 1.
Rivi "hinnoitellut" kertoo tuloksen vedoissa, joille on kerroin. Vaihda versiota vain, jos uudempi on parempi myös niissä.
Käsin: `python mallien_seuranta.py`. Samat luvut tallentuvat tiedostoon `mallien_seuranta.json`, jota työnkulku ei vielä
vie GitHubiin.

Ehdotus ei muuta mitään. Se annetaan vasta, kun vanhimmista peleistä valittu vaihtoehto on nykyistä parempi myös
vähintään 60 uudemmassa pelissä ja eron 95 %:n väli on kokonaan paremman puolella. Jokaisessa kirjatussa ennusteessa on
sinetti: jos ennustetta, kerrointa tai vihjettä muutetaan jälkikäteen, peli jätetään pois ja siitä varoitetaan.
