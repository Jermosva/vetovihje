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

## Kierros 2

Testejä ei ajettu kierroksella 2: käytössä oli vain tiedostotyökalut.

- NHL:n walk-forward ennustaa joukkueen edellisen pelin pelaajat ja pelipaikat, ei toteutunutta kokoonpanoa.
  Pelaamattomat lasketaan erikseen eikä niitä pisteytetä. Päivän pelaajistoa ei ole historiasta, joten siirretyt
  pelaajat näkyvät testissä pelaamattomina.
- Liigan varjoon ei kirjata mitään pelin alettua. Rivillä on kirjausaika.
- ROI:n virhemarginaali painotetaan panoksilla.
- Varjoon tallennetaan kaikki lasketut rajat ja `sarakkeet`-kenttä. `vertaa_malleja` lukee sarakkeet riviltä.
- Poissaolot: vastauksesta puuttuva joukkue on "ei tarkistettu", ei tyhjä lista.
- `kohdeanalyysi.py`: uutiset ja tekoälyarviot kohteille, joiden value on vähintään −5 % (Liiga ja NHL), sekä arvioiden
  vaikutuksen seuranta. Oletuksena pois päältä. Uutislähteitä ja valmista tekoäly-yhteyttä ei ole.
- `python nhl_pelaajamalli.py --tarkista`: rajapintojen kenttien tarkistus ennen käyttöönottoa.

## Kierros 3

Testejä ei ajettu kierroksella 3: käytössä oli vain tiedostotyökalut.

- Varjoon tallennetaan kertoimien alkuperäinen hakuaika (`kertoimet_haettu`), sivun kuviin `haettu` ja `kambi_haettu`.
  `kohdeanalyysi.py` hyväksyy vain ennen tarkistusta haetut, enintään 3 h vanhat kertoimet.
- Vihjeiden seuranta ei laske mitään nykyisellä markkinapainolla. Pelit ilman tallennettua yhdistettyä arviota (varjon
  versio 2) ovat omana rivinään "Vanhat (vain malli)".
- Kambin tulkinta: vain tunnetut kyllä/ei- ja yli/alle-tyypit, ei palautusrajoja (myös EpicBet ja Coolbet).
  Coolbetin korjaus tulee voimaan, kun kirjanmerkki asennetaan uudelleen.
- NHL, NHL-kertoimet ja poissaololista ovat oletuksena pois päältä (`docs/kayttoonotto.md`).
- ROI:n virhemarginaali huomioi saman ottelun vetojen riippuvuuden (vähintään 10 ottelua).

## Kierros 4

Testejä ei ajettu kierroksella 4: käytössä oli vain tiedostotyökalut. Regressiotestit on kirjoitettu, mutta niiden
tulosta ei tiedetä. Aja ne ensin (`docs/kayttoonotto.md`, vaihe 1) ja kirjaa tulos tähän.

- Sivu hakee NHL-kertoimet vain, jos `KERTOIMET_KAYTOSSA` oli päällä ennusteita laskettaessa.
- Kambin maalintekijälistan poikkeus on poistettu: tuntematon vaihtoehtotyyppi ohitetaan aina. HUOM: jos Kambi käyttää
  listassa muuta tyyppiä kuin `OT_YES`, myös Liigan Unibet-maalikertoimet puuttuvat. Ajon tuloste ja selaimen konsoli
  kertovat ohitetun tyypin. Lisää se `KAMBI_KYLLA`-listaan (Python ja sivu) vasta, kun merkitys on varmistettu.
- Vihjepäätös (`vihjeet`: varma/iso ja ⚠) tallennetaan varjoon ennen peliä, ja seuranta lukee sen. Vanhat pelit ilman
  päätöstä ovat omilla "Vanhat"-riveillään kiinteillä säännöillä, joten "Kaikki vihjeet" alkaa tyhjästä.
- Tulevaisuuteen päivätyt uutiset suljetaan pois, ja syötteen lataus keskeytyy kokorajaan.
- Tekoäly valitsee vain ohjelman toteamia havaintoja. Se ei kirjoita tekstiä eikä lukuja.
- NHL:n walk-forward pisteyttää kaikki lasketut rajat. Sitä ei ole ajettu.

## Kierros 5

