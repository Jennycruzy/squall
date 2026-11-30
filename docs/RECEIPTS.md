# Receipts guide

Everything Squall claims comes from a file in [`evidence/`](../evidence/). `squall verify` checks all of them at once
(sha256 of every file, the score table recomputed from the per-date rows, the speed-up recomputed from two manifests).
This page says what each file is and how to check one by hand.

## Files

| File | What it holds | Written by |
|---|---|---|
| `evidence/SHA256SUMS.json` | sha256 of every other file here; `squall verify` fails if one byte changes | `squall/receipts.py` `write_manifest` |
| `evidence/PROTOCOL-RECORD.txt` | the scoring and wording rule, written before the record ran (plus a dated addendum) | by hand, committed first |
| `evidence/record/scores.json` | every score row: start date, day, field, Squall 50 / single, ECMWF 50 / HRES, persistence, both spreads; plus the table of means | `squall score` |
| `evidence/speed.json` | the speed-up: one-GPU run and many-GPU run, their forecasts and minutes | `squall/receipts.py` `speedup` |
| `evidence/gpu_busy.json` | busy GPU minutes per host from nvidia-smi logs | `squall busy` |
| `evidence/butterfly/` | the GPU test: each GPU's results, day-10 field hashes, the rule written before it ran | the GPU test job |
| `evidence/runs/<run>/manifest.json` | one run: every rented host (GPU, place, $/h, start, end, state, jobs done), countries, stop reason, Vast credit before and after | the coordinator |
| `evidence/runs/<run>/events.jsonl` | one line per event with the minute: rent, up, ready, job done, lost, reassign, destroy, end check | the coordinator |
| `evidence/runs/<run>/bill.json` | Vast's own invoice lines for the run's instances, summed: GPU, disk, download, upload | `vastai show invoices` |
| `evidence/runs/<run>/gpu/<instance>.gpu.csv` | nvidia-smi every 10 s on that host: time, utilisation %, memory | each GPU host |
| `evidence/runs/<run>/outputs.sha256` | sha256 of every output file the run produced (1-degree fields, town values, ECMWF reference files) | the coordinator |

## Check by hand (Python, no keys)

Run these from the repository folder, inside the virtual environment from the README (`. .venv/bin/activate`).

The live run's deliberate GPU loss and recovery:
```bash
python3 -c "
import json
for l in open('evidence/runs/live-2026-11-29/events.jsonl'):
    e = json.loads(l)
    if e['ev'] in ('kill_on_purpose', 'lost', 'replace', 'rent', 'end_check', 'manifest'):
        print(e['min'], e['ev'], e.get('host', ''), e.get('why', ''), e.get('unfinished', ''))"
```

One run's bill against Vast's invoice and against hourly rates:
```bash
python3 -c "import json; b = json.load(open('evidence/runs/record/bill.json')); print(b['parts'], b['total'], 'rates:', b['rates_estimate'])"
```

Busy GPU time on one host, straight from its nvidia-smi log:
```bash
python3 -c "
import glob
f = max(glob.glob('evidence/runs/record/gpu/*.csv'), key=lambda p: sum(1 for _ in open(p)))
rows = [l.split(',') for l in open(f) if l.count(',') >= 2]
busy = sum(1 for r in rows if int(r[1].split()[0]) >= 50)
print(f, len(rows) * 10 / 60, 'min logged,', busy * 10 / 60, 'min busy')"
```

One score row, against the table:
```bash
python3 -c "
import json
s = json.load(open('evidence/record/scores.json'))
r = [x for d in s['dates'] for x in d['rows'] if x['date'] == '2026-11-11' and x['day'] == 10 and x['field'] == 'Z500'][0]
print(r)"
```

## What is not in the repository, and where it is

The member outputs themselves (1-degree fields, about 10 MB per forecast, 5.4 GB for the record) are too large for
git. Their sha256 is in each run's `outputs.sha256`; the files are kept on the machine that ran the coordinator.
Re-running a start date with `squall run` produces new outputs that can be scored the same way with `squall score`.
