// Pelaajavedot-välilehti: pelaajien maali-, syöttö- ja pistetodennäköisyydet,
// omat kertoimet, vetojen tallennus GitHubiin, saldo ja mallin kalibraatio.
// Kaikki nimet ovat eri kuin sovellus.js:ssä, koska molemmat tiedostot jakavat saman sivun.

// ---------- Asetukset ----------

// Tiedostot luetaan GitHubista samalla tavalla kuin sovellus.js:ssä
const PELAAJA_RAAKA_OSOITE = "https://raw.githubusercontent.com/Jermosva/vetovihje/main/";

// Vetojen tallennus GitHub Contents API:lla. Token lähetetään VAIN tähän osoitteeseen.
const PELAAJA_API_OSOITE = "https://api.github.com/repos/Jermosva/vetovihje/contents/pelaajavedot.json";

// Illan kokoonpanot haetaan suoraan liiga.fi:stä (rajapinta sallii haut selaimesta)
const LIIGA_PELI_OSOITE = "https://liiga.fi/api/v2/games/";

// Pelaajavetojen kertoimet: Unibet, Paf ja LeoVegas käyttävät samaa Kambi-järjestelmää,
// jonka julkinen kerroinsyöte sallii haut selaimesta. Kertoimet ovat kaikilla samat.
const KAMBI_OSOITE = "https://eu-offering-api.kambicdn.com/offering/v2018/ub/";
const KAMBI_YHTIOT = "Unibet / Paf / LeoVegas";
const KAMBI_YHTIO = "Unibet";      // tallennuslomakkeen oletus, kun kerroin tulee Kambista
// Vihjeet kahdessa listassa valinnan helpottamiseksi:
//  Varmat value: mallin todennäköisyys vähintään VARMA_RAJA (vetotyypeittäin), value ≥ VARMA_MIN_VALUE
//  Isot value: todennäköisyys alle rajan, value ≥ ISO_MIN_VALUE (pitkissä kertoimissa mallin
//  pienikin virhe näkyy isona valuena, joten vaaditaan enemmän)
const VARMA_RAJA = { maalit_1: 0.25, syotot_1: 0.30, pisteet_1: 0.35, pisteet_2: 0.20 };
const VARMA_MIN_VALUE = 0.08;     // ≥40 %:n arviot ovat yhä hieman yläkanttiin: ei alle 8 %
const ISO_MIN_VALUE = 0.15;
// Isot value -listaan vain, jos todennäköisyys on vähintään tämä (kerroin enintään noin 12,5).
// Hyvin pienissä todennäköisyyksissä mallin pienikin virhe on suhteessa valtava.
const ISO_MIN_TN = 0.08;
const VIHJEITA_LISTASSA = 5;      // kummastakin listasta näkyvissä, loput "Näytä kaikki" -napin takana
// Vain walk-forward-testissä mitatut vetotyypit (2+ maalia ja 3+ pistettä ei testattu)
const VIHJE_TYYPIT = ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2"];
// Malli yli 10 %-yksikköä yhtiön arviota korkeammalla = todennäköinen mallin virhe
// (esim. ketju vaihtunut, loukkaantuminen), merkitään varoituksella
const VIHJE_RISTIRIITA = 0.10;
// Markkinaan sidottu todennäköisyys: Kambin reilun tn:n osuus logit-asteikolla. Arvo tulee
// pelaajaennusteet.json:sta (pelaajamalli.py), tämä on vain varalla vanhalle tiedostolle.
const MARKKINA_PAINO_OLETUS = 0.9;
// Value korostetaan vihreällä, kun se on vähintään tämä
const VALUE_KOROSTUS = 0.05;
const KALIBRAATIO_MIN_N = 50;     // tätä pienemmät kalibraatiorivit näytetään himmeinä
// "Tarkista nämä" -lista: value enintään 15 %-yks. alle vihjeen vaatiman (muilla yhtiöillä voi
// olla tarpeeksi parempi kerroin) tai pelaaja on nousija
const TARKISTA_VALI = 0.15;
const TARKISTA_MAARA = 10;
// liiga.fi:n nimi -> Kambin nimen osa (muut nimet täsmäävät sellaisenaan, esim. "Sport" ~ "Vaasan Sport")
const KAMBI_JOUKKUEET = { "K-Espoo": "Espoo" };
// NHL-joukkueen nimen on täsmättävä kokonaan. Yhtiöt lyhentävät kaupungin (EpicBet "FLA Panthers", "NY Islanders"), joten
// 2-3 kirjaimen lyhenne vaihdetaan kaupungin nimeen lisänimen perusteella. Jokainen lisänimi on NHL:ssä vain yhdellä joukkueella.
const NHL_KAUPUNGIT = { ducks: "anaheim", bruins: "boston", sabres: "buffalo", flames: "calgary", hurricanes: "carolina",
  blackhawks: "chicago", avalanche: "colorado", "blue jackets": "columbus", stars: "dallas", "red wings": "detroit",
  oilers: "edmonton", panthers: "florida", kings: "los angeles", wild: "minnesota", canadiens: "montreal",
  predators: "nashville", devils: "new jersey", islanders: "new york", rangers: "new york", senators: "ottawa",
  flyers: "philadelphia", penguins: "pittsburgh", sharks: "san jose", kraken: "seattle", blues: "st louis",
  lightning: "tampa bay", "maple leafs": "toronto", mammoth: "utah", canucks: "vancouver", "golden knights": "vegas",
  capitals: "washington", jets: "winnipeg" };
// Joukkueet, joiden nimiä ei ole muissa sarjoissa: tunnistaa NHL-ottelulistan (sama lista kirjanmerkissä)
const NHL_TUNNUSNIMET = /maple leafs|canadiens|oilers|golden knights|red wings|blackhawks|avalanche|kraken|sabres|flyers|capitals|predators|hurricanes|blue jackets|flames|sharks/;
// Yhtiö voi ilmoittaa ottelun alun eri aikaan (Veikkaus 23.12.2026: 5 min myöhemmin kuin NHL). Samat joukkueet
// eivät pelaa kahta ottelua näin lyhyen ajan sisällä. Sama raja kuin nhl_hinnat.py:ssä.
const ALKU_ERO_MS = 3 * 3600 * 1000;

// Muiden yhtiöiden pelaajavedot Kambin rinnalle. Joukkueet yhdistetään samalla aliaksella
// (esim. EpicBetin "Vaasan Sport" ja Veikkauksen "Sport" sisältävät liiga.fi:n nimen "Sport").
const MUUT_YHTIOT = ["Veikkaus", "EpicBet", "Coolbet"];
// Sisältääkö yhtiön pelaajaveto jatkoajan, kuten malli ja Kambi? true = vahvistettu, false = ei, null = ei tiedossa.
// Muut kuin true eivät ole mukana EV-vertailussa, koska pelkän varsinaisen peliajan veto osuu harvemmin. Veikkaus kertoo
// jatkoajan markkinan nimessä. EpicBetin maalit, syötöt ja pisteet: käyttäjä vahvisti säännön 24.12.2026. Coolbet on mukana
// käyttäjän päätöksellä 26.12.2026: sen sääntöä ei ole luettu. Jos jatkoaika ei kuulu vetoon, value on liian suuri. Laukauksilla
// ja ylivoimapisteillä (vain NHL) on oma sääntönsä (_laukaukset). Avoimet säännöt käyttäjä vahvistaa EpicBet value -osiossa, kun on lukenut ne yhtiön
// sivulta. Valinta säilyy tässä selaimessa. Sama taulukko on pelaajakertoimet.py:ssä.
const JATKOAIKA_MUKAAN = { Veikkaus: true, EpicBet: true, Coolbet: true, EpicBet_laukaukset: null, Coolbet_laukaukset: null };
const JATKOAIKA_AVAIN = "jatkoaika_vahvistettu_v1";
const PELAAJAVETO_TYYPIT = ["maalit_1", "maalit_2", "syotot_1", "syotot_2", "pisteet_1", "pisteet_2"];
const VEIKKAUS_OSOITE = "https://vedot-icasino.veikkaus.fi/api/openbet/content/";
// Sarjat: tiedostot, Kambin polku ja Veikkauksen drilldownTagIds. NHL:n ennusteet laskee
// nhl_pelaajamalli.py. epicbet = EpicBetin leagueCategoryId (NHL:n numeron käyttäjä haki kirjanmerkillä 26.12.2026).
// Jos EpicBet vaihtaa NHL:n numeron, kirjanmerkki lukee uuden, ja se säilyy tässä selaimessa (EPICBET_AVAIN).
const SARJAT = {
  Liiga: { ennusteet: "pelaajaennusteet.json", varjo: "pelaajavarjo.json",
           kambi: "ice_hockey/finland/liiga/all", veikkaus: 550, epicbet: 2419 },
  NHL: { ennusteet: "nhl_pelaajaennusteet.json", varjo: "nhl_pelaajavarjo.json",
         kambi: "ice_hockey/nhl/all/all", veikkaus: 944, epicbet: 193 },
};
const EPICBET_OSOITE = "https://epicbet.com/s/core-proxy/public/";
const EPICBET_AVAIN = "epicbet_sarja_";      // + sarja: kirjanmerkillä haettu leagueCategoryId
const EPICBET_RAJA = 11;              // otteluita haussa, rajapinta hyväksyy vain tämän
const EPICBET_KYSY_H = 36;            // näin pian alkavan ottelun pelaajavedot kysytään aina
const EPICBET_ERA = 50;               // kertoimet enintään näin monelle markkinalle kerrallaan
const COOLBET_MAX_IKA_H = 3;          // liitetyt Coolbet-kertoimet kelpaavat enintään 3 tuntia
const COOLBET_AVAIN = "pelaajavedot_coolbet";
const KUVAT_AVAIN = "pelaajavedot_kuvat";       // kerroinkuvat selaimen muistissa ilman tokenia
// Sivun kerroinkuvat omaan tiedostoonsa: GitHub Actions kirjoittaa pelaajakertoimet.json:iin,
// eikä kahden kirjoittajan commitit saa törmätä samassa tiedostossa
const KUVAT_API_OSOITE = "https://api.github.com/repos/Jermosva/vetovihje/contents/pelaajakertoimet_selain.json";
const KUVA_VALI_MIN = 30;
const KERROIN_IKA_H = 3;              // kohdeanalyysi.py ei käytä vanhempaa kerrointa (pelaajamalli.py, testi vertaa)
const OMA_KERROIN = "oma";            // kerroinkuvan "yhtiö" itse syötetyille kertoimille
const KUVA_SAILYTYS_PV = 60;
// Ennakko value pelaajat: ottelut, joiden kokoonpanoa ei ole vielä julkaistu. pelaajamalli.py
// (VERSIO 7 alkaen) laskee niille ennusteet olettaen joukkueen edellisen pelin kokoonpanon.
const ENNAKKO_VAROITUS = "Kokoonpano oletettu edellisestä pelistä. Noin 1/12 pelaajista ei pelaa seuraavaa peliä. " +
  "Tarkista yhtiön sääntö: mitätöidäänkö veto, jos pelaaja ei pelaa.";
const NHL_VAROITUS = "Ennakkokokoonpano perustuu edelliseen peliin. Malli ei tiedä loukkaantumisia, ketjumuutoksia eikä " +
  "aloittavaa maalivahtia: tarkista ne ennen vetoa. NHL-vetojen tuotosta ei ole vielä näyttöä.";

// Vetotyypit valintalistaan: avain -> näytettävä nimi
const VETOTYYPIT = {
  "maalit_1": "Maali 1+",
  "maalit_2": "Maali 2+",
  "syotot_1": "Syöttö 1+",
  "syotot_2": "Syöttö 2+",
  "pisteet_1": "Piste 1+",
  "pisteet_2": "Piste 2+",
  "pisteet_3": "Piste 3+",
  "maalit_3": "Maali 3+",
  "syotot_3": "Syöttö 3+",
  "laukaukset_1": "Laukaus 1+",
  "laukaukset_2": "Laukaus 2+",
  "laukaukset_3": "Laukaus 3+",
  "laukaukset_4": "Laukaus 4+",
  "laukaukset_5": "Laukaus 5+",
  "laukaukset_6": "Laukaus 6+",
  "laukaukset_7": "Laukaus 7+",
  "yvpisteet_1": "Ylivoimapiste 1+",
  "yvpisteet_2": "Ylivoimapiste 2+",
};
const VAIN_NHL_TYYPIT = ["maalit_3", "syotot_3", "laukaukset_1", "laukaukset_2", "laukaukset_3", "laukaukset_4",
                         "laukaukset_5", "laukaukset_6", "laukaukset_7", "yvpisteet_1", "yvpisteet_2"];
// Malli antaa vähän laukoville pelaajille noin 2 %-yksikköä liian suuren todennäköisyyden (analyysi/README.md):
// hinta näkyy vertailussa, mutta vedosta ei tehdä vihjettä
const EI_VIHJEITA = ["laukaukset_1"];
const OLETUS_VETOTYYPPI = "pisteet_1";

// Tyypin nimi saldotaulukossa
const TYYPPIEN_NIMET = { "maalit": "Maali", "syotot": "Syöttö", "pisteet": "Piste", "laukaukset": "Laukaus",
                         "yvpisteet": "Ylivoimapiste" };
// Varjon ennusterivin sarakkeet id:n jälkeen, kun pelillä ei ole omaa "sarakkeet"-kenttää (sama kuin pelaajatulokset.py)
const PERUS_SARAKKEET = ["maalit_1", "syotot_1", "pisteet_1", "pisteet_2"];
const NHL_KALIBRAATIO = ["laukaukset_2", "laukaukset_3", "laukaukset_4", "yvpisteet_1"];

const YHTIOT = ["Veikkaus", "Paf", "Unibet", "LeoVegas", "Expekt", "ComeOn",
                "Betsson", "NordicBet", "Betsafe", "EpicBet", "Coolbet", "Muu"];
const OLETUS_PANOS = 10;

// Vedon tila -> merkki (samat kuin päävälilehdellä)
const VETOMERKIT = {
  "osui": "✅",
  "ei osunut": "❌",
  "mitätöity": "↩️",
  "avoin": "⏳",
};

// localStorage-avaimet (tallentuvat vain tähän selaimeen)
const TOKEN_AVAIN = "pelaajavedot_token";
const YHTIO_AVAIN = "pelaajavedot_yhtio";
const KERROIN_AVAIN = "pelaajavedot_kertoimet";
const KERROINAIKA_AVAIN = "pelaajavedot_kerroinajat";

// ---------- Tila ----------

const pelaajaData = {
  ennusteet: null,      // pelaajaennusteet.json
  vedot: [],            // pelaajavedot.json
  tulokset: {},         // pelaajavedot_tulokset.json
  varjo: null,          // pelaajavarjo.json
  analyysit: null,      // pelaaja_analyysit.json: uutiset ja tekoälyarviot
  vedotLadattu: false,  // false = vetolistan lataus epäonnistui
  kokoonpanotHaettu: null,  // milloin illan kokoonpanot haettiin liiga.fi:stä
  kambi: {},            // ottelun avain -> pelaajan nimi -> vetotyyppi -> {kerroin, markkina}
  kambiTila: "haetaan", // "haetaan" | "ok" | "virhe" | "pois" (NHL-kertoimia ei ole otettu käyttöön)
  kambiHaettu: null,
  // Muut yhtiöt: kertoimet = ottelun avain -> pelaajan nimi -> vetotyyppi -> {kerroin, markkina}
  muut: tyhjatMuut("Liiga"),
};

// ohitetut = yhtiön pelaajamarkkinat, joita sivu ei tunnista. huomautus = muu tieto käyttäjälle,
// syy = miksi hintoja ei tullut, nayte = yhtiön vastaus vianetsintään
function tyhjatMuut(sarja) {
  const yhtio = tila => ({ tila: tila, kertoimet: {}, haettu: null, virhe: null, ohitetut: [], huomautus: "",
    syy: "", nayte: null });
  return {
    Veikkaus: yhtio("haetaan"),
    EpicBet: yhtio("haetaan"),
    Coolbet: yhtio("ei liitetty"),
  };
}

// EpicBetin numero sarjalle: kirjanmerkillä haettu tai tiedossa etukäteen
function epicbetSarja(sarja) {
  return Number(lueMuisti(EPICBET_AVAIN + sarja)) || SARJAT[sarja].epicbet;
}

const pelaajaValinnat = {
  sarja: "Liiga",         // "Liiga" | "NHL"
  ottelu: "kaikki",
  vetotyyppi: OLETUS_VETOTYYPPI,
  vainNousijat: false,
  jarjestys: "tn",        // "tn" = todennäköisin, "kambi" = suurin ero Kambin kertoimeen, "value" = paras value
  parasYhtio: "kaikki",   // "kaikki" tai "epic_cool" = vain ne, joissa EpicBet tai Coolbet on paras
  kaikki: { varma: false, iso: false, epavarma: false },   // false = vihjelistoissa vain parhaat
  auki: new Set(),        // avatut ottelukortit (ottelun avain)
  // Ennakko-osion omat valinnat: oletuksena paras value ensin
  // haku = pelaajan tai joukkueen nimen osa, minValue = pienin value prosentteina ("" = kaikki),
  // minTn = pienin todennäköisyys, kerroin = "alin-ylin" (ylin ei mukana), varoitukset = "ei" -> vain luotettavat
  ennakko: { vetotyyppi: OLETUS_VETOTYYPPI, jarjestys: "value", haku: "", minValue: "",
             minTn: "", kerroin: "", varoitukset: "" },
};

function onNhl() {
  return pelaajaValinnat.sarja === "NHL";
}

// Vetotyypit, joille valitun sarjan malli laskee todennäköisyyden
function sarjanVetotyypit() {
  return Object.keys(VETOTYYPIT).filter(avain => onNhl() || !VAIN_NHL_TYYPIT.includes(avain));
}

// Vetotyypit, jotka hyväksytään muiden yhtiöiden hinnoista
function pelaajavetoTyypit() {
  return onNhl() ? sarjanVetotyypit() : PELAAJAVETO_TYYPIT;
}

// Syötetyt kertoimet muistissa: "pvm|pelaaja_id|vetotyyppi" -> "2,15"
let kertoimet = {};
let kerroinajat = {};             // sama avain -> milloin kerroin syötettiin (ISO-aika)
let pelaajadataLadattu = false;

// ---------- Pienet apufunktiot ----------

