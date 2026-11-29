// Records the live page for a whole run, one take, real time. Usage: node record.js <url> <out_dir> <max_minutes>
// Stops when the page's live view ends (live-status.json older than 90 s after it was seen) or at max_minutes.
const path = require("path");
const { chromium } = require(process.env.PW || "playwright");
(async () => {
  const [url, out, maxMin] = [process.argv[2], process.argv[3], Number(process.argv[4] || 60)];
  const browser = await chromium.launch({ args: ["--disable-dev-shm-usage", "--no-sandbox"] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: out, size: { width: 1280, height: 720 } } });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: "networkidle" });
  const t0 = Date.now();
  let seenLive = false;
  while (Date.now() - t0 < maxMin * 60000) {
    await page.waitForTimeout(5000);
    const live = await page.evaluate(() => (document.querySelector("#lead") || {}).textContent || "").catch(() => "");
    if (live.startsWith("LIVE")) seenLive = true;
    else if (seenLive) { await page.waitForTimeout(20000); break; }   // run ended: keep the final page on screen
  }
  const v = page.video();
  await ctx.close();
  await browser.close();
  console.log("VIDEO", v ? await v.path() : "none", "seconds", Math.round((Date.now() - t0) / 1000));
})();
