"""Runs on one rented Vast GPU. Reads jobs from /workspace/queue.txt, writes results to /workspace/out.

Jobs (one per line):
  mem <YYYY-MM-DD> <m>   Pangu-Weather 10-day forecast. m=0: ECMWF HRES start. m=1..50: HRES start
                         + (ECMWF ENS member m - mean of the 50 ENS members), all at 00Z step 0.
  ref <YYYY-MM-DD>       ECMWF numbers for that start: analyses (truth) days 0-10, HRES forecast days 1-10,
                         ENS 50-member mean and variance days 1-10.
  STOP                   finish and exit.
Status lines go to /workspace/done.log:  ^SETUP_OK$, ^DONE <job>$, ^FAIL <job> | <reason>$.
Heartbeat: /workspace/hb (unix time, every 10 s). GPU use: /workspace/gpu.csv (nvidia-smi every 10 s).
"""
import os
import subprocess
import sys
import threading
import time
import traceback

W = "/workspace"
HERE = os.path.dirname(os.path.abspath(__file__))
PIP = ("onnxruntime-gpu==1.20.2 eccodes ecmwf-opendata 'numpy<2.1' nvidia-cublas-cu12 "
       "nvidia-cuda-runtime-cu12 'nvidia-cudnn-cu12==9.*' nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cuda-nvrtc-cu12")
MODEL_URLS = ["https://huggingface.co/NickGeneva/earth_ai/resolve/main/pangu/pangu_weather_24.onnx",
              os.environ.get("SQUALL_MODEL_MIRROR", "https://squall.38-49-216-59.sslip.io/files/pangu_24.onnx"),
              "https://get.ecmwf.int/repository/test-data/ai-models/pangu-weather/pangu_weather_24.onnx"]
MODEL_SHA256 = "613a5c140a1399abcaffb4dbce32af373a1f5f56c515704f5be61925bb9fdcfd"
MODEL = "/root/pangu_24.onnx"
SOURCE = os.environ.get("SQUALL_DATA_SOURCE", "google")


def log(line: str) -> None:
    with open(f"{W}/done.log", "a") as f:
        f.write(line.rstrip("\n") + "\n")
    print(line, flush=True)


def sh(c: str) -> None:
    print("+", c, flush=True)
    subprocess.run(c, shell=True, check=True)


def bootstrap() -> None:
    """Install pinned packages once, then re-exec with the pip CUDA libraries on LD_LIBRARY_PATH."""
    if os.environ.get("LDFIX") == "1":
        return
    sh(f"pip install -q {PIP} > {W}/pip.log 2>&1")
    import glob
    import site
    sp = site.getsitepackages()[0]
    libs = sorted(set(glob.glob(os.path.join(sp, "nvidia", "*", "lib")))) + [os.path.join(sp, "torch", "lib"), "/opt/conda/lib"]
    env = dict(os.environ, LDFIX="1", LD_LIBRARY_PATH=":".join(libs + [os.environ.get("LD_LIBRARY_PATH", "")]))
    os.execve(sys.executable, [sys.executable, "-u"] + sys.argv, env)


def heartbeat() -> None:
    while True:
        with open(f"{W}/hb.tmp", "w") as f:
            f.write(str(int(time.time())))
        os.replace(f"{W}/hb.tmp", f"{W}/hb")
        time.sleep(10)


# ---------------------------------------------------------------- GRIB + data

def read_grib(path: str, want=None) -> dict:
    """{(shortName, level, number, endStep): (lat,lon) float32 in Pangu orientation}.

    want(sn, lev, num, step) -> bool filters before decoding the values.
    """
    import eccodes
    import numpy as np
    from squall.core import orient
    out = {}
    with open(path, "rb") as f:
        while True:
            h = eccodes.codes_grib_new_from_file(f)
            if h is None:
                break
            try:
                sn = eccodes.codes_get(h, "shortName")
                lev = int(eccodes.codes_get(h, "level"))
                num = int(eccodes.codes_get(h, "number")) if eccodes.codes_is_defined(h, "number") else 0
                step = int(eccodes.codes_get(h, "endStep"))
                if want is not None and not want(sn, lev, num, step):
                    continue
                nj, ni = eccodes.codes_get(h, "Nj"), eccodes.codes_get(h, "Ni")
                la = eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees")
                lo = eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")
                v = eccodes.codes_get_values(h).reshape(nj, ni).astype(np.float32)
                out[(sn, lev, num, step)] = orient(v, la, lo)
            finally:
                eccodes.codes_release(h)
    return out


