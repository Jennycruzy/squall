"""Thin wrapper over the vastai CLI (pip package `vastai`). Every call raises on error."""
from __future__ import annotations

import json
import os
import subprocess

ALLOWED_GPUS = {"RTX 3090", "RTX 3090 Ti", "RTX 4090", "RTX A5000", "Tesla V100", "RTX A6000", "A40", "L40S", "RTX 6000Ada"}
# Hosts in East Asia timed out on the 1.2 GB model download in our tests; we keep to Europe and North America.
COUNTRIES = {"US", "CA", "DE", "FR", "NL", "BE", "GB", "SE", "NO", "FI", "PL", "CZ", "ES", "PT", "IT", "RO", "BG", "LT",
             "LV", "EE", "HU", "AT", "CH", "IE", "DK", "UA", "SK", "SI", "HR", "RS", "GR", "IS", "LU", "MD"}
IMAGE = "pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime"
MAX_DOWN_PER_GB = 0.01   # skip hosts that charge more than $10/TB to download
DOWNLOAD_GB = 4.5        # per host: model 1.2 GB + one date's ECMWF data ~1.5-3 GB + packages


def _cli(*args: str) -> str:
    key = os.environ["VAST_API_KEY"]
    exe = os.environ.get("VASTAI", "vastai")
    r = subprocess.run([exe, "--api-key", key, *args], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"vastai {args[0]} {args[1] if len(args) > 1 else ''} failed: {r.stderr.strip() or r.stdout.strip()}"[:400])
    return r.stdout


def country(geo: str | None) -> str:
    return (geo or "").split(",")[-1].strip().upper()


def offers(min_gpu_gb: int = 24, max_dph: float = 0.45, min_ram_gb: int = 32, disk_gb: int = 60, gpus=ALLOWED_GPUS) -> list:
    q = (f"num_gpus=1 reliability>0.98 inet_down>500 disk_space>={disk_gb} cpu_ram>={min_ram_gb} rentable=true "
         f"dph_total<{max_dph} cuda_max_good>=12.4 gpu_ram>={min_gpu_gb} verified=true")
    raw = json.loads(_cli("search", "offers", q, "-o", "dph_total", "--raw"))
    out = []
    for o in raw:
        c = country(o.get("geolocation"))
        if o.get("gpu_name") in gpus and c in COUNTRIES:
            down = float(o.get("inet_down_cost") or 0)  # $ per GB downloaded
            if down > MAX_DOWN_PER_GB:
                continue
            store_h = float(o.get("storage_cost") or 0) * disk_gb / 730.0  # $ per GB-month -> $ per hour for our disk
            out.append({"offer": o["id"], "machine": o.get("machine_id"), "gpu": o["gpu_name"], "geo": o.get("geolocation"), "country": c,
                        "dph": round(float(o["dph_total"]), 4), "store_h": round(store_h, 4),
                        "down_fixed": round(down * DOWNLOAD_GB, 4), "net": int(o.get("inet_down") or 0),
                        "ram_gb": int((o.get("cpu_ram") or 0) / 1000)})
    # cheapest by all-in cost for a ~30 min job: GPU + disk per hour, plus the one-off data download
    out.sort(key=lambda x: x["dph"] + x["store_h"] + 2 * x["down_fixed"])
    return out


def pick_spread(offs: list, n: int, per_country: int = 2) -> list:
    """Cheapest offers, at most per_country in each country, then fill if short."""
    picked, count = [], {}
    for o in offs:
        if count.get(o["country"], 0) < per_country:
            picked.append(o)
            count[o["country"]] = count.get(o["country"], 0) + 1
        if len(picked) == n:
            return picked
    for o in offs:
        if o not in picked and len(picked) < n:
            picked.append(o)
    return picked


def create(offer_id: int, label: str, disk_gb: int = 60) -> int:
    r = json.loads(_cli("create", "instance", str(offer_id), "--image", IMAGE, "--disk", str(disk_gb), "--ssh", "--direct",
                        "--label", label, "--raw"))
    iid = r.get("new_contract")
    if not iid:
        raise RuntimeError(f"create failed: {r}")
    return int(iid)


def instances() -> list:
    return json.loads(_cli("show", "instances", "--raw"))


def instance(iid: int) -> dict:
    return json.loads(_cli("show", "instance", str(iid), "--raw"))


def destroy(iid: int) -> None:
    _cli("destroy", "instance", str(iid), "-y")


def credit() -> float:
    return float(json.loads(_cli("show", "user", "--raw")).get("credit"))
