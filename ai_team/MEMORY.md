# Vetovihje – yhteinen projektimuisti

Lue ennen muutoksia. Päivitä vain todennetut päätökset päiväyksen ja testituloksen kanssa. Pidä tunnukset, lokit ja keskustelut paikallisina. Tarkista Git-tila ennen muokkausta. GitHub Actions voi päivittää dataa myös kesken työn.

## Pysyvät ohjeet

- 22.12.2026 (testit 8/8 OK): Jokaisen yhteisen loppuraportin alkuun tulee enintään 150 sanan suomenkielinen selkokielinen yhteenveto värikoodein 🟢 kunnossa, 🟠 kesken tai epävarma, 🔴 ongelma. Yhteenveto vastaa kysymyksiin: mitä tutkittiin, mitä löydettiin, mihin johtopäätökseen päädyttiin, mitä konkreettisesti muutettiin, mitä tehdään seuraavaksi ja tarvitaanko käyttäjältä jotain jatkamiseen. Jos tarvitaan päätöksiä, tietoja tai käyttöoikeuksia, kerro mitä, miksi ja miten käyttäjä voi auttaa. Jos mitään ei tarvita, sano se ja ehdota seuraavaa kehitysideaa perusteluineen. Yhteenvedon jälkeen säilytetään koko tekninen raportti ja molempien tekoälyjen keskustelu. Toteutus: coordinator.py, SUMMARY ja summarize. Ohje koskee myös käsin koottuja yhteisraportteja.
- 22.12.2026 (testit 35/35 OK, oikea Claude- ja Codex-koeajo): AI Control Center toteuttaa hyväksytyt ehdotukset haaraan ai/<ajo> origin/mainin pohjalta. Claude muokkaa --restricted-tilassa pelkillä tiedostotyökaluilla projektikansion ulkopuolisessa työhakemistossa, koska load_dotenv() etsii .env-tiedostoa ylähakemistoista. Codex ja valinnainen Gemini tarkastavat enintään viisi kierrosta. Hyväksynnän voivat estää vain vaatimukset, virheet ja todelliset riskit. Suojatut tiedostot palautetaan ennen committia, ja Gitleaks tarkistaa lähtevät viestit, commitit ja julkaisun. Puskeminen ja pull request vaativat käyttäjän erillisen vahvistuksen. Main-haaraan ei yhdistetä automaattisesti.
- 22.12.2026 (testit 43/43 OK, vertailut ajettu oikealla datalla): Tekoälyn koodi ajetaan vain Docker-kontissa ilman verkkoa, salaisuuksia ja kirjoitusoikeutta projektiin. Ajo isäntäkoneella vaatii käyttäjän erillisen luvan. Mallivertailussa pohjahaaran luotettu koodi tallentaa liiga.fi-vastaukset, ja vanha sekä uusi versio toistavat ne offline. laske_value.py vertaillaan päätösvertailuna kerroinsnapshotilla, mutta historiallisia snapshotteja on vain yksi, joten näyttö on ohut. Gemini käyttää vain ilmaistason avainta projektista, jossa ei ole laskutusta.

## 21.12.2026 • d3aa5b2

- Liigan pelaajamalli V7 laskee raakaennusteen ja Kambiin sidotun arvion. Vertaa samalla otoksella. Pidä ennakko- ja vahvistetut kokoonpanot erillään.
- Kirjanpito ja varjoennusteet mittaavat eri asioita. Varjo voi päivittyä ottelun alkamisen jälkeen. Ehdotettu testi on lukita aikaleimattu ennuste ennen aloitusta ja tarkistaa myöhemmät päivitykset.
- Vertaa muutoksia tulevilla otteluilla aikajärjestyksessä. Raportoi otoskoko, log loss ja epävarmuus. Säilytä myös erimielisyydet. Älä muuta mallipainoja pelkän tekoälyjen äänestyksen perusteella.
- Gitissä jaetaan tämä muisti ja tarkistetut päätökset. Ajojen raakasisältö on konekohtainen.
