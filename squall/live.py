"""Turn a run's per-member town values into the page's town tiles (10 x 10 degree, one small JSON each)."""
from __future__ import annotations

import glob
import json
import os
import re

import numpy as np

from squall.towns import products

TILE = 10


def tile_of(lat: float, lon: float) -> str:
    return f"{int(np.floor((lat + 90) / TILE)):02d}_{int(np.floor(((lon + 180) % 360) / TILE)):02d}"


def build_tiles(run_dir: str, towns_json: str, out_dir: str, date: str) -> dict:
    files = sorted(glob.glob(os.path.join(run_dir, "raw", f"t_{date}_*.npy")))
    ids = [int(re.search(r"_(\d\d)\.npy$", f).group(1)) for f in files]
    ens = [np.load(f) for f, m in zip(files, ids) if m >= 1]
    if not ens:
        raise RuntimeError("no member town files")
    members = np.stack(ens).astype(np.float32)  # (member, day, 2, town)
    p = products(members)
    towns = json.load(open(towns_json))
    os.makedirs(out_dir, exist_ok=True)
    tiles: dict = {}
    for t in towns:
        k = t["id"]
        tiles.setdefault(tile_of(t["lat"], t["lon"]), {})[str(k)] = {
            "t": [[round(float(p[q][d, k]), 1) for d in range(p["t_p50"].shape[0])] for q in ("t_p10", "t_p50", "t_p90")],
            "w": [[round(float(p[q][d, k]), 1) for d in range(p["w_p50"].shape[0])] for q in ("w_p10", "w_p50", "w_p90")],
            "frost": [round(float(x), 2) for x in p["p_frost"][:, k]],
            "heat": [round(float(x), 2) for x in p["p_heat"][:, k]],
            "wind": [round(float(x), 2) for x in p["p_wind"][:, k]],
        }
    for name, rows in tiles.items():
        json.dump(rows, open(os.path.join(out_dir, f"{name}.json"), "w"), separators=(",", ":"))
    index = [[t["id"], t["name"], t["cc"], round(t["lat"], 2), round(t["lon"], 2), tile_of(t["lat"], t["lon"]), t["pop"]]
             for t in towns]
    json.dump(index, open(os.path.join(out_dir, "index.json"), "w"), separators=(",", ":"), ensure_ascii=False)
    return {"members": len(ens), "towns": len(towns), "tiles": len(tiles)}
