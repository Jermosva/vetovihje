# Käyttöönotto

## Paikallinen NHL-esikatselu

Asenna projektin requirements.txt-riippuvuudet. Aja projektikansiossa
`python nhl_esikatselu.py`. Komento käyttää repon pelihistoriaa (`nhl_pelaajat.json`), hakee puuttuvat päivät, seuraavan 96 tunnin
ottelut sekä Kambin ja Veikkauksen kertoimet. Käytä komentoa
`python nhl_esikatselu.py --nayta` avataksesi viimeksi lasketut ennusteet heti.
Seuraa päivämääriä terminaalissa. Avaa tulostettu
paikallinen osoite. Pysäytä Ctrl+C:llä ja päivitä tiedot ajamalla komento uudelleen.

Pelaajat-sivun NHL-listat käyttävät Liigan vihjerajoja. NHL:n
kokoonpanot ovat arvioita. Jos kertoimia puuttuu, avaa ennakkotaulukko,
valitse vetotyyppi ja syötä oma kerroin. Vihjettä ei synny ilman riittävää
kerrointa. Vihjettä klikkaamalla avaat pelaajan rivin. Ennusteiden ja
toteumien paikallinen seuranta kertyy .nhl-esikatselu-kansioon. Tiedostot
eivät siirry GitHubiin. Älä kirjaa testivetoja oikeaan vetokirjanpitoon.

NHL:n automaattipäivitys kuvataan kohdassa 3.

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

## 3. NHL:n automaattipäivitys

Erillinen `.github/workflows/nhl.yml` ajaa komennon `python nhl_paivitys.py`.
Se käyttää Python 3.12:ta ja Node 22:ta. Windowsin tarvitsema `tzdata` on tiedostossa requirements.txt.
Kohdan 2 pitkän historiatestin kytkimiä ei tarvitse muuttaa.
Ominaisuushaarassa työnkulun käynnistävät tiedostossa luetellut koodimuutokset.
Oletushaarassa ajo käynnistyy kahdella tavalla: GitHubin tuntiajastuksella ja aina, kun Vetovihje- tai
Pelaajaennusteet-ajo päättyy. Tuntiajastus voi myöhästyä: 24.12.2026 kolme ensimmäistä kertaa jäi väliin.
Vetovihjeen ajot käynnistää cron-job.org viisi kertaa päivässä (klo 12.45, 13.15, 17.15, 22.15 ja 22.45 talviaikaa).
Jos haluat varmasti tunneittaisen NHL-päivityksen, lisää cron-job.orgiin samanlainen ajo osoitteeseen
`https://api.github.com/repos/Jermosva/vetovihje/actions/workflows/nhl.yml/dispatches`.
Ajo päivittää vain oman haaransa NHL-tiedostot (`nhl_*.json`) sekä NHL-vetojen tulokset yhteiseen tulostiedostoon. Epäonnistuneesta ajosta ei tehdä datacommitia.

NHL-pelipäivä vaihtuu klo 10 UTC. `nhl_pelaajat.json` sisältää kaikki pelit kaudesta 2024–25 alkaen (3 224 peliä
23.12.2026). Päivitys täydentää sitä ja tarkistaa uudestaan viime päivien tulokset. Älä poista tiedostoa: koko
historian haku kestäisi yli työnkulun aikarajan, ja 28 päivän historialla malli oli selvästi heikompi
(`analyysi/README.md`). Ennuste kattaa 96 tuntia.
Sivu näyttää ajan Suomen ajassa. Pelaajien toteumat kirjataan varjoon tilastoista.
Kokoonpano on oletettu, kunnes lähde ilmoittaa vahvistetun kokoonpanon.
Nykyinen NHL-malli tuottaa vain oletettuja kokoonpanoja.

