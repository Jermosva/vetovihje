/* Kertoimet -> Vetovihje -kirjanmerkki.
   www.coolbet.com: hakee Liigan ja NHL:n otteluiden pelaajavetojen kertoimet samasta osoitteesta (ei evästeitä
   eikä tokeneita), kopioi ne leikepöydälle JSON-muodossa ja näyttää ilmoituksen. NHL:n kategorianumero
   luetaan sivun omista hauista, kun NHL-sivu on avattu, ja muistetaan selaimessa (vain numero).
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

  /* Markkinan nimi -> Vetovihjeen vetotyyppi. Koko nimen on täsmättävä, kun vedon oma pelaaja on poistettu
     alusta: muu sana (erä, varsinainen peliaika) tarkoittaa eri vetoa. Raja 0.5 = 1+, 1.5 = 2+.
     Kokonaisluku voi palauttaa panoksen, joten se ohitetaan. Laukauksista kelpaa vain nimi, joka kertoo laukauksen
     menneen maalia kohti. */
  const TYYPPI = { maalit: "maalit", syottopisteet: "syotot", pisteet: "pisteet", ylivoimapisteet: "yvpisteet" };
  const vetotyyppi = (markkina, pelaaja) => {
    let nimi = siisti(markkina);
    const alku = siisti(pelaaja) + " ";
    if (nimi.startsWith(alku)) nimi = nimi.slice(alku.length);
    if (nimi === "tekee ei tee maalia") return "maalit_1";
    const osuma = nimi.match(/^(?:pelaajan )?(maalit|syottopisteet|pisteet|ylivoimapisteet|laukaukset (?:maalia (?:kohti|kohden)|kohti maalia|maaliin)) yli alle (\d+)\.5$/);
    return osuma ? (TYYPPI[osuma[1]] || "laukaukset") + "_" + (Number(osuma[2]) + 1) : null;
  };
  /* Yli/kyllä-puoli vai alle/ei-puoli */
  const puoli = avain => /^(over|yes|kyll)/i.test(avain || "") ? "yli"
    : /^(under|no|ei)/i.test(avain || "") ? "alle" : null;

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
    const ottelut = await haeOttelut(LIIGA, 6);

    /* NHL: aiemmin löydetty kategoria tai ne, joita avattu sivu on hakenut. Vain NHL-joukkueiden lista kelpaa. */
    let nhl = null;
    let muistettu = null;
    try { muistettu = Number(localStorage.getItem(NHL_AVAIN)) || null; } catch (virhe) { /* muisti ei käytössä */ }
    const ehdokkaat = [muistettu, ...sivunNumerot(/[?&]categoryId=(\d+)/)].filter(n => n && n !== LIIGA);
    for (const kategoria of [...new Set(ehdokkaat)].slice(0, 5)) {
      let lista = [];
      for (const raja of [20, 6]) {
        try { lista = await haeOttelut(kategoria, raja); break; } catch (virhe) { /* pienempi raja */ }
      }
      if (!lista.some(o => NHL_TUNNUSNIMET.test(siisti(o.home_team_name) + "|" + siisti(o.away_team_name)))) continue;
      nhl = lista.filter(o => new Date(o.match_start) - Date.now() < NHL_TUNNIT * 3600000);
      try { localStorage.setItem(NHL_AVAIN, String(kategoria)); } catch (virhe) { /* haetaan sivulta ensi kerralla */ }
      break;
    }
    ottelut.push(...(nhl || []));

    const tulos = { yhtio: "Coolbet", haettu: new Date().toISOString(), ottelut: [] };
    const ohitetut = new Set();
    let pelaajia = 0;

    for (const ottelu of ottelut) {
      const sivuvedot = await haku("/s/sbgate/sports/fo-market/sidebets?country=FI&language=fi" +
        "&layout=EUROPEAN&limit=200&matchId=" + ottelu.id + "&matchStatus=OPEN");
      const vaihtoehdot = [];      /* {markkina, vaihtoehto, nimi, tyyppi, puoli} */
      for (const ryhma of sivuvedot.markets || []) {
        for (const markkina of ryhma.markets || []) {
          const nimi = markkina.player_names && markkina.player_names[0];
          if (!nimi) continue;
          const markkinanNimi = markkina.market_type_name || ryhma.name || "";
          const tyyppi = vetotyyppi(markkinanNimi, nimi);
          if (!tyyppi) ohitetut.add(markkinanNimi);
          if (!/^(maalit|syotot|pisteet)_[123]$|^laukaukset_[1-7]$|^yvpisteet_[12]$/.test(tyyppi || "")) continue;
          for (const v of markkina.outcomes || []) {
            const p = puoli(v.result_key);
            if (p) vaihtoehdot.push({ markkina: markkina.id, vaihtoehto: String(v.id), nimi, tyyppi, puoli: p });
          }
        }
      }

      /* Kertoimet: POST samaan osoitteeseen, avaimet ovat vaihtoehtojen id:itä */
      const markkinat = [...new Set(vaihtoehdot.map(v => v.markkina))];
      const hinnat = {};
      for (let i = 0; i < markkinat.length; i += ERA) {
        const vastaus = await fetch("/s/sb-odds/odds/current/fo", {
          method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ where: { market_id: { in: markkinat.slice(i, i + ERA) } } }),
        });
        if (!vastaus.ok) throw new Error("kertoimet: HTTP " + vastaus.status);
        const data = await vastaus.json();
        for (const [id, arvo] of Object.entries(data || {})) {
          const suljettu = /suspend|closed|disabled/i.test(String(arvo && arvo.status));
          /* Sivu näyttää kertoimen kahdella desimaalilla: pyöristys lähimpään */
          if (arvo && arvo.value > 1 && !suljettu) hinnat[id] = Math.round(arvo.value * 100) / 100;
        }
      }

      /* Pelaajittain: yli- ja alle-kerroin samaan riviin */
      const rivit = {};
      for (const v of vaihtoehdot) {
        if (!hinnat[v.vaihtoehto]) continue;
        const avain = v.nimi + "|" + v.tyyppi;
        rivit[avain] = rivit[avain] || { nimi: v.nimi, tyyppi: v.tyyppi, yli: null, alle: null };
        rivit[avain][v.puoli] = hinnat[v.vaihtoehto];
      }
      const pelaajat = Object.values(rivit).filter(r => r.yli);
      pelaajia += new Set(pelaajat.map(r => r.nimi)).size;
      tulos.ottelut.push({ koti: ottelu.home_team_name, vieras: ottelu.away_team_name,
                           alkaa: ottelu.match_start, pelaajat });
    }

    /* Tunnistamattomat nimet mukaan, jotta sivu voi näyttää ne */
    tulos.ohitetut = [...ohitetut].slice(0, 40);
    await navigator.clipboard.writeText(JSON.stringify(tulos));
    const nhlTieto = nhl ? "" : " NHL puuttuu: avaa Coolbetin NHL-sivu ja paina uudelleen.";
    /* Näkyviin, jotta tavallisen markkinan nimenmuutos huomataan */
    if (ohitetut.size) console.warn("Coolbetin ohitetut markkinat:", [...ohitetut].join("; "));
    ilmoita(pelaajia > 0
      ? "Kopioitu " + pelaajia + " pelaajaa. Liitä Vetovihjeen Kertoimet-osioon." +
        (ohitetut.size ? " Ohitettuja markkinoita " + ohitetut.size + " (nimet konsolissa)." : "") + nhlTieto
      : ohitetut.size
        ? "Yhtään tuttua pelaajamarkkinaa ei löytynyt. Ohitetut: " + [...ohitetut].slice(0, 3).join("; ")
        : "Pelaajavetoja ei vielä ole (ne ilmestyvät ottelupäivänä)." + nhlTieto, pelaajia === 0);
  } catch (virhe) {
    ilmoita("Coolbet-kertoimien haku epäonnistui: " + virhe.message, true);
  }
})();
