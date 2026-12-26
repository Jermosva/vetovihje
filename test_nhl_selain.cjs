// Käynnistä paikallinen esikatselu ennen testiä. Vain eristetty selainprofiili ja paikalliset pyynnöt.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");

(async () => {
  const url = new URL(process.argv[2]);
  const julkinen = url.origin === "https://jermosva.github.io" && url.pathname === "/vetovihje/";
  assert.ok(julkinen || url.hostname === "127.0.0.1");
  const browser = await chromium.launch({channel: "chrome", headless: true});
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({viewport:{width,height:900}, isMobile:width < 500});
      const errors = [];
      page.setDefaultTimeout(10000);
      page.on("pageerror", e => errors.push(e.message));
      await page.route("**/*", async route => {
        const kohde = new URL(route.request().url());
        if (kohde.origin !== url.origin || route.request().method() !== "GET") return route.abort();
        if (!julkinen && kohde.pathname.endsWith("/nhl_pelaajaennusteet.json")) {
          // Pidä syöttötesti erillään päivän todellisista hinnoista ja säilytä markkinaraportti.
          const response = await route.fetch();
          const json = await response.json();
          for (const h of Object.values(json.hinnat || {})) h.kertoimet = {};
          return route.fulfill({response,json});
        }
        return route.continue();
      });
      await page.goto(url.href);
      assert.equal(await page.inputValue("#valitse-sarja"),"NHL");
      await page.waitForSelector("#pelaaja-otsikko:not(:empty)");
      if (julkinen && !await page.locator("#ennakko-ottelu").count()) {
        assert.match(await page.locator("#pelaaja-vihjeet").innerText(),/Ei tulevia/);
        console.log(width,"Ei tulevia pelejä. Pelaajarivejä ei voitu tarkistaa.");
        await page.close();
        continue;
      }
      await page.waitForSelector("#ennakko-ottelu");
      assert.equal(await page.locator("#ennakko-tyyppi option").count(), 18);
      await page.selectOption("#ennakko-ottelu", {index:1});
      await page.selectOption("#ennakko-tyyppi", "laukaukset_3");
      assert.equal(await page.locator(".ennakko-ottelu").count(), 1);
      assert.ok(await page.locator(".ennakko-ottelu tr[data-id]").count() > 0);
      if (julkinen) {
        await page.click("#epic-vertailu > summary");
        await page.check("#ev-parempi");
        await page.selectOption("#ev-tn",".4");
        assert.deepEqual(errors,[]);
        console.log(width,await page.locator("#pelaaja-otsikko").innerText(),"Pages OK");
        await page.close();
        continue;
      }
      await page.locator("#pelaaja-yhtiot summary").filter({hasText:"lisää tarkistettu kerroin"}).click();
      await page.waitForSelector("#pelaaja-yhtiot form");
      console.log(width, await page.locator("#pelaaja-otsikko").innerText(), errors);
      // NHL:llä on sama Kertoimet-osio kuin Liigalla
      const osio = page.locator("#pelaaja-yhtiot .yhtiokortti");
      assert.match(await osio.innerText(), /EpicBet: NHL-sarjan numero puuttuu/);
      await osio.locator("summary").filter({hasText:"Liitä Coolbet-kertoimet"}).click();
      await page.fill("#coolbet-liitos", JSON.stringify({yhtio:"Coolbet", haettu:new Date().toISOString(), ottelut:[]}));
      await page.click("#coolbet-liita");
      assert.match(await page.locator("#coolbet-viesti").innerText(), /Liitetty 0 pelaajaa/);
      assert.equal(await page.locator("#pelaaja-kirjanmerkki .kirjanmerkki").count(), 1);
      assert.equal(await page.locator("#epic-nhl:visible").count(), 1);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      // Eristetty testihinta tarkistaa lomakkeen ja suodattimen. Ei vedon kirjausta.
      const form = page.locator("#pelaaja-yhtiot form").first();
      await form.locator("[name=tyyppi]").selectOption("laukaukset_3");
      await form.locator("[name=hinta]").fill("1,01");
      await form.locator("[name=ja]").check();
      await form.locator("button").click();
      await page.click("#hintaseuranta > summary");
      assert.match(await page.locator("#hintarivit").innerText(),/EpicBet/);
      await page.click("#epic-vertailu > summary");
      await page.selectOption("#ev-value","");
      assert.equal(await page.locator("#ev-rivit tbody tr").count(), 1);
      await page.check("#ev-vahvistettu");
      assert.equal(await page.locator("#ev-rivit tbody tr").count(), 0);
      await page.selectOption("#ennakko-minvalue","miinus");
      const rivi = page.locator(".ennakko-ottelu tr[data-id]");
      assert.equal(await rivi.count(), 1);
      assert.match(await rivi.innerText(), /EpicBet/);
      assert.match(await rivi.locator(".value-solu").innerText(), /[-−]/);
      await page.fill("#ennakko-haku", "zzzzzz");
      await page.locator("#ennakko-haku").press("Tab");
      assert.equal(await rivi.count(), 0);
      await page.locator("#pelaaja-yhtiot summary").filter({hasText:"liitä usean"}).click();
      const tuonti = page.locator("#epic-tuonti");
      const nimi = (await form.locator("[name=pelaaja] option").first().textContent()).split(" · ")[0];
      await tuonti.locator("textarea").fill(nimi + " Yli 0,5 1,01");
      assert.match(await tuonti.locator("output").innerText(), /Hyväksytty 1/);
      await tuonti.locator("[name=ja]").check();
      await tuonti.locator("button").click();
      await page.uncheck("#ev-vahvistettu");
      assert.equal(await page.locator("#ev-rivit tbody tr").count(), 2);
      await page.selectOption("#valitse-sarja","Liiga");
      await page.waitForSelector("#valitse-vetotyyppi");
      assert.equal(await page.locator("#valitse-vetotyyppi option").count(), 7);
      assert.equal(await page.locator("#nhl-miinus").count(), 0);
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
