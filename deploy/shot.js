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
    await page.screenshot({ path: `${out}-${name}-run.png` });
    for (const tab of ["score", "gpu", "how"]) {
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
