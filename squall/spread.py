"""Spread fix and wider GPU test: scoring from the 1-degree member files (rules in evidence/PROTOCOL-*.txt)."""
from __future__ import annotations

import itertools
import os

import numpy as np

from squall.core import FIELDS, crps_ensemble, rmse, spread

DAYS = list(range(1, 11))


def load_members(raw: str, date: str, members) -> dict:
    """{field_dNN: (n, lat, lon)} for the given members; raises if any member file is missing."""
    out: dict = {}
    for m in members:
        p = os.path.join(raw, f"m_{date}_{m:02d}.npz")
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        z = np.load(p)
        for k in FIELDS:
            for d in DAYS:
                out.setdefault(f"{k}_d{d:02d}", []).append(z[f"{k}_d{d:02d}"].astype(np.float32))
    return {k: np.stack(v) for k, v in out.items()}


def ensemble_scores(raw: str, ref_raw: str, date: str, members) -> list:
    """Per field and day: error of the ensemble average, spread, spread/error, fair CRPS."""
    ref = np.load(os.path.join(ref_raw, f"r_{date}.npz"))
    mem = load_members(raw, date, members)
    rows = []
    for d in DAYS:
        if f"truth_Z500_d{d:02d}" not in ref:
            continue
        for k in FIELDS:
            x = mem[f"{k}_d{d:02d}"]
            y = ref[f"truth_{k}_d{d:02d}"]
            err = rmse(x.mean(0), y)
            spr = spread(x.var(0, ddof=1))
            rows.append({"date": date, "day": d, "field": k, "members": int(x.shape[0]), "rmse_mean": err,
                         "spread": spr, "ratio": spr / err, "crps": crps_ensemble(x, y)})
    return rows


def summarise(rows: list) -> dict:
    """Means over dates, per field and day, and the headline numbers the rule uses."""
    tab = {}
    for r in rows:
        t = tab.setdefault((r["field"], r["day"]), {"rmse_mean": [], "spread": [], "ratio": [], "crps": []})
        for k in t:
            t[k].append(r[k])
    table = [{"field": f, "day": d, **{k: float(np.mean(v)) for k, v in t.items()}} for (f, d), t in sorted(tab.items())]
    return {"table": table,
            "mean_abs_1_minus_ratio": float(np.mean([abs(1 - t["ratio"]) for t in table])),
            "mean_crps_by_field": {f: float(np.mean([t["crps"] for t in table if t["field"] == f])) for f in FIELDS}}


def verdict(base: dict, fix: dict) -> dict:
    """The rule in evidence/PROTOCOL-SPREAD.txt."""
    g0, g1 = base["mean_abs_1_minus_ratio"], fix["mean_abs_1_minus_ratio"]
    crps_lower = all(fix["mean_crps_by_field"][f] < base["mean_crps_by_field"][f] for f in FIELDS)
    worst = 0.0
    for t1 in fix["table"]:
        if t1["day"] in (5, 10):
            t0 = next(t for t in base["table"] if t["field"] == t1["field"] and t["day"] == t1["day"])
            worst = max(worst, t1["rmse_mean"] / t0["rmse_mean"] - 1)
    gap_down = g1 <= g0 * (2 / 3)
    ok_mean = worst <= 0.03
    if gap_down and crps_lower and ok_mean:
        word = "FIXED"
    elif g1 < g0:
        word = "IMPROVED"
    else:
        word = "NOT FIXED"
    return {"verdict": word, "gap_before": g0, "gap_after": g1, "gap_drop": 1 - g1 / g0 if g0 else 0.0,
            "crps_lower_all_fields": crps_lower, "worst_rmse_rise_day5_10": worst}


def gpu_gaps(raws: dict, ref_raw: str, dates, member: int = 0, field: str = "Z500") -> dict:
    """raws: {label: raw dir} with the same member run on different GPUs. Gaps between every pair, per date and day."""
    out = {"pairs": {}, "spread": {}}
    data = {lab: {d: np.load(os.path.join(r, f"m_{d}_{member:02d}.npz")) for d in dates} for lab, r in raws.items()}
    for d in dates:
        ref = np.load(os.path.join(ref_raw, f"r_{d}.npz"))
        out["spread"][d] = [spread(ref[f"ensvar_{field}_d{k:02d}"]) for k in DAYS]
    for a, b in itertools.combinations(sorted(raws), 2):
        out["pairs"][f"{a}|{b}"] = {d: [rmse(data[a][d][f"{field}_d{k:02d}"], data[b][d][f"{field}_d{k:02d}"]) for k in DAYS]
                                    for d in dates}
    return out
