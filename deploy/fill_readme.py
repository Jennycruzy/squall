"""Fill README.template.md from evidence/ so every number in the README comes from the receipts.
Usage: python deploy/fill_readme.py  (reads README.template.md, writes README.md)"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squall.score import verdict, verdict_hres  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(ROOT, "evidence")
NAMES = {"Z500": "500 hPa height (m²/s²)", "T850": "850 hPa temperature (K)", "T2m": "2 m temperature (K)", "U10": "10 m wind (m/s)"}


def runs():
    out = {}
    for r in sorted(os.listdir(os.path.join(EV, "runs"))):
        p = os.path.join(EV, "runs", r, "manifest.json")
        if os.path.exists(p):
            out[r] = json.load(open(p))
            b = os.path.join(EV, "runs", r, "bill.json")
            out[r]["bill"] = json.load(open(b))["total"] if os.path.exists(b) else out[r]["cost_from_rates"]
    return out


def main():
    t = open(os.path.join(ROOT, "README.template.md")).read()
    s = json.load(open(os.path.join(EV, "record", "scores.json")))
    rows = s["table"]
    n_dates = len(s["dates"])
    n_members = sum(len(d["members"]) for d in s["dates"])
    rs = runs()
    rec = rs["record"]
    live_id = open(os.path.join(EV, "LIVE_RUN")).read().strip() if os.path.exists(os.path.join(EV, "LIVE_RUN")) else None
    live = rs.get(live_id) if live_id else None
    busy = json.load(open(os.path.join(EV, "gpu_busy.json")))
    lead_run = live or rec
    used = [h for h in lead_run["hosts"] if h["jobs_done"]]
    d10 = [r for r in rows if r["day"] == 10]
    allwin = all(r["squall_lower_than_hres_on"] == r["starts"] for r in d10)
    best = max(d10, key=lambda r: 1 - r["squall_ens_mean"] / r["ecmwf_hres"])
    lo = min(1 - r["squall_ens_mean"] / r["ecmwf_hres"] for r in d10) * 100
    hi = max(1 - r["squall_ens_mean"] / r["ecmwf_hres"] for r in d10) * 100
    lead = (f"Europe's weather centre runs 50 forecasts at once on a supercomputer. We ran 50 from its own starting points "
            f"on {len([h for h in lead_run['hosts'] if h['jobs_done']])} rented GPUs in {len(lead_run['countries'])} countries: "
            f"{round(lead_run['minutes'])} minutes, ${lead_run['bill']:.2f}. Over {n_dates} past start dates, their average beat "
            f"ECMWF's own single forecast at day 10 on {'every field, every date' if allwin else 'most dates'} "
            f"({lo:.0f}-{hi:.0f}% lower error).")
    tab = [f"{n_dates} start dates (1-19 Nov 2026, every other day), {n_members} ensemble members plus one single run per date, "
           f"run on {len([h for h in rec['hosts'] if h['jobs_done']])} rented GPUs in {len(rec['countries'])} countries "
           f"({', '.join(rec['countries'])}) for ${rec['bill'] + rs.get('record-fill', {}).get('bill', 0):.2f} on Vast's invoice. Error against ECMWF's analysis (lower is better), "
           f"mean over the start dates; the min-max across dates is in [scores.json](evidence/record/scores.json).", "",
           "| Field | Day | Squall 50-member mean | ECMWF 50-member mean | ECMWF single (HRES) | Squall single | No change | vs ECMWF single | vs ECMWF 50 |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["day"] in (1, 3, 5, 7, 10):
            tab.append(f"| {NAMES[r['field']]} | {r['day']} | {r['squall_ens_mean']:.2f} | {r['ecmwf_ens_mean']:.2f} | "
                       f"{r['ecmwf_hres']:.2f} | {r['squall_single']:.2f} | {r['persistence']:.2f} | {verdict_hres(r)} | {verdict(r)} |")
    tab += ["", "Truth is ECMWF's own analysis, which favours ECMWF. Spread against error for both ensembles is in the same file."]
    b = json.load(open(os.path.join(EV, "butterfly", "butterfly.json")))
    bt = [b["answer"], "", "| Day | Gap between GPU models, 500 hPa height (m²/s²) | ECMWF ensemble spread | Gap / spread |", "|---|---|---|---|"]
    for d in b["days"]:
        if d["day"] in (1, 3, 5, 7, 10):
            bt.append(f"| {d['day']} | {d['gap']:.1f} | {d['spread']:.0f} | {100 * d['gap'] / d['spread']:.1f}% |")
    bt += ["", b["note"], f"Start {b['start']}. GPUs: {', '.join(v.split(',')[0].replace('NVIDIA GeForce ', '') for v in b['gpus'].values())}. Hashes of each GPU's day-10 field and the full results: [evidence/butterfly](evidence/butterfly/)."]
    ver = subprocess.run([sys.executable, "-m", "squall.cli", "verify", "--evidence", EV], cwd=ROOT, capture_output=True, text=True).stdout
    vt = "Expected output:\n\n```\n" + ver.strip() + "\n```\n\n" + \
         f"GPU work for this project, from the nvidia-smi logs of every host: **{busy['busy_h']:.2f} GPU-hours busy** " \
         f"(utilisation of 50% or more, sampled every 10 s) out of {busy['logged_h']:.2f} hours logged ([gpu_busy.json](evidence/gpu_busy.json))."
    t = t.replace("{{LEAD}}", lead).replace("{{TABLE}}", "\n".join(tab)).replace("{{BUTTERFLY}}", "\n".join(bt)).replace("{{VERIFY}}", vt)
    assert "{{" not in t, "unfilled placeholder"
    open(os.path.join(ROOT, "README.md"), "w").write(t)
    print(lead)


if __name__ == "__main__":
    main()
