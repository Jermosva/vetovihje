// Sivujen yhteinen käyttöliittymä: alavalikot, sarjavalitsin ja Apua-ikkuna. Ladataan viimeisenä.

// Näyttää sivusta vain valitun osan: elementit, joiden data-osiossa sisältää osion nimen. Muualla (pelaajat.js, yhdistelmat.js)
// kutsutaan, kun painallus siirtää toiseen osaan. Luokka eikä hidden, koska muu koodi käyttää hidden-attribuuttia.
function naytaOsio(nakyma, osio) {
  const sivu = document.getElementById("nakyma-" + nakyma);
  for (const nappi of sivu.querySelectorAll(":scope > .osiot [data-osio]")) {
    const valittu = nappi.dataset.osio === osio;
    nappi.classList.toggle("valittu", valittu);
    nappi.setAttribute("aria-selected", valittu);
    // Vaakasuunnassa vierivä valikko: valittu nappi näkyviin
    if (valittu) nappi.parentElement.scrollLeft = nappi.offsetLeft - nappi.parentElement.offsetLeft - 40;
  }
  for (const osa of sivu.querySelectorAll(":scope > [data-osiossa]")) {
    osa.classList.toggle("piilossa", !osa.dataset.osiossa.split(" ").includes(osio));
  }
}

for (const valikko of document.querySelectorAll(".osiot")) {
  const nakyma = valikko.parentElement.id.replace("nakyma-", "");
  valikko.addEventListener("click", tapahtuma => {
    if (tapahtuma.target.dataset.osio) naytaOsio(nakyma, tapahtuma.target.dataset.osio);
  });
  naytaOsio(nakyma, valikko.querySelector("[data-osio]").dataset.osio);
}

// Napit piilotetun valikon tilalla: painallus valitsee arvon ja ilmoittaa siitä kuten valikko
for (const vipu of document.querySelectorAll(".vipu")) {
  const valikko = document.getElementById(vipu.dataset.valinta);
  const paivita = () => vipu.querySelectorAll("[data-arvo]").forEach(n => n.classList.toggle("valittu", n.dataset.arvo === valikko.value));
  vipu.addEventListener("click", tapahtuma => {
    const arvo = tapahtuma.target.dataset.arvo;
    if (!arvo || arvo === valikko.value) return;
    valikko.value = arvo;
    valikko.dispatchEvent(new Event("change"));
    paivita();
  });
  paivita();
}

document.getElementById("apua-nappi").addEventListener("click", () => document.getElementById("apua").showModal());
document.getElementById("apua").addEventListener("click", tapahtuma => {
  if (tapahtuma.target.id === "apua") tapahtuma.target.close();       // painallus ikkunan ulkopuolelle sulkee sen
});
window.addEventListener("hashchange", () => window.scrollTo(0, 0));