Kambi ja Veikkaus käyttävät täsmääviä joukkueita (alkuaika saa erota alle kolme tuntia) ja jatkoajan sisältäviä
pelaajamarkkinoita. `nhl_hintahistoria.json` säilyttää 30 päivää hintojen muutokset ja yhden loppuhinnan ottelua edeltävien
kolmen tunnin ajalta. Koko hintalistaa ei tallenneta joka ajossa, jotta tiedosto ei kasva yli GitHubin 100 Mt:n rajan.
Samasta syystä ennuste kirjataan varjoon enintään kuuden tunnin välein (kahden viime tunnin aikana joka ajossa), ja
ratkaistujen pelien vanhat versiot siirtyvät neljän päivän jälkeen tiedostoon `nhl_varjoarkisto_VVVV-KK.json`.

EpicBetin hinnat sivu hakee selaimessa kuten Liigassa (NHL:n sarjanumero 193). Jos EpicBet vaihtaa numeron, avaa epicbet.com:n
NHL-ottelulista, paina kirjanmerkkiä ja liitä teksti kohtaan "Hae Coolbet-kertoimet", kun sarjaksi on valittu NHL.
Coolbetin hinnat tulevat samalla kirjanmerkillä coolbet.com:n NHL-sivulta tietokoneella ja iPhonen Safarissa: kirjanmerkki avaa
Vetovihjeen, ja hinnat ovat osoitteen lopussa (`#coolbet=`, `vastaanotaSiirto`). Täysin itsestään Coolbetin hinnat eivät tule: palvelin
saa coolbet.com:sta vain botintarkistuksen (kokeiltu 27.12.2026), eikä estoa kierretä. Markkinat, joita sivu ei tunnista, luetellaan
Kertoimet-osiossa. EpicBetin haku antaa 11 seuraavaa ottelua.
Itse syötetyt hinnat ja niiden historia säilyvät vain selaimessa.
Vanhentuneet hinnat poistuvat vertailusta kolmessa tunnissa tai pelin alkaessa.
Käyttöliittymä käyttää neljän alkuperäisen vihjetyypin rajoja ja muille 35 prosentin
osumarajaa. Raja on käyttöliittymän luokittelu, eikä sitä ole kalibroitu NHL:lle.

Selaintesti käyttää paikallista Chromea ja ohittaa ulkoiset pyynnöt.
Asenna `npm install --no-save playwright-core` ja käynnistä esikatselu.
Aja toisessa terminaalissa `node test_nhl_selain.cjs "OSOITE"`, jossa OSOITE
on esikatselun tulostama koko URL. Testi tarvitsee tulevia pelejä.

NHL-ajo laskee joukkuemallin itse kerran pelipäivässä tiedostoon `nhl_joukkuemalli.json`. Repon `poisson.json`
ei päivity, koska muut ajot laskevat sen vain omaan käyttöönsä. Ajolla on oma jono, jotta se ei voi perua odottavaa
vetoajoa, ja se siirtää tallennuksensa muiden commitien päälle.

### Sivuston tarkistus ja kertoimien seuranta

Kun omistaja on hyväksynyt PR:n ja Pages-julkaisu on valmis, suorita
`node test_nhl_selain.cjs "https://jermosva.github.io/vetovihje/?sarja=NHL#pelaajat"`.
Julkinen testi käyttää vain lukuoperaatioita. Jos pelejä ei ole, tarkista pelaajarivit seuraavana pelipäivänä.

EpicBet value -osio toimii Liigassa ja NHL:ssä. Oletus on EpicBetin vähintään 0 % value.
Poista Vain EpicBet -valinta vertaillaksesi parasta yhtiötä. Hinnat vanhenevat kolmessa tunnissa.
Liitä NHL-hintoja valitsemalla peli ja markkina sekä kopioimalla yksi pelaaja riviä kohti.
Esikatselu vaatii pelaajan koko nimen, yli-rajan tai vastaavan N+ -rajan ja desimaalikertoimen.
Tarkista myös jatkoaika ja voittolaukausten rajaus. Liigan sarjatunnusta 2419 ei käytetä NHL:lle.
EpicBetin maalit, syötöt ja pisteet ovat vertailussa: käyttäjä vahvisti jatkoaikasäännön 24.12.2026. Coolbetin samat
vedot ovat vertailussa käyttäjän päätöksellä 26.12.2026, vaikka yhtiön jatkoaikasääntöä ei ole luettu. Laukausten ja
ylivoimapisteiden sääntö vahvistetaan valintaruuduilla, kun se on luettu yhtiön säännöistä.

