// Records a real walk through the published page (desktop, then phone) for the demo video.
// Usage: node tour.js <url> <out_dir>. Writes desktop.webm, phone.webm and marks.json (seconds of each step).
const fs = require("fs");
const path = require("path");
const { chromium } = require(process.env.PW || "playwright");

async function rec(browser, out, name, opts, steps) {
  const dir = path.join(out, name);
  fs.mkdirSync(dir, { recursive: true });
  const ctx = await browser.newContext({ ...opts, recordVideo: { dir, size: opts.viewport } });
  const page = await ctx.newPage();
  const t0 = Date.now();
  const marks = [];
  const mark = (m) => marks.push({ step: m, s: (Date.now() - t0) / 1000 });
  for (const [label, fn] of steps) { mark(label); await fn(page); }
  mark("end");
  const v = page.video();
  await ctx.close();
  fs.renameSync(await v.path(), path.join(out, name + ".webm"));
  return marks;
}

(async () => {
  const [url, out] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--no-sandbox"] });
  const tab = (t, ms) => async (p) => { await p.click(`#tabs button[data-tab=${t}]`); await p.waitForTimeout(ms); };
  const desktop = await rec(browser, out, "desktop", { viewport: { width: 1280, height: 720 } }, [
    ["intro", async (p) => { await p.goto(url, { waitUntil: "networkidle" }); await p.waitForTimeout(13000); }],
    ["replay", async (p) => { await p.click("#go-run"); await p.waitForTimeout(21000); }],
    ["score", tab("score", 15000)],
    ["spreadfix", async (p) => {
      await p.$eval("#tab-score", (e) => { const h = [...e.querySelectorAll("h3")].find((x) => x.textContent.startsWith("Spread fix")); e.scrollTo({ top: h.offsetTop - e.offsetTop - 8, behavior: "smooth" }); });
      await p.waitForTimeout(17000);
    }],
    ["gpu", tab("gpu", 15000)],
    ["runs", tab("record", 12000)],
    ["how", tab("how", 6000)],
  ]);
  const phone = await rec(browser, out, "phone", { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, [
    ["open", async (p) => { await p.goto(url, { waitUntil: "networkidle" }); await p.waitForTimeout(1500); await p.click("#intro-x"); await p.waitForTimeout(800); }],
    ["type", async (p) => { await p.type("#q", "Lagos", { delay: 160 }); await p.waitForTimeout(1200); }],
    ["pick", async (p) => { await p.click("#hits li"); await p.waitForTimeout(7000); }],
    ["type2", async (p) => { await p.fill("#q", ""); await p.type("#q", "Oslo", { delay: 160 }); await p.waitForTimeout(1200); }],
    ["pick2", async (p) => { await p.click("#hits li"); await p.waitForTimeout(7000); }],
  ]);
  fs.writeFileSync(path.join(out, "marks.json"), JSON.stringify({ desktop, phone }, null, 1));
  await browser.close();
  console.log("TOUR_OK");
})();
