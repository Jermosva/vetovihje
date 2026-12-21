# Claude Code ja Codex vetovihjeprojektissa

Käytä Python 3.10+ ja Git. Aja projektin juuressa. Molempien VS Code -lisäosien Windows-ohjelmat löytyvät myös ilman PATH-asennusta. Tarvittaessa aseta CLAUDE_BIN ja CODEX_BIN osoittamaan omiin suoritettaviin ohjelmiisi. Kirjaudu kummankin palvelun omalla tilillä molemmilla koneilla.

## Käyttöönotto

1. python coordinator.py --doctor tarkistaa ohjelmat ja kirjautumiset.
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

## Hallintapaneeli ja toteutus

python kaynnista.py avaa AI Control Centerin. Ehdotukset-sivulla on viisi toimintoa. Kaikki työt ajetaan taustalla, ja paneeli näyttää etenemisen reaaliajassa. Keskeytä-painike pysäyttää työn ja sen aliprosessit.

- 🟢 Hyväksy luo haaran ai/<ajon tunnus> origin/mainin pohjalta erilliseen työhakemistoon %LOCALAPPDATA%\vetovihje-ai. Claude toteuttaa muutokset, ja Codex sekä halutessasi Gemini tarkastavat ne. Kierroksia on enintään viisi. Työ päättyy, kun kaikki tarkastajat kirjoittavat HYVÄKSYTTY.
- 🔴 Hylkää tallentaa päätöksen ja halutessasi myös rivin tähän muistiin.
- 🟠 Pyydä muutoksia jatkaa keskustelua tai toteutusta palautteesi pohjalta. Aiempi historia säilyy.
- 🔵 Testaa ajaa syntaksitarkistuksen ja haaran test_*.py-testit. Kun pelaajamalli.py, poisson_malli.py tai hae_maalivahdit.py muuttuu, vanhaa ja uutta mallia verrataan historiallisella walk-forward-testillä. Muissa mallitiedostoissa vertailu tehdään käsin.
- 🟣 Julkaise näyttää muutokset. Vasta erillisellä vahvistuksella haara puskataan ja pull request luodaan. Ilman GitHub CLI:tä paneeli antaa valmiin linkin pull requestin luomiseen. Main-haaraan ei yhdistetä mitään.

Rajoitukset: Claude toimii --restricted-tilassa pelkillä tiedostotyökaluilla omassa työhakemistossaan. Komentojen ajo, .env ja hakemiston ulkopuoliset tiedostot on estetty. Ennen jokaista committia palautetaan muutokset .env-, .git- ja .github-tiedostoihin, JSON-dataan, ai_team-kansioon, coordinator.py-, paneeli.py- ja kaynnista.py-tiedostoihin sekä AGENTS.md- ja CLAUDE.md-tiedostoihin. Gitleaks tarkistaa jokaisen lähtevän viestin, commitin ja julkaisun. Testit ajavat tekoälyn koodia ilman avaimia sisältäviä ympäristömuuttujia. Se ei kuitenkaan ole käyttöjärjestelmän hiekkalaatikko, joten tarkista muutokset ennen testausta. Tiedostot dev.json, dev.md, test.md, events.jsonl ja decision.json jäävät ajokansioon.

## Kaksi konetta

Kirjaa tarkistettu päätös komennolla python coordinator.py --remember "Päätös ja perustelu". Tarkista git diff ja siirrä ai_team/MEMORY.md Gitin kautta. Säilytä paikalliset raportit koneella. Hae toisella koneella saman haaran muutokset komennolla git pull --ff-only ja tarkista kirjautumiset. Jos Git ilmoittaa haarojen eronneen, tarkista historia ennen yhdistämistä.

## Ensimmäinen tutkimuskysymys

Tarkista pelaajamalli.py:n paivita_varjo. Se voi korvata aiemman ennusteen ottelun aikana. Lisää tulevia vertailuja varten erillinen ennen ottelua lukittu ennuste, aikaleima, malliversio ja tieto kokoonpanosta. Testaa ennen alkua, aloitushetkellä ja sen jälkeen. Älä päättele nykyisen version tuottoa eri versioita yhdistävästä vedonlyöntihistoriasta.
