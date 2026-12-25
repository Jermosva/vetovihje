// Kirjanpito haetaan suoraan GitHubista: sivu näyttää aina uusimman version
const OSOITE = "https://raw.githubusercontent.com/Jermosva/vetovihje/main/kirjanpito.json";
const VARJO_OSOITE = "https://raw.githubusercontent.com/Jermosva/vetovihje/main/varjo.json";

// Vedon tila -> merkki
const MERKIT = {
  "osui": "✅",
  "ei osunut": "❌",
  "mitätöity": "↩️",
  "avoin": "⏳",
  "tarkista": "❓",
};

// Päivän tila -> merkki
const PAIVAN_MERKIT = {
  "plussa": "✅",
  "miinus": "❌",
  "tasan": "➖",
  "kesken": "⏳",
};

// Selitys piiloon "Mitä tämä tarkoittaa?" -linkin taakse, ettei se vie tilaa.
// valkoinen = tummalla taustalla oleva selitys. Käytetään myös pelaajat.js:ssä.
function ohje(html, valkoinen) {
  return `<details class="ohje${valkoinen ? " valkoinen" : ""}">
    <summary>ⓘ Mitä tämä tarkoittaa?</summary>
    <div>${html}</div>
  </details>`;
}

// Avattava tilastokortti: otsikko ja tiivis yhteenveto näkyvät aina, sisältö painamalla.
// Käytetään myös pelaajat.js:ssä.
function avattavaKortti(otsikko, info, sisalto, auki) {
  return `
    <details class="erittely-kortti avattava"${auki ? " open" : ""}>
      <summary>
        <span class="avattava-otsikko">${otsikko}</span>
        <span class="avattava-info">${info || ""}</span>
      </summary>
      ${sisalto}
    </details>`;
}

const PAIVIA_NAKYVISSA = 14;   // Vedot-välilehdellä uusimmat päivät, vanhemmat napin takana
let kaikkiPaivat = false;      // true = näytetään myös vanhemmat päivät
let naytetytVedot = [];        // muistissa, jotta lista voidaan piirtää uudelleen napista
let ratkaistutAuki = true;     // Ratkaistut vedot ovat omassa osassaan, joten lista on oletuksena auki

// Muuttaa luvun euroiksi: 11.6 -> "+11,60 €"
function euro(luku) {
  const etumerkki = luku > 0 ? "+" : "";
  // toFixed(2) = kaksi desimaalia, replace vaihtaa pisteen pilkuksi
  return etumerkki + luku.toFixed(2).replace(".", ",") + " €";
}

// Muuttaa luvun prosenteiksi: 3.14 -> "+3,1 %"
function prosentti(luku) {
  const etumerkki = luku > 0 ? "+" : "";
  return etumerkki + luku.toFixed(1).replace(".", ",") + " %";
}

function naytaYhteenveto(vedot) {
  let saldo = 0;
  let ratkaistut = 0;
  let osuneet = 0;
  let odottaa = 0;

  for (const veto of vedot) {
    if ("voitto" in veto) {
      saldo += veto.voitto;
      ratkaistut += 1;
      if (veto.tila === "osui") {
        osuneet += 1;
      }
    } else {
      odottaa += 1;
    }
  }

  // Math.round pyöristää kokonaisluvuksi. Nollalla ei voi jakaa, joten tarkistetaan ensin.
  const osumaprosentti = ratkaistut > 0 ? Math.round(osuneet / ratkaistut * 100) : 0;
  const saldonLuokka = saldo >= 0 ? "plus" : "miinus";

  // innerHTML = korvataan elementin sisältö tällä HTML:llä
  document.getElementById("yhteenveto").innerHTML = `
    <div class="laatikko">
      <span>Saldo</span>
      <strong class="${saldonLuokka}">${euro(saldo)}</strong>
      <small>10 € per veto</small>
    </div>
    <div class="laatikko">
      <span>Osumat</span>
      <strong>${osumaprosentti} %</strong>
      <small>${osuneet} / ${ratkaistut} vetoa</small>
    </div>
    <div class="laatikko">
      <span>Odottaa</span>
      <strong>${odottaa}</strong>
      <small>vetoa auki</small>
    </div>
  `;
}

