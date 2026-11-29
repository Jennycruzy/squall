// Judge-eye screenshots: node shot.js <url> <out_prefix> [town]
const { chromium } = require(process.env.PW || "playwright");
(async () => {
  const [url, out, town] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--no-sandbox"] });
  for (const [name, vp, mobile] of [["desktop", { width: 1440, height: 900 }, false], ["phone", { width: 390, height: 844 }, true]]) {
    const ctx = await browser.newContext({ viewport: vp, isMobile: mobile, hasTouch: mobile, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const errs = [];
    page.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); });
    page.on("pageerror", (e) => errs.push(String(e)));
    const t = Date.now();
    await page.goto(url, { waitUntil: "networkidle" });
    console.log(name, "load_ms", Date.now() - t);
    await page.waitForTimeout(1500);
    if (await page.isVisible("#intro")) {
      await page.screenshot({ path: `${out}-${name}-intro.png` });
      await page.click("#go-run");                 // closes the intro and starts the replay
      await page.waitForTimeout(9000);             // mid-replay
      await page.screenshot({ path: `${out}-${name}-replay.png` });
      await page.waitForTimeout(12000);            // replay finished
    }
    await page.screenshot({ path: `${out}-${name}-run.png` });
    for (const tab of ["score", "gpu", "how"]) {
      if (tab === "score") { await page.click(`#tabs button[data-tab=score]`); await page.waitForTimeout(300); await page.$eval("#tab-score", (e) => e.scrollTo(0, 1500)); await page.waitForTimeout(300); await page.screenshot({ path: `${out}-${name}-spreadfix.png` }); await page.$eval("#tab-score", (e) => e.scrollTo(0, 0)); }
      await page.click(`#tabs button[data-tab=${tab}]`);
      await page.waitForTimeout(300);
      await page.screenshot({ path: `${out}-${name}-${tab}.png` });
    }
    if (town) {
      await page.fill("#q", town);
      await page.waitForTimeout(1500);
      await page.click("#hits li");
      await page.waitForTimeout(2000);
      await page.screenshot({ path: `${out}-${name}-town.png` });
    }
    console.log(name, "errors", JSON.stringify(errs));
    await ctx.close();
  }
  await browser.close();
})();
