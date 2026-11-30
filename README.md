# Squall

**50 AI weather forecasts on GPUs rented by the minute, scored side by side with Europe's supercomputer ensemble.**

[![tests](https://github.com/Jennycruzy/squall/actions/workflows/tests.yml/badge.svg)](https://github.com/Jennycruzy/squall/actions/workflows/tests.yml)

Europe's weather centre runs 50 forecasts at once on a supercomputer. Squall runs the same kind of 50-member ensemble, from ECMWF's own starting points, on GPUs rented by the minute on Vast. Over 10 start dates its average came within 1-4% of ECMWF's own 50-member ensemble at days 7 and 10 for upper-air height, temperature and wind; 10 rented GPUs made the 500-member record 4x faster than one GPU, for $2.78.

### [Open the live page](https://squall-app.vercel.app) · [Verify it in 60 seconds](#verify-it-in-60-seconds-no-account-no-keys) · [How we built it](docs/HOW-WE-BUILT.md) · [Receipts](docs/RECEIPTS.md)

> ## Judges: start here (3 minutes)
>
> 1. **Open the live page: [squall-app.vercel.app](https://squall-app.vercel.app)** (1 min). Press **Watch the run** to replay the live run, including the GPU destroyed on purpose; then open the **Score**, **GPU test** and **Town** tabs.
> 2. **Re-check every number on your own machine** (1 min, no account or keys): the three commands in [Verify it in 60 seconds](#verify-it-in-60-seconds-no-account-no-keys). It ends with `VERIFY OK`.
> 3. **Read [what it proves](#what-it-proves-each-number-with-its-receipt)** (1 min): each number links to the file it comes from. How it was built, step by step: [docs/HOW-WE-BUILT.md](docs/HOW-WE-BUILT.md).

[![The live page: the run on a map, every rented GPU, the score against ECMWF](docs/page.png)](https://squall-app.vercel.app)

## Verify it in 60 seconds (no account, no keys)

Needs Python 3.10 or newer and git. Paste into a terminal (macOS or Linux):

```bash
git clone --depth 1 https://github.com/Jennycruzy/squall && cd squall
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[test]" && pytest -q && squall verify
```

You will see (abridged):

```
sha256: 111 files ok
record: 10 start dates, 500 ensemble members
speed: 51 forecasts on 1 GPU took 26.6 min; 507 on 10 GPUs took 65.3 min = 4.05x faster than one GPU at the measured rate
spread fix: gap 0.33 -> 0.13 on held-out dates, verdict IMPROVED
GPU test: worst different-model gap 2.5% of spread at day 10, verdict SMALL
GPU busy: 4.93 h on 38 hosts (nvidia-smi, >= 50% utilisation)
VERIFY OK
```

That one command checks the sha256 of every receipt in [`evidence/`](evidence/), recomputes the whole score table
from the per-date rows, recomputes the speed-up from the two run manifests, and sums the GPU work from the
nvidia-smi logs. Change one byte of any receipt and it prints `VERIFY FAILED`.

## What it proves, each number with its receipt

| Number | What it means | Receipt |
|---|---|---|
| **1-4%** | how much more error Squall's 50-member average has than ECMWF's own 50-member ensemble, days 7 and 10, height / upper-air temperature / wind, mean of 10 start dates | [scores.json](evidence/record/scores.json) |
| **500 members, 10 dates** | the record: 1-19 Nov 2026, every other day, each date 50 members + 1 single run, scored against what happened | [scores.json](evidence/record/scores.json) |
| **4.0x** | 507 forecasts on 10 rented GPUs in 65 min, against 51 forecasts on one Tesla V100 in 26.6 min | [speed.json](evidence/speed.json) |
| **3.2%** | how far the same 10-day forecast drifts between GPU models, as a share of ECMWF's ensemble spread | [butterfly.json](evidence/butterfly/butterfly.json) |
| **51 forecasts, 8 GPUs, 4 countries, 22 min, $0.63** | the live run of 2026-11-29 (cost from Vast's invoice) | [manifest.json](evidence/runs/live-2026-11-29/manifest.json) · [bill.json](evidence/runs/live-2026-11-29/bill.json) |
| **2.5% / identical** | GPU test on 3 more dates: RTX 3090 (machine A), RTX 3090 (machine B), RTX 4090 gave bit-identical forecasts; the worst pair of different models differs by this share of ECMWF's spread at day 10 (verdict: small) | [summary.json](evidence/gpu-test/summary.json) |
| **0.33 → 0.13** | the spread fix on 3 held-out dates: gap between spread and error, before and after widening the perturbations 2x (verdict: IMPROVED) | [test.json](evidence/spread/test.json) |
| **minute 10.1 → 11.5** | in the live run a GPU was destroyed on purpose; the coordinator declared it lost 84 s later, its 7 forecasts finished on another GPU, and all 51 completed | [events.jsonl](evidence/runs/live-2026-11-29/events.jsonl) |
| **0 instances left** | after every run the coordinator lists Vast instances until none with the run's label remains | `end_check` lines in each run's `events.jsonl` |
| **4.93 GPU-hours** | real GPU work for this project (nvidia-smi, 50%+ utilisation, every 10 s, 38 hosts) | [gpu_busy.json](evidence/gpu_busy.json) |
| **$4.51** | every run listed in this README, from Vast's invoice | `bill.json` in each [run folder](evidence/runs/) |

## On the live page (1 minute)

- **First screen:** the headline and three numbers, each with its receipt. **Watch the run** starts the replay; **Find your town** opens the forecast.
- **Run:** press **Play** to replay the live run minute by minute from its real event log: GPUs starting country by country, forecasts finishing, the GPU destroyed on purpose turning red at minute 10.1, its work moving, and the running cost. Every rented GPU, where it was and what it cost is in the table.
- **Score:** error by forecast day for Squall's 50, ECMWF's 50 and ECMWF's single forecast (hover for values), then the full tables, over 10 start dates.
- **GPU test:** does the GPU you rent change the forecast?
- **Town:** type any of 34,253 towns for a 10-day forecast (values at 00 UTC) with its range across the members and the chance of frost, heat or strong wind. Press ▶ on the day bar to play the 10 days of the members' average.
- **Runs:** every run with its Vast invoice, and the measured speed-up of many GPUs over one.

## The problem

Big weather centres run ensembles (many forecasts from slightly different starting points) because one forecast cannot tell you how sure it is. ECMWF runs 50 at a time on a supercomputer. A small national weather office, a university or a farm co-op has no supercomputer, so it gets one forecast or none.

## What Squall does

- **A run.** One command takes a Vast API key and a budget. It rents GPUs in several countries (at most two per country), gives each its share of 51 forecasts (ECMWF's main start plus each of ECMWF's 50 perturbations), keeps going when a GPU is lost, pulls the results, destroys every GPU, checks that none is left and writes the bill.
- **A record.** The same run over 10 past start dates, scored against what happened, so no number rests on one lucky day.
- **Two measured findings.** How much the GPU model changes a forecast, next to the real forecast uncertainty; and what renting many GPUs buys in time.
- **A page.** The run on a map, the score, the GPU test, and a 10-day forecast with its range and chances for 34,253 towns.

## Results: Squall against ECMWF

10 start dates (1-19 Nov 2026, every other day), 500 ensemble members plus one single run per date, run on 10 rented GPUs in 8 countries (CA, CZ, ES, FR, NO, RS, UA, US) for $2.78 on Vast's invoice. Error against ECMWF's analysis (lower is better), mean over the start dates; the min-max across dates is in [scores.json](evidence/record/scores.json).

| Field | Day | Squall 50-member mean | ECMWF 50-member mean | vs ECMWF 50 | ECMWF single (HRES) | Squall single | No change |
|---|---|---|---|---|---|---|---|
| 500 hPa height (m²/s²) | 1 | 47.09 | 40.43 | +16% | 42.58 | 46.08 | 618.42 |
| 500 hPa height (m²/s²) | 3 | 126.07 | 113.13 | +11% | 118.87 | 126.60 | 886.94 |
| 500 hPa height (m²/s²) | 5 | 255.22 | 239.10 | +7% | 262.56 | 270.92 | 1022.30 |
| 500 hPa height (m²/s²) | 7 | 406.76 | 401.44 | +1% | 472.51 | 458.95 | 1087.89 |
| 500 hPa height (m²/s²) | 10 | 595.80 | 577.63 | +3% | 747.47 | 742.48 | 1103.42 |
| 850 hPa temperature (K) | 1 | 0.80 | 0.68 | +19% | 0.74 | 0.80 | 3.04 |
| 850 hPa temperature (K) | 3 | 1.15 | 1.04 | +11% | 1.18 | 1.18 | 4.19 |
| 850 hPa temperature (K) | 5 | 1.59 | 1.47 | +9% | 1.71 | 1.71 | 4.52 |
| 850 hPa temperature (K) | 7 | 2.09 | 2.02 | +4% | 2.43 | 2.40 | 4.68 |
| 850 hPa temperature (K) | 10 | 2.72 | 2.62 | +4% | 3.37 | 3.35 | 4.70 |
| 2 m temperature (K) | 1 | 0.87 | 0.65 | +33% | 0.74 | 0.87 | 1.92 |
| 2 m temperature (K) | 3 | 1.21 | 0.94 | +29% | 1.07 | 1.22 | 2.79 |
| 2 m temperature (K) | 5 | 1.53 | 1.23 | +24% | 1.43 | 1.60 | 3.16 |
| 2 m temperature (K) | 7 | 1.83 | 1.58 | +16% | 1.90 | 2.02 | 3.33 |
| 2 m temperature (K) | 10 | 2.23 | 1.91 | +16% | 2.45 | 2.56 | 3.43 |
| 10 m wind (m/s) | 1 | 1.14 | 1.00 | +14% | 1.14 | 1.14 | 4.17 |
| 10 m wind (m/s) | 3 | 1.67 | 1.57 | +6% | 1.82 | 1.72 | 5.06 |
| 10 m wind (m/s) | 5 | 2.28 | 2.21 | +3% | 2.65 | 2.51 | 5.32 |
| 10 m wind (m/s) | 7 | 2.81 | 2.77 | +1% | 3.44 | 3.32 | 5.53 |
| 10 m wind (m/s) | 10 | 3.43 | 3.37 | +2% | 4.48 | 4.31 | 5.59 |

Wording by the rule fixed before the record ran ([PROTOCOL-RECORD.txt](evidence/PROTOCOL-RECORD.txt)), day 10:

- 500 hPa height: within 3% of ECMWF's ensemble mean; beats ECMWF's single forecast, 20% lower error (10 of 10 starts).
- 850 hPa temperature: within 4% of ECMWF's ensemble mean; beats ECMWF's single forecast, 19% lower error (10 of 10 starts).
- 2 m temperature: within 16% of ECMWF's ensemble mean; beats ECMWF's single forecast, 9% lower error (10 of 10 starts).
- 10 m wind: within 2% of ECMWF's ensemble mean; beats ECMWF's single forecast, 24% lower error (10 of 10 starts).

An ensemble average is expected to beat a single forecast at long range (ECMWF's own does, by 22-25% at day 10), so the comparison that matters is with ECMWF's 50-member ensemble. Scope: one three-week window in northern-hemisphere autumn. Truth is ECMWF's own analysis, which favours ECMWF.

### Spread and error

Spread is how far the members fan out; for a well-tuned ensemble it matches the error of the average (ratio near 1).

| Field | Day | Squall spread / error | ECMWF spread / error |
|---|---|---|---|
| 500 hPa height | 1 | 0.74 | 1.05 |
| 500 hPa height | 5 | 0.80 | 1.03 |
| 500 hPa height | 10 | 0.87 | 0.98 |
| 850 hPa temperature | 1 | 0.45 | 0.94 |
| 850 hPa temperature | 5 | 0.68 | 0.96 |
| 850 hPa temperature | 10 | 0.86 | 0.97 |
| 2 m temperature | 1 | 0.45 | 0.90 |
| 2 m temperature | 5 | 0.51 | 0.91 |
| 2 m temperature | 10 | 0.73 | 0.99 |
| 10 m wind | 1 | 0.46 | 1.06 |
| 10 m wind | 5 | 0.72 | 1.00 |
| 10 m wind | 10 | 0.86 | 0.99 |

Squall's members fan out less than its error (ratio below 1), as the Pangu-Weather authors also report for perturbed-start ensembles. ECMWF's ensemble also perturbs the model itself, which a single AI model run from perturbed starts does not; that is the main reason its spread is wider and its 2 m temperature closer. We fixed most of the gap: see *The spread fix* below.

## Does the GPU you rent change the forecast?

No, not in any way that matters. The same forecast run on an RTX 3090, an RTX 4090 and a Tesla V100 drifts apart by 18.3 m²/s² in 500 hPa height after 10 days. ECMWF's own ensemble spread that day was 569. That is 3.2%, so mixing marketplace GPUs is safe for an ensemble.

| Day | Gap between GPU models, 500 hPa height (m²/s²) | ECMWF ensemble spread | Gap / spread |
|---|---|---|---|
| 1 | 0.3 | 42 | 0.8% |
| 3 | 0.9 | 127 | 0.7% |
| 5 | 1.9 | 253 | 0.8% |
| 7 | 5.1 | 403 | 1.3% |
| 10 | 18.3 | 569 | 3.2% |

**Repeated on 3 more start dates and 5 rented GPUs** (rule written first: [PROTOCOL-GPU-TEST.txt](evidence/PROTOCOL-GPU-TEST.txt)):

| GPU pair | Day-10 gap / ECMWF spread |
|---|---|
| RTX 3090 (machine A) · Tesla V100 | 2.5% |
| RTX 3090 (machine B) · Tesla V100 | 2.5% |
| RTX 4090 · Tesla V100 | 2.5% |
| RTX 3090 (machine A) · RTX 3090 (machine B) | identical |
| RTX 3090 (machine A) · RTX 4090 | identical |
| RTX 3090 (machine B) · RTX 4090 | identical |

RTX 3090 (machine A), RTX 3090 (machine B), RTX 4090 produced **bit-identical** 10-day forecasts on every date; only the older Tesla V100 differs, by 2.5% of the spread. Verdict by the rule: **small**. Two different RTX 3090 machines agree exactly, so the gap comes from the GPU model, not the machine (control holds). Did not run: RTX A5000 (the host could not download the model; a faster model source was added after this). Every pair, date and day: [summary.json](evidence/gpu-test/summary.json).

The 3090 and 4090 gave bit-identical fields; the V100 differs. Re-running on the same GPU gave identical fields (repeat gap 0), so the gap comes from the GPU model, not run-to-run noise. Rule written before the run: under 10% of the spread = small.

First test: start 2026-11-18 00 UTC, one member, each GPU twice. GPUs: RTX 3090, RTX 4090, Tesla V100-SXM2-32GB. Hashes of each GPU's day-10 field and the full results: [evidence/butterfly](evidence/butterfly/).

## The spread fix: found, improved, tested on dates it never saw

The record showed Squall's members fanning out less than their error (see *Spread and error* above). The fix: widen the starting perturbations by a factor alpha. The rule was committed before any run ([PROTOCOL-SPREAD.txt](evidence/PROTOCOL-SPREAD.txt)): choose alpha on two tuning dates, then test it on 3 dates it never saw, 20 members each, against the record's own members 1-20.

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

CRPS (continuous ranked probability score) scores the whole ensemble, not just its average; lower is better. Every row, date and day: [test.json](evidence/spread/test.json); the choice: [tune.json](evidence/spread/tune.json).

## What renting many GPUs buys

One Tesla V100 ran all 51 forecasts of a start date in **26.6 min** ([speed-1gpu](evidence/runs/speed-1gpu/manifest.json)), setup and downloads included: 31 s per forecast. The record's 507 forecasts took **65.3 min** on 10 rented GPUs; at the one-GPU rate they would take 4.4 hours. That is **4.05x** faster ([speed.json](evidence/speed.json), recomputed by `squall verify`).

Renting more GPUs does not shrink the fixed part of each GPU's time: about 2 minutes to start, install and load the model. The gain grows with the work per GPU, which is why the record (51 forecasts per GPU) gains far more than one 51-forecast date spread over 8 GPUs.

## How we built it

Every stage had to pass a test before the next one started, and every test's rule was committed before the test ran.

| Stage | What had to pass | Receipt |
|---|---|---|
| 1. Idea tests on free CPUs | Pangu from ECMWF's free data forecasts close to ECMWF; an 8-member ensemble beats one run | [HOW-WE-BUILT.md](docs/HOW-WE-BUILT.md#1-prove-the-idea-before-writing-the-product-28-29-nov-free-cpus) |
| 2. Offline tests | 30 tests: grid maths, scoring, CRPS, budget, lost-host and crash handling | [tests/](tests/) |
| 3. Paid dry run | 2 GPUs, one destroyed on purpose, every instance destroyed at the end | [dry2](evidence/runs/dry2/) |
| 4. The record | 10 dates, rule committed first | [PROTOCOL-RECORD.txt](evidence/PROTOCOL-RECORD.txt) |
| 5. Live run and speed-up | recovery on camera; 4x measured against one GPU | [speed.json](evidence/speed.json) |
| 6. GPU test, wider | verdict small, control holds | [PROTOCOL-GPU-TEST.txt](evidence/PROTOCOL-GPU-TEST.txt) |
| 7. Spread fix | tuned on 2 dates, tested on 3 unseen: gap 61% smaller, IMPROVED | [PROTOCOL-SPREAD.txt](evidence/PROTOCOL-SPREAD.txt) |

Before any paid GPU run, four gates: a test that fails if the GPU code calls a missing name; the exact GPU code run end to end on a CPU with real data; one canary GPU first; a code error on any GPU stops the whole run within a minute. Each was added after a real failure, and each failure is in the story.

Full story with every receipt: **[docs/HOW-WE-BUILT.md](docs/HOW-WE-BUILT.md)**.

## How it works

```
                 squall run  (coordinator: any small always-on machine)
                  |  0. once per start date: mean of ECMWF's 50 perturbed starts, published as one file
                  |  1. rent N GPUs on Vast, at most 2 per country, cheapest all-in price
                  |     (GPU + disk + download charges), skipping hosts with costly bandwidth
                  |  2. send each its jobs: "mem <date> <member>" (and "ref <date>" for scoring)
     +------------+------------+-------------- ... --+
   GPU (US)     GPU (FR)     GPU (NO)              GPU (UA)
   model from the faster of two mirrors (sha256 checked)
   its own members only (~30 MB each, fetched in the background while the GPU works)
   member start = HRES start + (ENS member m - mean of the 50 members)
   Pangu-Weather, 10 x 24 h on the GPU; reduce on the host: 1-degree fields, town values, nvidia-smi log
     +------------+------------+-------------- ... --+
                  |  3. heartbeat every 10 s; no change for 90 s or 3 failed ssh calls -> host lost
                  |     -> its unfinished jobs go to an idle host, else a newly rented one
                  |  4. a host 3x slower than the rest loses its queue; idle hosts take work from busy ones
                  |  5. a code error on any host stops the whole run at once (no paying for idle GPUs)
                  |  6. all jobs in -> destroy every instance -> list instances until none is left
                  v
   score vs ECMWF analyses -> town tiles + map images -> static page;  bill from Vast's invoices
```

Every job writes `DONE <job>` or `FAIL <job> | <reason>`; the coordinator matches exact markers only. A failed job is retried once elsewhere. Budget and time caps are enforced in code (the budget counts GPU, disk and expected download charges), and a separate watchdog (cron, every 2 minutes) destroys any `squall-*` instance past its run's deadline.

## Run it yourself

This rents GPUs on **your** Vast account and spends your credit (about $0.60-1.00 for 51 forecasts on 8 GPUs).

```bash
git clone https://github.com/Jennycruzy/squall && cd squall
python3 -m venv .venv && . .venv/bin/activate && pip install -e .
export VAST_API_KEY=...                    # Vast: Account > API keys
export SQUALL_SSH_KEY=~/.ssh/id_ed25519    # the private half of an SSH key added to your Vast account
squall run --date 2026-11-29 --members 50 --gpus 8 --budget 1.00 --run-id myrun    # one 00 UTC start, 51 forecasts
squall run --dates 2026-11-01,2026-11-03 --members 50 --budget 0.80 --run-id myrecord   # past starts, one GPU each, scored
squall score myrecord
squall page --www ./site --live myrun --record myrecord && python3 -m http.server -d site 8000
```

Every GPU it rents is labelled `squall-<run-id>` and destroyed when the run ends; `--budget` and `--max-minutes`
are hard caps. Without `--prep-dir` each GPU computes the ECMWF ensemble mean itself (one extra download per GPU);
with `--prep-dir <folder> --files-url <public URL of that folder's parent>` the coordinator computes it once and
the GPUs download it.

## Check it yourself, full output

```bash
git clone --depth 1 https://github.com/Jennycruzy/squall && cd squall
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
pytest -q
squall verify
```

Expected output (abridged):

```
sha256: 111 files ok
record: 10 start dates, 500 ensemble members
  Z500  day 10: Squall 50  595.80 | ECMWF single  747.47 -> beats ECMWF's single forecast, 20% lower error (10 of 10 starts) | ECMWF 50  577.63 -> within 3% of ECMWF's ensemble mean
  T850  day 10: Squall 50    2.72 | ECMWF single    3.37 -> beats ECMWF's single forecast, 19% lower error (10 of 10 starts) | ECMWF 50    2.62 -> within 4% of ECMWF's ensemble mean
  T2m   day 10: Squall 50    2.23 | ECMWF single    2.45 -> beats ECMWF's single forecast, 9% lower error (10 of 10 starts) | ECMWF 50    1.91 -> within 16% of ECMWF's ensemble mean
  U10   day 10: Squall 50    3.43 | ECMWF single    4.48 -> beats ECMWF's single forecast, 24% lower error (10 of 10 starts) | ECMWF 50    3.37 -> within 2% of ECMWF's ensemble mean
speed: 51 forecasts on 1 GPU took 26.6 min; 507 on 10 GPUs took 65.3 min = 4.05x faster than one GPU at the measured rate
spread fix: gap 0.33 -> 0.13 on held-out dates, verdict IMPROVED
GPU test: worst different-model gap 2.5% of spread at day 10, verdict SMALL
GPU busy: 4.93 h on 38 hosts (nvidia-smi, >= 50% utilisation)
VERIFY OK
```

## Repository map

| Path | What it is |
|---|---|
| `squall/coord.py` | the coordinator: renting, job hand-out, heartbeats, lost and slow hosts, caps, destroy and end check, bill |
| `squall/host/runner.py` | runs on each rented GPU: downloads, member starts, Pangu-Weather, reduction, GPU log |
| `squall/prep.py` | the shared ensemble mean, once per start date |
| `squall/core.py` | pure maths: grid orientation, weights, RMSE, spread, perturbations, ETS, Brier |
| `squall/score.py` | scoring against ECMWF and the wording rule |
| `squall/receipts.py` | GPU-busy time, invoice bills, speed-up, sha256 manifest, `squall verify` |
| `squall/towns.py`, `squall/live.py`, `squall/page.py`, `web/` | town products, page data, the page |
| `squall/vast.py`, `squall/watchdog.py` | Vast CLI wrapper; the separate safety net |
| `evidence/` | every receipt (see [docs/RECEIPTS.md](docs/RECEIPTS.md)) |
| `tests/` | offline tests (no keys, no network) |
| `deploy/` | the scripts used to run, publish and freeze the page |

## What we reused, what we built

| Reused | Licence |
|---|---|
| Pangu-Weather 24 h model (Huawei), ONNX copy from ECMWF | CC BY-NC-SA 4.0 (non-commercial) |
| ECMWF open data: HRES starts and analyses, ENS perturbed members | CC BY 4.0 |
| GeoNames cities15000 (towns), ECMWF land-sea mask | CC BY 4.0 |
| onnxruntime, ecCodes, ecmwf-opendata, numpy, Leaflet, Esri base map | their licences |

| Built here |
|---|
| The coordinator: renting across countries by all-in price, job hand-out, heartbeat and lost-host recovery, slow-host detection, work moving, budget and time caps, fail-fast on code errors, destroy on every exit, end check |
| Member starts from ECMWF's perturbations without its control run (open data has none), with the ensemble mean computed once and shared |
| Host-side reduction so only small files leave the GPU |
| Scoring against ECMWF's own 50-member ensemble and HRES, spread, and the wording rule fixed before the record ran |
| The GPU test (same forecast on three GPU models) and the speed-up measurement |
| Town products (land points, range, chances), map layers, the page |
| Receipts: Vast invoice bills, nvidia-smi busy time, sha256 of every output, `squall verify` |

## Method

- **Starts.** Member 0 is ECMWF's HRES analysis. Members 1-50 are HRES + (ECMWF ENS perturbed member *m* - mean of the 50 perturbed members), all at 00 UTC, step 0. ECMWF open data has no ENS control run, so the 50-member mean stands in for it. Specific humidity is floored at 0. So the ensemble starts from ECMWF's own 50 perturbations; it is not ECMWF's ensemble re-run. The 50-member mean sits 3.5 m²/s² (500 hPa height, RMS) from the HRES start on 29 Nov, as it should (`squall/prep.py` prints this).
- **Model.** Pangu-Weather 24 h, 10 steps = 10 days, 0.25 degree, 13 pressure levels, on onnxruntime-gpu (CUDA).
- **Truth.** ECMWF's HRES analysis at the valid time. It comes from the same system as ECMWF's forecasts, which favours ECMWF.
- **Score.** Latitude-weighted RMSE (cos latitude, normalised to mean 1) on the 1 degree grid made of every 4th point of the 0.25 degree grid. Fields: 500 hPa geopotential (m2/s2), 850 hPa temperature (K), 2 m temperature (K), 10 m east wind (m/s).
- **Compared on the same start and truth:** ECMWF ENS mean (its 50 perturbed members), ECMWF HRES, Squall's single run from the HRES start, and "no change" (persistence).
- **Spread.** Square root of the weighted mean ensemble variance (n-1), for both ensembles.
- **Wording rule, written before the record ran** ([evidence/PROTOCOL-RECORD.txt](evidence/PROTOCOL-RECORD.txt)): "beats ECMWF's ensemble mean" only if the mean error is lower and lower on at least 7 of 10 starts; otherwise the ratio is printed. Code: `squall/score.py`.
- **Towns.** Nearest 0.25 degree *land* grid point (ECMWF land-sea mask; 2,384 coastal towns moved off sea points). Values at 00 UTC each day (24 h model steps). Range = 10th-90th percentile of the members; chances = share of members below 0 C, above 35 C, or with 10 m wind above 15 m/s.
- **Speed-up.** One GPU's measured time per forecast in a complete 51-forecast run (setup and downloads included) times the number of forecasts in the many-GPU run, divided by that run's measured wall time. Code: `squall/receipts.py` `speedup`; `squall verify` recomputes it from the two manifests.
- **Cost.** From Vast's own invoice lines per instance (GPU, disk, download, upload), not from hourly rates. Code: `squall/receipts.py` `bill_from_invoices`.
- **GPU work.** nvidia-smi on every host logs utilisation every 10 s; a sample at 50% or more counts as 10 busy seconds. Code: `squall/receipts.py` `busy_hours`.

## Engineering decisions and hard problems

- **No ECMWF control run in open data.** We build member starts from the perturbations around their own mean.
- **Reduce on the GPU host.** A full member is 0.25 degree x 69 fields x 10 days. Hosts send back only 1 degree fields (about 10 MB per member) and town values; the coordinator runs on a small shared machine and never holds a full grid.
- **Downloads were the bottleneck, not the GPU.** One member takes 17-25 s on the GPU, but every host first downloaded all of ECMWF's 50 starts (1.4 GB) just to compute their mean. Now the coordinator computes that mean once per date (3.8 min, under 1 GB of memory) and publishes one file; each GPU downloads only its own members (~30 MB each) in the background while it works, and member 0 (no ensemble needed) runs first. The 1.2 GB model is served from our own mirror with a sha256 check; each host times both sources for 6 s and takes the faster one (53 MB/s vs 207 B/s on one host).
- **A host that is gone.** Heartbeat age is judged on the coordinator's own clock (when the value last changed), so a host with a wrong clock is not dropped. An early bug counted "file not there yet" as a failed ssh call and dropped two healthy hosts in the first minute; now only ssh's own exit code 255 counts.
- **Releasing idle GPUs too early.** In a test run the coordinator released a finished GPU half a second before it noticed another GPU was lost, so it had to rent a new one. It now keeps one idle GPU on standby while any other still has work.
- **Pinned GPU runtimes per model.** Pangu runs on onnxruntime-gpu 1.20.2 with the pip CUDA 12 libraries on the library path; FuXi needs 1.22.0. Newer builds default to CUDA 13 and fail on these hosts. Each job asserts the CUDA provider and fails loudly instead of falling back to CPU on a paid GPU.
- **Every exit path destroys.** `finally`, signal handlers, an end check that lists instances until none with the run's label is left, and a separate cron watchdog.
- **A slow host.** In the record one RTX 3090 Ti took 193 s per member against 17-25 s elsewhere. A host whose last two members take over 3x the run's median now loses its queue to the others.
- **Rates are not the bill.** The record cost $1.80 at hourly GPU rates but $2.74 on Vast's invoice (disk $0.28, downloads $0.57). The budget cap now counts disk and expected download charges, hosts that charge more than $0.01/GB to download are skipped, and every cost we show comes from the invoice.
- **Paying for a bug.** A code change once removed a function the GPU runner calls at setup; nine rented GPUs sat idle until the 18-minute setup limit. Now a test fails if the runner calls any undefined name, the exact GPU code runs end to end on a CPU with real data before any paid run (`deploy/host_cpu_check.py`), and a code error on any host stops the whole run within a minute. A host's own network failure only loses that host.
- **Stalled downloads.** Two hosts' model downloads from our mirror stalled at 0 bytes/s. Downloads now abort below 1 MB/s for 30 s and restart cleanly on the other source.

## Every run and its bill

| Run | What | Forecasts | GPUs used (rented) | Countries | Minutes | Vast invoice |
|---|---|---|---|---|---|---|
| [dry1](evidence/runs/dry1/) | first test, stopped at once (a status-check bug) | 0 | 0 (4) | - | 2 | $0.03 |
| [dry2](evidence/runs/dry2/) | test: 2 GPUs, one destroyed on purpose | 4 | 2 (3) | CA, US | 29 | $0.31 |
| [gpu-3090a](evidence/runs/gpu-3090a/) | GPU test: RTX 3090, machine A | 3 | 1 (2) | RS | 10 | $0.06 |
| [gpu-3090b](evidence/runs/gpu-3090b/) | GPU test: RTX 3090, machine B | 3 | 1 (1) | FR | 7 | $0.03 |
| [gpu-4090](evidence/runs/gpu-4090/) | GPU test: RTX 4090 | 3 | 1 (1) | NL | 10 | $0.09 |
| [gpu-a5000](evidence/runs/gpu-a5000/) | GPU test: RTX A5000 (could not download the model) | 0 | 0 (1) | - | 13 | $0.05 |
| [gpu-v100](evidence/runs/gpu-v100/) | GPU test: Tesla V100 | 3 | 1 (1) | US | 4 | $0.02 |
| [live-2026-11-29](evidence/runs/live-2026-11-29/) | the live run | 51 | 8 (9) | CA, FR, UA, US | 22 | $0.63 |
| [record](evidence/runs/record/) | the 10-date record | 507 | 10 (13) | CA, CZ, ES, FR, NO, RS, UA, US | 65 | $2.74 |
| [record-fill](evidence/runs/record-fill/) | the record's last 3 members (after a slow host) | 3 | 1 (1) | US | 9 | $0.04 |
| [speed-1gpu](evidence/runs/speed-1gpu/) | one-GPU timing for the speed-up | 51 | 1 (1) | US | 27 | $0.11 |
| [spread-a1.5](evidence/runs/spread-a1.5/) | spread fix, tuning, alpha 1.5 | 42 | 2 (2) | CA, US | 12 | $0.14 |
| [spread-a2.0](evidence/runs/spread-a2.0/) | spread fix, tuning, alpha 2.0 | 42 | 2 (2) | SE, US | 15 | $0.11 |
| [spread-test](evidence/runs/spread-test/) | spread fix, held-out test | 63 | 3 (3) | CA, US | 13 | $0.17 |

Rented counts include GPUs that were replaced (lost, never started, or slow).

## Licences

Code: MIT (see LICENSE). Model weights and data keep their own licences (table above, [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). Pangu-Weather weights are non-commercial; Squall is a research and public-interest project, not a warning service.

Built for the Vast Fall 2026 Showcase.