Testejä ei ajettu kierroksella 5: käytössä oli vain tiedostotyökalut. Kierrosten 2–5 regressiotestien läpäisystä ei
siis ole näyttöä. TARVITSEE KÄYTTÄJÄÄ: aja `python -m unittest discover -p "test_*.py"` (Node asennettuna, muuten sivun
testit ohitetaan) ja kirjaa tulos tähän.

- `kohdeanalyysi.py` lukee markkinapainon ennustetiedostosta (`malli.markkina_paino`), kuten sivu.
- Varjo: yli 3 h vanhaa tai hakuajatonta kerrointa ei yhdistetä uuteen ennusteeseen.
- Kerroinkuviin tallennetaan hakuajat myös Actionsissa. Kohdeanalyysi ei käytä kuvia ilman hakuaikaa, joten vanhat
  kuvat jäävät pois.
- Alkaneelle ottelulle ei lasketa valueta. Veto kirjataan jälkikirjauksena (`jalkikirjaus`) ilman todennäköisyyksiä: se
  näkyy saldossa ja kohdassa "Kirjausaika", ei muissa vertailuissa. Sama koskee vanhoja ottelun alettua kirjattuja vetoja,
  joten "Mistä tulos tulee?" -luvut muuttuvat.
- Tekoälyn kanta vaatii samansuuntaisen havainnon. Avoin, vanha tai päiväämätön uutinen ei riitä.
- Perustelu ei enää väitä pienen valuen mahtuvan virhemarginaaliin.

## Kierros 6

Testejä ei ajettu kierroksella 6: käytössä oli vain tiedostotyökalut. Kierroksen 5 TARVITSEE KÄYTTÄJÄÄ -rivi on yhä
voimassa.

- Varjo hyväksyy vain 0–3 h vanhat kertoimet, myös uudesta hausta. Tulevaisuuteen päivätty hylätään.
- Kambin markkinan koko nimen on täsmättävä (`KAMBI_MARKKINAT`, samat lausekkeet sivulla). HUOM: muodot perustuvat koodin
  ja testien esimerkkeihin, eivät tuoreeseen vastaukseen. Syöttömarkkinan nimeä ei ole dokumentoitu missään. Ajo tulostaa
  rivin "Kambin ohitetut pelaajamarkkinat": jos tavallinen piste-, syöttö- tai maaliveto on siinä, lisää sen muoto
  molempiin tiedostoihin.
- Analyysit tallentuvat versioina (`kohteet: {tunnus: [versio, ...]}`), eikä vanhoja muuteta tai poisteta. Seurannassa on
  aina ensimmäinen versio (`seurattava` tallentuu otteluun). Rajoitus: myöhemmin tulleen uutisen tai tekoälyarvion
  vaikutus ei näy vertailussa.
- Kielteinen, epävarma tai kysyvä uutisotsikko on "avoin". Myös "ei pelaa loukkaantumisen takia" on siksi avoin.
- NHL:n korjaama tilasto päivittyy varjoon, ja vanha jää kenttään `tuloshistoria`. Haku kattaa vain `UUSINTA_PAIVAT`
  päivää, joten myöhempi korjaus jää huomaamatta. Liigan varjossa ja ratkaistuissa vedoissa korjausta ei ole.
- Tekemättä: markkinavertailu walk-forward-testissä (historiallisia NHL-kertoimia ei ole).

## Kierros 7

Testejä ei ajettu kierroksella 7: käytössä oli vain tiedostotyökalut. Regressiotestit on kirjoitettu, mutta niiden
tulosta ei tiedetä.

TARVITSEE KÄYTTÄJÄÄ: aja `python -m unittest discover -p "test_*.py"` (Node asennettuna) ja kirjaa tulos tähän.

- Varjo tallentaa jokaisen ajon omana versionaan. Pelin rivillä on seurattava versio: ensimmäinen, jossa on kertoimet.
  Se ei muutu enää. Muut versiot ovat kentässä `versiot`. Korvaa kierroksen 5 kentän `vanhentunut`. HUOM: seuranta mittaa
  nyt ensimmäistä kerrointa, vanhat rivit viimeistä ennen peliä, joten ROI-luvut eivät ole täysin vertailukelpoisia.