def split_members(path: str, outdir: str) -> list:
    """Write each ENS member's GRIB messages to its own file without decoding. Returns member numbers."""
    import eccodes
    os.makedirs(outdir, exist_ok=True)
    files = {}
    with open(path, "rb") as f:
        while True:
            h = eccodes.codes_grib_new_from_file(f)
            if h is None:
                break
            try:
                num = int(eccodes.codes_get(h, "number"))
                if num not in files:
                    files[num] = open(f"{outdir}/m{num:02d}.grib2", "wb")
                files[num].write(eccodes.codes_get_message(h))
            finally:
                eccodes.codes_release(h)
    for fh in files.values():
        fh.close()
    return sorted(files)


def fetch(target: str, **req) -> None:
    """ECMWF open data download with one retry on the other mirror. Raises on failure."""
    from ecmwf.opendata import Client
    if os.path.exists(target) and os.path.getsize(target) > 0:
        return
    last = None
    for src in [SOURCE, "aws" if SOURCE == "google" else "google"]:
        for attempt in range(2):
            try:
                t = time.time()
                Client(source=src).retrieve(target=target + ".part", **req)
                os.replace(target + ".part", target)
                print(f"got {os.path.basename(target)} {os.path.getsize(target)//1_000_000} MB {time.time()-t:.0f}s ({src})", flush=True)
                return
            except Exception as e:  # noqa: BLE001 - logged and retried, then raised
                last = e
                print(f"fetch {target} from {src} failed: {e!r}"[:400], flush=True)
                time.sleep(5)
    raise RuntimeError(f"download failed {os.path.basename(target)}: {last!r}"[:300])


def fetch_parallel(target: str, parts: list, **common) -> None:
    """Several ECMWF requests at once (one connection each), joined into one GRIB file (GRIB files concatenate)."""
    from concurrent.futures import ThreadPoolExecutor
    if os.path.exists(target) and os.path.getsize(target) > 0:
        return
    names = [f"{target}.p{i}" for i in range(len(parts))]
    with ThreadPoolExecutor(max_workers=min(8, len(parts))) as ex:
        list(ex.map(lambda a: fetch(a[0], **common, **a[1]), zip(names, parts)))
    with open(target + ".part", "wb") as out:
        for n in names:
            with open(n, "rb") as f:
                while chunk := f.read(1 << 22):
                    out.write(chunk)
            os.remove(n)
    os.replace(target + ".part", target)


def stack_state(g: dict, num: int):
    import numpy as np
    from squall.core import LEVELS, UPPER, SURFACE, G
    up = np.stack([np.stack([g[(p, L, num, 0)] for L in LEVELS]) for p in UPPER])
    up[0] *= G
    sf = np.stack([g[(p, 0, num, 0)] for p in SURFACE])
    return up.astype(np.float32), sf.astype(np.float32)


FILES = os.environ.get("SQUALL_FILES", "https://squall.38-49-216-59.sslip.io/files")
PREP_WAIT_S = int(os.environ.get("SQUALL_PREP_WAIT_S", "600"))


