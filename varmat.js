// Varmat voitot -välilehti: etsii ottelut, joissa vain toinen osapuoli voi voittaa ja joissa kahden yhtiön kertoimet
// ovat niin erilaiset, että molempia puolia pelaamalla jää voitolle. Ehto on 1/kerroin A + 1/kerroin B < 1.
// Kaikki haetaan selaimessa: ei Odds API -hakuja eikä tallennusta GitHubiin.
// Käyttää pelaajat.js:n apufunktioita (vertailunimi, suojaa, lueMuisti, kirjoitaMuisti, VEIKKAUS_OSOITE).

const VARMAT = (() => {
  const MIN = 60000;
  const H = 60 * MIN;

  // Kambin syöte yhtiöittäin. Paf ja Unibet ovat lähes aina samat, LeoVegas on usein hieman matalampi (mitattu 24.12.2026).
  const KAMBI = "https://eu-offering-api.kambicdn.com/offering/v2018/";
  const KAMBI_YHTIOT = { paf: "Paf", ub: "Unibet", leo: "LeoVegas" };
  const KAMBI_ERA = 20;               // ottelua yhdessä lisähaussa
  const HAUN_AIKARAJA = 12000;
  const YRITYKSIA = 2;
  const RINNAKKAIN = 3;               // hakuja kerrallaan yhteen palveluun
  const LIITETTAVAT = ["EpicBet", "Coolbet"];
  const OMA = "Itse syötetty";
  const LIITOS_IKA = 30 * MIN;        // liitetty tai itse syötetty kerroin kelpaa näin kauan
  const VANHA_IKA = 10 * MIN;         // haetuista kertoimista varoitetaan tämän jälkeen
  const AUTO_VALI = 5 * MIN;
  const EPAILY_RAJA = 0.10;           // suurempi voitto on lähes aina virhe tai vanha hinta
  const SAMA_ALKU = 10 * MIN;
  const LAHIMMAT = 10;
  const HAKUTULOKSIA = 20;
  const HAVAINTOJA = 200;

  // Lajit, joiden ottelu ratkeaa aina. kambi = polun osat, veikkaus = drilldownTagIds (null = ei tarjolla).
  // yksilo = nimet ovat henkilöitä. aikaero = kuinka paljon yhtiöiden ilmoittamat alkuajat saavat erota:
  // pöytätenniksessä samat pelaajat voivat kohdata uudelleen samana päivänä, tenniksessä ja dartsissa ei.
  // tasapeli(sarja) = true, jos tasapeli on harvinainen mutta mahdollinen. tunnus = lajin tunnistus sivun osoitteesta.
  const LAJIT = [
    { avain: "tennis", nimi: "Tennis", kambi: ["tennis"], veikkaus: 12, yksilo: true, aikaero: 20 * H, tunnus: /(^|-)tennis/ },
    { avain: "poytatennis", nimi: "Pöytätennis", kambi: ["table_tennis"], veikkaus: 39, yksilo: true, aikaero: 20 * MIN,
      tunnus: /table-?tennis|poytatennis/ },
    { avain: "sulkapallo", nimi: "Sulkapallo", kambi: ["badminton"], veikkaus: 15, yksilo: true, aikaero: 12 * H, tunnus: /badminton|sulkapallo/ },
    { avain: "squash", nimi: "Squash", kambi: ["squash"], veikkaus: null, yksilo: true, aikaero: 12 * H, tunnus: /squash/ },
    { avain: "padel", nimi: "Padel", kambi: ["padel"], veikkaus: null, yksilo: true, aikaero: 12 * H, tunnus: /padel/ },
    { avain: "snooker", nimi: "Snooker", kambi: ["snooker"], veikkaus: 37, yksilo: true, aikaero: 20 * H, tunnus: /snooker/ },
    { avain: "darts", nimi: "Darts", kambi: ["darts"], veikkaus: 23, yksilo: true, aikaero: 20 * H, tunnus: /darts/ },
    { avain: "lentopallo", nimi: "Lentopallo", kambi: ["volleyball"], veikkaus: 42, aikaero: 3 * H, tunnus: /(^|-)(volleyball|lentopallo)/ },
    { avain: "rantalentopallo", nimi: "Rantalentopallo", kambi: ["beach_volleyball"], veikkaus: 18, yksilo: true, aikaero: 2 * H,
      tunnus: /beach-?volley|rantalentopallo/ },
    { avain: "koripallo", nimi: "Koripallo (sis. jatkoaika)", kambi: ["basketball"], veikkaus: 5, aikaero: 3 * H, tunnus: /basketball|koripallo/ },
    { avain: "jaakiekko", nimi: "Jääkiekko (sis. jatkoaika ja voittolaukaukset)", kambi: ["ice_hockey"], veikkaus: 8, aikaero: 3 * H,
      lisahaku: true, tunnus: /ice-?hockey|jaakiekko/ },
    { avain: "amjalkapallo", nimi: "Amerikkalainen jalkapallo (sis. jatkoaika)", kambi: ["american_football"], veikkaus: 3, aikaero: 3 * H,
      tasapeli: sarja => !/ncaa|college/i.test(sarja), tunnus: /american-?football|amerikkalainen/ },
    { avain: "baseball", nimi: "Baseball (sis. lisävuoroparit)", kambi: ["baseball"], veikkaus: 4, aikaero: H,
      tasapeli: sarja => /npb|kbo|japan|korea/i.test(sarja), tunnus: /baseball/ },
    { avain: "softball", nimi: "Softball", kambi: ["softball"], veikkaus: 64, aikaero: H, tunnus: /softball/ },
    { avain: "pesapallo", nimi: "Pesäpallo", kambi: ["pesapallo"], veikkaus: 34, aikaero: 3 * H, tunnus: /pesapallo/ },
    { avain: "curling", nimi: "Curling", kambi: ["curling"], veikkaus: 21, aikaero: 3 * H, tunnus: /curling/ },
    { avain: "lacrosse", nimi: "Lacrosse (sis. jatkoaika)", kambi: ["lacrosse"], veikkaus: 57, aikaero: 3 * H, tunnus: /lacrosse/ },
    { avain: "esports", nimi: "E-urheilu", kambi: ["esports", "esports_basketball"], veikkaus: 24, aikaero: H, tunnus: /(^|-)e-?(sports?|urheilu)/ },
    { avain: "mma", nimi: "Vapaaottelu", kambi: ["ufc_mma"], veikkaus: 76, yksilo: true, aikaero: 20 * H, tasapeli: () => true,
      tunnus: /(^|-)(mma|ufc|vapaaottelu)/ },
    { avain: "nyrkkeily", nimi: "Nyrkkeily", kambi: ["boxing"], veikkaus: 6, yksilo: true, aikaero: 20 * H, tasapeli: () => true,
      tunnus: /boxing|nyrkkeily/ },
  ];
  const lajiAvaimella = avain => LAJIT.find(l => l.avain === avain) || null;
  // Kirjanmerkin sivun osoite -> laji. Tarkemmat nimet ensin: "table-tennis" ei ole tennistä eikä e-urheilun tennis tennistä.
  const TUNNISTUS = [...LAJIT].sort((a, b) => ["poytatennis", "rantalentopallo", "esports"].indexOf(b.avain) -
    ["poytatennis", "rantalentopallo", "esports"].indexOf(a.avain));

  // ---------- Kertoimien tulkinta ----------
  // Rivi = { yhtio, laji, sarja, nimet: [A, B], alkaa (ms), kertoimet: [A, B], haettu (ms) }.
  // Kerroin yhdistetään aina nimeen: yhtiöt eivät listaa vaihtoehtoja kotijoukkue ensin (24.12.2026 Kambi ja Veikkaus),
  // ja väärin päin luettu pari näyttäisi suurelta varmalta voitolta.

  // Koko ottelun voittaja, jossa jatkoaika on mukana. Muut nimet (erä, varsinainen peliaika, tasapeli palauttaa) eivät kelpaa.
  const KAMBI_VOITTAJA = /^(match odds|match winner|bout odds|(moneyline - )?including (overtime|extra innings)( and penalty shootout)?)$/i;
  const VEIKKAUS_VOITTAJA = new Set(["MATCH_WINNER", "MONEY_LINE", "MATCH_RESULT", "MATCH_RESULT_2_WAY", "FIGHT_WINNER", "FIGHT_WINNER_2_WAY"]);

  const samat = (a, b) => vertailunimi(a) !== "" && vertailunimi(a) === vertailunimi(b);

  function kambiVoittaja(tapahtuma, vedot) {
    for (const veto of vedot || []) {
      const o = veto.outcomes || [];
      if (!veto.betOfferType || veto.betOfferType.id !== 2 || o.length !== 2 || veto.suspended ||
          !KAMBI_VOITTAJA.test((veto.criterion && veto.criterion.englishLabel) || "")) continue;
      const kertoimet = [["OT_ONE", tapahtuma.homeName], ["OT_TWO", tapahtuma.awayName]].map(([tyyppi, nimi]) => {
        const v = o.find(x => x.type === tyyppi && (samat(x.participant, nimi) || samat(x.label, nimi)));
        return v && v.status === "OPEN" && v.odds > 1000 ? v.odds / 1000 : null;
      });
      if (kertoimet.every(Boolean)) return kertoimet;
    }
    return null;
  }

  const kambiSarja = e => (e.path || []).slice(1).map(p => p.englishName || p.name).join(", ");

  // lisavedot = { tapahtuman id: betOffers }, kun voittajaveto ei ole ottelulistassa (jääkiekko)
  function kambiRivit(data, laji, yhtio, nyt, lisavedot) {
    const rivit = [];
    for (const { event: e, betOffers } of (data && data.events) || []) {
      const alkaa = Date.parse(e.start);
      if (e.state !== "NOT_STARTED" || !(alkaa > nyt) || !e.homeName || !e.awayName) continue;
      const kertoimet = kambiVoittaja(e, lisavedot ? lisavedot[e.id] : betOffers);
      if (!kertoimet) continue;
      rivit.push({ yhtio, laji: laji.avain, sarja: kambiSarja(e), nimet: [e.homeName, e.awayName], alkaa, kertoimet, haettu: nyt });
    }
    return rivit;
  }

  function veikkausRivit(data, laji, nyt) {
    const rivit = [];
    for (const e of (data && data.data && data.data.events) || []) {
      const alkaa = Date.parse(e.startTime);
      if (e.started || e.resulted || !e.active || !e.displayed || !(alkaa > nyt)) continue;
      const m = (e.markets || []).find(x => VEIKKAUS_VOITTAJA.has(x.groupCode) && x.outcomeCount === 2 &&
        (x.outcomes || []).length === 2 && x.active && x.displayed && x.status === "ACTIVE");
      if (!m) continue;
      const puolet = ["HOME", "AWAY"].map((puoli, i) => {
        const v = m.outcomes.find(o => o.subType === "HA"[i]);
        const joukkue = (e.teams || []).find(t => t.side === puoli);
        // Puoli on ilmoitettu kahdesti (subType ja joukkue): jos ne ovat ristiriidassa, kohdetta ei käytetä
        if (!v || (joukkue && !samat(joukkue.name, v.name))) return null;
        const kerroin = v.active && v.displayed && v.status === "ACTIVE" && v.prices && v.prices[0] && Number(v.prices[0].decimal);
        return kerroin > 1 ? { nimi: v.name, kerroin } : null;
      });
      if (!puolet.every(Boolean)) continue;
      const sarja = [e.class && e.class.name, e.type && e.type.name].filter(Boolean).join(", ");
      rivit.push({ yhtio: "Veikkaus", laji: laji.avain, sarja, nimet: puolet.map(p => p.nimi), alkaa,
                   kertoimet: puolet.map(p => p.kerroin), haettu: nyt });
    }
    return rivit;
  }

  // ---------- Saman ottelun tunnistus ----------
  const TARKENTEET = { w: "w", women: "w", ladies: "w", naiset: "w", b: "b", ii: "b", reserves: "b",
    academy: "nuoret", youth: "nuoret", juniors: "nuoret" };
  const TAYTESANAT = new Set(["fc", "bc", "hc", "bk", "kk", "ok", "vc", "sc", "ac", "ec", "ev", "ehc", "if", "ik", "club", "basket", "basketball",
    "team", "esports", "esport", "gaming", "the", "of"]);
  const LYHENTEET = { ny: ["new", "york"], la: ["los", "angeles"], prague: ["praha"] };

  // Nimi osiin. Tarkenteet (naiset, U20, kakkosjoukkue) ja sulkeissa oleva teksti (e-urheilun pelaaja) on oltava samat.
  function nimenOsat(nimi, yksilo) {
    const tarkenteet = new Set();
    let sulku = "";
    let teksti = String(nimi || "").replace(/\(([^)]*)\)/g, (_, sisus) => {
      const s = vertailunimi(sisus).replace(/^u (\d\d)$/, "u$1");
      if (TARKENTEET[s]) tarkenteet.add(TARKENTEET[s]);
      else if (/^u\d\d$/.test(s)) tarkenteet.add(s);
      else if (!/^\d{0,2}$/.test(s)) sulku += s + " ";        // pelkkä 1–2-numeroinen luku on sijoitus
      return " ";
    });
    teksti = vertailunimi(teksti);
    if (yksilo) return { sanat: teksti.split(" ").filter(Boolean), tarkenteet: [...tarkenteet].sort().join(), sulku };
    let sanat = teksti.replace(/\bu (\d\d)\b/g, "u$1").split(" ").filter(Boolean).filter((s, i, kaikki) => {
      const tarkenne = /^u\d\d$/.test(s) ? s : s.length > 2 || (i > 0 && i === kaikki.length - 1) ? TARKENTEET[s] : null;
      if (tarkenne) tarkenteet.add(tarkenne);
      return !tarkenne;
    }).flatMap(s => LYHENTEET[s] || [s]);
    const ytimet = sanat.filter(s => !TAYTESANAT.has(s));
    if (ytimet.length) sanat = ytimet;
    return { sanat, tarkenteet: [...tarkenteet].sort().join(), sulku };
  }

  // Henkilö: "C. Alcaraz" = "Alcaraz Carlos", "Cam Crabtree" = "Cameron Crabtree". Vähintään yhden sanan on täsmättävä kokonaan.
  function samaHenkilo(x, y) {
    const [lyhyt, pitka] = x.length <= y.length ? [x, [...y]] : [y, [...x]];
    if (!lyhyt.length || (lyhyt.length === 1 && pitka.length > 1)) return false;
    const jaljella = [];
    let taysia = 0;
    for (const s of lyhyt) {
      const i = pitka.indexOf(s);
      if (i < 0) { jaljella.push(s); continue; }
      pitka.splice(i, 1);
      if (s.length > 1) taysia += 1;
    }
    if (!taysia) return false;
    return jaljella.every(s => {
      const i = pitka.findIndex(t => (Math.min(s.length, t.length) === 1 || Math.min(s.length, t.length) >= 3) &&
        (s.startsWith(t) || t.startsWith(s)));
      if (i >= 0) pitka.splice(i, 1);
      return i >= 0;
    });
  }

  // Joukkue: samat sanat, tai lyhyemmän nimen kaikki sanat ovat pidemmässä ("Tulane" = "Tulane Green Wave"). Sana voi olla
  // alkukirjain ("K-Espoo" = "Kiekko-Espoo") tai taivutettu ("Linköping" = "Linköpings"), jos jokin muu sana täsmää kokonaan
  // tai sana on pitkä.
  function samaJoukkueNimi(x, y) {
    const [lyhyt, pitka] = x.length <= y.length ? [x, y] : [y, x];
    const samaSana = (s, t) => s === t || ((Math.min(s.length, t.length) === 1 || Math.min(s.length, t.length) >= 5) &&
      (s.startsWith(t) || t.startsWith(s)));
    return lyhyt.some(s => s.length >= 3 || pitka.length === lyhyt.length) && lyhyt.every(s => pitka.some(t => samaSana(s, t))) &&
      lyhyt.some(s => pitka.some(t => s === t || (samaSana(s, t) && Math.min(s.length, t.length) >= 5)));
  }

  // Joukkue ei voi pelata kahta ottelua yhtä aikaa: kun toisen joukkueen nimi on täysin sama ja ottelut alkavat samaan
  // aikaan, toiselle riittää yksi yhteinen pitkä sana ("Tochigi Brex" = "Utsunomiya Brex")
  function samaanAikaan(nimetA, nimetB) {
    const [a, b] = [nimetA, nimetB].map(nimet => nimet.map(n => nimenOsat(n, false)));
    const laatu = x => x.tarkenteet + "|" + x.sulku;
    const taysin = (x, y) => laatu(x) === laatu(y) && x.sanat.join(" ") === y.sanat.join(" ") && x.sanat.join("").length >= 5;
    const osin = (x, y) => laatu(x) === laatu(y) && x.sanat.some(s => s.length >= 4 && y.sanat.includes(s));
    const sopii = (i, j) => (taysin(a[0], b[i]) && osin(a[1], b[j])) || (osin(a[0], b[i]) && taysin(a[1], b[j]));
    return [sopii(0, 1), sopii(1, 0)];
  }

  function samaNimi(a, b, yksilo) {
    const parit = [a, b].map(n => String(n || "").split("/").map(s => s.trim()).filter(Boolean));
    if (yksilo && (parit[0].length === 2 || parit[1].length === 2)) {
      if (parit[0].length !== 2 || parit[1].length !== 2) return false;
      const [[a1, a2], [b1, b2]] = parit;
      return (samaNimi(a1, b1, true) && samaNimi(a2, b2, true)) || (samaNimi(a1, b2, true) && samaNimi(a2, b1, true));
    }
    const [x, y] = [a, b].map(n => nimenOsat(n, yksilo));
    if (x.tarkenteet !== y.tarkenteet || x.sulku !== y.sulku) return false;
    return yksilo ? samaHenkilo(x.sanat, y.sanat) : samaJoukkueNimi(x.sanat, y.sanat);
  }

  // 1 = samat puolet, -1 = puolet toisin päin, 0 = eri ottelu tai epäselvä
  function suunta(nimetA, nimetB, yksilo, ero) {
    let suora = samaNimi(nimetA[0], nimetB[0], yksilo) && samaNimi(nimetA[1], nimetB[1], yksilo);
    let risti = samaNimi(nimetA[0], nimetB[1], yksilo) && samaNimi(nimetA[1], nimetB[0], yksilo);
    if (!suora && !risti && !yksilo && ero <= SAMA_ALKU) [suora, risti] = samaanAikaan(nimetA, nimetB);
    return suora === risti ? 0 : suora ? 1 : -1;
  }

  // Rivit otteluiksi: { laji, sarja, nimet, alkaa, hinnat: { yhtiö: { kertoimet: [A, B], haettu } }, ajat }
  function ryhmittele(rivit) {
    const kohteet = [];
    for (const r of rivit) {
      // Kirjanmerkki ei aina tunnista lajia (laji = null): silloin rivi liitetään vain muualta löytyneeseen otteluun
      const ehdokkaat = kohteet.map(k => {
        const laji = lajiAvaimella(k.laji);
        const ero = Math.abs(k.alkaa - r.alkaa);
        if ((r.laji && r.laji !== k.laji) || r.yhtio in k.hinnat || ero > laji.aikaero) return null;
        const s = suunta(k.nimet, r.nimet, laji.yksilo, ero);
        return s ? { k, ero, s } : null;
      }).filter(Boolean).sort((a, b) => a.ero - b.ero);
      if (ehdokkaat.length > 1 && ehdokkaat[0].ero === ehdokkaat[1].ero) continue;       // ei tiedetä, kumpi ottelu
      const osuma = ehdokkaat[0];
      const hinta = s => ({ kertoimet: s === 1 ? r.kertoimet : [r.kertoimet[1], r.kertoimet[0]], haettu: r.haettu });
      if (osuma) {
        osuma.k.hinnat[r.yhtio] = hinta(osuma.s);
        osuma.k.ajat.push(r.alkaa);
      } else if (r.laji) {
        kohteet.push({ laji: r.laji, sarja: r.sarja || "", nimet: r.nimet, alkaa: r.alkaa, ajat: [r.alkaa], hinnat: { [r.yhtio]: hinta(1) } });
      }
    }
    return kohteet;
  }

  const kohdeAvain = k => [k.laji, ...k.nimet.map(vertailunimi), new Date(k.alkaa).toISOString().slice(0, 10)].join("|");

  // ---------- Laskenta ----------
  // Paras kerroin kummallekin puolelle. tuotto = varma voitto panoksesta, kun panokset jaetaan kertoimien suhteessa.
  // tasatuotto = huonompi tulos, kun kummallekin puolelle laitetaan sama summa (voitollinen vain, jos molemmat ovat yli 2).
  function analysoi(kohde) {
    const parhaat = [0, 1].map(i => Object.entries(kohde.hinnat)
      .map(([yhtio, h]) => ({ yhtio, kerroin: h.kertoimet[i], haettu: h.haettu }))
      .filter(h => h.kerroin > 1).sort((a, b) => b.kerroin - a.kerroin)[0] || null);
    if (!parhaat[0] || !parhaat[1]) return { parhaat, tuotto: null, tasatuotto: null };
    const [a, b] = parhaat.map(p => p.kerroin);
    return { parhaat, tuotto: 1 / (1 / a + 1 / b) - 1, tasatuotto: Math.min(a, b) / 2 - 1 };
  }

  // Pienin kerroin, jolla vastapuolen pelaaminen toisessa yhtiössä tuo varman voiton (kahdella desimaalilla, voitto > 0)
  function vaadittuKerroin(kerroin) {
    return kerroin > 1 ? Math.floor(kerroin / (kerroin - 1) * 100 + 1e-9) / 100 + 0.01 : null;
  }

  // Panokset pyöristettyinä yksikköön (senttejä: 1, 100, 500). Valitaan pyöristys, jonka huonompi tulos on paras.
  // voitot = [jos A voittaa, jos B voittaa]. Jos pyöristys söisi voiton, käytetään senttejä (tarkka = true).
  function panokset(kertoimet, yhteensa, yksikko, samatPanokset) {
    const [a, b] = kertoimet;
    const tulos = (x, y) => ({ panokset: [x / 100, y / 100], yhteensa: (x + y) / 100,
      voitot: [Math.floor(x * a + 1e-6) - x - y, Math.floor(y * b + 1e-6) - x - y].map(s => s / 100) });
    const sentit = Math.round(yhteensa * 100);
    if (samatPanokset) return tulos(Math.round(sentit / 2), Math.round(sentit / 2));
    const s = 1 / a + 1 / b;
    const paras = u => {
      const vaihtoehdot = [];
      for (const fx of [Math.floor, Math.ceil]) for (const fy of [Math.floor, Math.ceil]) {
        const x = fx(sentit / (a * s) / u) * u, y = fy(sentit / (b * s) / u) * u;
        if (x > 0 && y > 0) vaihtoehdot.push(tulos(x, y));
      }
      return vaihtoehdot.sort((p, q) => Math.min(...q.voitot) - Math.min(...p.voitot))[0] || null;
    };
    const pyoristetty = paras(yksikko);
    if (yksikko > 1 && s < 1 && (!pyoristetty || Math.min(...pyoristetty.voitot) <= 0)) return Object.assign(paras(1) || tulos(0, 0), { tarkka: true });
    return pyoristetty;
  }

  // Lista näytettäväksi: varmat voitot, epäilyttävän suuret ja lähimmät
  function lajittele(kohteet, asetukset, nyt) {
    const tulos = { varmat: [], epailyttavat: [], lahimmat: [] };
    for (const kohde of kohteet) {
      const laji = lajiAvaimella(kohde.laji);
      if (!(Math.min(...kohde.ajat) > nyt) || (asetukset.tunnit && kohde.alkaa > nyt + asetukset.tunnit * H)) continue;
      const harvinainen = Boolean(laji.tasapeli && laji.tasapeli(kohde.sarja));
      if (harvinainen && !asetukset.harvinaiset) continue;
      if (Object.keys(kohde.hinnat).length < 2) continue;
      const a = analysoi(kohde);
      const tuotto = asetukset.samatPanokset ? a.tasatuotto : a.tuotto;
      if (tuotto === null) continue;
      const rivi = { kohde, laji, harvinainen, tuotto, parhaat: a.parhaat };
      if (tuotto > EPAILY_RAJA) tulos.epailyttavat.push(rivi);
      else if (tuotto > 1e-9) tulos.varmat.push(rivi);
      else tulos.lahimmat.push(rivi);
    }
    for (const lista of Object.values(tulos)) lista.sort((x, y) => y.tuotto - x.tuotto);
    return tulos;
  }

  // Varmat voitot euroina: riittavat tuottavat vähintään asetetun voiton, pienet eivät. varma = voitto huonommassa
  // tapauksessa pyöristetyillä panoksilla, tarvittava = pienin nykyistä suurempi kokonaispanos, jolla raja täyttyy.
  function jaaVoitonMukaan(varmat, asetukset) {
    const raja = asetukset.minVoitto || 0;
    const jako = { riittavat: [], pienet: [] };
    for (const r of varmat) {
      const jaa = summa => panokset(r.parhaat.map(x => x.kerroin), summa, asetukset.yksikko, asetukset.samatPanokset);
      const p = jaa(asetukset.panos);
      const varma = Math.min(...p.voitot);
      const rivi = Object.assign({}, r, { jako: p, varma, tarvittava: null });
      if (varma < raja) {
        // Pyöristys voi viedä osan voitosta, joten summa kokeillaan eikä vain lasketa
        const alku = Math.max(Math.ceil(raja / r.tuotto - 1e-6), Math.ceil(asetukset.panos));
        for (let summa = alku; summa < alku + 1000 && !rivi.tarvittava; summa++) if (Math.min(...jaa(summa).voitot) >= raja) rivi.tarvittava = summa;
      }
      jako[varma >= raja ? "riittavat" : "pienet"].push(rivi);
    }
    return jako;
  }

  // Kirjanmerkin teksti -> { yhtio, haettu, rivit, ohitetut, nayte }. Heittää virheen, jos teksti ei kelpaa.
  function lueLiitos(teksti, nyt) {
    let data;
    try { data = JSON.parse(teksti); } catch (virhe) { throw new Error("Teksti ei ole kirjanmerkin tulosta."); }
    if (!data || data.tyyppi !== "varmat" || !LIITETTAVAT.includes(data.yhtio) || !Array.isArray(data.kohteet)) {
      throw new Error("Teksti ei ole Varmat-kirjanmerkin tulosta. Pelaajavetojen kirjanmerkki on eri.");
    }
    const haettu = Date.parse(data.haettu);
    if (!(haettu <= nyt + MIN && nyt - haettu <= LIITOS_IKA)) {
      throw new Error("Kertoimet ovat yli " + LIITOS_IKA / MIN + " minuuttia vanhoja. Hae uudet kirjanmerkillä.");
    }
    const sivu = vertailunimi(String(data.sivu || "")).replace(/ /g, "-");
    const laji = TUNNISTUS.find(l => l.tunnus.test(sivu)) || null;
    const rivit = data.kohteet.filter(k => k && k.koti && k.vieras && Number(k.k1) > 1 && Number(k.k2) > 1 && Date.parse(k.alkaa) > nyt)
      .map(k => ({ yhtio: data.yhtio, laji: laji && laji.avain, sarja: String(k.sarja || ""), nimet: [String(k.koti), String(k.vieras)],
                   alkaa: Date.parse(k.alkaa), kertoimet: [Number(k.k1), Number(k.k2)], haettu }));
    return { yhtio: data.yhtio, rivit, ohitetut: (data.ohitetut || []).map(String).slice(0, 20), nayte: Boolean(data.nayte) };
  }

  // ---------- Haku ----------
  const ASETUKSET_AVAIN = "varmat_asetukset_v1";
  const HAVAINNOT_AVAIN = "varmat_havainnot_v1";
  const OLETUKSET = { panos: 100, minVoitto: 5, yksikko: 100, tunnit: 168, kambi: "paf", samatPanokset: false, harvinaiset: false, auto: false };
  const tila = { asetukset: Object.assign({}, OLETUKSET), rivit: [], liitetyt: [], omat: {}, kohteet: [], virheet: [], maarat: {},
                 haettu: null, piirretty: 0, haetaan: false, haku: "" };

  async function haeTiedot(osoite) {
    // Aikaraja: yksi jumittunut haku ei saa pysäyttää sivua. Ruuhka, palvelinvika ja katkos yritetään kerran uudelleen.
    for (let yritys = 1; ; yritys++) {
      let syy;
      try {
        const vastaus = await fetch(osoite, { cache: "no-store", signal: AbortSignal.timeout(HAUN_AIKARAJA) });
        if (vastaus.ok) return await vastaus.json();
        syy = "HTTP " + vastaus.status;
        if (vastaus.status !== 429 && vastaus.status < 500) yritys = YRITYKSIA;
      } catch (virhe) {
        syy = virhe.name === "TimeoutError" ? "ei vastausta" : "yhteysvirhe";
      }
      if (yritys >= YRITYKSIA) throw new Error(syy);
      await new Promise(valmis => setTimeout(valmis, 2000));
    }
  }

  // Ajaa tehtävät enintään n kerrallaan. Yhden virhe ei pysäytä muita.
  async function jonossa(tehtavat, n) {
    const jono = [...tehtavat];
    await Promise.all(Array.from({ length: n }, async () => {
      while (jono.length) await jono.shift()();
    }));
  }

  async function haeKaikki(asetukset, nyt, hae) {
    const rivit = [], virheet = [];
    const kambi = KAMBI + asetukset.kambi + "/";
    const loppu = "lang=en_GB&market=FI";
    const yhtio = KAMBI_YHTIOT[asetukset.kambi];
    const suojattu = (nimi, tehtava) => async () => {
      try { await tehtava(); } catch (virhe) { virheet.push(nimi + ": " + virhe.message); }
    };

    const kambiTehtavat = async () => {
      // Lajilista ensin: haetaan vain lajit, joissa on vetoja
      const ryhmat = await hae(kambi + "group.json?" + loppu);
      const tarjolla = new Set(((ryhmat.group && ryhmat.group.groups) || []).map(g => g.termKey));
      await jonossa(LAJIT.flatMap(laji => laji.kambi.filter(polku => tarjolla.has(polku)).map(polku => suojattu(yhtio + " " + laji.nimi, async () => {
        const data = await hae(kambi + "listView/" + polku + "/all/all/all/matches.json?" + loppu);
        let lisavedot = null;
        if (laji.lisahaku) {
          lisavedot = {};
          const idt = (data.events || []).filter(t => t.event.state === "NOT_STARTED" &&
            (!asetukset.tunnit || Date.parse(t.event.start) <= nyt + asetukset.tunnit * H)).map(t => t.event.id);
          for (let i = 0; i < idt.length; i += KAMBI_ERA) {
            const vedot = await hae(kambi + "betoffer/event/" + idt.slice(i, i + KAMBI_ERA).join(",") + ".json?type=2&" + loppu);
            for (const v of vedot.betOffers || []) (lisavedot[v.eventId] = lisavedot[v.eventId] || []).push(v);
          }
        }
        rivit.push(...kambiRivit(data, laji, yhtio, nyt, lisavedot));
      }))), RINNAKKAIN);
    };

    const veikkausTehtavat = () => jonossa(LAJIT.filter(l => l.veikkaus).map(laji => suojattu("Veikkaus " + laji.nimi, async () => {
      // marketSortsIncluded=HH rajaa kaksivaihtoehtoisiin vetoihin: jääkiekon lista on ilman sitä lähes 20 Mt
      const data = await hae(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=" + laji.veikkaus +
        "&eventSortsIncluded=MTCH&orderEventsBy=startTime&excludeExpiredMarkets=true&excludeResultedEvents=true" +
        "&includeChildMarkets=true&marketSortsIncluded=HH&channel=I&lang=en-GB" +
        (asetukset.tunnit ? "&startTimeTo=" + new Date(nyt + asetukset.tunnit * H).toISOString().slice(0, 19) + "Z" : ""));
      rivit.push(...veikkausRivit(data, laji, nyt));
    })), RINNAKKAIN);

    await Promise.all([suojattu(yhtio, kambiTehtavat)(), veikkausTehtavat()]);
    // Kambi ensin, jotta tulos ei riipu siitä, kumpi vastasi nopeammin
    rivit.sort((a, b) => (a.yhtio === "Veikkaus") - (b.yhtio === "Veikkaus") || a.alkaa - b.alkaa);
    return { rivit, virheet };
  }

  // Haetut, liitetyt ja itse syötetyt kertoimet yhteen. Vanhentuneet liitokset jäävät pois.
  function kokoa(nyt) {
    tila.liitetyt = tila.liitetyt.filter(r => nyt - r.haettu <= LIITOS_IKA && r.alkaa > nyt);
    const kohteet = ryhmittele([...tila.rivit, ...tila.liitetyt]);
    for (const k of kohteet) {
      const oma = tila.omat[kohdeAvain(k)];
      if (oma && nyt - oma.haettu <= LIITOS_IKA && oma.kertoimet.some(Boolean)) k.hinnat[OMA] = oma;
    }
    tila.kohteet = kohteet;
  }

  // Selaimen muistiin, jotta näkee, kuinka usein varmoja voittoja tulee vastaan
  function kirjaaHavainnot(varmat, nyt) {
    let havainnot = {};
    try { havainnot = JSON.parse(lueMuisti(HAVAINNOT_AVAIN) || "{}"); } catch (virhe) { /* aloitetaan alusta */ }
    for (const r of varmat) {
      if (r.parhaat.some(p => p.yhtio === OMA)) continue;
      const avain = kohdeAvain(r.kohde);
      const vanha = havainnot[avain] || { ensin: nyt, paras: 0 };
      havainnot[avain] = Object.assign({}, vanha, { viimeksi: nyt }, r.tuotto > vanha.paras ? { paras: r.tuotto, nimi: r.kohde.nimet.join(" – "),
        laji: r.laji.nimi, vedot: r.parhaat.map(p => p.yhtio + " " + luku(p.kerroin)).join(" / ") } : {});
    }
    const uusimmat = Object.entries(havainnot).sort((a, b) => b[1].viimeksi - a[1].viimeksi).slice(0, HAVAINTOJA);
    kirjoitaMuisti(HAVAINNOT_AVAIN, JSON.stringify(Object.fromEntries(uusimmat)));
    return uusimmat.map(x => x[1]);
  }

  // ---------- Näyttö ----------
  const luku = (arvo, desimaalit = 2) => arvo.toFixed(desimaalit).replace(".", ",");
  const eurot = arvo => (arvo > 0 ? "+" : "") + luku(arvo) + " €";
  const prosentit = arvo => (arvo > 0 ? "+" : "") + luku(arvo * 100) + " %";
  const kello = ms => new Date(ms).toLocaleTimeString("fi-FI", { hour: "2-digit", minute: "2-digit" });
  const aikaTeksti = ms => new Date(ms).toLocaleString("fi-FI", { weekday: "short", day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
  const elementti = id => document.getElementById(id);
  const lueLuku = teksti => {
    const arvo = Number(String(teksti).trim().replace(",", "."));
    return Number.isFinite(arvo) && String(teksti).trim() !== "" ? arvo : null;
  };

  function alkuTeksti(kohde) {
    const [eka, vika] = [Math.min(...kohde.ajat), Math.max(...kohde.ajat)];
    return aikaTeksti(eka) + (vika - eka > 30 * MIN ? " (toisella yhtiöllä " + aikaTeksti(vika) + ")" : "");
  }

  function varmaKortti(r, epailyttava) {
    const { panos, yksikko, samatPanokset, minVoitto } = tila.asetukset;
    const p = r.jako || panokset(r.parhaat.map(x => x.kerroin), panos, yksikko, samatPanokset);
    const rivit = r.kohde.nimet.map((nimi, i) => `<tr>
        <td class="nimi">${suojaa(nimi)}</td><td>${suojaa(r.parhaat[i].yhtio)}</td><td><strong>${luku(r.parhaat[i].kerroin)}</strong></td>
        <td><strong>${luku(p.panokset[i])} €</strong></td><td class="${p.voitot[i] >= 0 ? "plus" : "miinus"}">${eurot(p.voitot[i])}</td></tr>`).join("");
    const huomiot = [];
    if (epailyttava) huomiot.push("Näin suuri ero on lähes aina virhe tai vanha hinta. Tarkista, että ottelu ja kertoimet ovat samat molemmissa.");
    if (r.harvinainen) huomiot.push("Tasapeli on harvinainen mutta mahdollinen. Tarkista, että molemmat yhtiöt palauttavat silloin panoksen.");
    if (r.laji.yksilo) huomiot.push("Tarkista luovutussääntö: jos pelaaja luovuttaa ja vain toinen yhtiö palauttaa panoksen, voit hävitä toisen vedon.");
    if (p.tarkka) huomiot.push("Panokset on annettu sentteinä, koska pyöristys veisi voiton.");
    return `<article class="varma-kortti${epailyttava ? " epailyttava" : ""}">
      <div class="varma-ylarivi"><span class="varma-tuotto">${prosentit(r.tuotto)}</span>
        <div><div class="ottelu">${suojaa(r.kohde.nimet.join(" – "))}</div>
          <div class="tiedot">${suojaa(r.laji.nimi)} · ${suojaa(r.kohde.sarja)} · ${alkuTeksti(r.kohde)}</div></div></div>
      <div class="taulukko-vieritys"><table class="varma-taulukko">
        <tr><th>Voittaja</th><th>Yhtiö</th><th>Kerroin</th><th>Panos</th><th>Voitto</th></tr>${rivit}</table></div>
      <p class="varma-summa">Panokset yhteensä ${luku(p.yhteensa)} €, varma voitto vähintään <strong>${luku(Math.min(...p.voitot))} €</strong>.${
        r.tarvittava ? ` Vähintään ${luku(minVoitto)} € voittoon tarvitaan yhteensä ${r.tarvittava} € panokset.` : ""}</p>
      <p class="selite">Kertoimet haettu klo ${kello(Math.min(...r.parhaat.map(x => x.haettu)))}.
        ${huomiot.map(suojaa).join(" ")}</p></article>`;
  }

  function lahinRivi(r) {
    const solut = r.kohde.nimet.map((nimi, i) => `<div>${suojaa(nimi)}: <strong>${luku(r.parhaat[i].kerroin)}</strong> ${suojaa(r.parhaat[i].yhtio)}
      <span class="tiedot">→ ${suojaa(r.kohde.nimet[1 - i])} vähintään ${luku(vaadittuKerroin(r.parhaat[i].kerroin))}</span></div>`).join("");
    return `<li><span class="varma-ero">${prosentit(r.tuotto)}</span><div>${solut}
      <div class="tiedot">${suojaa(r.laji.nimi)} · ${suojaa(r.kohde.sarja)} · ${alkuTeksti(r.kohde)}</div></div></li>`;
  }

  function naytaTulokset() {
    const nyt = Date.now();
    tila.piirretty = nyt;
    kokoa(nyt);
    const lista = lajittele(tila.kohteet, tila.asetukset, nyt);
    const jako = jaaVoitonMukaan(lista.varmat, tila.asetukset);
    const varoitus = tila.haettu && nyt - tila.haettu > VANHA_IKA ? `<p class="varma-varoitus">Kertoimet ovat yli ${VANHA_IKA / MIN} minuuttia vanhoja. Hae uudet ennen vetoa.</p>` : "";
    elementti("varmat-tulokset").innerHTML = !tila.haettu ? "" : `
      <h2 class="osio-otsikko">Varmat voitot nyt: ${jako.riittavat.length}</h2>${varoitus}
      ${jako.riittavat.map(r => varmaKortti(r, false)).join("") || `<div class="peli-kortti"><p class="varma-tyhja">${jako.pienet.length
        ? `Nyt ei löytynyt varmaa voittoa, joka olisi vähintään ${luku(tila.asetukset.minVoitto)} €. Pienemmät ovat alla.`
        : "Nyt ei löytynyt yhtään varmaa voittoa. Se on tavallista: yhtiöt korjaavat hintaerot nopeasti. Alla näet, mitä kerrointa kannattaa etsiä muista yhtiöistä."}</p></div>`}
      ${jako.pienet.length ? `<details class="peli-kortti"><summary>Voitto alle ${luku(tila.asetukset.minVoitto)} €: ${jako.pienet.length}</summary>
        <div class="varma-sisus">${jako.pienet.map(r => varmaKortti(r, false)).join("")}</div></details>` : ""}
      ${lista.epailyttavat.length ? `<details class="peli-kortti"><summary>Epäilyttävän suuret erot: ${lista.epailyttavat.length}</summary>
        <div class="varma-sisus">${lista.epailyttavat.map(r => varmaKortti(r, true)).join("")}</div></details>` : ""}
      <details class="peli-kortti" open><summary>Lähimpänä varmaa voittoa</summary>
        <p class="selite varma-sisus">Miinusprosentti kertoo, paljonko panoksesta häviäisi nyt. Nuolen jälkeen on kerroin, joka vastapuolelle pitää
          löytyä jostain yhtiöstä, jotta voitto on varma.</p>
        <ul>${lista.lahimmat.slice(0, LAHIMMAT).map(lahinRivi).join("") || "<li>Ei otteluita, joilla on kertoimet kahdelta yhtiöltä.</li>"}</ul></details>`;
    naytaHavainnot(kirjaaHavainnot(lista.varmat, nyt));
    naytaTila(lista);
  }

  function naytaTila(lista) {
    const kohde = elementti("varmat-tila");
    if (tila.haetaan) { kohde.textContent = "Haetaan kertoimia…"; return; }
    if (!tila.haettu) return;
    const maarat = {};
    for (const k of tila.kohteet) for (const y of Object.keys(k.hinnat)) maarat[y] = (maarat[y] || 0) + 1;
    kohde.textContent = "Haettu klo " + kello(tila.haettu) + ". " + Object.entries(maarat).map(([y, n]) => y + " " + n).join(", ") +
      " ottelua. Kahdella yhtiöllä: " + (lista.varmat.length + lista.epailyttavat.length + lista.lahimmat.length) + "." +
      (tila.virheet.length ? " Haku epäonnistui: " + tila.virheet.join("; ") + "." : "");
  }

  function naytaHavainnot(havainnot) {
    elementti("varmat-havainnot").innerHTML = `<details class="peli-kortti"><summary>Tällä selaimella havaitut: ${havainnot.length}</summary>
      <p class="selite varma-sisus">Lista kertyy, kun haet kertoimia. Siitä näet, kuinka usein varmoja voittoja löytyy ja kuinka suuria ne ovat.</p>
      <ul>${havainnot.slice(0, 50).map(h => `<li><span class="varma-ero plus">${prosentit(h.paras)}</span><div>${suojaa(h.nimi)}
        <div class="tiedot">${suojaa(h.laji)} · ${suojaa(h.vedot)} · ${aikaTeksti(h.ensin)}${h.viimeksi - h.ensin > MIN ? "–" + kello(h.viimeksi) : ""}</div></div></li>`).join("") || "<li>Ei vielä havaintoja.</li>"}</ul></details>`;
  }

  // Haku: ottelu, sen kertoimet ja kentät toisen yhtiön kertoimille
  function omaTulos(kohde) {
    const a = analysoi(kohde);
    if (a.tuotto === null) return "";
    const [x, y] = a.parhaat;
    const p = a.tuotto > 0 ? panokset([x.kerroin, y.kerroin], tila.asetukset.panos, tila.asetukset.yksikko, false) : null;
    return `Paras pari ${luku(x.kerroin)} (${suojaa(x.yhtio)}) ja ${luku(y.kerroin)} (${suojaa(y.yhtio)}): <strong class="${a.tuotto > 0 ? "plus" : "miinus"}">${prosentit(a.tuotto)}</strong>` +
      (p ? `. Panokset ${luku(p.panokset[0])} € ja ${luku(p.panokset[1])} €, voitto vähintään ${luku(Math.min(...p.voitot))} €.` : "");
  }

  function naytaHaku() {
    const haku = vertailunimi(tila.haku);
    const kohde = elementti("varmat-hakutulos");
    if (haku.length < 2) { kohde.innerHTML = ""; return; }
    const osumat = tila.kohteet.filter(k => k.nimet.some(n => vertailunimi(n).includes(haku)) || vertailunimi(k.sarja).includes(haku));
    kohde.innerHTML = osumat.slice(0, HAKUTULOKSIA).map(k => {
      const avain = kohdeAvain(k);
      const oma = tila.omat[avain];
      return `<div class="varma-haku" data-avain="${suojaa(avain)}"><div class="ottelu">${suojaa(k.nimet.join(" – "))}</div>
        <div class="tiedot">${suojaa(lajiAvaimella(k.laji).nimi)} · ${suojaa(k.sarja)} · ${alkuTeksti(k)}</div>
        <div class="tiedot">${Object.entries(k.hinnat).filter(([y]) => y !== OMA).map(([y, h]) => suojaa(y) + " " + h.kertoimet.map(x => luku(x)).join(" / ")).join(" · ")}</div>
        <div class="varma-kentat">${k.nimet.map((n, i) => `<label>${suojaa(n)}<input inputmode="decimal" data-puoli="${i}" size="5" value="${oma && oma.kertoimet[i] ? luku(oma.kertoimet[i]) : ""}" aria-label="Kerroin: ${suojaa(n)}"></label>`).join("")}</div>
        <div class="varma-omatulos">${omaTulos(k)}</div></div>`;
    }).join("") + (osumat.length > HAKUTULOKSIA ? `<p class="selite">Näytetään ${HAKUTULOKSIA}/${osumat.length}. Tarkenna hakua.</p>` : "") ||
      `<p class="selite">Ei osumia.${tila.haettu ? "" : " Hae ensin kertoimet."}</p>`;
  }

  function naytaLaskuri() {
    const [a, b, yht] = ["varmat-l1", "varmat-l2", "varmat-l3"].map(id => lueLuku(elementti(id).value));
    const kohde = elementti("varmat-laskuritulos");
    if (!(a > 1 && b > 1 && yht > 0)) { kohde.textContent = "Anna kaksi kerrointa ja panos."; return; }
    const tuotto = 1 / (1 / a + 1 / b) - 1;
    const p = panokset([a, b], yht, 1, false);
    const tasan = panokset([a, b], yht, 1, true);
    kohde.innerHTML = `Panokset <strong>${luku(p.panokset[0])} €</strong> ja <strong>${luku(p.panokset[1])} €</strong>.
      Tulos kummassakin tapauksessa vähintään <strong class="${tuotto > 0 ? "plus" : "miinus"}">${eurot(Math.min(...p.voitot))}</strong> (${prosentit(tuotto)}).<br>
      Samoilla panoksilla (${luku(yht / 2)} € + ${luku(yht / 2)} €): ${eurot(tasan.voitot[0])}, jos ensimmäinen voittaa, ja ${eurot(tasan.voitot[1])}, jos toinen voittaa.`;
  }

  async function paivita() {
    if (tila.haetaan) return;
    tila.haetaan = true;
    elementti("varmat-hae").disabled = true;
    naytaTila();
    try {
      const nyt = Date.now();
      const tulos = await haeKaikki(tila.asetukset, nyt, haeTiedot);
      Object.assign(tila, { rivit: tulos.rivit, virheet: tulos.virheet, haettu: nyt });
    } catch (virhe) {
      tila.virheet = [virhe.message];
    } finally {
      tila.haetaan = false;
      elementti("varmat-hae").disabled = false;
    }
    naytaTulokset();
    if (!elementti("varmat-hakutulos").contains(document.activeElement)) naytaHaku();
  }

  async function naytaKirjanmerkkiohje() {
    let linkki = "Kirjanmerkin lataus epäonnistui.";
    try {
      const vastaus = await fetch("varmat_kirjanmerkki.js?v=1", { cache: "no-store" });
      if (vastaus.ok) linkki = `<a class="kirjanmerkki" href="javascript:${encodeURIComponent(await vastaus.text())}" title="Raahaa kirjanmerkkipalkkiin">Varmat → Vetovihje</a>`;
    } catch (virhe) { /* linkki jää virheilmoitukseksi */ }
    elementti("varmat-kirjanmerkki").innerHTML = linkki;
  }

  function kytke() {
    try { Object.assign(tila.asetukset, JSON.parse(lueMuisti(ASETUKSET_AVAIN) || "{}")); } catch (virhe) { /* oletukset */ }
    if (!KAMBI_YHTIOT[tila.asetukset.kambi]) tila.asetukset.kambi = OLETUKSET.kambi;
    const lomake = elementti("varmat-asetukset");
    for (const kentta of lomake.elements) {
      if (!(kentta.name in OLETUKSET)) continue;
      if (kentta.type === "checkbox") kentta.checked = tila.asetukset[kentta.name];
      else kentta.value = String(tila.asetukset[kentta.name] ?? "").replace(".", ",");
    }
    lomake.addEventListener("submit", e => { e.preventDefault(); paivita(); });
    lomake.addEventListener("change", e => {
      const { name, type, checked, value } = e.target;
      if (!(name in OLETUKSET)) return;
      const uusi = type === "checkbox" ? checked : name === "kambi" ? value : lueLuku(value);
      if ((name === "panos" && !(uusi > 0)) || (name === "minVoitto" && !(uusi !== null && uusi >= 0))) {
        e.target.value = String(tila.asetukset[name]).replace(".", ",");
        return;
      }
      tila.asetukset[name] = uusi;
      kirjoitaMuisti(ASETUKSET_AVAIN, JSON.stringify(tila.asetukset));
      if (name === "kambi" || name === "tunnit") paivita(); else naytaTulokset();
    });
    elementti("varmat-haku").addEventListener("input", e => { tila.haku = e.target.value; naytaHaku(); });
    elementti("varmat-hakutulos").addEventListener("input", e => {
      const kortti = e.target.closest("[data-avain]");
      const kohde = tila.kohteet.find(k => kohdeAvain(k) === kortti.dataset.avain);
      const kertoimet = [...kortti.querySelectorAll("input")].map(x => lueLuku(x.value)).map(x => x > 1 ? x : null);
      tila.omat[kortti.dataset.avain] = { kertoimet, haettu: Date.now() };
      delete kohde.hinnat[OMA];
      if (kertoimet.some(Boolean)) kohde.hinnat[OMA] = tila.omat[kortti.dataset.avain];
      kortti.querySelector(".varma-omatulos").innerHTML = omaTulos(kohde);
    });
    elementti("varmat-hakutulos").addEventListener("change", naytaTulokset);
    elementti("varmat-liita").addEventListener("click", () => {
      const kentta = elementti("varmat-liitos"), viesti = elementti("varmat-liitosviesti");
      try {
        const liitos = lueLiitos(kentta.value, Date.now());
        if (!liitos.rivit.length) {
          viesti.textContent = liitos.nayte
            ? "Kirjanmerkki ei tunnistanut sivun kertoimia. Teksti sisältää näytteen sivun tiedoista: lähetä se kehittäjälle, niin tuki voidaan lisätä."
            : "Tekstissä ei ole tulevien otteluiden kertoimia." + (liitos.ohitetut.length ? " Ohitetut markkinat: " + liitos.ohitetut.join("; ") : "");
          return;
        }
        // Uusi liitos korvaa saman yhtiön samat ottelut, muut liitokset (toinen laji) säilyvät
        const avain = r => r.yhtio + "|" + r.nimet.map(vertailunimi).join("|") + "|" + r.alkaa;
        const uudet = new Set(liitos.rivit.map(avain));
        tila.liitetyt = [...tila.liitetyt.filter(r => !uudet.has(avain(r))), ...liitos.rivit];
        naytaTulokset();
        naytaHaku();
        const mukana = tila.kohteet.filter(k => liitos.yhtio in k.hinnat && Object.keys(k.hinnat).length > 1).length;
        viesti.textContent = liitos.yhtio + ": liitetty " + liitos.rivit.length + " ottelua. Muiltakin yhtiöiltä löytyi " + mukana + " ottelua.";
        kentta.value = "";
      } catch (virhe) {
        viesti.textContent = virhe.message;
      }
    });
    for (const id of ["varmat-l1", "varmat-l2", "varmat-l3"]) elementti(id).addEventListener("input", naytaLaskuri);
    elementti("varmat-lajit").innerHTML = LAJIT.map(l => `<li><div>${suojaa(l.nimi)}${!l.tasapeli ? "" : l.avain === "amjalkapallo" ? " <span class=\"tiedot\">yliopistosarjat aina, NFL vain valinnalla</span>"
      : l.avain === "baseball" ? " <span class=\"tiedot\">Japani ja Korea vain valinnalla</span>" : " <span class=\"tiedot\">vain valinnalla, tasapeli mahdollinen</span>"}</div></li>`).join("");
    naytaLaskuri();
    naytaHavainnot(kirjaaHavainnot([], Date.now()));
  }

  let kytketty = false;
  function avaa() {
    if (location.hash !== "#varmat") return;
    if (!kytketty) { kytketty = true; kytke(); naytaKirjanmerkkiohje(); }
    if (!tila.haettu || Date.now() - tila.haettu > VANHA_IKA) paivita();
  }

  if (typeof document !== "undefined") {
    window.addEventListener("hashchange", avaa);
    avaa();
    setInterval(() => {
      if (location.hash !== "#varmat" || document.hidden || !kytketty) return;
      if (tila.asetukset.auto && tila.haettu && Date.now() - tila.haettu >= AUTO_VALI) paivita();
      else if (tila.haettu && !tila.haetaan) {
        // Uusi piirto vain, kun jokin ottelu on alkanut tai kertoimet ovat vanhentuneet: muuten avatut osiot sulkeutuisivat turhaan
        const nyt = Date.now(), rajat = [tila.haettu + VANHA_IKA, ...tila.kohteet.map(k => Math.min(...k.ajat))];
        if (rajat.some(r => r > tila.piirretty && r <= nyt)) naytaTulokset();
      }
    }, MIN);
  }

  return { LAJIT, EPAILY_RAJA, kambiRivit, veikkausRivit, samaNimi, suunta, ryhmittele, analysoi, vaadittuKerroin, panokset, lajittele, jaaVoitonMukaan, lueLiitos, haeKaikki };
})();
