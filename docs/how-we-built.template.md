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

{{GPUTEST}}

## 7. The spread fix: found, improved, tested on dates it never saw

{{SPREADFIX}}

## 8. The page and the receipts

The page is static: it is built from the run files and served as plain files, so what a judge sees is exactly
what the runs produced. Every number on it and in the README comes from a file in [`evidence/`](../evidence/), and
`squall verify` re-checks all of them from a fresh clone in about 30 seconds.

## The commits, in order

{{COMMITS}}