- Rajoitus: versiot kasvattavat varjotiedostoja, jotka sivu lataa kokonaan. Seuraa kokoa, kun NHL-kertoimet otetaan
  käyttöön (noin 1 300 ottelua kaudessa, useita ajoja per ottelu). Tarvittaessa versiot omaan tiedostoonsa.
- EpicBetin ryhmän koko nimen on täsmättävä (`EPICBET_MARKKINAT`). HUOM: nimet perustuvat koodin aiempiin esimerkkeihin,
  eivät tuoreeseen vastaukseen. Selaimen konsoli listaa ohitetut nimet. Jatkoajan mukanaoloa ei ole vahvistettu.
- NHL:n walk-forward sovittaa joukkuemallin samoista 60 minuutin tuloksista kuin tuotanto (`poisson_malli.hae_pelit`).
  `--testaa` hakee ne verkosta eikä aja testiä, jos tuloksia puuttuu yli 1 %.
- Itse syötetty kerroin saa syöttöajan ja menee kerroinkuvaan (yhtiö "oma"), jonka kohdeanalyysi lukee 3 tunnin ajan.
  Vaatii GitHub-tokenin ja painikkeen "Tallenna kerroinkuva": ilman tokenia kuva jää selaimeen. Vedon tallennus
  lähettää vain kirjatun vedon kertoimen.
- Uutisten välimuisti kelpaa epäonnistuneen haun jälkeen enintään 6 tuntia (`UUTISIKA_MAX_H`), ja "Miksi?"-osio kertoo,
  minkä lähteen tarkistus epäonnistui.

## Tarkastuksen korjaukset (haara feature/nhl-korjaukset, 23.12.2026)

Pohjana kierros 7. Koko testisarja (122 testiä, Node mukana) ajettiin ensimmäisen kerran eristetyssä kontissa, ja se
meni läpi, joten kierrosten 2–7 TARVITSEE KÄYTTÄJÄÄ -rivit on hoidettu. Jokaisesta korjauksesta on testi, joka
epäonnistuu vanhalla koodilla.

- Coolbet: markkinan koko nimen on täsmättävä. Ylivoimapisteet, erät ja yhdistelmävedot eivät enää tule tavallisiksi
  vedoiksi. Ohitettujen nimet näkyvät ilmoituksessa ja konsolissa. HUOM: asenna kirjanmerkki uudelleen. Nimet
  perustuvat koodin aiempiin lausekkeisiin, eivät tuoreeseen vastaukseen.
- EpicBet ja Coolbet: jatkoaikasääntö on yhtiökohtainen valinta `JATKOAIKA_MUKAAN` (pelaajat.js ja pelaajakertoimet.py), ja
  se on vahvistamatta. Hinnat näkyvät suluissa, mutta eivät ole EV-vertailussa, vihjeissä eivätkä uutistarkistuksessa.
  TARVITSEE KÄYTTÄJÄÄ: lue yhtiön säännöistä, lasketaanko pelaajan maalit, syötöt ja pisteet myös jatkoajalta. Jos kyllä,
  vaihda arvoksi `true` / `True`. Kerroin on sitä ennen syötettävä itse, jos haluat sen mukaan.
- Uutistarkistus: käsin syötetyistä kertoimista valitaan uusin pelaajan ja vetotyypin mukaan. Aiemmin koko kerroinkuva
  sai vanhimman syöttönsä ajan, joten uusi hinta saattoi jäädä vanhemman kuvan alle.
