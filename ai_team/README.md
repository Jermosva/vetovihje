# Claude Code ja Codex vetovihjeprojektissa

Käytä Python 3.10+ ja Git. Aja projektin juuressa. Molempien VS Code -lisäosien Windows-ohjelmat löytyvät myös ilman PATH-asennusta. Tarvittaessa aseta CLAUDE_BIN ja CODEX_BIN osoittamaan omiin suoritettaviin ohjelmiisi. Kirjaudu kummankin palvelun omalla tilillä molemmilla koneilla.

## Käyttöönotto

1. python coordinator.py --doctor tarkistaa ohjelmat, kirjautumiset ja sen, että Codexin komentotyökalu on poissa käytöstä.
2. python -m unittest discover -s ai_team tarkistaa paikallisen toiminnan testivastauksilla.
3. python coordinator.py --offline laskee tunnusluvut ilman malleja.
4. python coordinator.py --smoke lähettää kummallekin lyhyen yhteystestin.
5. python coordinator.py --preview tallentaa oletussyötteen tarkastettavaksi. Aineisto sisältää tehtävän, muistion, laskennallisen raportin sekä tiedostot pelaajamalli.py, pelaajatulokset.py ja ai_team/audit.py.
6. python coordinator.py käynnistää yhteisen pelaajamallin auditoinnin.

Esimerkki toiseen katselmointiin

    python coordinator.py "Tarkista marginaalin poisto ja Pinnacle-poikkeus" --files laske_value.py --rounds 3

Lisää --preview tarkistaaksesi syötteen ennen ajoa. Uusi ajo kokoaa sen uudelleen senhetkisistä työtiedostoista. Valitse Gitin seuraamia lähdetiedostoja. Enimmäiskoko on 180 000 merkkiä. Salaisuussuodatin on vain alustava tarkistus. Älä sisällytä avaimia tehtäviin, koodiin tai muistioon.

## Ajo

Valittu aineisto lähtee molempiin palveluihin ja vastaukset välitetään ristiin. Oletus on kaksi kierrosta, erillinen Codex-koonti ja yhteenveto eli kuusi mallikutsua. Enimmäismäärä on kymmenen kierrosta, koonti ja yhteenveto eli 22 kutsua, ja lisäksi yksi lyhennyskutsu, jos yhteenveto ylittää 150 sanaa. Käyttö kuluttaa tilien kiintiöitä. Aikakatkaisu on 300 sekuntia kutsua kohti, yhteystestissä 45 sekuntia. Ensimmäisellä kierroksella vastaukset ovat riippumattomat. Sen jälkeen molemmat lukevat edellisen kierroksen arviot. Molempien VALMIS lopettaa keskustelun aikaisintaan toisella kierroksella.

Ajo tulostaa kansion .ai-runs/ alla. audit.md sisältää luvut, input.txt syötteen, discussion.json kierrokset ja report.md loppukoosteen. Raportin alussa on enintään 150 sanan selkokielinen yhteenveto värikoodein 🟢🟠🔴, sen jälkeen koko tekninen raportti ja molempien tekoälyjen keskustelu kaikilta kierroksilta. Jos kutsu epäonnistuu, ajo palauttaa virhekoodin ja säilyttää valmistuneet osat. Tarkista virhe ja aloita uusi ajo. Katselmointi ei kirjoita tuotantokoodiin, tee vetoja tai puske GitHubiin.

Mallit eivät voi ajaa komentoja katselmoinnissa, toteutuksen tarkastuksessa eivätkä keskustelussa. Claudella ei ole niissä työkaluja. Codexin komentotyökalu, verkkohaku, kuvatyökalut ja alitekoälyt poistetaan käytöstä, ja se toimii vain luku -tilassa ilman hyväksyntäpyyntöjä. Codexille jää apply_patch-työkalu, jolle ei ole kytkintä. Se ei voi kirjoittaa eikä palauta tiedoston sisältöä, mutta se voi tarkistaa, onko annettu rivi tiedostossa. Jos Codexin uusi versio ei tunne komentotyökalun kytkintä, kutsu keskeytyy eikä aineistoa lähetetä Codexille.

## Keskustelu terminaalissa

    python coordinator.py --all --chat

Kirjoita viesti suomeksi ja paina Enter. Claude ja Codex vastaavat vuorotellen, ja jälkimmäinen näkee ensimmäisen vastauksen. Aloita viesti "Claude, ..." tai "Codex, ...", jos haluat vain toisen vastaavan. Mallit voivat myös antaa vuoron toisilleen. Yhteen viestiin tulee enintään neljä vastausta, ja --rounds 3 nostaa rajan kuuteen. Uusin keskustelu jatkuu automaattisesti. Komennot ovat /apua, /uusi, /keskustelut, /jatka, /kulutus ja /lopeta. Ilman --all-valintaa mallit voivat lukea vain --files-tiedostot.

