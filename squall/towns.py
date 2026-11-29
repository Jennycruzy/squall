"""World towns (GeoNames cities15000, CC BY 4.0) and per-town products from the 50 members."""
from __future__ import annotations

import io
import json
import os
import urllib.request
import zipfile

import numpy as np

from squall.core import nearest_index

URL = "https://download.geonames.org/export/dump/cities15000.zip"
FROST_C, HEAT_C, WIND_MS = 0.0, 35.0, 15.0


def land_points(i: np.ndarray, j: np.ndarray, lsm: np.ndarray, reach: int = 3):
    """Move each town's grid point to the nearest land point (land-sea mask >= 0.5) within `reach` cells,
    so a coastal town does not get sea temperatures. Towns with no land nearby keep their point."""
    i2, j2 = i.copy(), j.copy()
    n = lsm.shape[1]
    for k in range(len(i)):
        if lsm[i[k], j[k]] >= 0.5:
            continue
        best = None
        for di in range(-reach, reach + 1):
            for dj in range(-reach, reach + 1):
                a, b = i[k] + di, (j[k] + dj) % n
                if 0 <= a < lsm.shape[0] and lsm[a, b] >= 0.5:
                    d = di * di + dj * dj
                    if best is None or d < best[0]:
                        best = (d, a, b)
        if best:
            i2[k], j2[k] = best[1], best[2]
    return i2, j2


def build(out_dir: str, lsm: np.ndarray | None = None) -> int:
    """towns.json (id, name, country, lat, lon, population) + towns_ij.npy (grid indices, 2 x n)."""
    os.makedirs(out_dir, exist_ok=True)
    data = urllib.request.urlopen(URL, timeout=120).read()
    rows = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for ln in z.read("cities15000.txt").decode("utf-8").splitlines():
            p = ln.split("\t")
            rows.append({"name": p[1], "ascii": p[2], "lat": float(p[4]), "lon": float(p[5]), "cc": p[8],
                         "adm": p[10], "pop": int(p[14] or 0)})
    rows.sort(key=lambda r: -r["pop"])
    for k, r in enumerate(rows):
        r["id"] = k
    i, j = nearest_index(np.array([r["lat"] for r in rows]), np.array([r["lon"] for r in rows]))
    if lsm is not None:
        i, j = land_points(i, j, lsm)
    np.save(os.path.join(out_dir, "towns_ij.npy"), np.stack([i, j]).astype(np.int32))
    json.dump(rows, open(os.path.join(out_dir, "towns.json"), "w"), separators=(",", ":"), ensure_ascii=False)
    return len(rows)


def products(members: np.ndarray) -> dict:
    """members: (n_members, day, 2 [t2m C, wind m/s], town) -> per town per day percentiles and chances."""
    t = members[:, :, 0].astype(np.float32)
    w = members[:, :, 1].astype(np.float32)
    tq = np.percentile(t, [10, 50, 90], axis=0)
    wq = np.percentile(w, [10, 50, 90], axis=0)
    return {"t_p10": tq[0], "t_p50": tq[1], "t_p90": tq[2], "w_p10": wq[0], "w_p50": wq[1], "w_p90": wq[2],
            "p_frost": (t < FROST_C).mean(0), "p_heat": (t > HEAT_C).mean(0), "p_wind": (w > WIND_MS).mean(0)}