Kerroinhistoria säilyttää tämän selaimen havaitsemat yhtiöhinnat paikallisesti.
NHL:n palvelinhistoria täydentää Kambin ja Veikkauksen havaintoja.
Avaushinnan CLV vertaa ensimmäistä havaintoa viimeiseen saman markkinan havaintoon ennen alkua.
Se ei ole käyttäjän toteutuneen vedon CLV. Jos loppuhinta on yli kolme tuntia vanha, arvo jää tyhjäksi.
Markkinaraportin nimivirheet lasketaan pelaajittain. Muut luvut ovat markkinoiden lukumääriä.
Avoin NHL-sivu tarkistaa julkaistun tiedoston kymmenen minuutin välein.

### Sivujen rakenne

Sivulla on viisi sivua: Ottelut, Pelaajat, Yhdistelmät, Varmat ja Tulokset. Jokainen on jaettu osiin, ja kerralla
näkyy yksi osa. Osan nappi on `index.html`:ssä `data-osio="nimi"` ja sisältö `data-osiossa="nimi"`. `ulkoasu.js`
vaihtaa osaa. Vedon kortti näyttää renkaassa osuman, ja painallus kertoo laskun ja perustelut. Pelaajat-sivun
vedoissa "Osuvat usein" tarkoittaa vähintään 40 %:n osumaa ja "Epävarmat" sitä, että Unibetin vertailuhinta puuttuu.

### Varmat-välilehti

`varmat.js` hakee selaimessa Kambin (Paf, Unibet, LeoVegas), Veikkauksen, TonyBetin ja EpicBetin voittajakertoimet lajeista, joissa ottelu ratkeaa aina (`LAJIT`), ja
etsii parit, joissa 1/kerroin A + 1/kerroin B on alle 1. GitHub Actions ei tarvitse eikä tallenna mitään.

- Ottelut yhdistetään nimen ja alkuajan perusteella. `aikaero` on lajikohtainen: pöytätenniksessä 20 minuuttia, koska
  samat pelaajat kohtaavat useita kertoja päivässä, dartsissa 20 tuntia, koska yhtiöiden alkuajat erosivat 10 tuntia.
- Lajit, joissa tasapeli on harvinainen mutta mahdollinen (NFL, vapaaottelu, nyrkkeily, Japanin ja Korean baseball), näkyvät vain valinnalla.
- Yli 10 %:n ero (`EPAILY_RAJA`) näytetään erikseen, koska se on lähes aina virhe tai vanha hinta.
- Kohteet, joiden varma voitto jää alle rajan "Voitto vähintään" (oletus 5 €), ovat omassa osiossaan. Se kertoo, kuinka suuri
  kokonaispanos rajaan tarvittaisiin.
- "Molemmat kertoimet vähintään" (oletus 1,80) koskee kohteen pienempää kerrointa. Kohteet, jotka jäävät rajan alle, ovat omassa osiossaan.
- Kambi ja TonyBet estävät tiheät haut (429). Unibet ja LeoVegas haetaan vain lajeista, joissa hinta voi erota Pafista
  (`KAMBI_EROT`). TonyBet haetaan enintään 2 minuutin välein, ja haku lopetetaan ensimmäiseen virheeseen. Älä poista näitä rajoja.
- EpicBet: sivu hakee suoraan Liigan listan, NHL:n listan ja kirjanmerkillä opitut listat.
  Jos muotoa ei tunnisteta, sivulla on nappi "Kopioi näyte". Tulkinta on funktiossa `poimiVoittajat`, jota myös kirjanmerkki käyttää.
- Coolbet: kirjanmerkki `varmat_kirjanmerkki.js` lukee käyttäjän avaaman ottelulistan. Liitos kelpaa 30 minuuttia.
- The Odds API: 14 yhtiötä lisää, 1 krediitti sarjaa kohti. Haku lähtee vain napista käyttäjän omalla avaimella, joka on vain
  selaimen muistissa. Kiintiö on sama kuin ottelukertoimilla, jos avain on sama.
