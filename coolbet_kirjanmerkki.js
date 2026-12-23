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

  /* Vetotyypin nimi -> Vetovihjeen vetotyyppi. Raja 0.5 = 1+, 1.5 = 2+. Kokonaisluku voi palauttaa
     panoksen, joten se ohitetaan. */
  const vetotyyppi = nimi => {
    const raja = Number((nimi.match(/(\d+(?:\.\d+)?)\s*$/) || [])[1]);
    const plus = raja % 1 === 0.5 ? raja + 0.5 : null;
    if (/Tekee\s*\/\s*Ei tee maalia/i.test(nimi)) return "maalit_1";
    if (/Syöttöpisteet Yli\/Alle/i.test(nimi) && plus) return "syotot_" + plus;
    if (/Pisteet Yli\/Alle/i.test(nimi) && plus) return "pisteet_" + plus;
    if (/Maalit Yli\/Alle/i.test(nimi) && plus) return "maalit_" + plus;
    return null;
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
    let pelaajia = 0;

    for (const ottelu of ottelut) {
      const sivuvedot = await haku("/s/sbgate/sports/fo-market/sidebets?country=FI&language=fi" +
        "&layout=EUROPEAN&limit=200&matchId=" + ottelu.id + "&matchStatus=OPEN");
      const vaihtoehdot = [];      /* {markkina, vaihtoehto, nimi, tyyppi, puoli} */
      for (const ryhma of sivuvedot.markets || []) {
        for (const markkina of ryhma.markets || []) {
          const tyyppi = vetotyyppi(markkina.market_type_name || ryhma.name || "");
          const nimi = markkina.player_names && markkina.player_names[0];
          if (!tyyppi || !TYYPIT.includes(tyyppi) || !nimi) continue;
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
    ilmoita(pelaajia > 0
      ? "Kopioitu " + pelaajia + " pelaajaa. Liitä Vetovihjeen kohtaan \"Liitä Coolbet-kertoimet\"."
      : "Liigan pelaajavetoja ei vielä ole (ne ilmestyvät ottelupäivänä).", pelaajia === 0);
  } catch (virhe) {
    ilmoita("Coolbet-kertoimien haku epäonnistui: " + virhe.message, true);
  }
})();