- Suljettu markkina erotetaan epäonnistuneesta hausta (Kambi ja Veikkaus). Onnistunut haku ilman vetoja poistaa vanhan hinnan varjosta, vihjeistä ja kohdeanalyysista heti. Hakuvirheessä vanha hinta kelpaa yhä enintään kolme tuntia. Testit 133/133 OK.
- Vedon tallennus lähettää käsin syötetyistä kertoimista vain kirjatun vedon. Muut lähtevät vain painikkeella "Tallenna kerroinkuva". Testit 134/134 OK.
- Varjokirjanpito: pelaaja, jolla on voimassa oleva poissaolomerkintä, ei ole vihje (sama sääntö kuin sivulla). Ennuste ja kerroin kirjataan silti. NHL-ennakkovihjeiden näyttö sivulla on Codexin commitissa 68428b7. Testit 135/135 OK.
- Liigan jälkikäteen korjatut tilastot: 7 pelissä 287:stä (kausi 2027) maalin- tai syötöntekijä oli muuttunut haun jälkeen. Tuoreet pelit haetaan nyt uudelleen 30 päivän ajan 3 päivän välein, ja varjon toteuma päivittyy (vanha jää kenttään `tuloshistoria`). Ratkaistua vetoa ei muuteta, mutta ajo ilmoittaa siitä. Yksikään 82 vedosta ei osunut näihin peleihin. Jatkoaika lasketaan oikein, eivätkä voittolaukaukset tai hylätyt maalit ole mukana. Testit 139/139 OK.
- Uutistarkistus: poissaolouutinen on vanhentunut, jos pelaaja on pelannut sen jälkeen (oletetun kokoonpanon pohjapeli). Aiemmin se varoitti seitsemän päivää. Samana päivänä julkaistu jää voimaan, koska järjestystä ei tiedetä. Testit 140/140 OK.
- Tarkistettu oikealla datalla 23.12.2026: NHL:n `skater/summary` ja ottelupöytäkirja antavat samat maalit, syötöt ja laukaukset kuudesta jatkoajalle menneestä pelistä. Jatkoaikamaalit ovat mukana, voittolaukaukset eivät. Haku toimii vasta Codexin commitin 4bcab1e kyselyllä.
- 23.12.2026 (testit 161/161 OK, yksi oikea Claude Haiku -kutsu): `kohdeanalyysi.py` kokoaa jokaiselle kohteelle (value ≥ −5 %) tiivistelmän: faktat, tulkinta mallin ja markkinan erosta, epävarmuudet. Saman ottelun kohteet kysytään tekoälyltä yhdellä kutsulla. Oletuksena yhä pois päältä: `--yle` ja `--claude` ottavat valmiit yhteydet käyttöön. NHL-uutisille ei ole sallittua lähdettä (NHL.comin ehdot kieltävät luvattoman keruun).
- 23.12.2026 (testit 186/186 OK): NHL-malli versio 2 (ylivoima erikseen, vastustajan laukaukset, peliaika 3 ja 20 pelistä), versio 1 kirjataan varjoon vertailuksi. Liigan versio 7 pysyy käytössä, ja versio 8 (laukaukset, xG, peliaika, Corsi) kirjataan rinnalla haastajana. `mallien_seuranta.py` vertaa versioita kaikissa vedoissa ja erikseen vedoissa, joille on kerroin. NHL-joukkuemallin tuloshaku korjattu (haara feature/nhl-joukkuemalli): malli oli jäänyt 20.10.2026 tilaan, eikä vanhentuneella mallilla enää ennusteta. Perustelut: `analyysi/README.md`.
24.12.2026 (testit 205/205 OK, Chrome-testi 1440 ja 390 px OK): NHL- ja Liiga-työ yhdistetty yhdeksi versioksi. NHL-malli käyttää kaikkia 3 224 peliä, ylivoimarooli lisätty syöttöihin. Liigan ajot (maalivahdit, pelitilastot, joukkuemalli, pelaajamalli, value) ajettu oikealla datalla vanhalla ja uudella koodilla: kirjanpito, vedot ja varjo säilyivät, erot johtuvat vain liiga.fi:n korjaamista tilastoista (6 peliä) ja haastajamallin lisäkentistä. value testattiin lokakuun kerroinlistalla, jonka päivät siirrettiin.
24.12.2026 (testit 205/205 OK, julkisen sivun Chrome-testi OK): Kokonaisuus julkaistu mainiin (d1af9ff) ja sivulle jermosva.github.io/vetovihje käyttäjän pyynnöstä. PR 1 sulkeutui yhdistettynä. Vihjeiden seurannan otsikko näyttää myös vanhat vihjeet.
24.12.2026 (testit 209/209 OK, vanha ja uusi koodi ajettu samoilla kertoimilla): Ottelupuolen versio 11. Versio 10 esti kaikki Liigan vedot 1.12. alkaen (102 ehdokasta), koska aloittavia maalivahteja ei julkaista ennen ajoja. Maalivahtikorjaus poistettiin Liigan ottelumallista, koska se ei parantanut ennustetta oikein tehdyssä testissä (`analyysi/README.md`). NHL:n ottelumalli laski 2.–22.12. lokakuun luvuilla, joten sen joulukuun tuloksista ei voi arvioida mallia. Ajo varoittaa nyt, jos malli puuttuu sarjan kaikilta ehdokkailta.
24.12.2026 (testit 221/221 OK, Chrome-testi 1440 ja 390 px OK): NHL sai saman Kertoimet-osion kuin Liiga: EpicBet haetaan selaimessa ja Coolbet liitetään kirjanmerkillä. EpicBetin jatkoaikasääntö maaleille, syötöille ja pisteille on vahvistettu käyttäjältä, laukauksilla on oma sääntönsä. NHL-mallin versio 3: laukauksille leveämpi jakauma, uudet rajat 1+, 6+, 7+ ja 3+ syöttöä (`analyysi/README.md`). Veikkauksen NHL-hinnat hylättiin, jos yhtiö ilmoitti alun 5 minuuttia myöhemmin (3 ottelua 11:stä): alkuaika saa nyt erota alle kolme tuntia. NHL:n varjo ja hintahistoria eivät enää kasva joka ajossa.
24.12.2026 (testit 221/221 OK, haku kokeiltu oikealla rajapinnalla ilman kulutusta): `hae_kertoimet.py` hakee vain seuraavan 24 tunnin ottelut, koska muita ei käytetä, ja säästää Liigan hakuja, jos kiintiö ei riitä kuun loppuun. Ajo varoittaa GitHubissa, jos kertoimia puuttuu. Tausta: 22.12. iltaajo ei saanut kertoimia mutta näytti onnistuneelta.
24.12.2026 (testit 228/228 OK, ajoketju ajettu oikeilla rajapinnoilla ilman Odds APIa): Liiga-, SHL- ja NHL-hauilla on aikaraja ja kolme yritystä (`verkko.py`). Yhden sarjan katkos ei enää pysäytä muita. Jos yksikin kausi puuttuu, ottelumallia ei lasketa vajaasta aineistosta, ja vanhentunut joukkuemalli estää myös Liigan pelaajaennusteet. Avoimesta vedosta varoitetaan, kun tulos on puuttunut yli kolme päivää.
24.12.2026 (testit 230/230 OK, Chrome-testi 1440 ja 390 px OK): NHL:n ylivoimapisteet 1+ ja 2+ (`analyysi/ylivoimapisteet.py`). Vihjepäätös tallentuu varjoon nyt kaikista NHL-vedoista, joista sivu tekee vihjeen. Aiemmin tallentuivat vain neljä perusvetoa, joten laukausvihjeiden tulosta ei olisi voinut mitata. Sivun vihjeseuranta ja kalibraatio näyttävät myös laukaukset ja ylivoimapisteet.
24.12.2026 (testit 248/248 OK, Chrome-testi 1440 ja 390 px oikeilla hauilla OK): uusi Varmat-välilehti (`varmat.js`) etsii kahden yhtiön hintaerot lajeista, joissa ei voi tulla tasapeliä. Kambi (Paf, Unibet tai LeoVegas) ja Veikkaus haetaan selaimessa, noin 36 hakua ja 2 sekuntia, ei Odds APIa. Kaikki 74 paria, joissa nimet tai alkuajat erosivat, tarkistettiin käsin: ei virheitä. Kerroin luetaan aina nimen mukaan, koska kumpikaan yhtiö ei listaa kotijoukkuetta aina ensin. EpicBetin ja Coolbetin kirjanmerkkiä (`varmat_kirjanmerkki.js`) on kokeiltu vain jäljitellyillä vastauksilla.

