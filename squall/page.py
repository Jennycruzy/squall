"""Builds the page's data files (JSON + map images) from runs. Static output, served by any web server."""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import struct
import zlib

import numpy as np

# Approximate centres for Vast geolocation strings ("Region, CC"). Used only to place dots on the run map.
PLACES = {
    "US": (39.8, -98.6), "CA": (56.1, -106.3), "DE": (51.2, 10.4), "FR": (46.6, 2.2), "NL": (52.1, 5.3), "BE": (50.5, 4.5),
    "GB": (54.0, -2.0), "SE": (60.1, 18.6), "NO": (60.5, 8.5), "FI": (61.9, 25.7), "PL": (51.9, 19.1), "CZ": (49.8, 15.5),
    "ES": (40.5, -3.7), "PT": (39.4, -8.2), "IT": (41.9, 12.6), "RO": (45.9, 25.0), "BG": (42.7, 25.5), "LT": (55.2, 23.9),
    "LV": (56.9, 24.6), "EE": (58.6, 25.0), "HU": (47.2, 19.5), "AT": (47.5, 14.6), "CH": (46.8, 8.2), "IE": (53.4, -8.2),
    "DK": (56.3, 9.5), "UA": (48.4, 31.2), "SK": (48.7, 19.7), "SI": (46.2, 14.995), "HR": (45.1, 15.2), "RS": (44.0, 21.0),
    "GR": (39.1, 21.8), "IS": (64.9, -19.0), "LU": (49.8, 6.1), "MD": (47.4, 28.4),
    "Oklahoma": (35.5, -97.5), "Texas": (31.0, -99.0), "California": (36.8, -119.4), "Kansas": (38.5, -98.0),
    "Wisconsin": (44.5, -89.5), "Virginia": (37.4, -78.7), "New York": (42.9, -75.5), "New Jersey": (40.1, -74.5),
    "Missouri": (38.5, -92.5), "Utah": (39.3, -111.1), "Oregon": (43.8, -120.6), "Washington": (47.4, -120.7),
    "Nevada": (38.8, -116.4), "Arizona": (34.0, -111.1), "Colorado": (39.1, -105.4), "Illinois": (40.0, -89.2),
    "Georgia": (32.7, -83.4), "Florida": (27.8, -81.7), "Ohio": (40.4, -82.9), "Michigan": (44.3, -85.6),
    "North Carolina": (35.6, -79.4), "Pennsylvania": (41.2, -77.2), "Massachusetts": (42.4, -71.4), "Minnesota": (46.7, -94.7),
    "Iowa": (41.9, -93.1), "Nebraska": (41.5, -99.9), "Wyoming": (43.1, -107.6), "Idaho": (44.1, -114.7),
    "Tennessee": (35.5, -86.6), "Indiana": (40.3, -86.1), "Maryland": (39.0, -76.6), "South Carolina": (33.8, -81.2),
    "Quebec": (52.9, -73.5), "Ontario": (50.0, -85.0), "British Columbia": (53.7, -127.6), "Alberta": (53.9, -116.6),
    "Manitoba": (53.8, -98.8), "Nova Scotia": (44.7, -63.7),
}


def place(geo: str) -> tuple:
    parts = [p.strip() for p in (geo or "").split(",")]
    for p in parts:
        if p in PLACES and len(p) > 2:
            return PLACES[p]
    return PLACES.get(parts[-1].upper(), (0.0, 0.0))


# ------------------------------------------------------------------ PNG (no extra libraries)

def png(rgba: np.ndarray) -> bytes:
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# Temperature colours (degrees C -> RGB), in the spirit of common weather maps.
T_STOPS = [(-40, (145, 90, 190)), (-25, (90, 90, 200)), (-10, (60, 140, 220)), (0, (90, 190, 210)), (8, (110, 200, 140)),
           (16, (200, 210, 90)), (24, (235, 170, 60)), (32, (225, 90, 50)), (40, (160, 30, 60))]