// Suojaa tekstin ennen innerHTML:ää, ettei esim. nimi "<b>" muutu HTML:ksi
function suojaa(teksti) {
  const korvaukset = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return String(teksti === undefined || teksti === null ? "" : teksti)
    .replace(/[&<>"']/g, merkki => korvaukset[merkki]);
}

// Luku suomalaisittain: 2.045 -> "2,05" (desimaalit = montako desimaalia)
function desimaali(luku, desimaalit) {
  return luku.toFixed(desimaalit).replace(".", ",");
}

// 11.6 -> "+11,60 €"
function euroina(luku) {
  const etumerkki = luku > 0 ? "+" : "";
  return etumerkki + desimaali(luku, 2) + " €";
}

// 5.43 -> "+5,4 %"
function prosenttina(luku) {
  const etumerkki = luku > 0 ? "+" : "";
  return etumerkki + desimaali(luku, 1) + " %";
}

// Todennäköisyys prosentteina: 0.49 -> "49 %", alle 1 % -> "<1 %"
function tnTekstina(tn) {
  if (typeof tn !== "number") return "–";
  if (tn > 0 && tn < 0.005) return "<1 %";
  return Math.round(tn * 100) + " %";
}

// Rajakerroin = pienin kerroin, jolla veto kannattaa: 1 / tn
function rajakerroin(tn) {
  return tn > 0 ? 1 / tn : null;
}

function rajakerroinTekstina(tn) {
  const raja = rajakerroin(tn);
  return raja === null ? "–" : desimaali(raja, 2);
}

// Kerroin tekstistä: hyväksyy pilkun tai pisteen. Virheellinen -> null.
function lueKerroin(teksti) {
  if (onNhl() && !/^\d+(?:[.,]\d+)?$/.test(String(teksti).trim())) return null;
  const luku = parseFloat(String(teksti).trim().replace(",", "."));
  return Number.isFinite(luku) && luku > 1 ? luku : null;
}

// Value prosentteina yhdellä desimaalilla: (tn × kerroin − 1) × 100
// Pieni lisä korjaa liukulukuvirheen: 0.49 × 2.15 − 1 = 0.05349999... -> 5,4 eikä 5,3
function laskeValue(tn, kerroin) {
  const promillet = (tn * kerroin - 1) * 1000;
  return Math.sign(promillet) * Math.round(Math.abs(promillet) + 1e-6) / 10;
}

// "2026-11-18" -> "18.11.2026"
function pvmSuomeksi(pvm) {
  if (!pvm) {
    return "–";                       // ei tulevia pelejä (esim. kauden tauko)
  }
  const [vuosi, kk, pv] = pvm.split("-");
  return Number(pv) + "." + Number(kk) + "." + vuosi;
}

// ISO-aika -> kellonaika Suomen aikaa, esim. "18.30"
function kelloSuomeksi(aika) {
  return new Date(aika).toLocaleTimeString("fi-FI",
    { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Helsinki" });
}

// ISO-aika -> "18.11.2026" Suomen aikaa
function paivaSuomeksi(aika) {
  return new Date(aika).toLocaleDateString("fi-FI",
    { day: "numeric", month: "numeric", year: "numeric", timeZone: "Europe/Helsinki" });
}

// UTF-8-teksti base64:ksi (GitHub API haluaa sisällön base64-muodossa).
// Muunnetaan paloissa, ettei pitkä teksti kaada selainta liian monella argumentilla.
function tekstiBase64(teksti) {
  const tavut = new TextEncoder().encode(teksti);
  const PALA = 0x8000;
  let binaari = "";
  for (let i = 0; i < tavut.length; i += PALA) {
    binaari += String.fromCharCode.apply(null, tavut.subarray(i, i + PALA));
  }
  return btoa(binaari);
}

// base64 -> UTF-8-teksti (ä ja ö säilyvät oikein)
function base64Tekstiksi(base64) {
  const binaari = atob(base64.replace(/\s/g, ""));   // GitHub lisää rivinvaihtoja
  const tavut = new Uint8Array(binaari.length);
  for (let i = 0; i < binaari.length; i++) {
    tavut[i] = binaari.charCodeAt(i);
  }
  return new TextDecoder().decode(tavut);
}

// Neljä satunnaista merkkiä 0-9a-z vedon tunnisteeseen
function satunnainenTunniste() {
  let tulos = "";
  for (let i = 0; i < 4; i++) {
    tulos += Math.floor(Math.random() * 36).toString(36);
  }
  return tulos;
}

// "pisteet_1" -> { tyyppi: "pisteet", raja: 1 }
function puraVetotyyppi(avain) {
  const [tyyppi, raja] = avain.split("_");
  return { tyyppi: tyyppi, raja: Number(raja) };
}

// Ennakko-ottelu: kokoonpanoa ei ole vielä julkaistu, ennusteet oletetulla kokoonpanolla
function onEnnakko(ottelu) {
  return Boolean(ottelu) && !ottelu.kokoonpano && ottelu.ennakko === true && (ottelu.pelaajat || []).length > 0;
}

// Alkaneen ottelun kertoimet ovat live-kertoimia, mutta todennäköisyys on laskettu ennen peliä:
// niitä ei saa verrata keskenään
function onAlkanut(ottelu) {
  return Boolean(ottelu.alkaa) && new Date(ottelu.alkaa) <= new Date();
}

// Ottelun pelipäivä Suomen aikaa "2026-12-08" (ennakko-ottelu voi olla eri päivänä kuin pvm)
function ottelunPvm(ottelu, ennusteet) {
  return ottelu.alkaa
    ? new Date(ottelu.alkaa).toLocaleDateString("sv-SE", { timeZone: "Europe/Helsinki" })
    : ennusteet.pvm;
}

// Veto on kirjattu ottelun alettua: mukana saldossa, mutta ei ennusteiden seurannassa.
// Vanhoilta vedoilta jalkikirjaus-kenttä puuttuu.
function onJalkikirjaus(veto) {
  return typeof veto.jalkikirjaus === "boolean" ? veto.jalkikirjaus
    : typeof veto.tunnit_alkuun === "number" && veto.tunnit_alkuun <= 0;
}

// Rakentaa tallennettavan vedon tiedostosopimuksen mukaan
function rakennaVeto(ennusteet, ottelu, pelaaja, vetotyyppi, kerroin, yhtio, panos) {
  const { tyyppi, raja } = puraVetotyyppi(vetotyyppi);
  const jalkikirjaus = onAlkanut(ottelu);
  // tn = markkinaan sidottu todennäköisyys, jolla value lasketaan (vain malli, jos Kambilla ei reilua tn:ää).
  // Jälkikirjaukseen ei tallenneta todennäköisyyksiä, valueta eikä Kambin (live-)kerrointa.
  const t = jalkikirjaus ? { tn: null, malli: null, kambi: null } : pelaajanTn(ottelu, pelaaja, vetotyyppi);
  const tn = t.tn;
  const pvm = ottelunPvm(ottelu, ennusteet);
  const alkuun = ottelu.alkaa ? (new Date(ottelu.alkaa).getTime() - Date.now()) / 3600000 : null;
  return {
    id: "pv-" + pvm.replace(/-/g, "") + "-" + pelaaja.id + "-" + vetotyyppi + "-" + satunnainenTunniste(),
    sarja: ennusteet.sarja || "Liiga",
    pvm: pvm,
    avain: ottelu.avain,
    alkaa: ottelu.alkaa,
    ottelu: ottelu.koti + " - " + ottelu.vieras,
    pelaaja_id: pelaaja.id,
    pelaaja: pelaaja.nimi,
    joukkue: pelaaja.joukkue,
    tyyppi: tyyppi,
    raja: raja,
    kerroin: kerroin,
    yhtio: yhtio,
    panos: panos,
    tn: tn,
    value: jalkikirjaus ? null : laskeValue(tn, kerroin),
    // Hintavertailua varten: Kambin kerroin ja reilu tn samalta hetkeltä, mallin oma tn
    kambi_kerroin: t.kambi ? t.kambi.kerroin : null,
    kambi_reilu: t.kambi && typeof t.kambi.markkina === "number" ? Math.round(t.kambi.markkina * 10000) / 10000 : null,
    malli_tn: typeof t.malli === "number" ? Math.round(t.malli * 10000) / 10000 : null,
    markkina_tn: typeof tn === "number" ? Math.round(tn * 10000) / 10000 : null,
    kirjattu: new Date().toISOString(),
    // Ennakkoveto = kirjattu ennen kokoonpanon julkaisua (oletettu kokoonpano). Ratkaisussa
    // tallennetaan sulkeutuva kerroin samalta yhtiöltä (pelaajatulokset.py).
    ennakko: !jalkikirjaus && onEnnakko(ottelu),
    jalkikirjaus: jalkikirjaus,
    tunnit_alkuun: alkuun === null ? null : Math.round(alkuun * 10) / 10,
  };
}

// Yhdistää vedot ja tulokset id:n perusteella. Ratkaisematon veto saa tilan "avoin".
function yhdistaTulokset(vedot, tulokset) {
  return vedot.map(veto => {
    const tulos = tulokset[veto.id];
    return tulos ? Object.assign({}, veto, tulos) : Object.assign({}, veto, { tila: "avoin" });
  });
}

// Saldo ryhmittäin: vetotyypit, Yhteensä ja sarjat (vanhat vedot = Liiga).
// Mitätöity veto palautetaan, joten se ei vaikuta osumiin eikä ROI:hin.
function laskePelaajasaldo(yhdistetyt) {
  const ryhmat = {};
  const kambiRyhmat = ["Kerroin ≥ 5 % yli Kambin", "Kerroin alle 5 % yli Kambin", "Ei Kambin kerrointa"];
  for (const nimi of [...Object.values(TYYPPIEN_NIMET), "Yhteensä", ...Object.keys(SARJAT), ...kambiRyhmat]) {
    ryhmat[nimi] = { vedot: 0, osumat: 0, saldo: 0, panokset: 0, avoimet: 0 };
  }
  for (const veto of yhdistetyt) {
    // Hintaero: oliko syötetty kerroin vähintään 5 % Kambin kerrointa korkeampi? Ei jälkikirjauksille.
    const kambiRyhma = onJalkikirjaus(veto) ? null : typeof veto.kambi_kerroin !== "number" ? kambiRyhmat[2]
      : veto.kerroin >= veto.kambi_kerroin * 1.05 ? kambiRyhmat[0] : kambiRyhmat[1];
    for (const nimi of [TYYPPIEN_NIMET[veto.tyyppi], "Yhteensä", veto.sarja || "Liiga", kambiRyhma]) {
      const r = ryhmat[nimi];
      if (!r) continue;
      if (veto.tila === "avoin") {
        r.avoimet += 1;
      } else if (veto.tila === "osui" || veto.tila === "ei osunut") {
        r.vedot += 1;
        r.panokset += veto.panos;
        r.saldo += veto.voitto;
        if (veto.tila === "osui") r.osumat += 1;
      }
    }
  }
  return ryhmat;
}

// Ennakkovedot (kirjattu ennen kokoonpanon julkaisua) ja pelipäivän vedot erikseen:
// määrä, osumat, odotetut osumat (vedon todennäköisyyksien summa), tulos ja ennakkovedoille
// keskimääräinen CLV (vedon kerroin / sulkeutuva kerroin − 1, pelaajatulokset.py).
// Ottelun alettua kirjatut vedot eivät ole mukana.
function laskeEnnakkoErittely(yhdistetyt) {
  const ryhmat = {};
  for (const nimi of ["Ennakkovedot", "Pelipäivän vedot"]) {
    ryhmat[nimi] = { vetoja: 0, vedot: 0, osumat: 0, odotetut: 0, saldo: 0, panokset: 0, clv: 0, clvN: 0 };
  }
  for (const veto of yhdistetyt) {
    if (onJalkikirjaus(veto)) continue;
    const r = ryhmat[veto.ennakko ? "Ennakkovedot" : "Pelipäivän vedot"];
    r.vetoja += 1;
    if (veto.tila === "osui" || veto.tila === "ei osunut") {
      r.vedot += 1;
      r.panokset += veto.panos;
      r.saldo += veto.voitto;
      if (veto.tila === "osui") r.osumat += 1;
      const tn = typeof veto.markkina_tn === "number" ? veto.markkina_tn : veto.tn;
      if (typeof tn === "number") r.odotetut += tn;
    }
    if (veto.sulkeutuva && typeof veto.sulkeutuva.clv === "number") {
      r.clv += veto.sulkeutuva.clv;
      r.clvN += 1;
    }
  }
  return ryhmat;
}

// Mistä tulos tulee? Ratkaistut vedot luokittain: [osio, luokat valmiissa järjestyksessä, veto -> luokka]
const EI_TIEDOSSA = "Ei tiedossa (vanha veto)";
const VETOLUOKAT = [
  ["Sarja ja vetotyyppi", [], v => (v.sarja || "Liiga") + " · " + (TYYPPIEN_NIMET[v.tyyppi] || v.tyyppi) + " " + v.raja + "+"],
  ["Kerroin", ["Alle 2,00", "2,00–2,99", "3,00 tai yli"],
   v => v.kerroin < 2 ? "Alle 2,00" : v.kerroin < 3 ? "2,00–2,99" : "3,00 tai yli"],
  ["Value kirjattaessa", ["Alle 5 %", "5–10 %", "10–20 %", "20 % tai yli", EI_TIEDOSSA],
   v => typeof v.value !== "number" ? EI_TIEDOSSA
     : v.value < 5 ? "Alle 5 %" : v.value < 10 ? "5–10 %" : v.value < 20 ? "10–20 %" : "20 % tai yli"],
  ["Valuen peruste", ["Malli ja markkina", "Vain malli", EI_TIEDOSSA],
   v => v.kambi_reilu === undefined ? EI_TIEDOSSA : v.kambi_reilu === null ? "Vain malli" : "Malli ja markkina"],
  ["Kirjausaika", ["Ennen ottelua", "Ottelun alettua", EI_TIEDOSSA],
   v => onJalkikirjaus(v) ? "Ottelun alettua" : typeof v.tunnit_alkuun !== "number" ? EI_TIEDOSSA : "Ennen ottelua"],
];
const ROI_VIRHE_MIN_N = 20;       // ROI:n virhemarginaali lasketaan vasta näin monesta vedosta
const ROI_VIRHE_MIN_OTTELUT = 10; // ja näin monesta ottelusta

// -> [[osio, [{nimi, n, osumat, odotetut, roi, virhe, clv, clvN}, ...]], ...]
// roi ja virhe prosentteina, virhe = 95 %:n virhemarginaali (null, jos vetoja on liian vähän).
// Ottelun alettua kirjatut vedot näkyvät vain osiossa "Kirjausaika", ilman odotettuja osumia (null).
function laskeLuokat(yhdistetyt) {
  const ratkaistut = yhdistetyt.filter(v => v.tila === "osui" || v.tila === "ei osunut");
  return VETOLUOKAT.map(([osio, jarjestys, luokka]) => {
    const ryhmat = {};
    for (const nimi of jarjestys) ryhmat[nimi] = [];
    const mukana = osio === "Kirjausaika" ? ratkaistut : ratkaistut.filter(v => !onJalkikirjaus(v));
    for (const veto of mukana) (ryhmat[luokka(veto)] = ryhmat[luokka(veto)] || []).push(veto);
    return [osio, Object.keys(ryhmat).filter(nimi => ryhmat[nimi].length > 0).map(nimi => {
      const vedot = ryhmat[nimi];
      const n = vedot.length;
      const summa = arvo => vedot.reduce((s, v) => s + arvo(v), 0);
      // ROI = Σvoitto / Σpanos, joten myös keskivirhe lasketaan panoksilla painotettuna (suhde-estimaattori):
      // jäännös = vedon voitto − ROI × panos. Tasapanoksilla sama kuin tuottojen tavallinen keskivirhe.
      const panokset = summa(v => v.panos);
      const roi = summa(v => v.voitto) / panokset;
      // Saman ottelun vedot osuvat usein yhdessä: jäännökset summataan ensin otteluittain (ryväskeskivirhe).
      const ottelut = {};
      vedot.forEach((v, i) => {
        const avain = v.avain || "veto" + i;
        ottelut[avain] = (ottelut[avain] || 0) + v.voitto - roi * v.panos;
      });
      const m = Object.keys(ottelut).length;
      const keskivirhe = Math.sqrt(m / (m - 1) * Object.values(ottelut).reduce((s, x) => s + x * x, 0)) / panokset;
      const clvt = vedot.filter(v => v.sulkeutuva && typeof v.sulkeutuva.clv === "number").map(v => v.sulkeutuva.clv);
      return {
        nimi: nimi, n: n, osumat: vedot.filter(v => v.tila === "osui").length,
        odotetut: vedot.some(onJalkikirjaus) ? null : summa(v => typeof v.markkina_tn === "number" ? v.markkina_tn : v.tn || 0),
        roi: roi * 100,
        virhe: n >= ROI_VIRHE_MIN_N && m >= ROI_VIRHE_MIN_OTTELUT ? 1.96 * keskivirhe * 100 : null,
        clv: clvt.length > 0 ? clvt.reduce((s, x) => s + x, 0) / clvt.length : null, clvN: clvt.length,
      };
    })];
  });
}

// Toteutuiko veto varjon tulosrivillä [id, maalit, syötöt(, laukaukset, ylivoimapisteet)]. null = määrää ei ole tilastoitu
function toteutuiko([, maalit, syotot, laukaukset, yvpisteet], avain) {
  const [tyyppi, raja] = avain.split("_");
  const maara = { maalit, syotot, pisteet: maalit + syotot, laukaukset, yvpisteet }[tyyppi];
  return typeof maara === "number" ? maara >= Number(raja) : null;
}

function kalibraatioTyypit() {
  return onNhl() ? [...PERUS_SARAKKEET, ...NHL_KALIBRAATIO] : PERUS_SARAKKEET;
}

// Kalibraatio: ennusteet 10 %:n väleihin ja kuinka usein ne toteutuivat.
// Palauttaa { avain: [ {n, malli, osui}, ... 10 väliä ] } ja ratkaistujen pelien määrän.
function laskeKalibraatio(varjo) {
  const avaimet = kalibraatioTyypit();
  const valit = {};
  for (const avain of avaimet) {
    valit[avain] = [];
    for (let i = 0; i < 10; i++) valit[avain].push({ n: 0, malli: 0, osui: 0 });
  }

  let pelit = 0;
  for (const peli of Object.values(varjo || {})) {
    if (!peli || !Array.isArray(peli.tulokset)) continue;   // ratkaisematta
    pelit += 1;

    const tulokset = Object.fromEntries(peli.tulokset.map(rivi => [rivi[0], rivi]));
    const sarakkeet = peli.sarakkeet || PERUS_SARAKKEET;

    for (const rivi of peli.ennusteet || []) {
      if (!(rivi[0] in tulokset)) continue;       // ei kokoonpanossa -> ei lasketa
      for (const [i, avain] of sarakkeet.entries()) {
        const tn = rivi[i + 1];
        const osui = avain in valit ? toteutuiko(tulokset[rivi[0]], avain) : null;
        if (typeof tn !== "number" || osui === null) continue;
        // Pieni lisä estää liukulukuvirheen (0.3*10 = 2.9999...)
        const vali = Math.min(9, Math.max(0, Math.floor(tn * 10 + 1e-9)));
        const v = valit[avain][vali];
        v.n += 1;
        v.malli += tn;
        if (osui) v.osui += 1;
      }
    }
  }
  return { valit: valit, pelit: pelit };
}

// ---------- localStorage (aina try/catch: voi puuttua yksityisessä selaimessa) ----------

function lueMuisti(avain) {
  try {
    return localStorage.getItem(avain);
  } catch (virhe) {
    return null;
  }
}

function kirjoitaMuisti(avain, arvo) {
  try {
    if (arvo === null) localStorage.removeItem(avain);
    else localStorage.setItem(avain, arvo);
  } catch (virhe) {
    // Ei haittaa: tieto vain unohtuu sivun uudelleenlatauksessa
  }
}

function lueToken() {
  return lueMuisti(TOKEN_AVAIN) || "";
}

function lueKertoimetMuistista() {
  try {
    kertoimet = JSON.parse(lueMuisti(KERROIN_AVAIN) || "{}") || {};
    kerroinajat = JSON.parse(lueMuisti(KERROINAIKA_AVAIN) || "{}") || {};
  } catch (virhe) {
    kertoimet = {};
    kerroinajat = {};
  }
}

// Itse syötetty kerroin aikaleimoineen muistiin. Tyhjä teksti poistaa kertoimen.
function asetaOmaKerroin(avain, teksti) {
  if (teksti === "") {
    delete kertoimet[avain];
    delete kerroinajat[avain];
  } else {
    kertoimet[avain] = teksti;
    kerroinajat[avain] = new Date().toISOString();
  }
  kirjoitaMuisti(KERROIN_AVAIN, JSON.stringify(kertoimet));
  kirjoitaMuisti(KERROINAIKA_AVAIN, JSON.stringify(kerroinajat));
}

// Kerroinavaimen alku. NHL:llä oma etuliite: sarjojen pelipäivät ovat eri
function kerroinPohja(ennusteet) {
  return (ennusteet.sarja === "NHL" ? "NHL:" : "") + ennusteet.pvm + "|";
}

// Unohdetaan saman sarjan muiden päivien kertoimet, ettei muisti kasva loputtomasti
function siivoaKertoimet(ennusteet) {
  const pohja = kerroinPohja(ennusteet);
  for (const avain of Object.keys(kertoimet)) {
    const samaSarja = avain.startsWith("NHL:") === pohja.startsWith("NHL:");
    if (samaSarja && !avain.startsWith(pohja)) delete kertoimet[avain];
  }
  for (const avain of Object.keys(kerroinajat)) {
    if (!(avain in kertoimet)) delete kerroinajat[avain];
  }
  kirjoitaMuisti(KERROIN_AVAIN, JSON.stringify(kertoimet));
  kirjoitaMuisti(KERROINAIKA_AVAIN, JSON.stringify(kerroinajat));
}

// Ennakko-ottelun kertoimet omalla avaimellaan: sama pelaaja voi pelata tänään ja huomenna
function kerroinAvain(pelaajaId, vetotyyppi, ottelu) {
  const ennakko = (onNhl() && ottelu) || onEnnakko(ottelu) ? "|" + ottelu.avain : "";
  return kerroinPohja(pelaajaData.ennusteet) + pelaajaId + "|" + vetotyyppi + ennakko;
}

// ---------- Tiedostojen lataus ----------

// Paikallisessa testissä luetaan tiedostot samasta kansiosta kuin sivu
function onPaikallinen() {
  return location.protocol === "file:" ||
    location.hostname === "localhost" || location.hostname === "127.0.0.1";
}

function tiedostonOsoite(nimi) {
  const pohja = onPaikallinen() || nimi.startsWith("nhl_") ? "" : PELAAJA_RAAKA_OSOITE;
  return pohja + nimi + "?t=" + Date.now();
}

// Hakee JSON-tiedoston. Palauttaa { tila: "ok" | "puuttuu" | "virhe", data }.
async function haeTiedosto(nimi) {
  try {
    const vastaus = await fetch(tiedostonOsoite(nimi));
    if (vastaus.status === 404) return { tila: "puuttuu", data: null };
    if (!vastaus.ok) return { tila: "virhe", data: null };
    return { tila: "ok", data: await vastaus.json() };
  } catch (virhe) {
    return { tila: "virhe", data: null };
  }
}

// Ystävällinen viesti, kun tiedostoa ei saatu
function latausviesti(tulos, puuttuuTeksti) {
  if (tulos.tila === "puuttuu") return puuttuuTeksti;
  if (location.protocol === "file:") {
    return "Tiedostoa ei voi lukea suoraan levyltä. Käynnistä kansiossa: python -m http.server ja avaa http://localhost:8000";
  }
  return "Lataus epäonnistui. Yritä hetken päästä uudelleen.";
}

async function lataaPelaajadata() {
  pelaajadataLadattu = true;
  lueKertoimetMuistista();
  const sarja = pelaajaValinnat.sarja;

  // Haetaan kaikki tiedostot yhtä aikaa
  const [ennusteet, vedot, tulokset, varjo, analyysit] = await Promise.all([
    haeTiedosto(SARJAT[sarja].ennusteet),
    haeVedotLuettavaksi(),
    haeTiedosto("pelaajavedot_tulokset.json"),
    haeTiedosto(SARJAT[sarja].varjo),
    haeTiedosto("pelaaja_analyysit.json"),      // puuttuu, jos kohdeanalyysi.py:tä ei ajeta
    lataaAi(),
  ]);
  if (sarja !== pelaajaValinnat.sarja) return;      // sarja vaihdettiin latauksen aikana

  pelaajaData.vedot = Array.isArray(vedot.data) ? vedot.data : [];
  pelaajaData.vedotLadattu = vedot.tila !== "virhe";
  pelaajaData.tulokset = tulokset.data || {};
  pelaajaData.varjo = varjo.data;
  pelaajaData.analyysit = analyysit.data;

  // Jokainen osa piirretään erikseen: yhden osan virhe ei kaada muita
  try {
    if (ennusteet.tila === "ok") {
      pelaajaData.ennusteet = ennusteet.data;
      siivoaKertoimet(ennusteet.data);
      lataaSeuranta();
      naytaPelaajaOtsikko();
      naytaSuodattimet();
      naytaOttelut();
      // Ei odoteta: sivu näkyy heti, ja ennusteet ja kertoimet päivittyvät, kun ne saapuvat
      naytaKirjanmerkki();
      if (onNhl() && lueNhlHinnat(ennusteet.data)) {
        // Unibetin ja Veikkauksen hinnat tulivat ennusteiden mukana
        naytaYhtiot();
        naytaOttelut();
      } else {
        if (!onNhl()) paivitaKokoonpanot();
        paivitaKambi();
      }
      paivitaMuut();
    } else {
      document.getElementById("pelaaja-ottelut").innerHTML = `<div class="viestikortti">${suojaa(
        latausviesti(ennusteet, sarja === "NHL" ? "NHL-ennusteet puuttuvat. Aja projektikansiossa python nhl_esikatselu.py ja avaa sen näyttämä osoite." : sarja + ": pelaajaennusteita ei ole vielä julkaistu. Ne päivittyvät pelipäivinä."))}</div>`;
    }
  } catch (virhe) {
    document.getElementById("pelaaja-ottelut").innerHTML =
      `<div class="viestikortti">Ennusteiden näyttäminen epäonnistui: ${suojaa(virhe.message)}</div>`;
  }

  try {
    naytaPelaajasaldo(tulokset.tila === "virhe");
  } catch (virhe) {
    document.getElementById("pelaaja-saldo").innerHTML =
      `<div class="viestikortti">Saldon näyttäminen epäonnistui: ${suojaa(virhe.message)}</div>`;
  }

  try {
    naytaKalibraatio(varjo);
  } catch (virhe) {
    document.getElementById("pelaaja-kalibraatio").innerHTML =
      `<div class="viestikortti">Kalibraation näyttäminen epäonnistui: ${suojaa(virhe.message)}</div>`;
  }
}

// Sarjan vaihto: tyhjennetään edellisen sarjan näkymä ja kertoimet ja ladataan uusi sarja
function vaihdaSarja(sarja) {
  pelaajaValinnat.sarja = sarja;
  document.getElementById("hintarivit").textContent = "";
  document.getElementById("ev-rivit").textContent = "";
  document.getElementById("ev-ohje").textContent = "";
  pelaajaValinnat.ottelu = "kaikki";
  pelaajaValinnat.ennakko.ottelu = "";
  if (pelaajaValinnat.ennakko.minValue === "miinus") pelaajaValinnat.ennakko.minValue = "";
  pelaajaValinnat.auki.clear();
  for (const valinnat of [pelaajaValinnat, pelaajaValinnat.ennakko]) {
    if (!sarjanVetotyypit().includes(valinnat.vetotyyppi)) valinnat.vetotyyppi = OLETUS_VETOTYYPPI;
  }
  pelaajaData.ennusteet = null;
  pelaajaData.kokoonpanotHaettu = null;
  pelaajaData.kambi = {};
  pelaajaData.kambiTila = "haetaan";
  pelaajaData.kambiHaettu = null;
  pelaajaData.muut = tyhjatMuut(sarja);
  for (const id of ["otsikko", "ennakko", "vihjeet", "tarkistettavat", "yhtiot", "suodattimet", "kirjanmerkki"]) {
    document.getElementById("pelaaja-" + id).innerHTML = "";
  }
  document.getElementById("pelaaja-ottelut").textContent = "Ladataan...";
  lataaPelaajadata();
}

// Jos token on asetettu, vetolista luetaan API:sta (raw-osoite voi näyttää
// vanhaa versiota muutaman minuutin). Muuten luetaan kuten muutkin tiedostot.
async function haeVedotLuettavaksi() {
  if (lueToken()) {
    try {
      const tiedosto = await haeVedotApista();
      return { tila: "ok", data: tiedosto.lista };
    } catch (virhe) {
      // Ei haittaa: kokeillaan tavallista latausta
    }
  }
  return haeTiedosto("pelaajavedot.json");
}

// ---------- Illan kokoonpanot suoraan liiga.fi:stä ----------
// GitHubin ajastetut ajot käynnistyvät usein tunteja myöhässä, joten ajo ei ehdi
// laskea ennusteita kokoonpanojen julkaisun (klo 12) ja pelien alun välissä.
// Siksi ajo tallentaa pelaajien tasot valmiiksi, ja sivu hakee kokoonpanon itse
// ja laskee ennusteet samalla tavalla kuin pelaajamalli.py (pelaajan_ennuste).

// Sama kuin pelaajamalli.py:n rooli(): esim. "H1" = ykkösketjun hyökkääjä
function pelaajanRooli(paikka, roolikoodi, ketju) {
  const lisapelaaja = Boolean(roolikoodi) && /^\d/.test(roolikoodi);   // "13. H", "7. P"...
  if (paikka === "H" && (lisapelaaja || ketju >= 5)) return "H13";
  if (paikka === "P" && (lisapelaaja || ketju >= 4)) return "P7";
  return paikka + ketju;
}

// Poisson: P(X ≥ k) = 1 − P(0) − ... − P(k−1)
function vahintaan(lam, k) {
  let summa = 0;
  let termi = Math.exp(-lam);
  for (let i = 0; i < k; i++) {
    summa += termi;
    termi *= lam / (i + 1);
  }
  return 1 - summa;
}

function pyorista(luku, desimaalit) {
  const kerroin = 10 ** desimaalit;
  return Math.round(luku * kerroin) / kerroin;
}

// Yksi pelaajarivi samassa muodossa kuin pelaajaennusteet.json:n "pelaajat"
function laskePelaajanEnnuste(malli, pelaaja, joukkue, kerroin, tasot) {
  const paikka = (pelaaja.role || "").includes("DEFENSEMAN") ? "P" : "H";
  const rooli = pelaajanRooli(paikka, pelaaja.roleCode, pelaaja.line);
  const [em, es] = malli.tahdit[rooli] || malli.tahdit[paikka + "4"] || [0.05, 0.1];

  // Uusi pelaaja, jota ei ollut pelaajistossa ajon aikaan = roolinsa keskitaso
  const t = tasot || {
    taso: [1, 1], aiempi: [1, 1],
    kausi: { ottelut: 0, maalit: 0, syotot: 0, pisteet: 0 },
    viime: { ottelut: 0, maalit: 0, syotot: 0, pisteet: 0 },
  };
  // Liigatason kerroin lasketaan pelaajamalli.py:ssä, sivu käyttää samaa arvoa
  const liiga = malli.liigakerroin || [1, 1];
  const lamM = t.taso[0] * em * kerroin * liiga[0];
  const lamS = t.taso[1] * es * kerroin * liiga[1];
  const lamP = lamM + lamS;

  // Nousija: odotus verrattuna pelaajan tasoon ennen tätä kautta
  const aiempi = (t.aiempi[0] * em * liiga[0] + t.aiempi[1] * es * liiga[1]) * kerroin;
  const nosto = lamP / aiempi - 1;
  const nousija = nosto >= malli.nousija_raja && t.kausi.ottelut >= malli.nousija_min_pelit
    ? { nosto: pyorista(nosto, 2), aiempi: pyorista(aiempi, 3), nyt: pyorista(lamP, 3) }
    : null;

  const tn = {
    maalit_1: vahintaan(lamM, 1), maalit_2: vahintaan(lamM, 2),
    syotot_1: vahintaan(lamS, 1), syotot_2: vahintaan(lamS, 2),
    pisteet_1: vahintaan(lamP, 1), pisteet_2: vahintaan(lamP, 2), pisteet_3: vahintaan(lamP, 3),
  };
  for (const avain in tn) tn[avain] = pyorista(tn[avain], 4);

  return {
    id: pelaaja.id, nimi: pelaaja.firstName + " " + pelaaja.lastName, joukkue: joukkue,
    pp: paikka, ketju: pelaaja.line,
    kausi: t.kausi, viime: t.viime,
    lambda: { maalit: pyorista(lamM, 3), syotot: pyorista(lamS, 3) },
    tn: tn, nousija: nousija,
  };
}

// Laskee ottelun pelaajat liiga.fi:n ottelutiedoista. Palauttaa false, jos
// kokoonpanoa ei ole vielä julkaistu.
function laskeOttelunPelaajat(malli, ottelu, data) {
  const kentalla = lista => (lista || []).filter(p => p.line != null && p.role !== "GOALIE");
  const vahti = lista => (lista || []).find(p => p.role === "GOALIE" && p.line === 1);
  const aloittaja = lista => {
    const v = vahti(lista);
    return v ? String(v.id) : null;
  };
  const koti = kentalla(data.homeTeamPlayers);
  const vieras = kentalla(data.awayTeamPlayers);
  if (koti.length === 0 || vieras.length === 0) return false;

  // Ottelukerroin: pohja × vastustajan aloittavan maalivahdin vaikutus, painotettuna
  const kerroin = (pohja, vastustajanVahti) => {
    const taso = (ottelu.vahdit || {})[vastustajanVahti] || 0;
    return (pohja * (1 - malli.mv_paino * taso)) ** malli.ottelukerroin_paino;
  };
  const kotietu = malli.kotietu || 1;      // × kotona, / vieraissa (sama kuin pelaajamalli.py)
  const kotiKerroin = kerroin(ottelu.kerroin_pohja[0], aloittaja(data.awayTeamPlayers)) * kotietu;
  const vierasKerroin = kerroin(ottelu.kerroin_pohja[1], aloittaja(data.homeTeamPlayers)) / kotietu;

  const tasot = ottelu.pelaajatasot || {};
  const rivit = [
    ...koti.map(p => laskePelaajanEnnuste(malli, p, ottelu.koti, kotiKerroin, tasot[String(p.id)])),
    ...vieras.map(p => laskePelaajanEnnuste(malli, p, ottelu.vieras, vierasKerroin, tasot[String(p.id)])),
  ];
  rivit.sort((a, b) => b.tn.pisteet_1 - a.tn.pisteet_1);
  ottelu.pelaajat = rivit;
  ottelu.kokoonpano = true;
  // Näytetään yhdistelmien perusteluissa (yhdistelmat.js)
  ottelu.aloittavat_vahdit = [data.homeTeamPlayers, data.awayTeamPlayers].map(lista => {
    const v = vahti(lista);
    return v ? { id: v.id, nimi: v.firstName + " " + v.lastName } : null;
  });
  ottelu.ennakko = false;            // oikea kokoonpano julkaistu: ennakkoennusteita ei enää näytetä
  return true;
}

// Hakee illan kokoonpanot ja laskee ennusteet uudelleen. Jos haku epäonnistuu,
// sivulla pysyvät tiedoston ennusteet (jos ajo ehti laskea ne).
async function paivitaKokoonpanot() {
  const e = pelaajaData.ennusteet;
  if (!e || !e.malli) return;              // vanha tiedostomuoto: ei tasoja
  const ottelut = (e.ottelut || []).filter(o => o.pelaajatasot && o.kerroin_pohja);

  const tulokset = await Promise.all(ottelut.map(async ottelu => {
    const [kausi, id] = ottelu.avain.split("_");
    try {
      const vastaus = await fetch(LIIGA_PELI_OSOITE + kausi + "/" + id, { cache: "no-store" });
      if (!vastaus.ok) return false;
      return laskeOttelunPelaajat(e.malli, ottelu, await vastaus.json());
    } catch (virhe) {
      return false;
    }
  }));

  if (pelaajaData.ennusteet === e && tulokset.some(Boolean)) {
    pelaajaData.kokoonpanotHaettu = new Date().toISOString();
    naytaPelaajaOtsikko();
    naytaOttelut();
  }
}

// ---------- Kertoimet Kambista (Unibet, Paf, LeoVegas) ----------

// Nimi vertailukelpoiseksi: "Jiří Ticháček" -> "jiri tichacek", "K-Espoo" -> "k espoo"
function vertailunimi(nimi) {
  return (nimi || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, " ").trim();
}

// "fla panthers" -> "florida panthers". Muut nimet palautuvat sellaisinaan
function nhlKokoNimi(nimi) {
  const lisanimi = (nimi.match(/^(?:[a-z]{2,3}|n y) (.+)$/) || [])[1];
  return NHL_KAUPUNGIT[lisanimi] ? NHL_KAUPUNGIT[lisanimi] + " " + lisanimi : nimi;
}

function samaJoukkue(liigaNimi, kambiNimi) {
  const a = vertailunimi(KAMBI_JOUKKUEET[liigaNimi] || liigaNimi);
  const b = vertailunimi(kambiNimi);
  // NHL-pelaajavedoissa käytetään vain täsmääviä joukkueiden nimiä.
  if (onNhl()) return a !== "" && a === nhlKokoNimi(b);
  return a !== "" && b !== "" && (b.includes(a) || a.includes(b));
}

// Kambin markkina -> vetotyypin avain, esim. "Player to score at least 2 points -
// Including Overtime" + raja 2 -> "pisteet_2". Koko nimen on täsmättävä: muut markkinat
// (1. maalintekijä, ilman jatkoaikaa olevat ym.) ohitetaan.
const KAMBI_KYLLA = ["OT_YES", "OT_OVER"];
const KAMBI_EI = ["OT_NO", "OT_UNDER"];
// Samat lausekkeet pelaajamalli.py:ssä. Nimi vertailunimi-muodossa
const KAMBI_MARKKINAT = {
  laukaukset: /^total shots on goal( by the player)? including overtime$/,
  yvpisteet: /^total power ?play points( by the player)? including overtime$/,
  maalit: /^to score( at least \d+)?( goals?)? including overtime$/,
  syotot: /^((player )?to (score|get|record|make|have) at least \d+|total) assists?( by the player)? including overtime$/,
  pisteet: /^((player )?to (score|get|record|make|have) at least \d+|total) points?( by the player)? including overtime$/,
};

function kambiVetotyyppi(markkina, raja) {
  const nimi = vertailunimi(markkina);
  const tyyppi = Object.keys(KAMBI_MARKKINAT).find(t => KAMBI_MARKKINAT[t].test(nimi));
  if (raja === null || !tyyppi || (!onNhl() && ["laukaukset", "yvpisteet"].includes(tyyppi))) return null;
  const avain = tyyppi + "_" + raja;
  return avain in VETOTYYPIT ? avain : null;
}

// Kambin raja tuhannesosina: 2000 = "vähintään 2". Yli/alle-vedon puolikas raja ylös: yli 0,5 = 1+
// (sama kuin pelaajamalli.py:n kambi_raja). null = raja ei vastaa mallin vetoa: yli/alle kokonaisluvulla
// palauttaa panoksen tasan rajalla, paitsi jos nimessä on "at least N".
function kambiRaja(vaihtoehto, markkina) {
  const linja = vaihtoehto.line;
  const yliAlle = ["OT_OVER", "OT_UNDER"].includes(vaihtoehto.type);
  const osuma = (markkina || "").toLowerCase().match(/at least (\d+)/);
  const n = osuma ? Number(osuma[1]) : null;
  if (!linja) return yliAlle && n === null ? null : n || 1;
  let raja;
  if (linja % 1000 === 500) raja = Math.floor(linja / 1000) + 1;
  else if (linja % 1000 === 0 && (!yliAlle || n !== null)) raja = linja / 1000;
  else return null;
  return n === null || n === raja ? raja : null;
}

// Yhden ottelun vetotarjoukset -> {pelaajan vertailunimi: {vetotyyppi: {kerroin, markkina}}}
// markkina = yhtiön oma todennäköisyys ilman marginaalia (vain jos "Ei"-vaihtoehto on tarjolla)
// Vain tunnetut vaihtoehtotyypit (sama sääntö kuin pelaajamalli.py:ssä)
function nhlKambiRaportti(tarjoukset, pelaajat) {
  const luvut = {muut:0, tuntematon:0, suljettu:0, nimi:0, raja:0, mukana:0};
  const hinnat = {};
  const nimet = pelaajat.map(p => vertailunimi(p.nimi));
  const ohitetut = new Set();
  for (const t of tarjoukset) {
    const nimi = t.criterion?.englishLabel || "";
    const osat = t.outcomes || [];
    const ryhma = vertailunimi(nimi);
    const tunnettu = Object.values(KAMBI_MARKKINAT).some(re => re.test(ryhma));
    if (!tunnettu) {
      if (/\b(player|scorer|score at least|to score|assists?|points?|shots on goal|power play)\b/i.test(nimi) ||
          osat.some(o => o.participant && nimet.includes(vertailunimi(o.participant)))) {
        luvut.tuntematon++;
        ohitetut.add(nimi || "Nimetön markkina");
      } else luvut.muut++;
      continue;
    }
    if (t.suspended || t.live || (t.status && t.status !== "OPEN") ||
        !osat.some(o => o.status === "OPEN" && KAMBI_KYLLA.includes(o.type))) {
      luvut.suljettu++;
      continue;
    }
    const rivit = Object.entries(luePelaajakertoimet([t]));
    if (!rivit.length) { luvut.raja++; continue; }
    let mukana = false;
    for (const [n, k] of rivit) {
      const ehdot = nimet.filter(x => x && (x === n || x.split(" ").sort().join(" ") === n.split(" ").sort().join(" ")));
      if (ehdot.length !== 1) { luvut.nimi++; continue; }
      Object.assign(hinnat[ehdot[0]] ||= {}, k);
      mukana = true;
    }
    if (mukana) luvut.mukana++;
  }
  const tila = luvut.mukana ? "Hintoja saatavilla" : luvut.nimi ? "Pelaajien nimet eivät täsmää" :
    luvut.suljettu ? "Markkina suljettu" : luvut.raja || luvut.tuntematon ? "Markkinoita ei tunnisteta" :
    "Pelaajakertoimia ei ole julkaistu";
  return {hinnat, raportti:{tila, markkinoita:tarjoukset.length, ...luvut, ohitetut:[...ohitetut]}};
}

function naytaKambiRaportti(e) {
  const h = e.hinnat?.Unibet;
  if (!h) return e.hinnat ? "<p>Unibet · rajapinta ei vastaa.</p>" : "";
  const d = h.raportti || {};
  const rivit = (e.ottelut || []).filter(vihjeOttelu).map(o => {
    const r = d[o.avain];
    if (!r) return "";
    const luvut = r.markkinoita == null ? "" : ` · markkinoita ${r.markkinoita}, mukana ${r.mukana},
      muut ${r.muut}, tunnistamatta ${r.tuntematon}, suljettu ${r.suljettu}, raja tai vaihtoehto ${r.raja},
      nimivirheitä ${r.nimi}${r.ohitetut.length ? " · " + suojaa(r.ohitetut.join(", ")) : ""}`;
    return `<p><b>${suojaa(ottelunNimi(o))}</b> · ${suojaa(r.tila)}${r.id ? " · #" + suojaa(r.id) : ""}${luvut}</p>`;
  }).join("");
  return rivit ? `<details class="peli-kortti"><summary>Unibet · markkinaraportti</summary>
    <p>Viimeisin haku ${suojaa(new Date(h.haettu).toLocaleString("fi-FI",{timeZone:"Europe/Helsinki"}))}. Haku tehdään Vetovihjeen ajastettujen ajojen perässä ja GitHubin ajastuksella, joka voi myöhästyä.</p>${rivit}</details>` : "";
}

function luePelaajakertoimet(vetotarjoukset) {
  const tulos = {};
  const tuntemattomat = new Set();
  for (const tarjous of vetotarjoukset || []) {
    if (onNhl() && (tarjous.suspended || tarjous.live || (tarjous.status && tarjous.status !== "OPEN"))) continue;
    const kylla = {};
    const ei = {};
    const markkinanNimi = (tarjous.criterion || {}).englishLabel || "";
    for (const vaihtoehto of tarjous.outcomes || []) {
      if (!vaihtoehto.participant) continue;
      const avain = kambiVetotyyppi(markkinanNimi, kambiRaja(vaihtoehto, markkinanNimi));
      if (avain === null) continue;
      if (onNhl() && (!(vaihtoehto.odds > 1000) || !Number.isFinite(vaihtoehto.odds) ||
          (/^total /i.test(markkinanNimi) && !["OT_OVER","OT_UNDER"].includes(vaihtoehto.type)))) continue;
      if (vaihtoehto.status !== "OPEN" || !vaihtoehto.odds) continue;
      if (![...KAMBI_KYLLA, ...KAMBI_EI].includes(vaihtoehto.type)) {
        tuntemattomat.add(avain + " " + vaihtoehto.type);
        continue;
      }
      // "Alle" on sama kuin "Ei": sen kerrointa ei saa tulkita osumakertoimeksi
      const kohde = KAMBI_KYLLA.includes(vaihtoehto.type) ? kylla : ei;
      kohde[vertailunimi(vaihtoehto.participant) + "|" + avain] = vaihtoehto.odds / 1000;
    }
    for (const tunniste in kylla) {
      const [nimi, avain] = tunniste.split("|");
      const kerroin = kylla[tunniste];
      let markkina = null;
      if (ei[tunniste]) {
        markkina = (1 / kerroin) / (1 / kerroin + 1 / ei[tunniste]);
      }
      if (!tulos[nimi]) tulos[nimi] = {};
      tulos[nimi][avain] = { kerroin: kerroin, markkina: markkina };
    }
  }
  if (tuntemattomat.size > 0) console.warn("Kambin tuntemattomat vaihtoehtotyypit ohitettiin:", [...tuntemattomat].join(", "));
  return tulos;
}

// Pelaajan kertoimet. Kambin nimet poikkeavat joskus liiga.fi:stä, joten kokeillaan
// järjestyksessä: sama nimi, samat nimen osat eri järjestyksessä ("Makinen Ilari"),
// sama sukunimi ja etunimen alkukirjain ("Matt Caito" ~ "Matthew Caito").
const NHL_HINNAT = "nhl_hinnat_v1";
function tuoreHinta(aika) {
  const ika = Date.now() - Date.parse(aika);
  return ika >= 0 && ika < KERROIN_IKA_H * 3600000;
}

function omaHinta(avain, ottelu) {
  if (!tuoreHinta(kerroinajat[avain]) || (onNhl() && !vihjeOttelu(ottelu))) return "";
  return kertoimet[avain] || "";
}

function nhlHistoria() {
  try {
    const rivit = JSON.parse(lueMuisti(NHL_HINNAT) || "[]");
    return rivit.filter(r => r && Date.now() - Date.parse(r.aika) < KUVA_SAILYTYS_PV * 86400000);
  } catch { return []; }
}

function lisaaNhlHinta(r) {
  const o = pelaajaData.ennusteet.ottelut.find(o => o.avain === r.ottelu && o.alkaa === r.alkaa);
  const p = o && o.pelaajat.find(p => String(p.id) === r.id);
  if (!p || !vihjeOttelu(o) || !tuoreHinta(r.aika) || !["EpicBet", "Coolbet"].includes(r.yhtio) ||
      !Object.hasOwn(VETOTYYPIT, r.tyyppi) || r.jatkoaika !== true || r.voittolaukaukset !== false ||
      !Number.isFinite(r.kerroin) || r.kerroin <= 1) return false;
  const y = pelaajaData.muut[r.yhtio];
  const hinnat = (y.kertoimet[o.avain] ||= {});
  const pelaaja = (hinnat["id:" + r.id] ||= {});
  if (Date.parse(pelaaja[r.tyyppi]?.aika) > Date.parse(r.aika)) return false;
  // oma = käyttäjä tarkisti jatkoaikasäännön juuri tästä hinnasta. Yhtiön haun tila (y.tila, y.haettu) ei muutu
  pelaaja[r.tyyppi] = { kerroin: r.kerroin, markkina: null, aika: r.aika, oma: true };
  return true;
}

// Käyttäjän itse kopioimat näkyvät hinnat. Ei yhteyttä yhtiön sivuun tai leikepöydän automaattilukua.
function tulkitseEpic(teksti, ottelu, tyyppi) {
  const hyvaks = [], hylatyt = [];
  const rivit = teksti.trim().split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  const raja = puraVetotyyppi(tyyppi).raja;
  const pelaajat = ottelu.pelaajat || [];
  const osumat = nimi => pelaajat.filter(p => vertailunimi(p.nimi) === vertailunimi(nimi));
  for (let i = 0; i < rivit.length; i++) {
    let rivi = rivit[i];
    if (osumat(rivi).length === 1 && i + 1 < rivit.length && /^(yli|over)\s/i.test(rivit[i+1])) {
      rivi += " " + rivit[++i];
    }
    const m = rivi.match(/^(.+?)\s+(?:(?:yli|over)\s+(\d+[.,]5)|(\d+)\+)\s+(\d+[.,]\d+)$/i);
    if (!m) { hylatyt.push(rivi + " — tarkista muoto ja yli-puoli"); continue; }
    const p = osumat(m[1]);
    const kerroin = lueKerroin(m[4]);
    const yli = m[2] ? Number(m[2].replace(",", ".")) + .5 : Number(m[3]);
    if (p.length !== 1 || yli !== raja || !kerroin) {
      hylatyt.push(rivi + " — tarkista pelaaja, raja tai hinta");
      continue;
    }
    hyvaks.push({id:String(p[0].id), nimi:p[0].nimi, kerroin});
  }
  const kelpaa = hyvaks.filter(r => {
    if (hyvaks.filter(x => x.id === r.id).length === 1) return true;
    hylatyt.push(r.nimi + " — useita hintoja");
    return false;
  });
  return {kelpaa, hylatyt};
}

function epicTuonti(kohde, pelit) {
  if (!pelit.length) return;
  kohde.insertAdjacentHTML("beforeend", `<details class="peli-kortti"><summary>EpicBet · liitä usean pelaajan hinnat</summary>
    <p>Kopioi vain tietoja, joita saat käyttää. Valitse yksi ottelu ja yksi markkina. Liitä jokaiselle pelaajalle oma rivi muodossa <b>Pelaajan nimi Yli 0,5 kerroin</b> tai <b>Pelaajan nimi 1+ kerroin</b>. Käytä desimaalikerrointa. Vain juuri tarkistetut avoimet hinnat.</p>
    <form class="ennakko-valinnat" id="epic-tuonti">
      <label>Ottelu<select name="peli">${pelit.map((o,i) => `<option value="${i}">${suojaa(ottelunNimi(o))}</option>`).join("")}</select></label>
      <label>Markkina<select name="tyyppi">${sarjanVetotyypit().map(a => `<option value="${a}">${VETOTYYPIT[a]}</option>`).join("")}</select></label>
      <label>EpicBetin rivit<br><textarea name="rivit" rows="5" required></textarea></label>
      <output></output>
      <label><input type="checkbox" name="ja" required> Tarkistin ottelun, pelaajat, hinnat ja markkinan. Jatkoaika mukana, voittolaukaukset pois.</label>
      <button disabled>Tallenna hyväksytyt selaimeen</button>
    </form></details>`);
  const form = kohde.querySelector("#epic-tuonti"), f = form.elements;
  let hyvaksytyt = [];
  form.oninput = ev => {
    if (ev.target === f.ja) return;
    f.ja.checked = false;
    const o = pelit[f.peli.value];
    const {kelpaa,hylatyt} = tulkitseEpic(f.rivit.value, o, f.tyyppi.value);
    const aika = new Date().toISOString();
    hyvaksytyt = kelpaa.map(r => ({...r, aika, yhtio:"EpicBet", ottelu:o.avain, alkaa:o.alkaa,
      tyyppi:f.tyyppi.value, jatkoaika:true, voittolaukaukset:false}));
    form.querySelector("output").innerText = [`Hyväksytty ${kelpaa.length} · hylätty ${hylatyt.length}`,
      ...kelpaa.map(r => r.nimi + " · " + VETOTYYPIT[f.tyyppi.value] + " @ " + desimaali(r.kerroin,2)), ...hylatyt].join("\n");
    form.querySelector("button").disabled = !kelpaa.length;
  };
  form.onsubmit = ev => {
    ev.preventDefault();
    const uudet = hyvaksytyt.filter(lisaaNhlHinta);
    if (!uudet.length) { form.querySelector("output").innerText = "Hinnat ovat vanhentuneet tai peli alkoi."; return; }
    kirjoitaMuisti(NHL_HINNAT, JSON.stringify([...nhlHistoria(), ...uudet]));
    naytaYhtiot();
    naytaOttelut();
  };
}

function nhlHintaLomake(kohde) {
  const pelit = pelaajaData.ennusteet.ottelut.filter(vihjeOttelu);
  const historia = nhlHistoria();
  kohde.insertAdjacentHTML("beforeend", `<details class="peli-kortti"><summary>EpicBet ja Coolbet · lisää tarkistettu kerroin</summary>
    <p>Käytä tätä, jos haku ei löydä hintaa. Tarkista hinta yhtiön sivulta juuri ennen syöttöä. Hinnat säilyvät tässä selaimessa 60 päivää ja kelpaavat vertailuun 3 tuntia syötöstä, enintään ottelun alkuun.</p>
    <form class="ennakko-valinnat">
      <label>Yhtiö <select name="yhtio"><option>EpicBet</option><option>Coolbet</option></select></label>
      <label>Ottelu <select name="peli">${pelit.map((o,i) => `<option value="${i}">${suojaa(ottelunNimi(o))}</option>`).join("")}</select></label>
      <label>Pelaaja <select name="pelaaja" required></select></label>
      <label>Markkina <select name="tyyppi">${sarjanVetotyypit().map(a => `<option value="${a}">${VETOTYYPIT[a]} · yli ${desimaali(puraVetotyyppi(a).raja - .5, 1)}</option>`).join("")}</select></label>
      <label>Kerroin <input required inputmode="decimal" name="hinta"></label>
      <label><input required type="checkbox" name="ja"> Tarkistin yli-rajan. Jatkoaika mukana, voittolaukaukset pois.</label>
      <button>Tallenna selaimeen</button><output></output>
    </form>
    <details><summary>Syöttöhistoria (${historia.length})</summary>${historia.slice(-100).reverse().map(r =>
      `<p>${suojaa(new Date(r.aika).toLocaleString("fi-FI", {timeZone:"Europe/Helsinki"}))} · ${suojaa(r.yhtio)} · ${suojaa(r.nimi)} · ${suojaa(r.ottelu)} · ${suojaa(VETOTYYPIT[r.tyyppi])} · ${suojaa(r.kerroin)}</p>`).join("")}</details></details>`);
  const form = kohde.querySelector("form");
  epicTuonti(kohde, pelit);
  const f = form.elements;
  const peli = () => pelit[f.peli.value];
  f.peli.onchange = () => {
    f.pelaaja.innerHTML = (peli()?.pelaajat || []).map(p =>
      `<option value="${suojaa(p.id)}">${suojaa(p.nimi)} · ${suojaa(p.joukkue)}</option>`).join("");
  };
  f.peli.onchange();
  form.onsubmit = ev => {
    ev.preventDefault();
    const o = peli();
    const r = { ottelu:o.avain, alkaa:o.alkaa, id:f.pelaaja.value, nimi:f.pelaaja.selectedOptions[0].text,
      tyyppi:f.tyyppi.value, aika:new Date().toISOString(), yhtio:f.yhtio.value, kerroin:lueKerroin(f.hinta.value),
      jatkoaika:f.ja.checked, voittolaukaukset:false };
    if (!lisaaNhlHinta(r)) {
      form.querySelector("output").textContent = "Tarkista kerroin ja ottelun alkamisaika.";
      return;
    }
    kirjoitaMuisti(NHL_HINNAT, JSON.stringify([...nhlHistoria(), r]));
    naytaYhtiot();
    naytaOttelut();
  };
}

function lueNhlHinnat(e) {
  for (const r of nhlHistoria()) lisaaNhlHinta(r);
  if (!e.hinnat) return false;
  for (const nimi of ["Unibet", "Veikkaus"]) {
    const h = e.hinnat[nimi];
    const tila = !h ? "virhe" : tuoreHinta(h.haettu) ? "ok" : "vanha";
    const kertoimet = tila === "ok" ? h.kertoimet : {};
    if (nimi === "Unibet") {
      pelaajaData.kambi = kertoimet;
      pelaajaData.kambiTila = tila;
      pelaajaData.kambiHaettu = h?.haettu;
    } else Object.assign(pelaajaData.muut[nimi], {tila, kertoimet, haettu:h?.haettu});
  }
  return true;
}

function pelaajanKertoimet(ottelu, pelaaja) {
  if (!tuoreHinta(pelaajaData.kambiHaettu) || (onNhl() && !vihjeOttelu(ottelu))) return {};
  return etsiPelaajanKertoimet(pelaajaData.kambi[ottelu.avain], ottelu, pelaaja);
}

// Pelaajan kertoimet yhtiön ottelukohtaisesta kartasta (nimi -> vetotyyppi -> kerroin)
// yhtio tarvitaan vain, kun NHL-pelaajalla voi olla sekä haettu että itse syötetty hinta
function etsiPelaajanKertoimet(kertoimetOttelu, ottelu, pelaaja, yhtio) {
  if (!kertoimetOttelu) return {};
  const nimi = vertailunimi(pelaaja.nimi);
  if (onNhl()) {
    // Sama nimi tai samat nimen osat eri järjestyksessä ("McDavid Connor"). Ei arvausta, jos nimi ei ole yksiselitteinen
    const osat = n => n.split(" ").sort().join(" ");
    const samat = ottelu.pelaajat.filter(p => osat(vertailunimi(p.nimi)) === osat(nimi)).length;
    const avaimet = kertoimetOttelu[nimi] ? [nimi]
      : Object.keys(kertoimetOttelu).filter(n => !n.startsWith("id:") && osat(n) === osat(nimi));
    const haetut = samat === 1 && avaimet.length === 1 ? kertoimetOttelu[avaimet[0]] : {};
    // Itse syötetty hinta korvataan haetulla, kun haettu on uudempi ja sen sääntö on vahvistettu
    const tulos = { ...haetut };
    for (const [avain, oma] of Object.entries(kertoimetOttelu["id:" + pelaaja.id] || {})) {
      const uudempi = haetut[avain] && Date.parse(haetut[avain].aika) > Date.parse(oma.aika);
      if (!uudempi || !jatkoaikaVahvistettu(yhtio, avain)) tulos[avain] = oma;
    }
    return tulos;
  }
  if (kertoimetOttelu[nimi]) return kertoimetOttelu[nimi];

  const osat = nimi.split(" ");
  const jarjestetty = osat.slice().sort().join(" ");
  const sukunimi = osat.slice(1).join(" ");
  // Varanimiksi ei kelpaa nimi, joka on jonkun toisen ottelun pelaajan oma nimi
  // (esim. veljekset samalla sukunimellä ja alkukirjaimella)
  const omatNimet = new Set([
    ...Object.values(ottelu.pelaajatasot || {}).map(t => vertailunimi(t.nimi)),
    ...(ottelu.pelaajat || []).map(p => vertailunimi(p.nimi)),
  ]);
  const kambiNimet = Object.keys(kertoimetOttelu).filter(n => !omatNimet.has(n));
  const kokeilut = [
    n => n.split(" ").sort().join(" ") === jarjestetty,
    n => {
      const o = n.split(" ");
      return o.slice(1).join(" ") === sukunimi && o[0][0] === osat[0][0];
    },
  ];
  for (const kokeilu of kokeilut) {
    const ehdokkaat = kambiNimet.filter(kokeilu);
    if (ehdokkaat.length === 1) return kertoimetOttelu[ehdokkaat[0]];
  }
  return {};
}

// Paras tiedossa oleva kerroin: itse syötetty (esim. EpicBet) tai Kambin, kumpi suurempi.
// Palauttaa {kerroin, lahde, markkina} tai null. markkina tulee aina Kambista.
function pelaajanKerroin(ottelu, pelaaja, avain) {
  // Paras kerroin kaikista yhtiöistä tai itse syötetty, kumpi suurempi. markkina = Kambin reilu tn.
  const kambi = pelaajanKertoimet(ottelu, pelaaja)[avain] || null;
  const markkina = kambi ? kambi.markkina : null;
  let paras = null;
  for (const k of kaikkiKertoimet(ottelu, pelaaja, avain)) {
    if (!paras || k.kerroin > paras.kerroin) paras = k;
  }
  const oma = lueKerroin(omaHinta(kerroinAvain(pelaaja.id, avain, ottelu), ottelu));
  if (oma !== null && (!paras || oma > paras.kerroin)) {
    return { kerroin: oma, lahde: "oma", markkina: markkina };
  }
  return paras ? { kerroin: paras.kerroin, lahde: paras.yhtio, markkina: markkina } : null;
}

// ---------- Markkinaan sidottu todennäköisyys (sama laskenta kuin pelaajamalli.py) ----------

function logitArvo(p) {
  const q = Math.min(Math.max(p, 1e-6), 1 - 1e-6);
  return Math.log(q / (1 - q));
}

function sidoMarkkinaan(malliTn, kambiReilu, paino) {
  if (typeof kambiReilu !== "number" || typeof malliTn !== "number") return malliTn;
  return 1 / (1 + Math.exp(-(paino * logitArvo(kambiReilu) + (1 - paino) * logitArvo(malliTn))));
}

function markkinaPaino() {
  const malli = pelaajaData.ennusteet && pelaajaData.ennusteet.malli;
  return malli && typeof malli.markkina_paino === "number" ? malli.markkina_paino : MARKKINA_PAINO_OLETUS;
}

// Pelaajan todennäköisyys vetotyypille: markkinaan sidottu, jos Kambilla on reilu tn,
// muuten mallin oma ("vain malli"). Palauttaa myös mallin tn:n ja Kambin kertoimen.
function pelaajanTn(ottelu, pelaaja, avain) {
  const malli = pelaaja.tn[avain];
  const kambi = pelaajanKertoimet(ottelu, pelaaja)[avain] || null;
  const sidottu = Boolean(kambi) && typeof kambi.markkina === "number" && typeof malli === "number";
  return { tn: sidottu ? sidoMarkkinaan(malli, kambi.markkina, markkinaPaino()) : malli,
           malli: malli, kambi: kambi, sidottu: sidottu };
}

async function haeKambi(polku) {
  const vastaus = await fetch(KAMBI_OSOITE + polku + (polku.includes("?") ? "&" : "?") +
    "lang=en_GB&market=FI", { cache: "no-store" });
  if (!vastaus.ok) throw new Error("Kambi " + vastaus.status);
  return vastaus.json();
}

// NHL-kertoimia haetaan vain, jos KERTOIMET_KAYTOSSA (nhl_pelaajamalli.py) oli päällä ennusteita laskettaessa.
// Puuttuva tieto = ei käytössä.
function kertoimetKaytossa() {
  return !onNhl() || pelaajaData.ennusteet.kertoimet_kaytossa === true;
}

async function paivitaKambi() {
  const e = pelaajaData.ennusteet;
  if (!kertoimetKaytossa()) {
    pelaajaData.kambiTila = "pois";
    naytaYhtiot();
    naytaOttelut();
    return;
  }
  let tila = "ok";
  try {
    const lista = await haeKambi("listView/" + SARJAT[pelaajaValinnat.sarja].kambi + "/matches.json");
    if (pelaajaData.ennusteet !== e) return;      // sarja vaihdettiin haun aikana
    // Ottelu -> Kambin ottelu: samat joukkueet ja alkuaika enintään 3 h eri
    const parit = [];
    for (const ottelu of e.ottelut || []) {
      const alkaa = new Date(ottelu.alkaa).getTime();
      const loydetty = (lista.events || []).find(k =>
        samaJoukkue(ottelu.koti, k.event.homeName) && samaJoukkue(ottelu.vieras, k.event.awayName) &&
        Math.abs(new Date(k.event.start).getTime() - alkaa) < ALKU_ERO_MS);
      if (loydetty) parit.push([ottelu.avain, loydetty.event.id]);
    }
    await Promise.all(parit.map(async ([avain, id]) => {
      try {
        const tarjoukset = await haeKambi("betoffer/event/" + id + ".json");
        if (pelaajaData.ennusteet !== e) return;
        pelaajaData.kambi[avain] = luePelaajakertoimet(tarjoukset.betOffers);
      } catch (virhe) {
        // Yhden ottelun virhe ei estä muita
      }
    }));
  } catch (virhe) {
    tila = "virhe";
  }
  if (pelaajaData.ennusteet !== e) return;
  pelaajaData.kambiTila = tila;
  if (tila === "ok") pelaajaData.kambiHaettu = new Date().toISOString();
  naytaYhtiot();
  naytaOttelut();
}

// ---------- Näkymä: vihjelista ----------

// Kummalle listalle veto kuuluu ja kuinka paljon valueta se vaatii
// null = liian pieni todennäköisyys kummallekaan listalle
function vihjeLuokka(avain, tn) {
  if (EI_VIHJEITA.includes(avain)) return null;
  if (tn >= (VARMA_RAJA[avain] ?? (onNhl() ? 0.35 : Infinity))) return "varma";
  return tn >= ISO_MIN_TN ? "iso" : null;
}

function vaadittuValue(avain, tn) {
  const luokka = vihjeLuokka(avain, tn);
  if (luokka === null) return Infinity;      // ei koskaan vihje
  return luokka === "varma" ? VARMA_MIN_VALUE : ISO_MIN_VALUE;
}

// Kaikki illan vedot, joissa paras kerroin (Kambi tai oma) on selvästi yli mallin rajakertoimen
function vihjeOttelu(ottelu) {
  if (!onNhl()) return ottelu.kokoonpano && !onAlkanut(ottelu);
  return !ottelu.paattynyt && Date.parse(ottelu.alkaa) > Date.now() &&
    (ottelu.kokoonpano || onEnnakko(ottelu));
}

// ennakot = myös Liigan pelit, joiden kokoonpano on vasta arvattu (NHL:ssä ne ovat aina mukana)
function laskeVihjeet(ennakot) {
  const vihjeet = [];
  for (const ottelu of pelaajaData.ennusteet.ottelut || []) {
    if (!vihjeOttelu(ottelu) && !(ennakot && onEnnakko(ottelu) && !onAlkanut(ottelu))) continue;
    for (const pelaaja of ottelu.pelaajat || []) {
      if ((onNhl() || onEnnakko(ottelu)) && onPoissaolo(pelaaja)) continue;
      for (const avain of (onNhl() ? sarjanVetotyypit() : VIHJE_TYYPIT)) {
        const paras = pelaajanKerroin(ottelu, pelaaja, avain);
        const t = pelaajanTn(ottelu, pelaaja, avain);
        const tn = t.tn;
        if (!paras || typeof tn !== "number" || tn * paras.kerroin < 1 + vaadittuValue(avain, tn)) continue;
        vihjeet.push({ ottelu, pelaaja, avain, tn, malli: t.malli, sidottu: t.sidottu,
                       kerroin: paras.kerroin, lahde: paras.lahde, luokka: vihjeLuokka(avain, tn),
                       markkina: paras.markkina, value: laskeValue(tn, paras.kerroin) });
      }
    }
  }
  vihjeet.sort((a, b) => b.value - a.value);
  return vihjeet;
}

// Osuma renkaana. suuri = yhdistelmän yhteinen osuma, malli = vertailuhinta puuttuu (katkoviiva)
function rengas(tn, luokka = "") {
  const p = Math.round(tn * 100);
  return `<span class="rengas ${luokka}" style="--osuma:${p}" role="img" aria-label="Osuma ${p} %"><b>${p} %</b></span>`;
}

// Miksi vedossa on valueta, yhdellä esimerkillä
function miksiTeksti(tn, kerroin) {
  const v = tn * kerroin - 1;
  return `<p class="miksi">Veto osuu arviolta <b>${desimaali(tn * 100, 0)} kertaa sadasta</b>. Kerroin ${desimaali(kerroin, 2)} riittäisi, jos se osuisi
    ${desimaali(100 / kerroin, 0)} kertaa sadasta. Siksi 10 € ${v >= 0 ? "tuo" : "hävittää"} keskimäärin <b class="${v >= 0 ? "plus" : "miinus"}">${desimaali(Math.abs(v) * 10, 2)} €</b>.</p>`;
}

const perustelulista = (nimi, rivit) => rivit.length
  ? `<p class="miksi-otsikko">${nimi}</p><ul class="miksi-lista">${rivit.map(r => `<li>${suojaa(r)}</li>`).join("")}</ul>` : "";

// ---------- Tekoälyn arviot (ai_arviot.py) ----------

// Tekoäly lukee uutiset ja kertoo, tukeeko vai varoittaako tieto. Arvio on sanallinen: se ei muuta osumaa eikä valueta.
const AI_KANNAT = { "tukee": ["plus", "tukee"], "varoittaa": ["miinus", "varoittaa"], "ei kantaa": ["", "ei uutta"] };
let aiData = null;            // ai_arviot.json
let aiLataus = null;

function lataaAi() {          // haetaan kerran, vaikka sen pyytää usea sivu
  aiLataus = aiLataus || haeTiedosto("ai_arviot.json").then(t => { aiData = t.data; });
  return aiLataus;
}

const pelaajavedonTunnus = (ottelu, pelaaja, avain) => `${ottelu.avain}|${pelaaja.id}|${avain}`;

// Pelin uutiset (ai_arviot.py, lue_peli) vedon tunnuksella tai pelin avaimella
function aiPeli(tunnus) {
  const pelit = (aiData && aiData.pelit) || {}, avain = tunnus.split("|")[0];
  return Object.hasOwn(pelit, avain) ? pelit[avain] : null;
}

// Mitä tekoäly kertoi juuri tästä pelaajasta: uutinen lähteineen (teksti), selitys tai molemmat
function aiPelaaja(tunnus) {
  const pelaajat = (aiPeli(tunnus) || {}).pelaajat || {}, id = tunnus.split("|")[1];
  return Object.hasOwn(pelaajat, id) ? pelaajat[id] : null;
}

// Vedon arvio. Jos juuri tätä vetotyyppiä ei ole arvioitu, saman pelaajan arvio samasta pelistä kelpaa: uutiset ovat samat.
// Viimeisenä pelin yhteinen uutishaku: se kattaa kaikki pelin pelaajat, myös ne, joiden kerroin näkyy vain käyttäjälle
function aiArvio(tunnus) {
  const vedot = (aiData && aiData.vedot) || {};
  if (Object.hasOwn(vedot, tunnus)) return vedot[tunnus];
  const alku = tunnus.slice(0, tunnus.lastIndexOf("|") + 1);
  const muu = tunnus.startsWith("joukkue|") ? null : Object.keys(vedot).find(t => t.startsWith(alku));
  if (muu) return { ...vedot[muu], muuVeto: true };
  const peli = aiPeli(tunnus), loyto = aiPelaaja(tunnus);
  if (!peli) return null;
  return loyto ? { arvio: loyto.arvio, miksi: [loyto.teksti, ...(loyto.selitys || [])].filter(Boolean), uutiset: loyto.teksti ? [loyto] : [],
                   aika: loyto.aika || peli.aika }
    : { arvio: "ei kantaa", miksi: ["Pelin uutiset on luettu. Tästä pelaajasta ei löytynyt omaa uutista."], uutiset: [], aika: peli.aika, eiOmaa: true };
}

const aiLahde = u => /^https:\/\//.test(u.osoite) ? `<a href="${suojaa(u.osoite)}" target="_blank" rel="noopener noreferrer">${
  suojaa(u.otsikko)}</a>${u.pvm ? ` (${suojaa(paivaSuomeksi(u.pvm))})` : ""}` : "";

// Pelin yleiset uutiset listana, jokaisen perässä lähde
const aiPelinUutiset = peli => (peli.uutiset || []).map(u => `<li>${suojaa(u.teksti)} <small>${aiLahde(u)}</small></li>`).join("");

function aiMerkki(tunnus) {
  const a = aiArvio(tunnus);
  const kanta = a && AI_KANNAT[a.arvio];
  return kanta ? `<span class="ai-merkki ${kanta[0]}">🤖 ${kanta[1]}</span>` : "";
}

function aiLaatikko(tunnus) {
  const a = aiArvio(tunnus);
  const kanta = a && AI_KANNAT[a.arvio];
  if (!kanta) return `<p class="tiedot">🤖 Tekoäly ei ole lukenut uutisia tästä vedosta.</p>`;
  const lahteet = (a.uutiset || []).map(aiLahde).filter(Boolean).map(l => `<li>${l}</li>`).join("");
  const peli = aiPeli(tunnus), loyto = aiPelaaja(tunnus);
  const omaUutinen = loyto && loyto.teksti && !a.miksi.includes(loyto.teksti) ? `<li>${suojaa(loyto.teksti)} <small>${aiLahde(loyto)}</small></li>` : "";
  const pelista = peli ? aiPelinUutiset(peli) : "";
  return `<div class="ai-arvio"><p class="miksi-otsikko">🤖 Tekoäly luki uutiset: <span class="${kanta[0]}">${kanta[1]}</span></p>
    <ul class="miksi-lista">${(a.miksi || []).map(m => `<li>${suojaa(m)}</li>`).join("")}${omaUutinen}</ul>
    ${a.malli ? `<p class="ai-malli"><b>Mallin heikko kohta:</b> ${suojaa(a.malli)}</p>` : ""}
    ${lahteet ? `<p class="miksi-otsikko">Lähteet</p><ul class="miksi-lista">${lahteet}</ul>` : ""}
    ${pelista ? `<p class="miksi-otsikko">Koko pelin uutiset</p><ul class="miksi-lista">${pelista}</ul>` : ""}
    <p class="tiedot">${suojaa(aiData.tekija || "Tekoäly")}, ${suojaa(aikaTekstina(a.aika))}${a.kerroin ? `, kerroin ${desimaali(a.kerroin, 2)}` : ""}${a.muuVeto ? `, veto ${suojaa(a.veto || "")}` : ""}.
      ${a.varmuus ? `Varmuus: ${suojaa(a.varmuus)}. ` : ""}Arvio ei muuta lukuja.</p></div>`;
}

// Pelaajat-sivu: valitun sarjan tulevien pelien uutiset peli kerrallaan
function aiPelitHtml(sarja, nyt) {
  const pelit = Object.values((aiData && aiData.pelit) || {}).filter(p => p.sarja === sarja && Date.parse(p.alkaa) > nyt)
    .sort((a, b) => Date.parse(a.alkaa) - Date.parse(b.alkaa));
  if (!pelit.length) return "";
  const jarjestys = ["varoittaa", "tukee", "ei kantaa"];
  const kortit = pelit.map(p => {
    const kaikki = Object.values(p.pelaajat || {}).sort((a, b) => jarjestys.indexOf(a.arvio) - jarjestys.indexOf(b.arvio));
    const loydot = kaikki.filter(l => l.teksti), muut = kaikki.filter(l => !l.teksti && (l.selitys || []).length);
    const rivi = l => `<li><b class="${(AI_KANNAT[l.arvio] || [""])[0]}">${suojaa(l.nimi)}</b>: ${[l.teksti, ...(l.selitys || [])].filter(Boolean).map(suojaa).join(" ")}${
      l.teksti ? ` <small>${aiLahde(l)}</small>` : ""}</li>`;
    const pelaajat = loydot.map(rivi).join("");
    const yleiset = aiPelinUutiset(p);
    return avattavaKortti(`${suojaa(p.koti)} – ${suojaa(p.vieras)}`, `${suojaa(aikaTekstina(p.alkaa))}${loydot.length ? ` · uutta ${loydot.length} pelaajasta` : ""}`,
      `<div class="ai-arvio">${yleiset ? `<p class="miksi-otsikko">Koko peli</p><ul class="miksi-lista">${yleiset}</ul>` : ""}
        ${pelaajat ? `<p class="miksi-otsikko">Uutta näistä pelaajista</p><ul class="miksi-lista">${pelaajat}</ul>` : ""}
        ${yleiset || pelaajat ? "" : "<p>Tuoreita uutisia ei löytynyt.</p>"}
        ${muut.length ? `<p class="miksi-otsikko">Ei uutta, selitys tilastoista</p><ul class="miksi-lista">${muut.map(rivi).join("")}</ul>` : ""}
        <p class="tiedot">${suojaa(aiData.tekija || "Tekoäly")}, ${suojaa(aikaTekstina(p.aika))}. Tarkista lähde ennen vetoa.</p></div>`);
  }).join("");
  return `<div class="vetolista-osa"><h3>🤖 Pelien uutiset <span class="lukumaara">${pelit.length}</span></h3>
    <p class="selite">Tekoäly etsi poissaolot, ketjut ja maalivahdit ja selitti jokaisen pelaajan, jonka osuma on yli 25 %. Vihreä nimi = hyvä
      uutinen, oranssi = huono.</p>${kortit}</div>`;
}

let aiPelitNakyvissa = "";     // sama sisältö piirretään vain kerran, jotta avattu peli ei sulkeudu kertoimien päivittyessä
function naytaAiPelit() {
  const kohde = document.getElementById("pelaaja-uutiset");
  const html = aiPelitHtml(pelaajaValinnat.sarja, Date.now());
  if (kohde && html !== aiPelitNakyvissa) kohde.innerHTML = aiPelitNakyvissa = html;
}

// Yhdistelmän arvio pelaajien arvioista: yksikin varoitus koskee koko lappua
function aiYhteenveto(osat) {
  const arviot = osat.map(o => [o.pelaaja.nimi, aiArvio(pelaajavedonTunnus(o.ottelu, o.pelaaja, o.avain))]);
  const nimet = kanta => arviot.filter(([, a]) => a && a.arvio === kanta).map(([nimi]) => suojaa(nimi)).join(", ");
  if (nimet("varoittaa")) return `<p class="ai-rivi miinus">🤖 Tekoäly varoittaa: ${nimet("varoittaa")}. Avaa perustelut ennen vetoa.</p>`;
  if (nimet("tukee")) return `<p class="ai-rivi">🤖 Tekoäly löysi tukea: ${nimet("tukee")}.</p>`;
  return arviot.every(([, a]) => a) ? `<p class="ai-rivi">🤖 Tekoäly ei löytänyt uutisista estettä.</p>` : "";
}

// Tulokset-sivu: tekoälyn arvio malleista niiden omien tulosten perusteella
function aiMalliHtml() {
  const m = aiData && aiData.malli;
  if (!m) return "";
  return avattavaKortti("🤖 Tekoälyn arvio malleista", (m.neuvo || []).slice(0, 1).map(suojaa).join(""),
    `<div class="vk-miksi">${perustelulista("Hyvää", m.hyvaa || [])}${perustelulista("Heikkoa", m.heikkoa || [])}${perustelulista("Muista tämä", m.neuvo || [])}
      <p class="tiedot">${suojaa(aiData.tekija || "Tekoäly")}, ${suojaa(aikaTekstina(m.aika))}. Perustuu vain alla oleviin tuloksiin.</p></div>`);
}

// Yksi veto korttina: osuma, pelaaja, kerroin ja value. Painallus avaa perustelut
function vihjeRivi(v) {
  const vastus = v.pelaaja.joukkue === v.ottelu.koti ? v.ottelu.vieras : v.ottelu.koti;
  const nousija = v.pelaaja.nousija ? ` <span class="nousija" title="Pelaa paremmin kuin ennen tätä kautta">▲</span>` : "";
  const ristiriita = v.markkina !== null && v.malli - v.markkina > VIHJE_RISTIRIITA
    ? ` <span title="Malli on selvästi yhtiön arviota korkeammalla: tarkista kokoonpano ja uutiset">⚠</span>` : "";
  const a = analysoiKohde(v.ottelu, v.pelaaja, v.avain, v.kerroin, v.lahde);
  return `
    <li class="vetokortti">
      <details>
        <summary>
          ${rengas(v.tn, v.sidottu ? "" : "malli")}
          <span class="vk-keski"><b>${suojaa(v.pelaaja.nimi)}${nousija}${ristiriita}</b><span>${VETOTYYPIT[v.avain]}</span>
            <small>${suojaa(v.pelaaja.joukkue)}, vastassa ${suojaa(vastus)}<br>${suojaa(aikaTekstina(v.ottelu.alkaa))}${v.ottelu.kokoonpano ? "" : " · kokoonpano arvattu"}</small></span>
          <span class="vk-oikea"><b>${desimaali(v.kerroin, 2)}</b><small>${suojaa(v.lahde)}</small><span class="vihje-value plus">${prosenttina(v.value)}</span>${aiMerkki(pelaajavedonTunnus(v.ottelu, v.pelaaja, v.avain))}</span>
        </summary>
        <div class="vk-miksi">
          ${miksiTeksti(v.tn, v.kerroin)}
          ${perustelulista("Hyvää", a.plussat)}${perustelulista("Voi mennä pieleen", a.riskit)}
          ${aiLaatikko(pelaajavedonTunnus(v.ottelu, v.pelaaja, v.avain))}
          <p class="tiedot">Malli ${tnTekstina(v.malli)}${v.markkina === null ? ", markkinan arviota ei ole" : ` · markkina ${tnTekstina(v.markkina)}`} · pelaa, jos kerroin on yli ${rajakerroinTekstina(v.tn)}</p>
          <button type="button" class="pieni-nappi vihjerivi" data-avain="${suojaa(v.ottelu.avain)}" data-id="${suojaa(v.pelaaja.id)}" data-tyyppi="${v.avain}">Näytä taulukossa ja tallenna veto</button>
        </div>
      </details>
    </li>`;
}

// "la 26.12. klo 17.00" Suomen aikaa
function aikaTekstina(aika) {
  return new Date(aika).toLocaleDateString("fi-FI", { weekday: "short", day: "numeric", month: "numeric", timeZone: "Europe/Helsinki" }) +
    " klo " + kelloSuomeksi(aika);
}

// Yksi vihjelista: 5 parasta, loput napin takana
const USEIN_RAJA = 0.4;       // "Osuvat usein" -listan alaraja: vähintään 4 vetoa kymmenestä osuu

function vihjelistaKortti(luokka, otsikko, lause, selite, vihjeet) {
  const kaikki = pelaajaValinnat.kaikki[luokka];
  const nakyvat = kaikki ? vihjeet : vihjeet.slice(0, VIHJEITA_LISTASSA);
  const nappi = vihjeet.length > VIHJEITA_LISTASSA
    ? `<button type="button" class="pieni-nappi nayta-kaikki" data-luokka="${luokka}">${kaikki
      ? "Näytä vain " + VIHJEITA_LISTASSA + " parasta" : "Näytä kaikki (" + vihjeet.length + ")"}</button>`
    : "";
  return `
    <div class="vetolista-osa ${luokka}">
      <h3>${otsikko} <span class="lukumaara">${vihjeet.length}</span></h3>
      <p class="selite">${lause}</p>
      ${vihjeet.length ? `<ul class="vetokortit">${nakyvat.map(vihjeRivi).join("")}</ul>` : `<p class="tyhja-osa">Ei vetoja juuri nyt.</p>`}
      ${nappi}
      ${selite}
    </div>`;
}

function nhlArviot() {
  const ottelut = (pelaajaData.ennusteet.ottelut || []).filter(vihjeOttelu);
  const rivit = ["pisteet_1", "maalit_1", "syotot_1", "laukaukset_3", "yvpisteet_1"].map(avain => {
    const ehdokkaat = ottelut.flatMap(o => (o.pelaajat || [])
      .filter(p => !onPoissaolo(p) && p.tn[avain] > 0 && p.tn[avain] <= 1)
      .map(p => ({ o, p, tn: p.tn[avain] })));
    const paras = ehdokkaat.sort((a, b) => b.tn - a.tn)[0];
    if (!paras) return "";
    const { o, p, tn } = paras;
    return `<li class="vihjerivi" data-avain="${suojaa(o.avain)}" data-id="${suojaa(p.id)}" data-tyyppi="${avain}">
      <div class="vihje-ylarivi"><span class="vihje-nimi">${suojaa(p.nimi)} · ${VETOTYYPIT[avain]}</span>
      <span class="vihje-value">${tnTekstina(tn)}</span></div>
      <div class="tiedot">${suojaa(ottelunNimi(o))} · mallin rajakerroin ${rajakerroinTekstina(tn)}</div></li>`;
  }).join("");
  return rivit ? `<div class="peli-kortti"><h2>Mallin korkeimmat osuma-arviot</h2>
    <p class="selite">Yksi pelaaja per vetotyyppi. Arviot perustuvat pelkkään malliin. Ylikerroin edellyttää vertailua tarjottuun hintaan.</p>
    <ul class="vihjelista">${rivit}</ul></div>` : "";
}

function naytaVihjeet() {
  const kohde = document.getElementById("pelaaja-vihjeet");
  if (!kohde || !pelaajaData.ennusteet) return;
  naytaAiPelit();

  const viesti = teksti => { kohde.innerHTML = `<div class="viestikortti">${teksti}</div>`; };
  if (!(pelaajaData.ennusteet.ottelut || []).some(o => vihjeOttelu(o) || (onEnnakko(o) && !onAlkanut(o)))) {
    return viesti(onNhl() ? "Ei tulevia NHL-pelejä, joille olisi arvioita." : "Ei tulevia Liigan pelejä, joille olisi arvioita.");
  }
  if (!onNhl() && pelaajaData.kambiTila === "haetaan") return viesti("Haetaan kertoimia…");
  if (!onNhl() && pelaajaData.kambiTila === "virhe") return viesti("Kertoimia ei saatu. Yritä hetken päästä uudelleen.");

  const vihjeet = laskeVihjeet(true);
  const rajat = VIHJE_TYYPIT.map(a => `${VETOTYYPIT[a]} ${Math.round(VARMA_RAJA[a] * 100)} %`).join(", ");
  const yhteinen = `Kerroin on paras yhtiöistä Unibet, Veikkaus, EpicBet ja Coolbet tai itse kirjoittamasi.
    Osuma yhdistää mallin ja Unibetin arvion (${Math.round(markkinaPaino() * 100)} % Unibet).
    ⚠ = malli on yli ${Math.round(VIHJE_RISTIRIITA * 100)} %-yks. Unibetin arviota korkeammalla: tarkista kokoonpano ja uutiset. ▲ = nousija.`;
  const tila = { haetaan: "Haetaan kertoimia…", virhe: "Unibetin haku epäonnistui.", pois: "Automaattihaku on pois käytöstä." };
  const arvattu = vihjeet.some(v => !v.ottelu.kokoonpano);
  const huomiot = [arvattu ? "Kokoonpano on arvattu edellisestä pelistä. Noin 1/12 pelaajista ei pelaa seuraavaa peliä, joten tarkista kokoonpano ennen vetoa." : "",
    onNhl() ? tila[pelaajaData.kambiTila] || "" : ""].filter(Boolean);
  const vahvat = vihjeet.filter(v => v.sidottu);
  const tyhja = vihjeet.length ? "" : `<div class="viestikortti"><b>Ei vetoja juuri nyt.</b> Yhtiöt julkaisevat ${onNhl() ? "NHL:n pelaajavedot yleensä pelipäivänä"
    : "Liigan pelaajavedot yleensä 1–2 päivää ennen peliä"}. Parhaat ilmestyvät tähän itsestään.</div>`;
  kohde.innerHTML = tyhja + (huomiot.length ? `<p class="ennakko-varoitus">⚠ ${huomiot.join(" ")}</p>` : "") +
    vihjelistaKortti("varma", "✅ Osuvat usein", `Vähintään ${USEIN_RAJA * 10} kymmenestä osuu, ja kerroin on hyvä.`, ohje(`Osuma on vähintään ${USEIN_RAJA * 100} %
      ja value vähintään +${Math.round(VARMA_MIN_VALUE * 100)} %. ${yhteinen}`), vahvat.filter(v => v.tn >= USEIN_RAJA)) +
    vihjelistaKortti("iso", "🎯 Isot kertoimet", "Osuvat harvemmin mutta maksavat enemmän. Pelaa pienellä panoksella.", ohje(`Osuma on ${Math.round(ISO_MIN_TN * 100)}–${USEIN_RAJA * 100} %. Value on vähintään
      +${Math.round(VARMA_MIN_VALUE * 100)} %, mutta vähintään +${Math.round(ISO_MIN_VALUE * 100)} %, jos osuma jää alle vetotyypin rajan (${rajat}${onNhl() ? ", muut 35 %" : ""}):
      pitkissä kertoimissa pienikin virhe näyttää isolta valuelta. ${yhteinen}`), vahvat.filter(v => v.tn < USEIN_RAJA)) +
    vihjelistaKortti("epavarma", "❓ Epävarmat", "Unibetin vertailuhinta puuttuu, joten value on vain mallin arvio. Tällainen value ei ole aiemmin toteutunut.",
      "", vihjeet.filter(v => !v.sidottu)) +
    (onNhl() && !vihjeet.length ? nhlArviot() : "");
}

// ---------- Näkymä: Tarkista nämä (muiden yhtiöiden kertoimet käsin) ----------

// Pelaajat, joiden kannattaa katsoa kerroin muilta yhtiöiltä (Epicbet, Veikkaus,
// Coolbet ym.): paras tiedossa oleva kerroin on vain vähän mallin rajan alla, tai
// pelaaja on nousija. Jo vihjeiksi kelpaavat vetotyypit jätetään pois.
function laskeTarkistettavat() {
  const ehdokkaat = [];
  for (const ottelu of pelaajaData.ennusteet.ottelut || []) {
    if (!ottelu.kokoonpano || onAlkanut(ottelu)) continue;
    for (const pelaaja of ottelu.pelaajat || []) {
      let paras = null;              // lähimpänä rajaa oleva vetotyyppi
      let vihjeita = 0;
      for (const avain of VIHJE_TYYPIT) {
        const kerroin = pelaajanKerroin(ottelu, pelaaja, avain);
        const tn = pelaajanTn(ottelu, pelaaja, avain).tn;
        if (!kerroin || typeof tn !== "number") continue;
        const value = tn * kerroin.kerroin - 1;
        const puuttuu = vaadittuValue(avain, tn) - value;     // paljonko valueta puuttuu vihjeestä
        if (puuttuu <= 0) {
          vihjeita += 1;              // tämä on jo vihjelistassa
        } else if (puuttuu <= TARKISTA_VALI && (!paras || puuttuu < paras.puuttuu)) {
          paras = { avain, kerroin: kerroin.kerroin, value, puuttuu };
        }
      }
      if (paras || (pelaaja.nousija && vihjeita < VIHJE_TYYPIT.length)) {
        ehdokkaat.push({ ottelu, pelaaja, paras });
      }
    }
  }
  // Lähimpänä rajaa ensin, pelkät nousijat (ei kerrointa lähellä rajaa) viimeisenä
  ehdokkaat.sort((a, b) => (a.paras ? a.paras.puuttuu : 1) - (b.paras ? b.paras.puuttuu : 1));
  return ehdokkaat.slice(0, TARKISTA_MAARA);
}

// "≥ 2,65": pienin kerroin, jolla veto nousee vihjelistaan (sama raja kuin vihjelistoissa)
function tavoitekerroin(tn, avain) {
  if (typeof tn !== "number" || tn <= 0) return "–";
  const tavoite = (1 + vaadittuValue(avain, tn)) / tn;
  if (!isFinite(tavoite)) return "–";
  return tavoite > 50 ? "–" : "≥ " + desimaali(tavoite, 2);
}

function naytaTarkistettavat() {
  const kohde = document.getElementById("pelaaja-tarkistettavat");
  if (!kohde || !pelaajaData.ennusteet) return;

  const otsikko = `<h3>🔎 Melkein valueta: katso kerroin muualta</h3>`;
  if (!(pelaajaData.ennusteet.ottelut || []).some(o => o.kokoonpano)) {
    kohde.innerHTML = "";             // ei kokoonpanoja: vihjelista kertoo jo syyn
    return;
  }
  if (pelaajaData.kambiTila === "haetaan") {
    kohde.innerHTML = `<div class="peli-kortti">${otsikko}<p class="selite">Haetaan kertoimia...</p></div>`;
    return;
  }

  const ehdokkaat = laskeTarkistettavat();
  const selite = ohje(`Näillä pelaajilla paras tiedossa oleva kerroin (Unibet tai itse syöttämäsi) on vain vähän
    mallin rajan alla, tai pelaaja on nousija (▲). Luvut ovat tavoitekertoimia: katso kerroin esim. Epicbetiltä,
    Veikkaukselta tai Coolbetilta, ja jos se on vähintään tavoitteen suuruinen, paina pelaajaa ja kirjoita kerroin
    taulukkoon, niin pelaaja nousee vihjelistaan. Korostettu = vetotyyppi, joka on lähimpänä rajaa.
    Veikkaus tarjoaa vain maali- ja syöttövetoja.`);
  if (ehdokkaat.length === 0) {
    kohde.innerHTML = `<div class="peli-kortti">${otsikko}<p class="selite">Ei tarkistettavia pelaajia tällä hetkellä.</p></div>`;
    return;
  }

  const rivit = ehdokkaat.map(e => {
    const nousija = e.pelaaja.nousija
      ? ` <span class="nousija">▲ +${Math.round(e.pelaaja.nousija.nosto * 100)} %</span>` : "";
    const unibet = e.paras
      ? `${VETOTYYPIT[e.paras.avain]} ${desimaali(e.paras.kerroin, 2)}` : "–";
    const tyyppi = e.paras ? e.paras.avain : "pisteet_1";
    // Tavoitekertoimet "siruina": lähimpänä rajaa oleva vetotyyppi korostettuna
    const tavoitteet = VIHJE_TYYPIT.map(avain =>
      `<span class="tavoite${e.paras && e.paras.avain === avain ? " valittu" : ""}">${VETOTYYPIT[avain]} ${tavoitekerroin(pelaajanTn(e.ottelu, e.pelaaja, avain).tn, avain)}</span>`
    ).join("");
    return `
      <li class="vihjerivi" data-avain="${suojaa(e.ottelu.avain)}" data-id="${suojaa(e.pelaaja.id)}" data-tyyppi="${tyyppi}">
        <div class="vihje-ylarivi">
          <span class="vihje-nimi">${suojaa(e.pelaaja.nimi)}${nousija}</span>
          <span class="tiedot">${suojaa(e.pelaaja.joukkue)} · nyt ${unibet}</span>
        </div>
        <div class="tavoitteet">${tavoitteet}</div>
      </li>`;
  }).join("");

  kohde.innerHTML = `
    <div class="peli-kortti">
      ${otsikko}
      ${selite}
      <ul class="vihjelista">${rivit}</ul>
    </div>`;
}

// Rivin painallus (vihje tai tarkistettava): valitaan sen ottelu ja vetotyyppi ja
// vieritetään pelaajan riville taulukossa
function siirryPelaajaan(rivi) {
  if (pelaajaData.ennusteet.ottelut.some(o => o.avain === rivi.dataset.avain && onEnnakko(o))) {
    pelaajaValinnat.auki.add(rivi.dataset.avain);
    Object.assign(pelaajaValinnat.ennakko, { vetotyyppi: rivi.dataset.tyyppi,
      ottelu: "", haku: "", minValue: "", minTn: "", kerroin: "", varoitukset: "" });
    naytaEnnakko();
    naytaOsio("pelaajat", "kaikki");
    const kohde = document.querySelector(`#pelaaja-ennakko tr[data-avain="${CSS.escape(rivi.dataset.avain)}"][data-id="${CSS.escape(rivi.dataset.id)}"]`);
    if (kohde) {
      kohde.closest("details").open = true;
      kohde.scrollIntoView({ behavior: "smooth", block: "center" });
      kohde.classList.add("korostus");
    }
    return;
  }
  pelaajaValinnat.auki.add(rivi.dataset.avain);
  if (onNhl()) {
    pelaajaValinnat.nimi = document.getElementById("nhl-nimi").value = "";
    pelaajaValinnat.negatiiviset = document.getElementById("nhl-miinus").checked = false;
  }
  pelaajaValinnat.ottelu = rivi.dataset.avain;
  pelaajaValinnat.vetotyyppi = rivi.dataset.tyyppi;
  pelaajaValinnat.vainNousijat = false;
  document.getElementById("valitse-ottelu").value = pelaajaValinnat.ottelu;
  document.getElementById("valitse-vetotyyppi").value = pelaajaValinnat.vetotyyppi;
  document.getElementById("vain-nousijat").checked = false;
  naytaOttelut();
  naytaOsio("pelaajat", "kaikki");
  const kohde = document.querySelector(`#pelaaja-ottelut tr[data-id="${CSS.escape(rivi.dataset.id)}"]`);
  if (kohde) {
    kohde.scrollIntoView({ behavior: "smooth", block: "center" });
    kohde.classList.add("korostus");
  }
}

function kytkeVihjeet() {
  document.getElementById("pelaaja-vihjeet").addEventListener("click", tapahtuma => {
    if (tapahtuma.target.classList.contains("nayta-kaikki")) {
      const luokka = tapahtuma.target.dataset.luokka;
      pelaajaValinnat.kaikki[luokka] = !pelaajaValinnat.kaikki[luokka];
      naytaVihjeet();
      return;
    }
    const rivi = tapahtuma.target.closest(".vihjerivi");
    if (rivi) siirryPelaajaan(rivi);
  });
  document.getElementById("pelaaja-tarkistettavat").addEventListener("click", tapahtuma => {
    const rivi = tapahtuma.target.closest(".vihjerivi");
    if (rivi) siirryPelaajaan(rivi);
  });
}

// ---------- Muiden yhtiöiden kertoimet: Veikkaus, EpicBet ja Coolbet ----------
// Kaikki kertoimet muodossa {kerroin, markkina}: markkina = yhtiön reilu tn (vain kaksipuolisissa
// vedoissa, eli Kambi ja Coolbet). Yhden yhtiön virhe ei estä muita.

async function haeJson(osoite, asetukset) {
  const vastaus = await fetch(osoite, Object.assign({ cache: "no-store" }, asetukset || {}));
  if (!vastaus.ok) throw new Error("HTTP " + vastaus.status);
  return vastaus.json();
}

// Kuinka monta kerrointa yhtiöllä on (kaikki ottelut, pelaajat ja vetotyypit)
function kertoimiaYhteensa(kartta) {
  let n = 0;
  for (const ottelu of Object.values(kartta || {})) {
    for (const pelaaja of Object.values(ottelu || {})) n += Object.keys(pelaaja).length;
  }
  return n;
}

// Valitun sarjan ottelu, joka vastaa yhtiön ottelua (joukkueet ja alkamisaika ±3 h)
function etsiLiigaOttelu(koti, vieras, alkaa) {
  const aika = new Date(alkaa).getTime();
  // ennusteet puuttuu, jos sarja vaihdettiin haun aikana
  return ((pelaajaData.ennusteet || {}).ottelut || []).find(o =>
    samaJoukkue(o.koti, koti) && samaJoukkue(o.vieras, vieras) &&
    Math.abs(new Date(o.alkaa).getTime() - aika) < ALKU_ERO_MS) || null;
}

// --- Veikkaus (avoin rajapinta, sama jäsennys kuin pelaajakertoimet.py) ---
function veikkausVedot(markkinat) {
  const tulos = {};
  for (const m of markkinat || []) {
    const koodi = m.groupCode || "";
    const nimi = m.name || "";
    if (onNhl() && (!m.active || !m.displayed || m.resulted ||
        !/\((sis\.?\s*ja|sisältää jatkoajan)\)$/i.test(nimi) ||
        /erä|ylivoima|voittolaukaus|varsinainen/i.test(nimi))) continue;
    if (koodi.endsWith("_1ST_PERIOD") || koodi.startsWith("GOALSCORER_") || /varsinai/i.test(nimi)) continue;
    for (const v of m.outcomes || []) {
      const hinta = v.prices && v.prices[0] && Number(v.prices[0].decimal);
      if (!hinta || (onNhl() && (!v.active || !v.displayed || v.resulted || !Number.isFinite(hinta) || hinta <= 1))) continue;
      let tyyppi, pelaaja, raja;
      if (koodi === "PLAYER_TOTAL_POINTS_UNDEFINED" || koodi === "PLAYER_TOTAL_ASSISTS_UNDEFINED") {
        // "<Pelaaja> Tehopisteet yhteensä (...)", vaihtoehdot "1+" ja "2+"
        tyyppi = koodi === "PLAYER_TOTAL_POINTS_UNDEFINED" ? "pisteet" : "syotot";
        pelaaja = nimi.split(tyyppi === "pisteet" ? " Tehopisteet" : " Syöttöpisteet")[0];
        raja = (v.name || "").match(/^(\d)\+/);
      } else if (koodi === "PLAYER_TOTAL_GOALS") {
        // "Pelaaja 1+ maalia (sis. JA)", vaihtoehdon nimi = pelaaja
        tyyppi = "maalit";
        pelaaja = v.name || "";
        raja = nimi.match(/(?:^|\s)(\d)\+/);
      } else {
        continue;
      }
      if (!raja || !pelaaja) continue;
      if (onNhl() && (tyyppi === "maalit"
        ? !/^Pelaaja \d\+ maalia? \(/i.test(nimi)
        : !/^\d\+$/.test(v.name) || !/ (teho|syöttö)pisteet yhteensä \(/i.test(nimi))) continue;
      const avain = tyyppi + "_" + raja[1];
      if (!pelaajavetoTyypit().includes(avain)) continue;
      const n = vertailunimi(pelaaja);
      (tulos[n] = tulos[n] || {})[avain] = { kerroin: hinta, markkina: null };
    }
  }
  return tulos;
}

async function paivitaVeikkaus() {
  const y = pelaajaData.muut.Veikkaus;
  const lista = await haeJson(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=" + SARJAT[pelaajaValinnat.sarja].veikkaus +
    "&eventSortsIncluded=MTCH&orderEventsBy=startTime&excludeExpiredMarkets=true" +
    "&excludeResultedEvents=true&channel=I&lang=fi-FI");
  const tapahtumat = (lista.data && lista.data.events) || [];
  await Promise.all(tapahtumat.map(async t => {
    const osat = (t.name || "").split(" - ");
    const ottelu = osat.length === 2 ? etsiLiigaOttelu(osat[0], osat[1], t.startTime) : null;
    if (!ottelu) return;
    try {
      const data = await haeJson(VEIKKAUS_OSOITE + "events-by-ids?eventIds=" + t.id +
        "&includeChildMarkets=true&channel=I&lang=fi-FI");
      const tapahtuma = data.data && data.data.events && data.data.events[0];
      if (tapahtuma) y.kertoimet[ottelu.avain] = veikkausVedot(tapahtuma.markets);
    } catch (virhe) {
      console.warn("Veikkaus", t.name, virhe.message);
    }
  }));
}

// --- EpicBet (vain selaimessa: CORS sallii tämän sivun, palvelimelta Cloudflare estää) ---
function epicbetOsoite(polku, syote) {
  return EPICBET_OSOITE + polku + "?input=" + encodeURIComponent(JSON.stringify(syote));
}

// Hyväksyttävät ryhmät vertailunimi-muodossa. Nimen perässä saa olla vain sanoja, jotka eivät muuta vetoa
// (EPICBET_LISASANAT) tai raja, esim. "(sis. jatkoaika)" tai ": 1+". Muu lisäsana ("1. erä", "varsinainen peliaika") tarkoittaa
// eri vetoa. Uusi nimi lisätään vasta, kun sen merkitys on tarkistettu sivustolta.
// Laukauksista (vain NHL) kelpaa vain nimi, joka kertoo laukauksen menneen maalia kohti: pelkkä "laukaukset" voi
// sisältää ohi menneet ja blokatut.
const EPICBET_MARKKINAT = { "pelaajan maalit": "maalit", "pelaajan pisteet": "pisteet", "pelaajan syotot": "syotot",
  "pelaajan laukaukset maalia kohti": "laukaukset", "pelaajan laukaukset maalia kohden": "laukaukset",
  "pelaajan laukaukset kohti maalia": "laukaukset", "pelaajan laukaukset maaliin": "laukaukset",
  "pelaajan ylivoimapisteet": "yvpisteet" };
// Samat nimet kelpaavat Coolbetissä, myös ilman "Pelaajan"-sanaa (coolbetVetotyyppi)
const EPICBET_LISASANAT = new Set(["yli", "alle", "yhteensa", "sis", "sisaltaa", "sisaltaen", "mukaan", "lukien", "ja",
  "jatkoaika", "jatkoajan"]);

function epicbetMarkkina(ryhma) {
  // EpicBetin oikea nimi 26.12.2026: "Pelaajan Maalit: 1+". Raja (1+ tai 0,5) saa olla nimessä, mutta se luetaan aina
  // markkinan omasta kentästä (line 0.5 = 1+).
  const nimi = vertailunimi((ryhma || "").replace(/\d+[.,]5(?!\d)|\d+\+/g, " "));
  const alku = Object.keys(EPICBET_MARKKINAT).find(a => nimi === a || nimi.startsWith(a + " "));
  if (!alku) return null;
  const loput = nimi.slice(alku.length).split(" ").filter(Boolean);
  return loput.every(sana => EPICBET_LISASANAT.has(sana)) ? EPICBET_MARKKINAT[alku] : null;
}

// Ryhmän nimi + raja (0,5 = 1+)
function epicbetVetotyyppi(ryhma, raja) {
  const tyyppi = epicbetMarkkina(ryhma);
  if (!tyyppi || Number(raja) % 1 !== 0.5) return null;      // kokonaisluku voi palauttaa panoksen
  const avain = tyyppi + "_" + (Number(raja) + 0.5);
  return pelaajavetoTyypit().includes(avain) ? avain : null;
}

// Kertoimet markkinoille. Rajapinnan syötteeksi kokeillaan ensin pelkkää id-listaa.
async function haeEpicbetKertoimet(idt) {
  let syy = "vastauksen muoto on muuttunut";
  for (const syote of [idt, { marketIds: idt }]) {
    try {
      const data = await haeJson(epicbetOsoite("sport-odds/activeOdds.getPreMatchByMarketIds", syote));
      const lista = data.result && data.result.data;
      if (Array.isArray(lista)) return lista;
    } catch (virhe) {
      syy = virhe.message;                       // kokeillaan seuraavaa syötemuotoa
    }
  }
  throw new Error("kertoimien haku epäonnistui: " + syy);
}

async function haeEpicbetOttelut(sarjanumero) {
  const lista = await haeJson(epicbetOsoite("sport-base/match.getFoByLeague", {
    country: "FI", hasStream: false, isBetaEnabled: false, language: "fi",
    leagueCategoryId: sarjanumero, limit: EPICBET_RAJA, period: "all",
  }));
  const ottelut = lista.result && lista.result.data && lista.result.data.matches;
  if (!Array.isArray(ottelut)) throw new Error("ottelulistan muoto on muuttunut");
  // "2026-12-26 15:00:00+00" -> "2026-12-26T15:00:00+00:00": Safari (iPhone) ei välttämättä lue ensimmäistä
  return ottelut.map(m => ({ ...m, startDate: String(m.startDate || "").replace(/^(\S+) (\S+)$/, "$1T$2").replace(/([+-]\d\d)$/,
    (vyohyke, _, kohta, koko) => koko.includes("T") ? vyohyke + ":00" : vyohyke) }));
}

// Kirjanmerkin lukemat sarjanumerot: tallennetaan se, jonka ottelut ovat NHL-otteluita. Palauttaa numeron.
async function opiEpicbetSarja(numerot) {
  if (!onNhl()) throw new Error("Valitse ensin sarjaksi NHL. Liigan numero on jo tiedossa.");
  const kelpaavat = [...new Set(numerot.map(Number))].filter(n => Number.isInteger(n) && n > 0).slice(0, 5);
  let hakuvirhe = "";
  for (const numero of kelpaavat) {
    let ottelut = [];
    try {
      ottelut = await haeEpicbetOttelut(numero);
    } catch (virhe) {
      hakuvirhe = virhe.message;
      console.warn("EpicBet", numero, virhe.message);
    }
    if (ottelut.some(m => etsiLiigaOttelu(m.homeTeamName, m.awayTeamName, m.startDate) ||
        [m.homeTeamName, m.awayTeamName].some(nimi => NHL_TUNNUSNIMET.test(vertailunimi(nimi))))) {
      kirjoitaMuisti(EPICBET_AVAIN + "NHL", String(numero));
      return numero;
    }
  }
  if (hakuvirhe) throw new Error("EpicBet ei vastannut (" + hakuvirhe + "). Yritä hetken päästä uudelleen.");
  throw new Error("EpicBetin NHL-otteluita ei löytynyt. Avaa epicbet.com:ssa NHL:n ottelulista ja paina kirjanmerkkiä uudelleen.");
}

async function paivitaEpicBet() {
  const y = pelaajaData.muut.EpicBet;
  const kaikki = await haeEpicbetOttelut(epicbetSarja(pelaajaValinnat.sarja));
  const ottelut = kaikki.filter(m => !(Date.parse(m.startDate) <= Date.now()));       // alkanut ottelu voi jäädä listalle
  const ohitetut = new Set();
  const tuntemattomat = [];
  const epaonnistuneet = [];
  const tilat = new Set();                       // hintojen tilat, jos yksikään ei ole avoinna
  const maara = { tasmasi: 0, haettu: 0, vetoja: 0, joukkuevetoja: 0, tunnistettu: 0, hintoja: 0 };
  const pelaajia = { yhtiolla: 0, ennusteissa: 0, puuttuvat: [] };
  const nayte = { ottelu: ottelut[0] };          // EpicBetin vastaus vianetsintään, jos hintoja ei tule
  let viimeVirhe = "";
  for (const m of ottelut) {
    const ottelu = etsiLiigaOttelu(m.homeTeamName, m.awayTeamName, m.startDate);
    if (!ottelu && onNhl() && Date.parse(m.startDate) < Date.now() + 48 * 3600000) {
      tuntemattomat.push(m.homeTeamName + " – " + m.awayTeamName);
    }
    if (!ottelu) continue;
    maara.tasmasi++;
    // Pian alkavan ottelun vedot kysytään, vaikka lista väittäisi, ettei niitä ole
    if (!m.hasPlayersMarkets && Date.parse(m.startDate) > Date.now() + EPICBET_KYSY_H * 3600000) continue;
    try {
      const data = await haeJson(epicbetOsoite("sport-base/match.getSidebets",
        { country: "FI", language: "fi", marketType: "players", matchId: m.id }));
      const markkinat = [];
      for (const ryhma of (data.result && data.result.data && data.result.data.marketGroups) || []) {
        // Ennen pelaajavetojen avaamista EpicBet vastaa samaan kyselyyn joukkuevedoilla (käyttäjän viesti 27.12.2026)
        if (!/pelaaja/i.test(ryhma.name || "") && !(ryhma.markets || []).some(mk => mk.playerName)) {
          maara.joukkuevetoja += (ryhma.markets || []).length;
          continue;
        }
        if (!epicbetMarkkina(ryhma.name)) ohitetut.add(ryhma.name);
        maara.vetoja += (ryhma.markets || []).length;
        if (!nayte.ryhma || (!epicbetMarkkina(nayte.ryhma.name) && epicbetMarkkina(ryhma.name))) {
          nayte.ryhma = { ...ryhma, markets: (ryhma.markets || []).slice(0, 2) };
        }
        for (const mk of ryhma.markets || []) {
          const avain = epicbetVetotyyppi(ryhma.name, mk.line);
          if (!avain || !mk.playerName || !mk.outcomes || !mk.outcomes[0]) continue;
          markkinat.push({ markkina: mk.id, vaihtoehto: String(mk.outcomes[0].id),
                           nimi: vertailunimi(mk.playerName), avain: avain });
        }
      }
      maara.tunnistettu += markkinat.length;
      const hinnat = {};
      for (let i = 0; i < markkinat.length; i += EPICBET_ERA) {
        const rivit = await haeEpicbetKertoimet(markkinat.slice(i, i + EPICBET_ERA).map(x => x.markkina));
        nayte.hinta = nayte.hinta || rivit[0];
        for (const r of rivit) {
          tilat.add(String(r.status));
          if (r.status === "open" && Number(r.value) > 1) hinnat[String(r.outcomeId)] = Number(r.value);
        }
      }
      const tulos = {};
      for (const mk of markkinat) {
        if (!hinnat[mk.vaihtoehto]) continue;
        maara.hintoja++;
        (tulos[mk.nimi] = tulos[mk.nimi] || {})[mk.avain] =
          { kerroin: hinnat[mk.vaihtoehto], markkina: null, aika: new Date().toISOString() };
      }
      y.kertoimet[ottelu.avain] = tulos;
      maara.haettu++;
      const omat = new Set(ottelu.pelaajat.map(p => vertailunimi(p.nimi)));
      pelaajia.yhtiolla += Object.keys(tulos).length;
      pelaajia.ennusteissa += ottelu.pelaajat.filter(p => Object.keys(etsiPelaajanKertoimet(tulos, ottelu, p, "EpicBet")).length).length;
      pelaajia.puuttuvat.push(...Object.keys(tulos).filter(n => !omat.has(n)));
    } catch (virhe) {
      epaonnistuneet.push(m.homeTeamName + " – " + m.awayTeamName);
      viimeVirhe = virhe.message;
      console.warn("EpicBet", m.homeTeamName, m.awayTeamName, virhe.message);
    }
  }
  y.ohitetut = [...ohitetut];
  y.syy = maara.hintoja ? "" : epicbetSyy(ottelut, maara, y.ohitetut, [...tilat]);
  const eiAvattu = maara.tasmasi && !viimeVirhe && !maara.vetoja && (!maara.haettu || maara.joukkuevetoja);
  y.nayte = maara.hintoja || eiAvattu ? null : JSON.stringify({ yhtio: "EpicBet", maara, ohitetut: y.ohitetut, tilat: [...tilat], virhe: viimeVirhe, ...nayte })
    .slice(0, 6000);
  y.huomautus = [
    tuntemattomat.length ? "Joukkueet eivät täsmää: " + tuntemattomat.join(", ") + "." : "",
    pelaajia.ennusteissa < pelaajia.yhtiolla / 2 ? "Vain " + pelaajia.ennusteissa + " pelaajaa " + pelaajia.yhtiolla +
      ":stä löytyi ennusteista. Esim. " + pelaajia.puuttuvat.slice(0, 5).join(", ") + " puuttuu." : "",
    epaonnistuneet.length ? "Haku epäonnistui (" + viimeVirhe + "): " + epaonnistuneet.join(", ") + ". Päivitä sivu hetken päästä." : "",
    kaikki.length >= EPICBET_RAJA && onNhl() ? "Haku kattaa " + EPICBET_RAJA + " seuraavaa ottelua." : "",
  ].filter(Boolean).join(" ");
  if (ohitetut.size > 0) console.warn("EpicBetin ohitetut markkinat:", y.ohitetut.join("; "));
  if (epaonnistuneet.length && !maara.haettu) throw new Error("pelaajavetojen haku epäonnistui: " + viimeVirhe);
}

// Miksi EpicBetiltä ei tullut yhtään hintaa. Pelkkä "0 kerrointa" näytti onnistuneelta haulta.
function epicbetSyy(ottelut, maara, ohitetut, tilat) {
  if (!ottelut.length) return "EpicBetin ottelulista oli tyhjä";
  if (!maara.tasmasi) {
    return "EpicBetin otteluita " + ottelut.length + ", mutta yksikään ei ole ennusteissa (esim. " +
      ottelut[0].homeTeamName + " – " + ottelut[0].awayTeamName + ")";
  }
  if (!maara.haettu) return "EpicBet ei ole vielä avannut pelaajavetoja (" + maara.tasmasi + " ottelua)";
  if (!maara.vetoja && maara.joukkuevetoja) return "EpicBet ei ole vielä avannut pelaajavetoja, vain joukkuevedot (" + maara.tasmasi + " ottelua)";
  if (!maara.vetoja) return "EpicBet ei antanut pelaajavetoja, vaikka niitä kysyttiin " + maara.haettu + " otteluun";
  if (!maara.tunnistettu) {
    return "EpicBetillä on " + maara.vetoja + " pelaajavetoa, mutta sivu ei tunnista niitä" +
      (ohitetut.length ? " (nimet: " + ohitetut.join(", ") + ")" : "");
  }
  return "vetoja löytyi " + maara.tunnistettu + ", mutta avoimia hintoja ei" + (tilat.length ? " (tila: " + tilat.join(", ") + ")" : "");
}

// --- Coolbet (kirjanmerkki coolbet.com:ssa -> leikepöytä -> liitetään tänne) ---
// Kaksipuolisesta (yli + alle) parista reilu tn potenssimenetelmällä kuten Kambissa
function potenssiReilu(yli, alle) {
  if (!(yli > 1) || !(alle > 1)) return null;
  let a = 0.5, b = 3;
  for (let i = 0; i < 60; i++) {
    const k = (a + b) / 2;
    if ((1 / yli) ** k + (1 / alle) ** k > 1) a = k; else b = k;
  }
  const k = (a + b) / 2;
  return (1 / yli) ** k / ((1 / yli) ** k + (1 / alle) ** k);
}

// Coolbetin markkinan nimi + raja -> vetotyyppi. Samat säännöt kuin EpicBetissä: nimessä saa olla vain vaarattomia lisäsanoja.
// Raja (0,5 = 1+) luetaan omasta kentästä tai nimestä ("Yli/Alle 0.5", "1+"). Kokonaisluku voi palauttaa panoksen, joten se ohitetaan.
function coolbetVetotyyppi(markkina, raja, pelaaja) {
  // Coolbetin oikeat nimet 26.12.2026: "[player] Pisteet Yli/Alle 0.5" ja "Tekee / Ei tee maalia: [player] "
  const teksti = String(markkina || "").replace(/\[player\]/gi, " ");
  let nimi = vertailunimi(teksti.replace(/\d+[.,]5(?!\d)|\d+\+/g, " "));
  const alku = vertailunimi(pelaaja) + " ";
  if (nimi.startsWith(alku)) nimi = nimi.slice(alku.length);        // "Matti Meikäläinen Pisteet Yli/Alle 0.5"
  if (nimi === "tekee ei tee maalia") return "maalit_1";
  const tyyppi = epicbetMarkkina((nimi.startsWith("pelaajan ") ? nimi : "pelaajan " + nimi)
    .replace(/^pelaajan syottopisteet(?= |$)/, "pelaajan syotot"));
  const desimaali = teksti.match(/(\d+)[.,]5(?!\d)/);
  const plus = teksti.match(/(\d+)\+/);
  const maara = raja !== null && raja !== "" && Number(raja) % 1 === 0.5 ? Number(raja) + 0.5
    : desimaali ? Number(desimaali[1]) + 1 : plus ? Number(plus[1]) : null;
  const avain = tyyppi + "_" + maara;
  return tyyppi && maara && pelaajavetoTyypit().includes(avain) ? avain : null;
}

// Vaihtoehdot [[puoli, kerroin], ...] -> {yli, alle}. Ainoa vaihtoehto on yli-puoli ("1+"), ellei nimi kerro muuta.
function coolbetPuolet(vaihtoehdot) {
  const etsi = lauseke => (vaihtoehdot.find(([nimi, kerroin]) => kerroin > 1 && lauseke.test(nimi)) || [])[1] || null;
  const alle = etsi(/^(under|no$|ei$|alle)/i);
  return { yli: etsi(/^(over|yes|kyll|yli)/i) || (vaihtoehdot.length === 1 && !alle ? vaihtoehdot[0][1] : null), alle };
}

// Kirjanmerkki avaa tämän sivun ja antaa hinnat osoitteen lopussa (#coolbet=...). Selain ei lähetä sitä osaa palvelimelle.
// Näin kopiointia ja liittämistä ei tarvita, ja sama toimii puhelimessa. "z" = pakattu (gzip), "t" = pelkkä teksti.
const SIIRTO = "#coolbet=";
const SIIRTO_MAX = 4e6;               // merkkejä: isompi ei ole kirjanmerkin tekemä
let siirtoValmis = null;              // hinnat luetaan muistista vasta, kun siirto on purettu
let siirtoViesti = null;              // { teksti, virhe } Kertoimet-välilehdelle

async function puraSiirto(osa) {
  if (osa.length > SIIRTO_MAX) throw new Error("Tieto on liian suuri.");
  const merkit = atob(osa.slice(1).replace(/-/g, "+").replace(/_/g, "/"));
  const tavut = Uint8Array.from(merkit, m => m.charCodeAt(0));
  if (osa[0] === "t") return new TextDecoder().decode(tavut);
  if (osa[0] !== "z") throw new Error("Tuntematon muoto.");
  return new Response(new Blob([tavut]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
}

// Ottaa hinnat osoitteesta ja siistii osoitteen heti, jotta sivun päivitys tai kirjanmerkki ei tuo vanhoja hintoja takaisin
function vastaanotaSiirto() {
  if (!location.hash.startsWith(SIIRTO)) return;
  const osa = location.hash.slice(SIIRTO.length);
  history.replaceState(null, "", location.pathname + location.search + "#pelaajat");
  siirtoValmis = puraSiirto(osa).then(teksti => {
    const data = tarkistaCoolbet(teksti);
    kirjoitaMuisti(COOLBET_AVAIN, teksti);
    if (lueMuisti(COOLBET_AVAIN) !== teksti) throw new Error("Selain ei antanut tallentaa hintoja. Sulje yksityinen selaus ja yritä uudelleen.");
    siirtoViesti = { teksti: "Coolbetin hinnat tulivat perille." + (data.nhl === false
      ? " NHL puuttuu: avaa Coolbetin NHL-sivu ja paina kirjanmerkkiä siellä." : ""), virhe: false };
  }).catch(virhe => { siirtoViesti = { teksti: "Coolbetin hinnat eivät tulleet perille: " + virhe.message, virhe: true }; });
}

// Kirjanmerkin tekstin tarkistus -> tiedot, tai virhe käyttäjälle
function tarkistaCoolbet(teksti) {
  let data;
  try {
    data = JSON.parse(teksti);
  } catch (virhe) {
    throw new Error("Teksti ei ole kirjanmerkin tulosta (ei JSONia).");
  }
  if (!data || data.yhtio !== "Coolbet" || !Array.isArray(data.ottelut)) {
    throw new Error("Teksti ei ole Coolbet-kirjanmerkin tulosta.");
  }
  if (data.versio !== 2) {
    throw new Error("Teksti tuli vanhasta kirjanmerkistä. Poista se ja raahaa uusi vihreä nappi kirjanmerkkipalkkiin.");
  }
  const ika = (Date.now() - new Date(data.haettu).getTime()) / 3600000;
  if (!(ika >= 0 && ika <= COOLBET_MAX_IKA_H)) {
    throw new Error("Kertoimet ovat yli " + COOLBET_MAX_IKA_H + " tuntia vanhoja tai hakuaika on virheellinen. Hae uudet kirjanmerkillä.");
  }
  return data;
}

// Ottaa liitetyt kertoimet käyttöön. Palauttaa liitettyjen pelaajien määrän.
function kaytaCoolbet(teksti) {
  const data = tarkistaCoolbet(teksti);
  const y = pelaajaData.muut.Coolbet;
  const markkinat = (Array.isArray(data.markkinat) ? data.markkinat : []).map(String);
  const tunnistetut = new Set();
  y.kertoimet = {};
  let pelaajia = 0, tasmasi = 0;
  for (const o of data.ottelut) {
    const ottelu = etsiLiigaOttelu(o.koti, o.vieras, o.alkaa);
    const tulos = {};
    for (const [nimi, numero, raja, vaihtoehdot] of o.vedot || []) {
      const tyyppi = coolbetVetotyyppi(markkinat[numero], raja, nimi);
      if (!tyyppi) continue;
      const { yli, alle } = coolbetPuolet(vaihtoehdot);
      if (yli || alle) tunnistetut.add(numero);        // muuten nimi näkyy ohitetuissa: puolta ei osattu lukea
      const n = vertailunimi(nimi);
      // Sama veto voi olla listalla kahdella nimellä ("Tekee / Ei tee maalia" ja "Maalit 0.5"): parempi kerroin
      if (!ottelu || !(yli > ((tulos[n] || {})[tyyppi]?.kerroin || 1))) continue;
      (tulos[n] = tulos[n] || {})[tyyppi] = { kerroin: yli, markkina: potenssiReilu(yli, Number(alle)), aika: data.haettu };
    }
    if (!ottelu) continue;
    tasmasi++;
    pelaajia += Object.keys(tulos).length;
    y.kertoimet[ottelu.avain] = tulos;
  }
  y.ohitetut = markkinat.filter((nimi, i) => !tunnistetut.has(i)).slice(0, 40);
  y.syy = pelaajia ? "" : coolbetSyy(data.ottelut, tasmasi, tunnistetut.size, y.ohitetut);
  y.nayte = pelaajia || !markkinat.length ? null : JSON.stringify({ yhtio: "Coolbet", tasmasi, ohitetut: y.ohitetut, nayte: data.nayte,
    ottelut: data.ottelut.slice(0, 20).map(o => [o.koti, o.vieras, o.alkaa, (o.vedot || []).length, (o.vedot || [])[0]]) }).slice(0, 12000);
  y.tila = "ok";
  y.haettu = data.haettu;
  if (onNhl()) lisaaOmatNhl();
  return pelaajia;
}

// Miksi Coolbetin tekstistä ei tullut yhtään hintaa tähän sarjaan
function coolbetSyy(ottelut, tasmasi, tunnistettu, ohitetut) {
  if (!tasmasi) {
    return "tekstissä ei ole tämän sarjan otteluita" + (ottelut.length ? " (esim. " + ottelut[ottelut.length - 1].koti + " – " +
      ottelut[ottelut.length - 1].vieras + ")" : "") + (onNhl() ? ". Avaa Coolbetin NHL-sivu ja paina kirjanmerkkiä siellä" : "");
  }
  if (!ottelut.some(o => (o.vedot || []).length)) return "Coolbet ei antanut kertoimia pelaajavedoille";
  if (!tunnistettu) return "sivu ei tunnista Coolbetin pelaajavetoja (nimet: " + ohitetut.join(", ") + ")";
  return "vetoja löytyi, mutta kertoimia ei saatu luettua";
}

// Itse syötetyt NHL-hinnat takaisin, kun haku tai liitos on korvannut yhtiön hinnat
function lisaaOmatNhl() {
  for (const r of nhlHistoria()) lisaaNhlHinta(r);
}

// Kirjanmerkin kopioima teksti: Coolbetin hinnat tai EpicBetin sarjanumerot. Palauttaa viestin käyttäjälle.
async function liitaTeksti(teksti) {
  let data = null;
  if (/^\s*javascript:/i.test(teksti)) {
    throw new Error("Tämä on itse kirjanmerkki. Paina sitä ensin epicbet.com:n tai coolbet.com:n sivulla ja liitä sitten teksti, jonka se kopioi.");
  }
  try { data = JSON.parse(teksti); } catch (virhe) { /* kaytaCoolbet kertoo virheestä */ }
  if (Number.isInteger(data) || (data && data.yhtio === "EpicBet" && Array.isArray(data.sarjat))) {
    const numero = await opiEpicbetSarja(Number.isInteger(data) ? [data] : data.sarjat);
    pelaajaData.muut.EpicBet.tila = "haetaan";
    await paivitaMuut();
    return "EpicBetin NHL-sarja " + numero + " tallennettu tähän selaimeen. Hinnat haetaan jatkossa itsestään.";
  }
  const pelaajia = kaytaCoolbet(teksti);
  kirjoitaMuisti(COOLBET_AVAIN, teksti);
  naytaYhtiot();
  naytaOttelut();
  return "Liitetty " + pelaajia + " pelaajaa.";
}

// Jatkoaikasääntö: tiedossa etukäteen tai käyttäjän vahvistama. yhtio = JATKOAIKA_MUKAAN-taulukon avain
function saantoVahvistettu(yhtio) {
  if (JATKOAIKA_MUKAAN[yhtio] !== null) return JATKOAIKA_MUKAAN[yhtio] === true;
  try { return JSON.parse(lueMuisti(JATKOAIKA_AVAIN) || "[]").includes(yhtio); } catch { return false; }
}

function vahvistaSaanto(yhtio, vahvistettu) {
  const muut = Object.keys(JATKOAIKA_MUKAAN).filter(y => y !== yhtio && JATKOAIKA_MUKAAN[y] === null && saantoVahvistettu(y));
  kirjoitaMuisti(JATKOAIKA_AVAIN, JSON.stringify(vahvistettu ? [...muut, yhtio] : muut));
}

// Laukauksilla ja ylivoimapisteillä on oma sääntönsä, jos yhtiöllä on se taulukossa. Itse syötetystä NHL-hinnasta käyttäjä vahvistaa
// säännön jokaisen syötön yhteydessä (lisaaNhlHinta, k.oma)
function omaJatkoaikasaanto(avain) {
  return /^(laukaukset|yvpisteet)_/.test(avain || "");
}

function jatkoaikaVahvistettu(yhtio, avain) {
  const oma = yhtio + "_laukaukset";
  const saanto = omaJatkoaikasaanto(avain) && oma in JATKOAIKA_MUKAAN ? oma : yhtio;
  return !(saanto in JATKOAIKA_MUKAAN) || saantoVahvistettu(saanto);
}

// Vertailukelpoiset kertoimet pelaajalle ja vetotyypille: [{yhtio, kerroin, markkina}]. Hinta, jonka
// jatkoaikasääntöä ei ole vahvistettu, jää pois (JATKOAIKA_MUKAAN).
function kaikkiKertoimet(ottelu, pelaaja, avain) {
  const lista = [];
  const kambi = pelaajanKertoimet(ottelu, pelaaja)[avain];
  if (kambi) lista.push({ yhtio: KAMBI_YHTIO, kerroin: kambi.kerroin, markkina: kambi.markkina, aika: pelaajaData.kambiHaettu });
  for (const yhtio of MUUT_YHTIOT) {
    const y = pelaajaData.muut[yhtio];
    const k = etsiPelaajanKertoimet(y.kertoimet[ottelu.avain], ottelu, pelaaja, yhtio)[avain];
    if (!k || !(k.oma || jatkoaikaVahvistettu(yhtio, avain))) continue;
    if (!tuoreHinta(k.aika || y.haettu) || (onNhl() && !vihjeOttelu(ottelu))) continue;
    lista.push({ yhtio: yhtio, kerroin: k.kerroin, markkina: k.markkina, aika: k.aika || y.haettu });
  }
  return lista;
}

// Hakee Veikkauksen ja EpicBetin, lukee muistista liitetyn Coolbetin ja piirtää uudelleen
async function paivitaMuut() {
  const e = pelaajaData.ennusteet;
  if (!kertoimetKaytossa()) {
    pelaajaData.muut.Veikkaus.tila = "pois";
    naytaYhtiot();
    return;
  }
  if (siirtoValmis) await siirtoValmis;
  const liitetty = lueMuisti(COOLBET_AVAIN);
  if (liitetty) {
    try {
      kaytaCoolbet(liitetty);
    } catch (virhe) {
      pelaajaData.muut.Coolbet.tila = "vanha";
    }
  }
  // NHL:ssä Veikkauksen hinnat tulevat palvelinajosta (e.hinnat)
  const haut = [];
  if (!e.hinnat) haut.push(["Veikkaus", paivitaVeikkaus]);
  haut.push(["EpicBet", paivitaEpicBet]);
  await Promise.all(haut.map(async ([yhtio, haku]) => {
    const y = pelaajaData.muut[yhtio];
    try {
      await haku();
      y.tila = "ok";
      y.haettu = new Date().toISOString();
    } catch (virhe) {
      y.tila = "virhe";
      y.virhe = virhe.message;
      console.warn(yhtio, virhe.message);
    }
  }));
  if (pelaajaData.ennusteet !== e) return;        // sarja vaihdettiin haun aikana
  if (onNhl()) lisaaOmatNhl();
  naytaYhtiot();
  naytaOttelut();
}

// ---------- Näkymä: yhtiöiden tila, Coolbet-liitos ja kerroinkuvat ----------

// Itse syötetyt NHL-hinnat ovat pelaajan id:n alla (lisaaNhlHinta)
function omiaKertoimia(kartta) {
  return Object.values(kartta || {}).reduce((n, pelaajat) => n + Object.entries(pelaajat || {})
    .reduce((m, [avain, k]) => m + (avain.startsWith("id:") ? Object.keys(k).length : 0), 0), 0);
}

function yhtionTila(nimi, y, maara) {
  const omia = omiaKertoimia(y.kertoimet);
  const lisa = omia ? ` · itse lisättyjä ${omia}` : "";
  return haunTila(nimi, y, maara - omia) + lisa;
}

function haunTila(nimi, y, maara) {
  if (y.tila === "haetaan") return `${nimi}: haetaan...`;
  if (y.tila === "pois") return `${nimi}: haku pois päältä, syötä kerroin itse`;
  if (y.tila === "virhe") return `${nimi}: <span class="miinus">ei saatu (${suojaa(y.virhe || "virhe")})</span>`;
  if (y.tila === "ei liitetty") return `${nimi}: ei liitetty`;
  if (y.tila === "vanha" || (y.haettu && !tuoreHinta(y.haettu))) return `${nimi}: kertoimet vanhentuneet`;
  const ja = maara > 0 && !jatkoaikaVahvistettu(nimi)
    ? " · jatkoaikasääntöä ei ole vahvistettu: hinnat näkyvät suluissa eivätkä ole mukana vertailussa" : "";
  // Laukausten ja ylivoimapisteiden sääntö on erillään: kerrotaan, jos haettuja hintoja jää pois vertailusta
  const erillisia = Object.values(y.kertoimet || {}).some(o => Object.entries(o || {}).some(([n, k]) =>
    !n.startsWith("id:") && Object.keys(k).some(omaJatkoaikasaanto)));
  const lja = !ja && erillisia && !jatkoaikaVahvistettu(nimi, "laukaukset_1")
    ? " · laukausten ja ylivoimapisteiden jatkoaikasääntöä ei ole vahvistettu: ne eivät ole mukana vertailussa" : "";
  return `${nimi}: ${maara} kerrointa${y.haettu ? ", haettu " + kelloSuomeksi(y.haettu) : ""}` +
    (maara === 0 && y.syy ? " · " + suojaa(y.syy) : "") + ja + lja;
}

// Markkinat, joita sivu ei tunnista, ja muut huomautukset: näkyviin, jotta puuttuva veto huomataan
function yhtioidenHuomautukset() {
  return ["EpicBet", "Coolbet"].map(nimi => {
    const y = pelaajaData.muut[nimi];
    const ohitetut = y.ohitetut && y.ohitetut.length
      ? `<details class="ohje"><summary>${nimi}: ${y.ohitetut.length} markkinaa, joille mallilla ei ole ennustetta</summary>
          <div>${suojaa(y.ohitetut.join(", "))}</div></details>` : "";
    const nayte = y.nayte ? `<div class="selite">${nimi}: hintoja ei saatu.
      <button type="button" class="pieni-nappi" data-kopioi-nayte="${nimi}">Kopioi vikatiedot</button></div>` : "";
    return (y.huomautus ? `<div class="selite">${nimi}: ${suojaa(y.huomautus)}</div>` : "") + nayte + ohitetut;
  }).join("");
}

function naytaYhtiot() {
  const kohde = document.getElementById("pelaaja-yhtiot");
  if (!kohde || !pelaajaData.ennusteet) return;
  const kambi = { tila: pelaajaData.kambiTila, haettu: pelaajaData.kambiHaettu };
  const tilat = [yhtionTila(KAMBI_YHTIO, kambi, kertoimiaYhteensa(pelaajaData.kambi))]
    .concat(MUUT_YHTIOT.map(n => yhtionTila(n, pelaajaData.muut[n], kertoimiaYhteensa(pelaajaData.muut[n].kertoimet))));
  const nhl = onNhl();
  // Avatut kohdat ja kesken oleva liitos säilyvät, kun osio piirretään uudelleen (haku valmistuu, hinta vanhenee)
  const tunnus = osio => osio.querySelector("summary").textContent.replace(/\d+/g, "");
  const auki = new Set([...kohde.querySelectorAll("details[open]")].map(tunnus));
  const kesken = document.getElementById("coolbet-liitos")?.value || "";
  kohde.innerHTML = `
    <div class="peli-kortti yhtiokortti">
      <h2>Kertoimet</h2>
      ${siirtoViesti ? `<p id="siirto-viesti" class="${siirtoViesti.virhe ? "miinus" : "plus"}"><b>${suojaa(siirtoViesti.teksti)}</b></p>` : ""}
      <div class="yhtio-tilat">${tilat.map(t => `<div>${t}</div>`).join("")}</div>
      ${yhtioidenHuomautukset()}
      ${nhl ? "" : `<button type="button" class="pieni-nappi" id="tallenna-kuva">Tallenna kerroinkuva</button>
      <span class="lomakeviesti" id="kuva-viesti"></span>`}
      ${nhl ? ohje(`Unibetin (Kambi) ja Veikkauksen hinnat päivittyvät palvelimella noin tunnin välein. EpicBetin hinnat
        sivu hakee itse. Coolbet estää
        haun tältä sivulta, joten sen hinnat haetaan kirjanmerkillä coolbet.com:n NHL-sivulta ja liitetään tähän (ohje kohdassa
        Asetukset). NHL:n pelaajavedot ilmestyvät yhtiöille yleensä vasta pelipäivänä tai päivää ennen. Hinnat tallentuvat
        itsestään kohtaan Miten kertoimet ovat muuttuneet.`) : ohje(`Sivu hakee Unibetin (Kambi), Veikkauksen ja EpicBetin kertoimet itse. Coolbet estää haun tältä
        sivulta, joten sen kertoimet haetaan kirjanmerkillä coolbet.com:ssa ja liitetään tähän (ohje kohdassa Asetukset).
        Liigan pelaajavedot ilmestyvät yhtiöille yleensä 1–2 päivää ennen ottelua. Kerroinkuva tallentaa EpicBetin, Coolbetin
        ja itse syöttämäsi kertoimet yhdessä saman hetken Kambi-kertoimien kanssa, jotta hintaero voidaan mitata (tallentuu
        myös aina, kun tallennat vedon). Uutistarkistus lukee GitHubiin tallennetut kuvat, myös itse syötetyt kertoimet
        ${KERROIN_IKA_H} tunnin ajan syötöstä.`)}
    </div>
    <div class="peli-kortti" id="coolbet-kortti">
      <h2>Hae Coolbet-kertoimet</h2>
      ${coolbetOhje(puhelinSelain())}
      <p class="selite">Jos Vetovihje ei aukea itsestään, liitä teksti tähän:</p>
      <textarea id="coolbet-liitos" rows="3" aria-label="Coolbet-kertoimet" placeholder="LIITÄ TÄHÄN"></textarea>
      <button type="button" class="pieni-nappi" id="coolbet-liita">Liitä</button>
      <span class="lomakeviesti" id="coolbet-viesti"></span>
    </div>`;
  document.getElementById("coolbet-liitos").value = kesken;
  if (nhl) {
    kohde.insertAdjacentHTML("beforeend", naytaKambiRaportti(pelaajaData.ennusteet));
    nhlHintaLomake(kohde);
  }
  for (const osio of kohde.querySelectorAll("details")) osio.open = auki.has(tunnus(osio));
}

// iPhone ja iPad (iPad esittäytyy Macina, mutta siinä on kosketusnäyttö) tai muu puhelin
function puhelinSelain() {
  return /iPhone|iPad|Android/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
}

// Coolbet-ohje omalle laitteelle, toinen laite avattavana. Napin raahaus ei onnistu puhelimessa: siellä koodi kopioidaan.
function coolbetOhje(puhelin) {
  const tietokone = `<p class="miksi-otsikko">Tee kerran</p>
      <ol class="askeleet selite"><li>Raahaa tämä nappi selaimen kirjanmerkkipalkkiin (Ctrl+Shift+B näyttää palkin). Poista vanha
        "Vetovihje-kertoimet". <span id="coolbet-linkki">${kirjanmerkkiLinkki}</span></li></ol>
      <p class="miksi-otsikko">Tee aina, kun haluat uudet hinnat</p>
      <ol class="askeleet selite"><li>Avaa coolbet.com:n NHL-sivu.</li><li>Paina kirjanmerkkiä. Vetovihje aukeaa itsestään, ja Liigan ja NHL:n hinnat
        ovat mukana.</li></ol>`;
  const kannykka = `<p class="miksi-otsikko">Tee kerran (iPhone, Safari)</p>
      <ol class="askeleet selite"><li>Avaa tämä sivu Safarissa ja paina
          <button type="button" class="pieni-nappi" data-kopioi-kirjanmerkki>Kopioi koodi</button></li>
        <li>Paina Safarin Jaa-nappia (neliö ja nuoli) ja valitse <b>Lisää kirjanmerkki</b>. Kirjoita nimeksi <b>Coolbet</b> ja tallenna.</li>
        <li>Avaa Safarin kirjanmerkit (kirjan kuva), paina <b>Muokkaa</b> ja valitse <b>Coolbet</b>. Pyyhi osoite pois, liitä koodi sen
          tilalle ja tallenna.</li></ol>
      <p class="miksi-otsikko">Tee aina, kun haluat uudet hinnat</p>
      <ol class="askeleet selite"><li>Avaa Safarissa coolbet.com:n NHL-sivu, ei Coolbetin sovellusta.</li>
        <li>Avaa kirjanmerkit ja paina <b>Coolbet</b>. Odota hetki. Vetovihje aukeaa itsestään, ja Liigan ja NHL:n hinnat ovat mukana.</li></ol>
      <p class="tiedot">Hinnat jäävät siihen selaimeen, jolla haet ne. Tietokoneella haetut eivät näy puhelimessa.</p>`;
  return puhelin ? kannykka + `<details class="ohje"><summary>Ohje tietokoneelle</summary><div>${tietokone}</div></details>`
    : tietokone + `<details class="ohje"><summary>Ohje iPhonelle</summary><div>${kannykka}</div></details>`;
}

function kytkeYhtiot() {
  const kohde = document.getElementById("pelaaja-yhtiot");
  kohde.addEventListener("click", async tapahtuma => {
    if ("kopioiKirjanmerkki" in tapahtuma.target.dataset) {
      const nappi = tapahtuma.target;
      try {
        if (!kirjanmerkkiKoodi) throw new Error("koodi puuttuu");
        await navigator.clipboard.writeText(kirjanmerkkiKoodi);
        nappi.textContent = "Kopioitu ✓";
      } catch (virhe) {
        nappi.textContent = "Kopiointi epäonnistui, yritä uudelleen";
      }
      return;
    }
    if (tapahtuma.target.id === "coolbet-liita") {
      const teksti = document.getElementById("coolbet-liitos").value.trim();
      const viesti = document.getElementById("coolbet-viesti");
      try {
        viesti.className = "lomakeviesti";
        viesti.textContent = "Liitetään...";
        const tulos = await liitaTeksti(teksti);
        document.getElementById("coolbet-liitos").value = "";
        document.getElementById("coolbet-viesti").textContent = tulos;
      } catch (virhe) {
        viesti.className = "lomakeviesti miinus";
        viesti.textContent = virhe.message;
      }
    } else if (tapahtuma.target.dataset.kopioiNayte) {
      const nappi = tapahtuma.target;
      try {
        await navigator.clipboard.writeText(pelaajaData.muut[nappi.dataset.kopioiNayte].nayte);
        nappi.textContent = "Kopioitu";
      } catch (virhe) {
        nappi.textContent = "Kopiointi epäonnistui";
      }
    } else if (tapahtuma.target.id === "tallenna-kuva") {
      const viesti = document.getElementById("kuva-viesti");
      viesti.textContent = "Tallennetaan...";
      try {
        viesti.textContent = await tallennaKerroinkuvat((pelaajaData.ennusteet.ottelut || []).map(o => o.avain));
      } catch (virhe) {
        viesti.textContent = "Tallennus epäonnistui: " + virhe.message;
      }
    }
  });
}

// Kirjanmerkin asennus: linkki rakennetaan coolbet_kirjanmerkki.js-tiedostosta (yksi lähde)
let kirjanmerkkiLinkki = "";
let kirjanmerkkiKoodi = "";

// Kommentit ja sisennykset pois: puhelimessa koodi liitetään kirjanmerkin osoitteeksi, joten sen on hyvä olla lyhyt
const kirjanmerkiksi = koodi => "javascript:" + encodeURIComponent(koodi.replace(/\r/g, "").replace(/\/\*[\s\S]*?\*\//g, "")
  .replace(/\n\s*/g, "\n").trim());

async function naytaKirjanmerkki() {
  const kohde = document.getElementById("pelaaja-kirjanmerkki");
  if (!kohde) return;
  let linkki = `<p class="selite">Kirjanmerkin lataus epäonnistui.</p>`;
  try {
    const vastaus = await fetch("coolbet_kirjanmerkki.js?v=6", { cache: "no-store" });
    if (vastaus.ok) {
      kirjanmerkkiKoodi = kirjanmerkiksi(await vastaus.text());
      linkki = `<a class="kirjanmerkki" href="${suojaa(kirjanmerkkiKoodi)}"
        title="Raahaa kirjanmerkkipalkkiin">Coolbet → Vetovihje (uusi)</a>`;
    }
  } catch (virhe) {
    // linkki jää virheilmoitukseksi
  }
  kirjanmerkkiLinkki = linkki;
  const kortti = document.getElementById("coolbet-linkki");       // Coolbet-laatikko on voitu piirtää ennen latausta
  if (kortti) kortti.innerHTML = linkki;
  kohde.innerHTML = `
    <details class="peli-kortti avattava-ohje">
      <summary>Asenna kirjanmerkki (Coolbet ja EpicBet)</summary>
      <ol class="selite">
        <li>Raahaa alla oleva linkki selaimen kirjanmerkkipalkkiin. Vanha "Vetovihje-kertoimet" toimii vielä, mutta sen teksti pitää
          liittää itse. Puhelimen ohje on Kertoimet-välilehdellä.</li>
        <li>Coolbet: avaa www.coolbet.com ja paina kirjanmerkkiä. Vetovihje aukeaa, ja hinnat ovat mukana. Liigan hinnat tulevat aina.
          NHL:n hinnat tulevat, kun avaat ensin Coolbetin NHL-sivun. Seuraavilla kerroilla kirjanmerkki muistaa sen.</li>
        <li>EpicBetin hinnat sivu hakee itse. Jos NHL-haku lakkaa toimimasta, avaa epicbet.com:n NHL-ottelulista, paina
          kirjanmerkkiä ja liitä teksti Kertoimet-välilehden kenttään, kun sarjaksi on valittu NHL.</li>
      </ol>
      ${linkki}
    </details>`;
}

// Ottelun itse syötetyt kertoimet: {kertoimet: {pelaajan id: {vetotyyppi: [kerroin, null]}}, ajat: {...: syöttöaika}}.
// Kerroin ilman syöttöaikaa (vanha muisti) jää pois: sen ikää ei tiedetä.
// vainVeto (kerroinAvain) = mukaan vain tämän vedon kerroin.
function omatKertoimet(ottelu, vainVeto) {
  const tulos = { kertoimet: {}, ajat: {} };
  for (const p of ottelu.pelaajat || []) {
    for (const tyyppi of Object.keys(VETOTYYPIT)) {
      const avain = kerroinAvain(p.id, tyyppi, ottelu);
      const kerroin = lueKerroin(kertoimet[avain] || "");
      if (kerroin === null || !kerroinajat[avain] || (vainVeto && avain !== vainVeto)) continue;
      (tulos.kertoimet[p.id] = tulos.kertoimet[p.id] || {})[tyyppi] = [kerroin, null];
      (tulos.ajat[p.id] = tulos.ajat[p.id] || {})[tyyppi] = kerroinajat[avain];
    }
  }
  return tulos;
}

// --- Kerroinkuvat: EpicBet / Coolbet / itse syötetyt + samalla hetkellä haettu Kambi ---
function teeKerroinkuvat(avaimet, vainVeto) {
  const aika = new Date().toISOString();
  const kuvat = [];
  for (const avain of avaimet) {
    const ottelu = etsiOttelu(avain);
    if (!ottelu || onAlkanut(ottelu)) continue;      // live-kertoimia ei verrata ennakkokertoimiin
    const kambi = {};
    // Ilman hakuaikaa tyhjä kambi tarkoittaa, että ottelun haku epäonnistui, ei että vedot on suljettu
    const kambiHaettu = pelaajaData.kambi[avain] ? pelaajaData.kambiHaettu : undefined;
    for (const p of ottelu.pelaajat || []) {
      const k = pelaajanKertoimet(ottelu, p);
      if (Object.keys(k).length) {
        kambi[p.id] = Object.fromEntries(Object.entries(k).map(([t, v]) => [t, [v.kerroin, v.markkina]]));
      }
    }
    for (const yhtio of ["EpicBet", "Coolbet"]) {
      const y = pelaajaData.muut[yhtio];
      const kertoimetPelaajat = {};
      for (const p of ottelu.pelaajat || []) {
        const k = etsiPelaajanKertoimet(y.kertoimet[avain], ottelu, p, yhtio);
        if (Object.keys(k).length) {
          kertoimetPelaajat[p.id] = Object.fromEntries(Object.entries(k).map(([t, v]) => [t, [v.kerroin, v.markkina]]));
        }
      }
      if (Object.keys(kertoimetPelaajat).length) {
        // aika = kuvan tallennus. Kertoimet on voitu hakea aiemmin: kohdeanalyysi.py tarkistaa iän hakuajoista
        kuvat.push({ avain, kuva: { aika, yhtio, ja: saantoVahvistettu(yhtio) || JATKOAIKA_MUKAAN[yhtio],
                                    ja_vahvistettu: saantoVahvistettu(yhtio), kertoimet: kertoimetPelaajat, kambi,
                                    alkaa: ottelu.alkaa, haettu: y.haettu, kambi_haettu: kambiHaettu } });
      }
    }
    // Itse syötetyissä jokaisella kertoimella on oma syöttöaikansa (ajat), ei yhteistä hakuaikaa
    const omat = omatKertoimet(ottelu, vainVeto);
    if (Object.keys(omat.kertoimet).length) {
      kuvat.push({ avain, kuva: { aika, yhtio: OMA_KERROIN, ja: true, kertoimet: omat.kertoimet, ajat: omat.ajat, kambi,
                                  alkaa: ottelu.alkaa, kambi_haettu: kambiHaettu } });
    }
  }
  return kuvat;
}

// Lisää kuvat (enintään yksi / ottelu / yhtiö / 30 min, itse syötetyistä aina kun ne ovat muuttuneet)
// ja poistaa yli 60 päivää vanhat
function lisaaKuviin(kaikki, uudet) {
  const nyt = Date.now();
  let lisatty = 0;
  for (const { avain, kuva } of uudet) {
    const lista = kaikki[avain] = kaikki[avain] || [];
    const samat = lista.filter(k => k.yhtio === kuva.yhtio);
    if (kuva.yhtio === OMA_KERROIN) {
      const sisalto = k => JSON.stringify([k.kertoimet, k.ajat]);
      if (samat.length && sisalto(samat[samat.length - 1]) === sisalto(kuva)) continue;
    } else {
      const viimeisin = Math.max(-Infinity, ...samat.map(k => new Date(k.aika).getTime()));
      if (nyt - viimeisin < KUVA_VALI_MIN * 60000) continue;
    }
    lista.push(kuva);
    lisatty += 1;
  }
  for (const avain of Object.keys(kaikki)) {
    kaikki[avain] = kaikki[avain].filter(k => nyt - new Date(k.aika).getTime() < KUVA_SAILYTYS_PV * 86400000);
    if (!kaikki[avain].length) delete kaikki[avain];
  }
  return lisatty;
}

// Yksi ottelu per rivi, kuten Pythonin tallentamissa tiedostoissa
function kuvatTekstiksi(kuvat) {
  return "{\n" + Object.keys(kuvat).sort().map(a => JSON.stringify(a) + ": " + JSON.stringify(kuvat[a])).join(",\n") + "\n}\n";
}

// vainVeto: vedon kirjaus lähettää itse syötetyistä vain kirjatun vedon kertoimen. Kaikki lähtevät vain, kun
// käyttäjä painaa "Tallenna kerroinkuva".
async function tallennaKerroinkuvat(avaimet, vainVeto) {
  // Kuvatiedoston raja GitHubin rajapinnassa on 1 Mt, ja NHL-illan hinnat täyttäisivät sen muutamassa päivässä.
  // NHL-hinnat tallentuvat kerroinhistoriaan (kirjaaHinnat, nhl_hintahistoria.json).
  if (onNhl()) return "NHL-hinnat tallentuvat itsestään kerroinhistoriaan.";
  const uudet = teeKerroinkuvat(avaimet, vainVeto);
  if (!uudet.length) return "Ei EpicBetin, Coolbetin tai itse syötettyjä kertoimia tallennettavaksi.";
  if (!lueToken()) {
    let kuvat = {};
    try { kuvat = JSON.parse(lueMuisti(KUVAT_AVAIN) || "{}"); } catch (virhe) { kuvat = {}; }
    const lisatty = lisaaKuviin(kuvat, uudet);
    kirjoitaMuisti(KUVAT_AVAIN, JSON.stringify(kuvat));
    return `Tallennettu ${lisatty} kuvaa selaimen muistiin (ei GitHub-tokenia).`;
  }
  let lisatty = 0;
  for (let yritys = 1; yritys <= 2; yritys++) {
    const vastaus = await fetch(KUVAT_API_OSOITE + "?ref=main", { headers: apiOtsakkeet(), cache: "no-store" });
    let kuvat = {};
    let sha = null;
    if (vastaus.ok) {
      const tiedosto = await vastaus.json();
      if (tiedosto.encoding !== "base64" && tiedosto.size > 0) throw new Error("kuvatiedosto on liian suuri API:lle");
      sha = tiedosto.sha;
      const teksti = base64Tekstiksi(tiedosto.content || "").trim();
      kuvat = teksti ? JSON.parse(teksti) : {};
    } else if (vastaus.status !== 404) {
      throw apiVirhe(vastaus.status);
    }
    lisatty = lisaaKuviin(kuvat, uudet);
    if (!lisatty) return "Ei uutta: samat kertoimet tai alle 30 minuuttia edellisestä kuvasta.";
    const runko = { message: "Kerroinkuva: " + lisatty + " kpl", content: tekstiBase64(kuvatTekstiksi(kuvat)), branch: "main" };
    if (sha) runko.sha = sha;
    const tallennus = await fetch(KUVAT_API_OSOITE, {
      method: "PUT",
      headers: Object.assign({ "Content-Type": "application/json" }, apiOtsakkeet()),
      body: JSON.stringify(runko),
    });
    if (tallennus.ok) return `Tallennettu ${lisatty} kerroinkuvaa GitHubiin.`;
    if (!((tallennus.status === 409 || tallennus.status === 422) && yritys === 1)) throw apiVirhe(tallennus.status);
  }
  return "Tallennus epäonnistui.";
}

// ---------- GitHub API ----------

function apiOtsakkeet() {
  return {
    "Authorization": "Bearer " + lueToken(),
    "Accept": "application/vnd.github+json",
  };
}

// Virheilmoitus ilman tokenia tai muuta salaista
function apiVirhe(status) {
  if (status === 401) return new Error("Token ei kelpaa tai se on vanhentunut (401).");
  if (status === 403) return new Error("Tokenilta puuttuu oikeus Contents: Read and write (403).");
  if (status === 404) return new Error("Repoa ei löytynyt tai token ei näe sitä (404).");
  return new Error("GitHub vastasi virheellä " + status + ".");
}

// Hakee pelaajavedot.json:n API:sta. Palauttaa { lista, sha } (sha = null jos tiedostoa ei ole).
async function haeVedotApista() {
  const vastaus = await fetch(PELAAJA_API_OSOITE + "?ref=main",
    { headers: apiOtsakkeet(), cache: "no-store" });
  if (vastaus.status === 404) {
    // 404 voi tarkoittaa myös, ettei token näe repoa. Tarkistetaan repo erikseen.
    const repo = await fetch("https://api.github.com/repos/Jermosva/vetovihje",
      { headers: apiOtsakkeet(), cache: "no-store" });
    if (!repo.ok) throw apiVirhe(repo.status);
    return { lista: [], sha: null };
  }
  if (!vastaus.ok) throw apiVirhe(vastaus.status);

  const tiedosto = await vastaus.json();
  // Yli 1 Mt:n tiedostosta API ei palauta sisältöä. Silloin ei saa tallentaa
  // tyhjää listaa vanhojen vetojen päälle, joten keskeytetään.
  if (tiedosto.encoding !== "base64" && tiedosto.size > 0) {
    throw new Error("pelaajavedot.json on liian suuri luettavaksi API:n kautta.");
  }
  const teksti = base64Tekstiksi(tiedosto.content || "").trim();
  const lista = teksti === "" ? [] : JSON.parse(teksti);
  if (!Array.isArray(lista)) throw new Error("pelaajavedot.json ei ole lista.");
  return { lista: lista, sha: tiedosto.sha };
}

// Muokkaa vetolistaa GitHubissa: hae -> muuta -> tallenna.
// Jos joku ehti muuttaa tiedostoa välissä (409/422), yritetään kerran uudelleen.
async function muokkaaVetoja(muutos, viesti) {
  for (let yritys = 1; yritys <= 2; yritys++) {
    const { lista, sha } = await haeVedotApista();
    const uusiLista = muutos(lista);

    const runko = {
      message: viesti,
      content: tekstiBase64(JSON.stringify(uusiLista, null, 2) + "\n"),
      branch: "main",
    };
    if (sha) runko.sha = sha;

    const vastaus = await fetch(PELAAJA_API_OSOITE, {
      method: "PUT",
      headers: Object.assign({ "Content-Type": "application/json" }, apiOtsakkeet()),
      body: JSON.stringify(runko),
    });

    if (vastaus.ok) return uusiLista;
    if ((vastaus.status === 409 || vastaus.status === 422) && yritys === 1) continue;
    throw apiVirhe(vastaus.status);
  }
}

// ---------- Näkymä: otsikko ja suodattimet ----------

function naytaPelaajaOtsikko() {
  const e = pelaajaData.ennusteet;
  let paivitetty = "";
  if (e.paivitetty) {
    // Päivämäärä näytetään vain, jos päivitys on tehty eri päivänä kuin pelipäivä
    const paiva = paivaSuomeksi(e.paivitetty);
    paivitetty = " · päivitetty " + (paiva === pvmSuomeksi(e.pvm) ? "" : paiva + " ") +
      "klo " + kelloSuomeksi(e.paivitetty);
  }
  // Kokoonpanot haetaan selaimessa suoraan liiga.fi:stä (ks. paivitaKokoonpanot)
  const kokoonpanot = pelaajaData.kokoonpanotHaettu
    ? " · kokoonpanot liiga.fi:stä klo " + kelloSuomeksi(pelaajaData.kokoonpanotHaettu)
    : "";
  document.getElementById("pelaaja-otsikko").textContent =
    onNhl() && e.paivitetty
      ? "NHL · viimeisin onnistunut päivitys " + new Date(e.paivitetty).toLocaleString("fi-FI",
          {dateStyle:"short", timeStyle:"short", timeZone:"Europe/Helsinki"}) + " (Suomi)"
      : "Pelipäivä " + pvmSuomeksi(e.pvm) + paivitetty + kokoonpanot;
}

function ottelunNimi(ottelu) {
  const e = pelaajaData.ennusteet;
  const paiva = e && ottelu.alkaa && (onNhl() || ottelunPvm(ottelu, e) !== e.pvm)
    ? " " + new Date(ottelu.alkaa).toLocaleDateString("fi-FI",
      { weekday: "short", day: "numeric", month: "numeric", timeZone: "Europe/Helsinki" }) : "";
  return ottelu.koti + " - " + ottelu.vieras + paiva + " klo " + kelloSuomeksi(ottelu.alkaa);
}

function naytaSuodattimet() {
  const ottelut = pelaajaData.ennusteet.ottelut || [];

  let otteluvaihtoehdot = `<option value="kaikki">Kaikki</option>`;
  for (const ottelu of ottelut) {
    if (onNhl() && !ottelu.kokoonpano) continue;
    otteluvaihtoehdot += `<option value="${suojaa(ottelu.avain)}">${suojaa(ottelunNimi(ottelu))}</option>`;
  }

  let tyyppivaihtoehdot = "";
  for (const avain of sarjanVetotyypit()) {
    const valittu = avain === pelaajaValinnat.vetotyyppi ? " selected" : "";
    tyyppivaihtoehdot += `<option value="${avain}"${valittu}>${VETOTYYPIT[avain]}</option>`;
  }

  const suodattimet = document.getElementById("pelaaja-suodattimet");
  if (onNhl() && !ottelut.some(o => o.kokoonpano)) {
    suodattimet.innerHTML = "<p>Vahvistettuja kokoonpanoja ei ole saatavilla.</p>";
    return;
  }
  suodattimet.innerHTML = `
    ${onNhl() ? `<strong>Vahvistetut kokoonpanot</strong>
      <label>Pelaaja <input id="nhl-nimi" value="${suojaa(pelaajaValinnat.nimi || "")}"></label>
      <label><input type="checkbox" id="nhl-miinus"${pelaajaValinnat.negatiiviset ? " checked" : ""}> Vain negatiiviset</label>` : ""}
    <label>Ottelu
      <select id="valitse-ottelu">${otteluvaihtoehdot}</select>
    </label>
    <label>Vetotyyppi
      <select id="valitse-vetotyyppi">${tyyppivaihtoehdot}</select>
    </label>
    <details class="rajaus"${suodattimet.querySelector("details.rajaus[open]") ? " open" : ""}><summary>Järjestä ja rajaa</summary><div class="ennakko-valinnat">
    <label>Järjestys
      <select id="valitse-jarjestys">
        <option value="tn"${pelaajaValinnat.jarjestys === "tn" ? " selected" : ""}>Todennäköisin ensin</option>
        <option value="kambi"${pelaajaValinnat.jarjestys === "kambi" ? " selected" : ""}>Suurin ero Kambin kertoimeen</option>
        <option value="value"${pelaajaValinnat.jarjestys === "value" ? " selected" : ""}>Paras value</option>
      </select>
    </label>
    <label>Paras kerroin
      <select id="valitse-paras">
        <option value="kaikki"${pelaajaValinnat.parasYhtio === "kaikki" ? " selected" : ""}>Kaikki</option>
        <option value="epic_cool"${pelaajaValinnat.parasYhtio === "epic_cool" ? " selected" : ""}>EpicBet tai Coolbet</option>
      </select>
    </label>
    <label class="valintaruutu">
      <input type="checkbox" id="vain-nousijat"${pelaajaValinnat.vainNousijat ? " checked" : ""}> Vain nousijat
    </label></div></details>
    ${ohje(`Vedot sisältävät jatkoajan, eivät voittolaukauksia. Veikkaus tarjoaa vain maali- ja syöttövetoja.
      ▲ = nousija: mallin pisteodotus on prosentin verran korkeampi kuin pelaajan taso ennen tätä kautta.
      Todennäköisyys on markkinaan sidottu: ${Math.round(markkinaPaino() * 100)} % Kambin (Unibet) reilusta
      todennäköisyydestä ja loput mallista, koska Kambi on osoittautunut mallia tarkemmaksi. "Vain malli" = Kambilla
      ei ole vedolle reilua todennäköisyyttä (maalivedot). Raja = pienin kerroin, jolla veto on kannattava.
      Järjestys "Suurin ero Kambin kertoimeen" nostaa kärkeen pelaajat, joilla Kambin kerroin on lähimpänä rajaa:
      niissä muiden yhtiöiden (esim. EpicBet) kertoimet ylittävät rajan todennäköisimmin. Avaa ottelu nähdäksesi
      sen pelaajat.`)}`;

  document.getElementById("valitse-ottelu").value = pelaajaValinnat.ottelu;

  // Kun valinta muuttuu, piirretään ottelut uudelleen. onchange eikä addEventListener: suodattimet
  // piirretään uudelleen sarjan vaihtuessa, eikä käsittelijöitä saa kertyä monta
  suodattimet.onchange = tapahtuma => {
    if (onNhl()) {
      pelaajaValinnat.nimi = document.getElementById("nhl-nimi").value;
      pelaajaValinnat.negatiiviset = document.getElementById("nhl-miinus").checked;
      if (tapahtuma.target.id.startsWith("nhl-")) return naytaOttelut();
    }
    const kohde = tapahtuma.target;
    if (kohde.id === "valitse-ottelu") pelaajaValinnat.ottelu = kohde.value;
    else if (kohde.id === "valitse-vetotyyppi") pelaajaValinnat.vetotyyppi = kohde.value;
    else if (kohde.id === "vain-nousijat") pelaajaValinnat.vainNousijat = kohde.checked;
    else if (kohde.id === "valitse-jarjestys") pelaajaValinnat.jarjestys = kohde.value;
    else if (kohde.id === "valitse-paras") pelaajaValinnat.parasYhtio = kohde.value;
    else return;
    naytaOttelut();
  };
}

// ---------- Näkymä: ottelukortit ja pelaajataulukot ----------

// Onko tälle pelaajalle jo tallennettu veto tästä vetotyypistä tähän otteluun?
function onPelattu(ottelu, pelaajaId, vetotyyppi) {
  const { tyyppi, raja } = puraVetotyyppi(vetotyyppi);
  return pelaajaData.vedot.some(veto => (veto.avain ? veto.avain === ottelu.avain : veto.pvm === pelaajaData.ennusteet.pvm) &&
    veto.pelaaja_id === pelaajaId && veto.tyyppi === tyyppi && veto.raja === raja);
}

// Pienet "tn + rajakerroin" -solut yleiskatsaukseen
// Todennäköisyys ja rajakerroin omiin sarakkeisiinsa, samaan tapaan kuin valitulla vetotyypillä
// Todennäköisyys ja rajakerroin omiin sarakkeisiinsa. Pienellä alla mallin oma tn
// (tai "vain malli", jos Kambilla ei ole reilua tn:ää) ja Kambin kerroin.
function tnSolu(t) {
  const alla = t.sidottu ? "malli " + tnTekstina(t.malli) : "vain malli";
  const kambi = t.kambi ? `<div class="kambi-tieto">${KAMBI_YHTIO} ${desimaali(t.kambi.kerroin, 2)}</div>` : "";
  return `<td>${tnTekstina(t.tn)}<div class="kambi-tieto">${alla}</div></td>` +
         `<td>${rajakerroinTekstina(t.tn)}${kambi}</td>`;
}

// Yhtiöiden kertoimet omiin sarakkeisiinsa, paras korostettuna. Kerroinkenttään oma
// syötetty kerroin, muuten paras yhtiön kerroin (ja tallennuslomakkeeseen sen yhtiö).
function kerroinSarakkeet(ottelu, pelaaja, vetotyyppi) {
  let omaKerroin = omaHinta(kerroinAvain(pelaaja.id, vetotyyppi, ottelu), ottelu);
  const kaikki = kaikkiKertoimet(ottelu, pelaaja, vetotyyppi);
  const parasYhtio = kaikki.reduce((p, k) => (!p || k.kerroin > p.kerroin ? k : p), null);
  const yhtioSolut = [KAMBI_YHTIO].concat(MUUT_YHTIOT).map(yhtio => {
    const k = kaikki.find(x => x.yhtio === yhtio);
    const muu = !k && !jatkoaikaVahvistettu(yhtio, vetotyyppi) &&
      etsiPelaajanKertoimet(pelaajaData.muut[yhtio].kertoimet[ottelu.avain], ottelu, pelaaja, yhtio)[vetotyyppi];
    if (muu) {
      return `<td class="valittu" title="Yhtiön jatkoaikasääntöä ei ole vahvistettu: ei mukana vertailussa">(${desimaali(muu.kerroin, 2)})</td>`;
    }
    const paras = k && parasYhtio && parasYhtio.yhtio === yhtio && kaikki.length > 1;
    return `<td class="valittu${paras ? " paras" : ""}">${k ? desimaali(k.kerroin, 2) : "–"}</td>`;
  }).join("");
  if (onNhl() && parasYhtio && parasYhtio.kerroin >= lueKerroin(omaKerroin)) omaKerroin = "";
  const kerroinTeksti = omaKerroin || (parasYhtio ? desimaali(parasYhtio.kerroin, 2) : "");
  const lahde = !omaKerroin && parasYhtio ? parasYhtio.yhtio : "";
  const kambiTieto = lahde ? `<div class="kambi-tieto">${suojaa(lahde)}</div>` : "";
  return { yhtioSolut, kerroinTeksti, lahde, kambiTieto };
}

function pelaajaRivi(ottelu, pelaaja) {
  const vetotyyppi = pelaajaValinnat.vetotyyppi;
  const valittu = pelaajanTn(ottelu, pelaaja, vetotyyppi);
  const tn = valittu.tn;
  const kausi = pelaaja.kausi || {};
  const viime = pelaaja.viime || {};

  // Nousija = mallin pisteodotus on selvästi yli pelaajan tason ennen tätä kautta
  let nousija = "";
  if (pelaaja.nousija && typeof pelaaja.nousija.nosto === "number") {
    const nosto = Math.round(pelaaja.nousija.nosto * 100);
    const etumerkki = nosto > 0 ? "+" : "";
    nousija = ` <span class="nousija" title="Mallin pisteodotus on ${nosto} % korkeampi kuin pelaajan taso ennen tätä kautta">▲ ${etumerkki}${nosto} %</span>`;
  }
  const pelattu = onPelattu(ottelu, pelaaja.id, vetotyyppi)
    ? ` <span class="pelattu" title="Tästä on jo tallennettu veto">pelattu</span>` : "";
  const { yhtioSolut, kerroinTeksti, lahde, kambiTieto } = kerroinSarakkeet(ottelu, pelaaja, vetotyyppi);

  return `
    <tr data-avain="${suojaa(ottelu.avain)}" data-id="${suojaa(pelaaja.id)}" data-tyyppi="${vetotyyppi}"${lahde ? ` data-lahde="${suojaa(lahde)}"` : ""}>
      <td class="nimi">${suojaa(pelaaja.nimi)}${nousija}${pelattu}</td>
      <td>${suojaa(pelaaja.joukkue)}</td>
      <td>${suojaa(pelaaja.pp)}</td>
      <td>${suojaa(pelaaja.ketju)}</td>
      <td>${suojaa(kausi.ottelut)} / ${suojaa(kausi.maalit)} / ${suojaa(kausi.syotot)} / ${suojaa(kausi.pisteet)}</td>
      <td>${suojaa(viime.maalit)}+${suojaa(viime.syotot)} (${suojaa(viime.ottelut)} o)</td>
      ${tnSolu(pelaajanTn(ottelu, pelaaja, "maalit_1"))}
      ${tnSolu(pelaajanTn(ottelu, pelaaja, "syotot_1"))}
      ${tnSolu(pelaajanTn(ottelu, pelaaja, "pisteet_1"))}
      <td class="valittu">${tnTekstina(tn)}<div class="kambi-tieto">${valittu.sidottu
        ? "malli " + tnTekstina(valittu.malli) : "vain malli"}</div></td>
      <td class="valittu">${rajakerroinTekstina(tn)}</td>
      ${yhtioSolut}
      <td class="valittu"><input class="kerroin-syotto" type="text" inputmode="decimal"
        autocomplete="off" placeholder="kerroin" value="${suojaa(kerroinTeksti)}">${kambiTieto}</td>
      <td class="valittu value-solu"></td>
      <td class="tallenna-solu"></td>
    </tr>`;
}

// Taulukon järjestys: todennäköisin ensin, tai suurin ero Kambin kertoimeen = Kambin kerroin
// lähimpänä rajakerrointa tai sen yli (Kambin value). Kärjessä muiden yhtiöiden kertoimet
// ylittävät rajan todennäköisimmin. Pelaajat ilman Kambin kerrointa viimeisenä.
function jarjestysArvo(ottelu, pelaaja, vetotyyppi, jarjestys) {
  const t = pelaajanTn(ottelu, pelaaja, vetotyyppi);
  const tapa = jarjestys || pelaajaValinnat.jarjestys;
  if (onAlkanut(ottelu)) return t.tn || 0;            // ei valueta live-kertoimista
  if (tapa === "kambi") {
    return t.kambi && typeof t.tn === "number" ? t.tn * t.kambi.kerroin - 1 : -9;
  }
  if (tapa === "value") {
    const paras = pelaajanKerroin(ottelu, pelaaja, vetotyyppi);
    return paras && typeof t.tn === "number" ? t.tn * paras.kerroin - 1 : -9;
  }
  return t.tn || 0;
}

// Erota myös siirretyt ottelut. Historiallisia havaintoja ei lueta nykyhinnoiksi.
function lisaaHintapiste(kartta, o, p, a, y, aika, hinta) {
  const ms = Date.parse(aika), alku = Date.parse(o.alkaa);
  if (!(ms < alku && ms <= Date.now() && ms >= Date.now() - KUVA_SAILYTYS_PV * 86400000) ||
      !Number.isFinite(hinta) || hinta <= 1 || !Object.hasOwn(VETOTYYPIT,a)) return;
  const avain = JSON.stringify([o.avain,alku,String(p.id),a,y,"JA"]);
  const r = kartta[avain] ||= {alku,nimi:p.nimi,peli:o.koti + " – " + o.vieras,a,y,pisteet:[]};
  const viime = r.pisteet.at(-1);
  if (!viime || viime[0] < ms) r.pisteet.push([ms,hinta]);
  else if (ms < viime[0] && !r.pisteet.some(x=>x[0] === ms)) {
    r.pisteet.push([ms,hinta]);
    r.pisteet.sort((x,z)=>x[0]-z[0]);
  }
}

function hintayhteenveto(r) {
  const alku = r.pisteet[0], loppu = r.pisteet.at(-1);
  const paattyi = Date.now() >= r.alku;
  const clv = paattyi && loppu[0] > alku[0] && r.alku - loppu[0] <= KERROIN_IKA_H * 3600000
    ? (alku[1] / loppu[1] - 1) * 100 : null;
  return {alku,loppu,paattyi,clv};
}

function seurantaAvain() { return "hinnat_ja_v1_" + pelaajaValinnat.sarja; }

function selaimenHinnat() {
  try {
    const data = JSON.parse(lueMuisti(seurantaAvain()) || "{}");
    const raja = Date.now() - KUVA_SAILYTYS_PV * 86400000;
    return Object.fromEntries(Object.entries(data).filter(([,r]) => r.pisteet.at(-1)[0] >= raja));
  } catch { return {}; }
}

// Selaimen muisti on yhteinen kaikille tiedoille (noin 5 miljoonaa merkkiä). Jos hintahistoria täyttäisi sen, itse
// syötetyt hinnat eivät tallentuisi. Raja karsii vanhimmat ottelut.
const SEURANTA_MAX = 1500000;
function seurantaTekstiksi(kartta) {
  const teksti = JSON.stringify(kartta);
  if (teksti.length <= SEURANTA_MAX) return teksti;
  const rivit = Object.entries(kartta).sort((x, y) => y[1].alku - x[1].alku);
  return JSON.stringify(Object.fromEntries(rivit.slice(0, Math.floor(rivit.length * 0.9 * SEURANTA_MAX / teksti.length))));
}

let seurantaVirhe = false;
function kirjaaHinnat() {
  const kartta = selaimenHinnat();
  for (const o of pelaajaData.ennusteet.ottelut || []) {
    if (o.paattynyt || !(Date.parse(o.alkaa) > Date.now())) continue;
    for (const p of o.pelaajat || []) {
      for (const a of sarjanVetotyypit()) {
        for (const k of kaikkiKertoimet(o,p,a)) {
          // NHL:n Unibet ja Veikkaus tallentuvat palvelimelle (nhl_hintahistoria.json)
          if (pelaajaData.ennusteet.hinnat && [KAMBI_YHTIO, "Veikkaus"].includes(k.yhtio)) continue;
          lisaaHintapiste(kartta,o,p,a,k.yhtio,k.aika,k.kerroin);
        }
      }
    }
  }
  try {
    localStorage.setItem(seurantaAvain(),seurantaTekstiksi(kartta));
    seurantaVirhe = false;
  } catch { seurantaVirhe = true; }
  naytaSeuranta();
}

// Palvelimen hintahistoria ladataan vasta, kun osio avataan: tiedosto on suuri
let palvelinHinnat = [];
async function lataaSeuranta() {
  palvelinHinnat = [];
  if (!onNhl() || !document.getElementById("hintaseuranta")?.open) return;
  const e = pelaajaData.ennusteet;
  const vastaus = await haeTiedosto("nhl_hintahistoria.json");
  if (e !== pelaajaData.ennusteet || !Array.isArray(vastaus.data)) return;
  palvelinHinnat = vastaus.data;
  naytaSeuranta();
}

function naytaSeuranta() {
  const osio = document.getElementById("hintaseuranta");
  if (!osio?.open) return;
  const kartta = selaimenHinnat();
  if (onNhl()) for (const h of palvelinHinnat) {
    for (const [avain, peli] of Object.entries(h.pelit || {})) {
      for (const p of peli.pelaajat) {
        const hinnat = h.kertoimet[avain]?.[p.nimiavain] || {};
        for (const [a,k] of Object.entries(hinnat)) lisaaHintapiste(kartta,peli,p,a,h.yhtio,h.haettu,k.kerroin);
      }
    }
  }
  const haku = vertailunimi(document.getElementById("hintahaku").value);
  const rivit = Object.values(kartta).filter(r => vertailunimi([r.nimi,r.peli,r.y,VETOTYYPIT[r.a]].join(" ")).includes(haku))
    .sort((a,b) => b.pisteet.at(-1)[0] - a.pisteet.at(-1)[0]);
  const aika = t => new Date(t).toLocaleString("fi-FI",{timeZone:"Europe/Helsinki",dateStyle:"short",timeStyle:"short"});
  const piste = ([ms,h]) => desimaali(h,2) + " · " + aika(ms);
  document.getElementById("hintarivit").innerHTML = (seurantaVirhe ? "<p>Selaintallennus epäonnistui.</p>" : "") +
    (rivit.length ? `<p>${rivit.length} markkinaa</p>` : "<p>Ei havaintoja.</p>") +
    rivit.map(r => {
      const {alku,loppu,paattyi,clv} = hintayhteenveto(r);
      const liike = loppu[1] > alku[1] ? "↑" : loppu[1] < alku[1] ? "↓" : "→";
      return `<details class="ohje"><summary>${suojaa(r.nimi)} · ${VETOTYYPIT[r.a]} · ${suojaa(r.y)}
        · ${desimaali(alku[1],2)} ${liike} ${desimaali(loppu[1],2)} · CLV ${clv === null ? "–" : prosenttina(clv)}</summary>
        <p>${suojaa(r.peli)} · ${aika(r.alku)}</p><p>Ensimmäinen ${piste(alku)}</p>
        ${r.pisteet.slice(1).map((x,i) => x[1] === r.pisteet[i][1] ? "" : `<div>${x[1] > r.pisteet[i][1] ? "↑" : "↓"} ${piste(x)}</div>`).join("")}
        <p>${paattyi ? "Viimeinen ennen alkua" : "Viimeisin havainto"} ${piste(loppu)}</p></details>`;
    }).join("");
}

function vertailurivit(ottelut, f) {
  const rivit = [];
  const haku = vertailunimi(f.haku);
  for (const o of ottelut) {
    if (o.paattynyt || !(Date.parse(o.alkaa) > Date.now()) || (f.vahvistettu && !o.kokoonpano)) continue;
    for (const p of o.pelaajat || []) {
      if (onPoissaolo(p) || (haku && !vertailunimi([p.nimi,o.koti,o.vieras].join(" ")).includes(haku))) continue;
      for (const a of sarjanVetotyypit()) {
        if (!(p.tn?.[a] > 0 && p.tn[a] <= 1)) continue;
        const hinnat = kaikkiKertoimet(o,p,a).filter(k => Number.isFinite(k.kerroin) && k.kerroin > 1);
        if (!hinnat.length) continue;
        const paras = hinnat.sort((x,y) => y.kerroin - x.kerroin)[0];
        const k = Object.fromEntries(hinnat.map(h => [h.yhtio,h]));
        const epic = k.EpicBet?.kerroin;
        const valittu = f.vain || f.parempi ? epic : paras.kerroin;
        if (!valittu || (f.parempi && !(epic > k.Unibet?.kerroin)) || (f.kerroin && valittu < 1.6)) continue;
        const t = pelaajanTn(o,p,a);
        const value = (t.tn * valittu - 1) * 100;
        if (t.tn < f.tn || (f.value !== "" && value + 1e-8 < Number(f.value))) continue;
        rivit.push({o,p,a,k,paras,t,value,epicValue:epic ? laskeValue(t.tn,epic) : null});
      }
    }
  }
  return rivit.sort((x,y) => f.sort === "tn" ? y.t.tn - x.t.tn : y.value - x.value);
}

function naytaVertailu() {
  const alue = document.getElementById("epic-vertailu");
  if (!alue?.open || !pelaajaData.ennusteet) return;
  const kentta = id => document.getElementById("ev-" + id);
  const f = {vain:kentta("vain").checked,parempi:kentta("parempi").checked,kerroin:kentta("kerroin").checked,
    vahvistettu:kentta("vahvistettu").checked,tn:Number(kentta("tn").value),value:kentta("value").value,
    sort:kentta("sort").value,haku:kentta("haku").value};
  for (const osa of document.querySelectorAll("#ev-saanto [data-sarja]")) osa.hidden = osa.dataset.sarja !== pelaajaValinnat.sarja;
  const rivit = vertailurivit(pelaajaData.ennusteet.ottelut || [], f);
  kentta("ohje").textContent = rivit.length + " kohdetta · Kerroin- ja value-rajat koskevat " +
    (f.vain || f.parempi ? "EpicBetiä." : "parasta yhtiötä.") +
    " Laskenta käyttää yhdistettyä arviota, jos se on saatavilla. Muuten käytetään mallia. Ajat ovat Suomen aikaa." +
    (onNhl() ? " Laukaus 1+: malli on vähän laukovilla noin 2 %-yksikköä liian optimistinen." : "");
  if (!rivit.length) {
    const epic = pelaajaData.muut.EpicBet;
    kentta("rivit").textContent = (f.vain || f.parempi) && !kertoimiaYhteensa(epic.kertoimet)
      ? "EpicBetin pelaajahintoja ei ole nyt saatavilla. Tila näkyy tämän sivun alussa."
      : "Ei suodattimiin sopivia tuoreita hintoja.";
    return;
  }
  const prosentti = x => x == null ? "–" : `<b class="${x > 0 ? "plus" : x < 0 ? "miinus" : ""}">${prosenttina(x)}</b>`;
  const yhtiot = ["EpicBet","Unibet","Veikkaus","Coolbet"];
  kentta("rivit").innerHTML = `<div class="taulukko-vieritys"><table class="pelaajataulukko">
    <thead><tr><th class="nimi">Pelaaja</th><th>Kohde</th><th>EpicBet value</th><th>Paras</th><th>Malli</th>
    <th>Yhdistetty</th><th>Raja</th>${yhtiot.map(y=>`<th>${y}</th>`).join("")}<th>Kokoonpano</th></tr></thead>
    <tbody>${rivit.map(({o,p,a,k,paras,t,epicValue}) => {
      const vastus = p.joukkue === o.koti ? o.vieras : o.koti;
      return `<tr><td class="nimi">${suojaa(p.nimi)}<div class="kambi-tieto">${suojaa(p.joukkue)}</div></td>
        <td>${VETOTYYPIT[a]}<div class="kambi-tieto">vs. ${suojaa(vastus)} · ${paivaSuomeksi(o.alkaa)} ${kelloSuomeksi(o.alkaa)}</div></td>
        <td>${prosentti(epicValue)}</td><td>${desimaali(paras.kerroin,2)} · ${suojaa(paras.yhtio)}<br>${prosentti(laskeValue(t.tn,paras.kerroin))}</td>
        <td>${tnTekstina(t.malli)}</td><td>${t.sidottu ? tnTekstina(t.tn) : "–"}</td><td>${rajakerroinTekstina(t.tn)}</td>
        ${yhtiot.map(y => k[y] ? `<td>${desimaali(k[y].kerroin,2)}<div class="kambi-tieto">${paivaSuomeksi(k[y].aika)} ${kelloSuomeksi(k[y].aika)}</div></td>` : "<td>–</td>").join("")}
        <td>${o.kokoonpano ? "Vahvistettu" : "Oletettu"}</td></tr>`;
    }).join("")}</tbody></table></div>`;
}

function naytaOttelut() {
  kirjaaHinnat();
  naytaVertailu();
  const e = pelaajaData.ennusteet;
  const vetotyyppi = pelaajaValinnat.vetotyyppi;
  const tyypinNimi = VETOTYYPIT[vetotyyppi];
  const viimePelit = e.viime_pelit || "";

  // Vihjeiden määrä otteluittain otsikkoriville
  const vihjeita = {};
  if (pelaajaData.kambiTila !== "haetaan") {
    for (const v of laskeVihjeet()) vihjeita[v.ottelu.avain] = (vihjeita[v.ottelu.avain] || 0) + 1;
  }

  let html = "";
  for (const ottelu of e.ottelut || []) {
    if (onNhl() && !ottelu.kokoonpano) continue;
    if (pelaajaValinnat.ottelu !== "kaikki" && pelaajaValinnat.ottelu !== ottelu.avain) continue;

    let sisalto;
    if (!ottelu.kokoonpano) {
      const ennakko = onEnnakko(ottelu)
        ? " Arviot arvatulla kokoonpanolla ovat yllä." : "";
      const syy = onNhl() ? "NHL:n vahvistettua kokoonpanoa ei ole saatavilla."
        : "Kokoonpanoa ei ole vielä julkaistu (julkaistaan pelipäivänä klo 12, ennusteet päivittyvät sen jälkeen useaan kertaan iltapäivällä).";
      sisalto = `<p class="selite">${syy}${ennakko}</p>`;
    } else {
      // Suodatetaan nousijat ja järjestetään todennäköisin ensin
      let pelaajat = (ottelu.pelaajat || []).filter(p => !pelaajaValinnat.vainNousijat || p.nousija);
      if (onNhl()) pelaajat = pelaajat.filter(p => ennakkoSuodatin(ottelu, p, {
        ...pelaajaValinnat.ennakko, ottelu: "", vetotyyppi, haku: pelaajaValinnat.nimi || "",
        minValue: pelaajaValinnat.negatiiviset ? "miinus" : "", minTn: "", kerroin: "", varoitukset: ""
      }));
      if (pelaajaValinnat.parasYhtio === "epic_cool") {
        pelaajat = pelaajat.filter(p => {
          const paras = pelaajanKerroin(ottelu, p, vetotyyppi);
          return paras && (paras.lahde === "EpicBet" || paras.lahde === "Coolbet");
        });
      }
      pelaajat = pelaajat.slice().sort((a, b) => jarjestysArvo(ottelu, b, vetotyyppi) - jarjestysArvo(ottelu, a, vetotyyppi));

      if (pelaajat.length === 0) {
        sisalto = pelaajaValinnat.vainNousijat
          ? `<p class="selite">Ei nousijoita tässä ottelussa.</p>`
          : pelaajaValinnat.parasYhtio === "epic_cool"
          ? `<p class="selite">EpicBet tai Coolbet ei ole paras yhdelläkään pelaajalla. Mukana ovat vain yhtiöt, joiden jatkoaikasääntö on vahvistettu.</p>`
          : `<p class="selite">Ei pelaajia tässä ottelussa.</p>`;
      } else {
        const rivit = pelaajat.map(p => pelaajaRivi(ottelu, p)).join("");
        sisalto = `
          <div class="taulukko-vieritys">
            <table class="pelaajataulukko">
              <thead>
                <tr>
                  <th class="nimi">Nimi</th><th>Joukkue</th><th>PP</th><th>Ketju</th>
                  <th>Kausi O/M/S/P</th><th>Viime ${suojaa(viimePelit)} M+S</th>
                  <th>Maali 1+</th><th>Raja</th><th>Syöttö 1+</th><th>Raja</th><th>Piste 1+</th><th>Raja</th>
                  <th class="valittu">${tyypinNimi}</th><th class="valittu">Raja</th>
                  <th class="valittu">Unibet</th><th class="valittu">Veikkaus</th>
                  <th class="valittu">EpicBet</th><th class="valittu">Coolbet</th>
                  <th class="valittu">Kerroin</th><th class="valittu">Value</th><th></th>
                </tr>
              </thead>
              <tbody>${rivit}</tbody>
            </table>
          </div>`;
      }
    }

    // Myöhässä käynnistynyt ajo voi tuoda sivulle jo alkaneen pelin: merkitään se
    const alkanut = onAlkanut(ottelu) ? " (alkanut)" : "";

    const odotetut = Array.isArray(ottelu.odotetut_maalit)
      ? `<p class="selite">Odotetut maalit (60 min) ${desimaali(ottelu.odotetut_maalit[0], 2)} – ${desimaali(ottelu.odotetut_maalit[1], 2)}</p>`
      : "";

    // Kortti on kiinni, ellei käyttäjä ole avannut sitä tai valinnut vain tämän ottelun
    const auki = pelaajaValinnat.ottelu === ottelu.avain || pelaajaValinnat.auki.has(ottelu.avain);
    const maara = ottelu.kokoonpano ? (ottelu.pelaajat || []).length + " pelaajaa"
      : onEnnakko(ottelu) ? "kokoonpano ei vielä julki · arviot yllä" : "ei kokoonpanoa";
    const vihjeTeksti = vihjeita[ottelu.avain] ? ` · <span class="plus">${vihjeita[ottelu.avain]} vihjettä</span>` : "";
    // Yhtiöt julkaisevat Liigan pelaajavedot yleensä 1–2 päivää ennen ottelua
    const vetoja = Object.keys(pelaajaData.kambi[ottelu.avain] || {}).length +
      MUUT_YHTIOT.reduce((n, y) => n + Object.keys(pelaajaData.muut[y].kertoimet[ottelu.avain] || {}).length, 0);
    const tulevat = pelaajaData.kambiTila !== "haetaan" && vetoja === 0 ? " · ei vielä pelaajavetoja" : "";
    html += `
      <details class="peli-kortti ottelukortti" data-avain="${suojaa(ottelu.avain)}"${auki ? " open" : ""}>
        <summary>
          <span class="peli-nimi">${suojaa(ottelunNimi(ottelu))}${alkanut}</span>
          <span class="peli-info">${maara}${vihjeTeksti}${tulevat}</span>
        </summary>
        ${odotetut}
        ${sisalto}
      </details>`;
  }

  if (html === "") {
    html = onNhl() ? "" : `<div class="viestikortti">Tälle päivälle ei ole otteluita.</div>`;
  }

  const kohde = document.getElementById("pelaaja-ottelut");
  kohde.innerHTML = html;

  // Lasketaan valuet valmiiksi syötetyille kertoimille
  for (const rivi of kohde.querySelectorAll("tr[data-id]")) {
    paivitaValue(rivi);
  }

  naytaVihjeet();
  naytaTarkistettavat();
  naytaEnnakko();
}

// ---------- Näkymä: Ennakko value pelaajat ----------
// Ottelut, joiden kokoonpanoa ei ole vielä julkaistu: pelaajamalli.py on laskenut ennusteet
// olettaen joukkueen edellisen pelin kokoonpanon. Value lasketaan samoin kuin pelipäivänä
// (90 % Kambin reilusta tn:stä), joten Kambin ennakkokertoimet riittävät vertailuun.
// Taustasarakkeet ovat tietoa, eivät erillinen signaali: malli ja markkina huomioivat ne jo.

// 1154 sekuntia -> "19:14"
function peliaikaTekstina(sekunnit) {
  if (typeof sekunnit !== "number") return "–";
  const s = Math.round(sekunnit);
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
}

// Value ≥ VALUE_KOROSTUS parhaalla tiedossa olevalla kertoimella?
function onValuePelaaja(ottelu, pelaaja, vetotyyppi) {
  if (onAlkanut(ottelu) || onPoissaolo(pelaaja)) return false;
  const paras = pelaajanKerroin(ottelu, pelaaja, vetotyyppi);
  const tn = pelaajanTn(ottelu, pelaaja, vetotyyppi).tn;
  return Boolean(paras) && typeof tn === "number" && tn * paras.kerroin >= 1 + VALUE_KOROSTUS;
}

// Voimassa oleva poissaolomerkintä (pelaajauutiset.py). ristiriita = pelaaja on pelannut merkinnän jälkeen
function onPoissaolo(pelaaja) {
  return Boolean(pelaaja.poissaolo) && !pelaaja.poissaolo.ristiriita;
}

// Pelaajan pelimäärä mallin pohjana
function pohjaPelit(pelaaja) {
  const tausta = pelaaja.tausta || {};
  return typeof tausta.pelit === "number" ? tausta.pelit : (pelaaja.kausi || {}).ottelut || 0;
}

// Luotettava = markkinan arvio on saatavilla, eikä pelaajalla ole poissaolomerkintää,
// roolin muutosta tai liian vähän pelejä
function onLuotettava(ottelu, pelaaja, vetotyyppi) {
  const luottamus = pelaaja.luottamus || {};
  return pelaajanTn(ottelu, pelaaja, vetotyyppi).sidottu && !onPoissaolo(pelaaja) &&
    luottamus.sama_ketju_3 !== false && !luottamus.peliaika_muuttunut && pohjaPelit(pelaaja) >= PERUSTELU_MIN_PELIT;
}

// Ennakko-osion suodattimet (ks. pelaajaValinnat.ennakko)
function ennakkoSuodatin(ottelu, pelaaja, valinnat) {
  if (valinnat.ottelu && valinnat.ottelu !== ottelu.avain) return false;
  const haku = vertailunimi(valinnat.haku);
  if (haku && !vertailunimi(pelaaja.nimi + " " + pelaaja.joukkue).includes(haku)) return false;
  if (valinnat.varoitukset === "ei" && !onLuotettava(ottelu, pelaaja, valinnat.vetotyyppi)) return false;
  const tn = pelaajanTn(ottelu, pelaaja, valinnat.vetotyyppi).tn;
  if (valinnat.minTn !== "" && !(tn >= Number(valinnat.minTn))) return false;
  if (valinnat.minValue === "" && valinnat.kerroin === "") return true;
  const paras = pelaajanKerroin(ottelu, pelaaja, valinnat.vetotyyppi);
  if (!paras) return false;
  if (valinnat.kerroin !== "") {
    const [alin, ylin] = valinnat.kerroin.split("-").map(Number);
    if (paras.kerroin < alin || paras.kerroin >= ylin) return false;
  }
  if (valinnat.minValue === "miinus") return !onAlkanut(ottelu) && typeof tn === "number" && tn * paras.kerroin < 1;
  return valinnat.minValue === "" ||
    (!onAlkanut(ottelu) && typeof tn === "number" && laskeValue(tn, paras.kerroin) >= Number(valinnat.minValue));
}

function ennakkoRivi(ottelu, pelaaja, vetotyyppi) {
  const t = pelaajanTn(ottelu, pelaaja, vetotyyppi);
  const tausta = pelaaja.tausta || {};
  const luottamus = pelaaja.luottamus || {};
  const nousija = pelaaja.nousija && typeof pelaaja.nousija.nosto === "number"
    ? ` <span class="nousija" title="Mallin pisteodotus on selvästi korkeampi kuin pelaajan taso ennen tätä kautta">▲ +${Math.round(pelaaja.nousija.nosto * 100)} %</span>` : "";
  const vaihtunut = luottamus.sama_ketju_3 === false
    ? ` <span class="ketju-vaihtunut" title="Pelaaja ei pelannut samassa ketjussa joukkueen kolmessa viime pelissä: rooli voi vaihtua">⚠ ketju vaihtunut</span>`
    : luottamus.peliaika_muuttunut
    ? ` <span class="ketju-vaihtunut" title="3 viime pelin peliaika poikkeaa yli 15 % 10 viime pelin tasosta: rooli on voinut vaihtua">⚠ peliaika muuttunut</span>` : "";
  const poissaolo = onPoissaolo(pelaaja)
    ? ` <span class="ketju-vaihtunut" title="Pelaaja on poissaololistalla: varmista, että hän pelaa">⚠ ${suojaa(pelaaja.poissaolo.tila)}</span>` : "";
  // Mallin 80 %:n väli (vain NHL): pelaajan tahdin epävarmuus
  const vali = (pelaaja.vali || {})[vetotyyppi];
  const valiTeksti = vali ? `<div class="kambi-tieto">mallin väli ${tnTekstina(vali[0])} – ${tnTekstina(vali[1])}</div>` : "";
  const laukaukset = typeof tausta.l5 === "number"
    ? `<div class="kambi-tieto">${desimaali(tausta.l5, 1)} laukausta</div>` : "";
  const pelattu = onPelattu(ottelu, pelaaja.id, vetotyyppi)
    ? ` <span class="pelattu" title="Tästä on jo tallennettu veto">pelattu</span>` : "";
  const { yhtioSolut, kerroinTeksti, lahde, kambiTieto } = kerroinSarakkeet(ottelu, pelaaja, vetotyyppi);
  const pelit = typeof tausta.pelit === "number" && tausta.pelit < 10
    ? `<div class="kambi-tieto">${tausta.pelit} peliä</div>` : "";
  const ppg = typeof tausta.ppg === "number" ? desimaali(tausta.ppg, 2) : "–";
  const osuma = typeof tausta.osuma === "number" ? Math.round(tausta.osuma * 100) + " %" : "–";

  return `
    <tr data-avain="${suojaa(ottelu.avain)}" data-id="${suojaa(pelaaja.id)}" data-tyyppi="${vetotyyppi}"${lahde ? ` data-lahde="${suojaa(lahde)}"` : ""}>
      <td class="nimi">${suojaa(pelaaja.nimi)}${nousija}${poissaolo}${vaihtunut}${pelattu}</td>
      <td>${suojaa(pelaaja.joukkue)}</td>
      <td>${suojaa(tausta.rooli_ed || (pelaaja.pp + pelaaja.ketju))}</td>
      <td>${suojaa(tausta.p5)} / ${suojaa(tausta.p10)}${pelit}</td>
      <td>${ppg}</td>
      <td>${osuma}</td>
      <td>${peliaikaTekstina(tausta.toi5)}${laukaukset}</td>
      <td class="valittu">${tnTekstina(t.tn)}<div class="kambi-tieto">${t.sidottu
        ? "malli " + tnTekstina(t.malli) : "vain malli"}</div>${valiTeksti}</td>
      <td class="valittu">${rajakerroinTekstina(t.tn)}</td>
      ${yhtioSolut}
      <td class="valittu"><input class="kerroin-syotto" type="text" inputmode="decimal"
        autocomplete="off" placeholder="kerroin" value="${suojaa(kerroinTeksti)}">${kambiTieto}</td>
      <td class="valittu value-solu"></td>
      <td class="tallenna-solu"></td>
    </tr>`;
}

function naytaEnnakko() {
  const kohde = document.getElementById("pelaaja-ennakko");
  if (!kohde || !pelaajaData.ennusteet) return;
  const ottelut = (pelaajaData.ennusteet.ottelut || []).filter(o => onEnnakko(o) && (!onNhl() || vihjeOttelu(o)));
  if (ottelut.length === 0) {
    kohde.innerHTML = "";             // kaikilla otteluilla on kokoonpano (tai ei tulevia otteluita)
    return;
  }

  const valinnat = pelaajaValinnat.ennakko;
  if (valinnat.ottelu && !ottelut.some(o => o.avain === valinnat.ottelu)) valinnat.ottelu = "";
  const vetotyyppi = valinnat.vetotyyppi;
  const vaihtoehdot = (valittu, lista) => lista.map(([a, nimi]) =>
    `<option value="${a}"${a === valittu ? " selected" : ""}>${nimi}</option>`).join("");
  const valueVaihtoehdot = vaihtoehdot(valinnat.minValue,
    [["", "Kaikki"], ...(onNhl() ? [["miinus", "Vain negatiiviset"]] : []), ["-5", "≥ −5 %"], ["0", "≥ 0 %"], ["5", "≥ 5 %"]]);
  const tnVaihtoehdot = vaihtoehdot(valinnat.minTn,
    [["", "Kaikki"], ["0.2", "≥ 20 %"], ["0.35", "≥ 35 %"], ["0.5", "≥ 50 %"]]);
  const kerroinVaihtoehdot = vaihtoehdot(valinnat.kerroin,
    [["", "Kaikki"], ["1-2", "Alle 2,00"], ["2-3", "2,00–2,99"], ["3-Infinity", "3,00 tai yli"]]);
  const varoitusVaihtoehdot = vaihtoehdot(valinnat.varoitukset, [["", "Kaikki"], ["ei", "Vain ilman varoituksia"]]);
  const tyyppiVaihtoehdot = sarjanVetotyypit().map(a =>
    `<option value="${a}"${a === vetotyyppi ? " selected" : ""}>${VETOTYYPIT[a]}</option>`).join("");
  const jarjestykset = [["value", "Paras value"], ["tn", "Todennäköisin ensin"], ["kambi", "Suurin ero Kambin kertoimeen"]];
  const jarjestysVaihtoehdot = jarjestykset.map(([a, nimi]) =>
    `<option value="${a}"${a === valinnat.jarjestys ? " selected" : ""}>${nimi}</option>`).join("");

  let valueYhteensa = 0;
  const kortit = ottelut.map(ottelu => {
    const pelaajat = (ottelu.pelaajat || []).slice().sort((a, b) =>
      jarjestysArvo(ottelu, b, vetotyyppi, valinnat.jarjestys) - jarjestysArvo(ottelu, a, vetotyyppi, valinnat.jarjestys));
    const nakyvat = pelaajat.filter(p => ennakkoSuodatin(ottelu, p, valinnat));
    const valueMaara = nakyvat.filter(p => onValuePelaaja(ottelu, p, vetotyyppi)).length;
    valueYhteensa += valueMaara;
    if (nakyvat.length === 0) return "";          // suodattimet piilottavat koko ottelun
    const auki = pelaajaValinnat.auki.has(ottelu.avain);
    const vahdit = Array.isArray(ottelu.oletetut_vahdit) && ottelu.oletetut_vahdit.some(Boolean)
      ? `<p class="selite">Oletetut maalivahdit: ${suojaa(ottelu.oletetut_vahdit[0] || "–")} – ${suojaa(ottelu.oletetut_vahdit[1] || "–")}
        (eniten aloituksia viidestä viime pelistä)</p>` : "";
    const vetoja = Object.keys(pelaajaData.kambi[ottelu.avain] || {}).length +
      MUUT_YHTIOT.reduce((n, y) => n + Object.keys(pelaajaData.muut[y].kertoimet[ottelu.avain] || {}).length, 0);
    const info = pelaajaData.kambiTila === "haetaan" ? "haetaan kertoimia..."
      : pelaajaData.kambiTila === "pois" && valueMaara === 0 ? "kertoimien haku pois päältä"
      : vetoja === 0 ? "ei vielä pelaajavetoja"
      : valueMaara > 0 ? `<span class="plus">${valueMaara} value ≥ ${Math.round(VALUE_KOROSTUS * 100)} %</span>` : "ei valueta";
    return `
      <details class="peli-kortti ottelukortti ennakko-ottelu" data-avain="${suojaa(ottelu.avain)}"${auki ? " open" : ""}>
        <summary>
          <span class="peli-nimi">${suojaa(ottelunNimi(ottelu))}</span>
          <span class="peli-info">${onNhl() ? "Oletettu · " : ""}${nakyvat.length} pelaajaa · ${info}</span>
        </summary>
        ${vahdit}
        <div class="taulukko-vieritys">
          <table class="pelaajataulukko">
            <thead>
              <tr>
                <th class="nimi">Nimi</th><th>Joukkue</th><th>Ketju ed.</th><th>P 5 / 10</th>
                <th>P/peli</th><th>Osuma</th><th>Peliaika 5</th>
                <th class="valittu">${VETOTYYPIT[vetotyyppi]}</th><th class="valittu">Raja</th>
                <th class="valittu">Unibet</th><th class="valittu">Veikkaus</th>
                <th class="valittu">EpicBet</th><th class="valittu">Coolbet</th>
                <th class="valittu">Kerroin</th><th class="valittu">Value</th><th></th>
              </tr>
            </thead>
            <tbody>${nakyvat.map(p => ennakkoRivi(ottelu, p, vetotyyppi)).join("")}</tbody>
          </table>
        </div>
      </details>`;
  }).join("");

  const rajausAuki = kohde.querySelector("details.rajaus[open]") !== null;      // pysyy auki, kun lista piirretään uudelleen
  kohde.innerHTML = `
    <div class="peli-kortti ennakkokortti">
      <h2>📅 Tulevat pelit, kokoonpano arvattu <span class="lukumaara">${valueYhteensa}</span></h2>
      <p class="ennakko-varoitus">⚠ ${onNhl() ? NHL_VAROITUS : ENNAKKO_VAROITUS}</p>
      ${onNhl() ? ohje(`Ennuste = pelaajan maali-, syöttö- ja laukaustahti erikseen ylivoimalla ja muussa pelissä ×
        odotettu peliaika (3 ja 20 viime peliä) × vastustajan puolustus, koti/vieras ja väsymys (pelasiko joukkue
        eilen). Laukauksissa vastustaja huomioidaan sen päästämien laukausten mukaan. Ylivoimapiste = maali tai syöttö
        joukkueen ylivoimalla. Kokoonpanoksi on
        oletettu joukkueen edellisen pelin pelaajat, jotka ovat yhä joukkueessa. Todennäköisyydestä
        ${Math.round(markkinaPaino() * 100)} % tulee Kambin reilusta todennäköisyydestä, kun se on saatavilla.
        <b>Mallin väli</b> = pelkän matemaattisen mallin 80 %:n väli, kun vain pelaajan tahti on epävarma: todellinen epävarmuus on suurempi.
        Vedot sisältävät jatkoajan, eivät voittolaukauksia. Vertaa vain saman pelaajan samaa yli-rajaa. Omat hinnat vanhenevat kolmessa tunnissa.
        Poissaololistalla olevaa pelaajaa ei lasketa value-määrään, mutta hänen lukujaan ei muuteta.
        <b>Ilman varoituksia</b> = markkinan arvio on saatavilla, pohjana vähintään ${PERUSTELU_MIN_PELIT} peliä, eikä
        poissaolomerkintää tai peliajan muutosta ole.`)
      : ohje(`Otteluille, joiden kokoonpanoa ei ole vielä julkaistu (julkaistaan pelipäivänä klo 12). Yhtiöt julkaisevat
        Liigan pelaajavedot jo 1–2 päivää ennen ottelua, ja ennakkokertoimet voivat olla parempia kuin pelipäivän.
        Kokoonpanoksi on oletettu joukkueen edellisen pelin kokoonpano ja maalivahdiksi useimmin aloittanut.
        Testissä ennuste edellisen pelin kokoonpanolla oli lähes yhtä tarkka kuin oikealla kokoonpanolla.
        Todennäköisyys on markkinaan sidottu kuten pelipäivänä (${Math.round(markkinaPaino() * 100)} % Kambin reilusta
        todennäköisyydestä), value ≥ ${Math.round(VALUE_KOROSTUS * 100)} % korostetaan vihreällä.
        <b>Ketju ed.</b> = rooli edellisessä pelissä, <b>P 5 / 10</b> = pisteet 5 ja 10 viime pelissä,
        <b>P/peli</b> ja <b>Osuma</b> = tämän kauden pisteet per peli ja kuinka monessa pelissä vähintään 1 piste,
        <b>Peliaika 5</b> = keskimääräinen peliaika 5 viime pelissä. ⚠ ketju vaihtunut = pelaaja ei pelannut
        samassa ketjussa joukkueen kolmessa viime pelissä. Ottelu siirtyy tavalliseen taulukkoon, kun oikea
        kokoonpano julkaistaan. Tallennettu veto merkitään ennakkovedoksi, ja Statsit-välilehti vertaa ennakko- ja
        pelipäivän vetoja.`)}
      <div class="ennakko-valinnat">
        ${onNhl() ? `<label>Ottelu <select id="ennakko-ottelu"><option value="">Kaikki</option>
          ${ottelut.map(o => `<option value="${suojaa(o.avain)}"${valinnat.ottelu === o.avain ? " selected" : ""}>${suojaa(ottelunNimi(o))}</option>`).join("")}</select></label>` : ""}
        <label>Vetotyyppi <select id="ennakko-tyyppi">${tyyppiVaihtoehdot}</select></label>
        <label>Pelaaja tai joukkue <input type="text" id="ennakko-haku" value="${suojaa(valinnat.haku)}"></label>
      </div>
      <details class="rajaus"${rajausAuki ? " open" : ""}><summary>Järjestä ja rajaa</summary><div class="ennakko-valinnat">
        <label>Järjestys <select id="ennakko-jarjestys">${jarjestysVaihtoehdot}</select></label>
        <label>Value <select id="ennakko-minvalue">${valueVaihtoehdot}</select></label>
        <label>Todennäköisyys <select id="ennakko-mintn">${tnVaihtoehdot}</select></label>
        <label>Kerroin <select id="ennakko-kerroin">${kerroinVaihtoehdot}</select></label>
        <label>Luotettavuus <select id="ennakko-varoitukset">${varoitusVaihtoehdot}</select></label>
      </div></details>
    </div>
    ${kortit || "<p>Suodattimilla ei löytynyt pelaajia.</p>"}`;

  for (const rivi of kohde.querySelectorAll("tr[data-id]")) {
    paivitaValue(rivi);
  }
}

function etsiOttelu(avain) {
  return (pelaajaData.ennusteet.ottelut || []).find(o => o.avain === avain);
}

function etsiPelaaja(ottelu, id) {
  return (ottelu.pelaajat || []).find(p => String(p.id) === String(id));
}

// Rivin vetotyyppi (ennakko-osiolla on oma valintansa)
function rivinTyyppi(rivi) {
  return rivi.dataset.tyyppi || pelaajaValinnat.vetotyyppi;
}

// Päivittää rivin value-solun ja Tallenna-napin heti kertoimen syötön jälkeen
function paivitaValue(rivi) {
  const ottelu = etsiOttelu(rivi.dataset.avain);
  const pelaaja = etsiPelaaja(ottelu, rivi.dataset.id);
  const tn = pelaajanTn(ottelu, pelaaja, rivinTyyppi(rivi)).tn;
  const syotto = rivi.querySelector(".kerroin-syotto");
  const valueSolu = rivi.querySelector(".value-solu");
  const tallennaSolu = rivi.querySelector(".tallenna-solu");
  const kerroin = lueKerroin(syotto.value);

  valueSolu.classList.remove("plus", "miinus");
  syotto.classList.remove("hyva");

  if (kerroin === null || typeof tn !== "number") {
    valueSolu.textContent = "";
    tallennaSolu.innerHTML = "";
    paivitaPerustelu(rivi);
    return;
  }

  // Alkaneelle ottelulle ei lasketa valueta: kerroin on live, todennäköisyys ennen peliä
  if (onAlkanut(ottelu)) {
    valueSolu.textContent = "alkanut";
    tallennaSolu.innerHTML = `<button type="button" class="pieni-nappi tallenna-veto">Kirjaa jälkikäteen</button>`;
    paivitaPerustelu(rivi);
    return;
  }

  const value = laskeValue(tn, kerroin);
  valueSolu.textContent = prosenttina(value);
  // Value vähintään 5 % = vihreä, alle rajan = punainen, siltä väliltä ei korostusta
  if (tn * kerroin >= 1 + VALUE_KOROSTUS) {
    valueSolu.classList.add("plus");
    syotto.classList.add("hyva");
  } else if (tn * kerroin < 1) {
    valueSolu.classList.add("miinus");
  }
  if (!tallennaSolu.querySelector("button")) {
    tallennaSolu.innerHTML = `<button type="button" class="pieni-nappi perustele">Miksi?</button>
      <button type="button" class="pieni-nappi tallenna-veto">Tallenna veto</button>`;
  }
  paivitaPerustelu(rivi);
}

// ---------- Kohteen perustelu: miksi value on positiivinen tai negatiivinen ----------
// Säännöt lukevat vain mallin, markkinan ja kertoimien lukuja. Ennustetta ei muuteta: riskit, joiden
// suuruutta ei tiedetä (esim. loukkaantuminen), ovat sanallisia varoituksia.

const PERUSTELU_MIN_PELIT = 10;      // tätä vähemmällä pelimäärällä pelaajan taso on epävarma
const PERUSTELU_VIRE = 0.25;         // vire mainitaan, kun viime pelit poikkeavat kaudesta näin paljon
const PERUSTELU_KERROINERO = 1.15;   // näin paljon Unibetiä korkeampi kerroin: onko veto varmasti sama?
const PERUSTELU_LAHELLA = -5;        // value-%, josta ylöspäin kerrotaan, mikä kääntäisi vedon plussalle

function tarkkaTn(tn) {
  return desimaali(tn * 100, 1) + " %";
}

// lahde = kertoimen yhtiö, "" = itse syötetty. Palauttaa luvut, tekijät ja johtopäätöksen.
// luokka: "plus" = hinta ylittää myös markkinan arvion, "epavarma" tai "miinus"
// Alkaneen ottelun valuet ovat null: ennen peliä laskettu todennäköisyys ei päde live-kertoimeen.
function analysoiKohde(ottelu, pelaaja, avain, kerroin, lahde) {
  const t = pelaajanTn(ottelu, pelaaja, avain);
  const markkina = t.sidottu ? t.kambi.markkina : null;
  const laske = tn => tn === null || onAlkanut(ottelu) ? null : laskeValue(tn, kerroin);
  const value = laske(t.tn);
  const malliValue = laske(t.malli);
  const markkinaValue = laske(markkina);
  const plussat = [];
  const riskit = [];

  // Hinta ja markkina
  if (markkinaValue !== null && markkinaValue > 0) {
    plussat.push(`Kerroin on korkeampi kuin markkinan reilu kerroin ${desimaali(1 / markkina, 2)}.`);
  }
  if (markkina === null) riskit.push("Markkinan arviota ei ole saatavilla: value on vain mallin varassa.");
  else if (t.malli - markkina > VIHJE_RISTIRIITA) {
    riskit.push(`Malli on yli ${Math.round(VIHJE_RISTIRIITA * 100)} %-yks. markkinaa korkeammalla: mallilta voi puuttua tieto, jonka markkina on huomioinut.`);
  }
  if (t.kambi && lahde !== KAMBI_YHTIO && kerroin >= t.kambi.kerroin * PERUSTELU_KERROINERO) {
    riskit.push(`Kerroin on paljon korkeampi kuin Unibetin ${desimaali(t.kambi.kerroin, 2)}: tarkista, että veto on sama (raja, jatkoaika) ja kerroin yhä voimassa.`);
  }

  // Pelaaja ja kokoonpano
  const luottamus = pelaaja.luottamus || {};
  const kausi = pelaaja.kausi || {};
  const viime = pelaaja.viime || {};
  const pelit = pohjaPelit(pelaaja);
  if (pelaaja.poissaolo) riskit.unshift(poissaoloTeksti(pelaaja.poissaolo));
  if (!ottelu.kokoonpano) riskit.push("Kokoonpano on oletettu edellisestä pelistä.");
  if (luottamus.sama_ketju_3 === false) riskit.push("Ketju on vaihtunut viime peleissä.");
  if (luottamus.peliaika_muuttunut) riskit.push("Peliaika on muuttunut viime peleissä.");
  if (pelit < PERUSTELU_MIN_PELIT) riskit.push(`Pelaajalla on vain ${pelit} peliä pohjana.`);
  if (onNhl()) riskit.push("NHL-mallin tarkkuutta ei ole vielä mitattu, eikä malli tiedä loukkaantumisia tai aloittavaa maalivahtia.");
  if (kausi.ottelut >= PERUSTELU_MIN_PELIT && viime.ottelut >= PERUSTELU_MIN_PELIT && kausi.pisteet > 0) {
    const nyt = viime.pisteet / viime.ottelut;
    const taso = kausi.pisteet / kausi.ottelut;
    const vire = `Vire: ${desimaali(nyt, 2)} pistettä/peli viimeiset ${viime.ottelut} peliä, kaudella ${desimaali(taso, 2)} (pelit ovat jo mallissa).`;
    if (nyt >= taso * (1 + PERUSTELU_VIRE)) plussat.push(vire);
    else if (nyt <= taso * (1 - PERUSTELU_VIRE)) riskit.push(vire);
  }
  if (Array.isArray(ottelu.eilen)) {
    const oma = pelaaja.joukkue === ottelu.koti ? 0 : 1;
    if (ottelu.eilen[1 - oma]) plussat.push("Vastustaja pelaa toisena päivänä peräkkäin (jo mallissa).");
    if (ottelu.eilen[oma]) riskit.push("Oma joukkue pelaa toisena päivänä peräkkäin (jo mallissa).");
  }

  // Johtopäätös: tuleeko value hinnasta vai pelkästään mallista?
  let luokka = "epavarma";
  let johtopaatos;
  if (onAlkanut(ottelu)) {
    johtopaatos = "Ottelu on alkanut. Todennäköisyys on laskettu ennen peliä, joten valueta ei lasketa live-kertoimelle.";
  } else if (value <= 0) {
    luokka = "miinus";
    johtopaatos = markkinaValue === null ? "Kerroin on liian pieni mallin arvioon nähden."
      : malliValue > 0 ? "Malli pitää kohdetta kannattavana, markkina ei. Selvitä kokoonpano, ketju ja maalivahti ennen kuin luotat malliin."
      : markkinaValue > 0 ? "Kerroin ylittää markkinan arvion, mutta mallin matalampi arvio vie valuen pois."
      : "Kerroin on liian pieni sekä mallin että markkinan arvioon nähden.";
    if (value >= PERUSTELU_LAHELLA) {
      johtopaatos += ` Veto kääntyisi plussalle, jos kerroin olisi yli ${rajakerroinTekstina(t.tn)} tai vahvistettu tieto nostaisi todennäköisyyden yli ${tarkkaTn(1 / kerroin)}.`;
    }
  } else if (onPoissaolo(pelaaja)) {
    johtopaatos = "Pelaaja on poissaololistalla: varmista ennen vetoa, että hän pelaa. Value on laskettu olettaen, että hän pelaa normaalisti.";
  } else if (markkinaValue === null) {
    johtopaatos = "Value perustuu vain malliin, joten mallin virhettä ei voi erottaa oikeasta valuesta.";
  } else if (markkinaValue <= 0) {
    johtopaatos = "Value tulee vain siitä, että malli on markkinaa optimistisempi. Markkina voi tietää jotain, mitä malli ei tiedä.";
  } else if (value < VALUE_KOROSTUS * 100) {
    johtopaatos = `Kerroin ylittää markkinan arvion, mutta value jää alle ${Math.round(VALUE_KOROSTUS * 100)} %:n korostusrajan.`;
  } else {
    luokka = "plus";
    johtopaatos = "Value tulee hinnasta: kerroin on parempi kuin markkinan oma arvio edellyttäisi.";
  }

  const vali = (pelaaja.vali || {})[avain] || null;
  return {
    malli: t.malli, markkina, tn: t.tn, value, malliValue, markkinaValue, pelit, plussat, riskit, luokka, johtopaatos,
    // Unibetin marginaali yli/alle-parissa: 1 / (kerroin × reilu tn) − 1
    marginaali: markkina === null ? null : (1 / (t.kambi.kerroin * markkina) - 1) * 100,
    vali: vali, valiValue: vali ? vali.map(laske) : null,
  };
}

function poissaoloTeksti(p) {
  const aika = p.julkaistu ? ", merkitty " + paivaSuomeksi(p.julkaistu) : "";
  return `Poissaololistalla: ${p.tila}${p.syy ? " (" + p.syy + ")" : ""}${aika}.` +
    (p.ristiriita ? " Pelaaja on kuitenkin pelannut merkinnän jälkeen, joten se voi olla vanhentunut." : "");
}

// Joukkueiden poissaolot ja lähde. Vaikutusta lukuihin ei arvioida, joten lista on vain tiedoksi.
function poissaolotHtml(ottelu, pelaaja) {
  const lahde = pelaajaData.ennusteet.poissaololahde;
  if (!lahde || !Array.isArray(ottelu.poissaolot)) return `<p><b>Poissaolot:</b> ei tarkistettu.</p>`;
  const oma = pelaaja.joukkue === ottelu.koti ? 0 : 1;
  // null = joukkue puuttui lähteen vastauksesta: eri asia kuin tarkistettu tyhjä lista
  const nimet = lista => !Array.isArray(lista) ? "ei tarkistettu" : lista.length === 0 ? "ei merkintöjä"
    : lista.map(p => suojaa(p.nimi + " (" + p.tila + ")")).join(", ");
  return `
    <p><b>Poissaolot</b> (vaikutusta ennusteeseen ei ole laskettu)</p>
    <div>Oma joukkue: ${nimet(ottelu.poissaolot[oma])}</div>
    <div>Vastustaja: ${nimet(ottelu.poissaolot[1 - oma])}</div>
    <div>Lähde: <a href="${suojaa(lahde.osoite)}" target="_blank" rel="noopener">${suojaa(lahde.nimi)}</a>
      (${suojaa(lahde.luotettavuus)}), tarkistettu ${paivaSuomeksi(lahde.tarkistettu)} klo ${kelloSuomeksi(lahde.tarkistettu)}</div>`;
}

// Uutiset ja tekoälyjen arviot (kohdeanalyysi.py). Ne ovat sanallisia: ennustetta ei muuteta, koska
// uutisen vaikutuksen suuruutta ei ole mitattu. Tekoäly ja uutislähteet ovat oletuksena pois päältä.
const TEKOALY_ARVIOT = { "tukee": ["plus", "tukee kohdetta"], "varoittaa": ["miinus", "varoittaa"],
                         "ei kantaa": ["", "ei ota kantaa"] };

function uutisanalyysiHtml(ottelu, pelaaja, avain) {
  const peli = (pelaajaData.analyysit || {})[ottelu.avain];
  // Kohteen analyysiversiot vanhimmasta uusimpaan: näytetään uusin
  const versiot = ((peli || {}).kohteet || {})[pelaaja.id + "|" + avain] || [];
  const kohde = versiot[versiot.length - 1];
  const ennuste = "<p><b>Päivitetty ennuste:</b> ei ole.";
  if (!kohde && aiArvio(pelaajavedonTunnus(ottelu, pelaaja, avain))) return aiLaatikko(pelaajavedonTunnus(ottelu, pelaaja, avain));
  if (!kohde) return ennuste + " Uutisia ei ole tarkistettu eikä tekoälyarviota tehty tälle kohteelle.</p>";

  const aika = a => paivaSuomeksi(a) + " klo " + kelloSuomeksi(a);
  const uutisrivi = u => {
    const merkit = [u.ristiriita && "ristiriitaisia tietoja", u.vanhentunut && "vanha",
                    !u.julkaistu && "julkaisuaika puuttuu"].filter(Boolean);
    const otsikko = /^https?:\/\//.test(u.osoite)
      ? `<a href="${suojaa(u.osoite)}" target="_blank" rel="noopener">${suojaa(u.otsikko)}</a>` : suojaa(u.otsikko);
    return `<div>• ${otsikko} (${suojaa(u.lahde)}, ${suojaa(u.luotettavuus)}, koskee: ${suojaa(u.koskee)}${
      u.julkaistu ? ", julkaistu " + aika(u.julkaistu) : ""}, tarkistettu ${aika(u.tarkistettu)})${
      merkit.length ? " ⚠ " + merkit.join(", ") : ""}</div>`;
  };
  // Epäonnistunut tarkistus näytetään aina: ilman sitä tyhjä lista näyttäisi onnistuneelta tarkistukselta
  const virheet = (kohde.uutisvirheet || []).map(v => `<div>⚠ Uutisten tarkistus epäonnistui: ${suojaa(v.lahde)} (${
    v.viimeksi ? "viimeksi tarkistettu " + aika(v.viimeksi) : "ei tarkistettu aiemmin"}).</div>`).join("");
  const uutiset = virheet + (!Array.isArray(kohde.uutiset) ? "<div>Uutisia ei ole tarkistettu.</div>"
    : kohde.uutiset.length === 0 ? `<div>${virheet ? "Käytettävissä olevista tiedoista" : "Tarkistetuista lähteistä"} ei löytynyt mainintoja.</div>`
    : kohde.uutiset.map(uutisrivi).join(""));

  const arviot = Object.entries(kohde.tekoaly || {});
  const kannat = new Set(arviot.map(([, a]) => a.arvio));
  const tekoalyt = arviot.length === 0 ? "<div>Tekoälyarviota ei ole tehty.</div>" : arviot.map(([nimi, a]) => {
    const [luokka, teksti] = TEKOALY_ARVIOT[a.arvio] || ["", a.arvio];
    // Perustelun on koonnut ohjelma aineistosta, tekoäly valitsi vain havainnot
    return `<div>• ${suojaa(nimi)}: <span class="${luokka}">${suojaa(teksti)}</span>. ${suojaa(a.perustelu)}</div>`;
  }).join("");
  // Ohjelman kokoama tiivistelmä (kohdeanalyysi.py, tiivistelma): puuttuu vanhoista analyyseistä
  const tiivis = kohde.tiivistelma || {};
  const tiivistelma = [["Faktat", tiivis.faktat], ["Tulkinta", tiivis.tulkinnat], ["Epävarmaa", tiivis.epavarmuudet]]
    .filter(([, rivit]) => Array.isArray(rivit) && rivit.length > 0)
    .map(([otsikko, rivit]) => `<p><b>${otsikko}</b></p>` + rivit.map(r => `<div>• ${suojaa(r)}</div>`).join("")).join("");
  return `
    ${tiivistelma}
    <p><b>Uutiset</b></p>${uutiset}
    <p><b>Tekoälyarvio</b></p>${tekoalyt}
    ${kannat.has("tukee") && kannat.has("varoittaa") ? "<div>⚠ Tekoälyt ovat eri mieltä.</div>" : ""}
    <div>Analyysi tehty ${aika(kohde.kirjattu)} kertoimella ${desimaali(kohde.kerroin, 2)} (${suojaa(kohde.yhtio)}).${
      versiot.length > 1 ? ` Tulosseurannassa on ensimmäinen analyysi ${aika(versiot[0].kirjattu)}.` : ""}</div>
    ${ennuste} Uutisten vaikutuksen suuruutta ei ole mitattu, joten lukuja ei muuteta.</p>`;
}

function perusteluHtml(ottelu, pelaaja, avain, kerroin, lahde) {
  const a = analysoiKohde(ottelu, pelaaja, avain, kerroin, lahde);
  if (a.value === null) return `<div class="perustelu ${a.luokka}"><p>${suojaa(a.johtopaatos)}</p></div>`;    // alkanut
  const e = pelaajaData.ennusteet;
  const lista = (otsikko, rivit) => rivit.length === 0 ? ""
    : `<p><b>${otsikko}</b></p>` + rivit.map(r => `<div>• ${suojaa(r)}</div>`).join("");
  const markkina = a.markkina === null ? "ei saatavilla" : tarkkaTn(a.markkina);
  const vali = a.vali
    ? `${tarkkaTn(a.vali[0])} – ${tarkkaTn(a.vali[1])}, value ${prosenttina(a.valiValue[0])} – ${prosenttina(a.valiValue[1])} (vain pelaajan tahdin epävarmuus)`
    : "väliä ei ole laskettu";
  const kambiAika = pelaajaData.kambiHaettu ? " klo " + kelloSuomeksi(pelaajaData.kambiHaettu) : " (ei haettu)";
  const malliAika = e.paivitetty ? " " + paivaSuomeksi(e.paivitetty) + " klo " + kelloSuomeksi(e.paivitetty) : "";
  return `
    <div class="perustelu ${a.luokka}">
      <div><b>${suojaa(pelaaja.nimi)}</b> (${suojaa(pelaaja.joukkue)}) · ${VETOTYYPIT[avain]} @ ${desimaali(kerroin, 2)}
        (${suojaa(lahde || "itse syötetty")})</div>
      <div class="tiedot">${suojaa(ottelunNimi(ottelu))}</div>
      <p>${suojaa(a.johtopaatos)}</p>
      <div>Todennäköisyys ${tarkkaTn(a.tn)} · reilu kerroin ${rajakerroinTekstina(a.tn)} · value ${prosenttina(a.value)}</div>
      <details class="ohje">
        <summary>Tarkemmat perustelut</summary>
        <div>
          <div>Malli yksin: ${tarkkaTn(a.malli)}, value ${prosenttina(a.malliValue)}</div>
          <div>Markkina (Unibet ilman marginaalia): ${markkina}${a.markkinaValue === null ? ""
            : `, value ${prosenttina(a.markkinaValue)}, marginaali ${desimaali(a.marginaali, 1)} %`}</div>
          <div>Kannattavuusraja tällä kertoimella: ${tarkkaTn(1 / kerroin)}</div>
          <div>Mallin 80 %:n väli: ${vali}</div>
          <div>Pohjana ${a.pelit} pelaajan peliä</div>
          ${lista("Puolesta", a.plussat)}
          ${lista("Riskit", a.riskit)}
          ${onNhl() ? poissaolotHtml(ottelu, pelaaja) : ""}
          ${uutisanalyysiHtml(ottelu, pelaaja, avain)}
          <p>Lähteet: ennuste ${onNhl() ? "NHL:n" : "liiga.fi:n"} tilastoista${malliAika}, Unibetin kertoimet${kambiAika}.</p>
        </div>
      </details>
    </div>`;
}

// Avoin perustelu pelaajarivin alla (tallennuslomake voi olla niiden välissä)
function perusteluRivi(rivi) {
  let seuraava = rivi.nextElementSibling;
  if (seuraava && seuraava.classList.contains("lomakerivi")) seuraava = seuraava.nextElementSibling;
  return seuraava && seuraava.classList.contains("perustelurivi") ? seuraava : null;
}

function avaaPerustelu(rivi) {
  const avoin = perusteluRivi(rivi);
  if (avoin) {
    avoin.remove();                     // toinen painallus sulkee perustelun
    return;
  }
  const uusi = document.createElement("tr");
  uusi.className = "perustelurivi";
  uusi.innerHTML = `<td colspan="${rivi.children.length}"></td>`;
  const seuraava = rivi.nextElementSibling;
  (seuraava && seuraava.classList.contains("lomakerivi") ? seuraava : rivi).after(uusi);
  paivitaPerustelu(rivi);
}

// Kerroin muuttui: avoin perustelu lasketaan uudelleen
function paivitaPerustelu(rivi) {
  const avoin = perusteluRivi(rivi);
  if (!avoin) return;
  const kerroin = lueKerroin(rivi.querySelector(".kerroin-syotto").value);
  const ottelu = etsiOttelu(rivi.dataset.avain);
  const pelaaja = etsiPelaaja(ottelu, rivi.dataset.id);
  if (kerroin === null || typeof pelaaja.tn[rivinTyyppi(rivi)] !== "number") {
    avoin.remove();
    return;
  }
  avoin.firstElementChild.innerHTML =
    perusteluHtml(ottelu, pelaaja, rivinTyyppi(rivi), kerroin, rivi.dataset.lahde || "");
}

// Tallennuslomake avautuu pelaajarivin alle omaksi rivikseen
function avaaTallennuslomake(rivi) {
  const seuraava = rivi.nextElementSibling;
  if (seuraava && seuraava.classList.contains("lomakerivi")) {
    seuraava.remove();                  // toinen painallus sulkee lomakkeen
    return;
  }
  paivitaValue(rivi);                   // ottelu on voinut alkaa sivun piirtämisen jälkeen

  // Kambin kerroin -> Unibet oletuksena, muuten viimeksi käytetty yhtiö
  // Parhaan kertoimen yhtiö valmiiksi, muuten viimeksi käytetty
  const viimeYhtio = YHTIOT.includes(rivi.dataset.lahde) ? rivi.dataset.lahde : (lueMuisti(YHTIO_AVAIN) || YHTIOT[0]);
  let vaihtoehdot = "";
  for (const yhtio of YHTIOT) {
    vaihtoehdot += `<option${yhtio === viimeYhtio ? " selected" : ""}>${yhtio}</option>`;
  }

  const alkanut = onAlkanut(etsiOttelu(rivi.dataset.avain))
    ? `<p class="selite miinus">Ottelu on alkanut: veto kirjataan ilman todennäköisyyttä ja valueta. Se näkyy saldossa,
        mutta ei ennusteiden seurannassa.</p>` : "";
  const lomakerivi = document.createElement("tr");
  lomakerivi.className = "lomakerivi";
  lomakerivi.innerHTML = `
    <td colspan="${rivi.children.length}">
      <form class="tallennuslomake">
        ${alkanut}
        <label>Yhtiö <select name="yhtio">${vaihtoehdot}</select></label>
        <label>Panos <input name="panos" type="text" inputmode="decimal" value="${OLETUS_PANOS}"></label>
        <button type="submit" class="pieni-nappi">Tallenna</button>
        <button type="button" class="pieni-nappi peruuta">Peruuta</button>
        <div class="lomakeviesti"></div>
      </form>
    </td>`;
  rivi.after(lomakerivi);
  paivitaVeikkausVaroitus(lomakerivi.querySelector("form"));
}

// Veikkaus ei tarjoa pistevetoja: varoitetaan, mutta ei estetä
function paivitaVeikkausVaroitus(lomake) {
  const viesti = lomake.querySelector(".lomakeviesti");
  const rivi = lomake.closest("tr").previousElementSibling;
  const pisteet = puraVetotyyppi(rivi ? rivinTyyppi(rivi) : pelaajaValinnat.vetotyyppi).tyyppi === "pisteet";
  if (lomake.yhtio.value === "Veikkaus" && pisteet) {
    viesti.className = "lomakeviesti varoitus";
    viesti.textContent = "Huom: Veikkaus ei tarjoa pistevetoja. Tarkista yhtiö.";
  } else if (viesti.classList.contains("varoitus")) {
    viesti.className = "lomakeviesti";
    viesti.textContent = "";
  }
}

async function tallennaLomake(lomake) {
  const lomakerivi = lomake.closest("tr");
  const rivi = lomakerivi.previousElementSibling;
  const viesti = lomake.querySelector(".lomakeviesti");
  const ottelu = etsiOttelu(rivi.dataset.avain);
  const pelaaja = etsiPelaaja(ottelu, rivi.dataset.id);
  const kerroin = lueKerroin(rivi.querySelector(".kerroin-syotto").value);
  const panos = parseFloat(String(lomake.panos.value).replace(",", "."));

  if (kerroin === null) {
    viesti.className = "lomakeviesti miinus";
    viesti.textContent = "Kerroin puuttuu tai on virheellinen.";
    return;
  }
  if (!(panos > 0)) {
    viesti.className = "lomakeviesti miinus";
    viesti.textContent = "Panoksen pitää olla suurempi kuin 0.";
    return;
  }

  const yhtio = lomake.yhtio.value;
  kirjoitaMuisti(YHTIO_AVAIN, yhtio);
  const veto = rakennaVeto(pelaajaData.ennusteet, ottelu, pelaaja,
    rivinTyyppi(rivi), kerroin, yhtio, panos);
  const vainVeto = kerroinAvain(pelaaja.id, rivinTyyppi(rivi), ottelu);

  // Ilman tokenia näytetään veto kopioitavaksi (kerroinkuva jää selaimen muistiin)
  if (!lueToken()) {
    tallennaKerroinkuvat([ottelu.avain], vainVeto).catch(() => {});
    naytaKopioitava(lomakerivi.querySelector("td"), veto);
    return;
  }

  const napit = lomake.querySelectorAll("button");
  napit.forEach(nappi => { nappi.disabled = true; });
  viesti.className = "lomakeviesti";
  viesti.textContent = "Tallennetaan GitHubiin...";

  try {
    const viestiGithubiin = "Pelaajaveto: " + veto.pelaaja + " " + veto.tyyppi + " " +
      veto.raja + "+ @ " + veto.kerroin;
    pelaajaData.vedot = await muokkaaVetoja(lista => lista.concat([veto]), viestiGithubiin);
    pelaajaData.vedotLadattu = true;
    // Kerroinkuva samalla (EpicBet / Coolbet + Kambi samalta hetkeltä). Virhe ei haittaa vetoa.
    tallennaKerroinkuvat([ottelu.avain], vainVeto).catch(virhe => console.warn("Kerroinkuva", virhe.message));
    // Piirretään heti uudelleen: raw-osoite voi näyttää vanhaa listaa vielä minuutteja
    naytaOttelut();
    naytaPelaajasaldo(false);
  } catch (virhe) {
    napit.forEach(nappi => { nappi.disabled = false; });
    viesti.className = "lomakeviesti miinus";
    viesti.textContent = "Tallennus epäonnistui: " + virhe.message;
  }
}

// Näyttää vedon JSON-muodossa, jotta sen voi lisätä GitHubissa käsin
function naytaKopioitava(solu, veto) {
  solu.innerHTML = `
    <div class="tallennuslomake">
      <p class="selite">Tokenia ei ole asetettu (Asetukset). Kopioi veto ja lisää se GitHubissa
        tiedoston pelaajavedot.json listaan (hakasulkeiden sisään, pilkku edellisen vedon perään).</p>
      <textarea class="kopioitava" rows="8" readonly></textarea>
      <button type="button" class="pieni-nappi kopioi">Kopioi</button>
      <button type="button" class="pieni-nappi peruuta">Sulje</button>
      <div class="lomakeviesti"></div>
    </div>`;
  // textContent/value ei tulkitse HTML:ää, joten suojausta ei tarvita
  solu.querySelector("textarea").value = JSON.stringify(veto, null, 2);
}

async function kopioi(nappi) {
  const alue = nappi.parentElement.querySelector("textarea");
  const viesti = nappi.parentElement.querySelector(".lomakeviesti");
  try {
    await navigator.clipboard.writeText(alue.value);
  } catch (virhe) {
    // Vanhempi selain tai ei https: valitaan teksti ja kopioidaan vanhalla tavalla
    alue.select();
    document.execCommand("copy");
  }
  viesti.textContent = "Kopioitu ✓";
}

// Kaikki taulukon napit ja syötöt käsitellään yhdessä paikassa (tapahtumien delegointi).
// Sama käsittely ottelutaulukoille ja ennakko-osiolle.
function kytkeOttelutapahtumat() {
  for (const id of ["pelaaja-ottelut", "pelaaja-ennakko"]) {
    kytkeTaulukkotapahtumat(document.getElementById(id));
  }
}

function kytkeTaulukkotapahtumat(kohde) {

  kohde.addEventListener("toggle", tapahtuma => {
    const kortti = tapahtuma.target;
    if (!kortti.classList || !kortti.classList.contains("ottelukortti")) return;
    if (kortti.open) pelaajaValinnat.auki.add(kortti.dataset.avain);
    else pelaajaValinnat.auki.delete(kortti.dataset.avain);
  }, true);

  kohde.addEventListener("input", tapahtuma => {
    const syotto = tapahtuma.target;
    if (!syotto.classList.contains("kerroin-syotto")) return;
    const rivi = syotto.closest("tr");
    // Muistetaan kerroin, ettei se katoa sivun uudelleenlatauksessa
    const avain = kerroinAvain(rivi.dataset.id, rivinTyyppi(rivi), etsiOttelu(rivi.dataset.avain));
    asetaOmaKerroin(avain, syotto.value.trim());
    // Itse syötetty kerroin ei ole enää Kambin kerroin (Unibetin kerroin jää näkyviin vertailuksi)
    delete rivi.dataset.lahde;
    paivitaValue(rivi);
    naytaVihjeet();                   // oma parempi kerroin voi nostaa pelaajan vihjeeksi
    naytaTarkistettavat();
  });

  kohde.addEventListener("change", tapahtuma => {
    const valinta = tapahtuma.target;
    if (valinta.name === "yhtio") {
      paivitaVeikkausVaroitus(valinta.form);
      return;
    }
    const kentta = { "ennakko-ottelu": "ottelu", "ennakko-tyyppi": "vetotyyppi", "ennakko-jarjestys": "jarjestys",
                     "ennakko-minvalue": "minValue", "ennakko-haku": "haku", "ennakko-mintn": "minTn",
                     "ennakko-kerroin": "kerroin", "ennakko-varoitukset": "varoitukset" }[valinta.id];
    if (kentta) {
      pelaajaValinnat.ennakko[kentta] = valinta.value;
      if (kentta === "ottelu" && valinta.value) pelaajaValinnat.auki.add(valinta.value);
      naytaEnnakko();
    }
  });

  kohde.addEventListener("click", tapahtuma => {
    const nappi = tapahtuma.target.closest("button");
    if (!nappi) return;
    if (nappi.classList.contains("tallenna-veto")) avaaTallennuslomake(nappi.closest("tr"));
    else if (nappi.classList.contains("perustele")) avaaPerustelu(nappi.closest("tr"));
    else if (nappi.classList.contains("peruuta")) nappi.closest("tr").remove();
    else if (nappi.classList.contains("kopioi")) kopioi(nappi);
  });

  kohde.addEventListener("submit", tapahtuma => {
    tapahtuma.preventDefault();          // ei ladata sivua uudelleen
    tallennaLomake(tapahtuma.target);
  });
}

// ---------- Näkymä: saldo ja vetolista ----------

// Saldotaulukko Statsit-välilehdelle ja vetolista Pelaajavedot-välilehdelle
function naytaPelaajasaldo(tuloksetVirhe) {
  const kohde = document.getElementById("pelaaja-saldo");
  const listaKohde = document.getElementById("pelaaja-vetolista");
  if (!pelaajaData.vedotLadattu) {
    const virhe = `<div class="viestikortti">Pelaajavetojen lataus epäonnistui. Yritä hetken päästä uudelleen.</div>`;
    kohde.innerHTML = virhe;
    listaKohde.innerHTML = virhe;
    return;
  }

  const yhdistetyt = yhdistaTulokset(pelaajaData.vedot, pelaajaData.tulokset);
  const ryhmat = laskePelaajasaldo(yhdistetyt);

  let rivit = "";
  for (const nimi in ryhmat) {
    const r = ryhmat[nimi];
    const roi = r.panokset > 0 ? r.saldo / r.panokset * 100 : 0;
    const luokka = r.saldo >= 0 ? "plus" : "miinus";
    rivit += `
      <tr>
        <td>${nimi}</td>
        <td>${r.osumat}/${r.vedot}</td>
        <td class="${luokka}">${euroina(r.saldo)}</td>
        <td class="${luokka}">${desimaali(roi, 1)} %</td>
        <td>${r.avoimet}</td>
      </tr>`;
  }

  const virheteksti = tuloksetVirhe
    ? `<p class="selite">Tulosten lataus epäonnistui, joten kaikki vedot näkyvät avoimina.</p>` : "";

  // Ennakko- ja pelipäivän vedot erikseen
  const erittely = laskeEnnakkoErittely(yhdistetyt);
  let ennakkoRivit = "";
  for (const nimi in erittely) {
    const r = erittely[nimi];
    const roi = r.panokset > 0 ? r.saldo / r.panokset * 100 : 0;
    const luokka = r.saldo >= 0 ? "plus" : "miinus";
    const clv = r.clvN > 0 ? `<span class="${r.clv >= 0 ? "plus" : "miinus"}">${prosenttina(r.clv / r.clvN)}</span> (${r.clvN})` : "–";
    ennakkoRivit += `
      <tr>
        <td>${nimi}</td>
        <td>${r.vetoja}</td>
        <td>${r.osumat}/${r.vedot}</td>
        <td>${desimaali(r.odotetut, 1)}</td>
        <td class="${luokka}">${euroina(r.saldo)}</td>
        <td class="${luokka}">${desimaali(roi, 1)} %</td>
        <td>${clv}</td>
      </tr>`;
  }

  // Mistä tulos tulee: samat vedot luokittain
  let luokkaRivit = "";
  for (const [osio, luokat] of laskeLuokat(yhdistetyt)) {
    if (luokat.length === 0) continue;
    luokkaRivit += `<tr><td colspan="5"><b>${osio}</b></td></tr>`;
    for (const r of luokat) {
      const virhe = r.virhe === null ? "" : ` ± ${desimaali(r.virhe, 0)}`;
      luokkaRivit += `
        <tr${r.n < KALIBRAATIO_MIN_N ? ` class="vahan-dataa"` : ""}>
          <td>${suojaa(r.nimi)}</td>
          <td>${r.osumat}/${r.n}</td>
          <td>${r.odotetut === null ? "–" : desimaali(r.odotetut, 1)}</td>
          <td class="${r.roi >= 0 ? "plus" : "miinus"}">${desimaali(r.roi, 1)}${virhe} %</td>
          <td>${r.clv === null ? "–" : `${prosenttina(r.clv)} (${r.clvN})`}</td>
        </tr>`;
    }
  }
  if (luokkaRivit === "") luokkaRivit = `<tr><td colspan="5">Ei vielä ratkaistuja vetoja</td></tr>`;

  // Vetolista: uusin ensin
  const jarjestetyt = yhdistetyt.slice().sort((a, b) =>
    String(b.alkaa || b.pvm).localeCompare(String(a.alkaa || a.pvm)) || String(b.id).localeCompare(String(a.id)));
  const tokenOn = lueToken() !== "";

  // Päivittäin ryhmiteltynä, kuten Vedot-välilehdellä: päivän väri kertoo tuloksen
  const paivat = {};          // "2026-12-02" -> [vedot]
  for (const veto of jarjestetyt) {
    const pvm = veto.alkaa ? new Date(veto.alkaa).toLocaleDateString("sv-SE") : veto.pvm;
    (paivat[pvm] = paivat[pvm] || []).push(veto);
  }

  let lista = "";
  for (const pvm of Object.keys(paivat).sort().reverse()) {
    let paivanSaldo = 0;
    let kesken = false;
    let paivanRivit = "";
    for (const veto of paivat[pvm]) {
      if (typeof veto.voitto === "number") paivanSaldo += veto.voitto;
      if (veto.tila === "avoin") kesken = true;
      const voitto = typeof veto.voitto === "number" ? euroina(veto.voitto) : "";
      const toteuma = typeof veto.toteuma === "number" ? " · toteuma " + veto.toteuma : "";
      const poista = veto.tila === "avoin" && tokenOn
        ? `<button type="button" class="pieni-nappi poista-veto" data-id="${suojaa(veto.id)}">Poista</button>` : "";
      const paiva = veto.alkaa ? paivaSuomeksi(veto.alkaa) : pvmSuomeksi(veto.pvm);
      const tyyppi = TYYPPIEN_NIMET[veto.tyyppi] || veto.tyyppi;
      const value = onJalkikirjaus(veto) ? "kirjattu ottelun alettua"
        : "value " + (typeof veto.value === "number" ? desimaali(veto.value, 1) : "") + " %";
      const kerroin = typeof veto.kerroin === "number" ? desimaali(veto.kerroin, 2) : veto.kerroin;
      // Ennakkoveto: kuinka kauan ennen ottelua kirjattu ja sulkeutuva kerroin (kun ratkaistu)
      let ennakko = "";
      if (veto.ennakko) {
        ennakko = " · ennakko" + (typeof veto.tunnit_alkuun === "number" ? " " + Math.round(veto.tunnit_alkuun) + " h ennen" : "");
        const k = veto.sulkeutuva;
        if (k && typeof k.kerroin === "number") {
          ennakko += " · sulkeutuva " + desimaali(k.kerroin, 2) + (k.lahde === "kambi_reilu" ? " (Kambin reilu)" : "") +
            ", CLV " + prosenttina(k.clv);
        }
      }

      const tilaLuokka = veto.tila === "osui" ? "osui" : veto.tila === "ei osunut" ? "ei-osunut" : "";
      paivanRivit += `
        <li class="${tilaLuokka}">
          <span class="merkki">${VETOMERKIT[veto.tila] || ""}</span>
          <div>
            <div class="ottelu">${suojaa(veto.pelaaja)} · ${suojaa(tyyppi)} ${suojaa(veto.raja)}+</div>
            <div class="tiedot">@ ${suojaa(kerroin)} (${suojaa(veto.yhtio)}) · ${suojaa(value)}${suojaa(toteuma)}${suojaa(ennakko)}</div>
            <div class="tiedot">${suojaa(veto.ottelu)} ${suojaa(paiva)}</div>
            ${poista}
          </div>
          <span class="voitto">${voitto}</span>
        </li>`;
    }
    const luokka = kesken ? "kesken" : paivanSaldo > 0 ? "plussa" : paivanSaldo < 0 ? "miinus" : "tasan";
    lista += `
      <details class="paiva ${luokka}"${kesken ? " open" : ""}>
        <summary>
          <span class="pvm">${pvmSuomeksi(pvm)}</span>
          <span class="paivan-saldo">${kesken ? "kesken" : euroina(paivanSaldo)} · ${paivat[pvm].length} vetoa</span>
        </summary>
        <ul>${paivanRivit}</ul>
      </details>`;
  }
  if (lista === "") {
    lista = `<p class="tiedot tyhja">Ei vielä pelaajavetoja.</p>`;
  }

  // Yhteenveto osion otsikkoon
  const yhteensa = ryhmat["Yhteensä"] || { saldo: 0, panokset: 0, avoimet: 0 };
  const avoimia = jarjestetyt.filter(v => v.tila === "avoin").length;

  const roiYhteensa = yhteensa.panokset > 0 ? yhteensa.saldo / yhteensa.panokset * 100 : 0;
  const saldoInfo = `<span class="${yhteensa.saldo >= 0 ? "plus" : "miinus"}">${euroina(yhteensa.saldo)}</span>
    · ROI ${desimaali(roiYhteensa, 1)} %`;
  kohde.innerHTML = avattavaKortti("Pelaamiesi pelaajavetojen saldo", saldoInfo, `
      ${ohje(`Osumat = osuneet / ratkaistut vedot. Mitätöidyt (pelaaja ei pelannut) eivät ole mukana.
        ROI = saldo suhteessa panoksiin. Avoimet = vielä ratkaisemattomat vedot.`)}
      ${virheteksti}
      <table>
        <thead>
          <tr><th></th><th>Osumat</th><th>Saldo</th><th>ROI</th><th>Avoimet</th></tr>
        </thead>
        <tbody>${rivit}</tbody>
      </table>
      <h3>Ennakkovedot vs. pelipäivän vedot</h3>
      ${ohje(`Ennakkovedot = kirjattu ennen kokoonpanon julkaisua. Vetoja = kaikki
        vedot (myös avoimet ja mitätöidyt), Osumat = osuneet / ratkaistut, Odotetut = ratkaistujen vetojen
        todennäköisyyksien summa (kuinka monen pitäisi osua). CLV = vedon kerroin verrattuna sulkeutuvaan kertoimeen:
        saman yhtiön viimeisin kerroinkuva ennen ottelua, tai Kambin reilu kerroin, jos yhtiöltä ei ole kuvaa.
        Plus = sait paremman kertoimen kuin ennen ottelua oli tarjolla.`)}
      <table>
        <thead>
          <tr><th></th><th>Vetoja</th><th>Osumat</th><th>Odotetut</th><th>Saldo</th><th>ROI</th><th>CLV</th></tr>
        </thead>
        <tbody>${ennakkoRivit}</tbody>
      </table>
      <h3>Mistä tulos tulee?</h3>
      ${ohje(`Samat ratkaistut vedot eri tavoin ryhmiteltyinä. Jos Osumat jää selvästi alle Odotettujen, todennäköisyydet
        ovat olleet liian korkeita. Vain malli = vedolla ei ollut markkinan arviota, johon mallia olisi voinut verrata.
        Ottelun alettua = veto on kirjattu pelin jo alettua. Ne eivät ole mukana muissa ryhmissä, koska ennen peliä
        laskettu todennäköisyys ei päde live-kertoimeen. ± = ROI:n 95 %:n virhemarginaali (vähintään ${ROI_VIRHE_MIN_N} vetoa ja ${ROI_VIRHE_MIN_OTTELUT} ottelua): jos se on suurempi kuin
        ROI, tulos voi olla sattumaa. Himmeät rivit = alle ${KALIBRAATIO_MIN_N} vetoa.`)}
      <table>
        <thead>
          <tr><th></th><th>Osumat</th><th>Odotetut</th><th>ROI</th><th>CLV</th></tr>
        </thead>
        <tbody>${luokkaRivit}</tbody>
      </table>`);

  // Koko osio kiinni oletuksena, ettei sivu veny: otsikossa saldo ja avoimet
  listaKohde.innerHTML = `
    <details class="pelaajavetolista" open>
      <summary>
        <span class="avattava-otsikko">Pelaamasi pelaajavedot</span>
        <span class="avattava-info">${jarjestetyt.length} vetoa · ${avoimia} avoinna · ${saldoInfo}</span>
      </summary>
      ${lista}
    </details>`;
}

async function poistaVeto(nappi) {
  const id = nappi.dataset.id;
  const veto = pelaajaData.vedot.find(v => v.id === id);
  if (!veto) return;
  const kuvaus = veto.pelaaja + " " + (TYYPPIEN_NIMET[veto.tyyppi] || veto.tyyppi) + " " + veto.raja + "+ @ " + veto.kerroin;
  if (!confirm("Poistetaanko veto " + kuvaus + "?")) return;

  nappi.disabled = true;
  nappi.textContent = "Poistetaan...";
  try {
    pelaajaData.vedot = await muokkaaVetoja(lista => lista.filter(v => v.id !== id),
      "Poista pelaajaveto: " + veto.pelaaja + " " + veto.tyyppi + " " + veto.raja + "+ @ " + veto.kerroin);
    naytaPelaajasaldo(false);
    if (pelaajaData.ennusteet) naytaOttelut();
  } catch (virhe) {
    nappi.disabled = false;
    nappi.textContent = "Poista";
    alert("Poisto epäonnistui: " + virhe.message);
  }
}

// ---------- Näkymä: kalibraatio ----------

// Vihjeiden seuranta: mitä vihjelista olisi tuottanut Unibetin kertoimilla, jos
// jokaiseen vihjeeseen olisi laitettu sama panos. Ennusteet ja kertoimet tallentaa
// pelaajamalli.py ennen peliä, tulokset tarkista_tulokset.py pelin jälkeen.
// Vihjepäätös luetaan varjosta (vihjeet, pelaajamalli.py). Vanhoilta riveiltä se puuttuu: ne lasketaan
// jälkikäteen omiin ryhmiinsä kiinteillä säännöillä, joita EI saa muuttaa, vaikka vihjerajat muuttuisivat.
const VANHAT_VIHJEET = "Vanhat (vain malli)";
const JALKIKATEEN_VIHJEET = "Vanhat (malli ja markkina)";
const VANHAT_SAANNOT = { varma: { maalit_1: 0.25, syotot_1: 0.30, pisteet_1: 0.35, pisteet_2: 0.20 },
                         varmaValue: 0.08, isoValue: 0.15, isoTn: 0.08 };

function vanhaVihje(avain, tn, kerroin) {
  const s = VANHAT_SAANNOT;
  if (tn >= s.varma[avain]) return tn * kerroin >= 1 + s.varmaValue;
  return tn >= s.isoTn && tn * kerroin >= 1 + s.isoValue;
}

function laskeSeuranta(varjo) {
  const ryhmat = {};
  const lisaa = (nimi, osui, kerroin) => {
    const r = ryhmat[nimi] || (ryhmat[nimi] = { n: 0, osui: 0, voitto: 0 });
    r.n += 1;
    if (osui) r.osui += 1;
    r.voitto += osui ? kerroin - 1 : -1;
  };

  for (const peli of Object.values(varjo || {})) {
    if (!peli || !Array.isArray(peli.tulokset) || !peli.kertoimet) continue;
    const tulokset = Object.fromEntries(peli.tulokset.map(rivi => [rivi[0], rivi]));
    // Vanhojen rivien kiinteät säännöt tuntevat vain perusvedot
    const sarakkeet = (peli.vihjeet && peli.sarakkeet) || PERUS_SARAKKEET;

    for (const rivi of peli.ennusteet || []) {
      const id = rivi[0];
      const kertoimetPelaaja = peli.kertoimet[String(id)];
      if (!kertoimetPelaaja || !(id in tulokset)) continue;     // ei kokoonpanossa = mitätöity
      for (const [i, avain] of sarakkeet.entries()) {
        const malliTn = rivi[i + 1];
        const kerroinTieto = kertoimetPelaaja[avain];
        const osui = toteutuiko(tulokset[id], avain);
        if (typeof malliTn !== "number" || !kerroinTieto || osui === null) continue;
        const [kerroin, markkina] = kerroinTieto;
        if (!peli.vihjeet) {
          // Vanha rivi. Nykyinen markkinapaino ei saa muuttaa historiaa: jos yhdistettyä arviota ei
          // tallennettu (versiot ennen 5:tä käyttivät pelkkää mallia), käytetään mallin arviota.
          const tallennettu = ((peli.markkina_tn || {})[String(id)] || {})[avain];
          const tn = typeof tallennettu === "number" ? tallennettu : malliTn;
          if (!vanhaVihje(avain, tn, kerroin)) continue;
          const vainMalli = !peli.markkina_tn || (typeof tallennettu !== "number" && typeof markkina === "number");
          lisaa(vainMalli ? VANHAT_VIHJEET : JALKIKATEEN_VIHJEET, osui, kerroin);
          continue;
        }
        const paatos = (peli.vihjeet[String(id)] || {})[avain];
        if (!paatos) continue;                                          // ei ollut vihje
        const [luokka, ristiriita] = paatos;
        lisaa(luokka === "varma" ? "Varmat value" : "Isot value", osui, kerroin);
        lisaa(VETOTYYPIT[avain], osui, kerroin);
        lisaa("Kaikki vihjeet", osui, kerroin);
        lisaa(ristiriita ? "Vain ⚠-vihjeet" : "Ilman ⚠-vihjeitä", osui, kerroin);
      }
    }
  }
  return ryhmat;
}

function seurantaKortti(varjo) {
  const ryhmat = laskeSeuranta(varjo);
  const jarjestys = ["Kaikki vihjeet", "Varmat value", "Isot value", "Ilman ⚠-vihjeitä", "Vain ⚠-vihjeet",
                     ...Object.values(VETOTYYPIT), JALKIKATEEN_VIHJEET, VANHAT_VIHJEET];
  let rivit = "";
  for (const nimi of jarjestys) {
    const r = ryhmat[nimi];
    if (!r) continue;
    const roi = r.voitto / r.n * 100;
    const luokka = roi >= 0 ? "plus" : "miinus";
    rivit += `
      <tr>
        <td>${nimi}</td>
        <td>${r.osui}/${r.n}</td>
        <td class="${luokka}">${prosenttina(roi)}</td>
      </tr>`;
  }
  if (rivit === "") {
    rivit = `<tr><td colspan="3">Ei vielä ratkaistuja vihjeitä</td></tr>`;
  }
  const tiivis = (nimi, r) => `${nimi} <span class="${r.voitto >= 0 ? "plus" : "miinus"}">${prosenttina(r.voitto / r.n * 100)}</span> (${r.osui}/${r.n})`;
  const kaikki = ryhmat["Kaikki vihjeet"];
  // Vanhat ryhmät eivät mene päällekkäin. Ne näkyvät otsikossa, kunnes uusia vihjeitä on ratkaistu
  const vanhat = [JALKIKATEEN_VIHJEET, VANHAT_VIHJEET].filter(nimi => ryhmat[nimi]).map(nimi => ryhmat[nimi])
    .reduce((a, r) => ({ n: a.n + r.n, osui: a.osui + r.osui, voitto: a.voitto + r.voitto }), { n: 0, osui: 0, voitto: 0 });
  const info = kaikki ? tiivis("Kaikki vihjeet", kaikki)
    : vanhat.n ? tiivis("Vanhat vihjeet", vanhat) + " · uusia ei vielä ratkaistu" : "ei vielä ratkaistuja";
  return avattavaKortti(`Vihjeiden seuranta, ${pelaajaValinnat.sarja} (${KAMBI_YHTIOT})`, info, `
      ${ohje(`Mitä Pelaajavedot-sivun vihjelista olisi tuottanut, jos jokaiseen vihjeeseen olisi laittanut
        saman panoksen Unibetin kertoimella (kerroin tallennetaan automaattisesti ennen peliä). Mukana myös vihjeet,
        joita et pelannut. Osumat = osuneet vihjeet / kaikki ratkaistut vihjeet. ROI = tuotto suhteessa panoksiin
        (+10 % = jokainen euro tuotti keskimäärin 10 senttiä voittoa). ⚠-vihjeet = malli selvästi yhtiötä optimistisempi.
        Vanhat = pelit, joista ei tallennettu vihjepäätöstä ennen peliä: päätös on laskettu jälkikäteen joko markkinaan
        yhdistetyllä tai mallin omalla arviolla, eivätkä ne ole mukana muissa riveissä.
        Luotettava arvio vaatii satoja vihjeitä: alle sadalla tulos on vielä pitkälti sattumaa.`)}
      <table>
        <thead><tr><th></th><th>Osumat</th><th>ROI</th></tr></thead>
        <tbody>${rivit}</tbody>
      </table>`);
}

function naytaKalibraatio(varjoTulos) {
  const kohde = document.getElementById("pelaaja-kalibraatio");
  if (varjoTulos.tila !== "ok") {
    kohde.innerHTML = `<div class="viestikortti">Kalibraatio: ${suojaa(
      latausviesti(varjoTulos, "ei vielä ratkaistuja pelejä."))}</div>`;
    return;
  }

  const { valit, pelit } = laskeKalibraatio(varjoTulos.data);
  if (pelit === 0) {
    kohde.innerHTML = `<div class="viestikortti">Kalibraatio: ei vielä ratkaistuja pelejä.</div>`;
    return;
  }

  let kortit = "";
  for (const avain of kalibraatioTyypit()) {
    let rivit = "";
    valit[avain].forEach((v, i) => {
      if (v.n === 0) return;                      // tyhjiä välejä ei näytetä
      // Alle 50 ennusteen välillä sattuma heiluttaa tulosta paljon: näytetään himmeämpänä
      const vahan = v.n < KALIBRAATIO_MIN_N ? ` class="vahan-dataa"` : "";
      rivit += `
        <tr${vahan}>
          <td>${i * 10}–${i * 10 + 10} %</td>
          <td>${v.n}</td>
          <td>${desimaali(v.malli / v.n * 100, 1)} %</td>
          <td>${desimaali(v.osui / v.n * 100, 1)} %</td>
        </tr>`;
    });
    kortit += `
      <div class="erittely-kortti">
        <h2>${VETOTYYPIT[avain]}</h2>
        <table>
          <thead><tr><th>Mallin arvio</th><th>Ennusteita</th><th>Malli sanoi</th><th>Toteutui</th></tr></thead>
          <tbody>${rivit}</tbody>
        </table>
      </div>`;
  }

  kohde.innerHTML = `
    ${seurantaKortti(varjoTulos.data)}
    ${avattavaKortti("Osuvatko mallin todennäköisyydet? (kalibraatio, " + pelaajaValinnat.sarja + ")",
      `${pelit} ratkaistua peliä`, `
    <p class="selite">Hyvä malli: Malli sanoi ≈ Toteutui.</p>
    ${ohje(`<p>Kaikki kokoonpanoissa olleet pelaajat on ryhmitelty sen mukaan, minkä todennäköisyyden malli antoi
      ennen peliä.</p>
      <p>Esimerkki: rivi "30–40 %" Piste 1+ -taulukossa = kaikki ne pelaajat, joille malli antoi 30–40 % mahdollisuuden
      tehdä pisteen. <b>Ennusteita</b> = montako tällaista pelaajaa oli, <b>Malli sanoi</b> = mallin keskimääräinen
      todennäköisyys heille ja <b>Toteutui</b> = kuinka moni heistä oikeasti teki pisteen.</p>
      <p>Jos Toteutui on selvästi pienempi, malli on liian optimistinen (ja vihjeet näyttävät parempia kuin ovat).
      Himmeät rivit = alle ${KALIBRAATIO_MIN_N} ennustetta, jolloin sattuma voi heiluttaa tulosta kymmeniä
      prosenttiyksiköitä.</p>`)}
    <div class="kalibraatio-ruudukko">${kortit}</div>`)}`;
}

// ---------- Asetukset (token) ----------

function naytaAsetukset() {
  const kohde = document.getElementById("pelaaja-asetukset");
  const ohje = `<p class="selite">Luo fine-grained token osoitteessa github.com/settings/personal-access-tokens:
    pääsy vain repoon Jermosva/vetovihje ja oikeus Contents: Read and write.
    Token tallentuu vain tähän selaimeen.</p>`;

  // Tokenia ei koskaan kirjoiteta sivulle, vain tieto onko se asetettu
  if (lueToken()) {
    kohde.innerHTML = `
      <h2>Vetojen tallennus</h2>
      <p>GitHub-token on asetettu. Vedot tallentuvat suoraan GitHubiin.</p>
      <button type="button" class="pieni-nappi" id="poista-token">Poista token</button>
      ${ohje}`;
  } else {
    kohde.innerHTML = `
      <h2>Vetojen tallennus</h2>
      <form id="token-lomake">
        <input type="password" name="token" autocomplete="off" placeholder="Liitä token tähän">
        <button type="submit" class="pieni-nappi">Tallenna token</button>
      </form>
      ${ohje}`;
  }
}

function kytkeAsetukset() {
  const kohde = document.getElementById("pelaaja-asetukset");
  naytaAsetukset();

  kohde.addEventListener("submit", tapahtuma => {
    tapahtuma.preventDefault();
    const kentta = tapahtuma.target.token;
    const token = kentta.value.trim();
    kentta.value = "";                     // ei jätetä tokenia sivulle
    if (token === "") return;
    kirjoitaMuisti(TOKEN_AVAIN, token);
    naytaAsetukset();
    if (pelaajadataLadattu) naytaPelaajasaldo(false);   // Poista-napit näkyviin
  });

  kohde.addEventListener("click", tapahtuma => {
    if (tapahtuma.target.id !== "poista-token") return;
    kirjoitaMuisti(TOKEN_AVAIN, null);
    naytaAsetukset();
    if (pelaajadataLadattu) naytaPelaajasaldo(false);
  });

  document.getElementById("pelaaja-vetolista").addEventListener("click", tapahtuma => {
    if (tapahtuma.target.classList.contains("poista-veto")) poistaVeto(tapahtuma.target);
  });
}

// ---------- Välilehdet ----------

// #pelaajat osoitteen lopussa = Pelaajavedot auki (toimii myös kirjanmerkkinä)
function naytaValilehti() {
  // #pelaajat, #yhdistelmat, #varmat, #statsit tai muuten Vedot
  const valittu = ["#pelaajat", "#yhdistelmat", "#varmat", "#statsit"].includes(location.hash) ? location.hash.slice(1) : "vedot";
  for (const nimi of ["vedot", "pelaajat", "yhdistelmat", "varmat", "statsit"]) {
    document.getElementById("nakyma-" + nimi).hidden = nimi !== valittu;
    document.getElementById("valilehti-" + nimi).classList.toggle("aktiivinen", nimi === valittu);
  }

  // Pelaajadata (myös Statsit-välilehden pelaajatilastot) ladataan vasta, kun
  // jompikumpi välilehti avataan ensimmäisen kerran
  if (["pelaajat", "statsit"].includes(valittu) && !pelaajadataLadattu) {
    lataaPelaajadata();
  }
}

// NHL-hinnat, jotka ovat yli KERROIN_IKA_H vanhoja tai joiden ottelu on alkanut
function poistaVanhatHinnat() {
  const tulevat = new Set(pelaajaData.ennusteet.ottelut.filter(vihjeOttelu).map(o => o.avain));
  for (const nimi of ["EpicBet", "Coolbet"]) {
    const y = pelaajaData.muut[nimi];
    for (const [avain, pelaajat] of Object.entries(y.kertoimet)) {
      if (!tulevat.has(avain)) { delete y.kertoimet[avain]; continue; }
      for (const [pelaaja, hinnat] of Object.entries(pelaajat)) {
        for (const [tyyppi, k] of Object.entries(hinnat)) if (!tuoreHinta(k.aika)) delete hinnat[tyyppi];
        if (!Object.keys(hinnat).length) delete pelaajat[pelaaja];
      }
    }
  }
}

// Node-testeissä document puuttuu: silloin vain apufunktiot ladataan
if (typeof document !== "undefined") {
  setInterval(() => {
    if (!pelaajaData.ennusteet) return;
    const ajat = [pelaajaData.kambiHaettu, ...MUUT_YHTIOT.map(n=>pelaajaData.muut[n].haettu),
      ...Object.values(kerroinajat), ...nhlHistoria().map(r => r.aika)];
    const nyt = Date.now();
    const rajat = ajat.map(a => Date.parse(a) + KERROIN_IKA_H * 3600000)
      .concat(pelaajaData.ennusteet.ottelut.map(o => Date.parse(o.alkaa)));
    if (rajat.some(t => t <= nyt && t > viimeTarkistus)) {
      if (onNhl()) poistaVanhatHinnat();
      naytaYhtiot();
      naytaOttelut();
    }
    viimeTarkistus = nyt;
  }, 10000);
  let viimeTarkistus = Date.now();
  // Pyydä vain julkaistu staattinen aineisto. Yhtiöiden kutsut tehdään palvelinajossa.
  setInterval(async () => {
    const e = pelaajaData.ennusteet;
    if (!onNhl() || !e?.hinnat || document.hidden || location.hash !== "#pelaajat") return;
    const uusi = await haeTiedosto(SARJAT.NHL.ennusteet);
    if (document.querySelector("#epic-tuonti textarea")?.value || document.getElementById("coolbet-liitos")?.value ||
        e !== pelaajaData.ennusteet || !onNhl() || !uusi.data?.hinnat ||
        !(Date.parse(uusi.data.paivitetty) > Date.parse(e.paivitetty)) ||
        document.querySelector("#nakyma-pelaajat form:focus-within, #nakyma-pelaajat input:focus")) return;
    pelaajaData.ennusteet = uusi.data;
    // EpicBetin ja Coolbetin hinnat säilyvät, kunnes uudet on haettu: jokaisella on oma hakuaikansa
    pelaajaData.muut.Veikkaus = tyhjatMuut("NHL").Veikkaus;
    lueNhlHinnat(uusi.data);
    lataaSeuranta();
    naytaPelaajaOtsikko();
    naytaSuodattimet();
    naytaYhtiot();
    naytaOttelut();
    paivitaMuut();
  }, 600000);
  document.getElementById("hintaseuranta").addEventListener("toggle", () => {
    naytaSeuranta();
    if (!palvelinHinnat.length && pelaajaData.ennusteet) lataaSeuranta();
  });
  document.getElementById("hintahaku").addEventListener("input",naytaSeuranta);
  const vertailu = document.getElementById("epic-vertailu");
  vertailu.addEventListener("toggle", naytaVertailu);
  vertailu.addEventListener("input", naytaVertailu);
  for (const valinta of vertailu.querySelectorAll("[data-jatkoaika]")) {
    const yhtio = valinta.dataset.jatkoaika;
    valinta.checked = saantoVahvistettu(yhtio);
    valinta.addEventListener("change", () => {
      vahvistaSaanto(yhtio, valinta.checked);
      naytaYhtiot();
      naytaOttelut();
    });
  }
  kytkeOttelutapahtumat();
  kytkeVihjeet();
  kytkeYhtiot();
  kytkeAsetukset();
  const sarjavalinta = document.getElementById("valitse-sarja");
  if (new URLSearchParams(location.search).get("sarja") === "NHL") {
    pelaajaValinnat.sarja = "NHL";
    pelaajaData.muut = tyhjatMuut("NHL");
  }
  sarjavalinta.value = pelaajaValinnat.sarja;      // selain voi muistaa vanhan valinnan
  sarjavalinta.addEventListener("change", () => vaihdaSarja(sarjavalinta.value));
  window.addEventListener("hashchange", naytaValilehti);
  vastaanotaSiirto();
  naytaValilehti();
  // Kirjanmerkiltä tullessa auki Kertoimet-välilehti: siellä näkyy, tulivatko hinnat. ulkoasu.js ladataan tämän jälkeen
  document.addEventListener("DOMContentLoaded", () => siirtoValmis?.then(() => {
    if (!siirtoViesti) return;
    naytaOsio("pelaajat", "hinnat");
    naytaYhtiot();
  }));
}

// Sama markkinatulkinta palvelinajossa ja paikallisessa esikatselussa.
if (typeof module !== "undefined" && require.main === module) {
  const {aineisto, pelaajat, raportti} = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
  pelaajaValinnat.sarja = "NHL";
  const tulos = {};
  for (const [yhtio, pelit] of Object.entries(aineisto)) {
    tulos[yhtio] = {};
    for (const [avain, tarjoukset] of Object.entries(pelit)) {
      if (yhtio === "Unibet") {
        const d = nhlKambiRaportti(tarjoukset, pelaajat[avain]);
        tulos[yhtio][avain] = d.hinnat;
        Object.assign(raportti[avain], d.raportti);
      } else tulos[yhtio][avain] = veikkausVedot(tarjoukset);
    }
  }
  process.stdout.write(JSON.stringify({tulos, raportti}));
}