// Yksi ratkaistu veto listan rivinä
function vetoRivi(veto) {
  const sarja = veto.sarja ? "[" + veto.sarja + "] " : "";
  const voitto = "voitto" in veto ? euro(veto.voitto) : "";
  const clv = "clv" in veto ? " · CLV " + prosentti(veto.clv) : "";
  // Mallin odotetut maalit (vain vedoissa, joissa malli osasi arvioida ottelun)
  const odotetut = veto.odotetut
    ? `<div class="tiedot">Odotetut maalit (60 min) ${veto.odotetut[0].toFixed(2).replace(".", ",")} – ${veto.odotetut[1].toFixed(2).replace(".", ",")}</div>`
    : "";

  return `
    <li>
      <span class="merkki">${MERKIT[veto.tila] || ""}</span>
      <div>
        <div class="ottelu">${sarja}${veto.ottelu}</div>
        <div class="tiedot">${vedonNimi(veto)} · kerroin ${String(veto.kerroin).replace(".", ",")} (${veto.yhtio}) · value ${prosentti(veto.value)}${clv}</div>
        ${odotetut}
      </div>
      <span class="voitto">${voitto}</span>
    </li>`;
}

// Veto tavallisella kielellä: "Yli/alle 6.5" + "Under" -> "Alle 6,5 maalia"
function vedonNimi(veto) {
  const raja = String(veto.tyyppi).split(" ").pop().replace(".", ",");
  if (veto.tyyppi.startsWith("Yli/alle")) return `${veto.valinta === "Over" ? "Yli" : "Alle"} ${raja} maalia`;
  if (veto.tyyppi === "1X2") return veto.valinta === "Draw" ? "Tasapeli 60 minuutin jälkeen" : `${veto.valinta} voittaa 60 minuutissa`;
  if (veto.tyyppi === "Voittaja") return `${veto.valinta} voittaa (jatkoaika mukana)`;
  return `${veto.valinta}, ${veto.tyyppi.toLowerCase().replace(".", ",")}`;
}

