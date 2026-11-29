"""Applies evidence/PROTOCOL-GPU-TEST.txt to the GPU test runs. Usage: python deploy/gpu_test_summary.py <runs_dir> <out_dir>"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squall.spread import gpu_gaps  # noqa: E402

DATES = ["2026-11-05", "2026-11-11", "2026-11-17"]
RUNS = {"gpu-3090a": "RTX 3090 (machine A)", "gpu-3090b": "RTX 3090 (machine B)", "gpu-4090": "RTX 4090",
        "gpu-v100": "Tesla V100", "gpu-a5000": "RTX A5000"}


def main():
    runs, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    ran, failed, machines = {}, [], {}
    for rid, label in RUNS.items():
        m = json.load(open(os.path.join(runs, rid, "manifest.json")))
        if m["jobs_done"] == m["jobs_total"]:
            ran[label] = os.path.join(runs, rid, "raw")
            machines[label] = [{"machine": h.get("machine"), "geo": h["geo"], "gpu": h["gpu"]} for h in m["hosts"] if h["jobs_done"]]
        else:
            failed.append({"gpu": label, "why": m["stop_reason"], "jobs_done": m["jobs_done"]})
    g = gpu_gaps(ran, os.path.join(runs, "record", "raw"), DATES)
    pairs = []
    for pair, v in g["pairs"].items():
        a, b = pair.split("|")
        same_model = a.split(" (")[0] == b.split(" (")[0]
        pairs.append({"a": a, "b": b, "same_model": same_model,
                      "day10_gap": float(np.mean([v[d][9] for d in DATES])),
                      "day10_gap_over_spread_pct": float(np.mean([100 * v[d][9] / g["spread"][d][9] for d in DATES])),
                      "per_date_pct": {d: 100 * v[d][9] / g["spread"][d][9] for d in DATES},
                      "by_day": [float(np.mean([v[d][k] for d in DATES])) for k in range(10)],
                      "bit_identical": all(x == 0.0 for d in DATES for x in v[d])})
    diff = [p for p in pairs if not p["same_model"]]
    worst = max(diff, key=lambda p: p["day10_gap_over_spread_pct"])
    pct = worst["day10_gap_over_spread_pct"]
    word = "SMALL" if pct < 10 else "MEDIUM" if pct <= 50 else "LARGE"
    ctrl = [p for p in pairs if p["same_model"]]
    control_holds = all(p["day10_gap"] <= worst["day10_gap"] / 10 for p in ctrl)
    res = {"dates": DATES, "member": 0, "gpus_ran": machines, "gpus_failed": failed,
           "spread_by_day": [float(np.mean([g["spread"][d][k] for d in DATES])) for k in range(10)],
           "pairs": pairs, "worst_different_models": {"a": worst["a"], "b": worst["b"], "day10_gap_over_spread_pct": pct},
           "verdict": word, "control_holds": control_holds,
           "identical_groups": sorted({p["a"] for p in pairs if p["bit_identical"]} | {p["b"] for p in pairs if p["bit_identical"]})}
    json.dump(res, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("verdict", "control_holds", "worst_different_models", "identical_groups", "gpus_failed")}, indent=1))


if __name__ == "__main__":
    main()
