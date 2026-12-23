// Käynnistä paikallinen esikatselu ennen testiä. Vain eristetty selainprofiili ja paikalliset pyynnöt.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");

(async () => {
  const url = new URL(process.argv[2]);
  assert.equal(url.hostname, "127.0.0.1");
  const browser = await chromium.launch({channel: "chrome", headless: true});
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({viewport:{width,height:900}, isMobile:width < 500});
      const errors = [];
      page.setDefaultTimeout(10000);
      page.on("pageerror", e => errors.push(e.message));
      await page.route("**/*", route => new URL(route.request().url()).origin === url.origin ?
        route.continue() : route.abort());
      await page.goto(url.href);
      await page.waitForSelector("#ennakko-ottelu");
      assert.equal(await page.locator("#ennakko-tyyppi option").count(), 12);
      await page.selectOption("#ennakko-ottelu", {index:1});
      await page.selectOption("#ennakko-tyyppi", "laukaukset_3");
      assert.equal(await page.locator(".ennakko-ottelu").count(), 1);
      await page.locator("#pelaaja-yhtiot details > summary").first().click();
      await page.waitForSelector("#pelaaja-yhtiot form");
      console.log(width, await page.locator("#pelaaja-otsikko").innerText(), errors);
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
      await page.selectOption("#valitse-sarja","Liiga");
      await page.waitForSelector("#valitse-vetotyyppi");
      assert.equal(await page.locator("#valitse-vetotyyppi option").count(), 7);
      assert.equal(await page.locator("#nhl-miinus").count(), 0);
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
