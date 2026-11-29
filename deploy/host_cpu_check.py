"""Runs the GPU host's job path on a CPU with real ECMWF data and a stand-in model (returns its input), before any
paid run: downloads, shared ensemble mean, background member downloads, member starts, output files.
Usage: python deploy/host_cpu_check.py <date> <members comma list>"""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squall.host import runner  # noqa: E402

date, members = sys.argv[1], [int(x) for x in sys.argv[2].split(",")]
alpha = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
W = tempfile.mkdtemp(prefix="squall-hostcheck-")
os.makedirs(W + "/out")
runner.W = W
open(W + "/queue.txt", "w").write("".join(f"mem {date} {m}" + (f" x{alpha:g}" if alpha != 1 and m else "") + "\n" for m in members))


class FakeSession:
    def run(self, _, feeds):
        return [feeds["input"], feeds["input_surface"]]


runner._sess = FakeSession()
assert callable(runner.get_model) and callable(runner.session)
t0 = time.time()
for m in members:
    t = time.time()
    runner.run_one(f"mem {date} {m}" + (f" x{alpha:g}" if alpha != 1 and m else ""))
    runner.log(f"DONE mem {date} {m}")
    meta = json.load(open(f"{W}/out/m_{date}_{m:02d}.json"))
    print(f"member {m}: ok in {time.time() - t:.0f}s, files {sorted(os.listdir(W + '/out'))[-3:]}", flush=True)
dd = runner._dates[date]
import numpy as np  # noqa: E402
u0, _ = dd.start(0)
u1, _ = dd.start(members[-1])
z = runner.LEVELS if hasattr(runner, "LEVELS") else None
d = float(np.sqrt(np.mean((u1[0, 5] - u0[0, 5]) ** 2)))
print(f"member {members[-1]} minus HRES start, Z500 RMS: {d:.1f} m2/s2 (a real perturbation is tens to hundreds)")
assert 1.0 < d < 2000.0, "perturbation size is off"
if alpha != 1:
    ua, _ = dd.start(members[-1], alpha)
    ratio = float(np.sqrt(np.mean((ua[0, 5] - u0[0, 5]) ** 2))) / d
    print(f"alpha {alpha}: perturbation grows by {ratio:.3f}x (expected {alpha})")
    assert abs(ratio - alpha) < 1e-3, "alpha not applied"
    meta = json.load(open(f"{W}/out/m_{date}_{members[-1]:02d}.json"))
    assert meta["alpha"] == alpha, meta
print(f"HOST_CPU_CHECK_OK in {time.time() - t0:.0f}s")
