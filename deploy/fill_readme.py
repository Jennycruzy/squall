"""Fill README.template.md from evidence/ so every number in the README comes from the receipts.
Usage: python deploy/fill_readme.py  (reads README.template.md and docs/, writes README.md)"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squall.score import verdict, verdict_hres  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(ROOT, "evidence")
NAMES = {"Z500": "500 hPa height (m²/s²)", "T850": "850 hPa temperature (K)", "T2m": "2 m temperature (K)", "U10": "10 m wind (m/s)"}
SHORT = {"Z500": "500 hPa height", "T850": "850 hPa temperature", "T2m": "2 m temperature", "U10": "10 m wind"}


def runs():
    out = {}
    for r in sorted(os.listdir(os.path.join(EV, "runs"))):
        p = os.path.join(EV, "runs", r, "manifest.json")
        if os.path.exists(p):
            out[r] = json.load(open(p))
            b = os.path.join(EV, "runs", r, "bill.json")
            out[r]["bill"] = json.load(open(b)) if os.path.exists(b) else None
            out[r]["usd"] = out[r]["bill"]["total"] if out[r]["bill"] else out[r]["cost_from_rates"]
    return out


def used(m):
    return [h for h in m["hosts"] if h["jobs_done"]]


def link(path):
    return f"[{path.split('/')[-1]}]({path})"


def main():
    t = open(os.path.join(ROOT, "README.template.md")).read()
    s = json.load(open(os.path.join(EV, "record", "scores.json")))
    rows = s["table"]
    n_dates = len(s["dates"])
    n_members = sum(len(d["members"]) for d in s["dates"])
    rs = runs()
    rec, fill = rs["record"], rs.get("record-fill")
    live_id = open(os.path.join(EV, "LIVE_RUN")).read().strip()
    live = rs[live_id]
    busy = json.load(open(os.path.join(EV, "gpu_busy.json")))
    sp = json.load(open(os.path.join(EV, "speed.json")))
    b = json.load(open(os.path.join(EV, "butterfly", "butterfly.json")))
    gt = json.load(open(os.path.join(EV, "gpu-test", "summary.json")))
    sfx = json.load(open(os.path.join(EV, "spread", "test.json")))
    stn = json.load(open(os.path.join(EV, "spread", "tune.json")))
    sv = sfx["verdict"]
    near = [r for r in rows if r["day"] in (7, 10) and r["field"] in ("Z500", "T850", "U10")]
    gaps = [(r["squall_ens_mean"] / r["ecmwf_ens_mean"] - 1) * 100 for r in near]
    lo, hi = max(0, min(gaps)), max(gaps)
    rec_usd = rec["usd"] + (fill["usd"] if fill else 0)
    ev = [json.loads(ln) for ln in open(os.path.join(EV, "runs", live_id, "events.jsonl"))]
    kill = next((e for e in ev if e["ev"] == "kill_on_purpose"), None)
    lost = next((e for e in ev if e["ev"] == "lost"), None)

    lead = (f"Europe's weather centre runs 50 forecasts at once on a supercomputer. Squall runs the same kind of 50-member "
            f"ensemble, from ECMWF's own starting points, on GPUs rented by the minute on Vast. Over {n_dates} start dates its "
            f"average came within {lo:.0f}-{hi:.0f}% of ECMWF's own 50-member ensemble at days 7 and 10 for upper-air height, "
            f"temperature and wind; {len(used(rec))} rented GPUs made the {n_members}-member record {sp['speedup']:.0f}x faster "
            f"than one GPU, for ${rec_usd:.2f}.")

    kn = ["| Number | What it means | Receipt |", "|---|---|---|",
          f"| **{lo:.0f}-{hi:.0f}%** | how much more error Squall's 50-member average has than ECMWF's own 50-member ensemble, days 7 and 10, height / upper-air temperature / wind, mean of {n_dates} start dates | {link('evidence/record/scores.json')} |",
          f"| **{n_members} members, {n_dates} dates** | the record: 1-19 Nov 2026, every other day, each date 50 members + 1 single run, scored against what happened | {link('evidence/record/scores.json')} |",
          f"| **{sp['speedup']:.1f}x** | {sp['multi_forecasts']} forecasts on {sp['multi_gpus']} rented GPUs in {sp['multi_minutes']:.0f} min, against {sp['single_forecasts']} forecasts on one {sp['single_gpu'][0]} in {sp['single_minutes']} min | {link('evidence/speed.json')} |",
          f"| **{100 * b['days'][-1]['gap'] / b['days'][-1]['spread']:.1f}%** | how far the same 10-day forecast drifts between GPU models, as a share of ECMWF's ensemble spread | {link('evidence/butterfly/butterfly.json')} |",
          f"| **{live['jobs_done']} forecasts, {len(used(live))} GPUs, {len(live['countries'])} countries, {live['minutes']:.0f} min, ${live['usd']:.2f}** | the live run of {live_id.replace('live-', '')} (cost from Vast's invoice) | {link(f'evidence/runs/{live_id}/manifest.json')} · {link(f'evidence/runs/{live_id}/bill.json')} |"]
    kn.append(f"| **{gt['worst_different_models']['day10_gap_over_spread_pct']:.1f}% / identical** | GPU test on 3 more dates: {', '.join(gt['identical_groups'])} gave bit-identical forecasts; the worst pair of different models differs by this share of ECMWF's spread at day 10 (verdict: {gt['verdict'].lower()}) | {link('evidence/gpu-test/summary.json')} |")
    kn.append(f"| **{sv['gap_before']:.2f} → {sv['gap_after']:.2f}** | the spread fix on {len(sfx['dates'])} held-out dates: gap between spread and error, before and after widening the perturbations {sfx['alpha']:g}x (verdict: {sv['verdict']}) | {link('evidence/spread/test.json')} |")
    if kill and lost:
        kn.append(f"| **minute {kill['min']:.1f} → {lost['min']:.1f}** | in the live run a GPU was destroyed on purpose; the coordinator declared it lost {60 * (lost['min'] - kill['min']):.0f} s later, its {lost['unfinished']} forecasts finished on another GPU, and all {live['jobs_done']} completed | {link(f'evidence/runs/{live_id}/events.jsonl')} |")
    kn += ["| **0 instances left** | after every run the coordinator lists Vast instances until none with the run's label remains | `end_check` lines in each run's `events.jsonl` |",
           f"| **{busy['busy_h']:.2f} GPU-hours** | real GPU work for this project (nvidia-smi, 50%+ utilisation, every 10 s, {len(busy['hosts'])} hosts) | {link('evidence/gpu_busy.json')} |",
           f"| **${sum(r['usd'] for r in rs.values()):.2f}** | every run listed in this README, from Vast's invoice | `bill.json` in each [run folder](evidence/runs/) |"]

    tab = [f"{n_dates} start dates (1-19 Nov 2026, every other day), {n_members} ensemble members plus one single run per date, "
           f"run on {len(used(rec))} rented GPUs in {len(rec['countries'])} countries ({', '.join(rec['countries'])}) for "
           f"${rec_usd:.2f} on Vast's invoice. Error against ECMWF's analysis (lower is better), mean over the start dates; the "
           f"min-max across dates is in [scores.json](evidence/record/scores.json).", "",
           "| Field | Day | Squall 50-member mean | ECMWF 50-member mean | vs ECMWF 50 | ECMWF single (HRES) | Squall single | No change |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["day"] in (1, 3, 5, 7, 10):
            pct = (r["squall_ens_mean"] / r["ecmwf_ens_mean"] - 1) * 100
            tab.append(f"| {NAMES[r['field']]} | {r['day']} | {r['squall_ens_mean']:.2f} | {r['ecmwf_ens_mean']:.2f} | {pct:+.0f}% | "
                       f"{r['ecmwf_hres']:.2f} | {r['squall_single']:.2f} | {r['persistence']:.2f} |")
    tab += ["", "Wording by the rule fixed before the record ran ([PROTOCOL-RECORD.txt](evidence/PROTOCOL-RECORD.txt)), day 10:", ""]
    for r in rows:
        if r["day"] == 10:
            tab.append(f"- {SHORT[r['field']]}: {verdict(r)}; {verdict_hres(r)}.")
    tab += ["", "An ensemble average is expected to beat a single forecast at long range (ECMWF's own does, by 22-25% at day 10), "
            "so the comparison that matters is with ECMWF's 50-member ensemble. Scope: one three-week window in "
            "northern-hemisphere autumn. Truth is ECMWF's own analysis, which favours ECMWF."]

    sprd = ["Spread is how far the members fan out; for a well-tuned ensemble it matches the error of the average (ratio near 1).", "",
            "| Field | Day | Squall spread / error | ECMWF spread / error |", "|---|---|---|---|"]
    for r in rows:
        if r["day"] in (1, 5, 10):
            sprd.append(f"| {SHORT[r['field']]} | {r['day']} | {r['squall_spread'] / r['squall_ens_mean']:.2f} | {r['ecmwf_spread'] / r['ecmwf_ens_mean']:.2f} |")
    sprd += ["", "Squall's members fan out less than its error (ratio below 1), as the Pangu-Weather authors also report for "
             "perturbed-start ensembles. ECMWF's ensemble also perturbs the model itself, which a single AI model run from "
             "perturbed starts does not; that is the main reason its spread is wider and its 2 m temperature closer. "
             "We fixed most of the gap: see *The spread fix* below."]

    bt = [b["answer"], "", "| Day | Gap between GPU models, 500 hPa height (m²/s²) | ECMWF ensemble spread | Gap / spread |", "|---|---|---|---|"]
    for d in b["days"]:
        if d["day"] in (1, 3, 5, 7, 10):
            bt.append(f"| {d['day']} | {d['gap']:.1f} | {d['spread']:.0f} | {100 * d['gap'] / d['spread']:.1f}% |")
    bt += ["", "**Repeated on 3 more start dates and 5 rented GPUs** (rule written first: [PROTOCOL-GPU-TEST.txt](evidence/PROTOCOL-GPU-TEST.txt)):", "",
           "| GPU pair | Day-10 gap / ECMWF spread |", "|---|---|"]
    for q in sorted(gt["pairs"], key=lambda q: -q["day10_gap_over_spread_pct"]):
        bt.append(f"| {q['a']} · {q['b']} | {'identical' if q['bit_identical'] else format(q['day10_gap_over_spread_pct'], '.1f') + '%'} |")
    bt += ["", f"{', '.join(gt['identical_groups'])} produced **bit-identical** 10-day forecasts on every date; only the older "
           f"Tesla V100 differs, by {gt['worst_different_models']['day10_gap_over_spread_pct']:.1f}% of the spread. Verdict by the rule: "
           f"**{gt['verdict'].lower()}**. Two different RTX 3090 machines agree exactly, so the gap comes from the GPU model, not "
           f"the machine (control {'holds' if gt['control_holds'] else 'fails'})."
           + (f" Did not run: {', '.join(f['gpu'] for f in gt['gpus_failed'])} (the host could not download the model; a faster "
              f"model source was added after this)." if gt["gpus_failed"] else "")
           + " Every pair, date and day: [summary.json](evidence/gpu-test/summary.json)."]
    bt += ["", b["note"], "", f"First test: start {b['start']}, one member, each GPU twice. GPUs: "
           f"{', '.join(v.split(',')[0].replace('NVIDIA GeForce ', '') for v in b['gpus'].values())}. Hashes of each GPU's day-10 "
           f"field and the full results: [evidence/butterfly](evidence/butterfly/)."]

    sfix = [f"The record showed Squall's members fanning out less than their error (see *Spread and error* above). The fix: "
            f"widen the starting perturbations by a factor alpha. The rule was committed before any run "
            f"([PROTOCOL-SPREAD.txt](evidence/PROTOCOL-SPREAD.txt)): choose alpha on two tuning dates, then test it on "
            f"{len(sfx['dates'])} dates it never saw, 20 members each, against the record's own members 1-20.", "",
            f"- **Tuning** (3 and 9 Nov): gap from a well-tuned ensemble, mean |1 - spread/error|: alpha 1 = "
            f"{stn['1.0 (record, for reference)']['mean_abs_1_minus_ratio']:.2f}, alpha 1.5 = {stn['1.5']['mean_abs_1_minus_ratio']:.2f}, "
            f"alpha 2.0 = {stn['2.0']['mean_abs_1_minus_ratio']:.2f}. Chosen: **{stn['chosen_alpha']:g}**.",
            f"- **Held-out test** ({', '.join(str(int(d[8:])) for d in sfx['dates'])} Nov): gap **{sv['gap_before']:.2f} → {sv['gap_after']:.2f}** "
            f"({100 * sv['gap_drop']:.0f}% smaller); CRPS, averaged over days 1-10, lower on all four fields: "
            f"**{'yes' if sv['crps_lower_all_fields'] else 'no'}**; largest rise in the error of the average at days 5 and 10: "
            f"**{100 * sv['worst_rmse_rise_day5_10']:+.1f}%**.",
            f"- **Verdict by the rule: {sv['verdict']}**" + (f", not FIXED: the rule allowed the error of the average to rise "
            f"by at most 3% at days 5 and 10, and it rose {100 * sv['worst_rmse_rise_day5_10']:.1f}% for 500 hPa height at day 5. "
            f"At day 10 the error of the average fell for 500 hPa height and wind." if sv["verdict"] == "IMPROVED" else "."), "",
            "| Field | Day | spread/error before | after | CRPS before | after | error of average before | after |", "|---|---|---|---|---|---|---|---|"]
    for t0, t1 in zip(sfx["baseline"]["table"], sfx["fixed"]["table"]):
        if t0["day"] in (1, 5, 10):
            sfix.append(f"| {SHORT[t0['field']]} | {t0['day']} | {t0['ratio']:.2f} | {t1['ratio']:.2f} | {t0['crps']:.3f} | "
                        f"{t1['crps']:.3f} | {t0['rmse_mean']:.3f} | {t1['rmse_mean']:.3f} |")
    sfix += ["", f"CRPS (continuous ranked probability score) scores the whole ensemble, not just its average; lower is "
             f"better. Every row, date and day: [test.json](evidence/spread/test.json); the choice: [tune.json](evidence/spread/tune.json)."]

    hb = ["Every stage had to pass a test before the next one started, and every test's rule was committed before the test ran.",
          "", "| Stage | What had to pass | Receipt |", "|---|---|---|",
          "| 1. Idea tests on free CPUs | Pangu from ECMWF's free data forecasts close to ECMWF; an 8-member ensemble beats one run | [HOW-WE-BUILT.md](docs/HOW-WE-BUILT.md#1-prove-the-idea-before-writing-the-product-28-29-nov-free-cpus) |",
          "| 2. Offline tests | 30 tests: grid maths, scoring, CRPS, budget, lost-host and crash handling | [tests/](tests/) |",
          "| 3. Paid dry run | 2 GPUs, one destroyed on purpose, every instance destroyed at the end | [dry2](evidence/runs/dry2/) |",
          f"| 4. The record | {n_dates} dates, rule committed first | [PROTOCOL-RECORD.txt](evidence/PROTOCOL-RECORD.txt) |",
          "| 5. Live run and speed-up | recovery on camera; 4x measured against one GPU | [speed.json](evidence/speed.json) |",
          f"| 6. GPU test, wider | verdict {gt['verdict'].lower()}, control holds | [PROTOCOL-GPU-TEST.txt](evidence/PROTOCOL-GPU-TEST.txt) |",
          f"| 7. Spread fix | tuned on 2 dates, tested on {len(sfx['dates'])} unseen: gap {100 * sv['gap_drop']:.0f}% smaller, {sv['verdict']} | [PROTOCOL-SPREAD.txt](evidence/PROTOCOL-SPREAD.txt) |",
          "", "Before any paid GPU run, four gates: a test that fails if the GPU code calls a missing name; the exact GPU code "
          "run end to end on a CPU with real data; one canary GPU first; a code error on any GPU stops the whole run within a "
          "minute. Each was added after a real failure, and each failure is in the story."]

    spd = [f"One {sp['single_gpu'][0]} ran all {sp['single_forecasts']} forecasts of a start date in **{sp['single_minutes']} min** "
           f"([{sp['single_run']}](evidence/runs/{sp['single_run']}/manifest.json)), setup and downloads included: "
           f"{sp['single_min_per_forecast'] * 60:.0f} s per forecast. The record's {sp['multi_forecasts']} forecasts took "
           f"**{sp['multi_minutes']} min** on {sp['multi_gpus']} rented GPUs; at the one-GPU rate they would take "
           f"{sp['one_gpu_estimate_minutes'] / 60:.1f} hours. That is **{sp['speedup']}x** faster "
           f"([speed.json](evidence/speed.json), recomputed by `squall verify`).", "",
           "Renting more GPUs does not shrink the fixed part of each GPU's time: about 2 minutes to start, install and load "
           "the model. The gain grows with the work per GPU, which is why the record (51 forecasts per GPU) gains far more "
           "than one 51-forecast date spread over 8 GPUs."]

    runs_t = ["| Run | What | Forecasts | GPUs used (rented) | Countries | Minutes | Vast invoice |", "|---|---|---|---|---|---|---|"]
    what = {"dry1": "first test, stopped at once (a status-check bug)", "dry2": "test: 2 GPUs, one destroyed on purpose",
            "record": "the 10-date record", "record-fill": "the record's last 3 members (after a slow host)",
            "speed-1gpu": "one-GPU timing for the speed-up", live_id: "the live run",
            "gpu-3090a": "GPU test: RTX 3090, machine A", "gpu-3090b": "GPU test: RTX 3090, machine B", "gpu-4090": "GPU test: RTX 4090",
            "gpu-v100": "GPU test: Tesla V100", "gpu-a5000": "GPU test: RTX A5000 (could not download the model)",
            "spread-a1.5": "spread fix, tuning, alpha 1.5", "spread-a2.0": "spread fix, tuning, alpha 2.0",
            "spread-test": "spread fix, held-out test"}
    for k, m in rs.items():
        n = len([j for h in m["hosts"] for j in h["jobs_done"] if j.startswith("mem")])
        runs_t.append(f"| [{k}](evidence/runs/{k}/) | {what.get(k, '')} | {n} | {len(used(m))} ({len(m['hosts'])}) | "
                      f"{', '.join(m['countries']) or '-'} | {m['minutes']:.0f} | ${m['usd']:.2f} |")
    runs_t += ["", "Rented counts include GPUs that were replaced (lost, never started, or slow)."]

    ver = subprocess.run([sys.executable, "-m", "squall.cli", "verify", "--evidence", EV], cwd=ROOT, capture_output=True, text=True).stdout
    keep = [ln for ln in ver.strip().splitlines() if not ln.strip().startswith(("T2m", "T850", "U10", "Z500")) or " day 10" in ln]
    vt = "Expected output (abridged):\n\n```\n" + "\n".join(keep) + "\n```"
    short = [ln for ln in keep if ln.startswith(("sha256", "record", "speed", "spread fix", "GPU test", "GPU busy", "VERIFY"))]
    vs = "```\n" + "\n".join(short) + "\n```"

    fill_map = {"LEAD": lead, "KEYNUMBERS": "\n".join(kn), "TABLE": "\n".join(tab), "SPREAD": "\n".join(sprd),
                "BUTTERFLY": "\n".join(bt), "SPEED": "\n".join(spd), "SPREADFIX": "\n".join(sfix), "HOWBUILT": "\n".join(hb), "RUNS": "\n".join(runs_t), "VERIFY": vt, "VERIFY_SHORT": vs,
                "METHOD": open(os.path.join(ROOT, "docs", "method.md")).read().strip(),
                "ENG": open(os.path.join(ROOT, "docs", "engineering.md")).read().strip()}
    for k, v in fill_map.items():
        t = t.replace("{{" + k + "}}", v)
    assert "{{" not in t, "unfilled placeholder"
    open(os.path.join(ROOT, "README.md"), "w").write(t)
    h = open(os.path.join(ROOT, "docs", "how-we-built.template.md")).read()
    gtext = "\n".join(bt[bt.index("**Repeated on 3 more start dates and 5 rented GPUs** (rule written first: [PROTOCOL-GPU-TEST.txt](evidence/PROTOCOL-GPU-TEST.txt)):"):])
    commits = subprocess.run(["git", "log", "--reverse", "--format=| [`%h`](https://github.com/Jennycruzy/squall/commit/%h) | %ad | %s |",
                              "--date=format:%d %b %H:%M UTC"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    rel = lambda x: x.replace("](evidence/", "](../evidence/").replace("](docs/", "](").replace("](tests/", "](../tests/")  # noqa: E731
    h = (h.replace("{{GPUTEST}}", rel(gtext)).replace("{{SPREADFIX}}", rel("\n".join(sfix)))
          .replace("{{COMMITS}}", "| Commit | Time | What |\n|---|---|---|\n" + commits))
    assert "{{" not in h, "unfilled placeholder in how-we-built"
    open(os.path.join(ROOT, "docs", "HOW-WE-BUILT.md"), "w").write(h)
    print(lead)


if __name__ == "__main__":
    main()
