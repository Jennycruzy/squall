# How we built Squall

Squall was built in stages, and every stage had to pass a test before the next one started. The rule for each
test was written down before the test ran. When something broke, the fix was never just the fix: it was a guard
in the code or a check that runs every time, so the same failure cannot cost money twice. This page is that
story, with the receipt for each step.

## 1. Prove the idea before writing the product (28-29 Nov, free CPUs)

Nothing was built until these passed. Each had a written pass rule first.

| Test | Question | Result |
|---|---|---|
| T1 | Can Pangu-Weather, fed only ECMWF's free open data, forecast one day ahead close to ECMWF's own forecast? | Yes. 500 hPa height error 47.5 against ECMWF's 43.5 (m²/s²); "no change" would be 667. Run on a free CPU. |
| T2 | Does an 8-member ensemble from ECMWF's perturbations beat a single run at day 5, and land near ECMWF's 8-member mean? | Yes. Average beat the single run on 4 of 4 fields; within the rule's 25% of ECMWF. |
| T3 | Does the same forecast come out different on different GPU models? | Slightly: 3.2% of the forecast spread after 10 days, on 3 GPU models (later widened, section 6). |
| T4 | Is it fast and cheap enough on rented GPUs? | One 10-day forecast: 17 s on an RTX 3090, 12 s on a 4090, 24 s on a V100. |
| T5 | When does ECMWF's open data appear each day? | About 7 h 35 min after the 00 UTC start, so a same-day run works. |

One finding changed the design here: ECMWF's open data has **no control run**, only the 50 perturbed members.
So member starts are built as the HRES start plus each member's difference from the 50-member mean.

## 2. Build the pieces, test them offline