def colour(v: np.ndarray, stops=T_STOPS) -> np.ndarray:
    xs = np.array([s[0] for s in stops], float)
    out = np.zeros(v.shape + (4,), np.uint8)
    for c in range(3):
        out[..., c] = np.interp(v, xs, [s[1][c] for s in stops]).astype(np.uint8)
    out[..., 3] = 190
    return out


def mercator_rows(lat_grid: np.ndarray, height: int, max_lat: float = 85.0) -> np.ndarray:
    """Row index into a 90..-90 latitude grid for each output row of a Web Mercator image."""
    ymax = np.log(np.tan(np.pi / 4 + np.deg2rad(max_lat) / 2))
    y = np.linspace(ymax, -ymax, height)
    lat = np.rad2deg(2 * np.arctan(np.exp(y)) - np.pi / 2)
    step = lat_grid[0] - lat_grid[1]
    return np.clip(np.rint((lat_grid[0] - lat) / step).astype(int), 0, len(lat_grid) - 1)


def mercator_lats(height: int, max_lat: float = 85.0) -> np.ndarray:
    ymax = np.log(np.tan(np.pi / 4 + np.deg2rad(max_lat) / 2))
    y = np.linspace(ymax, -ymax, height)
    return np.rad2deg(2 * np.arctan(np.exp(y)) - np.pi / 2)


