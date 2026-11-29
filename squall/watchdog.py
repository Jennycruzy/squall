"""Separate safety net, run every 2 minutes by cron: destroys any squall-* instance past its run's deadline,
and any squall-* instance older than an absolute cap, whatever the coordinator is doing."""
from __future__ import annotations

import glob
import json
import os
import time

from squall import vast

ABS_CAP_S = float(os.environ.get("SQUALL_ABS_CAP_MIN", "120")) * 60


def main(runs: str = "runs") -> None:
    deadlines = {}
    for f in glob.glob(os.path.join(runs, "*", "limits.json")):
        d = json.load(open(f))
        deadlines[d["label"]] = d["deadline"]
    now = time.time()
    for i in vast.instances():
        label = i.get("label") or ""
        if not label.startswith("squall-"):
            continue
        age = now - float(i.get("start_date") or now)
        dl = deadlines.get(label)
        if (dl is not None and now > dl) or age > ABS_CAP_S:
            vast.destroy(i["id"])
            print(json.dumps({"t": now, "watchdog_destroy": i["id"], "label": label, "age_min": round(age / 60, 1)}), flush=True)


if __name__ == "__main__":
    main(os.environ.get("SQUALL_RUNS", "runs"))
