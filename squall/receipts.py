"""Receipts: GPU-busy time from nvidia-smi logs, the evidence manifest, and `squall verify`."""
from __future__ import annotations

import glob
import hashlib
import json
import os

BUSY = 50  # percent utilisation that counts as busy
STEP_S = 10  # nvidia-smi -l 10


def busy_seconds(csv_text: str) -> tuple[int, int]:
    """(busy seconds, logged seconds) from 'timestamp, util %, mem MiB' lines."""
    busy = total = 0
    for ln in csv_text.splitlines():
        parts = [p.strip() for p in ln.split(",")]
        if len(parts) < 2:
            continue
        try:
            u = int(parts[1].split()[0])
        except (ValueError, IndexError):
            continue
        total += STEP_S
        if u >= BUSY:
            busy += STEP_S
    return busy, total


def busy_hours(run_dirs: list[str]) -> dict:
    out = {"hosts": [], "busy_h": 0.0, "logged_h": 0.0}
    for rd in run_dirs:
        for f in sorted(glob.glob(os.path.join(rd, "hosts", "*.gpu.csv"))):
            b, t = busy_seconds(open(f).read())
            out["hosts"].append({"run": os.path.basename(rd), "iid": os.path.basename(f).split(".")[0],
                                 "busy_min": round(b / 60, 1), "logged_min": round(t / 60, 1)})
            out["busy_h"] += b / 3600
            out["logged_h"] += t / 3600
    out["busy_h"] = round(out["busy_h"], 3)
    out["logged_h"] = round(out["logged_h"], 3)
    return out


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(evidence: str) -> dict:
    files = sorted(p for p in glob.glob(os.path.join(evidence, "**", "*"), recursive=True)
                   if os.path.isfile(p) and not p.endswith("SHA256SUMS.json"))
    m = {os.path.relpath(p, evidence): sha256(p) for p in files}
    json.dump(m, open(os.path.join(evidence, "SHA256SUMS.json"), "w"), indent=1, sort_keys=True)
    return m


def verify(evidence: str) -> int:
    """Check every evidence file's sha256, then re-compute the headline table from the per-date score rows."""
    from squall.score import table, verdict, verdict_hres
    ok = True
    m = json.load(open(os.path.join(evidence, "SHA256SUMS.json")))
    for rel, h in m.items():
        p = os.path.join(evidence, rel)
        if not os.path.exists(p) or sha256(p) != h:
            print(f"FAIL sha256 {rel}")
            ok = False
    print(f"sha256: {len(m)} files {'ok' if ok else 'MISMATCH'}")
    rec = os.path.join(evidence, "record", "scores.json")
    if os.path.exists(rec):
        s = json.load(open(rec))
        rows = [r for d in s["dates"] for r in d["rows"]]
        again = table(rows)
        for a, b in zip(again, s["table"]):
            for k in ("squall_ens_mean", "ecmwf_ens_mean", "squall_lower_on"):
                if abs(a[k] - b[k]) > 1e-9:
                    print(f"FAIL table {a['field']} d{a['day']} {k}: {a[k]} vs {b[k]}")
                    ok = False
        print(f"record: {len(s['dates'])} start dates, {sum(len(d['members']) for d in s['dates'])} ensemble members")
        for r in again:
            if r["day"] in (1, 3, 5, 7, 10):
                print(f"  {r['field']:5s} day {r['day']:2d}: Squall 50 {r['squall_ens_mean']:7.2f} | ECMWF single {r['ecmwf_hres']:7.2f}"
                      f" -> {verdict_hres(r)} | ECMWF 50 {r['ecmwf_ens_mean']:7.2f} -> {verdict(r)}")
    sp = os.path.join(evidence, "speed.json")
    if os.path.exists(sp):
        want = json.load(open(sp))
        r1 = json.load(open(os.path.join(evidence, "runs", want["single_run"], "manifest.json")))
        r2 = json.load(open(os.path.join(evidence, "runs", want["multi_run"], "manifest.json")))
        got = speedup(r1, r2, want["multi_forecasts"])
        if got["speedup"] != want["speedup"]:
            print(f"FAIL speed-up {got['speedup']} vs {want['speedup']}")
            ok = False
        print(f"speed: {got['single_forecasts']} forecasts on 1 GPU took {got['single_minutes']} min; {got['multi_forecasts']} on "
              f"{got['multi_gpus']} GPUs took {got['multi_minutes']} min = {got['speedup']}x faster than one GPU at the measured rate")
    st = os.path.join(evidence, "spread", "test.json")
    if os.path.exists(st):
        from squall.spread import verdict as spread_verdict
        t = json.load(open(st))
        again = spread_verdict(t["baseline"], t["fixed"])
        if again["verdict"] != t["verdict"]["verdict"] or abs(again["gap_after"] - t["verdict"]["gap_after"]) > 1e-12:
            print("FAIL spread verdict does not match its tables")
            ok = False
        print(f"spread fix: gap {again['gap_before']:.2f} -> {again['gap_after']:.2f} on held-out dates, verdict {again['verdict']}")
    gp = os.path.join(evidence, "gpu-test", "summary.json")
    if os.path.exists(gp):
        g = json.load(open(gp))
        w = max((q for q in g["pairs"] if not q["same_model"]), key=lambda q: q["day10_gap_over_spread_pct"])
        if abs(w["day10_gap_over_spread_pct"] - g["worst_different_models"]["day10_gap_over_spread_pct"]) > 1e-9:
            print("FAIL GPU test worst pair")
            ok = False
        print(f"GPU test: worst different-model gap {w['day10_gap_over_spread_pct']:.1f}% of spread at day 10, verdict {g['verdict']}")
    bh = os.path.join(evidence, "gpu_busy.json")
    if os.path.exists(bh):
        b = json.load(open(bh))
        print(f"GPU busy: {b['busy_h']:.2f} h on {len(b['hosts'])} hosts (nvidia-smi, >= {BUSY}% utilisation)")
    print("VERIFY OK" if ok else "VERIFY FAILED")
    return 0 if ok else 1