class DateData:
    """Start data for one date. HRES start at once; the ensemble mean from the coordinator's shared file
    (prep), each member's own fields downloaded on demand and in the background. If the shared mean is not
    published in time, falls back to downloading all 50 members and computing the mean here."""

    def __init__(self, date: str):
        import threading
        from squall.core import LEVELS, UPPER, SURFACE
        self.date = date
        self.d = f"/root/data/{date}"
        os.makedirs(self.d + "/members/pl", exist_ok=True)
        os.makedirs(self.d + "/members/sf", exist_ok=True)
        self.mdir = self.d + "/members"
        base = dict(date=date, time=0, step=0)
        fetch(f"{self.d}/h_pl.grib2", stream="oper", type="fc", levtype="pl", levelist=LEVELS, param=UPPER, **base)
        fetch(f"{self.d}/h_sf.grib2", stream="oper", type="fc", levtype="sfc", param=SURFACE, **base)
        self.hres = stack_state({**read_grib(f"{self.d}/h_pl.grib2"),
                                 **{(k[0], 0, 0, k[3]): v for k, v in read_grib(f"{self.d}/h_sf.grib2").items()}}, 0)
        self.mean = None
        self.lock = threading.Lock()
        self.inflight: dict = {}
        self.pool = None

    def ensure_mean(self) -> None:
        import numpy as np
        if self.mean is not None:
            return
        t = time.time()
        url = f"{FILES}/prep/{self.date}/meandiff.npz"
        while time.time() - t < PREP_WAIT_S:
            r = subprocess.run(["curl", "-sf", "--max-time", "30", f"{url}.sha256"], capture_output=True, text=True)
            if r.returncode == 0 and len(r.stdout.strip()) == 64:
                want = r.stdout.strip()
                tgt = f"{self.d}/meandiff.npz"
                r2 = subprocess.run(["curl", "-sf", "--speed-limit", "500000", "--speed-time", "30", "--max-time", "600",
                                     "-o", tgt, url])
                import hashlib
                if r2.returncode == 0 and hashlib.sha256(open(tgt, "rb").read()).hexdigest() == want:
                    z = np.load(tgt)
                    self.mean = (self.hres[0] + z["u"], self.hres[1] + z["s"])
                    print(f"shared ensemble mean loaded in {time.time() - t:.0f}s", flush=True)
                    return
                print("shared mean download failed or checksum mismatch; retrying", flush=True)
            time.sleep(15)
        print("shared mean not available; computing it here from all 50 members", flush=True)
        self._mean_here()

    def _mean_here(self) -> None:
        import numpy as np
        from squall.core import LEVELS, UPPER, SURFACE
        base = dict(date=self.date, time=0, step=0)
        ens = dict(stream="enfo", type="pf", **base)
        halves = [list(range(1, 26)), list(range(26, 51))]
        fetch_parallel(f"{self.d}/e_pl.grib2", [dict(param=[p], number=h) for p in UPPER for h in halves],
                       levtype="pl", levelist=LEVELS, **ens)
        fetch_parallel(f"{self.d}/e_sf.grib2", [dict(number=h) for h in halves], levtype="sfc", param=SURFACE, **ens)
        n1 = split_members(f"{self.d}/e_pl.grib2", self.mdir + "/pl")
        n2 = split_members(f"{self.d}/e_sf.grib2", self.mdir + "/sf")
        if n1 != list(range(1, 51)) or n2 != list(range(1, 51)):
            raise RuntimeError(f"ENS members incomplete: pl {len(n1)}, sfc {len(n2)}")
        su = ss = None
        for m in range(1, 51):
            u, s_ = self.member_raw(m)
            su = u.astype(np.float64) if su is None else su + u
            ss = s_.astype(np.float64) if ss is None else ss + s_
        self.mean = ((su / 50).astype(np.float32), (ss / 50).astype(np.float32))

    def _fetch_member(self, m: int) -> None:
        from squall.core import LEVELS, UPPER, SURFACE
        ens = dict(date=self.date, time=0, step=0, stream="enfo", type="pf", number=[m])
        pl, sf = f"{self.mdir}/pl/m{m:02d}.grib2", f"{self.mdir}/sf/m{m:02d}.grib2"
        fetch_parallel(pl, [dict(param=[p]) for p in UPPER], levtype="pl", levelist=LEVELS, **ens)
        fetch(sf, levtype="sfc", param=SURFACE, **ens)

    def prefetch(self, members) -> None:
        from concurrent.futures import ThreadPoolExecutor
        if self.pool is None:
            self.pool = ThreadPoolExecutor(max_workers=2)
        with self.lock:
            for m in members:
                if m >= 1 and m not in self.inflight and not os.path.exists(f"{self.mdir}/sf/m{m:02d}.grib2"):
                    self.inflight[m] = self.pool.submit(self._fetch_member, m)

    def ensure_member(self, m: int) -> None:
        if os.path.exists(f"{self.mdir}/sf/m{m:02d}.grib2") and os.path.exists(f"{self.mdir}/pl/m{m:02d}.grib2"):
            return
        self.prefetch([m])
        self.inflight[m].result()  # raises if the download failed

    def member_raw(self, m: int):
        g = read_grib(f"{self.mdir}/pl/m{m:02d}.grib2")
        g.update({(k[0], 0, k[2], k[3]): v for k, v in read_grib(f"{self.mdir}/sf/m{m:02d}.grib2").items()})
        return stack_state(g, m)

    def start(self, m: int, alpha: float = 1.0):
        from squall.core import perturbed_start
        if m == 0:
            return self.hres[0].copy(), self.hres[1].copy()
        self.ensure_mean()
        self.ensure_member(m)
        u, s = self.member_raw(m)
        return perturbed_start(self.hres[0], self.hres[1], u, s, self.mean[0], self.mean[1], alpha)


