/* Varmat -> Vetovihje -kirjanmerkki (epicbet.com ja coolbet.com).
   Lukee ottelun voittajan kertoimet siltä ottelulistalta, jonka käyttäjä on itse avannut: hakee uudelleen samat osoitteet,
   jotka sivu on jo hakenut, ja kopioi hinnat leikepöydälle. Ei lue eikä kopioi evästeitä, tokeneita tai tilin tietoja.
   Sivujen tietomuotoa ei ole julkaistu, joten kentät etsitään nimen perusteella. Jos voittajavetoa ei tunnisteta, mukaan
   kopioidaan näyte yhden ottelun julkisista tiedoista, jotta tuki voidaan lisätä.
   Vain kauttaviiva-tähti-kommentteja, koska selain voi poistaa rivinvaihdot kirjanmerkin koodista. */
(async () => {
  const EPIC = /(^|\.)epicbet\.com$/.test(location.hostname);
  const COOL = /(^|\.)coolbet\.com$/.test(location.hostname);
  const LISTOJA = 8;        /* näin monta viimeisintä ottelulistan hakua */
  const ERA = 50;           /* kertoimet enintään näin monelle markkinalle kerrallaan */

  const ilmoita = (teksti, virhe) => {
    const laatikko = document.createElement("div");
    laatikko.textContent = teksti;
    Object.assign(laatikko.style, {
      position: "fixed", top: "12px", left: "50%", transform: "translateX(-50%)", zIndex: 2147483647,
      background: virhe ? "#c0392b" : "#2d6a17", color: "white", padding: "10px 16px",
      borderRadius: "8px", font: "15px system-ui, sans-serif", boxShadow: "0 2px 8px rgba(0,0,0,.4)",
    });
    document.body.appendChild(laatikko);
    setTimeout(() => laatikko.remove(), 7000);
  };
  if (!EPIC && !COOL) {
    ilmoita("Avaa ensin epicbet.com tai www.coolbet.com ja paina kirjanmerkkiä siellä.", true);
    return;
  }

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
    return a && b && a !== b ? [a, b] : null;
  };

  try {
    const osoitteet = [...new Set(performance.getEntriesByType("resource").map(h => h.name))].filter(osoite => {
      try {
        const u = new URL(osoite);
        return u.origin === location.origin && (EPIC ? /\/match\.getFo/ : /\/fo-category/).test(u.pathname);
      } catch (virhe) { return false; }
    }).reverse().slice(0, LISTOJA);
    if (!osoitteet.length) {
      ilmoita("Ottelulistaa ei löytynyt. Avaa yhden lajin ottelulista, päivitä sivu (F5) ja paina kirjanmerkkiä uudelleen.", true);
      return;
    }

    const ottelut = new Map();
    for (const osoite of osoitteet) {
      const vastaus = await fetch(osoite, { credentials: "same-origin" });
      if (!vastaus.ok) continue;
      for (const m of etsi(await vastaus.json(), x => koti(x) && vieras(x))) if (!ottelut.has(m.id)) ottelut.set(m.id, m);
    }

    const ohitetut = new Set();
    const vedot = [];
    for (const m of ottelut.values()) {
      const alkaa = lue(m, "startDate", "match_start", "startTime", "matchStart");
      if (!(Date.parse(alkaa) > Date.now())) continue;
      for (const mk of etsi(Object.values(m), x => Array.isArray(x.outcomes))) {
        if (mk.outcomes.length !== 2 || Number(lue(mk, "line", "raw_line", "rawLine") || 0) !== 0) continue;
        const nimi = siisti(markkinanNimi(mk));
        const pari = puolet(m, mk);
        if (!pari || EI_KELPAA.test(nimi) || !KELPAA.test(nimi)) { ohitetut.add(markkinanNimi(mk) || "nimetön"); continue; }
        vedot.push({ m, mk, pari, alkaa });
        break;
      }
    }

    /* Hinnat: samat kertoimien haut, joita sivut itse käyttävät */
    const hinnat = {};
    const lisaa = (id, arvo, tila) => {
      if (Number(arvo) > 1 && !/suspend|closed|disabled/i.test(String(tila))) hinnat[String(id)] = Math.round(Number(arvo) * 100) / 100;
    };
    for (let i = 0; i < vedot.length; i += ERA) {
      const idt = vedot.slice(i, i + ERA).map(v => v.mk.id);
      if (EPIC) {
        for (const syote of [idt, { marketIds: idt }]) {
          const vastaus = await fetch("/s/core-proxy/public/sport-odds/activeOdds.getPreMatchByMarketIds?input=" +
            encodeURIComponent(JSON.stringify(syote)), { credentials: "same-origin" });
          const data = vastaus.ok ? await vastaus.json() : null;
          const rivit = data && data.result && data.result.data;
          if (!Array.isArray(rivit)) continue;
          for (const r of rivit) if (r.status === "open") lisaa(r.outcomeId, r.value, r.status);
          break;
        }
      } else {
        const vastaus = await fetch("/s/sb-odds/odds/current/fo", { method: "POST", credentials: "same-origin",
          headers: { "Content-Type": "application/json" }, body: JSON.stringify({ where: { market_id: { in: idt } } }) });
        if (!vastaus.ok) throw new Error("kertoimet: HTTP " + vastaus.status);
        for (const [id, r] of Object.entries(await vastaus.json() || {})) lisaa(id, r && r.value, r && r.status);
      }
    }

    const kohteet = vedot.map(({ m, pari, alkaa }) => ({ koti: koti(m), vieras: vieras(m), alkaa,
      sarja: lue(m, "leagueName", "league_name", "categoryName", "category_name") || "",
      k1: hinnat[String(pari[0].id)] || null, k2: hinnat[String(pari[1].id)] || null })).filter(k => k.k1 && k.k2);
    const tulos = { yhtio: EPIC ? "EpicBet" : "Coolbet", tyyppi: "varmat", haettu: new Date().toISOString(),
                    sivu: location.pathname, kohteet, ohitetut: [...ohitetut].slice(0, 20) };
    if (!kohteet.length) {
      const eka = [...ottelut.values()][0];
      tulos.nayte = { ottelu: eka ? JSON.stringify(eka).slice(0, 4000) : null, otteluita: ottelut.size, vetoja: vedot.length,
                      haut: osoitteet.map(o => new URL(o).pathname) };
    }
    await navigator.clipboard.writeText(JSON.stringify(tulos));
    ilmoita(kohteet.length
      ? "Kopioitu " + kohteet.length + " ottelua. Liitä teksti Vetovihjeen Varmat-sivulle."
      : "Voittajan kertoimia ei tunnistettu. Näyte kopioitiin leikepöydälle: lähetä se kehittäjälle.", !kohteet.length);
  } catch (virhe) {
    ilmoita("Haku epäonnistui: " + virhe.message, true);
  }
})();
