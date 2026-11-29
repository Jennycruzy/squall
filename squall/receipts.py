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
    from squall.score import table, verdict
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
            if r["day"] in (1, 3, 5, 10):
                print(f"  {r['field']:5s} day {r['day']:2d}: Squall {r['squall_ens_mean']:8.2f}  ECMWF {r['ecmwf_ens_mean']:8.2f}"
                      f"  -> {verdict(r)}")
    bh = os.path.join(evidence, "gpu_busy.json")
    if os.path.exists(bh):
        b = json.load(open(bh))
        print(f"GPU busy: {b['busy_h']:.2f} h on {len(b['hosts'])} hosts (nvidia-smi, >= {BUSY}% utilisation)")
    print("VERIFY OK" if ok else "VERIFY FAILED")
    return 0 if ok else 1