def upcoming(date: str, n: int = 4) -> list:
    """The next members of this date waiting in this host's queue, for background download."""
    done = status()
    out = []
    if os.path.exists(f"{W}/queue.txt"):
        for ln in open(f"{W}/queue.txt"):
            p = ln.split()
            if len(p) >= 3 and p[0] == "mem" and p[1] == date and ln.strip() not in done:
                out.append(int(p[2]))
    return out[:n]


def get_model() -> None:
    """Pangu 24 h weights (1.2 GB): time 6 s from each source, download from the faster, check sha256."""
    import hashlib
    if os.path.exists(MODEL):
        return
    speed = []
    for u in MODEL_URLS:
        r = subprocess.run(["curl", "-sL", "--max-time", "6", "-o", "/dev/null", "-w", "%{speed_download}", u],
                           capture_output=True, text=True)
        try:
            speed.append((float(r.stdout or 0), u))
        except ValueError:
            speed.append((0.0, u))
    print("model source speeds", speed, flush=True)
    for _, u in sorted(speed, reverse=True) * 2:
        # a stalled connection (under 1 MB/s for 30 s) is dropped and the next source tried; -C - resumes
        if os.path.exists(MODEL + ".part"):
            os.remove(MODEL + ".part")  # start clean on each source (not every server supports resuming)
        r = subprocess.run(["curl", "-sfL", "--speed-limit", "1000000", "--speed-time", "30", "--max-time", "1500",
                            "-o", MODEL + ".part", u])
        if r.returncode != 0:
            print("model download from", u, "stopped, code", r.returncode, flush=True)
            continue
        h = hashlib.sha256()
        with open(MODEL + ".part", "rb") as f:
            for chunk in iter(lambda: f.read(1 << 22), b""):
                h.update(chunk)
        if h.hexdigest() == MODEL_SHA256:
            os.replace(MODEL + ".part", MODEL)
            return
        print("model sha256 mismatch from", u, flush=True)
        os.remove(MODEL + ".part")
    raise RuntimeError("model download failed from every source")


# ---------------------------------------------------------------- jobs

_sess = None


def session():
    global _sess
    if _sess is None:
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.enable_cpu_mem_arena = False
        so.enable_mem_pattern = False
        so.enable_mem_reuse = False
        so.intra_op_num_threads = 1
        _sess = ort.InferenceSession(MODEL, sess_options=so, providers=[
            ("CUDAExecutionProvider", {"arena_extend_strategy": "kSameAsRequested", "cudnn_conv_algo_search": "DEFAULT"}),
            "CPUExecutionProvider"])
        if _sess.get_providers()[0] != "CUDAExecutionProvider":
            raise RuntimeError("Failed to create CUDAExecutionProvider")
    return _sess


def towns_index():
    import numpy as np
    p = f"{HERE}/towns_ij.npy"
    return np.load(p) if os.path.exists(p) else None