Kiintiön käyttö: istunnon alussa mallit saavat projektikartan (tiedostot, funktiot, datatiedostot ja ajojärjestys), muistion, laskennallisen koosteen ja uusimman raportin yhteenvedon. Koodia lähetetään vain, kun malli pyytää sitä riveillä LUE tai HAE, enintään neljä hakukertaa vastausta kohti. Seuraavat viestit jatkavat samaa istuntoa, joten niissä lähtevät vain uudet viestit ja muuttuneiden tiedostojen kuvaukset. Kun istunto kasvaa yli 200 000 merkin, uusi istunto alkaa kartasta ja lyhennetystä keskustelusta. Jokaisen vastauksen alla näkyy sen tokenimäärä.

Turvallisuus: mallit eivät voi lukea tiedostoja eivätkä ajaa komentoja itse. Samat rajoitukset koskevat katselmointia, ja ne on kuvattu kohdassa Ajo. Koordinaattori lähettää vain Gitin seuraamia lähdetiedostoja, ei JSON-dataa eikä .env-tiedostoa. Gitleaks ja salaisuussuodatin tarkistavat jokaisen viestin. Suodattimen epäilemät rivit piilotetaan, joten esimerkiksi hae_kertoimet.py on muilta osin luettavissa. Keskustelu itsessään ei muuta koodia. Se tallentuu kansioon .ai-runs/chat, ja lisäksi Claude Code ja Codex säilyttävät istunnot omissa kansioissaan tällä koneella, jotta niitä voi jatkaa.

### Toteutus keskustelusta

Kun muutoksesta on sovittu, sen voi viedä GitHubiin asti samassa terminaalissa. Komennot käyttävät samoja taustatöitä, suojauksia ja ajokansioita kuin hallintapaneeli, joten toteutus näkyy myös paneelissa.

1. /toteuta: Codex kokoaa keskustelusta ehdotuksen. Vastaa k, e tai kirjoita korjaus. Hyväksytyn ehdotuksen Claude toteuttaa haaraan ai/<ajon tunnus> origin/mainin pohjalta, ja Codex tarkastaa sen. Kierroksia on enintään kolme. Tehtävän voi antaa myös suoraan: /toteuta lisää aikaleima.
2. /testaa: ajaa testit Docker-kontissa ja vertaa malleja, jos mallitiedosto muuttui. /testaa nopea ohittaa vertailun. Ilman Dockeria testejä ei ajeta.
3. /hyvaksy: näyttää muutokset, tarkastuksen ja testien tilan ja kysyy hyväksynnän. Hyväksyntä koskee vain juuri sitä versiota.
4. /julkaise: näyttää lähtevän haaran ja pull requestin kuvauksen, jonka alussa on testien tila. Vahvistuksen jälkeen haara puskataan ja pull request avataan. Jos GitHub CLI ei ole kirjautunut, saat linkin sen avaamiseen. Main-haaraan ei yhdistetä mitään.

/toteuta ja ohje jatkaa avointa toteutusta samassa haarassa, ja uusi versio pitää hyväksyä uudelleen. /peru keskeyttää käynnissä olevan työn. Muuten se poistaa julkaisemattoman haaran vahvistuksen jälkeen ja säästää muutokset ajokansion peruttu-alikansioon. /tila näyttää vaiheen. Ctrl+C palaa keskusteluun, ja työ jatkuu taustalla. Mallit saavat tiedon toteutuksen ja testien tuloksista seuraavan viestin mukana.

## Hallintapaneeli ja toteutus

python kaynnista.py avaa AI Control Centerin. Ehdotukset-sivulla on viisi toimintoa. Kaikki työt ajetaan taustalla, ja paneeli näyttää etenemisen reaaliajassa. Keskeytä-painike pysäyttää työn ja sen aliprosessit.