// Avoin veto korttina kuten pelaajavedot (rengas, miksiTeksti ja suojaa: pelaajat.js)
function avoinKortti(veto) {
  const tunnus = ["joukkue", veto.id, veto.tyyppi, veto.valinta].join("|");       // sama kuin ai_arviot.py: hae_joukkuevedot
  const tn = (1 + veto.value / 100) / veto.kerroin;          // osuma-arvio, jolla value on laskettu
  const pros = luku => Math.round(luku * 100) + " %";
  const aika = veto.alkaa ? new Date(veto.alkaa).toLocaleString("fi-FI",
    { weekday: "short", day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" }) : veto.pvm;
  const lahde = veto.lahde === "Poisson-malli" ? "Oma malli laskee maaliodotuksen joukkueiden peleistä ja vertaa sitä yhtiöiden kertoimiin."
    : "Osuma-arvio tulee muiden yhtiöiden kertoimista. Tämä yhtiö maksaa enemmän kuin muut.";
  return `
    <li class="vetokortti">
      <details>
        <summary>
          ${rengas(tn)}
          <span class="vk-keski"><b>${suojaa(vedonNimi(veto))}</b><span>${suojaa(veto.ottelu)}</span><small>${suojaa(veto.sarja || "")} · ${suojaa(aika)}</small></span>
          <span class="vk-oikea"><b>${veto.kerroin.toFixed(2).replace(".", ",")}</b><small>${suojaa(veto.yhtio)}</small><span class="vihje-value plus">${prosentti(veto.value)}</span>${aiMerkki(tunnus)}</span>
        </summary>
        <div class="vk-miksi">
          ${miksiTeksti(tn, veto.kerroin)}
          ${aiLaatikko(tunnus)}
          <p class="tiedot">${lahde}${veto.malli_tn ? ` Malli ${pros(veto.malli_tn)}` : ""}${veto.markkina_tn ? ` · muut yhtiöt ${pros(veto.markkina_tn)}` : ""}${veto.odotetut
            ? ` · maaliodotus ${veto.odotetut.map(m => m.toFixed(1).replace(".", ",")).join(" – ")}` : ""}</p>
        </div>
      </details>
    </li>`;
}

// Odottavat vedot aina näkyvissä ylhäällä, ensimmäisenä alkava ensin
function naytaOdottavat(vedot) {
  const odottavat = vedot.filter(veto => !("voitto" in veto))
    .sort((a, b) => String(a.alkaa || a.pvm).localeCompare(String(b.alkaa || b.pvm)));

  document.getElementById("odottaa").innerHTML = `
    ${odottavat.length ? `<ul class="vihjelista">${odottavat.map(avoinKortti).join("")}</ul>`
      : `<div class="viestikortti"><b>Ei vetoja juuri nyt.</b> Ohjelma etsii uusia joka päivä noin klo 13.45 ja 22.45. Veto tulee tähän vain,
        jos jonkin yhtiön kerroin on selvästi liian hyvä.</div>`}`;
}

function naytaPaivat(vedot) {
  naytetytVedot = vedot;
  naytaOdottavat(vedot);

  // 1. Ryhmitellään ratkaistut vedot pelipäivän mukaan (odottavat ovat omassa kortissaan)
  const ratkaistut = vedot.filter(veto => "voitto" in veto);
  const paivat = {};
  for (const veto of ratkaistut) {
    // Pelipäivä Suomen aikaa. "sv-SE" antaa päivämäärän muodossa 2026-10-07,
    // joka järjestyy oikein. Jos alkamisaika puuttuu, käytetään kirjauspäivää.
    const paiva = veto.alkaa
      ? new Date(veto.alkaa).toLocaleDateString("sv-SE")
      : veto.pvm;

    if (!(paiva in paivat)) {
      paivat[paiva] = [];
    }
    paivat[paiva].push(veto);
  }

  // 2. Uusin päivä ensin. Oletuksena vain uusimmat päivät, ettei lista ole loputon.
  const kaikki = Object.keys(paivat).sort().reverse();
  const jarjestys = kaikkiPaivat ? kaikki : kaikki.slice(0, PAIVIA_NAKYVISSA);

  let html = "";
  for (const pvm of jarjestys) {
    let saldo = 0;
    let kesken = false;
    let rivit = "";

    // 3. Jokainen päivän veto omaksi rivikseen
    for (const veto of paivat[pvm]) {
      if ("voitto" in veto) {
        saldo += veto.voitto;
      } else {
        kesken = true;
      }
      rivit += vetoRivi(veto);
    }

    // 4. Päivän tila
    let luokka = "kesken";
    if (!kesken) {
      if (saldo > 0) luokka = "plussa";
      else if (saldo < 0) luokka = "miinus";
      else luokka = "tasan";
    }

    // 5. "2026-10-04" -> "4.10.2026"
    const [vuosi, kk, pv] = pvm.split("-");
    const suomeksi = Number(pv) + "." + Number(kk) + "." + vuosi;

    html += `
      <details class="paiva ${luokka}"${luokka === "kesken" ? " open" : ""}>
        <summary>
          <span class="paivan-merkki">${PAIVAN_MERKIT[luokka]}</span>
          <span class="pvm">${suomeksi}</span>
          <span class="paivan-saldo">${kesken ? "kesken" : euro(saldo)}</span>
        </summary>
        <ul>${rivit}</ul>
      </details>`;
  }

  // Nappi vanhemmille päiville
  if (kaikki.length > PAIVIA_NAKYVISSA) {
    html += `
      <div class="lisaa-rivi">
        <button type="button" class="pieni-nappi" id="nayta-vanhemmat">${kaikkiPaivat
          ? "Näytä vain uusimmat " + PAIVIA_NAKYVISSA + " päivää"
          : "Näytä vanhemmat päivät (" + (kaikki.length - PAIVIA_NAKYVISSA) + ")"}</button>
      </div>`;
  }

  // Ratkaistut vedot avattavana osiona: otsikossa määrä, saldo ja ROI
  let saldo = 0;
  let panokset = 0;
  for (const veto of ratkaistut) {
    saldo += veto.voitto;
    panokset += veto.panos;
  }
  const roi = panokset > 0 ? saldo / panokset * 100 : 0;
  const luokka = saldo >= 0 ? "plus" : "miinus";
  document.getElementById("paivat").innerHTML = `
    <details class="vetolista"${ratkaistutAuki ? " open" : ""}>
      <summary>
        <span class="avattava-otsikko">Ratkaistut vedot</span>
        <span class="avattava-info">${ratkaistut.length} vetoa · <span class="${luokka}">${euro(saldo)}</span> · ROI ${prosentti(roi)}</span>
      </summary>
      ${html || `<p class="tiedot tyhja">Ei vielä ratkaistuja vetoja.</p>`}
    </details>`;
}

// Vanhempien päivien nappi (kuuntelija koko listalle, koska lista piirretään uudelleen)
document.getElementById("paivat").addEventListener("click", tapahtuma => {
  if (tapahtuma.target.id !== "nayta-vanhemmat") return;
  kaikkiPaivat = !kaikkiPaivat;
  ratkaistutAuki = true;              // osio pysyy auki uudelleenpiirrossa
  naytaPaivat(naytetytVedot);
});

// Muistetaan, onko Ratkaistut vedot -osio auki (toggle ei kupli, joten capture-vaihe)
document.getElementById("paivat").addEventListener("toggle", tapahtuma => {
  if (tapahtuma.target.classList && tapahtuma.target.classList.contains("vetolista")) {
    ratkaistutAuki = tapahtuma.target.open;
  }
}, true);

// Laskee ratkaistuista vedoista luvut ryhmittäin.
// ryhmanNimi on funktio, joka kertoo, mihin ryhmään veto kuuluu.
function laskeRyhmat(vedot, ryhmanNimi) {
  const ryhmat = {};

  for (const veto of vedot) {
    if (!("voitto" in veto)) {
      continue;                       // vain ratkaistut vedot
    }

    const nimi = ryhmanNimi(veto);
    if (!(nimi in ryhmat)) {
      ryhmat[nimi] = { vedot: 0, osumat: 0, saldo: 0, panokset: 0 };
    }

    const r = ryhmat[nimi];
    r.vedot += 1;
    if (veto.tila === "osui") {
      r.osumat += 1;
    }
    r.saldo += veto.voitto;
    r.panokset += veto.panos;
  }

  return ryhmat;
}

// Rakentaa yhden taulukon HTML:n
function erittelyTaulukko(otsikko, ryhmat, selite) {
  let rivit = "";

  for (const nimi in ryhmat) {
    const r = ryhmat[nimi];
    const roi = r.panokset > 0 ? r.saldo / r.panokset * 100 : 0;
    const luokka = r.saldo >= 0 ? "plus" : "miinus";

    rivit += `
      <tr>
        <td>${nimi}</td>
        <td>${r.osumat}/${r.vedot}</td>
        <td class="${luokka}">${euro(r.saldo)}</td>
        <td class="${luokka}">${roi.toFixed(1).replace(".", ",")} %</td>
      </tr>`;
  }

  // Kiinni ollessa näkyy ROI ryhmittäin (yli 3 ryhmää: vain viimeisin, esim. uusin versio)
  const nimet = Object.keys(ryhmat);
  const naytettavat = nimet.length > 3 ? nimet.slice(-1) : nimet;
  const info = naytettavat.map(nimi => {
    const r = ryhmat[nimi];
    const roi = r.panokset > 0 ? r.saldo / r.panokset * 100 : 0;
    return `${nimi} <span class="${roi >= 0 ? "plus" : "miinus"}">${prosentti(roi)}</span>`;
  }).join(" · ");

  return avattavaKortti(otsikko, info, `
      ${ohje(selite)}
      <table>
        <thead>
          <tr><th></th><th>Osumat</th><th>Saldo</th><th>ROI</th></tr>
        </thead>
        <tbody>${rivit}</tbody>
      </table>`);
}

function naytaErittely(vedot) {
  // Elo-mallin vedoilla on lähteenä "Elo-malli", kaikki muut ovat kerroinvertailua
  const menetelmat = laskeRyhmat(vedot,
    veto => (veto.lahde === "Elo-malli" || veto.lahde === "Poisson-malli")
      ? veto.lahde
      : "Kerroinvertailu");

  // Vanhoilta vedoilta voi puuttua sarja
  const sarjat = laskeRyhmat(vedot, veto => veto.sarja || "Muu");

  // Vanhoilla vedoilla ei ole versiota, joten ne merkitään versioksi 1
  const versiot = laskeRyhmat(vedot, veto => "Versio " + (veto.versio || 1));

  document.getElementById("erittely").innerHTML =
    erittelyTaulukko("Menetelmittäin", menetelmat,
      "Kerroinvertailu = jonkin yhtiön kerroin on parempi kuin markkinan yhteinen arvio. " +
      "Poisson-malli = oma maalimalli näkee ylikertoimen.") +
    erittelyTaulukko("Sarjoittain", sarjat, "Kaikki ratkaistut vedot sarjoittain.") +
    erittelyTaulukko("Versioittain", versiot,
      "Sovelluksen versio vetohetkellä. Uusin versio kertoo parhaiten nykyisen sovelluksen tuloksesta.");
}

function naytaClv(vedot) {
  // Ryhmitellään mitatut vedot menetelmän ja sarjan mukaan
  const ryhmat = {};
  for (const veto of vedot) {
    if (!("clv" in veto)) {
      continue;                      // tälle vedolle ei ole vielä mittausta
    }
    const menetelma = veto.lahde === "Poisson-malli" ? "Poisson-malli" : "Kerroinvertailu";
    const nimi = menetelma + " · " + (veto.sarja || "Muu");

    if (!(nimi in ryhmat)) {
      ryhmat[nimi] = { maara: 0, value: 0, clv: 0, positiivisia: 0 };
    }
    const r = ryhmat[nimi];
    r.maara += 1;
    r.value += veto.value;
    r.clv += veto.clv;
    if (veto.clv > 0) {
      r.positiivisia += 1;
    }
  }

  let rivit = "";
  for (const nimi of Object.keys(ryhmat).sort()) {
    const r = ryhmat[nimi];
    const keskiarvo = r.clv / r.maara;
    const luokka = keskiarvo >= 0 ? "plus" : "miinus";
    rivit += `
      <tr>
        <td>${nimi}</td>
        <td>${r.maara}</td>
        <td>${prosentti(r.value / r.maara)}</td>
        <td class="${luokka}">${prosentti(keskiarvo)}</td>
        <td>${Math.round(r.positiivisia / r.maara * 100)} %</td>
      </tr>`;
  }

  if (rivit === "") {
    rivit = `<tr><td colspan="5">Ei vielä mittauksia</td></tr>`;
  }

  const mitattu = Object.values(ryhmat).reduce((summa, r) => summa + r.maara, 0);
  document.getElementById("clv").innerHTML = avattavaKortti("Kertoimen liike (CLV)", mitattu + " mitattua vetoa", `
      ${ohje(`Kaikki ehdokkaat (myös pelaamattomat). CLV = kuinka paljon parempi saamamme kerroin oli kuin
        markkinan viimeisin arvio ennen peliä. Plus pitkällä aikavälillä = vedot löytävät oikeasti ylikertoimia,
        vaikka yksittäiset vedot häviäisivät. Mitattu = vetoja, joille CLV on mitattu. Value = arvioitu etu vetohetkellä.
        CLV &gt; 0 = osuus vedoista, joissa kerroin oli parempi kuin markkinan loppuarvio.`)}
      <table>
        <thead>
          <tr><th></th><th>Mitattu</th><th>Value</th><th>CLV</th><th>CLV&nbsp;&gt;&nbsp;0</th></tr>
        </thead>
        <tbody>${rivit}</tbody>
      </table>`);
}

// async = funktio, joka voi odottaa (await) esim. verkkohakua
async function lataa() {
  lataaAi().then(() => { document.getElementById("ai-malli").innerHTML = aiMalliHtml(); });
  try {
    await lataaAi();
    // ?t=... estää selainta näyttämästä vanhaa välimuistiin tallennettua versiota
    const vastaus = await fetch(OSOITE + "?t=" + Date.now());
    const vedot = await vastaus.json();
    naytaYhteenveto(vedot);
    naytaErittely(vedot);
    naytaPaivat(vedot);
  } catch (virhe) {
    // try/catch = jos jokin epäonnistuu, näytetään virhe sivun kaatumisen sijaan
    document.getElementById("paivat").textContent = "Kirjanpidon lataus epäonnistui: " + virhe;
  }
  // Oma virheenkäsittely: varjon katkos ei saa peittää jo ladattuja vetoja
  try {
    const varjoVastaus = await fetch(VARJO_OSOITE + "?t=" + Date.now());
    naytaClv(await varjoVastaus.json());
  } catch (virhe) {
    document.getElementById("clv").textContent = "Kertoimen liikkeen lataus epäonnistui: " + virhe;
  }
}

// Vasta kun kaikki tiedostot on ladattu: avoimien vetojen kortit käyttävät pelaajat.js:n funktioita
document.addEventListener("DOMContentLoaded", lataa);