24.12.2026 (testit 260/260 OK, Chrome-testi 1440 ja 390 px OK): Varmat-välilehdelle Kertoimet-osio, TonyBet, kaikki kolme Kambi-yhtiötä, EpicBetin suora haku ja The Odds API napista. TonyBetin 504 ottelusta 289 löytyi myös muilta. Kaikki 142 nimeltään tai ajaltaan poikkeavaa paria tarkistettiin käsin: ei virheitä. Muut kokeillut yhtiöt (mm. Betsson, NordicBet, Smarkets, 22bet, OlyBet, Novibet, bwin, Betfair) estävät haun muilta sivuilta tai vaativat tunnuksia. The Odds API:n kertoimia ja EpicBetin listan muotoa on kokeiltu vain jäljitellyillä vastauksilla. TonyBetin ehtoja Suomen pelaajille ei saatu luettua.
26.12.2026 (testit 305/305 OK, Chrome-testi 1440 ja 390 px keksityillä EpicBet-vastauksilla OK): EpicBetiltä näkyi "0 kerrointa, haettu", vaikka sillä oli vetoja. Todennäköisin syy: 23.12. alkaen markkinan koko nimen piti täsmätä, joten esim. "Pelaajan Maalit (sis. jatkoaika)" hylättiin. Nyt nimen perässä saa olla sanoja, jotka eivät muuta vetoa (`EPICBET_LISASANAT`). Erä, ylivoima ja varsinainen peliaika hylätään yhä. Sivu kertoo nyt, miksi hintoja ei tullut, ja "Kopioi vikatiedot" antaa EpicBetin vastauksen. Käyttäjän vikatiedot vahvistivat syyn: nimi on "Pelaajan Maalit: 1+" ja raja kentässä `line` (0.5). Se hyväksytään nyt, ja testissä on EpicBetin oikea vastaus. EpicBetin NHL-numero on 193 (käyttäjä haki sen), ja lyhyet joukkuenimet kuten "FLA Panthers" tunnistetaan (`NHL_KAUPUNGIT`).
26.12.2026 (testit 308/308 OK, Chrome-testi keksityillä Coolbet-vastauksilla OK): EpicBet toimii käyttäjän selaimessa (Liiga 1291, NHL 2505 kerrointa). Coolbetin kirjanmerkki ei tunnistanut yhtään 11 markkinan nimestä. Kirjanmerkki (versio 2) kopioi nyt vedot sellaisinaan, ja sivu tulkitsee ne (`coolbetVetotyyppi`), joten nimikorjaus ei vaadi uutta asennusta. Oikeat nimet ovat muotoa "[player] Pisteet Yli/Alle 0.5" ja "Tekee / Ei tee maalia: [player]", ja ne tunnistetaan. Coolbet on EV-vertailussa käyttäjän päätöksellä. TARVITSEE KÄYTTÄJÄÄ: lue Coolbetin säännöistä, kuuluuko jatkoaika pelaajavetoihin (`JATKOAIKA_MUKAAN`).
26.12.2026 (testit 314/314 OK, Chrome-testi 1440 ja 390 px OK, koeajo oikealla Claudella): tekoälyn uutishaku (`ai_arviot.py`) tutkii syvähaulla jokaisen 30 tunnin sisällä alkavan Liigan ja NHL:n pelin, aiemmin vain 12 pelaajaa. Pelin uutiset ja löydöt pelaajista näkyvät kaikissa pelin vedoissa ja Pelaajat-sivun osassa "Pelien uutiset". Ajo on yhä käsin käynnistettävä. Avoinna: ajastus GitHubiin odottaa käyttäjän lupaa.