- 🟢 Hyväksy luo haaran ai/<ajon tunnus> origin/mainin pohjalta erilliseen työhakemistoon %LOCALAPPDATA%\vetovihje-ai. Claude toteuttaa muutokset, ja Codex sekä halutessasi Gemini tarkastavat ne. Kierroksia on enintään viisi. Työ päättyy, kun kaikki tarkastajat kirjoittavat HYVÄKSYTTY.
- 🔴 Hylkää tallentaa päätöksen ja halutessasi myös rivin tähän muistiin.
- 🟠 Pyydä muutoksia jatkaa keskustelua tai toteutusta palautteesi pohjalta. Aiempi historia säilyy.
- 🔵 Testaa ajaa syntaksitarkistuksen ja haaran test_*.py-testit Docker-kontissa. Kontilla ei ole verkkoyhteyttä, salaisuuksia eikä kirjoitusoikeutta projektiin. Kun mallitiedosto muuttuu, vanhaa ja uutta versiota verrataan samalla datalla. Pohjahaaran luotettu koodi hakee liiga.fi-datan ensin isäntäkoneella ja tallentaa vastaukset, minkä jälkeen molemmat versiot lukevat ne kontissa ilman verkkoa.
  - pelaajamalli.py, poisson_malli.py ja hae_maalivahdit.py: walk-forward-testin Brier ja log loss vetotyypeittäin.
  - malli.py: joukkueiden Elo-mallin paras Brier ja valitut parametrit.
  - laske_value.py ja poisson_malli.py: päätösvertailu kerroinsnapshotilla. Molemmat versiot ajetaan samalla ottelut.json-tiedostolla, jäädytetyllä kellolla ja tyhjillä kirjanpidoilla. Raportti listaa valitut vedot ja niiden tuloksen historiallisessa kirjanpidossa. Lisää snapshotteja voi tallentaa kansioon .ai-runs/kerroinarkisto.
  - pelaajatulokset.py vertaillaan käsin.
- 🟣 Julkaise näyttää muutokset. Vasta erillisellä vahvistuksella haara puskataan ja pull request luodaan. Ilman GitHub CLI:tä paneeli antaa valmiin linkin pull requestin luomiseen. Main-haaraan ei yhdistetä mitään.

Rajoitukset: Claude toimii --restricted-tilassa pelkillä tiedostotyökaluilla omassa työhakemistossaan. Komentojen ajo, .env ja hakemiston ulkopuoliset tiedostot on estetty. Ennen jokaista committia palautetaan muutokset .env-, .git- ja .github-tiedostoihin, JSON-dataan, ai_team-kansioon, coordinator.py-, paneeli.py- ja kaynnista.py-tiedostoihin sekä AGENTS.md- ja CLAUDE.md-tiedostoihin. Gitleaks tarkistaa jokaisen lähtevän viestin, commitin ja julkaisun. Tekoälyn koodi ajetaan vain Docker-kontissa: --network none, --read-only, --cap-drop ALL, no-new-privileges, käyttäjä 65534, muisti- ja prosessirajat sekä projektista luettava kopio. Ilman Dockeria testejä ei ajeta, ellei käyttäjä erikseen salli ajoa isäntäkoneella. Keskeytys pysäyttää myös kontit. python kaynnista.py docker asentaa Docker Desktopin, rakentaa testikuvan ja tarkistaa eristyksen. Tiedostot dev.json, dev.md, test.md, events.jsonl ja decision.json jäävät ajokansioon.

## Kaksi konetta

Kehityshaara on feature/ai-team. Kunnes se yhdistetään mainiin, molemmat koneet työskentelevät siinä. Ensimmäisellä kerralla toisella koneella:

    git fetch origin
    git switch feature/ai-team
    python kaynnista.py leaks
    python kaynnista.py test
    python coordinator.py --doctor

Kirjaudu Claude Codeen ja Codexiin VS Code -lisäosissa. Komento gh auth login kirjaa sisään GitHub CLI:n ja python kaynnista.py docker asentaa testien hiekkalaatikon. Pre-commit-hook, .ai-runs ja työhakemistot ovat konekohtaisia, eikä niitä siirretä Gitissä. Aloita jatkossa aina komennolla git pull --ff-only.

Kirjaa tarkistettu päätös komennolla python coordinator.py --remember "Päätös ja perustelu". Tarkista git diff ja siirrä ai_team/MEMORY.md Gitin kautta. Säilytä paikalliset raportit koneella. Hae toisella koneella saman haaran muutokset komennolla git pull --ff-only ja tarkista kirjautumiset. Jos Git ilmoittaa haarojen eronneen, tarkista historia ennen yhdistämistä.

## Ensimmäinen tutkimuskysymys

Tarkista pelaajamalli.py:n paivita_varjo. Se voi korvata aiemman ennusteen ottelun aikana. Lisää tulevia vertailuja varten erillinen ennen ottelua lukittu ennuste, aikaleima, malliversio ja tieto kokoonpanosta. Testaa ennen alkua, aloitushetkellä ja sen jälkeen. Älä päättele nykyisen version tuottoa eri versioita yhdistävästä vedonlyöntihistoriasta.
