# Käyttöönotto

Mikään tässä kuvattu ei ole vielä päällä. Vaiheet tehdään käsin tässä järjestyksessä.

## 1. Testit ja rajapintojen tarkistus omalla koneella

```
python -m unittest discover -p "test_*.py"
python nhl_pelaajamalli.py --tarkista
```

`--tarkista` tekee muutaman haun NHL:n, Kambin ja ESPN:n rajapintoihin, tulostaa puuttuvat kentät eikä tallenna
mitään. Se ei tarkista Kambin pelaajamarkkinoiden nimiä eikä Veikkauksen joukkuenimiä: katso ne ensimmäisen
ajon tulosteesta (kertoimia 0 pelaajalle = nimet eivät täsmää).

## 2. NHL-data ja mallin testi

```
python poisson_malli.py
python nhl_pelaajamalli.py
python nhl_pelaajamalli.py --testaa
```

Ensimmäinen ajo tekee yli tuhat hakua.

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

Tarkista ensin syötteen käyttöehdot ja että osoite palauttaa RSS- tai Atom-syötteen. Muoto:

```python
UUTISLAHTEET = [{"nimi": "Lähteen nimi", "osoite": "https://...", "luotettavuus": "joukkueen oma tiedote", "sarja": "NHL"}]
```

Luotettavin lähde ensin. Haku lukee vain otsikot ja etsii koko nimen, joten taivutetut suomenkieliset nimet jäävät
löytymättä.

## 5. Tekoälyt (`kohdeanalyysi.py`, `TEKOALYT`)

Tekoäly on funktio, joka saa kehotteen ja palauttaa vastauksen tekstin. Yhtään valmista yhteyttä ei ole toteutettu,
koska tunnukset ja kustannukset vaativat päätöksen:

```python
TEKOALYT = {"Nimi": kysy_nimi}      # def kysy_nimi(kehote): ... return vastauksen_teksti
```

Lue avain ympäristömuuttujasta, älä kirjoita sitä koodiin. Yksi ajo tekee korkeintaan `MAX_KUTSUT` kutsua. Vastaus
hylätään, jos siinä on ylimääräinen kenttä tai lähde tai luku, jota aineistossa ei ole. Arvio ei muuta ennustetta.