_dates = {}


def job_mem(date: str, m: int, alpha: float = 1.0) -> None:
    import json
    import numpy as np
    from squall.core import coarse, four
    if date not in _dates:
        _dates.clear()  # keep one date in memory
        _dates[date] = DateData(date)
    dd = _dates[date]
    dd.prefetch([k for k in upcoming(date) if k != m and k >= 1])
    u, s = dd.start(m, alpha)
    sess = session()
    tij = towns_index()
    out, towns = {}, []
    t = time.time()
    for d in range(1, 11):
        u, s = sess.run(None, {"input": u, "input_surface": s})
        for k, v in four(u, s).items():
            out[f"{k}_d{d:02d}"] = coarse(v).astype(np.float32)
        out[f"V10_d{d:02d}"] = coarse(s[2]).astype(np.float32)
        if tij is not None:
            i, j = tij
            towns.append(np.stack([s[3][i, j] - 273.15, np.hypot(s[1][i, j], s[2][i, j])]).astype(np.float16))
    run_s = time.time() - t
    if not np.all(np.isfinite(u)) or not np.all(np.isfinite(s)):
        raise RuntimeError("non-finite values in forecast")
    tag = f"m_{date}_{m:02d}"
    np.savez_compressed(f"{W}/out/{tag}.npz.part", **out)
    os.replace(f"{W}/out/{tag}.npz.part.npz", f"{W}/out/{tag}.npz")
    if towns:
        np.save(f"{W}/out/t_{date}_{m:02d}.npy", np.stack(towns))  # (day, [t2m C, wind m/s], town)
    json.dump({"date": date, "member": m, "alpha": alpha, "run_s": round(run_s, 2), "t_end": time.time(),
               "gpu": subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True, capture_output=True,
                                     text=True).stdout.strip()}, open(f"{W}/out/{tag}.json", "w"))


def job_ref(date: str) -> None:
    import datetime as dt
    import numpy as np
    from squall.core import coarse, G, Accum
    d = f"/root/data/{date}/ref"
    os.makedirs(d, exist_ok=True)
    steps = [24 * k for k in range(1, 11)]
    pl = dict(levtype="pl", levelist=[500, 850], param=["gh", "t"])
    sf = dict(levtype="sfc", param=["2t", "10u", "10v"])
    out = {}

    def pick(g, num, step):
        return {"Z500": g[("gh", 500, num, step)] * G, "T850": g[("t", 850, num, step)],
                "T2m": g[("2t", 0, num, step)], "U10": g[("10u", 0, num, step)], "V10": g[("10v", 0, num, step)]}

    def flat(g):
        return {(k[0], 0 if k[0] in ("2t", "10u", "10v") else k[1], k[2], k[3]): v for k, v in g.items()}
    d0 = dt.date.fromisoformat(date)
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    # an analysis is on the mirror about 8 h after its time; later days are scored by a later run
    days = [k for k in range(0, 11) if dt.datetime.combine(d0 + dt.timedelta(days=k), dt.time()) + dt.timedelta(hours=9) < now]
    out["days_available"] = np.array(days)
    for k in days:
        day = (d0 + dt.timedelta(days=k)).isoformat()
        fetch(f"{d}/a{k:02d}_pl.grib2", date=day, time=0, step=0, stream="oper", type="fc", **pl)
        fetch(f"{d}/a{k:02d}_sf.grib2", date=day, time=0, step=0, stream="oper", type="fc", **sf)
        g = flat({**read_grib(f"{d}/a{k:02d}_pl.grib2"), **read_grib(f"{d}/a{k:02d}_sf.grib2")})
        for f, v in pick(g, 0, 0).items():
            out[f"truth_{f}_d{k:02d}"] = coarse(v)
    fetch(f"{d}/h_pl.grib2", date=date, time=0, step=steps, stream="oper", type="fc", **pl)
    fetch(f"{d}/h_sf.grib2", date=date, time=0, step=steps, stream="oper", type="fc", **sf)
    g = flat({**read_grib(f"{d}/h_pl.grib2"), **read_grib(f"{d}/h_sf.grib2")})
    for k, st in enumerate(steps, 1):
        for f, v in pick(g, 0, st).items():
            out[f"hres_{f}_d{k:02d}"] = coarse(v)
    from concurrent.futures import ThreadPoolExecutor
    ensreq = dict(date=date, time=0, stream="enfo", type="pf", number=list(range(1, 51)))
    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(lambda a: fetch(a[0], step=a[1], **ensreq, **a[2]),
                    [(f"{d}/e{k:02d}_{n}.grib2", st, q) for k, st in enumerate(steps, 1) for n, q in (("pl", pl), ("sf", sf))]))
    for k, st in enumerate(steps, 1):
        g = flat({**read_grib(f"{d}/e{k:02d}_pl.grib2"), **read_grib(f"{d}/e{k:02d}_sf.grib2")})
        nums = sorted({key[2] for key in g})
        if nums != list(range(1, 51)):
            raise RuntimeError(f"ENS day {k}: {len(nums)} members")
        acc = Accum()
        for n in nums:
            acc.add({f: coarse(v) for f, v in pick(g, n, st).items()})
        for f in acc.mean:
            out[f"ens_{f}_d{k:02d}"] = acc.mean[f].astype(np.float32)
            out[f"ensvar_{f}_d{k:02d}"] = acc.var(f).astype(np.float32)
        for p in ("pl", "sf"):
            os.remove(f"{d}/e{k:02d}_{p}.grib2")
    np.savez_compressed(f"{W}/out/r_{date}.npz.part", **{k: v.astype(np.float32) for k, v in out.items()})
    os.replace(f"{W}/out/r_{date}.npz.part.npz", f"{W}/out/r_{date}.npz")


