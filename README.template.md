# Squall

**50 AI weather forecasts on GPUs rented by the minute, scored side by side with Europe's supercomputer ensemble.**

[![tests](https://github.com/Jennycruzy/squall/actions/workflows/tests.yml/badge.svg)](https://github.com/Jennycruzy/squall/actions/workflows/tests.yml)

{{LEAD}}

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

{{VERIFY_SHORT}}

That one command checks the sha256 of every receipt in [`evidence/`](evidence/), recomputes the whole score table
from the per-date rows, recomputes the speed-up from the two run manifests, and sums the GPU work from the
nvidia-smi logs. Change one byte of any receipt and it prints `VERIFY FAILED`.

## What it proves, each number with its receipt

{{KEYNUMBERS}}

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

{{TABLE}}

### Spread and error

{{SPREAD}}

## Does the GPU you rent change the forecast?

{{BUTTERFLY}}

## The spread fix: found, improved, tested on dates it never saw

{{SPREADFIX}}

## What renting many GPUs buys

{{SPEED}}

## How we built it

{{HOWBUILT}}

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

{{VERIFY}}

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

{{METHOD}}

## Engineering decisions and hard problems

{{ENG}}

## Every run and its bill

{{RUNS}}

## Licences

Code: MIT (see LICENSE). Model weights and data keep their own licences (table above, [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)). Pangu-Weather weights are non-commercial; Squall is a research and public-interest project, not a warning service.

Built for the Vast Fall 2026 Showcase.