- Yhtiöiden säännöt luovutuksesta ja perutusta ottelusta voivat erota. Sivu muistuttaa siitä yksilölajeissa.

### Yhdistelmä pelaajat -välilehti

`yhdistelmat.js` kokoaa tupla- ja triplavetoja Liigan ja NHL:n pelaajavedoista. Laskennan perusteet: `analyysi/README.md`, "Yhdistelmävedot".

- Todennäköisyydet ja hinnat tulevat `pelaajat.js`:n funktioista. Koodi ladataan kaksi kertaa omiin muuttujiinsa (`luoMoottori`),
  koska se käsittelee yhtä sarjaa kerrallaan. Jos muutat `VIENTI`-listassa olevan funktion nimeä, muuta myös lista.
- Oletus "EpicBet ensin": muut yhtiöt näkyvät ehdotuksissa vain, jos EpicBetiltä ei ole yhtään hintaa.
- Alle 20 %:n osuma on mukana vain, jos value on yli 40 % ja vedoille on markkinan arvio (`kelpaa`). Pelkän mallin
  varassa poikkeus päästi läpi 2–5 %:n osumia, joiden value oli yli 150 %.
- Kertoimet voi hakea kolmen minuutin välein (`PAIVITA_MIN`). Älä pienennä rajaa: yhtiöt estävät tiheät haut.
- Tallennetut laput ovat tiedostossa `yhdistelmavedot.json`, jonka vain sivu kirjoittaa. NHL-työnkulku ajaa `yhdistelmatiedot.py`:n, joka
  ratkaisee ne (`yhdistelmavedot_tulokset.json`) ja päivittää maalivahtien tilastot (`yhdistelmatiedot.json`). Muut työnkulut eivät
  saa kirjoittaa näitä, jotta commitit eivät törmää.
- Yhdestä pelistä vain yksi pelaaja, ja sama pelaaja vain kerran (`sopivat`). Ehdotus vaatii, että lappu on parempi kuin sen paras veto
  yksin (`vertaaYksin`). Mukaan lasketaan vedot, joiden value on vähintään −5 % (`LAHES_VALUE`).
- Jos pelaaja ei pelannut, vedon kerroin on 1,00.
- Vahvistamatta: EpicBetin, Unibetin ja Veikkauksen säännöt pelaajavetojen yhdistämisestä.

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

Liigan itse syötetyt kertoimet tulevat tarkistukseen kerroinkuvasta: syötä kerroin sivulla ja paina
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

### Tekoälyn arviot sivulla (`ai_arviot.py`)

Claude tutkii syvähaulla jokaisen Liigan ja NHL:n pelin, joka alkaa 24 tunnin sisällä, joukkue kerrallaan: poissaolot, ketjut,
ylivoima ja maalivahdit. Jokainen pelaaja, jolla on yli 25 %:n osuma jossakin vedossa, saa oman selityksen (`TUTKI_TN`,
ai_kohteet.cjs). Lisäksi tulevat pelin yleiset uutiset ja arvio pelin parhaista vedoista (tukee, varoittaa tai ei uutta). Tieto
näkyy pelaajan kaikissa vedoissa, myös niissä, joiden kerroin tulee vain käyttäjän selaimeen (EpicBet, Coolbet), sekä
Pelaajat-sivun osassa "Pelien uutiset". Avoimet joukkuevedot tutkitaan erikseen. Tulokset-sivulla on arvio malleista niiden omien
tulosten perusteella.

Yhdistelmät-sivulla jokaisella lapulla on kohdat "Miksi nämä pelaajat" (tekoälyn selitykset) ja "Miksi yhdessä". Jälkimmäisen
sivu laskee lapun omista luvuista, koska EpicBetin ja Coolbetin hinnat näkyvät vain käyttäjän selaimessa.

