// Varmat voitot -välilehti: etsii ottelut, joissa vain toinen osapuoli voi voittaa ja joissa kahden yhtiön kertoimet
// ovat niin erilaiset, että molempia puolia pelaamalla jää voitolle. Ehto on 1/kerroin A + 1/kerroin B < 1.
// Kaikki haetaan selaimessa eikä mitään tallenneta GitHubiin. The Odds API kuluttaa kiintiötä, joten sitä kutsutaan vain,
// kun käyttäjä on antanut avaimensa ja painaa hakunappia.
// Käyttää pelaajat.js:n apufunktioita (vertailunimi, suojaa, lueMuisti, kirjoitaMuisti, epicbetOsoite, VEIKKAUS_OSOITE, EPICBET_*, SARJAT).

const VARMAT = (() => {
  const MIN = 60000;
  const H = 60 * MIN;

  // Kambin syöte yhtiöittäin. Ottelut ovat samat. 24.12.2026 Unibetin tai LeoVegasin hinta oli Pafia parempi vain jääkiekossa
  // ja amerikkalaisessa jalkapallossa (276 ottelua), joten muut lajit haetaan vain ensimmäiseltä valitulta yhtiöltä.
  // Kambi rajoittaa tiheitä hakuja (429), ja sama raja koskee pelaajavetojen hakua.
  const KAMBI = "https://eu-offering-api.kambicdn.com/offering/v2018/";
  const KAMBI_YHTIOT = { Paf: "paf", Unibet: "ub", LeoVegas: "leo" };
  const KAMBI_EROT = ["jaakiekko", "amjalkapallo"];
  const KAMBI_ERA = 20;               // ottelua yhdessä lisähaussa
  const HAUN_AIKARAJA = 12000;
  const YRITYKSIA = 2;
  const RINNAKKAIN = 3;               // hakuja kerrallaan yhteen palveluun
  // Avoin rajapinta, jonka CORS sallii tämän sivun (kokeiltu 24.12.2026). Vastauksessa on enintään 150 ottelua.
  const TONYBET = "https://platform.tonybet.com/api/event/list?";
  const TONYBET_RAJA = 150;
  // TonyBet estää tiheät haut muutamaksi minuutiksi (429). Siksi hinnat haetaan enintään näin usein, lajit joissa ei ole
  // otteluita ohitetaan hetken, eikä epäonnistunutta hakua yritetä heti uudelleen.
  const TONYBET_VALI = 2 * MIN;
  const TONYBET_TYHJA = 30 * MIN;
  const TONYBET_KERRALLA = 2;
  // Sivu hakee nämä itse. Coolbet estää haun muilta sivuilta, joten sen hinnat tulevat kirjanmerkillä.
  const HAETTAVAT = ["Paf", "Unibet", "LeoVegas", "Veikkaus", "TonyBet", "EpicBet"];
  const LIITETTAVAT = ["EpicBet", "Coolbet"];
  const EPICBET_LISTOJA = 20;         // kirjanmerkillä opittuja ottelulistoja muistissa
  // The Odds API: yksi krediitti hakee yhden sarjan kaikki eu-alueen yhtiöt. Pois jäävät vain yhdessä muussa maassa toimivat
  // versiot (esim. Winamax FR) ja vedonvälityspörssit, joiden kertoimesta menee palkkio.
  const ODDS_OSOITE = "https://api.the-odds-api.com/v4/sports/";
  const ODDS_YHTIOT = { onexbet: "1xBet", sport888: "888sport", betanysports: "BetAnySports", betonlineag: "BetOnline", betsson: "Betsson",
    betvictor: "BetVictor", coolbet: "Coolbet", everygame: "Everygame", gtbets: "GTbets", marathonbet: "Marathonbet", mybookieag: "MyBookie",
    nordicbet: "NordicBet", pinnacle: "Pinnacle", williamhill: "William Hill" };
  // Vain sarjat, joiden voittajavedossa on kaksi vaihtoehtoa. Jääkiekosta vain NHL: muissa sarjoissa hinta on 1X2.
  const ODDS_LAJIT = [[/^icehockey_nhl$/, "jaakiekko"], [/^basketball_/, "koripallo"], [/^americanfootball_/, "amjalkapallo"],
    [/^tennis_/, "tennis"], [/^baseball_/, "baseball"], [/^mma_/, "mma"], [/^boxing_/, "nyrkkeily"], [/^lacrosse_/, "lacrosse"]];
  const YHTIOT = [...new Set([...HAETTAVAT, ...LIITETTAVAT, ...Object.values(ODDS_YHTIOT)])];
  const OMA = "Itse syötetty";
  const LIITOS_IKA = 30 * MIN;        // liitetty tai itse syötetty kerroin kelpaa näin kauan
  const VANHA_IKA = 10 * MIN;         // haetuista kertoimista varoitetaan tämän jälkeen
  const AUTO_VALI = 5 * MIN;
  const EPAILY_RAJA = 0.10;           // suurempi voitto on lähes aina virhe tai vanha hinta
  const SAMA_ALKU = 10 * MIN;
  const LAHIMMAT = 10;
  const HAKUTULOKSIA = 20;
  const HAVAINTOJA = 200;

  // Lajit, joiden ottelu ratkeaa aina. kambi = polun osat, veikkaus = drilldownTagIds (null = ei tarjolla), tony = TonyBetin sportId:t.
  // yksilo = nimet ovat henkilöitä. aikaero = kuinka paljon yhtiöiden ilmoittamat alkuajat saavat erota:
  // pöytätenniksessä samat pelaajat voivat kohdata uudelleen samana päivänä, tenniksessä ja dartsissa ei.
  // tasapeli(sarja) = true, jos tasapeli on harvinainen mutta mahdollinen. tunnus = lajin tunnistus sivun osoitteesta.
  const LAJIT = [
    { avain: "tennis", nimi: "Tennis", kambi: ["tennis"], veikkaus: 12, tony: [3], yksilo: true, aikaero: 20 * H, tunnus: /(^|-)tennis/ },
    { avain: "poytatennis", nimi: "Pöytätennis", kambi: ["table_tennis"], veikkaus: 39, tony: [15], yksilo: true, aikaero: 20 * MIN,
      tunnus: /table-?tennis|poytatennis/ },
    { avain: "sulkapallo", nimi: "Sulkapallo", kambi: ["badminton"], veikkaus: 15, tony: [12], yksilo: true, aikaero: 12 * H, tunnus: /badminton|sulkapallo/ },
    { avain: "squash", nimi: "Squash", kambi: ["squash"], veikkaus: null, tony: [29], yksilo: true, aikaero: 12 * H, tunnus: /squash/ },
    { avain: "padel", nimi: "Padel", kambi: ["padel"], veikkaus: null, tony: [102], yksilo: true, aikaero: 12 * H, tunnus: /padel/ },
    { avain: "snooker", nimi: "Snooker", kambi: ["snooker"], veikkaus: 37, tony: [8], yksilo: true, aikaero: 20 * H, tunnus: /snooker/ },
    { avain: "darts", nimi: "Darts", kambi: ["darts"], veikkaus: 23, tony: [18], yksilo: true, aikaero: 20 * H, tunnus: /darts/ },
    { avain: "lentopallo", nimi: "Lentopallo", kambi: ["volleyball"], veikkaus: 42, tony: [7], aikaero: 3 * H, tunnus: /(^|-)(volleyball|lentopallo)/ },
    { avain: "rantalentopallo", nimi: "Rantalentopallo", kambi: ["beach_volleyball"], veikkaus: 18, tony: [16], yksilo: true, aikaero: 2 * H,
      tunnus: /beach-?volley|rantalentopallo/ },
    { avain: "koripallo", nimi: "Koripallo (sis. jatkoaika)", kambi: ["basketball"], veikkaus: 5, tony: [2], aikaero: 3 * H, tunnus: /basketball|koripallo/ },
    { avain: "jaakiekko", nimi: "Jääkiekko (sis. jatkoaika ja voittolaukaukset)", kambi: ["ice_hockey"], veikkaus: 8, tony: [4], aikaero: 3 * H,
      lisahaku: true, tunnus: /ice-?hockey|jaakiekko/ },
    { avain: "amjalkapallo", nimi: "Amerikkalainen jalkapallo (sis. jatkoaika)", kambi: ["american_football"], veikkaus: 3, tony: [17], aikaero: 3 * H,
      tasapeli: sarja => !/ncaa|college/i.test(sarja), tunnus: /american-?football|amerikkalainen/ },
    { avain: "baseball", nimi: "Baseball (sis. lisävuoroparit)", kambi: ["baseball"], veikkaus: 4, tony: [5], aikaero: H,
      tasapeli: sarja => /npb|kbo|japan|korea/i.test(sarja), tunnus: /baseball/ },
    { avain: "softball", nimi: "Softball", kambi: ["softball"], veikkaus: 64, tony: [68], aikaero: H, tunnus: /softball/ },
    { avain: "pesapallo", nimi: "Pesäpallo", kambi: ["pesapallo"], veikkaus: 34, tony: [89, 1093], aikaero: 3 * H, tunnus: /pesapallo/ },
    { avain: "curling", nimi: "Curling", kambi: ["curling"], veikkaus: 21, tony: [34], aikaero: 3 * H, tunnus: /curling/ },
    { avain: "lacrosse", nimi: "Lacrosse (sis. jatkoaika)", kambi: ["lacrosse"], veikkaus: 57, tony: [88], aikaero: 3 * H, tunnus: /lacrosse/ },
    { avain: "esports", nimi: "E-urheilu", kambi: ["esports", "esports_basketball"], veikkaus: 24, tony: [1217, 1054, 1056, 1067, 1086, 1051, 1076, 1077, 1070, 1215], aikaero: H, tunnus: /(^|-)e-?(sports?|urheilu)/ },
    { avain: "mma", nimi: "Vapaaottelu", kambi: ["ufc_mma"], veikkaus: 76, tony: [1122], yksilo: true, aikaero: 20 * H, tasapeli: () => true,
      tunnus: /(^|-)(mma|ufc|vapaaottelu)/ },
    { avain: "nyrkkeily", nimi: "Nyrkkeily", kambi: ["boxing"], veikkaus: 6, tony: [11], yksilo: true, aikaero: 20 * H, tasapeli: () => true,
      tunnus: /boxing|nyrkkeily/ },
  ];
  const lajiAvaimella = avain => LAJIT.find(l => l.avain === avain) || null;
  // Kirjanmerkin sivun osoite -> laji. Tarkemmat nimet ensin: "table-tennis" ei ole tennistä eikä e-urheilun tennis tennistä.
  const TUNNISTUS = [...LAJIT].sort((a, b) => ["poytatennis", "rantalentopallo", "esports"].indexOf(b.avain) -
    ["poytatennis", "rantalentopallo", "esports"].indexOf(a.avain));

  const sivunLaji = sivu => (TUNNISTUS.find(l => l.tunnus.test(vertailunimi(sivu).replace(/ /g, "-"))) || { avain: null }).avain;

  // ---------- Kertoimien tulkinta ----------
  // Rivi = { yhtio, laji, sarja, nimet: [A, B], alkaa (ms), kertoimet: [A, B], haettu (ms), tunnus? }. Sama tunnus = sama ottelu.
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
      rivit.push({ yhtio, laji: laji.avain, sarja: kambiSarja(e), nimet: [e.homeName, e.awayName], alkaa, kertoimet, haettu: nyt, tunnus: "kambi " + e.id });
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

  // TonyBetin markkinat ovat Betradarin numeroita: 186 voittaja, 219 ja 406 voittaja jatkoaikoineen, 251 lisävuoroparien jälkeen.
  // Vaihtoehto 4 = ensimmäinen osapuoli, 5 = toinen. Numero 11 palauttaa panoksen tasapelissä, joten se ei kelpaa.
  const TONY_VOITTAJA = new Set([186, 219, 251, 406]);

  function tonybetRivit(data, laji, nyt) {
    const { items, relations: r } = (data && data.data) || {};
    const idlla = lista => new Map((lista || []).map(x => [x.id, x]));
    const [osapuolet, sarjat] = [idlla(r && r.competitors), idlla(r && r.league)];
    // Naisten ja junioreiden joukkueet on merkitty kenttiin eikä nimeen: ilman merkintää ne voisivat yhdistyä miesten otteluun
    const nimi = o => laji.yksilo ? o.name : o.name + (/^U\d\d$/.test(o.ageGroup) && !/\bU\d\d\b/.test(o.name) ? " " + o.ageGroup : "") +
      (o.gender === 2 && !/\((w|women)\)|\bwomen\b/i.test(o.name) ? " (W)" : "");
    const rivit = [];
    for (const e of items || []) {
      const alkaa = Date.parse(String(e.time).replace(" ", "T") + "Z");
      const pari = [osapuolet.get(e.competitor1Id), osapuolet.get(e.competitor2Id)];
      if (e.status !== 0 || e.isHomeAwayReversed || !(alkaa > nyt) || !pari.every(o => o && o.name)) continue;
      const m = ((r.odds || {})[e.id] || []).find(x => TONY_VOITTAJA.has(x.vendorMarketId) && !x.specifiers && x.status === 1 &&
        (x.outcomes || []).length === 2);
      if (!m) continue;
      const kertoimet = [4, 5].map(id => {
        const v = m.outcomes.find(o => o.id === id);
        return v && v.active === 1 && v.odds > 1 ? v.odds : null;
      });
      if (!kertoimet.every(Boolean)) continue;
      rivit.push({ yhtio: "TonyBet", laji: laji.avain, sarja: (sarjat.get(e.leagueId) || {}).name || "", nimet: pari.map(nimi), alkaa, kertoimet, haettu: nyt });
    }
    return rivit;
  }

  const oddsLaji = sarja => (ODDS_LAJIT.find(([tunnus]) => tunnus.test(sarja)) || [])[1] || null;

  function oddsApiRivit(ottelut, nyt) {
    const rivit = [];
    for (const e of ottelut || []) {
      const alkaa = Date.parse(e.commence_time), laji = oddsLaji(e.sport_key);
      if (!laji || !(alkaa > nyt)) continue;
      for (const b of e.bookmakers || []) {
        const m = (b.markets || []).find(x => x.key === "h2h");
        if (!ODDS_YHTIOT[b.key] || !m || (m.outcomes || []).length !== 2) continue;        // kolme vaihtoehtoa = tasapeli mukana
        const kertoimet = [e.home_team, e.away_team].map(n => (m.outcomes.find(o => o.name === n) || {}).price);
        if (!kertoimet.every(k => k > 1)) continue;
        const paivitetty = Date.parse(m.last_update || b.last_update);
        rivit.push({ yhtio: ODDS_YHTIOT[b.key], laji, sarja: e.sport_title || "", nimet: [e.home_team, e.away_team], alkaa, kertoimet,
                     haettu: paivitetty < nyt ? paivitetty : nyt, tunnus: "odds " + e.id, lahde: "The Odds API" });
      }
    }
    return rivit;
  }

  // EpicBetin ja Coolbetin ottelulistan voittajavedot. Sivujen tietomuotoa ei ole julkaistu, joten kentät etsitään nimen perusteella.
  // Sama koodi on kirjanmerkissä, johon funktio kopioidaan tekstinä: siksi se ei saa käyttää muita funktioita eikä rivikommentteja.
  // Palauttaa { ottelut, vedot: [{ koti, vieras, alkaa, sarja, markkina, puolet: [A:n id, B:n id] }], ohitetut }.
  function poimiVoittajat(vastaukset, nyt) {
    const siisti = teksti => String(teksti === undefined || teksti === null ? "" : teksti).toLowerCase().normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
    const lue = (olio, ...nimet) => { for (const n of nimet) if (olio[n] !== undefined && olio[n] !== null) return olio[n]; return null; };
    /* Kaikki sisäkkäiset oliot, jotka täyttävät ehdon. Löydetyn olion sisältä ei etsitä enää. */
    const etsi = (arvo, ehto, tulos = []) => {
      if (!arvo || typeof arvo !== "object") return tulos;
      if (!Array.isArray(arvo) && ehto(arvo)) { tulos.push(arvo); return tulos; }
      for (const x of Object.values(arvo)) etsi(x, ehto, tulos);
      return tulos;
    };
    const koti = m => lue(m, "homeTeamName", "home_team_name");
    const vieras = m => lue(m, "awayTeamName", "away_team_name");
    const markkinanNimi = mk => lue(mk, "marketTypeName", "market_type_name", "name") || "";
    /* Koko ottelun voittaja kahdella vaihtoehdolla. Erä, tasoitus, varsinainen peliaika ja palautuva tasapeli eivät kelpaa. */
    const EI_KELPAA = /\b(eran?|set|setin|setti|period|half|puoliaika|puoliajan|neljannes|neljanneksen|quarter|tasoitus|handicap|kartta|kartan|map|game|peli|tasapeli|draw|ei vetoa|varsinai\w*|regular|60|yli|alle|over|under|mestari|turnaus\w*)\b/;
    const KELPAA = /voittaja|winner|money ?line|match result|ottelun tulos/;
    const puolet = (m, mk) => {
      const etsiPuoli = (sanat, nimi) => mk.outcomes.find(o => [o.resultKey, o.result_key, o.name].some(x => {
        const s = siisti(x);
        return s !== "" && (sanat.includes(s) || s === siisti(nimi));
      }));
      const a = etsiPuoli(["home", "koti", "1"], koti(m)), b = etsiPuoli(["away", "vieras", "2"], vieras(m));
      return a && b && a !== b ? [a.id, b.id] : null;
    };
    const ottelut = new Map(), ohitetut = new Set(), vedot = [];
    for (const m of etsi(vastaukset, x => koti(x) && vieras(x))) if (!ottelut.has(m.id)) ottelut.set(m.id, m);
    for (const m of ottelut.values()) {
      const alkaa = lue(m, "startDate", "match_start", "startTime", "matchStart");
      if (!(Date.parse(alkaa) > nyt)) continue;
      for (const mk of etsi(Object.values(m), x => Array.isArray(x.outcomes))) {
        if (mk.outcomes.length !== 2 || Number(lue(mk, "line", "raw_line", "rawLine") || 0) !== 0) continue;
        const nimi = siisti(markkinanNimi(mk));
        const pari = puolet(m, mk);
        if (!pari || EI_KELPAA.test(nimi) || !KELPAA.test(nimi)) { ohitetut.add(markkinanNimi(mk) || "nimetön"); continue; }
        vedot.push({ koti: koti(m), vieras: vieras(m), alkaa, sarja: lue(m, "leagueName", "league_name", "categoryName", "category_name") || "",
                     markkina: mk.id, puolet: pari });
        break;
      }
    }
    return { ottelut: [...ottelut.values()], vedot, ohitetut: [...ohitetut].slice(0, 20) };
  }

  // ---------- Saman ottelun tunnistus ----------
  const TARKENTEET = { w: "w", women: "w", ladies: "w", naiset: "w", b: "b", ii: "b", reserves: "b",
    academy: "nuoret", youth: "nuoret", juniors: "nuoret" };
  const TAYTESANAT = new Set(["fc", "bc", "hc", "bk", "kk", "ok", "vc", "sc", "ac", "ec", "ev", "ehc", "if", "ik", "club", "basket", "basketball",
    "team", "esports", "esport", "gaming", "the", "of"]);
  const LYHENTEET = { ny: ["new", "york"], la: ["los", "angeles"], prague: ["praha"] };

  // Nimi osiin. Tarkenteet (naiset, U20, kakkosjoukkue) ja sulkeissa oleva teksti (e-urheilun pelaaja) on oltava samat.
  const osatMuisti = new Map();
  function nimenOsat(nimi, yksilo) {
    const avain = (yksilo ? "y " : "j ") + nimi;
    if (!osatMuisti.has(avain)) osatMuisti.set(avain, laskeOsat(nimi, yksilo));
    return osatMuisti.get(avain);
  }

  function laskeOsat(nimi, yksilo) {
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
    const tunnuksella = new Map();          // yhtiön oma ottelunumero -> kohde (Kambin yhtiöillä yhteinen)
    for (const r of rivit) {
      const hinta = s => ({ kertoimet: s === 1 ? r.kertoimet : [r.kertoimet[1], r.kertoimet[0]], haettu: r.haettu });
      const tuttu = r.tunnus && tunnuksella.get(r.tunnus);
      if (tuttu && !(r.yhtio in tuttu.kohde.hinnat) && tuttu.nimet.join("|") === r.nimet.join("|")) {
        tuttu.kohde.hinnat[r.yhtio] = hinta(tuttu.s);
        tuttu.kohde.ajat.push(r.alkaa);
        continue;
      }
      const muista = (kohde, s) => { if (r.tunnus && !tunnuksella.has(r.tunnus)) tunnuksella.set(r.tunnus, { kohde, s, nimet: r.nimet }); };
      // Kirjanmerkki ei aina tunnista lajia (laji = null): silloin rivi liitetään vain muualta löytyneeseen otteluun
      const ehdokkaat = kohteet.map(k => {
        const laji = lajiAvaimella(k.laji);
        const ero = Math.abs(k.alkaa - r.alkaa);
        // Saman yhtiön toinen rivi on sama ottelu vain, jos alkuaika on sama: e-urheilussa sama pari voi pelata tunnin päästä uudelleen
        if ((r.laji && r.laji !== k.laji) || ero > laji.aikaero || (r.yhtio in k.hinnat && ero > SAMA_ALKU)) return null;
        const s = suunta(k.nimet, r.nimet, laji.yksilo, ero);
        return s ? { k, ero, s } : null;
      }).filter(Boolean).sort((a, b) => a.ero - b.ero);
      if (ehdokkaat.length > 1 && ehdokkaat[0].ero === ehdokkaat[1].ero) continue;       // ei tiedetä, kumpi ottelu
      const osuma = ehdokkaat[0];
      if (osuma) {
        // Saman yhtiön hinta kahdesta lähteestä (esim. Coolbet liitettynä ja The Odds API:sta): uudempi jää
        const vanha = osuma.k.hinnat[r.yhtio];
        if (vanha && vanha.haettu >= r.haettu) continue;
        osuma.k.hinnat[r.yhtio] = hinta(osuma.s);
        if (!vanha) osuma.k.ajat.push(r.alkaa);
        muista(osuma.k, osuma.s);
      } else if (r.laji) {
        const kohde = { laji: r.laji, sarja: r.sarja || "", nimet: r.nimet, alkaa: r.alkaa, ajat: [r.alkaa], hinnat: { [r.yhtio]: hinta(1) } };
        kohteet.push(kohde);
        muista(kohde, 1);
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

  // Raja koskee kohteen pienempää kerrointa: varmassa voitossa toinen on aina yli 2, joten suuremmasta raja ei karsisi mitään
  const alleRajan = (r, asetukset) => Math.min(...r.parhaat.map(p => p.kerroin)) < (asetukset.minKerroin || 0) - 1e-9;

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
      else if (!alleRajan(rivi, asetukset)) tulos.lahimmat.push(rivi);
    }
    for (const lista of Object.values(tulos)) lista.sort((x, y) => y.tuotto - x.tuotto);
    return tulos;
  }

  // Varmat voitot euroina: riittavat tuottavat vähintään asetetun voiton, pienet eivät, matalat jäävät alle pienimmän
  // kertoimen. varma = voitto huonommassa tapauksessa pyöristetyillä panoksilla, tarvittava = pienin nykyistä suurempi kokonaispanos, jolla raja täyttyy.
  function jaaVoitonMukaan(varmat, asetukset) {
    const raja = asetukset.minVoitto || 0;
    const jako = { riittavat: [], pienet: [], matalat: [] };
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
      jako[alleRajan(r, asetukset) ? "matalat" : varma >= raja ? "riittavat" : "pienet"].push(rivi);
    }
    return jako;
  }

  const EPICBET_LISTA = /^\/s\/core-proxy\/public\/(?![^?]*\.\.)[\w.,/-]*match\.getFo[\w.,/-]*\?/;

  // Kirjanmerkin teksti -> { yhtio, rivit, listat, ohitetut, nayte }. Heittää virheen, jos teksti ei kelpaa.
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
    const sivu = String(data.sivu || "").slice(0, 200);
    const laji = sivunLaji(sivu);
    const rivit = data.kohteet.filter(k => k && k.koti && k.vieras && Number(k.k1) > 1 && Number(k.k2) > 1 && Date.parse(k.alkaa) > nyt)
      .map(k => ({ yhtio: data.yhtio, laji, sarja: String(k.sarja || ""), nimet: [String(k.koti), String(k.vieras)],
                   alkaa: Date.parse(k.alkaa), kertoimet: [Number(k.k1), Number(k.k2)], haettu }));
    // Vain EpicBetin julkisen ottelulistan osoitteet: sivu hakee ne jatkossa itse
    const listat = data.yhtio !== "EpicBet" ? [] : (Array.isArray(data.listat) ? data.listat : [])
      .filter(o => typeof o === "string" && o.length < 2000 && EPICBET_LISTA.test(o)).map(osoite => ({ osoite, sivu }));
    return { yhtio: data.yhtio, rivit, listat, ohitetut: (data.ohitetut || []).map(String).slice(0, 20), nayte: Boolean(data.nayte) };
  }

  // ---------- Haku ----------
  const ASETUKSET_AVAIN = "varmat_asetukset_v1";
  const HAVAINNOT_AVAIN = "varmat_havainnot_v1";
  const EPICBET_LISTAT = "varmat_epicbet_v1";
  const ODDS_AVAIN = "varmat_oddsapi_v1";
  const TONYBET_TYHJAT = "varmat_tonybet_tyhjat_v1";
  const OLETUKSET = { panos: 100, minVoitto: 5, minKerroin: 1.8, yksikko: 100, tunnit: 168, samatPanokset: false, harvinaiset: false, auto: false };
  // yhtiot: nimi -> { tila: "haetaan" | "ok" | "virhe", rivit, haettu, virheet, huomautus, nayte }. asetukset.pois = yhtiöt, joita käyttäjä ei halua mukaan
  const tila = { asetukset: Object.assign({ pois: [] }, OLETUKSET), yhtiot: {}, liitetyt: [], omat: {}, kohteet: [],
                 haettu: null, piirretty: 0, haetaan: false, haku: "", odds: { avain: "", valitut: [], sarjat: null, jaljella: null } };
  const lueJson = (avain, oletus) => { try { return JSON.parse(lueMuisti(avain)) || oletus; } catch (virhe) { return oletus; } };
  const mukana = nimi => !tila.asetukset.pois.includes(nimi);
  const paaKambi = () => Object.keys(KAMBI_YHTIOT).find(mukana);

  async function haeTiedot(osoite, yrityksia = YRITYKSIA) {
    // Aikaraja: yksi jumittunut haku ei saa pysäyttää sivua. Ruuhka, palvelinvika ja katkos yritetään kerran uudelleen.
    for (let yritys = 1; ; yritys++) {
      let syy;
      try {
        const vastaus = await fetch(osoite, { cache: "no-store", signal: AbortSignal.timeout(HAUN_AIKARAJA) });
        if (vastaus.ok) return await vastaus.json();
        syy = "HTTP " + vastaus.status;
        if (vastaus.status !== 429 && vastaus.status < 500) yritys = yrityksia;
      } catch (virhe) {
        syy = virhe.name === "TimeoutError" ? "ei vastausta" : "yhteysvirhe";
      }
      if (yritys >= yrityksia) throw new Error(syy);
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

  // Yhden yhtiön haku -> { rivit, virheet, huomautus, nayte }. Yhden lajin virhe ei estä muita lajeja.
  async function haeYhtio(yhtio, asetukset, nyt, hae) {
    const tulos = { rivit: [], virheet: [], huomautus: "", nayte: null };
    let onnistui = 0;
    const suojattu = (nimi, tehtava) => async () => {
      try { await tehtava(); onnistui += 1; } catch (virhe) { tulos.virheet.push(nimi + ": " + virhe.message); }
    };
    const loppuaika = asetukset.tunnit ? new Date(nyt + asetukset.tunnit * H).toISOString() : null;

    if (KAMBI_YHTIOT[yhtio]) {
      const kambi = KAMBI + KAMBI_YHTIOT[yhtio] + "/";
      const loppu = "lang=en_GB&market=FI";
      const paa = asetukset.paaKambi || yhtio;
      const lajit = paa === yhtio ? LAJIT : LAJIT.filter(l => KAMBI_EROT.includes(l.avain));
      tulos.kaikkiLajit = paa === yhtio;
      if (paa !== yhtio) tulos.huomautus = "vain lajit, joissa hinta voi erota: " + paa + " kattaa muut";
      // Lajilista ensin: haetaan vain lajit, joissa on vetoja
      const ryhmat = await hae(kambi + "group.json?" + loppu);
      const tarjolla = new Set(((ryhmat.group && ryhmat.group.groups) || []).map(g => g.termKey));
      await jonossa(lajit.flatMap(laji => laji.kambi.filter(polku => tarjolla.has(polku)).map(polku => suojattu(laji.nimi, async () => {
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
        tulos.rivit.push(...kambiRivit(data, laji, yhtio, nyt, lisavedot));
      }))), RINNAKKAIN);
    } else if (yhtio === "Veikkaus") {
      await jonossa(LAJIT.filter(l => l.veikkaus).map(laji => suojattu(laji.nimi, async () => {
        // marketSortsIncluded=HH rajaa kaksivaihtoehtoisiin vetoihin: jääkiekon lista on ilman sitä lähes 20 Mt
        const data = await hae(VEIKKAUS_OSOITE + "event-list?drilldownTagIds=" + laji.veikkaus +
          "&eventSortsIncluded=MTCH&orderEventsBy=startTime&excludeExpiredMarkets=true&excludeResultedEvents=true" +
          "&includeChildMarkets=true&marketSortsIncluded=HH&channel=I&lang=en-GB" +
          (loppuaika ? "&startTimeTo=" + loppuaika.slice(0, 19) + "Z" : ""));
        tulos.rivit.push(...veikkausRivit(data, laji, nyt));
      })), RINNAKKAIN);
    } else if (yhtio === "TonyBet") {
      const vajaat = [], tyhjat = lueJson(TONYBET_TYHJAT, {});
      const jono = LAJIT.flatMap(laji => laji.tony.map(numero => ({ laji, numero, avain: numero + "/" + (asetukset.tunnit || "") })))
        .filter(x => !(nyt - tyhjat[x.avain] < TONYBET_TYHJA));
      let esto = null;
      await jonossa(jono.map(({ laji, numero, avain }) => async () => {
        if (esto) return;
        let data;
        try {
          data = await hae(TONYBET + new URLSearchParams([["sportId_eq", numero], ["status_in[]", 0], ["main", 1], ["oddsExists_eq", 1],
            ["relations[]", "odds"], ["relations[]", "league"], ["relations[]", "competitors"], ["lang", "en"], ["limit", TONYBET_RAJA],
            ...(loppuaika ? [["time_lt", loppuaika.slice(0, 19).replace("T", " ")]] : [])]), 1);
          if (!data.data || data.status !== "ok") throw new Error("tuntematon vastaus");
        } catch (virhe) {
          // Estovastausta ei saa luettua selaimessa, joten se näkyy yhteysvirheenä: loput haut jätetään tekemättä
          esto = virhe.message;
          return;
        }
        onnistui += 1;
        if (data.data.totalCount) delete tyhjat[avain]; else tyhjat[avain] = nyt;
        if (data.data.totalCount > TONYBET_RAJA) vajaat.push(laji.nimi);
        tulos.rivit.push(...tonybetRivit(data, laji, nyt));
      }), TONYBET_KERRALLA);
      kirjoitaMuisti(TONYBET_TYHJAT, JSON.stringify(tyhjat));
      if (esto) tulos.virheet.push((onnistui ? "osa lajeista, " : "") + esto + ", yritä uudelleen noin 5 minuutin kuluttua");
      if (vajaat.length) tulos.huomautus = "Vain " + TONYBET_RAJA + " ottelua lajista: " + vajaat.join(", ") + ".";
    } else if (yhtio === "EpicBet") {
      await haeEpicbet(tulos, suojattu, nyt, hae);
    }
    if (!onnistui && tulos.virheet.length) throw new Error([...new Set(tulos.virheet.map(v => v.split(": ").pop()))].join(", "));
    return tulos;
  }

  // EpicBetin rajapinta antaa ottelut sarjoittain. Tiedossa on Liigan numero. Muut listat opitaan kirjanmerkillä, ja ne haetaan jatkossa suoraan.
  function epicbetListat() {
    const sarja = (numero, sivu) => ({ sivu, osoite: epicbetOsoite("sport-base/match.getFoByLeague", { country: "FI", hasStream: false,
      isBetaEnabled: false, language: "fi", leagueCategoryId: numero, limit: EPICBET_RAJA, period: "all" }) });
    const nhl = Number(lueMuisti(EPICBET_AVAIN + "NHL"));
    return [sarja(SARJAT.Liiga.epicbet, "jaakiekko-liiga"), ...(nhl > 0 ? [sarja(nhl, "jaakiekko-nhl")] : []),
      ...lueJson(EPICBET_LISTAT, []).filter(l => l && EPICBET_LISTA.test(l.osoite)).map(l => ({ sivu: String(l.sivu), osoite: "https://epicbet.com" + l.osoite }))];
  }

  async function haeEpicbet(tulos, suojattu, nyt, hae) {
    const ohitetut = new Set();
    let otteluita = 0;
    await jonossa(epicbetListat().map(({ osoite, sivu }) => suojattu(sivu, async () => {
      const p = poimiVoittajat([await hae(osoite)], nyt);
      otteluita += p.ottelut.length;
      p.ohitetut.forEach(o => ohitetut.add(o));
      if (!p.vedot.length && p.ottelut.length && !tulos.nayte) tulos.nayte = { sivu, ottelu: JSON.stringify(p.ottelut[0]).slice(0, 4000) };
      const hinnat = {};
      for (let i = 0; i < p.vedot.length; i += EPICBET_ERA) {
        const idt = p.vedot.slice(i, i + EPICBET_ERA).map(v => v.markkina);
        let lista = null;
        // Rajapinnan syötteeksi kokeillaan ensin pelkkää id-listaa, kuten pelaajavedoissa
        for (const syote of [idt, { marketIds: idt }]) {
          const data = await hae(epicbetOsoite("sport-odds/activeOdds.getPreMatchByMarketIds", syote)).catch(() => null);
          lista = data && data.result && data.result.data;
          if (Array.isArray(lista)) break;
        }
        if (!Array.isArray(lista)) throw new Error("kertoimien haku epäonnistui");
        for (const r of lista) if (r.status === "open" && Number(r.value) > 1) hinnat[String(r.outcomeId)] = Number(r.value);
      }
      const laji = sivunLaji(sivu);
      for (const v of p.vedot) {
        const kertoimet = v.puolet.map(id => hinnat[String(id)]);
        if (kertoimet.every(Boolean)) tulos.rivit.push({ yhtio: "EpicBet", laji, sarja: v.sarja, nimet: [v.koti, v.vieras], alkaa: Date.parse(v.alkaa), kertoimet, haettu: nyt });
      }
    })), RINNAKKAIN);
    if (tulos.rivit.length) tulos.nayte = null;
    else if (otteluita) tulos.huomautus = "Listoilla oli " + otteluita + " ottelua, mutta voittajan kertoimia ei tunnistettu" +
      (ohitetut.size ? " (muut vedot: " + [...ohitetut].join(", ") + ")" : "") + ".";
  }

  // Valitut yhtiöt yhtä aikaa, Kambin yhtiöt peräkkäin. valmis(nimi, tulos | null, virhe | null) kutsutaan, kun yhtiön haku päättyy.
  async function haeKaikki(yhtiot, asetukset, nyt, hae, valmis) {
    const yksi = async nimi => {
      let tulos = null, ongelma = null;
      try { tulos = await haeYhtio(nimi, asetukset, nyt, hae); } catch (virhe) { ongelma = virhe; }
      valmis(nimi, tulos, ongelma);
    };
    const kambi = yhtiot.filter(n => KAMBI_YHTIOT[n]);
    await Promise.all([jonossa(kambi.map(n => () => yksi(n)), 1), ...yhtiot.filter(n => !KAMBI_YHTIOT[n]).map(yksi)]);
  }

  // The Odds API. Ei uusintayritystä: katkennut haku on voinut jo kuluttaa krediitin. Virheeseen ei oteta osoitetta, koska avain on siinä.
  async function haeOdds(polku, ehdot) {
    let vastaus;
    try {
      vastaus = await fetch(ODDS_OSOITE + polku + "?" + new URLSearchParams(Object.assign({}, ehdot, { apiKey: tila.odds.avain })),
        { cache: "no-store", signal: AbortSignal.timeout(20000) });
    } catch (virhe) {
      throw new Error("yhteysvirhe");
    }
    const jaljella = vastaus.headers.get("x-requests-remaining");
    if (jaljella !== null && jaljella !== "") tila.odds.jaljella = Number(jaljella);
    const data = await vastaus.json().catch(() => null);
    if (vastaus.ok && Array.isArray(data)) return data;
    throw new Error(data && data.error_code === "OUT_OF_USAGE_CREDITS" ? "krediitit ovat loppu tältä kuulta" :
      vastaus.status === 401 ? "avain ei kelpaa" : "HTTP " + vastaus.status);
  }

  // Haetut, liitetyt ja itse syötetyt kertoimet yhteen. Vanhentuneet liitokset ja poistetut yhtiöt jäävät pois.
  function kokoa(nyt) {
    tila.liitetyt = tila.liitetyt.filter(r => nyt - r.haettu <= LIITOS_IKA && r.alkaa > nyt);
    // Kiinteä järjestys, jotta tulos ei riipu siitä, kuka vastasi nopeimmin
    const rivit = [...HAETTAVAT.flatMap(nimi => ((tila.yhtiot[nimi] || {}).rivit || []).slice().sort((a, b) => a.alkaa - b.alkaa)), ...tila.liitetyt];
    const kohteet = ryhmittele(rivit.filter(r => mukana(r.yhtio)));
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
      ${jako.riittavat.map(r => varmaKortti(r, false)).join("") || `<div class="peli-kortti"><p class="varma-tyhja">${jako.pienet.length + jako.matalat.length
        ? `Nyt ei löytynyt varmaa voittoa, joka olisi vähintään ${luku(tila.asetukset.minVoitto)} € ja jossa molemmat kertoimet olisivat vähintään ${luku(tila.asetukset.minKerroin)}. Muut ovat alla.`
        : "Nyt ei löytynyt yhtään varmaa voittoa. Se on tavallista: yhtiöt korjaavat hintaerot nopeasti. Alla näet, mitä kerrointa kannattaa etsiä muista yhtiöistä."}</p></div>`}
      ${jako.pienet.length ? `<details class="peli-kortti"><summary>Voitto alle ${luku(tila.asetukset.minVoitto)} €: ${jako.pienet.length}</summary>
        <div class="varma-sisus">${jako.pienet.map(r => varmaKortti(r, false)).join("")}</div></details>` : ""}
      ${jako.matalat.length ? `<details class="peli-kortti"><summary>Pienempi kerroin alle ${luku(tila.asetukset.minKerroin)}: ${jako.matalat.length}</summary>
        <div class="varma-sisus">${jako.matalat.map(r => varmaKortti(r, false)).join("")}</div></details>` : ""}
      ${lista.epailyttavat.length ? `<details class="peli-kortti"><summary>Epäilyttävän suuret erot: ${lista.epailyttavat.length}</summary>
        <div class="varma-sisus">${lista.epailyttavat.map(r => varmaKortti(r, true)).join("")}</div></details>` : ""}
      <details class="peli-kortti" open><summary>Lähimpänä varmaa voittoa</summary>
        <p class="selite varma-sisus">Miinusprosentti kertoo, paljonko panoksesta häviäisi nyt. Nuolen jälkeen on kerroin, joka vastapuolelle pitää
          löytyä jostain yhtiöstä, jotta voitto on varma.</p>
        <ul>${lista.lahimmat.slice(0, LAHIMMAT).map(lahinRivi).join("") || "<li>Ei otteluita, joilla on kertoimet kahdelta yhtiöltä.</li>"}</ul></details>`;
    naytaHavainnot(kirjaaHavainnot(lista.varmat, nyt));
    naytaTila();
  }

  function naytaTila() {
    naytaYhtiot();
    const kohde = elementti("varmat-tila");
    if (tila.haetaan) { kohde.textContent = "Haetaan kertoimia…"; return; }
    if (!tila.haettu) return;
    kohde.textContent = "Haettu klo " + kello(tila.haettu) + ". Vähintään kahdella yhtiöllä on hinta " +
      tila.kohteet.filter(k => Object.keys(k.hinnat).length > 1).length + " ottelulle.";
  }

  // Yhtiöiden tila samaan tapaan kuin Liigan pelaajavedoissa. Valinta poistaa yhtiön, jossa ei voi tai halua pelata.
  function yhtionRivi(nimi) {
    const y = tila.yhtiot[nimi];
    const liitetyt = tila.liitetyt.filter(r => r.yhtio === nimi);
    const lahteet = [];
    if (!mukana(nimi)) lahteet.push("ei mukana");
    else {
      if (y && y.tila === "haetaan") lahteet.push("haetaan…");
      else if (y && y.tila === "virhe") lahteet.push(`<span class="miinus">ei saatu (${suojaa(y.virheet.join(", "))})</span>`);
      else if (y) lahteet.push(`${y.rivit.length} ottelua, haettu ${kello(y.haettu)}` + (y.virheet.length ? ` · <span class="miinus">ei saatu: ${suojaa(y.virheet.join(", "))}</span>` : "") +
        (y.huomautus ? " · " + suojaa(y.huomautus) : "") + (y.nayte ? ` <button type="button" class="pieni-nappi" data-nayte="${suojaa(nimi)}">Kopioi näyte</button>` : ""));
      if (liitetyt.length) lahteet.push(`${liitetyt.length} ottelua ${liitetyt[0].lahde ? "The Odds API:sta" : "liitetty"}, klo ${kello(Math.min(...liitetyt.map(r => r.haettu)))}`);
      if (!lahteet.length) lahteet.push(HAETTAVAT.includes(nimi) ? "ei haettu" : "ei liitetty");
    }
    return `<label class="valintaruutu"><input type="checkbox" data-yhtio="${suojaa(nimi)}"${mukana(nimi) ? " checked" : ""}> <span><strong>${suojaa(nimi)}</strong>: ${lahteet.join(" · ")}</span></label>`;
  }

  function naytaYhtiot() {
    const kohde = elementti("varmat-yhtiolista");
    const valittu = kohde.contains(document.activeElement) && document.activeElement.dataset.yhtio;
    const nakyvat = YHTIOT.filter(n => HAETTAVAT.includes(n) || LIITETTAVAT.includes(n) || !mukana(n) || tila.liitetyt.some(r => r.yhtio === n));
    kohde.innerHTML = nakyvat.map(yhtionRivi).join("");
    if (valittu) kohde.querySelector(`[data-yhtio="${valittu}"]`)?.focus();
  }

  function naytaOdds() {
    const { avain, valitut, sarjat, jaljella } = tila.odds;
    elementti("varmat-odds-haku").hidden = !avain;
    elementti("varmat-odds-avainlomake").hidden = Boolean(avain);
    elementti("varmat-odds-sarjat").innerHTML = (sarjat || []).map(x => `<label class="valintaruutu"><input type="checkbox" value="${suojaa(x.key)}"${valitut.includes(x.key) ? " checked" : ""}> ${suojaa(x.title)}</label>`).join("");
    const hinta = (sarjat || []).filter(x => valitut.includes(x.key)).length;
    elementti("varmat-odds-hae").disabled = !hinta || tila.odds.haetaan;
    elementti("varmat-odds-hae").textContent = `Hae kertoimet (${hinta} ${hinta === 1 ? "krediitti" : "krediittiä"})`;
    elementti("varmat-odds-jaljella").textContent = jaljella === null ? "" : `Jäljellä tässä kuussa: ${jaljella} krediittiä.`;
  }

  // Sarjojen lista ei kuluta krediittejä
  async function haeOddsSarjat() {
    const viesti = elementti("varmat-odds-viesti");
    try {
      tila.odds.sarjat = (await haeOdds("", {})).filter(x => x.active && !x.has_outrights && oddsLaji(x.key));
      viesti.textContent = tila.odds.sarjat.length ? "" : "Yhtään sopivaa sarjaa ei ole nyt tarjolla.";
    } catch (virhe) {
      viesti.textContent = "The Odds API: " + virhe.message + ".";
    }
    naytaOdds();
  }

  async function haeOddsKertoimet() {
    if (tila.odds.haetaan) return;
    const viesti = elementti("varmat-odds-viesti");
    const nyt = Date.now(), uudet = [], virheet = [];
    tila.odds.haetaan = true;
    viesti.textContent = "Haetaan…";
    naytaOdds();
    for (const sarja of (tila.odds.sarjat || []).filter(x => tila.odds.valitut.includes(x.key))) {
      try {
        uudet.push(...oddsApiRivit(await haeOdds(sarja.key + "/odds/", Object.assign({ regions: "eu", markets: "h2h", oddsFormat: "decimal", dateFormat: "iso" },
          tila.asetukset.tunnit ? { commenceTimeTo: new Date(nyt + tila.asetukset.tunnit * H).toISOString().slice(0, 19) + "Z" } : {})), nyt));
      } catch (virhe) {
        virheet.push(sarja.title + ": " + virhe.message);
      }
    }
    tila.odds.haetaan = false;
    if (uudet.length) tila.liitetyt = [...tila.liitetyt.filter(r => !r.lahde), ...uudet];
    viesti.textContent = `Haettu ${uudet.length} hintaa ${new Set(uudet.map(r => r.yhtio)).size} yhtiöltä.` + (virheet.length ? " Ei saatu: " + virheet.join("; ") + "." : "");
    naytaOdds();
    naytaTulokset();
    naytaHaku();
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

  // Hakee kaikki mukana olevat yhtiöt tai vain annetut (yhtiö lisättiin takaisin)
  async function paivita(nimet) {
    if (tila.haetaan) return;
    const nyt = Date.now(), tunnit = tila.asetukset.tunnit;
    const vanhat = Object.assign({}, tila.yhtiot);
    const haettavat = (nimet || HAETTAVAT).filter(mukana).filter(n => {
      const y = vanhat[n];
      return !(n === "TonyBet" && y && y.tila === "ok" && y.tunnit === tunnit && nyt - y.haettu < TONYBET_VALI);
    });
    tila.haetaan = true;
    elementti("varmat-hae").disabled = true;
    for (const nimi of haettavat) tila.yhtiot[nimi] = { tila: "haetaan", rivit: [], virheet: [] };
    naytaTila();
    try {
      await haeKaikki(haettavat, Object.assign({ paaKambi: paaKambi() }, tila.asetukset), nyt, haeTiedot, (nimi, tulos, virhe) => {
        const vanha = vanhat[nimi];
        // Epäonnistunut haku ei hävitä vielä tuoreita hintoja
        if (!tulos && vanha && vanha.rivit.length && nyt - vanha.haettu < VANHA_IKA) tila.yhtiot[nimi] = Object.assign({}, vanha, { tila: "ok", virheet: ["uusi haku, " + virhe.message] });
        else tila.yhtiot[nimi] = tulos ? Object.assign({ tila: "ok", haettu: nyt, tunnit }, tulos) : { tila: "virhe", rivit: [], haettu: nyt, virheet: [virhe.message] };
        naytaTila();
      });
      if (!nimet || !tila.haettu) tila.haettu = nyt;
    } finally {
      tila.haetaan = false;
      elementti("varmat-hae").disabled = false;
    }
    naytaTulokset();
    if (!elementti("varmat-hakutulos").contains(document.activeElement)) naytaHaku();
  }

  // Kirjanmerkki ja sivu tulkitsevat ottelulistan samalla funktiolla
  const kirjanmerkinKoodi = pohja => pohja.replace("__POIMI_VOITTAJAT__", () => poimiVoittajat.toString());

  async function naytaKirjanmerkkiohje() {
    let linkki = "Kirjanmerkin lataus epäonnistui.";
    try {
      const vastaus = await fetch("varmat_kirjanmerkki.js?v=2", { cache: "no-store" });
      if (vastaus.ok) linkki = `<a class="kirjanmerkki" href="javascript:${encodeURIComponent(kirjanmerkinKoodi(await vastaus.text()))}" title="Raahaa kirjanmerkkipalkkiin">Varmat → Vetovihje</a>`;
    } catch (virhe) { /* linkki jää virheilmoitukseksi */ }
    elementti("varmat-kirjanmerkki").innerHTML = linkki;
  }

  function kytke() {
    const muisti = lueJson(ASETUKSET_AVAIN, {});
    for (const nimi of Object.keys(OLETUKSET)) if (nimi in muisti) tila.asetukset[nimi] = muisti[nimi];
    tila.asetukset.pois = (Array.isArray(muisti.pois) ? muisti.pois : []).filter(n => YHTIOT.includes(n));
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
      const uusi = type === "checkbox" ? checked : lueLuku(value);
      if ((name === "panos" && !(uusi > 0)) || (["minVoitto", "minKerroin"].includes(name) && !(uusi !== null && uusi >= 0))) {
        e.target.value = String(tila.asetukset[name]).replace(".", ",");
        return;
      }
      tila.asetukset[name] = uusi;
      kirjoitaMuisti(ASETUKSET_AVAIN, JSON.stringify(tila.asetukset));
      if (name === "tunnit") paivita(); else naytaTulokset();
    });
    elementti("varmat-yhtiolista").addEventListener("change", e => {
      const nimi = e.target.dataset.yhtio;
      tila.asetukset.pois = tila.asetukset.pois.filter(n => n !== nimi).concat(e.target.checked ? [] : [nimi]);
      kirjoitaMuisti(ASETUKSET_AVAIN, JSON.stringify(tila.asetukset));
      const puuttuu = n => n && HAETTAVAT.includes(n) && !(tila.yhtiot[n] && tila.yhtiot[n].haettu);
      // Kun Paf poistetaan, seuraava Kambi-yhtiö tarvitsee kaikki lajit
      const paa = paaKambi();
      const haettavat = [...new Set([e.target.checked && puuttuu(nimi) ? nimi : null, KAMBI_YHTIOT[nimi] && paa && !(tila.yhtiot[paa] || {}).kaikkiLajit ? paa : null])].filter(Boolean);
      if (haettavat.length && !tila.haetaan) paivita(haettavat);
      else naytaTulokset();
      naytaHaku();
    });
    elementti("varmat-yhtiolista").addEventListener("click", async e => {
      const y = tila.yhtiot[e.target.dataset.nayte];
      if (!y) return;
      try {
        await navigator.clipboard.writeText(JSON.stringify(Object.assign({ yhtio: e.target.dataset.nayte }, y.nayte)));
        e.target.textContent = "Kopioitu";
      } catch (virhe) {
        e.target.textContent = "Kopiointi ei onnistunut";
      }
    });
    Object.assign(tila.odds, { valitut: ["icehockey_nhl", "basketball_nba"] }, lueJson(ODDS_AVAIN, {}));
    const tallennaOdds = () => kirjoitaMuisti(ODDS_AVAIN, JSON.stringify({ avain: tila.odds.avain, valitut: tila.odds.valitut }));
    elementti("varmat-odds").addEventListener("toggle", e => { if (e.target.open && tila.odds.avain && !tila.odds.sarjat) haeOddsSarjat(); });
    elementti("varmat-odds-tallenna").addEventListener("click", () => {
      const avain = elementti("varmat-odds-avain").value.trim();
      if (!/^[0-9a-z]{20,64}$/i.test(avain)) { elementti("varmat-odds-viesti").textContent = "Teksti ei näytä The Odds API:n avaimelta."; return; }
      tila.odds.avain = avain;
      elementti("varmat-odds-avain").value = "";
      tallennaOdds();
      haeOddsSarjat();
    });
    elementti("varmat-odds-poista").addEventListener("click", () => {
      Object.assign(tila.odds, { avain: "", sarjat: null, jaljella: null });
      tallennaOdds();
      elementti("varmat-odds-viesti").textContent = "Avain poistettu tästä selaimesta.";
      naytaOdds();
    });
    elementti("varmat-odds-sarjat").addEventListener("change", e => {
      tila.odds.valitut = tila.odds.valitut.filter(k => k !== e.target.value).concat(e.target.checked ? [e.target.value] : []);
      tallennaOdds();
      const arvo = e.target.value;
      naytaOdds();
      elementti("varmat-odds-sarjat").querySelector(`[value="${arvo}"]`)?.focus();
    });
    elementti("varmat-odds-hae").addEventListener("click", haeOddsKertoimet);
    naytaOdds();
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
        // Listat muistiin myös silloin, kun kertoimia ei tunnistettu: tuki voidaan lisätä sivulle myöhemmin
        const vanhat = lueJson(EPICBET_LISTAT, []);
        const uusia = liitos.listat.filter(l => !vanhat.some(v => v.osoite === l.osoite));
        if (uusia.length) kirjoitaMuisti(EPICBET_LISTAT, JSON.stringify([...uusia, ...vanhat].slice(0, EPICBET_LISTOJA)));
        if (!liitos.rivit.length) {
          viesti.textContent = liitos.nayte
            ? "Kirjanmerkki ei tunnistanut sivun kertoimia. Teksti sisältää näytteen sivun tiedoista: lähetä se kehittäjälle, niin tuki voidaan lisätä."
            : "Tekstissä ei ole tulevien otteluiden kertoimia." + (liitos.ohitetut.length ? " Ohitetut markkinat: " + liitos.ohitetut.join("; ") : "");
          return;
        }
        // Uusi liitos korvaa saman yhtiön samat ottelut, muut liitokset (toinen laji) säilyvät
        const avain = r => r.yhtio + "|" + r.nimet.map(vertailunimi).join("|") + "|" + r.alkaa;
        const uudet = new Set(liitos.rivit.map(avain));
        tila.liitetyt = [...tila.liitetyt.filter(r => r.lahde || !uudet.has(avain(r))), ...liitos.rivit];
        naytaTulokset();
        naytaHaku();
        const yhteisia = tila.kohteet.filter(k => liitos.yhtio in k.hinnat && Object.keys(k.hinnat).length > 1).length;
        viesti.textContent = liitos.yhtio + ": liitetty " + liitos.rivit.length + " ottelua. Muiltakin yhtiöiltä löytyi " + yhteisia + " ottelua." +
          (uusia.length ? " Sivu hakee nämä listat jatkossa itse." : "");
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

  return { LAJIT, HAETTAVAT, EPAILY_RAJA, kambiRivit, veikkausRivit, tonybetRivit, oddsApiRivit, poimiVoittajat, kirjanmerkinKoodi, samaNimi, suunta, ryhmittele, analysoi, vaadittuKerroin, panokset, lajittele, jaaVoitonMukaan, lueLiitos, haeYhtio, haeKaikki };
})();
