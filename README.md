# Squall

Europe's weather centre runs 50 forecasts at once on a supercomputer. We ran 50 from its own starting points on 8 rented GPUs in 4 countries: 22 minutes, $0.61. Over 10 past start dates, their average beat ECMWF's own single forecast at day 10 on every field, every date (9-24% lower error).

[![tests](https://github.com/Jennycruzy/squall/actions/workflows/tests.yml/badge.svg)](https://github.com/Jennycruzy/squall/actions/workflows/tests.yml)

[Live page](https://squall.38-49-216-59.sslip.io) · [Check it yourself](#check-it-yourself-in-60-seconds-no-keys) · [Receipts](evidence/)

Big weather centres run ensembles (many forecasts from slightly different starting points) because one forecast cannot tell you how sure it is. ECMWF runs 50 at a time on a supercomputer. A small national weather office, a university or a farm co-op has no supercomputer, so it gets one forecast or none.

Squall runs a 50-member ensemble on GPUs rented by the minute on Vast, spread over several countries, and scores it side by side with ECMWF's own 50-member ensemble.

## What it does

- **A run.** One command takes a Vast API key and a budget. It rents about 10 cheap 24 GB GPUs in different countries, gives each its share of the 51 forecasts (ECMWF's main start plus each of ECMWF's 50 perturbations), keeps going when a GPU is taken away, pulls the results, destroys every GPU and writes the bill.
- **A record.** The same run over 10 past start dates, scored against what happened, so no number rests on one lucky day.
- **A finding.** The same forecast on different GPU models comes out slightly different. We measured how much, next to the real forecast uncertainty.
- **A page.** The run on a map, the score, the finding, and a 10-day forecast with its range and chances for 34,253 towns. A new run is made on Vast every day.

## The record: Squall against ECMWF

10 start dates (1-19 Nov 2026, every other day), 500 ensemble members plus one single run per date, run on 10 rented GPUs in 8 countries (CA, CZ, ES, FR, NO, RS, UA, US) for $2.78 on Vast's invoice. Error against ECMWF's analysis (lower is better), mean over the start dates; the min-max across dates is in [scores.json](evidence/record/scores.json).

| Field | Day | Squall 50-member mean | ECMWF 50-member mean | ECMWF single (HRES) | Squall single | No change | vs ECMWF single | vs ECMWF 50 |
|---|---|---|---|---|---|---|---|---|
| 500 hPa height (m²/s²) | 1 | 47.09 | 40.43 | 42.58 | 46.08 | 618.42 | within 11% of ECMWF's single forecast | within 16% of ECMWF's ensemble mean |
| 500 hPa height (m²/s²) | 3 | 126.07 | 113.13 | 118.87 | 126.60 | 886.94 | within 6% of ECMWF's single forecast | within 11% of ECMWF's ensemble mean |
| 500 hPa height (m²/s²) | 5 | 255.22 | 239.10 | 262.56 | 270.92 | 1022.30 | beats ECMWF's single forecast, 3% lower error (8 of 10 starts) | within 7% of ECMWF's ensemble mean |
| 500 hPa height (m²/s²) | 7 | 406.76 | 401.44 | 472.51 | 458.95 | 1087.89 | beats ECMWF's single forecast, 14% lower error (10 of 10 starts) | within 1% of ECMWF's ensemble mean |
| 500 hPa height (m²/s²) | 10 | 595.80 | 577.63 | 747.47 | 742.48 | 1103.42 | beats ECMWF's single forecast, 20% lower error (10 of 10 starts) | within 3% of ECMWF's ensemble mean |
| 850 hPa temperature (K) | 1 | 0.80 | 0.68 | 0.74 | 0.80 | 3.04 | within 9% of ECMWF's single forecast | within 19% of ECMWF's ensemble mean |
| 850 hPa temperature (K) | 3 | 1.15 | 1.04 | 1.18 | 1.18 | 4.19 | beats ECMWF's single forecast, 2% lower error (8 of 10 starts) | within 11% of ECMWF's ensemble mean |
| 850 hPa temperature (K) | 5 | 1.59 | 1.47 | 1.71 | 1.71 | 4.52 | beats ECMWF's single forecast, 7% lower error (9 of 10 starts) | within 9% of ECMWF's ensemble mean |
| 850 hPa temperature (K) | 7 | 2.09 | 2.02 | 2.43 | 2.40 | 4.68 | beats ECMWF's single forecast, 14% lower error (10 of 10 starts) | within 4% of ECMWF's ensemble mean |
| 850 hPa temperature (K) | 10 | 2.72 | 2.62 | 3.37 | 3.35 | 4.70 | beats ECMWF's single forecast, 19% lower error (10 of 10 starts) | within 4% of ECMWF's ensemble mean |
| 2 m temperature (K) | 1 | 0.87 | 0.65 | 0.74 | 0.87 | 1.92 | within 18% of ECMWF's single forecast | within 33% of ECMWF's ensemble mean |
| 2 m temperature (K) | 3 | 1.21 | 0.94 | 1.07 | 1.22 | 2.79 | within 13% of ECMWF's single forecast | within 29% of ECMWF's ensemble mean |
| 2 m temperature (K) | 5 | 1.53 | 1.23 | 1.43 | 1.60 | 3.16 | within 7% of ECMWF's single forecast | within 24% of ECMWF's ensemble mean |
| 2 m temperature (K) | 7 | 1.83 | 1.58 | 1.90 | 2.02 | 3.33 | 4% lower error than ECMWF's single forecast (6 of 10 starts) | within 16% of ECMWF's ensemble mean |
| 2 m temperature (K) | 10 | 2.23 | 1.91 | 2.45 | 2.56 | 3.43 | beats ECMWF's single forecast, 9% lower error (10 of 10 starts) | within 16% of ECMWF's ensemble mean |
| 10 m wind (m/s) | 1 | 1.14 | 1.00 | 1.14 | 1.14 | 4.17 | level with ECMWF's single forecast (5 of 10 starts lower) | within 14% of ECMWF's ensemble mean |
| 10 m wind (m/s) | 3 | 1.67 | 1.57 | 1.82 | 1.72 | 5.06 | beats ECMWF's single forecast, 8% lower error (10 of 10 starts) | within 6% of ECMWF's ensemble mean |
| 10 m wind (m/s) | 5 | 2.28 | 2.21 | 2.65 | 2.51 | 5.32 | beats ECMWF's single forecast, 14% lower error (10 of 10 starts) | within 3% of ECMWF's ensemble mean |
| 10 m wind (m/s) | 7 | 2.81 | 2.77 | 3.44 | 3.32 | 5.53 | beats ECMWF's single forecast, 18% lower error (10 of 10 starts) | within 1% of ECMWF's ensemble mean |
| 10 m wind (m/s) | 10 | 3.43 | 3.37 | 4.48 | 4.31 | 5.59 | beats ECMWF's single forecast, 24% lower error (10 of 10 starts) | within 2% of ECMWF's ensemble mean |

Truth is ECMWF's own analysis, which favours ECMWF. Spread against error for both ensembles is in the same file.

## Does the GPU you rent change the forecast?

No, not in any way that matters. The same forecast run on an RTX 3090, an RTX 4090 and a Tesla V100 drifts apart by 18.3 m²/s² in 500 hPa height after 10 days. ECMWF's own ensemble spread that day was 569. That is 3.2%, so mixing marketplace GPUs is safe for an ensemble.

| Day | Gap between GPU models, 500 hPa height (m²/s²) | ECMWF ensemble spread | Gap / spread |
|---|---|---|---|
| 1 | 0.3 | 42 | 0.8% |
| 3 | 0.9 | 127 | 0.7% |
| 5 | 1.9 | 253 | 0.8% |
| 7 | 5.1 | 403 | 1.3% |
| 10 | 18.3 | 569 | 3.2% |

The 3090 and 4090 gave bit-identical fields; the V100 differs. Re-running on the same GPU gave identical fields (repeat gap 0), so the gap comes from the GPU model, not run-to-run noise. Rule written before the run: under 10% of the spread = small.
Start 2026-11-18 00 UTC. GPUs: RTX 3090, RTX 4090, Tesla V100-SXM2-32GB. Hashes of each GPU's day-10 field and the full results: [evidence/butterfly](evidence/butterfly/).

## How it works

```
                    squall run (coordinator, a small always-on machine)
                     |  1. rent N GPUs, max 2 per country (Vast API)
                     |  2. send each its jobs: "mem <date> <member>", "ref <date>"
        +------------+------------+------------- ... --+
     GPU (US)     GPU (FR)     GPU (CZ)             GPU (NO)
     download ECMWF open data for its start (parallel connections)
     member start = HRES start + (ENS member m - mean of the 50 members)
     Pangu-Weather, 10 x 24 h on the GPU
     reduce on the GPU host: 1-degree fields, town values, nvidia-smi log
        +------------+------------+------------- ... --+
                     |  3. heartbeat every 10 s; no heartbeat for 90 s or 3 failed
                     |     ssh calls -> host lost -> its unfinished jobs go to a
                     |     standby host or a newly rented one
                     |  4. all jobs in -> destroy every instance -> check none left
                     v
     score vs ECMWF analyses  ->  town tiles + map images  ->  static page
```

Every job writes `DONE <job>` or `FAIL <job> | <reason>`; the coordinator matches exact markers only. A failed job is retried once on another host. Budget and time caps are enforced in code, and a separate watchdog (cron, every 2 minutes) destroys any `squall-*` instance past its run's deadline.

## Run it yourself

```bash
git clone https://github.com/Jennycruzy/squall && cd squall
pip install -e .
export VAST_API_KEY=...            # your Vast key
export SQUALL_SSH_KEY=~/.ssh/id_ed25519   # a key added to your Vast account
squall run --date 2026-11-29 --members 50 --gpus 10 --budget 1.50          # today's 00 UTC start
squall run --dates 2026-11-01,2026-11-03 --members 50 --budget 0.50        # past starts, one GPU each
squall score <run_id>
squall page --www ./site --record <run_id>
```

## Check it yourself in 60 seconds, no keys

```bash
git clone --depth 1 https://github.com/Jennycruzy/squall && cd squall
pip install -e .[test]
pytest -q
squall verify
```

Expected output:

```
sha256: 55 files ok
record: 10 start dates, 500 ensemble members
  Z500  day  1: Squall 50   47.09 | ECMWF single   42.58 -> within 11% of ECMWF's single forecast | ECMWF 50   40.43 -> within 16% of ECMWF's ensemble mean
  Z500  day  3: Squall 50  126.07 | ECMWF single  118.87 -> within 6% of ECMWF's single forecast | ECMWF 50  113.13 -> within 11% of ECMWF's ensemble mean
  Z500  day  5: Squall 50  255.22 | ECMWF single  262.56 -> beats ECMWF's single forecast, 3% lower error (8 of 10 starts) | ECMWF 50  239.10 -> within 7% of ECMWF's ensemble mean
  Z500  day  7: Squall 50  406.76 | ECMWF single  472.51 -> beats ECMWF's single forecast, 14% lower error (10 of 10 starts) | ECMWF 50  401.44 -> within 1% of ECMWF's ensemble mean
  Z500  day 10: Squall 50  595.80 | ECMWF single  747.47 -> beats ECMWF's single forecast, 20% lower error (10 of 10 starts) | ECMWF 50  577.63 -> within 3% of ECMWF's ensemble mean
  T850  day  1: Squall 50    0.80 | ECMWF single    0.74 -> within 9% of ECMWF's single forecast | ECMWF 50    0.68 -> within 19% of ECMWF's ensemble mean
  T850  day  3: Squall 50    1.15 | ECMWF single    1.18 -> beats ECMWF's single forecast, 2% lower error (8 of 10 starts) | ECMWF 50    1.04 -> within 11% of ECMWF's ensemble mean
  T850  day  5: Squall 50    1.59 | ECMWF single    1.71 -> beats ECMWF's single forecast, 7% lower error (9 of 10 starts) | ECMWF 50    1.47 -> within 9% of ECMWF's ensemble mean
  T850  day  7: Squall 50    2.09 | ECMWF single    2.43 -> beats ECMWF's single forecast, 14% lower error (10 of 10 starts) | ECMWF 50    2.02 -> within 4% of ECMWF's ensemble mean
  T850  day 10: Squall 50    2.72 | ECMWF single    3.37 -> beats ECMWF's single forecast, 19% lower error (10 of 10 starts) | ECMWF 50    2.62 -> within 4% of ECMWF's ensemble mean
  T2m   day  1: Squall 50    0.87 | ECMWF single    0.74 -> within 18% of ECMWF's single forecast | ECMWF 50    0.65 -> within 33% of ECMWF's ensemble mean
  T2m   day  3: Squall 50    1.21 | ECMWF single    1.07 -> within 13% of ECMWF's single forecast | ECMWF 50    0.94 -> within 29% of ECMWF's ensemble mean
  T2m   day  5: Squall 50    1.53 | ECMWF single    1.43 -> within 7% of ECMWF's single forecast | ECMWF 50    1.23 -> within 24% of ECMWF's ensemble mean
  T2m   day  7: Squall 50    1.83 | ECMWF single    1.90 -> 4% lower error than ECMWF's single forecast (6 of 10 starts) | ECMWF 50    1.58 -> within 16% of ECMWF's ensemble mean
  T2m   day 10: Squall 50    2.23 | ECMWF single    2.45 -> beats ECMWF's single forecast, 9% lower error (10 of 10 starts) | ECMWF 50    1.91 -> within 16% of ECMWF's ensemble mean
  U10   day  1: Squall 50    1.14 | ECMWF single    1.14 -> level with ECMWF's single forecast (5 of 10 starts lower) | ECMWF 50    1.00 -> within 14% of ECMWF's ensemble mean
  U10   day  3: Squall 50    1.67 | ECMWF single    1.82 -> beats ECMWF's single forecast, 8% lower error (10 of 10 starts) | ECMWF 50    1.57 -> within 6% of ECMWF's ensemble mean
  U10   day  5: Squall 50    2.28 | ECMWF single    2.65 -> beats ECMWF's single forecast, 14% lower error (10 of 10 starts) | ECMWF 50    2.21 -> within 3% of ECMWF's ensemble mean
  U10   day  7: Squall 50    2.81 | ECMWF single    3.44 -> beats ECMWF's single forecast, 18% lower error (10 of 10 starts) | ECMWF 50    2.77 -> within 1% of ECMWF's ensemble mean
  U10   day 10: Squall 50    3.43 | ECMWF single    4.48 -> beats ECMWF's single forecast, 24% lower error (10 of 10 starts) | ECMWF 50    3.37 -> within 2% of ECMWF's ensemble mean
GPU busy: 3.76 h on 24 hosts (nvidia-smi, >= 50% utilisation)
VERIFY OK
```

GPU work for this project, from the nvidia-smi logs of every host: **3.76 GPU-hours busy** (utilisation of 50% or more, sampled every 10 s) out of 10.76 hours logged ([gpu_busy.json](evidence/gpu_busy.json)).

## What we reused, what we built

| Reused | Licence |
|---|---|
| Pangu-Weather 24 h model (Huawei), ONNX copy from ECMWF | CC BY-NC-SA 4.0 (non-commercial) |
| ECMWF open data: HRES starts and analyses, ENS perturbed members | CC BY 4.0 |
| FuXi rain model, through NVIDIA earth2studio | see THIRD_PARTY_NOTICES |
| GeoNames cities15000 | CC BY 4.0 |
| onnxruntime, eccodes, ecmwf-opendata, numpy, Leaflet, CARTO map tiles | their licences |

| Built here |
|---|
| The coordinator: renting across countries, job hand-out, heartbeat and lost-host recovery, work moving, budget and time caps, destroy-on-every-exit, end check, bill |
| Member starts from ECMWF's perturbations without its control run (open data has none) |
| Host-side reduction so only small files leave the GPU |
| Scoring against ECMWF's own 50-member ensemble mean and HRES, spread, the frozen wording rule |
| The GPU test (same forecast on three GPU models) |
| Town products (range, chance of frost, heat, strong wind), map layers, the page, the daily run |
| Receipts: nvidia-smi busy time, sha256 of every output, `squall verify` |

## Method

- **Starts.** Member 0 is ECMWF's HRES analysis. Members 1-50 are HRES + (ECMWF ENS perturbed member *m* - mean of the 50 perturbed members), all at 00 UTC, step 0. ECMWF open data has no ENS control run, so the 50-member mean stands in for it. Specific humidity is floored at 0. So the ensemble starts from ECMWF's own 50 perturbations; it is not ECMWF's ensemble re-run.
- **Model.** Pangu-Weather 24 h, 10 steps = 10 days, 0.25 degree, 13 pressure levels, on onnxruntime-gpu (CUDA).
- **Truth.** ECMWF's HRES analysis at the valid time. It comes from the same system as ECMWF's forecasts, which favours ECMWF.
- **Score.** Latitude-weighted RMSE (cos latitude, normalised to mean 1) on the 1 degree grid made of every 4th point of the 0.25 degree grid. Fields: 500 hPa geopotential (m2/s2), 850 hPa temperature (K), 2 m temperature (K), 10 m east wind (m/s).
- **Compared on the same start and truth:** ECMWF ENS mean (its 50 perturbed members), ECMWF HRES, Squall's single run from the HRES start, and "no change" (persistence).
- **Spread.** Square root of the weighted mean ensemble variance (n-1), for both ensembles.
- **Wording rule, written before the record ran** ([evidence/PROTOCOL-RECORD.txt](evidence/PROTOCOL-RECORD.txt)): "beats ECMWF's ensemble mean" only if the mean error is lower and lower on at least 7 of 10 starts; otherwise the ratio is printed. Code: `squall/score.py`.
- **Rain.** FuXi (through earth2studio) on 48 GB GPUs, 24 h totals for days 1-5, scored with the Equitable Threat Score at 1 mm and 10 mm. Proxy truth = ECMWF HRES 0-24 h rain of the run starting at the window start (there is no free global rain-gauge set without a login).
- **Towns.** Nearest 0.25 degree grid point. Values at 00 UTC each day (24 h model steps). Range = 10th-90th percentile of the members; chances = share of members below 0 C, above 35 C, or with 10 m wind above 15 m/s.

## Engineering decisions and hard problems

- **No ECMWF control run in open data.** We build member starts from the perturbations around their own mean.
- **Reduce on the GPU host.** A full member is 0.25 degree x 69 fields x 10 days. Hosts send back only 1 degree fields (about 10 MB per member) and town values; the coordinator runs on a small shared machine and never holds a full grid.
- **Downloads were the bottleneck, not the GPU.** One member takes 17 s on an RTX 3090; ECMWF's 1.4 GB of ensemble starts came in at 1.5-4 MB/s over one connection. Splitting the request into 10 connections gave about 12 MB/s. The 1.2 GB model is served from our own mirror with a sha256 check; each host times both sources for 6 s and takes the faster one (53 MB/s vs 207 B/s on one host).
- **A host that is gone.** Heartbeat age is judged on the coordinator's own clock (when the value last changed), so a host with a wrong clock is not dropped. An early bug counted "file not there yet" as a failed ssh call and dropped two healthy hosts in the first minute; now only ssh's own exit code 255 counts.
- **Releasing idle GPUs too early.** In a test run the coordinator released a finished GPU half a second before it noticed another GPU was lost, so it had to rent a new one. It now keeps one idle GPU on standby while any other still has work.
- **Pinned GPU runtimes per model.** Pangu runs on onnxruntime-gpu 1.20.2 with the pip CUDA 12 libraries on the library path; FuXi needs 1.22.0. Newer builds default to CUDA 13 and fail on these hosts. Each job asserts the CUDA provider and fails loudly instead of falling back to CPU on a paid GPU.
- **Every exit path destroys.** `finally`, signal handlers, an end check that lists instances until none with the run's label is left, and a separate cron watchdog.

## Licences

Code: MIT (see LICENSE). Model weights and data keep their own licences (table above, THIRD_PARTY_NOTICES). Pangu-Weather weights are non-commercial; Squall is a research and public-interest project.

Built for the Vast Fall 2026 Showcase.