**Ajastus** (`.github/workflows/ai_arviot.yml`): haku käynnistyy NHL-päivityksen perässä noin klo 14.30 ja 21.30. `ai_vuoro.py`
päästää läpi yhden ajon kummassakin ikkunassa (14.10–18.00 ja 21.10–24.00), joten myöhästynyt tai epäonnistunut ajo korvautuu seuraavalla.
Ajo vaatii kerran lisättävän salaisuuden:
1. Aja omalla koneella PowerShellissä `& (Get-ChildItem "$HOME\.vscode\extensions\anthropic.claude-code-*" -Recurse -Filter claude.exe | Select-Object -Last 1).FullName setup-token`
   ja kirjaudu selaimessa. Komento tulostaa pitkän tunnuksen.
2. Lisää se GitHubiin: Settings, Secrets and variables, Actions, New repository secret, nimi `CLAUDE_CODE_OAUTH_TOKEN`.
   Älä tallenna tunnusta mihinkään tiedostoon äläkä lähetä sitä kenellekään.
3. Kokeile: Actions, Tekoälyn uutishaku, Run workflow.

- Ajo omalla koneella: `python ai_arviot.py` (kaikki pelit) tai `python ai_arviot.py 8` (8 seuraavaa peliä), sitten `ai_arviot.json` ja `ai_arviot_historia.json` mainiin.
- Arvio on sanallinen. Se ei muuta osumaa, kerrointa eikä valueta, eikä vastauksessa ole kenttää niille.
- Alle 5 tuntia vanhaa peliä ei tutkita uudelleen, ellei kokoonpano ole julkaistu sen jälkeen.
- Uutinen pelaajasta hyväksytään vain, jos hän on pelin nimilistalla ja hänen sukunimensä on lähteiden tekstissä. Jos uutinen
  hylätään, selityskin hylätään, ja uusi kirjoitetaan pelkistä tilastoista. Ilman uutista selitys ei saa väittää poissaoloa.
- Linkki näytetään vain, jos Claude sai sen hakutuloksista tai luki sivun. Lause poistetaan, jos siinä on luku, jota ei ole
  aineistossa eikä lähteissä. Muuten väitteitä ei tarkisteta ohjelmallisesti, joten lue lähde ennen vetoa.
- Claudella on vain verkkohaku ja sivun luku. Se ei näe tiedostoja eikä avaimia.
- Ajo käyttää omaa Claude-tilausta. Se pysähtyy, kun viiden tunnin tai viikon kiintiöstä on käytetty 75 %.
- `ai_arviot_historia.json` säilyttää jokaisen vedon ensimmäisen arvion. Kun vetoja on ratkennut tarpeeksi, siitä näkee,
  onko varoituksista hyötyä. Vielä tätä ei tiedetä.

ChatGPT ei ole mukana.

## 6. Mallien seuranta (`mallien_seuranta.py`)

Käynnistyy itsestään tulosten tarkistuksen lopuksi (`tarkista_tulokset.py`) ja tulostaa ajon lokiin malliversioittain:
osuvuuden (Brier, log loss), yli- tai aliarvion, vihjeiden ROI:n ja CLV:n sekä ehdotuksen markkinan painosta.
Lisäksi ajo vertaa käytössä olevaa versiota rinnalla kirjattuun: Liigassa 7 ja haastaja 8, NHL:ssä 3 ja vanha 1.
Rivi "hinnoitellut" kertoo tuloksen vedoissa, joille on kerroin. Vaihda versiota vain, jos uudempi on parempi myös niissä.
Käsin: `python mallien_seuranta.py`. Samat luvut tallentuvat tiedostoon `mallien_seuranta.json`, jota työnkulku ei vielä
vie GitHubiin.

Ehdotus ei muuta mitään. Se annetaan vasta, kun vanhimmista peleistä valittu vaihtoehto on nykyistä parempi myös
vähintään 60 uudemmassa pelissä ja eron 95 %:n väli on kokonaan paremman puolella. Jokaisessa kirjatussa ennusteessa on
sinetti: jos ennustetta, kerrointa tai vihjettä muutetaan jälkikäteen, peli jätetään pois ja siitä varoitetaan.
