/* Coolbet -> Vetovihje -kirjanmerkki.
   Toimii vain osoitteessa www.coolbet.com: hakee Liigan otteluiden pelaajavetojen kertoimet samasta
   osoitteesta (ei evästeitä eikä tokeneita), kopioi ne leikepöydälle JSON-muodossa ja näyttää
   ilmoituksen. Tulos liitetään Vetovihjeen kohtaan "Liitä Coolbet-kertoimet".
   Vetovihje-sivu rakentaa kirjanmerkkilinkin tästä tiedostosta. Vain kauttaviiva-tähti-kommentteja,
   koska selain voi poistaa rivinvaihdot kirjanmerkin koodista. */
(async () => {
  const LIIGA = 18747;      /* Coolbetin kategoria: Liiga */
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

  if (location.hostname !== "www.coolbet.com") {
    ilmoita("Avaa ensin www.coolbet.com ja paina kirjanmerkkiä siellä.", true);
    return;
  }

  /* Pienet kirjaimet ilman ääkkösiä ja välimerkkejä, desimaalipiste säilyy: "Syöttöpisteet Yli/Alle 0,5"
     -> "syottopisteet yli alle 0.5" */
  const siisti = teksti => (teksti || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/(\d),(\d)/g, "$1.$2").replace(/\.(?!\d)/g, " ").replace(/[^a-z0-9.]+/g, " ").trim();

  /* Markkinan nimi -> Vetovihjeen vetotyyppi. Koko nimen on täsmättävä, kun vedon oma pelaaja on poistettu
     alusta: muu sana (ylivoima, erä, varsinainen peliaika) tarkoittaa eri vetoa. Raja 0.5 = 1+, 1.5 = 2+.
     Kokonaisluku voi palauttaa panoksen, joten se ohitetaan. */
  const TYYPPI = { maalit: "maalit", syottopisteet: "syotot", pisteet: "pisteet" };
  const vetotyyppi = (markkina, pelaaja) => {
    let nimi = siisti(markkina);
    const alku = siisti(pelaaja) + " ";
    if (nimi.startsWith(alku)) nimi = nimi.slice(alku.length);
    if (nimi === "tekee ei tee maalia") return "maalit_1";
    const osuma = nimi.match(/^(?:pelaajan )?(maalit|syottopisteet|pisteet) yli alle (\d+)\.5$/);
    return osuma ? TYYPPI[osuma[1]] + "_" + (Number(osuma[2]) + 1) : null;
  };
  const TYYPIT = ["maalit_1", "maalit_2", "syotot_1", "syotot_2", "pisteet_1", "pisteet_2"];
  /* Yli/kyllä-puoli vai alle/ei-puoli */
  const puoli = avain => /^(over|yes|kyll)/i.test(avain || "") ? "yli"
    : /^(under|no|ei)/i.test(avain || "") ? "alle" : null;

  try {
    const haku = async osoite => {
      const vastaus = await fetch(osoite, { credentials: "same-origin" });
      if (!vastaus.ok) throw new Error(osoite.split("?")[0] + ": HTTP " + vastaus.status);
      return vastaus.json();
    };
    const lista = await haku("/s/sbgate/sports/fo-category/?categoryId=" + LIIGA +
      "&country=FI&isMobile=0&language=fi&layout=EUROPEAN&limit=6&matchTypeFilter=all");
    const ottelut = (lista.categories && lista.categories[0] && lista.categories[0].matches) || [];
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
          if (!TYYPIT.includes(tyyppi)) continue;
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

    await navigator.clipboard.writeText(JSON.stringify(tulos));
    /* Näkyviin, jotta tavallisen markkinan nimenmuutos huomataan */
    if (ohitetut.size) console.warn("Coolbetin ohitetut markkinat:", [...ohitetut].join("; "));
    ilmoita(pelaajia > 0
      ? "Kopioitu " + pelaajia + " pelaajaa. Liitä Vetovihjeen kohtaan \"Liitä Coolbet-kertoimet\"." +
        (ohitetut.size ? " Ohitettuja markkinoita " + ohitetut.size + " (nimet konsolissa)." : "")
      : ohitetut.size
        ? "Yhtään tuttua pelaajamarkkinaa ei löytynyt. Ohitetut: " + [...ohitetut].slice(0, 3).join("; ")
        : "Liigan pelaajavetoja ei vielä ole (ne ilmestyvät ottelupäivänä).", pelaajia === 0);
  } catch (virhe) {
    ilmoita("Coolbet-kertoimien haku epäonnistui: " + virhe.message, true);
  }
})();