def bill_from_invoices(invoices: list, run_dirs: list[str]) -> dict:
    """Vast's own charge lines (GPU, storage, download, upload) summed per run, from `vastai show invoices --raw`."""
    out = {}
    for rd in run_dirs:
        m = json.load(open(os.path.join(rd, "manifest.json")))
        ids = {h["iid"] for h in m["hosts"]}
        parts: dict = {}
        for r in invoices:
            if r.get("type") == "charge" and r.get("instance_id") in ids:
                d = r.get("description", "")
                kind = "gpu" if "GPU" in d else "storage" if "storage" in d else "download" if "download" in d else \
                    "upload" if "upload" in d else "other"
                parts[kind] = parts.get(kind, 0.0) + float(r["amount"])
        bill = {"run_id": m["run_id"], "instances": len(ids), "parts": {k: round(v, 4) for k, v in parts.items()},
                "total": round(sum(parts.values()), 4), "rates_estimate": m["cost_from_rates"], "source": "vastai show invoices"}
        json.dump(bill, open(os.path.join(rd, "bill.json"), "w"), indent=1)
        out[m["run_id"]] = bill
    return out


def speedup(single_run: dict, multi_run: dict, multi_forecasts: int) -> dict:
    """Measured one-GPU rate (complete run) applied to the many-GPU run's forecasts, against its measured wall time."""
    n1 = len([j for h in single_run["hosts"] for j in h["jobs_done"] if j.startswith("mem")])
    per = single_run["minutes"] / n1
    est = per * multi_forecasts
    return {"single_run": single_run["run_id"], "single_gpu": [h["gpu"] for h in single_run["hosts"] if h["jobs_done"]],
            "single_forecasts": n1, "single_minutes": single_run["minutes"], "single_min_per_forecast": round(per, 3),
            "multi_run": multi_run["run_id"], "multi_forecasts": multi_forecasts, "multi_minutes": multi_run["minutes"],
            "multi_gpus": len([h for h in multi_run["hosts"] if h["jobs_done"]]),
            "one_gpu_estimate_minutes": round(est, 1), "speedup": round(est / multi_run["minutes"], 2)}