## Käyttöönotto

Ohjeet: `docs/kayttoonotto.md`. NHL päivittyy työnkulussa `.github/workflows/nhl.yml` Vetovihjeen ajojen perässä ja GitHubin tuntiajastuksella, joka voi myöhästyä.
Liigan työnkulkuja ei muutettu. `mallien_seuranta.py` ja `kohdeanalyysi.py` ajetaan käsin.

## Tarkistettava oikealla datalla

Rajapintojen vastauksia ei päästy kokeilemaan, joten nämä ovat vahvistamatta:

1. NHL:n `skater/summary` (pelikohtaiset rivit, sivutus), `schedule`, `roster` ja `boxscore`: kenttien nimet.
2. Kambin NHL-polku `ice_hockey/nhl/all/all` ja pelaajamarkkinoiden nimet. EpicBetin ja Coolbetin laukausmarkkinoiden
   nimet: hyväksytään vain "laukaukset maalia kohti", "maalia kohden", "kohti maalia" ja "maaliin". Muut näkyvät sivulla nimellä.
3. Veikkauksen NHL-ottelujen joukkuenimet (tagi 944).
4. ESPN:n `nhl/injuries`: rajapinta on dokumentoimaton. Tarkista kenttien nimet (`pelaajauutiset.py`) ja käyttöehdot.
   Jos muoto on eri, ajo tulostaa "NHL-poissaolot: ei saatu" ja sivu näyttää "ei tarkistettu".
