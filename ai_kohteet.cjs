// Tekoälyn tutkittavat pelit ja niiden vedot (ai_arviot.py): node ai_kohteet.cjs [tunteja] [vetoja pelistä]
// Laskee vedot samalla koodilla kuin sivu, joten arviot koskevat juuri niitä vetoja, jotka sivulla ovat ylimpänä.
// Tulostaa JSON-listan peleistä. Hinnat haetaan yhtiöiltä kerran.
const fs = require("fs");
const path = require("path");

const lue = nimi => fs.readFileSync(path.join(__dirname, nimi), "utf8");
const YHDISTELMAT = new Function(lue("yhdistelmat.js") + "\nreturn YHDISTELMAT;")();
const koodi = lue("pelaajat.js");

// Pelin parhaat vedot: ensin ne, joilla on vertailuhinta, sitten pelkän mallin varassa olevat. Sama pelaaja vain kerran.
function valitse(osat, montako) {
  const etu = o => YHDISTELMAT.kasvu(o.varovainen ?? o.tn, o.kerroin);
  const jono = osat.filter(o => o.value > 0)
    .sort((a, b) => (b.markkina !== null) - (a.markkina !== null) || etu(b) - etu(a) || b.value - a.value);
  const pelaajat = new Set();
  return jono.filter(o => !pelaajat.has(o.pelaaja.id) && pelaajat.add(o.pelaaja.id)).slice(0, montako);
}

function kuvaus(m, o, tiedot) {
  const { ottelu, pelaaja, avain } = o;
  const arvio = m.analysoiKohde(ottelu, pelaaja, avain, o.kerroin, o.yhtio);
  const vahdit = YHDISTELMAT.ottelunVahdit(o.sarja, ottelu, m.data.ennusteet, tiedot);
  return { tunnus: `${ottelu.avain}|${pelaaja.id}|${avain}`, sarja: o.sarja, alkaa: ottelu.alkaa, koti: ottelu.koti, vieras: ottelu.vieras,
    nimi: pelaaja.nimi, joukkue: pelaaja.joukkue, veto: m.VETOTYYPIT[avain], kerroin: o.kerroin, yhtio: o.yhtio, tn: o.tn, malli: o.malli,
    markkina: o.markkina, value: o.value, kokoonpano: !!ottelu.kokoonpano, ketju: pelaaja.ketju, kausi: pelaaja.kausi, viime: pelaaja.viime,
    tausta: pelaaja.tausta || null, odotetut_maalit: ottelu.odotetut_maalit, eilen: ottelu.eilen || null,
    vahdit: vahdit.map(v => v && { nimi: v.nimi, tila: v.tila, torjunta: v.tilasto ? v.tilasto.torjunta : null, viime: v.tilasto ? v.tilasto.torjunta_viime : null }),
    plussat: arvio.plussat, riskit: arvio.riskit };
}

// Jokainen pelaaja, jolla on yli 25 %:n osuma jossakin sivun vetotyypissä, saa tekoälyltä oman selityksen (käyttäjän pyyntö
// 27.12.2026). Osuma on sama kuin sivulla, joten kerrointa ei tarvita: EpicBetin ja Coolbetin hinnat näkyvät vain käyttäjän selaimessa.
const TUTKI_TN = 0.25;

function pelaajanKuvaus(m, sarja, ottelu, p) {
  const tn = {};
  for (const avain of YHDISTELMAT.sallitutTyypit(m, sarja)) {
    const osuma = m.pelaajanTn(ottelu, p, avain).tn;
    if (osuma > TUTKI_TN || ["maalit_1", "syotot_1", "pisteet_1"].includes(avain)) tn[m.VETOTYYPIT[avain]] = osuma;
  }
  return { id: String(p.id), nimi: p.nimi, joukkue: p.joukkue, ketju: p.ketju || null, tutki: Object.values(tn).some(x => x > TUTKI_TN), tn,
    kausi: p.kausi || null, viime: p.viime || null, tausta: p.tausta || null };
}

// Peli ja sen kaikki pelaajat: uutisen saa kertoa kenestä tahansa nimilistalta
function pelinKuvaus(m, sarja, ottelu, osat, montako, tiedot) {
  const vedot = valitse(osat.filter(o => o.sarja === sarja && o.ottelu.avain === ottelu.avain), montako);
  return { avain: ottelu.avain, sarja, alkaa: ottelu.alkaa, koti: ottelu.koti, vieras: ottelu.vieras, kokoonpano: !!ottelu.kokoonpano,
    vahdit: YHDISTELMAT.ottelunVahdit(sarja, ottelu, m.data.ennusteet, tiedot).map(v => v && { nimi: v.nimi, tila: v.tila }),
    pelaajat: (ottelu.pelaajat || []).map(p => pelaajanKuvaus(m, sarja, ottelu, p)), vedot: vedot.map(o => kuvaus(m, o, tiedot)) };
}

async function aja(tunnit, montako) {
  const moottorit = {};
  for (const sarja of ["Liiga", "NHL"]) {
    const m = YHDISTELMAT.luoMoottori(koodi, sarja);
    m.data.ennusteet = JSON.parse(lue(m.SARJAT[sarja].ennusteet));
    if (sarja === "Liiga") await m.paivitaKokoonpanot();
    if (sarja === "Liiga" || !m.lueNhlHinnat(m.data.ennusteet)) await m.paivitaKambi();
    await m.paivitaMuut();
    moottorit[sarja] = m;
    console.error(sarja, "Unibet:", m.data.kambiTila, m.kertoimiaYhteensa(m.data.kambi), "Veikkaus:", m.kertoimiaYhteensa(m.data.muut.Veikkaus.kertoimet));
  }
  const tiedot = JSON.parse(lue("yhdistelmatiedot.json"));
  const nyt = Date.now();
  const { osat } = YHDISTELMAT.ehdotukset(moottorit, { ...YHDISTELMAT.OLETUKSET, tunnit }, nyt);
  return Object.entries(moottorit).flatMap(([sarja, m]) => (m.data.ennusteet.ottelut || [])
    .filter(o => !o.paattynyt && Date.parse(o.alkaa) > nyt && Date.parse(o.alkaa) < nyt + tunnit * 3600000)
    .map(o => pelinKuvaus(m, sarja, o, osat, montako, tiedot)))
    .sort((a, b) => Date.parse(a.alkaa) - Date.parse(b.alkaa));
}

if (require.main === module) {
  aja(Number(process.argv[2]) || 30, Number(process.argv[3]) || 8)
    .then(k => process.stdout.write(JSON.stringify(k)), v => { console.error(v); process.exit(1); });
} else {
  module.exports = { valitse, pelinKuvaus, YHDISTELMAT };
}
