// Squall page. Reads data/site.json (built by `squall page`) and draws the map, panel and town forecasts.
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const el = (t, html, cls) => { const e = document.createElement(t); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d = 2) => (v == null ? "-" : Number(v).toFixed(d));
  const money = (v) => "$" + Number(v).toFixed(2);
  const UNITS = { Z500: "m²/s²", T850: "K", T2m: "K", U10: "m/s" };
  const NAMES = { Z500: "500 hPa height", T850: "850 hPa temperature", T2m: "2 m temperature", U10: "10 m wind (east)" };
  const REPO = "https://github.com/Jennycruzy/squall";
  const SHORTN = { Z500: "500 hPa height", T850: "850 hPa temp.", T2m: "2 m temp.", U10: "10 m wind" };

  const map = L.map("map", { zoomControl: false, worldCopyJump: true, minZoom: 2, maxBounds: [[-85, -400], [85, 400]] }).setView([30, 10], 2);
  L.control.zoom({ position: "topleft" }).addTo(map);
  const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
  L.tileLayer(ESRI + "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    attribution: 'Base map &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors · Forecast data: ECMWF open data (CC BY 4.0) · Towns: GeoNames (CC BY 4.0)',
    maxZoom: 8,
  }).addTo(map);
  map.createPane("labels"); map.getPane("labels").style.zIndex = 450; map.getPane("labels").style.pointerEvents = "none";
  L.tileLayer(ESRI + "World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 8, pane: "labels" }).addTo(map);

  let site = null, day = 1, overlay = null, playing = null, towns = null, gpuLayer = L.layerGroup().addTo(map);

  function tabs() {
    document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));
  }
  function show(t) {
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
    document.querySelectorAll(".tab").forEach((s) => s.classList.toggle("on", s.id === "tab-" + t));
  }

  function lead() {
    const r = site.live || (site.record && site.record.runs[site.record.runs.length - 1]);
    if (!r) { $("#lead").textContent = "No run published yet."; return; }
    const members = r.jobs_done;
    let rec = "";
    if (site.record && site.record.table.length) {
      const g = site.record.table.filter((t) => [7, 10].includes(t.day) && ["Z500", "T850", "U10"].includes(t.field)).map((t) => (t.squall_ens_mean / t.ecmwf_ens_mean - 1) * 100);
      rec = ` Over ${site.record.table[0].starts} past start dates its average came within <b>${Math.max(0, Math.min(...g)).toFixed(0)}-${Math.max(...g).toFixed(0)}%</b> of ECMWF's own 50-member ensemble at days 7 and 10 (height, upper-air temperature, wind).`;
    }
    $("#lead").innerHTML = `Europe's weather centre runs 50 forecasts at once on a supercomputer. This run: <b>${members}</b> forecasts from its own starting points on <b>${r.hosts.filter((h) => h.jobs).length}</b> rented GPUs in <b>${r.countries.length}</b> countries: <b>${Math.round(r.minutes)} min</b>, <b>${money(r.cost)}</b>.${rec}`;
  }

  // ---------------------------------------------------------------- run tab + map dots
  function runTab() {
    const r = site.live || (site.record && site.record.runs[site.record.runs.length - 1]);
    const box = $("#tab-run");
    if (!r) return;
    const nums = el("div", "", "nums");
    nums.innerHTML = `<div><b>${r.jobs_done}</b><span>forecasts done of ${r.jobs_total}</span></div>
      <div><b>${r.hosts.filter((h) => h.jobs).length}</b><span>GPUs used, ${r.countries.join(" ")}</span></div>
      <div><b>${money(r.cost)}</b><span>${Math.round(r.minutes)} min, ${r.bill ? "Vast's invoice: GPU, disk, data" : "at Vast's rates"}</span></div>`;
    box.appendChild(el("h3", `Run ${esc(r.run_id)}${r.date ? " · start " + esc(r.date) + " 00 UTC" : ""}`));
    box.appendChild(nums);
    const t = el("table");
    t.innerHTML = "<tr><th>GPU</th><th>Where</th><th>$/h</th><th>Jobs</th><th>Min</th><th>End</th></tr>" +
      r.hosts.map((h) => `<tr><td>${esc(h.gpu)}</td><td>${esc(h.geo || h.country)}</td><td>${fmt(h.dph, 3)}</td><td>${h.jobs}</td><td>${fmt(h.minutes, 0)}</td><td>${h.state === "lost" ? '<span style="color:var(--bad)">lost</span>' : "destroyed"}</td></tr>`).join("");
    box.appendChild(t);
    box.appendChild(el("h3", "What happened, minute by minute"));
    let ctl = null;
    if (site.live && r.run_id === site.live.run_id && r.done) {
      ctl = el("div", "", "replay");
      ctl.innerHTML = `<button>Play</button><input type="range" min="0" max="${r.minutes}" step="0.05" value="${r.minutes}" aria-label="Minute of the run"><span class="clock"></span>`;
      box.appendChild(ctl);
    }
    const ev = el("div", "", "ev");
    const rows = [];
    for (const e of r.events) {
      const cls = e.ev === "lost" || e.ev === "kill_on_purpose" ? "k" : e.ev === "end_check" ? "g" : "";
      const what = {
        rent: `rented ${nice(e.host)}`, up: `${nice(e.host)} answering, GPU checked`, setup_ok: `${nice(e.host)} ready`,
        kill_on_purpose: `${nice(e.host)} destroyed on purpose`, lost: `${nice(e.host)} lost (${e.why}); ${e.unfinished} forecasts to move`,
        reassign: `${e.jobs} forecasts moved to ${niceList(e.to)}`, replace: `renting a replacement for ${e.jobs} forecasts`, steal: `${e.jobs} forecasts moved from ${nice(e.frm)} to ${nice(e.to)}`,
        destroy: `${nice(e.host)} destroyed (${e.why})`, end_check: "instance list checked: none left", job_failed: `a forecast failed on ${nice(e.host)}`, retry: `forecast retried on ${nice(e.to)}`,
      }[e.ev] || e.ev;
      const row = el("div", `<span>${fmt(e.min, 1)}</span> <span class="${cls}">${esc(what)}</span>`);
      ev.appendChild(row); rows.push({ min: e.min, el: row });
    }
    box.appendChild(ev);
    if (ctl) {
      rp = { t: r.minutes, playing: false, timer: null, rows, btn: ctl.querySelector("button"), slider: ctl.querySelector("input"), clock: ctl.querySelector(".clock") };
      rp.btn.onclick = () => (rp.playing ? stopReplay() : startReplay());
      rp.slider.oninput = () => { stopReplay(); rp.t = Number(rp.slider.value); replayDraw(rp.t); };
      rp.clock.textContent = `minute ${r.minutes.toFixed(1)} · ${r.jobs_done}/${r.jobs_done} · press Play to watch it again`;
    }
    box.appendChild(el("p", `Receipts: <a href="${REPO}/tree/master/evidence/runs/${esc(r.run_id)}">this run's manifest, event log, Vast invoice and nvidia-smi logs</a>.`, "rcpt"));
    dots(r);
  }

  function nice(h) {
    if (!h) return "";
    const m = String(h).match(/^(.*)-([A-Z]{2})-(\d+|new)$/);
    if (!m) return String(h);
    const g = m[1].replace(/^Tesla/, "Tesla ").replace(/^RTX(A?)(\d+)/, "RTX $1$2").replace(/Ti$/, " Ti").replace(/6000Ada/, "6000 Ada");
    return `${g} (${m[2]})`;
  }
  const niceList = (s) => String(s || "").split(",").map(nice).join(", ");
  // spread dots that share a place around a small ring instead of a diagonal line
  const ring = (n) => n === 0 ? [0, 0] : [Math.sin(n * 1.05) * 2.2, Math.cos(n * 1.05) * 2.2];

  function dots(r) {
    gpuLayer.clearLayers();
    const seen = {};
    for (const h of r.hosts) {
      const k = h.lat + "," + h.lon; seen[k] = (seen[k] || 0) + 1;
      const [dy, dx] = ring(seen[k] - 1);
      const icon = L.divIcon({ className: "", html: `<div class="gpu-dot ${h.state === "lost" ? "lost" : ""}"></div>`, iconSize: [14, 14] });
      L.marker([h.lat + dy, h.lon + dx], { icon }).bindTooltip(`${esc(h.gpu)} · ${esc(h.geo || h.country)}<br>${h.jobs} forecasts · ${money(h.cost)}${h.state === "lost" ? "<br>lost, work moved" : ""}`).addTo(gpuLayer);
    }
  }

  // ---------------------------------------------------------------- score tab
  function scoreTab() {
    const box = $("#tab-score");
    if (!site.record || !site.record.table.length) { box.innerHTML = '<p class="muted">The score appears once a start has been checked against what happened.</p>'; return; }
    const rows = site.record.table;
    const n = rows[0].starts;
    box.appendChild(el("h3", "Error by forecast day, mean of the start dates (lower is better)"));
    const SER = [["squall_ens_mean", "Squall 50 (rented GPUs)", "#338ced"], ["ecmwf_ens_mean", "ECMWF 50 (supercomputer)", "#e76624"], ["ecmwf_hres", "ECMWF single forecast", "#00a888"]];
    const lg = el("div", "", "legend");
    lg.innerHTML = SER.map((x) => `<span><i style="background:${x[2]}"></i>${x[1]}</span>`).join("");
    box.appendChild(lg);
    const charts = el("div", "", "charts");
    for (const f of ["Z500", "T850", "T2m", "U10"]) charts.appendChild(chart(rows.filter((r) => r.field === f).sort((a, b) => a.day - b.day), f, SER));
    box.appendChild(charts);
    const sf = site.spread_fix;
    if (sf) {
      const v = sf.verdict;
      box.appendChild(el("h3", "Spread fix: found, improved, tested on dates it never saw"));
      box.appendChild(el("p", `Squall's members fanned out less than their error (spread/error well below 1). Widening the starting perturbations by <b>${sf.alpha}x</b>, chosen on 3 and 9 Nov, then tested on ${sf.dates.length} held-out dates: the gap from a well-tuned ensemble fell from <b>${v.gap_before.toFixed(2)}</b> to <b>${v.gap_after.toFixed(2)}</b> (${Math.round(100 * v.gap_drop)}% smaller). Verdict by the rule written before the runs: <b>${esc(v.verdict)}</b>${v.verdict === "IMPROVED" ? ` (CRPS lower on all four fields; the error of the average rose ${(100 * v.worst_rmse_rise_day5_10).toFixed(1)}% at day 5 for 500 hPa height, above the rule's 3%, and fell at day 10)` : ""}.`));
      const SR = [["base", "Before (as ECMWF's perturbations)", "#e76624"], ["fix", `After (${sf.alpha}x)`, "#338ced"]];
      const lg2 = el("div", "", "legend"); lg2.innerHTML = SR.map((x) => `<span><i style="background:${x[2]}"></i>${x[1]}</span>`).join("") + `<span><i style="background:#6b7079"></i>ideal = 1</span>`;
      box.appendChild(lg2);
      const ch = el("div", "", "charts");
      for (const f of ["Z500", "T850", "T2m", "U10"]) {
        const b0 = sf.baseline.table.filter((t) => t.field === f), b1 = sf.fixed.table.filter((t) => t.field === f);
        const rr = b0.map((t, i) => ({ day: t.day, base: t.ratio, fix: b1[i].ratio }));
        ch.appendChild(ratioChart(rr, f, SR));
      }
      box.appendChild(ch);
      const t3 = el("table");
      t3.innerHTML = "<tr><th>Day 10</th><th>CRPS before → after</th><th>Error of average</th></tr>" + ["Z500", "T850", "T2m", "U10"].map((f) => {
        const a0 = sf.baseline.table.find((t) => t.field === f && t.day === 10), a1 = sf.fixed.table.find((t) => t.field === f && t.day === 10);
        return `<tr><td>${esc(SHORTN[f])}</td><td class="${a1.crps < a0.crps ? "win" : ""}">${fmt(a0.crps)} → ${fmt(a1.crps)}</td><td>${fmt(a0.rmse_mean)} → ${fmt(a1.rmse_mean)}</td></tr>`;
      }).join("");
      box.appendChild(t3);
      box.appendChild(el("p", `CRPS is the standard score for a whole ensemble (lower is better). <a href="${REPO}/blob/master/evidence/spread/test.json">Every number</a> · <a href="${REPO}/blob/master/evidence/PROTOCOL-SPREAD.txt">rule written before the runs</a>.`, "how"));
    }
    box.appendChild(el("h3", `Error against what happened, mean over ${n} start dates, 1-19 Nov 2026 (lower is better). "vs ECMWF 50" = how much more error than ECMWF's own 50-member ensemble; green = within 5%.`));
    for (const f of ["Z500", "T850", "T2m", "U10"]) {
      const t = el("table");
      t.innerHTML = `<tr><th>${SHORTN[f]} (${UNITS[f]})</th><th>Squall 50</th><th>ECMWF 50</th><th>vs</th><th>ECMWF single</th></tr>` +
        rows.filter((r) => r.field === f && [1, 3, 5, 7, 10].includes(r.day)).map((r) => {
          const pct = (r.squall_ens_mean / r.ecmwf_ens_mean - 1) * 100;
          return `<tr><td>day ${r.day}</td><td>${fmt(r.squall_ens_mean)}</td><td>${fmt(r.ecmwf_ens_mean)}</td><td class="${pct <= 5 ? "win" : ""}">${pct >= 0 ? "+" : ""}${pct.toFixed(0)}%</td><td>${fmt(r.ecmwf_hres)}</td></tr>`;
        }).join("");
      box.appendChild(t);
      box.appendChild(el("div", "&nbsp;"));
    }
    box.appendChild(el("p", "Squall 50 lower than ECMWF single, starts: " + rows.filter((r) => [3, 5, 7, 10].includes(r.day)).map((r) => `${r.field} d${r.day} ${r.squall_lower_than_hres_on}/${r.starts}`).join(" · "), "how"));
    box.appendChild(el("p", "Squall 50 lower than ECMWF 50, starts: " + rows.filter((r) => [3, 5, 7, 10].includes(r.day)).map((r) => `${r.field} d${r.day} ${r.squall_lower_on}/${r.starts}`).join(" · "), "how"));
    box.appendChild(el("p", "Method: latitude-weighted RMSE on a 1° grid; truth = ECMWF's own analysis at the valid time (this favours ECMWF). Squall 50 = Pangu-Weather from ECMWF's 50 perturbations added to its main start. " +
      `<a href="${REPO}/blob/master/evidence/PROTOCOL-RECORD.txt">Rule written before the runs</a> · <a href="${REPO}/blob/master/evidence/record/scores.json">every row</a>.`, "how"));
  }

  const tip = document.body.appendChild(el("div", "", "tip"));
  function chart(rows, f, SER) {
    const W = 360, H = 150, l = 40, rgt = 92, t = 8, b = 20;
    const max = Math.max(...rows.flatMap((r) => SER.map((x) => r[x[0]]))) * 1.08;
    const X = (d) => l + ((d - 1) / 9) * (W - l - rgt), Y = (v) => t + (1 - v / max) * (H - t - b);
    const ns = "http://www.w3.org/2000/svg";
    const mk = (tag, attrs, parent) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent.appendChild(e); return e; };
    const wrap = el("div", "", "chart");
    wrap.appendChild(el("h4", `${esc(NAMES[f])} (${esc(UNITS[f])})`));
    const svg = document.createElementNS(ns, "svg"); svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `${NAMES[f]}: error by day for ${SER.map((x) => x[1]).join(", ")}`);
    const grid = mk("g", { class: "grid" }, svg);
    for (let i = 0; i <= 4; i++) {
      const v = (max / 1.08) * i / 4, y = Y(v);
      mk("line", { x1: l, x2: W - rgt, y1: y, y2: y }, grid);
      mk("text", { x: l - 6, y: y + 3, "text-anchor": "end" }, svg).textContent = v >= 100 ? Math.round(v) : v.toFixed(1);
    }
    for (const d of [1, 3, 5, 7, 10]) mk("text", { x: X(d), y: H - 5, "text-anchor": "middle" }, svg).textContent = `day ${d}`;
    const ends = [];
    for (const [key, name, col] of SER) {
      mk("path", { d: rows.map((r, i) => `${i ? "L" : "M"}${X(r.day).toFixed(1)},${Y(r[key]).toFixed(1)}`).join(""), fill: "none", stroke: col, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
      ends.push({ y: Y(rows[rows.length - 1][key]), name: { squall_ens_mean: "Squall 50", ecmwf_ens_mean: "ECMWF 50", ecmwf_hres: "ECMWF single" }[key], col });
    }
    ends.sort((a, c) => a.y - c.y);
    for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 11);
    for (const e of ends) {
      mk("line", { x1: W - rgt + 4, x2: W - rgt + 10, y1: e.y, y2: e.y, stroke: e.col, "stroke-width": 2 }, svg);
      mk("text", { x: W - rgt + 13, y: e.y + 3 }, svg).textContent = e.name;
    }
    const hair = mk("line", { y1: t, y2: H - b, stroke: "rgba(255,255,255,0.35)", "stroke-width": 1, visibility: "hidden" }, svg);
    const hit = mk("rect", { x: l, y: t, width: W - l - rgt, height: H - t - b, fill: "transparent" }, svg);
    const move = (ev) => {
      const box = svg.getBoundingClientRect(), x = ((ev.clientX - box.left) / box.width) * W;
      const d = Math.max(1, Math.min(10, Math.round(1 + ((x - l) / (W - l - rgt)) * 9)));
      const r = rows.find((q) => q.day === d); if (!r) return;
      hair.setAttribute("x1", X(d)); hair.setAttribute("x2", X(d)); hair.setAttribute("visibility", "visible");
      tip.textContent = "";
      tip.appendChild(document.createTextNode(`Day ${d}, ${UNITS[f]}`));
      for (const [key, name, col] of SER) {
        const row = document.createElement("div"); row.className = "r";
        const a = document.createElement("span"); a.textContent = name; a.style.borderLeft = `3px solid ${col}`; a.style.paddingLeft = "6px";
        const v = document.createElement("span"); v.textContent = fmt(r[key]);
        row.append(a, v); tip.appendChild(row);
      }
      tip.style.display = "block";
      tip.style.left = Math.min(window.innerWidth - 230, ev.clientX + 14) + "px"; tip.style.top = ev.clientY + 14 + "px";
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerleave", () => { tip.style.display = "none"; hair.setAttribute("visibility", "hidden"); });
    wrap.appendChild(svg);
    return wrap;
  }

  function ratioChart(rows, f, SR) {
    const W = 360, H = 120, l = 34, rgt = 60, t = 8, b = 20, max = 1.3;
    const X = (d) => l + ((d - 1) / 9) * (W - l - rgt), Y = (v) => t + (1 - Math.min(v, max) / max) * (H - t - b);
    const ns = "http://www.w3.org/2000/svg";
    const mk = (tag, attrs, parent) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent.appendChild(e); return e; };
    const wrap = el("div", "", "chart");
    wrap.appendChild(el("h4", `${esc(NAMES[f])}: spread / error`));
    const svg = document.createElementNS(ns, "svg"); svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `${NAMES[f]}: spread over error by day, before and after`);
    const grid = mk("g", { class: "grid" }, svg);
    for (const v of [0, 0.5, 1]) { mk("line", { x1: l, x2: W - rgt, y1: Y(v), y2: Y(v) }, grid); mk("text", { x: l - 6, y: Y(v) + 3, "text-anchor": "end" }, svg).textContent = v.toFixed(1); }
    mk("line", { x1: l, x2: W - rgt, y1: Y(1), y2: Y(1), stroke: "#6b7079", "stroke-width": 1.5, "stroke-dasharray": "4 3" }, svg);
    for (const d of [1, 3, 5, 7, 10]) mk("text", { x: X(d), y: H - 5, "text-anchor": "middle" }, svg).textContent = `day ${d}`;
    for (const [key, name, col] of SR) {
      mk("path", { d: rows.map((r, i) => `${i ? "L" : "M"}${X(r.day).toFixed(1)},${Y(r[key]).toFixed(1)}`).join(""), fill: "none", stroke: col, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
      const last = rows[rows.length - 1];
      mk("text", { x: W - rgt + 6, y: Y(last[key]) + 3 }, svg).textContent = key === "base" ? "before" : "after";
    }
    wrap.appendChild(svg);
    return wrap;
  }

  // ---------------------------------------------------------------- GPU test tab
  function gpuTab() {
    const box = $("#tab-gpu");
    const b = site.butterfly;
    if (!b) { box.innerHTML = '<p class="muted">-</p>'; return; }
    box.appendChild(el("h3", "Does the GPU you rent change the forecast?"));
    const gt0 = site.gpu_test;
    if (gt0) {
      box.appendChild(el("p", `<b>No, not in any way that matters.</b> On ${gt0.dates.length + 1} start dates and ${Object.keys(gt0.gpus_ran).length} rented GPUs, ${esc(gt0.identical_groups.join(", "))} gave <b>bit-identical</b> 10-day forecasts. Only the older Tesla V100 differs, by at most <b>${Math.max(gt0.worst_different_models.day10_gap_over_spread_pct, 100 * b.days[9].gap / b.days[9].spread).toFixed(1)}%</b> of ECMWF's ensemble spread at day 10. Rule written before the runs: under 10% = small.`));
    } else {
      box.appendChild(el("p", esc(b.answer)));
    }
    const gt = site.gpu_test;
    if (gt) {
      box.appendChild(el("h3", `${gt.dates.join(", ").replace(/2026-11-/g, "")} Nov: every pair of GPUs, day 10`));
      const t2 = el("table");
      t2.innerHTML = "<tr><th>GPU pair</th><th>Day-10 gap / spread</th></tr>" + gt.pairs.slice().sort((x, y) => y.day10_gap_over_spread_pct - x.day10_gap_over_spread_pct).map((q) => `<tr><td>${esc(q.a)} · ${esc(q.b)}</td><td>${q.bit_identical ? "identical" : q.day10_gap_over_spread_pct.toFixed(1) + "%"}</td></tr>`).join("");
      box.appendChild(t2);
      if (gt.gpus_failed.length) box.appendChild(el("p", `Did not run: ${esc(gt.gpus_failed.map((f) => f.gpu).join(", "))} (the host could not download the model).`, "how"));
      box.appendChild(el("p", `Two separate RTX 3090 machines agree exactly, so the V100 gap comes from the GPU model, not the machine. <a href="${REPO}/blob/master/evidence/gpu-test/summary.json">Every pair, date and day</a> · <a href="${REPO}/blob/master/evidence/PROTOCOL-GPU-TEST.txt">rule written before the runs</a>.`, "rcpt"));
    }
    box.appendChild(el("h3", "First test, 18 Nov, by day (RTX 3090, RTX 4090, Tesla V100)"));
    const t = el("table");
    t.innerHTML = "<tr><th>Day</th><th>Gap between GPUs</th><th>ECMWF spread</th><th>Gap / spread</th></tr>" +
      b.days.map((d) => `<tr><td>${d.day}</td><td>${fmt(d.gap, 1)}</td><td>${fmt(d.spread, 1)}</td><td>${fmt(100 * d.gap / d.spread, 1)}%</td></tr>`).join("");
    box.appendChild(t);
    box.appendChild(el("p", esc(b.note), "how"));
    box.appendChild(el("p", `<a href="${REPO}/tree/master/evidence/butterfly">Each GPU's results and output hashes</a>.`, "rcpt"));
  }

  // ---------------------------------------------------------------- runs tab: every run, its bill, the speed-up
  function dailyTab() {
    const box = $("#tab-record");
    const all = [].concat(site.live ? [site.live] : [], site.record ? site.record.runs : [], site.daily || []);
    const seen = new Set(); const runs = all.filter((r) => !seen.has(r.run_id) && seen.add(r.run_id));
    if (site.speed) {
      const sp = site.speed;
      box.appendChild(el("h3", "What renting many GPUs buys"));
      box.appendChild(el("p", `One ${esc(sp.single_gpu[0])} ran ${sp.single_forecasts} forecasts in <b>${sp.single_minutes} min</b>. The record's ${sp.multi_forecasts} forecasts took <b>${sp.multi_minutes} min</b> on ${sp.multi_gpus} rented GPUs; at the one-GPU rate they would take ${(sp.one_gpu_estimate_minutes / 60).toFixed(1)} hours: <b>${sp.speedup}x faster</b>. <a href="${REPO}/blob/master/evidence/speed.json">Receipt</a>.`));
    }
    box.appendChild(el("h3", "Every run, with Vast's invoice"));
    const t = el("table");
    t.innerHTML = "<tr><th>Run</th><th>GPUs</th><th>Forecasts</th><th>Min</th><th>Cost</th></tr>" +
      runs.map((r) => `<tr><td><a href="${REPO}/tree/master/evidence/runs/${esc(r.run_id)}">${esc(r.run_id)}</a></td><td>${r.hosts.filter((h) => h.jobs).length}</td><td>${r.jobs_done}</td><td>${fmt(r.minutes, 0)}</td><td>${money(r.cost)}</td></tr>`).join("");
    box.appendChild(t);
    if (site.record) {
      box.appendChild(el("h3", "Record start dates"));
      box.appendChild(el("p", site.record.dates.map((d) => `${esc(d.date)}: ${d.members} members`).join(" · "), "how"));
    }
  }

  function howTab() {
    $("#tab-how").innerHTML = `<h3>Run it on your own Vast account</h3>
<pre>git clone ${REPO}
cd squall && pip install -e .
export VAST_API_KEY=...   # your key
squall run --date 2026-11-29 --members 50 --gpus 10 --budget 1.50</pre>
<h3>Check every number here, no keys, about a minute</h3>
<pre>pip install -e .[test] && pytest -q
squall verify</pre>
<h3>What is reused, what is built</h3>
<table><tr><th>Reused</th><th></th></tr>
<tr><td>Pangu-Weather 24 h model (Huawei, CC BY-NC-SA 4.0)</td><td></td></tr>
<tr><td>ECMWF open data: starts, 50 perturbations, analyses (CC BY 4.0)</td><td></td></tr>
<tr><td>FuXi rain model via earth2studio (NVIDIA, Apache-2.0)</td><td></td></tr>
<tr><td>GeoNames towns (CC BY 4.0), onnxruntime, Leaflet, CARTO tiles</td><td></td></tr></table>
<table><tr><th>Built for this</th><th></th></tr>
<tr><td>Coordinator: rents GPUs across countries, hands out members, moves work off a lost GPU, destroys every instance, keeps the bill</td><td></td></tr>
<tr><td>Member starts from ECMWF's perturbations without its control run</td><td></td></tr>
<tr><td>Scoring against ECMWF's own 50-member ensemble, the GPU test, town products, receipts</td><td></td></tr></table>`;
  }

  // ---------------------------------------------------------------- map layer + timeline
  function timeline() {
    const days = $("#days");
    for (let d = 1; d <= 10; d++) {
      const b = el("button", `<span class="dw">Day </span>${d}`);
      b.addEventListener("click", () => setDay(d));
      days.appendChild(b);
    }
    $("#play").addEventListener("click", () => {
      if (playing) { clearInterval(playing); playing = null; $("#play").innerHTML = "&#9654;"; return; }
      $("#play").innerHTML = "&#10074;&#10074;";
      playing = setInterval(() => setDay(day % 10 + 1), 1100);
    });
    const stops = [[-40, "#915abe"], [-25, "#5a5ac8"], [-10, "#3c8cdc"], [0, "#5abed2"], [8, "#6ec88c"], [16, "#c8d25a"], [24, "#ebaa3c"], [32, "#e15a32"], [40, "#a01e3c"]];
    $("#legend").innerHTML = `Mean of the members, 2 m temperature (°C)<div class="scale">${stops.map((s) => `<i style="flex:1;background:${s[1]}"></i>`).join("")}</div><div class="ticks">${stops.filter((_, i) => i % 2 === 0).map((s) => `<span>${s[0]}</span>`).join("")}</div>`;
    setDay(1);
  }
  function setDay(d) {
    day = d;
    document.querySelectorAll("#days button").forEach((b, i) => b.classList.toggle("on", i + 1 === d));
    const r = site && site.live;
    if (!r || !r.date) { $("#layer-note").textContent = ""; return; }
    const url = `data/fields/${r.run_id}/t2m_d${String(d).padStart(2, "0")}.png`;
    if (overlay) overlay.forEach((o) => o.setUrl(url));
    else overlay = [-360, 0, 360].map((dx) => L.imageOverlay(url, [[-85, -180 + dx], [85, 180 + dx]], { opacity: 0.75, interactive: false }).addTo(map));
    const valid = new Date(Date.parse(r.date + "T00:00:00Z") + d * 864e5);
    $("#layer-note").textContent = valid.toUTCString().slice(0, 11) + " 00 UTC";
    if (towns && towns.current) townCard(towns.current);
  }

  // ---------------------------------------------------------------- towns
  async function loadTowns() {
    const r = site.live;
    if (!r || !r.towns) return null;
    if (!towns) {
      const idx = await (await fetch(`data/towns/${r.run_id}/index.json`)).json();
      towns = { idx, tiles: {}, current: null };
    }
    return towns;
  }
  function norm(s) { return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }
  async function search(q) {
    const hits = $("#hits"); hits.innerHTML = "";
    if (q.length < 2) return;
    const t = await loadTowns(); if (!t) return;
    const n = norm(q);
    const res = [];
    for (const row of t.idx) { if (norm(row[1]).startsWith(n)) { res.push(row); if (res.length >= 8) break; } }
    for (const row of res) {
      const li = el("li", `${esc(row[1])}<small>${esc(row[2])}</small>`);
      li.addEventListener("click", () => pick(row));
      hits.appendChild(li);
    }
  }
  async function pick(row) {
    $("#hits").innerHTML = ""; $("#q").value = row[1];
    map.setView([row[3], row[4]], Math.max(map.getZoom(), 5), { animate: false });
    if (window.innerWidth <= 760) map.panBy([0, Math.round(window.innerHeight * 0.26)], { animate: false });
    const t = await loadTowns();
    if (!t.tiles[row[5]]) t.tiles[row[5]] = await (await fetch(`data/towns/${site.live.run_id}/${row[5]}.json`)).json();
    t.current = { row, data: t.tiles[row[5]][String(row[0])] };
    townCard(t.current); show("town");
  }
  function townCard(cur) {
    const box = $("#tab-town"); box.innerHTML = "";
    const { row, data } = cur;
    if (!data) { box.appendChild(el("p", "No forecast for this town in this run.", "muted")); return; }
    box.appendChild(el("h3", `${esc(row[1])}, ${esc(row[2])} · 10 days from ${esc(site.live.date)}`));
    const lo = Math.min(...data.t[0]) - 2, hi = Math.max(...data.t[2]) + 2;
    const pct = (v) => ((v - lo) / (hi - lo)) * 100;
    for (let d = 0; d < data.t[1].length; d++) {
      const valid = new Date(Date.parse(site.live.date + "T00:00:00Z") + (d + 1) * 864e5);
      const r = el("div", "", "day-row");
      const ch = [];
      if (data.frost[d] > 0) ch.push(`frost ${Math.round(100 * data.frost[d])}%`);
      if (data.heat[d] > 0) ch.push(`heat ${Math.round(100 * data.heat[d])}%`);
      if (data.wind[d] > 0) ch.push(`strong wind ${Math.round(100 * data.wind[d])}%`);
      r.innerHTML = `<div${d + 1 === day ? ' style="color:var(--accent)"' : ""}>${valid.toUTCString().slice(0, 3)} ${valid.getUTCDate()}</div>
        <div><div class="bar"><i style="left:${pct(data.t[0][d])}%;right:${100 - pct(data.t[2][d])}%"></i><u style="left:${pct(data.t[1][d])}%"></u></div>
        <div class="chances">${data.t[0][d]}° to ${data.t[2][d]}° · wind ${data.w[1][d]} m/s${ch.length ? " · " + ch.join(" · ") : ""}</div></div>
        <div style="text-align:right"><b>${data.t[1][d]}°</b></div>`;
      box.appendChild(r);
    }
    box.appendChild(el("p", `Values at <b>00 UTC</b> each day (the model steps 24 h at a time), not the day's high and low. Bar = range of the middle 80% of the ${site.live.towns.members} members, line = middle member. Chances = share of members below 0 °C, above 35 °C, or with wind above 15 m/s. Nearest 0.25° land grid point.`, "how"));
  }
  map.on("click", async (e) => {
    const t = await loadTowns(); if (!t) return;
    let best = null, bd = 1e9;
    for (const row of t.idx) {
      const d = (row[3] - e.latlng.lat) ** 2 + ((((row[4] - e.latlng.lng + 540) % 360) - 180) * Math.cos((row[3] * Math.PI) / 180)) ** 2;
      if (d < bd) { bd = d; best = row; }
    }
    if (best && bd < 9) pick(best);
  });

  // ---------------------------------------------------------------- intro screen
  function recordGap() {
    if (!site.record || !site.record.table.length) return null;
    const g = site.record.table.filter((t) => [7, 10].includes(t.day) && ["Z500", "T850", "U10"].includes(t.field)).map((t) => (t.squall_ens_mean / t.ecmwf_ens_mean - 1) * 100);
    return [Math.max(0, Math.min(...g)), Math.max(...g)];
  }
  function intro() {
    const box = $("#intro-nums"); box.innerHTML = "";
    const g = recordGap(), sp = site.speed, r = site.live;
    const card = (big, text, href) => box.appendChild(el("div", `<b>${big}</b><span>${text}</span><a href="${REPO}/blob/master/${href}">receipt</a>`));
    if (g) card(`${g[0].toFixed(0)}-${g[1].toFixed(0)}%`, `from ECMWF's own 50-member ensemble at days 7 and 10, over ${site.record.table[0].starts} start dates`, "evidence/record/scores.json");
    if (sp) card(`${Math.round(sp.speedup)}x`, `faster than one GPU: ${sp.multi_forecasts} forecasts on ${sp.multi_gpus} rented GPUs in ${Math.round(sp.multi_minutes)} min`, "evidence/speed.json");
    if (r) card(money(r.cost), `for ${r.jobs_done} forecasts on ${r.hosts.filter((h) => h.jobs).length} GPUs in ${Math.round(r.minutes)} min, one destroyed on purpose`, `evidence/runs/${r.run_id}/bill.json`);
    const close = () => { $("#intro").hidden = true; };
    $("#intro-x").onclick = close;
    $("#intro").onclick = (e) => { if (e.target.id === "intro") close(); };
    $("#go-run").onclick = () => { close(); show("run"); startReplay(); };
    $("#go-town").onclick = () => { close(); show("town"); $("#q").focus(); };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
    if (location.hash !== "#map") $("#intro").hidden = false;
  }

  // ---------------------------------------------------------------- replay of the live run, from its real event log
  let rp = null;
  const iidOf = (name) => { const m = String(name || "").match(/-(\d+)$/); return m ? Number(m[1]) : null; };
  function replayState(t) {
    const r = site.live, st = {};
    for (const h of r.hosts) {
      let s = t < h.t0 ? "hidden" : "idle";
      for (const e of r.events) {
        if (e.min > t || iidOf(e.host) !== h.iid) continue;
        if (e.ev === "setup_ok") s = "working";
        if (e.ev === "kill_on_purpose" || e.ev === "lost") s = "lost";
        if (e.ev === "destroy" && s !== "lost") s = "done";
      }
      if (t >= h.t1 && s !== "lost") s = "done";
      st[h.iid] = s;
    }
    return st;
  }
  function replayDraw(t) {
    const r = site.live, st = replayState(t);
    gpuLayer.clearLayers();
    const seen = {};
    let done = 0, cost = 0;
    for (const h of r.hosts) {
      const n = r.done.filter((d) => d[0] <= t && d[1] === h.iid).length; done += n;
      cost += h.dph * Math.max(0, Math.min(t, h.t1) - h.t0) / 60;
      if (st[h.iid] === "hidden") continue;
      const k = h.lat + "," + h.lon; seen[k] = (seen[k] || 0) + 1; const [dy, dx] = ring(seen[k] - 1);
      const cls = { working: "work", lost: "lost", idle: "idle", done: "done" }[st[h.iid]];
      const icon = L.divIcon({ className: "", html: `<div class="gpu-dot ${cls}"></div>`, iconSize: [14, 14] });
      L.marker([h.lat + dy, h.lon + dx], { icon }).bindTooltip(`${esc(h.gpu)} · ${esc(h.geo || h.country)}<br>${esc(st[h.iid])} · ${n} forecasts`).addTo(gpuLayer);
    }
    rp.clock.textContent = `minute ${t.toFixed(1)} · ${done}/${r.jobs_done} · $${cost.toFixed(2)}`;
    let last = null;
    rp.rows.forEach((row) => { const on = row.min <= t + 1e-9; row.el.classList.toggle("dim", !on); row.el.classList.remove("now"); if (on) last = row; });
    if (last) {
      last.el.classList.add("now");
      if (rp.playing) {  // keep the current event in view inside the panel, under the pinned controls
        const pane = $("#tab-run"), top = last.el.offsetTop - pane.offsetTop;
        if (top > pane.scrollTop + pane.clientHeight - 40 || top < pane.scrollTop + 60) pane.scrollTop = top - pane.clientHeight / 2;
      }
    }
  }
  function fitHosts() {
    const pts = site.live.hosts.map((h) => [h.lat, h.lon]);
    const phone = window.innerWidth <= 760;
    map.fitBounds(L.latLngBounds(pts).pad(0.25), {
      paddingTopLeft: [20, phone ? 60 : 60],
      paddingBottomRight: phone ? [20, Math.round(window.innerHeight * 0.52) + 60] : [440, 90],
      maxZoom: 4, animate: false,
    });
  }
  function startReplay() {
    if (!rp) return;
    if (!rp.fitted) { fitHosts(); rp.fitted = true; }
    if (rp.t >= site.live.minutes) rp.t = 0;
    rp.playing = true; rp.btn.textContent = "Pause";
    clearInterval(rp.timer);
    rp.timer = setInterval(() => {
      rp.t = Math.min(site.live.minutes, rp.t + site.live.minutes / 360);
      rp.slider.value = rp.t; replayDraw(rp.t);
      if (rp.t >= site.live.minutes) stopReplay();
    }, 50);
  }
  function stopReplay() { if (!rp) return; rp.playing = false; clearInterval(rp.timer); rp.btn.textContent = rp.t >= site.live.minutes ? "Replay" : "Play"; }

  // ---------------------------------------------------------------- live run view (while a run is going)
  let liveTimer = null;
  async function liveTick() {
    let st;
    try { st = await (await fetch("data/live-status.json", { cache: "no-store" })).json(); } catch (e) { st = null; }
    if (!st || Date.now() / 1000 - st.t > 90) { if (liveTimer) { clearInterval(liveTimer); liveTimer = null; location.reload(); } return; }
    if (!liveTimer) {
      liveTimer = setInterval(liveTick, 3000);
      // a live run has no finished forecast yet: hide the previous run's map layer, legend and day bar
      if (overlay) overlay.forEach((o) => map.removeLayer(o));
      $("#timeline").style.display = "none"; $("#legend").style.display = "none";
    }
    const working = st.hosts.filter((h) => ["starting", "setup", "working"].includes(h.state));
    const countries = [...new Set(st.hosts.map((h) => h.country))];
    $("#lead").innerHTML = `<b>LIVE</b> run ${esc(st.run_id)} · <b>${st.jobs_done}</b> of ${st.jobs_total} forecasts · <b>${working.length}</b> GPUs on in <b>${countries.length}</b> countries · <b>${fmt(st.min, 1)} min</b> · <b>${money(st.spent)}</b> so far`;
    gpuLayer.clearLayers();
    const seen = {};
    for (const h of st.hosts) {
      const k = h.lat + "," + h.lon; seen[k] = (seen[k] || 0) + 1; const [dy, dx] = ring(seen[k] - 1);
      const cls = h.state === "lost" ? "lost" : h.state === "working" ? "work" : "";
      const icon = L.divIcon({ className: "", html: `<div class="gpu-dot ${cls}" style="${h.state === "done" ? "opacity:.35" : ""}"></div>`, iconSize: [14, 14] });
      L.marker([h.lat + dy, h.lon + dx], { icon }).bindTooltip(`${esc(h.country)} ${h.state === "lost" ? "lost" : h.done + "/" + (h.done + h.pending)}`, { permanent: true, direction: seen[k] % 2 ? "right" : "left", offset: [seen[k] % 2 ? 8 : -8, 0] }).addTo(gpuLayer);
    }
    const box = $("#tab-run"); box.innerHTML = "";
    box.appendChild(el("h3", "Live: every GPU in this run"));
    const t = el("table");
    t.innerHTML = "<tr><th>GPU</th><th>Where</th><th>State</th><th>Done</th><th>To do</th></tr>" +
      st.hosts.map((h) => `<tr><td>${esc(h.gpu)}</td><td>${esc(h.geo || h.country)}</td><td>${h.state === "lost" ? '<span style="color:var(--bad)">lost</span>' : esc(h.state)}</td><td>${h.done}</td><td>${h.pending}</td></tr>`).join("");
    box.appendChild(t);
    box.appendChild(el("h3", "Events"));
    const ev = el("div", "", "ev");
    for (const e of st.events.slice().reverse()) ev.appendChild(el("div", `<span>${fmt(e.min, 1)}</span> <span class="${e.ev === "lost" || e.ev === "kill_on_purpose" ? "k" : ""}">${esc(e.ev)} ${esc(e.host || e.to || "")} ${esc(e.why || "")}${e.jobs ? " · " + e.jobs + " jobs" : ""}</span>`));
    box.appendChild(ev);
    show("run");
  }

  // ---------------------------------------------------------------- boot
  let timer = null;
  $("#q").addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => search(e.target.value.trim()), 120); });
  $("#q").addEventListener("keydown", (e) => { if (e.key === "Enter") { const f = $("#hits li"); if (f) f.click(); } });
  tabs();
  fetch("data/site.json", { cache: "no-cache" }).then((r) => r.json()).then((s) => {
    site = s; lead(); runTab(); scoreTab(); gpuTab(); dailyTab(); howTab(); timeline(); liveTick(); intro();
  }).catch(() => { $("#lead").textContent = "Data did not load. Reload the page."; });
})();
