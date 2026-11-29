"""Score a run against ECMWF from the small files the hosts returned (1-degree fields)."""
from __future__ import annotations

import glob
import json
import os
import re

import numpy as np

from squall.core import FIELDS, Accum, rmse, spread

DAYS = list(range(1, 11))


def score_date(raw: str, date: str) -> dict:
    ref = np.load(os.path.join(raw, f"r_{date}.npz"))
    files = sorted(glob.glob(os.path.join(raw, f"m_{date}_*.npz")))
    members = sorted(int(re.search(r"_(\d\d)\.npz$", f).group(1)) for f in files)
    ens_ids = [m for m in members if m >= 1]
    acc = Accum()
    single = None
    for m in members:
        z = np.load(os.path.join(raw, f"m_{date}_{m:02d}.npz"))
        fields = {f"{k}_d{d:02d}": z[f"{k}_d{d:02d}"] for k in FIELDS for d in DAYS}
        if m == 0:
            single = fields
        else:
            acc.add(fields)
    rows = []
    for d in DAYS:
        if f"truth_Z500_d{d:02d}" not in ref:
            continue  # that day has not happened yet when this was scored
        for k in FIELDS:
            key = f"{k}_d{d:02d}"
            truth = ref[f"truth_{k}_d{d:02d}"]
            row = {"date": date, "day": d, "field": k,
                   "ecmwf_hres": rmse(ref[f"hres_{k}_d{d:02d}"], truth),
                   "ecmwf_ens_mean": rmse(ref[f"ens_{k}_d{d:02d}"], truth),
                   "ecmwf_spread": spread(ref[f"ensvar_{k}_d{d:02d}"]),
                   "persistence": rmse(ref[f"truth_{k}_d00"], truth)}
            if single is not None:
                row["squall_single"] = rmse(single[key], truth)
            if acc.n:
                row["squall_ens_mean"] = rmse(acc.mean[key], truth)
                row["squall_spread"] = spread(acc.var(key))
                row["squall_members"] = acc.n
            rows.append(row)
    return {"date": date, "members": ens_ids, "single": single is not None, "rows": rows}


def score_run(run_dir: str) -> dict:
    raw = os.path.join(run_dir, "raw")
    dates = sorted(re.search(r"r_(\d{4}-\d\d-\d\d)\.npz$", f).group(1) for f in glob.glob(os.path.join(raw, "r_*.npz")))
    out = {"dates": [score_date(raw, d) for d in dates]}
    out["table"] = table([r for s in out["dates"] for r in s["rows"]])
    json.dump(out, open(os.path.join(run_dir, "scores.json"), "w"), indent=1)
    return out


SYSTEMS = ["squall_ens_mean", "ecmwf_ens_mean", "squall_single", "ecmwf_hres", "persistence"]


def table(rows: list) -> list:
    """Mean over start dates per (field, day), with min-max and how often Squall's ensemble mean beat ECMWF's."""
    out = []
    for k in FIELDS:
        for d in DAYS:
            rs = [r for r in rows if r["field"] == k and r["day"] == d and "squall_ens_mean" in r]
            if not rs:
                continue
            row = {"field": k, "day": d, "starts": len(rs)}
            for s in SYSTEMS + ["squall_spread", "ecmwf_spread"]:
                v = [r[s] for r in rs if s in r]
                if v:
                    row[s] = float(np.mean(v))
                    row[s + "_min"] = float(np.min(v))
                    row[s + "_max"] = float(np.max(v))
            row["squall_lower_on"] = sum(r["squall_ens_mean"] < r["ecmwf_ens_mean"] for r in rs)
            row["squall_lower_than_hres_on"] = sum(r["squall_ens_mean"] < r["ecmwf_hres"] for r in rs)
            row["ratio_vs_ecmwf_ens"] = row["squall_ens_mean"] / row["ecmwf_ens_mean"]
            out.append(row)
    return out


def verdict_hres(row: dict) -> str:
    """Same rule as verdict(), against ECMWF's single high-resolution forecast (HRES)."""
    n = row["starts"]
    pct = (1 - row["squall_ens_mean"] / row["ecmwf_hres"]) * 100
    if row["squall_ens_mean"] < row["ecmwf_hres"] and row["squall_lower_than_hres_on"] >= int(np.ceil(0.7 * n)):
        return f"beats ECMWF's single forecast, {pct:.0f}% lower error ({row['squall_lower_than_hres_on']} of {n} starts)"
    if abs(pct) < 0.5:
        return f"level with ECMWF's single forecast ({row['squall_lower_than_hres_on']} of {n} starts lower)"
    return f"within {-pct:.0f}% of ECMWF's single forecast" if pct < 0 else f"{pct:.0f}% lower error than ECMWF's single forecast ({row['squall_lower_than_hres_on']} of {n} starts)"


def verdict(row: dict) -> str:
    """Frozen wording rule (evidence/PROTOCOL-RECORD.txt)."""
    n = row["starts"]
    if row["squall_ens_mean"] < row["ecmwf_ens_mean"] and row["squall_lower_on"] >= int(np.ceil(0.7 * n)):
        return f"beats ECMWF's ensemble mean ({row['squall_lower_on']} of {n} starts)"
    pct = (row["ratio_vs_ecmwf_ens"] - 1) * 100
    return f"within {pct:.0f}% of ECMWF's ensemble mean" if pct >= 0 else f"{-pct:.0f}% lower error than ECMWF's ensemble mean ({row['squall_lower_on']} of {n} starts)"
