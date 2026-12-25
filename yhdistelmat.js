// Yhdistelmä pelaajat -välilehti: tupla- ja triplavedot Liigan ja NHL:n pelaajavedoista.
//
// Todennäköisyydet, kertoimet ja kokoonpanot tulevat pelaajat.js:n laskennasta. Se osaa yhden sarjan kerrallaan, joten sama
// koodi ladataan tänne kaksi kertaa omiin muuttujiinsa (luoMoottori). Näin sama veto saa aina saman luvun molemmilla
// välilehdillä, eikä mallia tarvitse kirjoittaa kahteen paikkaan.
//
// Säännöt (perustelut: analyysi/README.md, "Yhdistelmävedot"):
//  - Kaikki vedot ovat samalta yhtiöltä, koska yhdistelmä pelataan yhtenä lappuna.
//  - Yhdestä pelistä vain yksi pelaaja ja sama pelaaja vain kerran (käyttäjän sääntö 25.12.2026: yhtiöt eivät hyväksy muuta).
//    Sarjat saa yhdistää. Eri pelien vedot osuvat toisistaan riippumatta, joten todennäköisyydet kerrotaan keskenään.
//  - Mukaan lasketaan kaikki vedot, joiden value on vähintään LAHES_VALUE. Yhdistelmää ehdotetaan vain, jos se on parempi kuin
//    mikään sen vedoista yksin. Siksi miinusvalueinen veto ei koskaan jää ehdotukseen: se laskee aina toisen valueta.
//  - Pois jäävät yhdistelmät, joiden osuma on alle 20 % eikä value ole yli 40 % (käyttäjän sääntö 25.12.2026, funktio kelpaa).

