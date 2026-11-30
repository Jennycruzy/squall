"""The coordinator: rents Vast GPUs, hands out forecast jobs, survives lost hosts, destroys everything, keeps receipts.

Runs on a small always-on machine. Never holds full-resolution grids: hosts reduce, the coordinator only moves
small files (1-degree fields, town values, logs).
"""
from __future__ import annotations

import io
import json
import os
import signal
import subprocess
import tarfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from squall import vast

PKG = os.path.dirname(os.path.abspath(__file__))
SSH_KEY = os.environ.get("SQUALL_SSH_KEY", os.path.expanduser("~/.ssh/id_ed25519"))
SSH_OPTS = ["-i", SSH_KEY, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=15", "-o", "BatchMode=yes"]

CODE_ERRORS = ("NameError", "ImportError", "ModuleNotFoundError", "SyntaxError", "AttributeError", "TypeError",
               "UnboundLocalError", "IndentationError")
START_TIMEOUT = 8 * 60     # instance must reach "running" with working ssh + GPU
SETUP_TIMEOUT = 18 * 60    # pip + model download + CUDA session
LOST_HB = 90               # seconds without a heartbeat after setup -> lost
SSH_FAILS = 3


class Host:
    def __init__(self, offer: dict, label: str):
        self.offer = offer
        self.label = label
        self.iid = None
        self.state = "renting"
        self.ssh = None  # (host, port)
        self.t_created = None
        self.t_end = None
        self.queue: list[str] = []
        self.done: set[str] = set()
        self.failed: dict[str, str] = {}
        self.pulled: set[str] = set()
        self.fails = 0
        self.hb = 0
        self.hb_seen = None  # our clock when the heartbeat value last changed
        self.handled_fail: set[str] = set()
        self.note = ""

    @property
    def name(self) -> str:
        return f"{self.offer['gpu'].replace(' ', '')}-{self.offer['country']}-{self.iid or 'new'}"

    def cost(self, now: float) -> float:
        if self.t_created is None:
            return 0.0
        # GPU + disk by the hour, plus the expected download charge; the real bill comes from Vast's invoices
        hours = ((self.t_end or now) - self.t_created) / 3600.0
        return (self.offer["dph"] + self.offer.get("store_h", 0)) * hours + self.offer.get("down_fixed", 0)


def ssh(h: Host, cmd: str, timeout: int = 60, data: bytes | None = None) -> subprocess.CompletedProcess:
    host, port = h.ssh
    return subprocess.run(["ssh", *SSH_OPTS, "-p", str(port), f"root@{host}", cmd], input=data, capture_output=True,
                          timeout=timeout)


def canon(job: str) -> str:
    """A job without its retry tag: 'mem D m' or 'ref D'."""
    p = job.split()
    return " ".join(p[:3] if p[0] == "mem" else p[:2])


def files_for(job: str) -> list[str]:
    p = job.split()
    if p[0] == "mem":
        return [f"m_{p[1]}_{int(p[2]):02d}.npz", f"m_{p[1]}_{int(p[2]):02d}.json", f"t_{p[1]}_{int(p[2]):02d}.npy"]
    return [f"r_{p[1]}.npz"]


class Run:
    def __init__(self, run_id: str, jobs: list[list[str]], n_hosts: int, budget: float, max_minutes: float,
                 out_root: str = "runs", per_country: int = 2, max_dph: float = 0.45, min_gpu_gb: int = 24,
                 kill_after: int | None = None, towns_ij: str | None = None, prep_dates=(), prep_dir: str | None = None,
                 gpu_models=None, exclude_machines=(), files_url: str = "https://squall.38-49-216-59.sslip.io/files"):
        """jobs: one list per planned host (keeps a date's members together so each host downloads one date)."""
        self.run_id = run_id
        self.plan = jobs
        self.n_hosts = n_hosts
        self.budget = budget
        self.max_s = max_minutes * 60
        self.per_country = per_country
        self.max_dph = max_dph
        self.min_gpu_gb = min_gpu_gb
        self.kill_after = kill_after
        self.towns_ij = towns_ij
        self.gpu_models = set(gpu_models) if gpu_models else None
        self.exclude_machines = {int(m) for m in exclude_machines}
        self.prep_dates = list(prep_dates)
        self.files_url = files_url.rstrip("/")
        self.prep_dir = prep_dir
        self.dir = os.path.join(out_root, run_id)
        self.raw = os.path.join(self.dir, "raw")
        os.makedirs(self.raw, exist_ok=True)
        os.makedirs(os.path.join(self.dir, "hosts"), exist_ok=True)
        self.hosts: list[Host] = []
        self.all_jobs = [j for js in jobs for j in js]
        self.done: dict[str, str] = {}  # job -> host name
        self.failed: dict[str, list] = {}  # job -> reasons, after its second failure
        self.tries: dict[str, list] = {}
        self.t0 = time.time()
        self.lock = threading.Lock()
        self.killed = False
        self.stop_reason = None
        self.used_offers: set[int] = set()
        self.credit_before = None
        self.recent: list = []
        self.fatal = None

    # ------------------------------------------------------------ log
    def ev(self, kind: str, **kw) -> None:
        row = {"t": round(time.time(), 1), "min": round((time.time() - self.t0) / 60, 2), "ev": kind, **kw}
        with self.lock, open(os.path.join(self.dir, "events.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
        if kind != "job_done":
            self.recent.append({k: row[k] for k in row if k in ("min", "ev", "host", "why", "jobs", "unfinished", "to", "frm")})
        print(json.dumps(row), flush=True)

    def pending(self, h: Host) -> list[str]:
        return [j for j in h.queue if canon(j) not in self.done and j not in h.failed]

    def spent(self) -> float:
        now = time.time()
        return sum(h.cost(now) for h in self.hosts)

    # ------------------------------------------------------------ renting
    def rent(self, queues: list[list[str]]) -> None:
        kw = {"gpus": self.gpu_models} if self.gpu_models else {}
        offs = [o for o in vast.offers(self.min_gpu_gb, self.max_dph, **kw)
                if o["offer"] not in self.used_offers and o.get("machine") not in self.exclude_machines]
        live_c = {}
        for h in self.hosts:
            if h.state not in ("lost", "done", "dead"):
                live_c[h.offer["country"]] = live_c.get(h.offer["country"], 0) + 1
        offs = [o for o in offs if live_c.get(o["country"], 0) < self.per_country] or offs
        picks = vast.pick_spread(offs, len(queues), self.per_country)
        if len(picks) < len(queues):
            self.ev("short_offers", wanted=len(queues), found=len(picks))
        for o, q in zip(picks, queues):
            h = Host(o, f"squall-{self.run_id}")
            h.queue = list(q)
            self.used_offers.add(o["offer"])
            try:
                h.iid = vast.create(o["offer"], h.label)
                h.t_created = time.time()
                h.state = "starting"
                self.hosts.append(h)
                self.ev("rent", host=h.name, iid=h.iid, machine=o.get("machine"), gpu=o["gpu"], geo=o["geo"], country=o["country"], dph=o["dph"],
                        jobs=len(q))
            except Exception as e:  # noqa: BLE001
                self.ev("rent_failed", offer=o["offer"], gpu=o["gpu"], country=o["country"], err=str(e)[:200])
                self.orphan(q)

    def orphan(self, jobs: list[str]) -> None:
        """Jobs whose host failed before it started: give them to another host or a new one."""
        jobs = [j for j in jobs if j not in self.done]
        if not jobs:
            return
        live = [h for h in self.hosts if h.state in ("starting", "setup", "working")]
        idle = [h for h in live if h.state == "working" and not self.pending(h)]
        if idle:  # a ready, idle host is faster than renting: share the jobs out among the idle hosts
            for k, j in enumerate(jobs):
                idle[k % len(idle)].queue.append(j)
            for h in idle:
                self.push_queue(h)
            self.ev("reassign", to=",".join(h.name for h in idle), jobs=len(jobs), first=jobs[0])
            return
        if live and (self.spent() > 0.8 * self.budget or len(jobs) < 6):
            tgt = min(live, key=lambda x: len(self.pending(x)))
            tgt.queue += jobs
            self.push_queue(tgt)
            self.ev("reassign", to=tgt.name, jobs=len(jobs), first=jobs[0])
        elif self.spent() < 0.8 * self.budget and time.time() - self.t0 < 0.6 * self.max_s:
            self.ev("replace", jobs=len(jobs))
            self.rent([jobs])
        elif live:
            tgt = min(live, key=lambda x: len(self.pending(x)))
            tgt.queue += jobs
            self.push_queue(tgt)
            self.ev("reassign", to=tgt.name, jobs=len(jobs), first=jobs[0])
        else:
            for j in jobs:
                self.failed[j] = ["no live host"]

    # ------------------------------------------------------------ host lifecycle
    def push_queue(self, h: Host) -> None:
        if h.state not in ("setup", "working"):
            return  # written when the host comes up
        data = ("\n".join(h.queue) + "\n").encode()
        r = ssh(h, "cat > /workspace/queue.tmp && mv /workspace/queue.tmp /workspace/queue.txt", data=data)
        if r.returncode != 0:
            h.fails += 1

    def bring_up(self, h: Host) -> None:
        info = vast.instance(h.iid)
        if info.get("actual_status") != "running" or not info.get("ssh_host"):
            if time.time() - h.t_created > START_TIMEOUT:
                self.lose(h, f"not running after {START_TIMEOUT // 60} min ({info.get('actual_status')})")
            return
        h.ssh = (info["ssh_host"], info["ssh_port"])
        r = ssh(h, "nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader", timeout=40)
        if r.returncode != 0:
            if time.time() - h.t_created > START_TIMEOUT:
                self.lose(h, "ssh or GPU check failed")
            return
        h.note = r.stdout.decode().strip()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tf:
            for f in ["__init__.py", "core.py", "host/__init__.py", "host/runner.py"]:
                tf.add(os.path.join(PKG, f), arcname=f"squall/{f}")
            if self.towns_ij:
                tf.add(self.towns_ij, arcname="squall/host/towns_ij.npy")
        r = ssh(h, "mkdir -p /root/sq /workspace && tar xf - -C /root/sq", data=buf.getvalue(), timeout=120)
        if r.returncode != 0:
            self.lose(h, f"upload failed {r.stderr.decode()[:120]}")
            return
        h.state = "setup"
        self.push_queue(h)
        # hosts wait for the coordinator's shared ensemble mean only when this run publishes one
        env = f"SQUALL_PREP_WAIT_S={600 if self.prep_dates else 0} SQUALL_FILES={self.files_url}"
        ssh(h, f"cd /workspace && (nohup env {env} python -u /root/sq/squall/host/runner.py > /workspace/runner.log 2>&1 < /dev/null &)")
        self.ev("up", host=h.name, gpu_check=h.note)

    def poll(self, h: Host) -> None:
        try:
            r = ssh(h, "cat /workspace/hb 2>/dev/null; echo; cat /workspace/done.log 2>/dev/null; "
                       "grep -c Traceback /workspace/runner.log 2>/dev/null | sed 's/^/TRACEBACKS /'; true", timeout=45)
            bad = r.returncode == 255  # ssh itself failed (the remote command always exits 0)
        except subprocess.TimeoutExpired:
            bad = True
        if bad:
            h.fails += 1
            if h.fails >= SSH_FAILS:
                self.lose(h, f"ssh failed {h.fails}x")
            return
        h.fails = 0
        lines = r.stdout.decode().splitlines()
        try:
            hb = int(lines[0]) if lines and lines[0].strip() else h.hb
        except ValueError:
            hb = h.hb
        if hb != h.hb or h.hb_seen is None:
            h.hb, h.hb_seen = hb, time.time()
        setup_ok = False
        for ln in lines[1:]:
            if ln.startswith("TRACEBACKS ") and h.state == "setup" and ln.split()[1] != "0":
                tail = ssh(h, "tail -5 /workspace/runner.log", timeout=30).stdout.decode()[-300:]
                if any(e in tail for e in CODE_ERRORS):
                    # a bug in our code fails on every host the same way: stop paying for all of them now
                    self.fatal = f"runner code error during setup on {h.name}: {tail.strip()}"
                else:
                    # this host's network or disk failed: lose it, its jobs move to the others
                    self.lose(h, f"setup failed: {tail.strip()[-160:]}")
                return
            if ln == "SETUP_OK":
                setup_ok = True
            elif ln.startswith("DONE "):
                h.done.add(ln[5:].strip())
            elif ln.startswith("FAIL "):
                job, _, why = ln[5:].partition(" | ")
                h.failed[job.strip()] = why
        if h.state == "setup":
            if setup_ok:
                h.state = "working"
                self.ev("setup_ok", host=h.name, setup_min=round((time.time() - h.t_created) / 60, 1))
            elif time.time() - h.t_created > SETUP_TIMEOUT:
                self.lose(h, f"setup not finished in {SETUP_TIMEOUT // 60} min")
                return
        if h.state == "working" and time.time() - h.hb_seen > LOST_HB:
            # judged on our own clock (when the value last changed), so host clock drift does not matter
            self.lose(h, f"heartbeat stopped for {int(time.time() - h.hb_seen)} s")
            return
        self.pull(h)
        h.polls = getattr(h, "polls", 0) + 1
        if h.polls % 6 == 0:
            self.save_gpu_log(h)  # about once a minute, so a lost host's GPU receipt survives
        for job, why in list(h.failed.items()):
            c = canon(job)
            if c in self.done or job in h.handled_fail:
                continue
            h.handled_fail.add(job)
            tries = self.tries.setdefault(c, [])
            tries.append(f"{h.name}: {why}")
            self.ev("job_failed", host=h.name, job=job, why=why[:200])
            if len(tries) < 2:
                others = [x for x in self.hosts if x is not h and x.state == "working"]
                tgt = min(others, key=lambda x: len(self.pending(x))) if others else h
                tgt.queue.append(c + " retry")  # a new line, so the host runs it again
                self.push_queue(tgt)
                self.ev("retry", job=c, to=tgt.name)
            else:
                self.failed[c] = tries

    def pull(self, h: Host) -> None:
        new = sorted(j for j in h.done if canon(j) not in self.done and j not in h.pulled)
        if not new:
            return
        names = [f for j in new for f in files_for(j)]
        r = ssh(h, "cd /workspace/out && tar cf - --ignore-failed-read " + " ".join(names) + " 2>/dev/null; true", timeout=300)
        try:
            with tarfile.open(fileobj=io.BytesIO(r.stdout), mode="r") as tf:
                tf.extractall(self.raw, filter="data")
        except Exception as e:  # noqa: BLE001
            self.ev("pull_failed", host=h.name, err=str(e)[:200])
            return
        for j in new:
            fs = files_for(j)
            if not os.path.exists(os.path.join(self.raw, fs[0])):
                continue
            h.pulled.add(j)
            self.done[canon(j)] = h.name
            meta = {}
            if j.startswith("mem"):
                try:
                    meta = json.load(open(os.path.join(self.raw, fs[1])))
                except Exception:  # noqa: BLE001
                    pass
            self.ev("job_done", host=h.name, job=j, run_s=meta.get("run_s"))
            if meta.get("run_s"):
                h.run_s = getattr(h, "run_s", []) + [float(meta["run_s"])]
        self.save_gpu_log(h)

    def save_gpu_log(self, h: Host) -> None:
        r = ssh(h, "cat /workspace/gpu.csv 2>/dev/null", timeout=60)
        if r.returncode == 0 and r.stdout:
            with open(os.path.join(self.dir, "hosts", f"{h.iid}.gpu.csv"), "wb") as f:
                f.write(r.stdout)

    def lose(self, h: Host, why: str) -> None:
        if h.state in ("lost", "done", "dead"):
            return
        h.state = "lost"
        self.destroy(h, why)
        left = sorted({canon(j) for j in h.queue if canon(j) not in self.done and canon(j) not in self.failed})
        self.ev("lost", host=h.name, why=why, unfinished=len(left))
        self.orphan(left)

    def destroy(self, h: Host, why: str) -> None:
        if h.iid is None or h.t_end is not None:
            return
        if h.ssh and h.state != "lost":
            try:
                self.save_gpu_log(h)
                r = ssh(h, "cat /workspace/runner.log | tail -200", timeout=30)
                open(os.path.join(self.dir, "hosts", f"{h.iid}.runner.log"), "wb").write(r.stdout)
            except Exception:  # noqa: BLE001
                pass
        for _ in range(5):
            try:
                vast.destroy(h.iid)
                break
            except Exception as e:  # noqa: BLE001
                self.ev("destroy_retry", host=h.name, err=str(e)[:150])
                time.sleep(5)
        h.t_end = time.time()
        if h.state != "lost":
            h.state = "done"
        self.ev("destroy", host=h.name, iid=h.iid, why=why, cost=round(h.cost(time.time()), 4))

    # ------------------------------------------------------------ balance
    def slow_hosts(self) -> None:
        """A host whose last two members took over 3x the run's median is slow: its waiting jobs go elsewhere."""
        times = sorted(t for h in self.hosts for t in getattr(h, "run_s", []))
        if len(times) < 6:
            return
        med = times[len(times) // 2]
        for h in self.hosts:
            rs = getattr(h, "run_s", [])
            if h.state != "working" or len(rs) < 2 or min(rs[-2:]) < 3 * med or getattr(h, "slow", False):
                continue
            h.slow = True
            rem = self.pending(h)
            take = [j for j in rem[1:] if j.startswith("mem")]  # leave the one it is running
            others = [x for x in self.hosts if x is not h and x.state == "working" and not getattr(x, "slow", False)]
            self.ev("slow", host=h.name, member_s=round(min(rs[-2:]), 1), median_s=round(med, 1), moving=len(take))
            if not take or not others:
                continue
            h.queue = [j for j in h.queue if j not in take]
            self.push_queue(h)
            for k, j in enumerate(take):
                tgt = sorted(others, key=lambda x: len(self.pending(x)))[0]
                tgt.queue.append(j)
            for x in others:
                self.push_queue(x)

    def rebalance(self) -> None:
        idle = [h for h in self.hosts if h.state == "working" and not self.pending(h)]
        for h in idle:
            busy = [x for x in self.hosts if x.state == "working" and len(self.pending(x)) >= 16]
            if not busy:
                others_busy = [x for x in self.hosts if x is not h and x.state in ("starting", "setup", "working")
                               and self.pending(x)]
                standby = [x for x in idle if x is not h and x.state == "working"]
                if others_busy and not standby:
                    continue  # keep one idle host ready to take over if a busy one is lost
                self.destroy(h, "no work left for it")  # nothing worth moving: stop paying for it
                continue
            v = max(busy, key=lambda x: len(self.pending(x)))
            rem = self.pending(v)
            take = [j for j in rem[len(rem) // 2:] if j.startswith("mem")]
            if not take:
                continue
            v.queue = [j for j in v.queue if j not in take]
            self.push_queue(v)
            h.queue += take
            self.push_queue(h)
            self.ev("steal", frm=v.name, to=h.name, jobs=len(take), first=take[0])

    # ------------------------------------------------------------ main
    def watchdog_file(self) -> None:
        json.dump({"label": f"squall-{self.run_id}", "deadline": self.t0 + self.max_s + 600},
                  open(os.path.join(self.dir, "limits.json"), "w"))

    def run(self) -> dict:
        self.watchdog_file()
        try:
            self.credit_before = vast.credit()
        except Exception:  # noqa: BLE001
            self.credit_before = None
        self.ev("start", jobs=len(self.all_jobs), hosts=self.n_hosts, budget=self.budget,
                max_min=round(self.max_s / 60), credit=self.credit_before)
        stop = {"flag": False}

        def on_sig(*_):
            stop["flag"] = True
        signal.signal(signal.SIGTERM, on_sig)
        signal.signal(signal.SIGINT, on_sig)
        if self.prep_dates and self.prep_dir:
            def prep():
                from squall.prep import prepare
                for d in self.prep_dates:
                    self.ev("prep_start", date=d)
                    try:
                        self.ev("prep_done", **prepare(d, self.prep_dir))
                    except Exception as e:  # noqa: BLE001 - hosts fall back to computing the mean themselves
                        self.ev("prep_failed", date=d, err=str(e)[:200])
            threading.Thread(target=prep, daemon=True).start()
        try:
            self.rent(self.plan)
            pool = ThreadPoolExecutor(max_workers=12)
            while True:
                if stop["flag"]:
                    self.stop_reason = "signal"
                    break
                if self.fatal:
                    self.stop_reason = "aborted: " + self.fatal[:200]
                    self.ev("abort", why=self.fatal[:300])
                    break
                if len(self.tries) >= 3 and not self.done:
                    self.stop_reason = "aborted: 3 jobs failed before any finished"
                    self.ev("abort", why=str(list(self.tries.items())[:3])[:300])
                    break
                left = [j for j in self.all_jobs if j not in self.done and j not in self.failed]
                self.status_file(left)
                if not left:
                    self.stop_reason = "all jobs finished"
                    break
                if self.spent() >= self.budget:
                    self.stop_reason = f"budget cap ${self.budget}"
                    break
                if time.time() - self.t0 >= self.max_s:
                    self.stop_reason = f"time cap {self.max_s / 60:.0f} min"
                    break
                active = [h for h in self.hosts if h.state in ("starting", "setup", "working")]
                if not active:
                    self.stop_reason = "no hosts left"
                    break
                futs = []
                for h in active:
                    futs.append(pool.submit(self.bring_up if h.state == "starting" else self.poll, h))
                for f in futs:
                    try:
                        f.result(timeout=400)
                    except Exception as e:  # noqa: BLE001
                        self.ev("poll_error", err=str(e)[:200])
                if self.kill_after is not None and not self.killed and len(self.done) >= self.kill_after:
                    cand = [h for h in self.hosts if h.state == "working" and len(self.pending(h)) >= 1]
                    if cand:
                        v = max(cand, key=lambda x: len(self.pending(x)))
                        self.killed = True
                        self.ev("kill_on_purpose", host=v.name, iid=v.iid, note="host destroyed on purpose to show recovery")
                        vast.destroy(v.iid)
                        v.t_end = time.time()  # billing stops now; the poll loop finds it gone and moves its jobs
                self.slow_hosts()
                self.rebalance()
                time.sleep(10)
        finally:
            for h in self.hosts:
                if h.t_end is None:
                    try:
                        if h.state == "working":
                            self.pull(h)
                    except Exception:  # noqa: BLE001
                        pass
                    self.destroy(h, f"run end: {self.stop_reason}")
            self.end_check()
        return self.manifest()

    def status_file(self, left: list) -> None:
        """Small live view for the page: hosts, jobs, clock, running cost."""
        from squall.page import place
        now = time.time()
        st = {"run_id": self.run_id, "t": now, "min": round((now - self.t0) / 60, 2), "spent": round(self.spent(), 4),
              "budget": self.budget, "events": self.recent[-14:], "jobs_total": len(self.all_jobs), "jobs_done": len(self.done), "jobs_left": len(left),
              "hosts": [{"name": h.name, "gpu": h.offer["gpu"], "country": h.offer["country"], "geo": h.offer["geo"],
                         "state": h.state, "dph": h.offer["dph"], "done": sum(1 for n in self.done.values() if n == h.name),
                         "lat": place(h.offer["geo"])[0], "lon": place(h.offer["geo"])[1],
                         "pending": len(self.pending(h))} for h in self.hosts]}
        tmp = os.path.join(self.dir, "status.tmp")
        json.dump(st, open(tmp, "w"))
        os.replace(tmp, os.path.join(self.dir, "status.json"))

    def end_check(self) -> None:
        for attempt in range(6):
            try:
                left = [i for i in vast.instances() if (i.get("label") or "").startswith(f"squall-{self.run_id}")]
            except Exception as e:  # noqa: BLE001
                self.ev("end_check_error", err=str(e)[:150])
                time.sleep(10)
                continue
            if not left:
                self.ev("end_check", instances_left=0)
                return
            for i in left:
                try:
                    vast.destroy(i["id"])
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(15)
        self.ev("end_check", instances_left=len(left), alert="INSTANCES STILL ALIVE")

    def manifest(self) -> dict:
        now = time.time()
        hosts = []
        for h in self.hosts:
            hosts.append({"iid": h.iid, "machine": h.offer.get("machine"), "gpu": h.offer["gpu"], "geo": h.offer["geo"], "country": h.offer["country"],
                          "dph": h.offer["dph"], "created": h.t_created, "ended": h.t_end, "state": h.state,
                          "cost": round(h.cost(now), 4), "jobs_done": sorted(j for j, n in self.done.items() if n == h.name),
                          "gpu_check": h.note})
        try:
            credit_after = vast.credit()
        except Exception:  # noqa: BLE001
            credit_after = None
        m = {"run_id": self.run_id, "started": self.t0, "ended": now, "minutes": round((now - self.t0) / 60, 1),
             "stop_reason": self.stop_reason, "jobs_total": len(self.all_jobs), "jobs_done": len(self.done),
             "jobs_failed": self.failed, "hosts": hosts, "countries": sorted({h["country"] for h in hosts if h["jobs_done"]}),
             "cost_from_rates": round(sum(h["cost"] for h in hosts), 4), "credit_before": self.credit_before,
             "credit_after": credit_after}
        json.dump(m, open(os.path.join(self.dir, "manifest.json"), "w"), indent=1)
        self.ev("manifest", jobs_done=len(self.done), cost=m["cost_from_rates"], credit_after=credit_after)
        return m