# ---------------------------------------------------------------- loop

def run_one(job: str) -> None:
    p = job.split()
    if p[0] == "mem":
        alpha = next((float(t[1:]) for t in p[3:] if t.startswith("x")), 1.0)  # "mem D m x1.5" widens perturbations
        job_mem(p[1], int(p[2]), alpha)
    elif p[0] == "ref":
        job_ref(p[1])
    else:
        raise ValueError(f"unknown job {job}")


def status():
    done = set()
    if os.path.exists(f"{W}/done.log"):
        for line in open(f"{W}/done.log"):
            if line.startswith("DONE ") or line.startswith("FAIL "):
                done.add(line[5:].split(" | ")[0].strip())
    return done


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--one":  # a ref job in its own process
        job = sys.argv[2]
        try:
            run_one(job)
            log(f"DONE {job}")
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            log(f"FAIL {job} | {e!r}"[:500])
        return
    os.makedirs(f"{W}/out", exist_ok=True)
    threading.Thread(target=heartbeat, daemon=True).start()
    bootstrap()
    subprocess.Popen(f"nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used --format=csv,noheader -l 10 >> {W}/gpu.csv",
                     shell=True)
    get_model()
    session()
    log("SETUP_OK")
    ref_proc = None
    ref_job = None
    while True:
        done = status()
        jobs = [ln.strip() for ln in open(f"{W}/queue.txt") if ln.strip()] if os.path.exists(f"{W}/queue.txt") else []
        todo = [j for j in jobs if j not in done and j != "STOP" and j != ref_job]
        if ref_proc is not None and ref_proc.poll() is not None:
            ref_proc, ref_job = None, None
        refs = [j for j in todo if j.startswith("ref ")]
        if refs and ref_proc is None:
            ref_job = refs[0]
            ref_proc = subprocess.Popen([sys.executable, "-u", __file__, "--one", ref_job],
                                        stdout=open(f"{W}/ref.log", "a"), stderr=subprocess.STDOUT)
        mems = [j for j in todo if j.startswith("mem ")]
        if mems:
            job = mems[0]
            try:
                run_one(job)
                log(f"DONE {job}")
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                log(f"FAIL {job} | {e!r}"[:500])
            continue
        if "STOP" in jobs and ref_proc is None and not [j for j in todo if j.startswith("ref ")]:
            log("HOST_DONE")
            return
        time.sleep(3)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
    main()
