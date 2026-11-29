"""Pure maths shared by the GPU hosts and the coordinator. No I/O, numpy only."""
from __future__ import annotations

import numpy as np

# Pangu-Weather input layout (Huawei release): upper-air z,q,t,u,v on 13 levels, surface msl,u10,v10,t2m.
LEVELS = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 50]
UPPER = ["gh", "q", "t", "u", "v"]
SURFACE = ["msl", "10u", "10v", "2t"]
G = 9.80665  # ECMWF open data gives geopotential height (gh); Pangu wants geopotential z = gh * g

NLAT, NLON = 721, 1440  # 0.25 degree grid, latitude 90 -> -90, longitude 0 -> 359.75
COARSE = 4  # scores use every 4th point = 1 degree grid (181 x 360)

FIELDS = ["Z500", "T850", "T2m", "U10"]
UNITS = {"Z500": "m2/s2", "T850": "K", "T2m": "K", "U10": "m/s"}
I500, I850 = LEVELS.index(500), LEVELS.index(850)


def lats(n: int = NLAT) -> np.ndarray:
    return np.linspace(90.0, -90.0, n)


def lons(n: int = NLON) -> np.ndarray:
    return np.arange(n) * (360.0 / n)


def orient(values: np.ndarray, lat_first: float, lon_first: float) -> np.ndarray:
    """Put a (lat, lon) grid into Pangu order: latitude 90 -> -90, longitude starting at 0.

    lat_first / lon_first are the GRIB first-grid-point coordinates in degrees.
    """
    a = np.asarray(values)
    if lat_first < 0:  # south to north -> flip
        a = a[..., ::-1, :]
    n = a.shape[-1]
    shift = int(round((lon_first % 360.0) / (360.0 / n)))
    if shift:
        a = np.roll(a, shift, axis=-1)
    return a


def weights(nlat: int) -> np.ndarray:
    """cos(latitude) weights normalised to mean 1, shape (nlat, 1)."""
    w = np.cos(np.deg2rad(lats(nlat)))[:, None]
    return w / w.mean()


def coarse(a: np.ndarray) -> np.ndarray:
    """0.25 degree -> 1 degree by taking every 4th point (exact grid points, no smoothing)."""
    return np.ascontiguousarray(a[..., ::COARSE, ::COARSE])


def rmse(a: np.ndarray, b: np.ndarray) -> float:
    w = weights(a.shape[-2])
    d = a.astype(np.float64) - b.astype(np.float64)
    return float(np.sqrt(np.mean(w * d * d)))


def spread(var: np.ndarray) -> float:
    """Ensemble spread from a per-point variance field: sqrt of the weighted mean variance."""
    w = weights(var.shape[-2])
    return float(np.sqrt(np.mean(w * var.astype(np.float64))))


def four(upper: np.ndarray, surface: np.ndarray) -> dict:
    """The four scored fields from a Pangu state."""
    return {"Z500": upper[0, I500], "T850": upper[2, I850], "T2m": surface[3], "U10": surface[1]}


def perturbed_start(upper_h, surf_h, upper_m, surf_m, upper_mean, surf_mean, alpha: float = 1.0):
    """Member start = HRES start + alpha * (ENS member - mean of the 50 ENS members).

    ECMWF open data has no ENS control run, so the 50-member mean stands in for it. alpha widens (>1) or
    narrows the perturbations; the record uses 1. Specific humidity is floored at 0.
    """
    u = upper_h + alpha * (upper_m - upper_mean)
    s = surf_h + alpha * (surf_m - surf_mean)
    u[1] = np.maximum(u[1], 0.0)
    return u.astype(np.float32), s.astype(np.float32)


class Accum:
    """Running mean and variance (Welford) of member fields, one array per key."""

    def __init__(self):
        self.n = 0
        self.mean: dict = {}
        self.m2: dict = {}

    def add(self, fields: dict) -> None:
        self.n += 1
        for k, v in fields.items():
            v = v.astype(np.float64)
            if k not in self.mean:
                self.mean[k] = np.zeros_like(v)
                self.m2[k] = np.zeros_like(v)
            d = v - self.mean[k]
            self.mean[k] += d / self.n
            self.m2[k] += d * (v - self.mean[k])

    def var(self, k: str) -> np.ndarray:
        return self.m2[k] / max(self.n - 1, 1)


def ets(f: np.ndarray, o: np.ndarray, thr: float) -> float:
    """Area-weighted Equitable Threat Score of forecast f vs observed o at threshold thr."""
    w = weights(f.shape[-2]) * np.ones((1, f.shape[-1]))
    F = f >= thr
    O = o >= thr
    H = (w * (F & O)).sum()
    FA = (w * (F & ~O)).sum()
    M = (w * (~F & O)).sum()
    R = (H + FA) * (H + M) / w.sum()
    den = H + FA + M - R
    return float((H - R) / den) if den > 0 else 0.0


def brier(p: np.ndarray, o: np.ndarray) -> float:
    w = weights(p.shape[-2])
    return float(np.mean(w * (p.astype(np.float64) - o) ** 2))


def wind_speed(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    return np.sqrt(u.astype(np.float64) ** 2 + v.astype(np.float64) ** 2)


def nearest_index(lat: np.ndarray, lon: np.ndarray, nlat: int = NLAT, nlon: int = NLON):
    """Nearest grid point indices for town coordinates on the Pangu grid."""
    dlat = 180.0 / (nlat - 1)
    dlon = 360.0 / nlon
    i = np.clip(np.rint((90.0 - np.asarray(lat)) / dlat).astype(int), 0, nlat - 1)
    j = np.rint((np.asarray(lon) % 360.0) / dlon).astype(int) % nlon
    return i, j


def percentiles(members: np.ndarray, qs=(10, 50, 90)) -> np.ndarray:
    """members: (n_members, ...) -> (len(qs), ...)."""
    return np.percentile(members, qs, axis=0)


def chance(members: np.ndarray, thr: float, above: bool = True) -> np.ndarray:
    m = members >= thr if above else members < thr
    return m.mean(axis=0)


def crps_ensemble(members: np.ndarray, obs: np.ndarray) -> float:
    """Latitude-weighted mean of the fair ensemble CRPS: mean|x_i - y| - sum|x_i - x_j| / (2 n (n - 1)).
    members: (n, lat, lon); obs: (lat, lon)."""
    x = members.astype(np.float64)
    n = x.shape[0]
    skill = np.mean(np.abs(x - obs[None]), axis=0)
    xs = np.sort(x, axis=0)
    # sum over pairs |x_i - x_j| = 2 * sum_k (2k - n - 1) x_(k)  for sorted x (k = 1..n)
    k = np.arange(1, n + 1, dtype=np.float64).reshape(-1, 1, 1)
    pair = 2.0 * np.sum((2 * k - n - 1) * xs, axis=0)
    crps = skill - pair / (2.0 * n * (n - 1))
    w = weights(obs.shape[-2])
    return float(np.mean(w * crps))