[`e4bc11e`](https://github.com/Jennycruzy/squall/commit/e4bc11e) - the GPU runner, the coordinator, scoring and
receipts, with offline tests for the maths (grid orientation, latitude weights, RMSE, perturbations).
The coordinator was written so that every exit path destroys every rented GPU: normal end, error, time cap,
budget cap, a signal, and a separate watchdog that runs every 2 minutes on its own.

## 3. A paid dry run, with a GPU destroyed on purpose

Two GPUs, four forecasts, one GPU destroyed by hand in the middle ([dry2](../evidence/runs/dry2/)). It found two
real bugs, each fixed with a guard:
- a "file not written yet" was read as "host unreachable" and dropped healthy GPUs: now only ssh's own failure
  code counts;
- a finished GPU was released half a second before another was found lost: now one idle GPU stays on standby
  while any other still has work.

## 4. The record: 10 start dates, 500 forecasts

The scoring rule was committed first ([PROTOCOL-RECORD.txt](../evidence/PROTOCOL-RECORD.txt)). Ten GPUs in eight
countries ran it ([record](../evidence/runs/record/)). Along the way:
- three GPUs could not download the model (a mirror stalled at 0 bytes/s): they were dropped at the setup limit
  and replaced automatically; downloads now abort below 1 MB/s and switch source;
- one RTX 3090 Ti ran at 193 s per forecast instead of 17-25 s: slow GPUs now lose their queue to the others;
- the run cost $1.80 at Vast's hourly rates but **$2.74 on Vast's invoice** (disk and download charges): every
  cost Squall shows now comes from the invoice, and the budget cap counts disk and download.

## 5. The live run and the speed-up

[live-2026-11-29](../evidence/runs/live-2026-11-29/): 51 forecasts on 8 GPUs, one destroyed on purpose at minute
10.1, declared lost 84 s later, its forecasts finished elsewhere, $0.63 on the invoice.

Then the fan-out had to earn its keep. Each GPU had been downloading all 1.4 GB of ECMWF's ensemble just to
compute its mean. Now the coordinator computes that mean **once** per date and every GPU downloads only its own
members (about 30 MB each) in the background while it works. A complete one-GPU run of the same date
([speed-1gpu](../evidence/runs/speed-1gpu/)) gave the rate to compare against: the record was
**4.05x faster than one GPU** ([speed.json](../evidence/speed.json), recomputed by `squall verify`).

The one time a code change was shipped to rented GPUs without running it first, a removed function crashed all
of them at setup and the money was lost. Since then, before any paid run:
1. a test fails if the GPU runner calls any name that does not exist;
2. the exact GPU code runs end to end on a CPU with real ECMWF data and a stand-in model
   ([host_cpu_check.py](../deploy/host_cpu_check.py));
3. one GPU goes first (a canary), and the rest are rented only after it finishes a real forecast;
4. a code error on any GPU stops the whole run within a minute; a GPU's own network failure only loses that GPU.

## 6. The wider GPU test

**Repeated on 3 more start dates and 5 rented GPUs** (rule written first: [PROTOCOL-GPU-TEST.txt](../evidence/PROTOCOL-GPU-TEST.txt)):

| GPU pair | Day-10 gap / ECMWF spread |
|---|---|
| RTX 3090 (machine A) · Tesla V100 | 2.5% |
| RTX 3090 (machine B) · Tesla V100 | 2.5% |
| RTX 4090 · Tesla V100 | 2.5% |
| RTX 3090 (machine A) · RTX 3090 (machine B) | identical |
| RTX 3090 (machine A) · RTX 4090 | identical |
| RTX 3090 (machine B) · RTX 4090 | identical |

RTX 3090 (machine A), RTX 3090 (machine B), RTX 4090 produced **bit-identical** 10-day forecasts on every date; only the older Tesla V100 differs, by 2.5% of the spread. Verdict by the rule: **small**. Two different RTX 3090 machines agree exactly, so the gap comes from the GPU model, not the machine (control holds). Did not run: RTX A5000 (the host could not download the model; a faster model source was added after this). Every pair, date and day: [summary.json](../evidence/gpu-test/summary.json).

The 3090 and 4090 gave bit-identical fields; the V100 differs. Re-running on the same GPU gave identical fields (repeat gap 0), so the gap comes from the GPU model, not run-to-run noise. Rule written before the run: under 10% of the spread = small.

First test: start 2026-11-18 00 UTC, one member, each GPU twice. GPUs: RTX 3090, RTX 4090, Tesla V100-SXM2-32GB. Hashes of each GPU's day-10 field and the full results: [evidence/butterfly](../evidence/butterfly/).

## 7. The spread fix: found, improved, tested on dates it never saw

The record showed Squall's members fanning out less than their error (see *Spread and error* above). The fix: widen the starting perturbations by a factor alpha. The rule was committed before any run ([PROTOCOL-SPREAD.txt](../evidence/PROTOCOL-SPREAD.txt)): choose alpha on two tuning dates, then test it on 3 dates it never saw, 20 members each, against the record's own members 1-20.

- **Tuning** (3 and 9 Nov): gap from a well-tuned ensemble, mean |1 - spread/error|: alpha 1 = 0.30, alpha 1.5 = 0.18, alpha 2.0 = 0.14. Chosen: **2**.
- **Held-out test** (13, 15, 19 Nov): gap **0.33 → 0.13** (61% smaller); CRPS, averaged over days 1-10, lower on all four fields: **yes**; largest rise in the error of the average at days 5 and 10: **+5.3%**.
- **Verdict by the rule: IMPROVED**, not FIXED: the rule allowed the error of the average to rise by at most 3% at days 5 and 10, and it rose 5.3% for 500 hPa height at day 5. At day 10 the error of the average fell for 500 hPa height and wind.

| Field | Day | spread/error before | after | CRPS before | after | error of average before | after |
|---|---|---|---|---|---|---|---|
| 2 m temperature | 1 | 0.45 | 0.82 | 0.456 | 0.456 | 0.861 | 0.914 |
| 2 m temperature | 5 | 0.51 | 0.76 | 0.798 | 0.751 | 1.581 | 1.589 |
| 2 m temperature | 10 | 0.75 | 0.87 | 1.108 | 1.064 | 2.258 | 2.253 |
| 850 hPa temperature | 1 | 0.44 | 0.74 | 0.465 | 0.455 | 0.805 | 0.854 |
| 850 hPa temperature | 5 | 0.65 | 0.93 | 0.853 | 0.822 | 1.635 | 1.661 |
| 850 hPa temperature | 10 | 0.84 | 0.95 | 1.390 | 1.338 | 2.817 | 2.798 |
| 10 m wind | 1 | 0.45 | 0.76 | 0.635 | 0.615 | 1.134 | 1.198 |
| 10 m wind | 5 | 0.67 | 0.90 | 1.212 | 1.177 | 2.426 | 2.489 |
| 10 m wind | 10 | 0.82 | 0.94 | 1.720 | 1.648 | 3.512 | 3.409 |
| 500 hPa height | 1 | 0.73 | 1.20 | 26.993 | 29.209 | 48.012 | 55.033 |
| 500 hPa height | 5 | 0.72 | 1.06 | 122.114 | 122.624 | 282.233 | 297.280 |
| 500 hPa height | 10 | 0.85 | 1.04 | 271.363 | 250.322 | 612.875 | 573.764 |

CRPS (continuous ranked probability score) scores the whole ensemble, not just its average; lower is better. Every row, date and day: [test.json](../evidence/spread/test.json); the choice: [tune.json](../evidence/spread/tune.json).

## 8. The page and the receipts

The page is static: it is built from the run files and served as plain files, so what a judge sees is exactly
what the runs produced. Every number on it and in the README comes from a file in [`evidence/`](../evidence/), and
`squall verify` re-checks all of them from a fresh clone in about 30 seconds.

## The commits, in order

| Commit | Time | What |
|---|---|---|
| [`e4bc11e`](https://github.com/Jennycruzy/squall/commit/e4bc11e) | 29 Nov 13:03 UTC | Forecast runner, coordinator, scoring and receipts |
| [`97fd1cc`](https://github.com/Jennycruzy/squall/commit/97fd1cc) | 29 Nov 13:22 UTC | Page, town tiles, GPU test data and rain record job |
| [`d311ad8`](https://github.com/Jennycruzy/squall/commit/d311ad8) | 29 Nov 15:10 UTC | 10-date record, live run, receipts and README |
| [`8bfdfc5`](https://github.com/Jennycruzy/squall/commit/8bfdfc5) | 29 Nov 15:18 UTC | Include per-run receipts in evidence |
| [`5d4e96a`](https://github.com/Jennycruzy/squall/commit/5d4e96a) | 29 Nov 15:20 UTC | Test workflow, daily list and scoring of the live run |
| [`9adbd1e`](https://github.com/Jennycruzy/squall/commit/9adbd1e) | 29 Nov 16:30 UTC | Shared ensemble mean, measured speed-up, land points, judge path |
| [`2c1fd3a`](https://github.com/Jennycruzy/squall/commit/2c1fd3a) | 29 Nov 16:30 UTC | Default SSH key path |
| [`0752a2b`](https://github.com/Jennycruzy/squall/commit/0752a2b) | 29 Nov 16:36 UTC | README opens with the live page, a 60-second check and the numbers it proves |
| [`aed0f1b`](https://github.com/Jennycruzy/squall/commit/aed0f1b) | 29 Nov 16:58 UTC | Static build of the page for Vercel |
| [`7702ea2`](https://github.com/Jennycruzy/squall/commit/7702ea2) | 29 Nov 17:09 UTC | Point the live page links at the Vercel site |
| [`734012e`](https://github.com/Jennycruzy/squall/commit/734012e) | 29 Nov 20:03 UTC | Page polish: smooth map layer, header links, readable run log, phone town view, link previews |
| [`522f46a`](https://github.com/Jennycruzy/squall/commit/522f46a) | 29 Nov 20:21 UTC | Intro screen, replay of the live run from its event log, score charts |
| [`6ac7d24`](https://github.com/Jennycruzy/squall/commit/6ac7d24) | 29 Nov 20:23 UTC | README page tour covers the intro, replay and charts; preview image shows the intro |
| [`c6aafa0`](https://github.com/Jennycruzy/squall/commit/c6aafa0) | 29 Nov 20:29 UTC | Rules for the wider GPU test and the spread fix, written before the runs |
| [`6c3a911`](https://github.com/Jennycruzy/squall/commit/6c3a911) | 29 Nov 21:32 UTC | Wider GPU test, spread fix with held-out test, how we built it |
| [`f482a3d`](https://github.com/Jennycruzy/squall/commit/f482a3d) | 30 Nov 03:08 UTC | Demo video: the live run, the replay, the results and squall verify, real footage |
| [`57dfb34`](https://github.com/Jennycruzy/squall/commit/57dfb34) | 30 Nov 03:16 UTC | Video ends with what we built and what we reused |
| [`0eba2da`](https://github.com/Jennycruzy/squall/commit/0eba2da) | 30 Nov 03:23 UTC | Video under two minutes with one closing card |
| [`0fbdd84`](https://github.com/Jennycruzy/squall/commit/0fbdd84) | 30 Nov 03:31 UTC | Remove the video file from the site |
| [`36ad3d9`](https://github.com/Jennycruzy/squall/commit/36ad3d9) | 30 Nov 03:51 UTC | Judges start here; verify and run steps work on a clean machine |