5. Mallin tarkkuus: `python nhl_pelaajamalli.py --testaa`. Kutistukset ja laukauspaino ovat lähtöarvoja.

## Seuraavat vaiheet

1. NHL:n ensimmäiset pelaajahinnat: pelejä on seuraavan kerran 27.12. klo 1.00 Suomen aikaa. Tarkista silloin sivun
   markkinaraportista, tunnistuvatko Kambin ja Veikkauksen NHL-pelaajamarkkinat, ja `nhl_hintahistoria.json`.
   Vaihda NHL:n `ASETUKSET` vain, jos muutos voittaa säätökaudella ja kestää varmistuskauden (`analyysi/nhl_testi.py`).
2. Liigan tappiot: vertaa `vertaa_malleja`-tulostetta ja vetojen CLV:tä. Hypoteesi: vanhoissa vedoissa (ennen versiota 5)
   value laskettiin pelkällä mallilla, joka oli Kambia epätarkempi (`analyysi/README.md`: 1+ piste 0,647 vs 0,636).
   Lisäksi 27 vedosta, joissa on aikatieto, 14 on kirjattu ottelun alettua, ja 27 vedosta, joissa on Kambin tieto, 22:lta
   puuttui markkinan reilu todennäköisyys (value vain mallista). Katso näiden ROI kohdasta "Mistä tulos tulee?".
3. Pinnaclen pelaajakertoimet: etsi luotettava lähde.
   NHL:n blokkaukset, taklaukset ja torjunnat: mallia ei ole, ja niitä varten pitäisi hakea lisää tilastoja NHL:stä.
   Varmat-välilehti: EpicBetin ja Coolbetin ottelulistojen todellinen muoto selviää käyttäjän ensimmäisestä liitoksesta. Jos
   kirjanmerkki ei tunnista voittajavetoa, se kopioi näytteen, jonka perusteella tuki korjataan. Yhtiöiden luovutussääntöjä
   ei ole vahvistettu.
   Yhdistelmä pelaajat -välilehti: vertaa tallennettujen lappujen osumia arvioon, kun niitä on vähintään 50. Tarkista EpicBetin säännöt
   pelaajavetojen yhdistämisestä ja aja `analyysi/yhdistelmat.py` uudelleen kauden lopussa.
4. Aloittava maalivahti: etsi luotettava maksuton lähde. Liigan poissaolot: selvitä, täyttääkö liiga.fi tulevan
   ottelun `injured`- ja `suspended`-kentät ennen kokoonpanon julkaisua.
5. Uutiset ja tekoäly (`kohdeanalyysi.py`): kokeiltu Ylen syötteellä ja yhdellä oikealla tekoälykutsulla, oletuksena pois
   päältä. NHL-uutisille puuttuu sallittu lähde. Puuttuu: taivutettujen suomenkielisten
   nimien tunnistus, uutisen perusteella päivitetty ennuste, artikkelien sisältö ja tulosten näyttö sivun Statsit-osiossa (nyt vain ajon tulosteessa).
6. Poissaolojen vaikutus: vertaa varjosta, kuinka usein listalla ollut pelaaja pelasi ja osuiko ennuste.
27.12.2026 (testit 322/322 OK, selaintestit Safarin moottorilla iPhonen koossa ja Chromella OK, koeajo oikealla Claudella): Coolbetin kirjanmerkki avaa Vetovihjeen, ja hinnat tulevat osoitteen lopussa, joten sama toimii iPhonen Safarissa ilman kopiointia. Oikealla iPhonella ja oikealla Coolbetillä tätä ei ole vielä kokeiltu. Coolbetin hintoja ei voi hakea palvelimella: coolbet.com vastaa botintarkistuksella. EpicBet vastaa ennen pelaajavetojen avaamista joukkuevedoilla, ja sivu kertoo sen nyt oikein. Tekoälyn uutishaku tutkii joukkueen kerrallaan ja selittää jokaisen pelaajan, jonka osuma on yli 25 %. Yhdistelmälapuilla on perustelut. Ajastus `ai_arviot.yml` on valmis ja odottaa salaisuutta `CLAUDE_CODE_OAUTH_TOKEN` (ohje: docs/kayttoonotto.md).
