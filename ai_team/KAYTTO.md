# Vetovihjeen työpöytä Windowsissa

Aja PowerShellissä projektin juuressa. Kopioi lähdekoodimuutokset toiselle koneelle Gitin kautta ja aja käynnistin kummallakin koneella erikseen. Python 3.13 ja Git ovat tällä koneella valmiina. Älä vie .ai-runs-kansiota Gitiin.

## Päivittäinen käyttö

- python coordinator.py --all --chat avaa yhteisen keskustelun Clauden ja Codexin kanssa. Sovitun muutoksen voi toteuttaa samassa ikkunassa komennoilla /toteuta, /testaa, /hyvaksy, /julkaise ja /peru. /apua näyttää kaikki komennot. Tarkemmat ohjeet ovat tiedostossa ai_team/README.md.
- python kaynnista.py asentaa Streamlitin, Optunan ja Google Gen AI SDK:n virtuaaliympäristöön .ai-runs/ui ja avaa paneelin osoitteessa 127.0.0.1. Sulje Ctrl+C:llä. Paketit ladataan PyPI:stä. Ensimmäinen käynnistys tarvitsee verkkoyhteyden.
- python kaynnista.py test ajaa yksikkötestit, oikean Optuna-kokeilun ja Streamlitin aloitusnäkymän testin.
- python kaynnista.py leaks asentaa Gitleaksin WinGetillä ja tarkistaa indeksiin lisätyt muutokset. Gitleaks löytyy myös WinGetin Packages-kansiosta, vaikka se ei olisi PATH:ssa. Käynnistin yrittää tätä myös automaattisesti. Se kirjoittaa pre-commit-hookin Gitleaksin koko polulla, jos hookia ei vielä ole tai se on tämän käynnistimen tekemä, eikä hooksPath ole mukautettu. Avaa tarvittaessa uusi terminaali. Komento gitleaks git --redact tarkistaa historian erikseen. Paneeli tarkistaa lähtevän aloitusaineiston. Gitleaks ei löydä kaikkia salaisuuksia, joten tarkista aineisto myös itse.
- Katselmointi lähettää tehtävän, muistion, laskennallisen koosteen ja valitut lähdetiedostot palveluihin sekä jakaa arviot niiden kesken. Työ etenee taustalla, ja Ehdotukset-sivu näyttää vastaukset sitä mukaa kuin ne valmistuvat.
- 🟢 Hyväksy käynnistää toteutuksen erillisessä Git-haarassa. 🔵 Testaa ajaa testit. 🟣 Julkaise puskee haaran ja avaa pull requestin vasta erillisellä vahvistuksella. Main-haaraan ei yhdistetä mitään. Säännöt ja rajoitukset kuvataan tiedostossa ai_team/README.md.
- Optuna laskee logit-yhdistelmän pyöristetyistä V7-varjoarvoista. Testijakso erotetaan päivämäärän perusteella ennen painon valintaa. Käytä tuloksia vain alustavaan arviointiin. Toistuva valinta saman testijakson perusteella vääristää vertailua.

- python kaynnista.py docker asentaa Docker Desktopin tarvittaessa, rakentaa testikuvan ja tarkistaa, että kontilla ei ole verkkoa, pääkäyttäjän oikeuksia, kirjoitusoikeutta projektiin eikä avaimia. Hyväksy Docker Desktopin ehdot ensimmäisellä käynnistyskerralla.
- GitHub CLI on asennettu. Kirjaudu kerran komennolla gh auth login, jonka jälkeen 🟣 Julkaise luo pull requestin suoraan.

## Lisäpalvelut

- Gemini ilmaistasolla: luo avain osoitteessa https://aistudio.google.com/apikey projektiin, jossa ei ole laskutusta. Älä paina Set up billing. Ilman laskutusta Google hylkää kiintiön ylittävät kutsut eikä veloita niistä. Ilmaistason syötteitä voidaan käyttää Googlen palveluiden kehittämiseen, joten lähetä vain aineistoa, jonka voit jakaa. python kaynnista.py gemini-testi kysyy avaimen piilotetusti ja lähettää yhteystestin. python kaynnista.py gemini avaa paneelin, jossa Gemini on valittavissa. Uusin vakaa Flash-malli valitaan automaattisesti. Avainta ei tallenneta tiedostoon. Älä liitä avainta keskusteluun.
- python kaynnista.py pal asentaa PAL MCP:n erilliseen ympäristöön GitHubin versiosta v9.7.0. Oma MCP-asiakas sallii vain chat-pyynnöt ja keskeyttää jos Clink on käytettävissä. Anna Gemini-avain ja PALin tukema mallin nimi. Tämä on erillinen keskustelu, eikä PAL saa projektia automaattisesti. Älä anna salaisuuksia. Erillinen prosessi ei ole käyttöjärjestelmätason hiekkalaatikko.
- python kaynnista.py openhands käynnistää Docker Desktopin asennuksen tarvittaessa. Hyväksy ehdot itse, käynnistä Docker Desktop, odota moottorin käynnistymistä ja aja sama komento uudelleen. Valitse palveluntarjoaja ja tunnistaudu OpenHandsissa osoitteessa http://localhost:8000/canvas. Tarkista hinnoittelu. Kontille jaetaan vain .ai-runs/openhands-work, jossa on kahden Python-tiedoston kopiot. Niitä ei päivitetä automaattisesti. Älä lisää avaimia kansioon. Asetukset säilyvät Docker-volyymissa vetovihje-oh. Ctrl+C pysäyttää kontin.
- Jos haluat mukaan paikallisen arvioijan, asenna Ollama osoitteesta https://ollama.com/download/windows ja lataa paikallinen malli. Aseta PowerShellissä $env:VETO_OLLAMA_MODEL mallin tarkaksi nimeksi (ollama list), käynnistä paneeli uudelleen ja valitse Ollama. Arvioijan vastaus jaetaan muille malleille. Käyttö edellyttää riittävästi muistia 32k kontekstiin.
- Älä anna tekoälyille hyväksyntäohituksia. Jos pakettiasennus tai palvelu ei käynnisty, tarkista virhe terminaalista. PAL ja OpenHands eivät ole edellytyksiä paneelin toiminnalle.
