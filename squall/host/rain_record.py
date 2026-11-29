import os, sys, time, json, subprocess
def sh(c): print("+", c, flush=True); subprocess.run(c, shell=True, check=True)
if os.environ.get("LDFIX") != "1":
    sh("pip install -q 'earth2studio[fuxi,data] @ git+https://github.com/NVIDIA/earth2studio.git@0.20.0' > /workspace/pip.log 2>&1")
    sh("pip install -q --force-reinstall --no-deps onnxruntime-gpu==1.22.0 >> /workspace/pip.log 2>&1")
    sh("pip install -q nvidia-cublas-cu12 nvidia-cuda-runtime-cu12 'nvidia-cudnn-cu12==9.*' nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cuda-nvrtc-cu12 >> /workspace/pip.log 2>&1")
    import glob, site
    libs = sorted(set(glob.glob(os.path.join(site.getsitepackages()[0], "nvidia", "*", "lib")))) + [os.path.join(site.getsitepackages()[0], "torch", "lib"), "/opt/conda/lib"]
    env = dict(os.environ, LDFIX="1", LD_LIBRARY_PATH=":".join(libs + [os.environ.get("LD_LIBRARY_PATH", "")]))
    os.execve(sys.executable, [sys.executable, "-u"] + sys.argv, env)
import onnxruntime as ort
print("ort", ort.__version__, ort.get_available_providers(), flush=True)
assert os.environ.get("DEV","cuda") != "cuda" or "CUDAExecutionProvider" in ort.get_available_providers(), "no CUDA provider"
import numpy as np, torch
from datetime import datetime, timedelta
from earth2studio.models.px import FuXi
from earth2studio.data import IFS, IFS_FX, fetch_data
DEV = os.environ.get("DEV", "cuda")
OUT = os.environ.get("OUTDIR", "/workspace/out"); os.makedirs(OUT, exist_ok=True)
DATES = os.environ["DATES"].split(",")
res = {"gpu": subprocess.run("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", shell=True, capture_output=True, text=True).stdout.strip()}
print(res, flush=True)
t = time.time(); model = FuXi.load_model(FuXi.load_default_package()).to(DEV); res["load_s"] = time.time() - t
ic = model.input_coords(); VARS = list(ic["variable"])

def D64(t): return np.array([np.datetime64(t, 'ns')])
src = IFS(source="google"); fx = IFS_FX(source="google")
for s_ in (src, fx):
    s_.async_timeout = 3600
noTP = [v for v in VARS if v != "tp06"]
iti = VARS.index("tp06")
now = datetime.utcnow()
def hres_tp(start, a, b):
    lt = np.array([np.timedelta64(a, "h"), np.timedelta64(b, "h")]) if a > 0 else np.array([np.timedelta64(b, "h")])
    d, _ = fetch_data(fx, time=D64(start), variable=["tp"], lead_time=lt, device="cpu")
    d = d.numpy()[0]
    return (d[-1, 0] - d[0, 0]) if a > 0 else d[0, 0]
for ds in DATES:
    try:
        T0 = datetime.fromisoformat(ds)
        x, coords = fetch_data(src, time=D64(T0), variable=noTP, lead_time=ic["lead_time"], device="cpu")
        tps = []
        for lt in ic["lead_time"]:
            v = T0 + timedelta(hours=int(lt / np.timedelta64(1, "h")))
            a, _ = fetch_data(fx, time=D64(v - timedelta(hours=6)), variable=["tp06"], lead_time=np.array([np.timedelta64(6, "h")]), device="cpu")
            tps.append(a[:, 0])
        tp = torch.stack(tps, dim=1)
        full = torch.zeros((1, len(ic["lead_time"]), len(VARS)) + tuple(x.shape[-2:]))
        j = 0
        for i, v in enumerate(VARS):
            if v == "tp06": full[:, :, i] = tp[:, :, 0]
            else: full[:, :, i] = x[:, :, j]; j += 1
        coords = coords.copy(); coords["variable"] = np.array(VARS)
        acc = {}
        t = time.time()
        for k, (y, c) in enumerate(model.create_iterator(full.to(DEV), coords)):
            lead_h = int(c["lead_time"][-1] / np.timedelta64(1, "h"))
            if lead_h == 0: continue
            dd = (lead_h - 1) // 24 + 1
            acc[dd] = acc.get(dd, 0) + y.reshape(-1, *y.shape[-3:])[-1, iti].float().cpu().numpy() * 1000
            if lead_h >= 120: break
        run_s = time.time() - t
        lat = np.array(coords["lat"]); lon = np.array(coords["lon"])
        w = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, len(lon)))
        def ets(f, o, thr):
            F = f >= thr; O = o >= thr
            H = (w * (F & O)).sum(); FA = (w * (F & ~O)).sum(); M = (w * (~F & O)).sum(); N = w.sum()
            R = (H + FA) * (H + M) / N
            return float((H - R) / (H + FA + M - R + 1e-12))
        rows = []
        for dd in range(1, 6):
            ws = T0 + timedelta(hours=24 * (dd - 1))
            if ws + timedelta(hours=33) > now:
                continue  # the proxy truth for that window is not published yet
            truth = hres_tp(ws, 0, 24) * 1000
            hres = hres_tp(T0, 24 * (dd - 1), 24 * dd) * 1000 if dd > 1 else hres_tp(T0, 0, 24) * 1000
            for thr in (1.0, 10.0):
                rows.append({"date": ds, "day": dd, "thr_mm": thr, "fuxi": ets(acc[dd], truth, thr),
                             "ecmwf_hres": ets(hres, truth, thr)})
        r = {"date": ds, "run_s": run_s, "gpu": res["gpu"], "rows": rows}
        json.dump(r, open(f"{OUT}/rain_{ds}.json", "w"), indent=1)
        print("RAIN_DATE_OK", ds, round(run_s, 1), "s", flush=True)
    except Exception as e:
        import traceback; traceback.print_exc()
        json.dump({"date": ds, "error": repr(e)[:300]}, open(f"{OUT}/rain_{ds}.json", "w"))
        print("RAIN_DATE_FAIL", ds, repr(e)[:200], flush=True)
print("JOB_END_OK", flush=True)
