/* Varmat -> Vetovihje -kirjanmerkki (epicbet.com ja coolbet.com).
   Lukee ottelun voittajan kertoimet siltä ottelulistalta, jonka käyttäjä on itse avannut: hakee uudelleen samat osoitteet,
   jotka sivu on jo hakenut, ja kopioi hinnat leikepöydälle. Ei lue eikä kopioi evästeitä, tokeneita tai tilin tietoja.
   EpicBetistä mukaan tulevat myös ottelulistojen osoitteet, jotta Varmat-sivu voi hakea ne jatkossa itse.
   Jos voittajavetoa ei tunnisteta, mukaan kopioidaan näyte yhden ottelun julkisista tiedoista, jotta tuki voidaan lisätä.
   Ottelulistan tulkinta (poimiVoittajat) on varmat.js:ssä: sivu lisää sen tähän, kun se tekee kirjanmerkin linkin.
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

  const poimiVoittajat = __POIMI_VOITTAJAT__;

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

    const vastaukset = [];
    for (const osoite of osoitteet) {
      const vastaus = await fetch(osoite, { credentials: "same-origin" });
      if (vastaus.ok) vastaukset.push(await vastaus.json());
    }
    const { ottelut, vedot, ohitetut } = poimiVoittajat(vastaukset, Date.now());

    /* Hinnat: samat kertoimien haut, joita sivut itse käyttävät */
    const hinnat = {};
    const lisaa = (id, arvo, tila) => {
      if (Number(arvo) > 1 && !/suspend|closed|disabled/i.test(String(tila))) hinnat[String(id)] = Math.round(Number(arvo) * 100) / 100;
    };
    for (let i = 0; i < vedot.length; i += ERA) {
      const idt = vedot.slice(i, i + ERA).map(v => v.markkina);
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

    const kohteet = vedot.map(v => ({ koti: v.koti, vieras: v.vieras, alkaa: v.alkaa, sarja: v.sarja,
      k1: hinnat[String(v.puolet[0])] || null, k2: hinnat[String(v.puolet[1])] || null })).filter(k => k.k1 && k.k2);
    const tulos = { yhtio: EPIC ? "EpicBet" : "Coolbet", tyyppi: "varmat", haettu: new Date().toISOString(),
                    sivu: location.pathname, kohteet, ohitetut,
                    listat: EPIC ? osoitteet.map(o => new URL(o)).map(u => u.pathname + u.search) : [] };
    if (!kohteet.length) {
      tulos.nayte = { ottelu: ottelut.length ? JSON.stringify(ottelut[0]).slice(0, 4000) : null, otteluita: ottelut.length, vetoja: vedot.length,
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
