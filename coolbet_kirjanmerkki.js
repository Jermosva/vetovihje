/* Kertoimet -> Vetovihje -kirjanmerkki.
   www.coolbet.com: hakee Liigan ja NHL:n otteluiden pelaajavetojen kertoimet samasta osoitteesta (ei evästeitä
   eikä tokeneita), kopioi ne leikepöydälle JSON-muodossa ja näyttää ilmoituksen. NHL:n kategorianumero
   luetaan sivun omista hauista, kun NHL-sivu on avattu, ja muistetaan selaimessa (vain numero).
   Vetojen nimet ja rajat kopioidaan sellaisinaan, ja pelaajat.js tulkitsee ne (kaytaCoolbet). Näin nimen muutos
   korjataan sivulla, eikä kirjanmerkkiä tarvitse asentaa uudelleen.
   epicbet.com: kopioi vain sarjanumerot, joita avattu sivu on itse hakenut. Kertoimet Vetovihje hakee itse.
   Tulos liitetään Vetovihjeen Kertoimet-osioon.
   Vetovihje-sivu rakentaa kirjanmerkkilinkin tästä tiedostosta. Vain kauttaviiva-tähti-kommentteja,
   koska selain voi poistaa rivinvaihdot kirjanmerkin koodista. */
(async () => {
  const LIIGA = 18747;      /* Coolbetin kategoria: Liiga */
  const NHL_AVAIN = "vetovihje_nhl";      /* selaimen muistissa: Coolbetin NHL-kategorian numero */
  /* Joukkueet, joiden nimiä ei ole muissa sarjoissa (sama lista kuin pelaajat.js:ssä) */
  const NHL_TUNNUSNIMET = /maple leafs|canadiens|oilers|golden knights|red wings|blackhawks|avalanche|kraken|sabres|flyers|capitals|predators|hurricanes|blue jackets|flames|sharks/;
  const NHL_TUNNIT = 48;    /* NHL-otteluita on paljon: mukaan vain näin pian alkavat */
  const ERA = 100;          /* kertoimet enintään näin monelle markkinalle kerrallaan */

  const ilmoita = (teksti, virhe) => {
    const laatikko = document.createElement("div");
    laatikko.textContent = teksti;
    Object.assign(laatikko.style, {
      position: "fixed", top: "12px", left: "50%", transform: "translateX(-50%)", zIndex: 2147483647,
      background: virhe ? "#c0392b" : "#2d6a17", color: "white", padding: "10px 16px",
      borderRadius: "8px", font: "15px system-ui, sans-serif", boxShadow: "0 2px 8px rgba(0,0,0,.4)",
    });
    document.body.appendChild(laatikko);
    setTimeout(() => laatikko.remove(), 6000);
  };

  /* Numerot, joita avattu sivu on itse hakenut, uusin ensin */
  const sivunNumerot = lauseke => [...new Set(performance.getEntriesByType("resource").map(haku => {
    let osoite = haku.name;
    try { osoite = decodeURIComponent(osoite); } catch (virhe) { /* osoite sellaisenaan */ }
    return Number((osoite.match(lauseke) || [])[1]);
  }).filter(Boolean).reverse())];

  if (/(^|\.)epicbet\.com$/.test(location.hostname)) {
    const sarjat = sivunNumerot(/"leagueCategoryId":\s*"?(\d+)/).slice(0, 5);
    if (!sarjat.length) {
      ilmoita("Sarjanumeroa ei löytynyt. Avaa NHL:n ottelulista, päivitä sivu (F5) ja paina kirjanmerkkiä uudelleen.", true);
      return;
    }
    try {
      await navigator.clipboard.writeText(JSON.stringify({ yhtio: "EpicBet", sarjat }));
      ilmoita("Sarjanumero kopioitu. Liitä se Vetovihjeen Kertoimet-osioon, kun sarjaksi on valittu NHL.");
    } catch (virhe) {
      ilmoita("Kopiointi epäonnistui: " + virhe.message, true);
    }
    return;
  }
  if (location.hostname !== "www.coolbet.com") {
    ilmoita("Avaa ensin www.coolbet.com tai epicbet.com ja paina kirjanmerkkiä siellä.", true);
    return;
  }

  /* Pienet kirjaimet ilman ääkkösiä ja välimerkkejä, desimaalipiste säilyy: "Syöttöpisteet Yli/Alle 0,5"
     -> "syottopisteet yli alle 0.5" */
  const siisti = teksti => (teksti || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/(\d),(\d)/g, "$1.$2").replace(/\.(?!\d)/g, " ").replace(/[^a-z0-9.]+/g, " ").trim();

  try {
    const haku = async osoite => {
      const vastaus = await fetch(osoite, { credentials: "same-origin" });
      if (!vastaus.ok) throw new Error(osoite.split("?")[0] + ": HTTP " + vastaus.status);
      return vastaus.json();
    };
    const haeOttelut = async (kategoria, raja) => {
      const lista = await haku("/s/sbgate/sports/fo-category/?categoryId=" + kategoria +
        "&country=FI&isMobile=0&language=fi&layout=EUROPEAN&limit=" + raja + "&matchTypeFilter=all");
      return (lista.categories && lista.categories[0] && lista.categories[0].matches) || [];
    };
    /* Suurempi raja ei välttämättä kelpaa rajapinnalle: silloin pienempi */
    const haeLista = async kategoria => {
      try { return await haeOttelut(kategoria, 20); } catch (virhe) { return haeOttelut(kategoria, 6); }
    };
    const ottelut = await haeLista(LIIGA);

    /* NHL: aiemmin löydetty kategoria tai ne, joita avattu sivu on hakenut. Vain NHL-joukkueiden lista kelpaa. */
    let nhl = null;
    let muistettu = null;
    try { muistettu = Number(localStorage.getItem(NHL_AVAIN)) || null; } catch (virhe) { /* muisti ei käytössä */ }
    const ehdokkaat = [muistettu, ...sivunNumerot(/[?&]categoryId=(\d+)/)].filter(n => n && n !== LIIGA);
    for (const kategoria of [...new Set(ehdokkaat)].slice(0, 5)) {
      let lista = [];
      try { lista = await haeLista(kategoria); } catch (virhe) { continue; }
      if (!lista.some(o => NHL_TUNNUSNIMET.test(siisti(o.home_team_name) + "|" + siisti(o.away_team_name)))) continue;
      nhl = lista.filter(o => new Date(o.match_start) - Date.now() < NHL_TUNNIT * 3600000);
      try { localStorage.setItem(NHL_AVAIN, String(kategoria)); } catch (virhe) { /* haetaan sivulta ensi kerralla */ }
      break;
    }
    ottelut.push(...(nhl || []));

    /* markkinat = vetojen nimet. vedot = [pelaaja, nimen numero, raja, [[puoli, kerroin tai null], ...]].
       nayte = Coolbetin vastauksen alku vianetsintään, yksi jokaisesta nimestä */
    const tulos = { yhtio: "Coolbet", versio: 2, haettu: new Date().toISOString(), markkinat: [], ottelut: [],
                    nayte: { markkinat: [], hinta: "", virhe: "" } };
    const pelaajat = new Set();

    for (const ottelu of ottelut) {
      const sivuvedot = await haku("/s/sbgate/sports/fo-market/sidebets?country=FI&language=fi" +
        "&layout=EUROPEAN&limit=200&matchId=" + ottelu.id + "&matchStatus=OPEN");
      const rivit = [];      /* {markkina, rivi, idt} */
      for (const ryhma of sivuvedot.markets || []) {
        for (const markkina of ryhma.markets || []) {
          const nimet = markkina.player_names || [];
          if (!nimet[0]) continue;
          const markkinanNimi = markkina.market_type_name || ryhma.name || "";
          let numero = tulos.markkinat.indexOf(markkinanNimi);
          if (numero < 0) {
            numero = tulos.markkinat.push(markkinanNimi) - 1;
            tulos.nayte.markkinat.push(JSON.stringify(markkina).slice(0, 700));
          }
          if (nimet.length > 1) continue;      /* usean pelaajan veto: ei tiedetä, kenen kerroin on */
          const vaihtoehdot = markkina.outcomes || [];
          const raja = [markkina.line, markkina.raw_line].find(r => r !== null && r !== undefined);
          rivit.push({ markkina: markkina.id, idt: vaihtoehdot.map(v => String(v.id)),
                       rivi: [nimet[0], numero, raja === undefined ? null : raja, vaihtoehdot.map(v => [v.result_key || v.name || "", null])] });
        }
      }

      /* Kertoimet: POST samaan osoitteeseen, avaimet ovat vaihtoehtojen id:itä */
      const markkinat = [...new Set(rivit.map(r => r.markkina))];
      const hinnat = {};
      try {
        for (let i = 0; i < markkinat.length; i += ERA) {
          const vastaus = await fetch("/s/sb-odds/odds/current/fo", {
            method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ where: { market_id: { in: markkinat.slice(i, i + ERA) } } }),
          });
          if (!vastaus.ok) throw new Error("kertoimet: HTTP " + vastaus.status);
          const data = await vastaus.json();
          tulos.nayte.hinta = tulos.nayte.hinta || JSON.stringify(data).slice(0, 300);
          for (const [id, arvo] of Object.entries(data || {})) {
            const suljettu = /suspend|closed|disabled/i.test(String(arvo && arvo.status));
            /* Sivu näyttää kertoimen kahdella desimaalilla: pyöristys lähimpään */
            if (arvo && arvo.value > 1 && !suljettu) hinnat[id] = Math.round(arvo.value * 100) / 100;
          }
        }
      } catch (virhe) {
        tulos.nayte.virhe = virhe.message;      /* muut ottelut haetaan silti */
      }

      const vedot = [];
      for (const r of rivit) {
        r.idt.forEach((id, i) => { r.rivi[3][i][1] = hinnat[id] || null; });
        if (!r.rivi[3].some(v => v[1])) continue;
        vedot.push(r.rivi);
        pelaajat.add(r.rivi[0]);
      }
      tulos.ottelut.push({ koti: ottelu.home_team_name, vieras: ottelu.away_team_name, alkaa: ottelu.match_start, vedot });
    }

    await navigator.clipboard.writeText(JSON.stringify(tulos));
    const nhlTieto = nhl ? "" : " NHL puuttuu: avaa Coolbetin NHL-sivu ja paina uudelleen.";
    ilmoita(pelaajat.size
      ? "Kopioitu " + pelaajat.size + " pelaajan kertoimet. Liitä ne Vetovihjeeseen: Pelaajat, Kertoimet." + nhlTieto
      : tulos.markkinat.length
        ? "Pelaajavetoja löytyi, mutta kertoimia ei. Liitä teksti silti Vetovihjeeseen, niin näet syyn."
        : "Pelaajavetoja ei vielä ole (ne ilmestyvät ottelupäivänä)." + nhlTieto, !pelaajat.size);
  } catch (virhe) {
    ilmoita("Coolbet-kertoimien haku epäonnistui: " + virhe.message, true);
  }
})();