const YHDISTELMAT = (() => {
  const SARJANIMET = ["Liiga", "NHL"];
  const MIN_OSUMA = 0.20;            // tätä harvemmin osuva yhdistelmä vaatii valueta yli POIKKEUS_VALUE
  const POIKKEUS_VALUE = 40;         // prosenttia
  const MIN_OSAN_TN = 0.08;          // sama raja kuin pelaajavetojen vihjeissä (ISO_MIN_TN)
  const NAKYVISSA = 5;
  const ENINTAAN = 30;
  const SAMA_VETO_ENINTAAN = 2;      // sama pelaajaveto enintään näin monessa ehdotuksessa ennen Näytä kaikki -nappia
  const LAHES_VALUE = -5 - 1e-9;     // "melkein valueta": prosenttia. 1e-9 = pyöristysvirhe
  const TUPLAN_EHDOKKAAT = 400;      // lasketaan vain parhaista vedoista, jotta puhelin ei hidastu
  const TRIPLAN_EHDOKKAAT = 60;
  const PAIVITA_MIN = 3;             // yhtiöt estävät liian tiheät haut
  const ASETUS_AVAIN = "yhdistelmat_asetukset_v1";
  const LAPPU_AVAIN = "yhdistelmat_lappu_v1";
  const TIEDOSTO = "yhdistelmavedot.json";
  const TULOSTIEDOSTO = "yhdistelmavedot_tulokset.json";
  const YHTIOJARJESTYS = ["EpicBet", "Unibet", "Veikkaus", "Coolbet"];
  const NHL_ALOITTAJA_OSUU = 64;     // % otteluista (kausi 2026–27, n 880), yhdistelmatiedot.py: nhl_aloittaja
  const OLETUKSET = { yhtio: "epic", sarja: "", minOsuma: 0.2, minValue: 5, tunnit: 48, vahvistetut: false, pudotus: 15 };

  // ---------- Todennäköisyyslaskenta ----------

  const samaPeli = (a, b) => a.sarja === b.sarja && a.ottelu.avain === b.ottelu.avain;
  const samaPelaaja = (a, b) => a.sarja === b.sarja && String(a.pelaaja.id) === String(b.pelaaja.id);
  // Voiko vedot pelata samalla lapulla
  const sopivat = osat => osat.every((a, i) => osat.slice(i + 1).every(b => !samaPeli(a, b) && !samaPelaaja(a, b)));

  // Todennäköisyys, että kaikki osuvat. kentta = "tn" tai "varovainen". null = arvio puuttuu joltakin vedolta
  const yhteisTn = (osat, kentta = "tn") => osat.reduce((tulo, o) => tulo === null || typeof o[kentta] !== "number" ? null : tulo * o[kentta], 1);

  // Yhtiön arvio, kun marginaali jaetaan tasan molemmille vaihtoehdoille (sama kuin mallien_seuranta.py: reilu_tn "tasan").
  // Nykyinen tapa ottaa marginaalin pois suhteessa hintaan ja jättää pitkät kertoimet liian todennäköisiksi: mitattu ero
  // on 1–6 %-yksikköä, ja yhdistelmässä virheet kertautuvat.
  function tasanReilu(kerroin, reilu) {
    const kylla = 1 / kerroin;
    const ei = kylla / reilu - kylla;
    return Math.min(Math.max(kylla - (kylla + ei - 1) / 2, 0.005), 0.995);
  }

  // Pitkän aikavälin kasvu, kun panos on optimaalinen (Kelly). Suosii osuvia vetoja: 5 % valueta 50 %:n osumalla on parempi
  // kuin 5 % valueta 10 %:n osumalla. 0 = ei kannata pelata.
  function kasvu(tn, kerroin) {
    if (!(tn * kerroin > 1)) return 0;
    const raja = 1 / kerroin;
    return tn * Math.log(tn / raja) + (1 - tn) * Math.log((1 - tn) / (1 - raja));
  }

  const value = (tn, kerroin) => (tn * kerroin - 1) * 100;

  // Käyttäjän sääntö: alle 20 %:n osuma kelpaa vain, jos value on yli 40 %. Poikkeus vaatii markkinan arvion (varovainen):
  // ilman sitä suuri value on yleensä mallin virhe (25.12.2026: 5 %:n tupla kertoimella 56 näytti +193 %).
  const kelpaa = y => y.tn >= MIN_OSUMA || (y.value > POIKKEUS_VALUE && y.varovainen !== null);

  // ---------- Vedot ja yhdistelmät ----------

  // Yksi veto yhden yhtiön hinnalla. m = sarjan moottori
  function teeOsa(m, sarja, ottelu, pelaaja, avain, hinta) {
    const t = m.pelaajanTn(ottelu, pelaaja, avain);
    if (typeof t.tn !== "number" || !(t.tn > 0 && t.tn < 1)) return null;
    const varovainen = t.sidottu
      ? m.sidoMarkkinaan(t.malli, tasanReilu(t.kambi.kerroin, t.kambi.markkina), m.markkinaPaino()) : null;
    const kerroin = hinta ? hinta.kerroin : null;
    return { sarja, ottelu, pelaaja, avain, tn: t.tn, malli: t.malli, markkina: t.sidottu ? t.kambi.markkina : null,
             varovainen: varovainen === null ? null : Math.min(varovainen, t.tn),
             yhtio: hinta ? hinta.yhtio : null, kerroin, aika: hinta ? hinta.aika : null,
             value: kerroin ? value(t.tn, kerroin) : null };
  }

  function sallitutTyypit(m, sarja) {
    return sarja === "NHL" ? m.sarjanVetotyypit().filter(a => !m.EI_VIHJEITA.includes(a)) : m.VIHJE_TYYPIT;
  }

  function tulevatOttelut(m, asetukset, nyt) {
    return ((m.data.ennusteet || {}).ottelut || []).filter(o => {
      const alkaa = Date.parse(o.alkaa);
      return !o.paattynyt && alkaa > nyt && (!asetukset.tunnit || alkaa < nyt + asetukset.tunnit * 3600000) &&
        (o.kokoonpano || (!asetukset.vahvistetut && m.onEnnakko(o)));
    });
  }

  // Kaikki vedot, joille jollakin yhtiöllä on hinta: yksi osa / yhtiö
  function keraaOsat(moottorit, asetukset, nyt) {
    const osat = [];
    for (const [sarja, m] of Object.entries(moottorit)) {
      if (!m.data.ennusteet || (asetukset.sarja && asetukset.sarja !== sarja)) continue;
      for (const ottelu of tulevatOttelut(m, asetukset, nyt)) {
        for (const pelaaja of ottelu.pelaajat || []) {
          if (m.onPoissaolo(pelaaja)) continue;
          for (const avain of sallitutTyypit(m, sarja)) {
            for (const hinta of m.kaikkiKertoimet(ottelu, pelaaja, avain)) {
              const osa = teeOsa(m, sarja, ottelu, pelaaja, avain, hinta);
              if (osa && osa.tn >= MIN_OSAN_TN) osat.push(osa);
            }
          }
        }
      }
    }
    return osat;
  }

  const osanTunnus = o => o.sarja + "|" + o.ottelu.avain + "|" + o.pelaaja.id + "|" + o.avain;

  function laske(osat, kerroin) {
    const hinta = kerroin === undefined ? osat.reduce((tulo, o) => tulo * o.kerroin, 1) : kerroin;
    const tn = yhteisTn(osat);
    const varovainen = yhteisTn(osat, "varovainen");
    return { osat, yhtio: osat[0].yhtio, kerroin: hinta, tn, varovainen,
             value: hinta && tn !== null ? value(tn, hinta) : null,
             varovainenValue: hinta && varovainen !== null ? value(varovainen, hinta) : null,
             kasvu: hinta && tn !== null ? kasvu(varovainen ?? tn, hinta) : 0 };
  }

  // Onko yhdistelmä parempi kuin sen paras veto yksin? -> { kylla, paras, syy }. paras = arvokkain veto yksin
  function vertaaYksin(y) {
    const hinnoitellut = y.osat.filter(o => o.value !== null);
    const paras = hinnoitellut.sort((a, b) => b.value - a.value)[0] || null;
    const heikko = hinnoitellut.find(o => o.value <= 0);
    const syy = y.value === null || !paras ? "hinta puuttuu" : y.value <= 0 ? "miinus" : heikko ? "heikko" : !kelpaa(y) ? "osuma" : null;
    return { kylla: syy === null, paras, heikko, syy };
  }

  // "paras": jokainen veto on kannattava myös varovaisella arviolla. "epavarma": value on vain mallin varassa tai katoaa
  // varovaisella arviolla. null = ei näytetä.
  function luokka(y, asetukset) {
    if (y.value < asetukset.minValue || !vertaaYksin(y).kylla) return null;
    if (y.tn < asetukset.minOsuma && y.value <= POIKKEUS_VALUE) return null;
    return y.osat.every(o => o.varovainen !== null && o.varovainen * o.kerroin > 1) ? "paras" : "epavarma";
  }

  // Yhden yhtiön tuplat ja triplat. osat = tämän yhtiön vedot. -> { lista, laskettu }
  function rakenna(osat, asetukset) {
    const etu = o => kasvu(o.varovainen ?? o.tn, o.kerroin);
    const ehdokkaat = osat.filter(o => o.value >= LAHES_VALUE).sort((a, b) => etu(b) - etu(a) || b.value - a.value).slice(0, TUPLAN_EHDOKKAAT);
    const lista = [];
    let laskettu = 0;
    const lisaa = valitut => {
      if (!sopivat(valitut)) return;
      laskettu++;
      const y = laske(valitut);
      y.luokka = luokka(y, asetukset);
      if (y.luokka) lista.push(y);
    };
    ehdokkaat.forEach((a, i) => ehdokkaat.slice(i + 1).forEach(b => lisaa([a, b])));
    const parhaat = ehdokkaat.slice(0, TRIPLAN_EHDOKKAAT);
    parhaat.forEach((a, i) => parhaat.slice(i + 1).forEach((b, j) => {
      if (sopivat([a, b])) parhaat.slice(i + j + 2).forEach(c => lisaa([a, b, c]));
    }));
    return { lista: lista.sort((a, b) => b.kasvu - a.kasvu), laskettu };
  }

  // Sama hyvä veto olisi muuten jokaisessa ehdotuksessa. Listan alkuun tulevat vaihtelevat yhdistelmät.
  function vaihtele(lista) {
    const maarat = {};
    const alku = [];
    const loput = [];
    for (const y of lista) {
      const tunnukset = y.osat.map(osanTunnus);
      if (alku.length < NAKYVISSA && tunnukset.every(t => (maarat[t] || 0) < SAMA_VETO_ENINTAAN)) {
        tunnukset.forEach(t => { maarat[t] = (maarat[t] || 0) + 1; });
        alku.push(y);
      } else loput.push(y);
    }
    return [...alku, ...loput].slice(0, ENINTAAN);
  }

  // Olisiko yksittäinen veto parempi tuplana? tupla = paras pari, joka nostaa valueta eikä laske osumaa yli asetukset.pudotus
  // %-yksikköä. Jos sellaista ei ole, lahin = paras kokeiltu pari, jotta käyttäjä näkee, miksi yksin on parempi.
  function tuplausvertailu(osat, asetukset) {
    const ehdokkaat = osat.filter(o => o.value >= LAHES_VALUE);
    const rivit = [];
    for (const yksin of ehdokkaat) {
      if (yksin.value <= 0 || !kelpaa(yksin)) continue;
      let tupla = null;
      let lahin = null;
      let kokeiltu = 0;
      for (const pari of ehdokkaat) {
        if (!sopivat([yksin, pari])) continue;
        kokeiltu++;
        const y = laske([yksin, pari]);
        if (!lahin || y.kasvu > lahin.kasvu) lahin = y;
        if (!(y.value > yksin.value) || !kelpaa(y) || (yksin.tn - y.tn) * 100 > asetukset.pudotus) continue;
        // Varovainen arvio ei saa heiketä: muuten lisävalue on vain laskutavan harhaa
        if (yksin.varovainen !== null && !(pari.varovainen !== null && pari.varovainen * pari.kerroin > 1)) continue;
        if (!tupla || y.value > tupla.value) tupla = y;
      }
      rivit.push({ yksin, tupla, lahin, kokeiltu, kasvuYksin: kasvu(yksin.varovainen ?? yksin.tn, yksin.kerroin) });
    }
    return rivit.sort((a, b) => (b.yksin.varovainen !== null) - (a.yksin.varovainen !== null) || (b.tupla ? 1 : 0) - (a.tupla ? 1 : 0) ||
      b.kasvuYksin - a.kasvuYksin);
  }

  // Minkä yhtiön vedoista ehdotukset tehdään. EpicBet ensin: muut vain, jos EpicBetiltä ei ole yhtään hintaa.
  function valitseYhtiot(osat, valinta) {
    const olemassa = YHTIOJARJESTYS.filter(y => osat.some(o => o.yhtio === y));
    if (valinta === "epic") return olemassa.includes("EpicBet") ? ["EpicBet"] : olemassa;
    return valinta === "kaikki" ? olemassa : olemassa.filter(y => y === valinta);
  }

  // Sama yhdistelmä muilla yhtiöillä: [{yhtio, kerroin}] suurimmasta pienimpään
  function muutHinnat(y, osat) {
    const hinnat = new Map(osat.map(o => [osanTunnus(o) + "|" + o.yhtio, o.kerroin]));
    return YHTIOJARJESTYS.filter(yhtio => yhtio !== y.yhtio).map(yhtio => {
      const kertoimet = y.osat.map(o => hinnat.get(osanTunnus(o) + "|" + yhtio));
      return kertoimet.every(Boolean) ? { yhtio, kerroin: kertoimet.reduce((a, b) => a * b, 1) } : null;
    }).filter(Boolean).sort((a, b) => b.kerroin - a.kerroin);
  }

  // Kaikki listat kerralla. moottorit = { Liiga: moottori, NHL: moottori }
  function ehdotukset(moottorit, asetukset, nyt) {
    const muisti = paalla => Object.values(moottorit).forEach(m => m.hakumuisti(paalla));
    muisti(true);
    try {
      return laskeEhdotukset(moottorit, asetukset, nyt);
    } finally {
      muisti(false);
    }
  }

  function laskeEhdotukset(moottorit, asetukset, nyt) {
    const osat = keraaOsat(moottorit, asetukset, nyt);
    const yhtiot = valitseYhtiot(osat, asetukset.yhtio);
    let kaikki = [];
    let vertailu = [];
    let laskettu = 0;
    for (const yhtio of yhtiot) {
      const omat = osat.filter(o => o.yhtio === yhtio);
      const tulos = rakenna(omat, asetukset);
      kaikki = kaikki.concat(tulos.lista);
      laskettu += tulos.laskettu;
      vertailu = vertailu.concat(tuplausvertailu(omat, asetukset));
    }
    // Sama yhdistelmä usealta yhtiöltä: vain paras hinta
    const nahdyt = new Set();
    kaikki = kaikki.sort((a, b) => b.kasvu - a.kasvu).filter(y => {
      const tunnus = y.osat.map(osanTunnus).sort().join("+");
      return !nahdyt.has(tunnus) && nahdyt.add(tunnus);
    });
    const lista = (osia, luokka) => kaikki.filter(y => y.osat.length === osia && y.luokka === luokka);
    return { osat, yhtiot, tuplat: lista(2, "paras"), triplat: lista(3, "paras"),
             epavarmat: kaikki.filter(y => y.luokka === "epavarma"), vertailu, laskettu };
  }

  // ---------- Maalivahdit ----------

  // [koti, vieras]: {nimi, tila, tilasto, vaikutus}. vaikutus = kuinka paljon vahti muuttaa vastustajan maaliodotusta
  // mallissa (vain Liiga: NHL-testissä aloittajan tieto ei parantanut ennusteita).
  function ottelunVahdit(sarja, ottelu, ennusteet, tiedot) {
    const vahdit = (tiedot && tiedot.maalivahdit) || {};
    if (sarja === "NHL") {
      const nhl = vahdit.NHL || {};
      const idt = (nhl.aloittajat || {})[ottelu.avain] || [];
      return [ottelu.koti, ottelu.vieras].map((joukkue, i) => {
        const v = (((nhl.joukkueet || {})[joukkue] || {}).vahdit || []).find(x => x.id === idt[i]);
        return v ? { nimi: v.nimi, tila: "arvio", tilasto: v, vaikutus: null } : null;
      });
    }
    const liiga = vahdit.Liiga || {};
    return [0, 1].map(i => {
      const oikea = (ottelu.aloittavat_vahdit || [])[i];
      const nimi = oikea ? oikea.nimi : (ottelu.oletetut_vahdit || [])[i];
      if (!nimi) return null;
      const id = oikea ? String(oikea.id) : Object.keys(liiga).find(k => liiga[k].nimi === nimi && k in (ottelu.vahdit || {}));
      const taso = (ottelu.vahdit || {})[id];
      const malli = (ennusteet || {}).malli || {};
      const vaikutus = typeof taso === "number" && malli.mv_paino
        ? ((1 - malli.mv_paino * taso) ** malli.ottelukerroin_paino - 1) * 100 : null;
      return { nimi, tila: oikea ? "vahvistettu" : "oletettu", tilasto: liiga[id] || null, vaikutus };
    });
  }

  // ---------- Moottori: pelaajat.js omilla muuttujillaan ----------

  const VIENTI = `
    naytaYhtiot = naytaOttelut = naytaPelaajaOtsikko = naytaKirjanmerkki = lataaSeuranta = kirjaaHinnat = () => {};
    // Sama pelaaja etsitään yhtiön listasta kerran jokaista vetotyyppiä kohti. Muisti on päällä vain yhden laskennan ajan
    // (ehdotukset), joten uudet hinnat ja kokoonpanot eivät jää sen taakse.
    let loydetyt = null;
    const etsi = etsiPelaajanKertoimet;
    etsiPelaajanKertoimet = (kertoimet, ottelu, pelaaja, yhtio) => {
      if (!loydetyt || !kertoimet) return etsi(kertoimet, ottelu, pelaaja, yhtio);
      if (!loydetyt.has(kertoimet)) loydetyt.set(kertoimet, new Map());
      const omat = loydetyt.get(kertoimet);
      const avain = pelaaja.id + "|" + yhtio;
      if (!omat.has(avain)) omat.set(avain, etsi(kertoimet, ottelu, pelaaja, yhtio));
      return omat.get(avain);
    };
    return { data: pelaajaData, valinnat: pelaajaValinnat, SARJAT, EI_VIHJEITA, VIHJE_TYYPIT, VETOTYYPIT, KAMBI_YHTIO, MUUT_YHTIOT,
      tyhjatMuut, haeTiedosto, lueNhlHinnat, paivitaKokoonpanot, paivitaKambi, paivitaMuut, kaikkiKertoimet, pelaajanTn, sidoMarkkinaan,
      markkinaPaino, onEnnakko, onPoissaolo, sarjanVetotyypit, analysoiKohde, yhtionTila, kertoimiaYhteensa, haeVedotApista,
      muokkaaVetoja, lueToken, ottelunNimi, hakumuisti: paalla => { loydetyt = paalla ? new Map() : null; } };`;

  function luoMoottori(koodi, sarja) {
    // document ja module puuttuvat, joten pelaajat.js lataa vain funktionsa eikä koske sivuun (sama kuin Node-testeissä)
    const m = new Function("document", "module", koodi + VIENTI)(undefined, undefined);
    m.valinnat.sarja = sarja;
    m.data.muut = m.tyhjatMuut(sarja);
    return m;
  }

  // Tallennus omaan tiedostoonsa samalla koodilla kuin pelaajavedot
  function luoTallentaja(koodi) {
    const vanha = "/contents/pelaajavedot.json\"";
    if (koodi.split(vanha).length !== 2) throw new Error("Tallennusosoitetta ei löytynyt.");
    return luoMoottori(koodi.replace(vanha, "/contents/" + TIEDOSTO + "\""), "Liiga");
  }

  async function lataaSarja(m, valmis) {
    const ennusteet = await m.haeTiedosto(m.SARJAT[m.valinnat.sarja].ennusteet);
    if (ennusteet.tila !== "ok") throw new Error("ennusteita ei saatu");
    m.data.ennusteet = ennusteet.data;
    valmis();
    if (m.valinnat.sarja !== "NHL") await m.paivitaKokoonpanot();
    if (m.valinnat.sarja !== "NHL" || !m.lueNhlHinnat(ennusteet.data)) await m.paivitaKambi();
    valmis();
    await m.paivitaMuut();
    valmis();
  }

  // ---------- Näkymä ----------

  const tila = { moottorit: {}, tallentaja: null, tiedot: null, virheet: {}, haettu: 0, haetaan: false, asetukset: { ...OLETUKSET },
                 kaikki: new Set(), lista: null, lappu: { osat: [], kerroin: "", panos: "10", yhtio: "EpicBet" }, vedot: null, tulokset: {}, viesti: "" };
  const el = id => document.getElementById(id);
  const pros = tn => desimaali(tn * 100, tn < 0.1 ? 1 : 0) + " %";
  const merkki = v => v === null ? "–" : `<b class="${v > 0 ? "plus" : "miinus"}">${prosenttina(v)}</b>`;
  const aika = a => new Date(a).toLocaleDateString("fi-FI", { weekday: "short", day: "numeric", month: "numeric", timeZone: "Europe/Helsinki" }) +
    " " + kelloSuomeksi(a);

  function vahtiTeksti(v) {
    if (!v) return "ei tiedossa";
    const t = v.tilasto;
    const luvut = t && t.torjunta !== null ? ` ${desimaali(t.torjunta * 100, 1)} %` +
      (t.torjunta_viime !== null && t.pelit > 5 ? ` (5 viime peliä ${desimaali(t.torjunta_viime * 100, 1)} %)` : "") + `, ${t.pelit} peliä` : "";
    return suojaa(v.nimi) + luvut + " · " + v.tila;
  }

  // Vedon perustelut: samat tekijät kuin pelaajavedoissa ja lisäksi molemmat maalivahdit
  function osanPerustelu(osa) {
    const m = tila.moottorit[osa.sarja];
    const koti = osa.pelaaja.joukkue === osa.ottelu.koti;
    const vahdit = ottelunVahdit(osa.sarja, osa.ottelu, m.data.ennusteet, tila.tiedot);
    const oma = vahdit[koti ? 0 : 1];
    const vastus = vahdit[koti ? 1 : 0];
    const { kausi = {}, viime = {}, tausta = {}, lambda = {} } = osa.pelaaja;
    const a = osa.kerroin ? m.analysoiKohde(osa.ottelu, osa.pelaaja, osa.avain, osa.kerroin, osa.yhtio) : { plussat: [], riskit: [] };
    const lista = (nimi, rivit) => rivit.length ? `<p><b>${nimi}</b></p>` + rivit.map(r => `<div>• ${suojaa(r)}</div>`).join("") : "";
    const vaikutus = vastus && vastus.vaikutus !== null
      ? ` Vaikutus arvioon ${prosenttina(vastus.vaikutus)} (jo mukana).` : osa.sarja === "NHL"
        ? ` Aloittaja on arvaus, joka osuu ${NHL_ALOITTAJA_OSUU} %:ssa peleistä. Se ei muuta arviota.` : "";
    return `<div class="yhd-perustelu">
      <div><b>${suojaa(osa.pelaaja.nimi)}</b> · ${VETOTYYPIT[osa.avain]} · ${koti ? "kotipeli" : "vieraspeli"}${osa.pelaaja.ketju ? ` · ketju ${osa.pelaaja.ketju}` : ""}</div>
      <div>Osuma ${pros(osa.tn)} (malli ${pros(osa.malli)}${osa.markkina === null ? ", markkinan arviota ei ole" : `, markkina ${pros(osa.markkina)}`}${
        osa.varovainen === null ? "" : `, varovainen ${pros(osa.varovainen)}`})</div>
      <div>Kausi: ${kausi.maalit ?? "–"}+${kausi.syotot ?? "–"} / ${kausi.ottelut ?? "–"} peliä. Vire: ${viime.maalit ?? "–"}+${viime.syotot ?? "–"} / ${viime.ottelut ?? "–"} viime peliä${
        tausta.toi5 ? `. Peliaika ${Math.floor(tausta.toi5 / 60)} min` : ""}${tausta.yv5 ? `, ylivoimaa ${desimaali(tausta.yv5 / 60, 1)} min` : ""}</div>
      <div>Odotus: ${desimaali(lambda.maalit ?? 0, 2)} maalia, ${desimaali(lambda.syotot ?? 0, 2)} syöttöä${lambda.laukaukset ? `, ${desimaali(lambda.laukaukset, 1)} laukausta` : ""}</div>
      <div>Vastustajan maalivahti: ${vahtiTeksti(vastus)}.${vaikutus}</div>
      <div>Oma maalivahti: ${vahtiTeksti(oma)}.</div>
      ${lista("Puolesta", a.plussat)}${lista("Riskit", a.riskit)}</div>`;
  }

  function osaRivi(osa) {
    const vastus = osa.pelaaja.joukkue === osa.ottelu.koti ? osa.ottelu.vieras : osa.ottelu.koti;
    const koti = osa.pelaaja.joukkue === osa.ottelu.koti;
    const nousija = osa.pelaaja.nousija ? ` <span class="nousija">▲</span>` : "";
    const varoitus = osa.markkina !== null && osa.malli - osa.markkina > 0.1
      ? ` <span title="Malli on selvästi yhtiön arviota korkeammalla: tarkista kokoonpano ja uutiset">⚠</span>` : "";
    return `<div class="yhd-osa">
      <div><b>${suojaa(osa.pelaaja.nimi)}</b>${nousija}${varoitus} · ${VETOTYYPIT[osa.avain]}</div>
      <div class="yhd-luku">${osa.kerroin ? desimaali(osa.kerroin, 2) : "–"}</div>
      <div class="tiedot">${osa.sarja} · ${suojaa(osa.pelaaja.joukkue)} ${koti ? "kotona, vastassa" : "vieraissa, vastassa"} ${suojaa(vastus)} · ${aika(osa.ottelu.alkaa)}${
        osa.ottelu.kokoonpano ? "" : " · kokoonpano oletettu"}</div>
      <div class="tiedot yhd-luku">${pros(osa.tn)}${osa.value === null ? "" : " · " + prosenttina(osa.value)}</div>
    </div>`;
  }

  function perustelut(osat) {
    return `<details class="ohje"><summary>Perustelut</summary><div>${osat.map(osanPerustelu).join("")}</div></details>`;
  }

  function yhdistelmaKortti(y, lahde, i) {
    const muut = muutHinnat(y, tila.lista.osat);
    const parempi = muut[0] && muut[0].kerroin > y.kerroin ? muut[0] : null;
    return `<article class="yhd-kortti">
      <div class="yhd-ylarivi"><strong>${y.osat.length === 2 ? "Tupla" : "Tripla"} ${desimaali(y.kerroin, 2)}</strong><span class="merkinta">${suojaa(y.yhtio)}</span>
        <span class="yhd-osuma">osuu ${pros(y.tn)}</span><span class="vihje-value plus">${prosenttina(y.value)}</span></div>
      ${y.osat.map(osaRivi).join("")}
      <div class="tiedot">${y.varovainen === null ? "Varovaista arviota ei ole: value on ainakin osin vain mallin varassa."
        : `Varovainen arvio: osuu ${pros(y.varovainen)}, value ${prosenttina(y.varovainenValue)}.`} Kannattaa vielä kertoimella ${desimaali(1 / y.tn, 2)}.${
        parempi ? ` <b>${suojaa(parempi.yhtio)} maksaa enemmän: ${desimaali(parempi.kerroin, 2)}.</b>`
          : muut[0] ? ` ${suojaa(muut[0].yhtio)}: ${desimaali(muut[0].kerroin, 2)}.` : ""}</div>
      ${vortti(y)}
      <button type="button" class="pieni-nappi" data-lappuun="${lahde}|${i}">Lappuun</button>
      ${perustelut(y.osat)}
    </article>`;
  }

  function listakortti(avain, otsikko, selite, lista, piirra, tyhja) {
    const auki = tila.kaikki.has(avain);
    const nakyvat = auki ? lista : lista.slice(0, NAKYVISSA);
    return `<div class="peli-kortti vihjekortti yhd-lista"><h2>${otsikko} <span class="lukumaara">${lista.length}</span></h2>
      ${ohje(selite)}
      ${lista.length ? nakyvat.map((y, i) => piirra(y, avain, i)).join("") : `<p class="selite">${tyhja}</p>`}
      ${lista.length > NAKYVISSA ? `<button type="button" class="pieni-nappi" data-kaikki="${avain}">${auki ? "Näytä vain parhaat" : `Näytä kaikki (${lista.length})`}</button>` : ""}</div>`;
  }

  const kymppi = v => euroina(v / 10);          // keskimääräinen voitto 10 euron panoksella

  // Yhden lauseen vastaus: kannattaako pelaajat laittaa samalle lapulle
  function vortti(y) {
    const v = vertaaYksin(y);
    const yksin = v.paras ? `${suojaa(v.paras.pelaaja.nimi)} yksin` : "";
    if (v.syy === "hinta puuttuu") return "";
    if (v.kylla) {
      return `<p class="yhd-vortti plus">✔ Kannattaa yhdistää: 10 € tuo keskimäärin ${kymppi(y.value)}, ${yksin} ${kymppi(v.paras.value)}. Osuma laskee ${pros(v.paras.tn)} → ${pros(y.tn)}.</p>`;
    }
    const syy = v.syy === "miinus" ? "lapun value on miinuksella."
      : v.syy === "heikko" ? `${suojaa(v.heikko.pelaaja.nimi)} laskee lapun valueta. ${yksin}: value ${prosenttina(v.paras.value)}, osuu ${pros(v.paras.tn)}.`
        : "osuma on alle 20 %, eikä value ole yli 40 % tai se on vain mallin varassa.";
    return `<p class="yhd-vortti miinus">✘ Ei kannata yhdistää: ${syy}</p>`;
  }

  function vertailuRivi(r, lahde, i) {
    const pari = r.tupla ? r.tupla.osat[1] : null;
    return `<article class="yhd-kortti">
      <div class="yhd-vertailu"><div><span class="tiedot">Yksin</span><b>${desimaali(r.yksin.kerroin, 2)}</b>osuu ${pros(r.yksin.tn)}<br>${merkki(r.yksin.value)}</div>
        ${pari ? `<div class="yhd-nuoli">→</div><div><span class="tiedot">Tuplana</span><b>${desimaali(r.tupla.kerroin, 2)}</b>osuu ${pros(r.tupla.tn)}<br>${merkki(r.tupla.value)}</div>`
          : `<div class="yhd-nuoli"></div><div class="tiedot">${r.lahin ? `Parempi yksin. Kokeiltiin ${r.kokeiltu} paria. Paras oli ${suojaa(r.lahin.osat[1].pelaaja.nimi)} (${VETOTYYPIT[r.lahin.osat[1].avain]}):
            osuma ${pros(r.lahin.tn)}, value ${prosenttina(r.lahin.value)}.` : "Muista peleistä ei löytynyt vetoa, jonka value on vähintään −5 %."}</div>`}</div>
      ${osaRivi(r.yksin)}${pari ? osaRivi(pari) : ""}
      ${(r.tupla || r.yksin).varovainen === null ? `<div class="tiedot">⚠ Value on ainakin osin vain mallin varassa: markkinan arviota ei ole vielä.</div>` : ""}
      ${pari ? `<div class="tiedot">Osuma laskee ${desimaali((r.yksin.tn - r.tupla.tn) * 100, 0)} %-yksikköä ja value nousee ${desimaali(r.tupla.value - r.yksin.value, 1)} %-yksikköä.${
        r.tupla.varovainenValue === null ? "" : ` Varovainen value tuplana ${prosenttina(r.tupla.varovainenValue)}.`}</div>
        <button type="button" class="pieni-nappi" data-lappuun="${lahde}|${i}">Lappuun</button>` : ""}
    </article>`;
  }

  function piirraListat() {
    const kohde = el("yhd-listat");
    const ladattu = Object.values(tila.moottorit).some(m => m.data.ennusteet);
    if (!ladattu) {
      kohde.innerHTML = `<div class="viestikortti">${tila.haetaan ? "Haetaan ennusteita ja kertoimia…" : "Ennusteita ei saatu. Yritä hetken päästä uudelleen."}</div>`;
      return;
    }
    const auki = new Set([...kohde.querySelectorAll("details[open]")].map(d => d.dataset.tunnus));
    const l = tila.lista = ehdotukset(tila.moottorit, tila.asetukset, Date.now());
    l.tuplat = vaihtele(l.tuplat);
    l.triplat = vaihtele(l.triplat);
    l.epavarmat = vaihtele(l.epavarmat);
    l.vertailu = l.vertailu.slice(0, ENINTAAN);
    const a = tila.asetukset;
    const hintoja = l.osat.length;
    const varalla = a.yhtio === "epic" && hintoja && !l.yhtiot.includes("EpicBet")
      ? `<p class="ennakko-varoitus">EpicBetin hintoja ei ole nyt saatavilla, joten ehdotukset ovat yhtiöiltä ${l.yhtiot.join(", ")}.</p>` : "";
    const tyhja = !hintoja
      ? "Yhtiöt eivät ole vielä julkaisseet pelaajavetoja näihin otteluihin. Liigan hinnat tulevat yleensä 1–2 päivää ennen peliä ja NHL:n pelipäivänä. Ehdotukset ilmestyvät tähän, kun hinnat on haettu."
      : l.osat.every(o => o.varovainen === null)
        ? "Unibetin vertailuhintoja ei ole vielä, joten yhtään yhdistelmää ei voi vahvistaa. Hinnat tulevat yleensä 1–2 päivää ennen Liigan peliä ja NHL:n pelipäivänä."
        : "Ei rajat täyttäviä yhdistelmiä juuri nyt. Jokaisen vedon pitää olla kannattava myös yksinään.";
    const yhteinen = `Yhdestä pelistä on vain yksi pelaaja, ja Liigan ja NHL:n pelaajat voivat olla samalla lapulla. Kaikki vedot ovat samalta yhtiöltä. Osuma on todennäköisyys, että jokainen veto osuu. Value kertoo, kuinka paljon
      vedosta jäisi keskimäärin voittoa, jos arvio on oikea. Alle 20 %:n osumat ovat mukana vain, jos value on yli 40 % ja sille on myös markkinan arvio. Järjestys painottaa sekä osumaa että
      valueta. Varovainen arvio poistaa yhtiön marginaalin tarkemmin: yksittäisen vedon pieni virhe kertautuu yhdistelmässä.`;
    const maara = hintoja ? `<p class="selite valkoinen">Laskettu ${hintoja.toLocaleString("fi-FI")} vetoa ja ${l.laskettu.toLocaleString("fi-FI")} yhdistelmää. Mukana ovat myös vedot, joista valueta puuttuu enintään 5 %.</p>` : "";
    kohde.innerHTML = varalla + maara +
      listakortti("tuplat", "✅ Parhaat tuplat", yhteinen + " Tässä listassa jokainen veto on kannattava myös varovaisella arviolla.", l.tuplat, yhdistelmaKortti, tyhja) +
      listakortti("vertailu", "Yksin vai tuplana?", `Jokaiselle kannattavalle vedolle etsitään pari, joka nostaa valueta, mutta laskee osumaa enintään ${a.pudotus} %-yksikköä.
        Osuman lasku tarkoittaa pidempiä tappioputkia, joten pidä tuplan panos pienempänä kuin yksittäisen vedon.`, l.vertailu, vertailuRivi, hintoja ? "Ei yhtään vetoa, joka olisi kannattava yksinään." : tyhja) +
      listakortti("triplat", "🎯 Triplat", yhteinen + " Tripla osuu harvemmin, joten näitä on vähän.", l.triplat, yhdistelmaKortti, tyhja) +
      listakortti("epavarmat", "⚠ Epävarmat", `Näissä value on vain mallin varassa, koska markkinan arviota ei ole, tai value katoaa varovaisella arviolla.
        Aiemmissa yksittäisissä vedoissa pelkän mallin löytämä value ei ole toteutunut. Tarkista kokoonpano ja uutiset ja pidä panos pienenä.`, l.epavarmat, yhdistelmaKortti, hintoja ? "Ei epävarmoja yhdistelmiä." : tyhja);
    kohde.querySelectorAll("details").forEach((d, i) => { d.dataset.tunnus = String(i); if (auki.has(String(i))) d.open = true; });
  }

  function piirraYhtiot() {
    const rivit = SARJANIMET.map(sarja => {
      const m = tila.moottorit[sarja];
      if (tila.virheet[sarja]) return `<div>${sarja}: <span class="miinus">${suojaa(tila.virheet[sarja])}</span></div>`;
      if (!m || !m.data.ennusteet) return `<div>${sarja}: haetaan…</div>`;
      const kambi = { tila: m.data.kambiTila, haettu: m.data.kambiHaettu };
      const yhtiot = [m.yhtionTila(m.KAMBI_YHTIO, kambi, m.kertoimiaYhteensa(m.data.kambi))]
        .concat(m.MUUT_YHTIOT.map(n => m.yhtionTila(n, m.data.muut[n], m.kertoimiaYhteensa(m.data.muut[n].kertoimet))));
      return `<div><b>${sarja}</b> (ennusteet ${m.data.ennusteet.paivitetty ? aika(m.data.ennusteet.paivitetty) : "–"})</div>` + yhtiot.map(t => `<div>${t.replace("(ohje alla)", "(ohje Pelaajavedot-välilehdellä)")}</div>`).join("");
    });
    el("yhd-yhtiolista").innerHTML = rivit.join("");
    const nappi = el("yhd-hae");
    nappi.disabled = tila.haetaan;
    nappi.textContent = tila.haetaan ? "Haetaan…" : "Hae kertoimet";
  }

  // ---------- Lappu: oma yhdistelmä ----------

  function etsiOsa(r) {
    const m = tila.moottorit[r.sarja];
    const ottelu = m && ((m.data.ennusteet || {}).ottelut || []).find(o => o.avain === r.ottelu);
    const pelaaja = ottelu && (ottelu.pelaajat || []).find(p => String(p.id) === String(r.pelaaja));
    if (!pelaaja || Date.parse(ottelu.alkaa) <= Date.now()) return null;
    const osa = teeOsa(m, r.sarja, ottelu, pelaaja, r.avain, null);
    if (osa) osa.kerroin = lueLuku(r.kerroin);
    if (osa && osa.kerroin) osa.value = value(osa.tn, osa.kerroin);
    return osa;
  }

  function lueLuku(teksti) {
    const luku = Number(String(teksti ?? "").trim().replace(",", "."));
    return Number.isFinite(luku) && luku > 1 ? luku : null;
  }

  // Lapun luvut. Yhteiskerroin on tulo, ellei käyttäjä kirjoita omaa. null = vedot eivät sovi samalle lapulle
  function laskeLappu(osat, yhteiskerroin) {
    if (!sopivat(osat)) return null;
    return laske(osat, yhteiskerroin || (osat.every(o => o.kerroin) ? undefined : null));
  }

  function tallennaLappu() {
    kirjoitaMuisti(LAPPU_AVAIN, JSON.stringify(tila.lappu));
  }

  function lisaaLappuun(osat, yhtio) {
    tila.lappu.osat = osat.map(o => ({ sarja: o.sarja, ottelu: o.ottelu.avain, pelaaja: o.pelaaja.id, avain: o.avain,
      kerroin: o.kerroin ? desimaali(o.kerroin, 2) : "" }));
    tila.lappu.kerroin = "";
    if (yhtio) tila.lappu.yhtio = yhtio;
    tila.viesti = "";
    tallennaLappu();
    piirraLappu();
    el("yhd-lappu").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function lappuTulos() {
    const osat = tila.lappu.osat.map(etsiOsa).filter(Boolean);
    if (osat.length < 2) return `<p class="selite">Lisää vähintään kaksi vetoa. Lappuun-nappi täyttää lapun ehdotuksesta.</p>`;
    const y = laskeLappu(osat, lueLuku(tila.lappu.kerroin));
    if (!y) return `<p class="miinus">Yhtiöt hyväksyvät yhdestä pelistä vain yhden pelaajan, ja sama pelaaja voi olla lapulla vain kerran. Poista toinen.</p>`;
    const kohta = (nimi, arvo) => `<div><span class="tiedot">${nimi}</span><b>${arvo}</b></div>`;
    return `<div class="yhd-luvut">${kohta("Osuu", pros(y.tn))}${kohta("Kerroin", y.kerroin ? desimaali(y.kerroin, 2) : "–")}${
      kohta("Value", merkki(y.value))}${kohta("Nollaraja", desimaali(1 / y.tn, 2))}</div>
      ${y.varovainen === null ? "" : `<p class="selite">Varovainen arvio: osuu ${pros(y.varovainen)}${y.varovainenValue === null ? "" : `, value ${prosenttina(y.varovainenValue)}`}.</p>`}
      ${vortti(y)}`;
  }

  function piirraLappu() {
    const lappu = tila.lappu;
    const rivit = lappu.osat.map((r, i) => {
      const osa = etsiOsa(r);
      if (!osa) return `<div class="yhd-lappurivi"><div class="tiedot">Ottelu on alkanut tai pelaaja puuttuu ennusteesta.</div><button type="button" class="pieni-nappi" data-poista="${i}" aria-label="Poista veto">✕</button></div>`;
      return `<div class="yhd-lappurivi"><div><b>${suojaa(osa.pelaaja.nimi)}</b> · ${VETOTYYPIT[osa.avain]}<div class="tiedot">${suojaa(osa.ottelu.koti)} – ${suojaa(osa.ottelu.vieras)} · ${aika(osa.ottelu.alkaa)} · osuu ${pros(osa.tn)}</div></div>
        <input inputmode="decimal" size="5" data-osakerroin="${i}" value="${suojaa(r.kerroin)}" aria-label="Kerroin: ${suojaa(osa.pelaaja.nimi)}" placeholder="kerroin">
        <button type="button" class="pieni-nappi" data-poista="${i}" aria-label="Poista ${suojaa(osa.pelaaja.nimi)}">✕</button></div>`;
    }).join("");
    el("yhd-lappu-rivit").innerHTML = rivit;
    el("yhd-lappu-tulos").innerHTML = lappuTulos();
    el("yhd-lappu-kerroin").value = lappu.kerroin;
    el("yhd-lappu-panos").value = lappu.panos;
    el("yhd-lappu-yhtio").value = lappu.yhtio;
    el("yhd-lappu-viesti").textContent = tila.viesti;
  }

  // Oman lapun valikot: ottelu -> pelaaja -> veto
  function piirraValikot() {
    const ottelut = SARJANIMET.flatMap(sarja => tila.moottorit[sarja]
      ? tulevatOttelut(tila.moottorit[sarja], { tunnit: 0 }, Date.now()).map(o => ({ sarja, o })) : []);
    ottelut.sort((a, b) => Date.parse(a.o.alkaa) - Date.parse(b.o.alkaa));
    const valitse = (id, vaihtoehdot) => {
      const vanha = el(id).value;
      el(id).innerHTML = vaihtoehdot.map(([arvo, nimi]) => `<option value="${suojaa(arvo)}">${suojaa(nimi)}</option>`).join("");
      if (vaihtoehdot.some(([arvo]) => String(arvo) === vanha)) el(id).value = vanha;
    };
    valitse("yhd-ottelu", ottelut.map(({ sarja, o }) => [sarja + "|" + o.avain, `${sarja}: ${o.koti} – ${o.vieras}, ${aika(o.alkaa)}`]));
    const [sarja, avain] = el("yhd-ottelu").value.split("|");
    const valittu = ottelut.find(x => x.sarja === sarja && x.o.avain === avain);
    valitse("yhd-pelaaja", valittu ? valittu.o.pelaajat.map(p => [p.id, `${p.nimi} (${p.joukkue})`]) : []);
    valitse("yhd-tyyppi", valittu ? sallitutTyypit(tila.moottorit[sarja], sarja).map(t => [t, VETOTYYPIT[t]]) : []);
  }

  // ---------- Tallennetut yhdistelmät ----------

  function rakennaVeto(osat, y, yhtio, panos, nyt) {
    const pyorista4 = x => typeof x === "number" ? Math.round(x * 10000) / 10000 : null;
    return { id: "yhd-" + new Date(nyt).toISOString().slice(0, 16).replace(/\D/g, "") + "-" + satunnainenTunniste(),
      kirjattu: new Date(nyt).toISOString(), yhtio, panos, kerroin: Math.round(y.kerroin * 1000) / 1000,
      tn: pyorista4(y.tn), varovainen_tn: pyorista4(y.varovainen), value: Math.round(y.value * 10) / 10,
      osat: osat.map(o => ({ sarja: o.sarja, avain: o.ottelu.avain, alkaa: o.ottelu.alkaa, ottelu: o.ottelu.koti + " - " + o.ottelu.vieras,
        pelaaja_id: o.pelaaja.id, pelaaja: o.pelaaja.nimi, joukkue: o.pelaaja.joukkue, tyyppi: o.avain.split("_")[0], raja: Number(o.avain.split("_")[1]),
        kerroin: o.kerroin, tn: pyorista4(o.tn), malli_tn: pyorista4(o.malli), vahvistettu: Boolean(o.ottelu.kokoonpano) })) };
  }

  async function tallennaVeto() {
    const viesti = teksti => { tila.viesti = teksti; el("yhd-lappu-viesti").textContent = teksti; };
    const osat = tila.lappu.osat.map(etsiOsa);
    if (osat.length < 2 || osat.includes(null)) return viesti("Lapussa pitää olla vähintään kaksi vetoa otteluista, jotka eivät ole alkaneet.");
    if (osat.some(o => !o.kerroin)) return viesti("Kirjoita kerroin jokaiselle vedolle.");
    const y = laskeLappu(osat, lueLuku(tila.lappu.kerroin));
    if (!y) return viesti("Ota yhdestä pelistä vain yksi pelaaja.");
    const panos = Number(String(tila.lappu.panos).replace(",", "."));
    if (!(panos > 0)) return viesti("Kirjoita panos euroina.");
    if (!tila.tallentaja || !tila.tallentaja.lueToken()) return viesti("Tallennus vaatii GitHub-tokenin. Lisää se Pelaajavedot-välilehden Asetukset-kohdassa.");
    viesti("Tallennetaan…");
    try {
      const veto = rakennaVeto(osat, y, tila.lappu.yhtio, panos, Date.now());
      tila.vedot = await tila.tallentaja.muokkaaVetoja(lista => [...lista, veto], "Uusi yhdistelmäveto");
      viesti("Tallennettu.");
      piirraVedot();
    } catch (virhe) {
      viesti("Tallennus epäonnistui: " + virhe.message);
    }
  }

  // Saldo ratkaistuista: mitätöity ja tarkistettava eivät vaikuta osumiin eikä tuottoon
  function laskeSaldo(vedot, tulokset) {
    const s = { ratkaistu: 0, osui: 0, odotettu: 0, panokset: 0, saldo: 0, avoin: 0 };
    for (const v of vedot) {
      const t = tulokset[v.id];
      if (!t) { s.avoin++; continue; }
      if (!["osui", "ei osunut"].includes(t.tila)) continue;
      s.ratkaistu++;
      s.osui += t.tila === "osui";
      s.odotettu += v.tn;
      s.panokset += v.panos;
      s.saldo += t.voitto;
    }
    return s;
  }

  function piirraVedot() {
    const kohde = el("yhd-vedot");
    const vedot = tila.vedot || [];
    if (!vedot.length) {
      kohde.innerHTML = `<p class="selite">Ei tallennettuja yhdistelmiä. Tallenna lappu yllä, niin tulos ratkeaa itsestään pelien jälkeen.</p>`;
      return;
    }
    const s = laskeSaldo(vedot, tila.tulokset);
    const merkit = { "osui": "✅", "ei osunut": "❌", "mitätöity": "↩️", "tarkista": "❓" };
    kohde.innerHTML = `<p>${s.ratkaistu ? `Osui ${s.osui}/${s.ratkaistu}, arvio ${desimaali(s.odotettu, 1)}. Saldo <b class="${s.saldo >= 0 ? "plus" : "miinus"}">${euroina(s.saldo)}</b>, ROI ${prosenttina(100 * s.saldo / s.panokset)}. ` : ""}Avoinna ${s.avoin}.</p>` +
      vedot.slice().reverse().map(v => {
        const t = tila.tulokset[v.id];
        const osat = v.osat.map((o, i) => `<div class="tiedot">${t && t.osat[i] ? { "osui": "✅", "ei osunut": "❌", "mitätöity": "↩️" }[t.osat[i][0]] || "⏳" : "⏳"} ${suojaa(o.pelaaja)} · ${VETOTYYPIT[o.tyyppi + "_" + o.raja] || ""} · ${suojaa(o.ottelu)}</div>`).join("");
        return `<div class="yhd-veto"><div class="yhd-ylarivi"><span>${t ? merkit[t.tila] || "" : "⏳"}</span><strong>${desimaali(v.kerroin, 2)} · ${desimaali(v.panos, 2)} €</strong><span class="tiedot">${suojaa(v.yhtio)} · arvio ${pros(v.tn)} · ${prosenttina(v.value)}</span>
          <span class="yhd-osuma">${t && t.tila !== "tarkista" ? euroina(t.voitto) : t ? "tarkista yhtiöltä" : ""}</span></div>${osat}
          <button type="button" class="pieni-nappi" data-poista-veto="${suojaa(v.id)}">Poista</button></div>`;
      }).join("");
  }

  async function lataaVedot() {
    const raaka = tila.moottorit.Liiga;
    let vedot = null;
    if (tila.tallentaja.lueToken()) {
      try { vedot = (await tila.tallentaja.haeVedotApista()).lista; } catch { /* luetaan julkaistu tiedosto */ }
    }
    const [julkaistu, tulokset] = await Promise.all([vedot ? null : raaka.haeTiedosto(TIEDOSTO), raaka.haeTiedosto(TULOSTIEDOSTO)]);
    tila.vedot = vedot || (Array.isArray(julkaistu.data) ? julkaistu.data : []);
    tila.tulokset = tulokset.data || {};
    piirraVedot();
  }

  // ---------- Haku ja tapahtumat ----------

  function piirra() {
    piirraYhtiot();
    piirraListat();
    // Kesken olevaa kirjoitusta ei korvata
    if (!document.activeElement || !el("yhd-lappu").contains(document.activeElement)) {
      piirraValikot();
      piirraLappu();
    }
  }

  async function hae() {
    if (tila.haetaan) return;
    tila.haetaan = true;
    tila.haettu = Date.now();
    piirra();
    try {
      if (!tila.koodi) {
        const osoite = document.querySelector('script[src^="pelaajat.js"]').src;
        const vastaus = await fetch(osoite);
        if (!vastaus.ok) throw new Error("HTTP " + vastaus.status);
        tila.koodi = await vastaus.text();
        tila.tallentaja = luoTallentaja(tila.koodi);
      }
      // Uudet moottorit joka haulla: vanhat hinnat näkyvät, kunnes uudet ennusteet on ladattu
      const uudet = Object.fromEntries(SARJANIMET.map(s => [s, luoMoottori(tila.koodi, s)]));
      tila.virheet = {};
      const tausta = uudet.Liiga.haeTiedosto("yhdistelmatiedot.json").then(tiedot => { tila.tiedot = tiedot.data || tila.tiedot; });
      await Promise.all([tausta, ...SARJANIMET.map(sarja => lataaSarja(uudet[sarja], () => { tila.moottorit[sarja] = uudet[sarja]; piirra(); })
        .catch(virhe => { tila.virheet[sarja] = virhe.message; }))]);
      if (!tila.vedot && tila.moottorit.Liiga) await lataaVedot();
    } catch (virhe) {
      for (const sarja of SARJANIMET) tila.virheet[sarja] = virhe.message;
    }
    tila.haetaan = false;
    piirra();
  }

  function lueAsetukset() {
    const lomake = el("yhd-asetukset");
    const a = tila.asetukset;
    a.yhtio = lomake.yhtio.value;
    a.sarja = lomake.sarja.value;
    a.minOsuma = Number(lomake.minOsuma.value);
    a.minValue = Number(lomake.minValue.value);
    a.tunnit = Number(lomake.tunnit.value);
    a.pudotus = Number(lomake.pudotus.value);
    a.vahvistetut = lomake.vahvistetut.checked;
    kirjoitaMuisti(ASETUS_AVAIN, JSON.stringify(a));
  }

  function kytke() {
    const muisti = avain => { try { return JSON.parse(lueMuisti(avain) || "{}") || {}; } catch { return {}; } };
    Object.assign(tila.asetukset, muisti(ASETUS_AVAIN));
    Object.assign(tila.lappu, muisti(LAPPU_AVAIN));
    const lomake = el("yhd-asetukset");
    for (const [nimi, arvo] of Object.entries(tila.asetukset)) {
      if (lomake[nimi]) lomake[nimi][nimi === "vahvistetut" ? "checked" : "value"] = arvo;
    }
    lomake.addEventListener("change", () => { lueAsetukset(); piirraListat(); });
    lomake.addEventListener("submit", tapahtuma => {
      tapahtuma.preventDefault();
      const odota = tila.haettu + PAIVITA_MIN * 60000 - Date.now();
      if (odota > 0 && !Object.keys(tila.virheet).length) {
        el("yhd-tila").textContent = `Kertoimet haettiin juuri. Uusi haku onnistuu ${Math.ceil(odota / 60000)} minuutin päästä.`;
        return;
      }
      el("yhd-tila").textContent = "";
      hae();
    });
    el("yhd-listat").addEventListener("click", tapahtuma => {
      const { kaikki, lappuun } = tapahtuma.target.dataset;
      if (kaikki) {
        tila.kaikki.has(kaikki) ? tila.kaikki.delete(kaikki) : tila.kaikki.add(kaikki);
        piirraListat();
      } else if (lappuun) {
        const [lista, i] = lappuun.split("|");
        const kohde = tila.lista[lista][Number(i)];
        const y = lista === "vertailu" ? kohde.tupla : kohde;
        lisaaLappuun(y.osat, y.yhtio);
      }
    });
    const lappu = el("yhd-lappu");
    lappu.addEventListener("input", tapahtuma => {
      const { id, dataset, value: arvo } = tapahtuma.target;
      if (dataset.osakerroin) tila.lappu.osat[Number(dataset.osakerroin)].kerroin = arvo;
      else if (id === "yhd-lappu-kerroin") tila.lappu.kerroin = arvo;
      else if (id === "yhd-lappu-panos") tila.lappu.panos = arvo;
      else if (id === "yhd-lappu-yhtio") tila.lappu.yhtio = arvo;
      else if (id === "yhd-ottelu") return piirraValikot();
      else return;
      tallennaLappu();
      el("yhd-lappu-tulos").innerHTML = lappuTulos();
    });
    lappu.addEventListener("click", tapahtuma => {
      const { id, dataset } = tapahtuma.target;
      if (dataset.poista) tila.lappu.osat.splice(Number(dataset.poista), 1);
      else if (id === "yhd-tyhjenna") tila.lappu.osat = [];
      else if (id === "yhd-lisaa") {
        const [sarja, ottelu] = el("yhd-ottelu").value.split("|");
        if (!ottelu || !el("yhd-pelaaja").value) return;
        if (tila.lappu.osat.some(r => r.sarja === sarja && r.ottelu === ottelu)) {
          el("yhd-lappu-viesti").textContent = "Tästä pelistä on jo pelaaja lapulla. Valitse toinen peli.";
          return;
        }
        const uusi = { sarja, ottelu, pelaaja: el("yhd-pelaaja").value, avain: el("yhd-tyyppi").value, kerroin: "" };
        const hinta = tila.lista && tila.lista.osat.find(o => o.yhtio === tila.lappu.yhtio && osanTunnus(o) === [sarja, ottelu, uusi.pelaaja, uusi.avain].join("|"));
        if (hinta) uusi.kerroin = desimaali(hinta.kerroin, 2);
        tila.lappu.osat.push(uusi);
      } else if (id === "yhd-tallenna") { tallennaVeto(); return; }
      else return;
      tila.lappu.kerroin = "";
      tila.viesti = "";
      tallennaLappu();
      piirraLappu();
    });
    el("yhd-vedot").addEventListener("click", async tapahtuma => {
      const id = tapahtuma.target.dataset.poistaVeto;
      if (!id || !confirm("Poistetaanko yhdistelmä?")) return;
      try {
        tila.vedot = await tila.tallentaja.muokkaaVetoja(lista => lista.filter(v => v.id !== id), "Yhdistelmäveto poistettu");
        piirraVedot();
      } catch (virhe) {
        alert("Poisto epäonnistui: " + virhe.message);
      }
    });
  }

  if (typeof document !== "undefined") {
    let kytketty = false;
    const avaa = () => {
      if (location.hash !== "#yhdistelmat") return;
      if (!kytketty) { kytketty = true; kytke(); }
      // Alkaneet ottelut poistuvat, ja yli puoli tuntia vanhat kertoimet haetaan uudelleen
      if (Date.now() - tila.haettu > 30 * 60000) hae();
      else piirra();
    };
    window.addEventListener("hashchange", avaa);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) avaa(); });
    avaa();
  }

  return { yhteisTn, sopivat, tasanReilu, kasvu, kelpaa, vertaaYksin, luokka, rakenna, vaihtele, tuplausvertailu, valitseYhtiot, muutHinnat, ehdotukset,
           ottelunVahdit, luoMoottori, luoTallentaja, teeOsa, laske, laskeLappu, rakennaVeto, laskeSaldo, OLETUKSET };
})();
