"""Once per start date, on the coordinator: the mean of ECMWF's 50 perturbed starts, minus the HRES start.

Every GPU host needs that mean to build its member starts (member = HRES + (ENS member - mean)). Computing it
on each host meant each host downloading all 50 members (1.4 GB) to run its 6-7 forecasts. Done here once,
each host downloads only its own members (~30 MB each) and this one file.
Output: <out_dir>/<date>/meandiff.npz (float32: u = mean - HRES upper, s = mean - HRES surface) + .sha256.
Streams GRIB messages so memory stays near one copy of the state (~300 MB).
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np

from squall.core import LEVELS, SURFACE, UPPER, G, orient
from squall.host.runner import fetch, fetch_parallel, read_grib, stack_state


def _sum_members(path: str, acc: dict, count: dict) -> None:
    import eccodes
    with open(path, "rb") as f:
        while True:
            h = eccodes.codes_grib_new_from_file(f)
            if h is None:
                break
            try:
                sn = eccodes.codes_get(h, "shortName")
                lev = 0 if sn in SURFACE else int(eccodes.codes_get(h, "level"))
                nj, ni = eccodes.codes_get(h, "Nj"), eccodes.codes_get(h, "Ni")
                v = orient(eccodes.codes_get_values(h).reshape(nj, ni),
                           eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees"),
                           eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")).astype(np.float32)
                k = (sn, lev)
                if k in acc:
                    acc[k] += v
                else:
                    acc[k] = v
                count[k] = count.get(k, 0) + 1
            finally:
                eccodes.codes_release(h)


def prepare(date: str, out_dir: str, work: str = "/tmp/squall-prep") -> dict:
    t0 = time.time()
    d = os.path.join(work, date)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(out_dir, date)
    if os.path.exists(os.path.join(dst, "meandiff.npz.sha256")):
        return {"date": date, "cached": True}
    base = dict(date=date, time=0, step=0)
    fetch(f"{d}/h_pl.grib2", stream="oper", type="fc", levtype="pl", levelist=LEVELS, param=UPPER, **base)
    fetch(f"{d}/h_sf.grib2", stream="oper", type="fc", levtype="sfc", param=SURFACE, **base)
    g = read_grib(f"{d}/h_pl.grib2")
    g.update({(k[0], 0, 0, k[3]): v for k, v in read_grib(f"{d}/h_sf.grib2").items()})
    hu, hs = stack_state(g, 0)
    del g
    import gc
    gc.collect()
    ens = dict(stream="enfo", type="pf", **base)
    halves = [list(range(1, 26)), list(range(26, 51))]
    fetch_parallel(f"{d}/e_pl.grib2", [dict(param=[p], number=h) for p in UPPER for h in halves], levtype="pl", levelist=LEVELS, **ens)
    fetch_parallel(f"{d}/e_sf.grib2", [dict(number=h) for h in halves], levtype="sfc", param=SURFACE, **ens)
    t_dl = time.time() - t0
    acc: dict = {}
    count: dict = {}
    for f in ("e_pl.grib2", "e_sf.grib2"):
        _sum_members(os.path.join(d, f), acc, count)
    bad = {k: c for k, c in count.items() if c != 50}
    if bad or len(acc) != len(UPPER) * len(LEVELS) + len(SURFACE):
        raise RuntimeError(f"ENS fields incomplete: {len(acc)} fields, counts off: {list(bad.items())[:5]}")
    # mean - HRES, field by field, freeing each sum as it is used (keeps peak memory low on a shared machine)
    du = hu  # reuse the HRES array in place
    for a, p in enumerate(UPPER):
        for b, L in enumerate(LEVELS):
            m = acc.pop((p, L)) / 50.0
            if p == "gh":
                m *= G
            du[a, b] = m - du[a, b]
    ds = hs
    for a, p in enumerate(SURFACE):
        ds[a] = acc.pop((p, 0)) / 50.0 - ds[a]
    z500 = float(np.sqrt(np.mean(du[0, LEVELS.index(500)] ** 2)))
    os.makedirs(dst, exist_ok=True)
    tmp = os.path.join(dst, "meandiff.tmp.npz")
    np.savez_compressed(tmp, u=du.astype(np.float32, copy=False), s=ds.astype(np.float32, copy=False))
    os.replace(tmp, os.path.join(dst, "meandiff.npz"))
    h = hashlib.sha256(open(os.path.join(dst, "meandiff.npz"), "rb").read()).hexdigest()
    open(os.path.join(dst, "meandiff.npz.sha256"), "w").write(h + "\n")
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    return {"date": date, "download_s": round(t_dl), "total_s": round(time.time() - t0), "sha256": h,
            "z500_rmse_mean_vs_hres": z500}


if __name__ == "__main__":
    print(prepare(sys.argv[1], sys.argv[2]))