def smooth_mercator(field_c: np.ndarray, width: int = 1080, height: int = 720) -> np.ndarray:
    """1-degree field (lat 90..-90, lon 0..359) -> bilinear Mercator grid spanning lon -180..180, lat -85..85."""
    nlat, nlon = field_c.shape
    f = np.roll(field_c.astype(np.float64), nlon // 2, axis=1)  # lon 0..360 -> -180..180
    f = np.concatenate([f, f[:, :1]], axis=1)                    # wrap column for interpolation at +180
    yi = (90.0 - mercator_lats(height)) / (180.0 / (nlat - 1))   # fractional row per output row
    i0 = np.clip(np.floor(yi).astype(int), 0, nlat - 2)
    wy = (yi - i0)[:, None]
    rows = f[i0] * (1 - wy) + f[i0 + 1] * wy
    xi = np.linspace(0, nlon, width, endpoint=False) + 0.5 * nlon / width
    j0 = np.clip(np.floor(xi).astype(int), 0, nlon - 1)
    wx = (xi - j0)[None, :]
    return rows[:, j0] * (1 - wx) + rows[:, j0 + 1] * wx


def field_png(field_c: np.ndarray, path: str) -> None:
    """1-degree field -> smooth Mercator PNG for the map (lon -180..180, lat -85..85)."""
    open(path, "wb").write(png(colour(smooth_mercator(field_c))))


# ------------------------------------------------------------------ site data

def ens_mean_fields(raw: str, date: str, key: str) -> dict:
    files = sorted(glob.glob(os.path.join(raw, f"m_{date}_*.npz")))
    acc, n = {}, 0
    for f in files:
        if f.endswith("_00.npz"):
            continue
        z = np.load(f)
        for d in range(1, 11):
            k = f"{key}_d{d:02d}"
            acc[d] = acc.get(d, 0) + z[k].astype(np.float64)
        n += 1
    return {d: v / n for d, v in acc.items()} if n else {}


def run_summary(run_dir: str) -> dict:
    m = json.load(open(os.path.join(run_dir, "manifest.json")))
    ev = [json.loads(ln) for ln in open(os.path.join(run_dir, "events.jsonl"))]
    hosts = []
    t0 = m["started"]
    for h in m["hosts"]:
        lat, lon = place(h["geo"])
        hosts.append({"gpu": h["gpu"], "geo": h["geo"], "country": h["country"], "dph": h["dph"], "state": h["state"],
                      "jobs": len(h["jobs_done"]), "cost": h["cost"], "lat": lat, "lon": lon, "iid": h["iid"],
                      "minutes": round(((h["ended"] or m["ended"]) - (h["created"] or m["started"])) / 60, 1),
                      "t0": round(((h["created"] or t0) - t0) / 60, 2), "t1": round(((h["ended"] or m["ended"]) - t0) / 60, 2)})
    keep = {"rent", "up", "setup_ok", "lost", "kill_on_purpose", "reassign", "replace", "steal", "destroy", "end_check",
            "job_failed", "retry"}
    events = [{k: e[k] for k in e if k in ("min", "ev", "host", "why", "jobs", "unfinished", "to", "frm", "gpu", "country", "iid")}
              for e in ev if e["ev"] in keep]
    bp = os.path.join(run_dir, "bill.json")
    bill = json.load(open(bp)) if os.path.exists(bp) else None
    # for the page's replay: when each forecast finished, and on which instance
    done = [[e["min"], int(str(e["host"]).rsplit("-", 1)[-1])] for e in ev
            if e["ev"] == "job_done" and str(e.get("host", "")).rsplit("-", 1)[-1].isdigit()]
    return {"run_id": m["run_id"], "minutes": m["minutes"], "done": done, "jobs_done": m["jobs_done"], "jobs_total": m["jobs_total"],
            "cost": bill["total"] if bill else m["cost_from_rates"], "bill": bill, "countries": m["countries"], "hosts": hosts, "events": events,
            "started": m["started"], "stop_reason": m["stop_reason"]}


def build(www: str, runs: str, live: str | None, record: list[str], butterfly: str | None, towns_json: str | None,
          daily: list[str] | None = None, towns_run: str | None = None, speed: dict | None = None) -> dict:
    data = os.path.join(www, "data")
    os.makedirs(data, exist_ok=True)
    site: dict = {"built": __import__("time").time()}
    if record:
        from squall.score import table
        rows, dates = [], []
        for r in record:
            p = os.path.join(runs, r, "scores.json")
            if os.path.exists(p):
                s = json.load(open(p))
                rows += [x for d in s["dates"] for x in d["rows"]]
                dates += [{"date": d["date"], "members": len(d["members"])} for d in s["dates"]]
        site["record"] = {"table": table(rows), "dates": dates, "runs": [run_summary(os.path.join(runs, r)) for r in record]}
    if live:
        rd = os.path.join(runs, live)
        site["live"] = run_summary(rd)
        date = None
        for f in glob.glob(os.path.join(rd, "raw", "m_*_*.npz")):
            date = re.search(r"m_(\d{4}-\d\d-\d\d)_", f).group(1)
        site["live"]["date"] = date
        if date:
            fd = os.path.join(data, "fields", live)
            os.makedirs(fd, exist_ok=True)
            for d, v in ens_mean_fields(os.path.join(rd, "raw"), date, "T2m").items():
                field_png(v - 273.15, os.path.join(fd, f"t2m_d{d:02d}.png"))
            if towns_json:
                from squall.live import build_tiles
                # town values may come from another complete run of the same start date (e.g. with updated town points)
                tr = os.path.join(runs, towns_run) if towns_run else rd
                site["live"]["towns"] = build_tiles(tr, towns_json, os.path.join(data, "towns", live), date)
                site["live"]["towns"]["from_run"] = towns_run or live
    if speed:
        site["speed"] = speed
    ev = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evidence")
    for key, rel in (("gpu_test", "gpu-test/summary.json"), ("spread_fix", "spread/test.json"), ("spread_tune", "spread/tune.json")):
        f = os.path.join(ev, rel)
        if os.path.exists(f):
            d = json.load(open(f))
            if key == "spread_tune":  # keep the page data small: only the choice and the gaps
                d = {k: (v["mean_abs_1_minus_ratio"] if isinstance(v, dict) else v) for k, v in d.items()}
            site[key] = d
    if butterfly and os.path.exists(butterfly):
        site["butterfly"] = json.load(open(butterfly))
    if daily:
        site["daily"] = [run_summary(os.path.join(runs, r)) for r in daily if os.path.exists(os.path.join(runs, r, "manifest.json"))]
    json.dump(site, open(os.path.join(data, "site.json"), "w"), separators=(",", ":"))
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
    for f in glob.glob(os.path.join(here, "*")):
        shutil.copy(f, www)
    return site
