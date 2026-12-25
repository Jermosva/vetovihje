// Tekoälyn arvioitavat pelaajavedot (ai_arviot.py): node ai_kohteet.cjs [montako]
// Laskee vedot samalla koodilla kuin sivu, joten arviot koskevat juuri niitä vetoja, jotka sivulla ovat ylimpänä.
// Tulostaa JSON-listan. Hinnat haetaan yhtiöiltä kerran.
const fs = require("fs");
const path = require("path");

const lue = nimi => fs.readFileSync(path.join(__dirname, nimi), "utf8");
const YHDISTELMAT = new Function(lue("yhdistelmat.js") + "\nreturn YHDISTELMAT;")();
const koodi = lue("pelaajat.js");

// Järjestys: ehdotettujen lappujen pelaajat, sitten yksittäiset vedot, joilla on vertailuhinta, ja viimeisenä pelkän mallin
// varassa olevat. Sama pelaaja vain kerran, enintään kaksi pelaajaa samasta pelistä.
function valitse(lista, montako) {
  const { osat, tuplat, triplat, epavarmat } = lista;
  const hyvat = osat.filter(o => o.value >= 5);
  const jarjestetty = kentta => hyvat.filter(o => (o.markkina !== null) === kentta)
    .sort((a, b) => YHDISTELMAT.kasvu(b.varovainen ?? b.tn, b.kerroin) - YHDISTELMAT.kasvu(a.varovainen ?? a.tn, a.kerroin));
  const jono = [...tuplat.slice(0, 5), ...triplat.slice(0, 2)].flatMap(y => y.osat)
    .concat(jarjestetty(true), epavarmat.slice(0, 3).flatMap(y => y.osat), jarjestetty(false));
  const valitut = [], pelaajat = new Set(), pelit = {};
  for (const o of jono) {
    const pelaaja = o.sarja + o.pelaaja.id, peli = o.ottelu.avain;
    if (valitut.length >= montako || pelaajat.has(pelaaja) || (pelit[peli] || 0) >= 2) continue;
    pelaajat.add(pelaaja);
    pelit[peli] = (pelit[peli] || 0) + 1;
    valitut.push(o);
  }
  return valitut;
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

async function aja(montako) {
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
  const lista = YHDISTELMAT.ehdotukset(moottorit, { ...YHDISTELMAT.OLETUKSET }, Date.now());
  return valitse(lista, montako).map(o => kuvaus(moottorit[o.sarja], o, tiedot));
}

if (require.main === module) {
  aja(Number(process.argv[2]) || 12).then(k => process.stdout.write(JSON.stringify(k)), v => { console.error(v); process.exit(1); });
} else {
  module.exports = { valitse, kuvaus, YHDISTELMAT };
}
