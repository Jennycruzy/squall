"""squall command line."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys


def plan_record(dates: list[str], members: int) -> list[list[str]]:
    """One host per start date: ECMWF reference numbers + member 0 (HRES start) + members 1..N."""
    return [[f"ref {d}"] + [f"mem {d} {m}" for m in range(0, members + 1)] for d in dates]


def plan_live(date: str, members: int, hosts: int, ref_dates=()) -> list[list[str]]:
    """One start date spread over many hosts, round robin. ref_dates: earlier starts to score now (ECMWF numbers)."""
    q = [[] for _ in range(hosts)]
    for i, m in enumerate(range(0, members + 1)):
        q[i % hosts].append(f"mem {date} {m}")
    for r in ref_dates:
        q[-1].insert(0, f"ref {r}")
    return q


def cmd_run(a) -> int:
    from squall.coord import Run, SSH_KEY
    if not os.environ.get("VAST_API_KEY"):
        print("squall run rents GPUs on your Vast account: set VAST_API_KEY first (Vast console > Account > API keys).")
        return 2
    if not os.path.exists(SSH_KEY):
        print(f"No SSH key at {SSH_KEY}: set SQUALL_SSH_KEY to the private half of a key added to your Vast account.")
        return 2
    if a.dates:
        dates = a.dates.split(",")
        plan = plan_record(dates, a.members)
    else:
        plan = plan_live(a.date, a.members, a.gpus, a.ref_dates.split(",") if a.ref_dates else ())
    if a.no_ref:
        plan = [[j for j in q if not j.startswith("ref ")] for q in plan]
    if a.alpha != 1.0:  # widen the starting perturbations; member 0 (the HRES start) has none
        plan = [[f"{j} x{a.alpha:g}" if j.startswith("mem ") and not j.endswith(" 0") else j for j in q] for q in plan]
    if a.one_host:
        plan = [[j for q in plan for j in q]]
    plan = [q for q in plan if q]
    run_id = a.run_id or dt.datetime.utcnow().strftime("%Y%m%dT%H%MZ")
    r = Run(run_id, plan, len(plan), a.budget, a.max_minutes, out_root=a.out, per_country=a.per_country,
            max_dph=a.max_dph, kill_after=a.kill_after, towns_ij=a.towns_ij,
            prep_dates=([a.date] if a.date else dates) if a.prep_dir else [], prep_dir=a.prep_dir,
            gpu_models=a.gpu_models.split(",") if a.gpu_models else None,
            exclude_machines=a.exclude_machines.split(",") if a.exclude_machines else (),
            files_url=a.files_url)
    m = r.run()
    print(json.dumps({k: m[k] for k in ["run_id", "minutes", "jobs_done", "jobs_total", "cost_from_rates", "stop_reason"]}))
    return 0 if m["jobs_done"] == m["jobs_total"] else 1


def cmd_score(a) -> int:
    from squall.score import score_run
    out = score_run(os.path.join(a.out, a.run_id))
    for row in out["table"]:
        if row["day"] in (1, 3, 5, 10):
            print(f"{row['field']:5s} d{row['day']:02d}  squall {row['squall_ens_mean']:9.3f}  ecmwf {row['ecmwf_ens_mean']:9.3f}"
                  f"  lower on {row['squall_lower_on']}/{row['starts']}")
    return 0


def cmd_busy(a) -> int:
    from squall.receipts import busy_hours
    print(json.dumps(busy_hours([os.path.join(a.out, r) for r in a.run_ids]), indent=1))
    return 0


def cmd_page(a) -> int:
    from squall.page import build
    speed = json.load(open(a.speed)) if a.speed and os.path.exists(a.speed) else None
    site = build(a.www, a.out, a.live, a.record.split(",") if a.record else [], a.butterfly, a.towns,
                 a.daily.split(",") if a.daily else None, towns_run=a.towns_run, speed=speed)
    print(json.dumps({k: (v if k != "record" else len(v.get("table", []))) for k, v in site.items() if k in ("built", "record")}))
    return 0


def cmd_verify(a) -> int:
    from squall.receipts import verify
    return verify(a.evidence)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="squall")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="rent Vast GPUs and run the forecasts")
    r.add_argument("--date", help="start date YYYY-MM-DD (00Z) for a live run")
    r.add_argument("--dates", help="comma list of start dates: one host per date (the record)")
    r.add_argument("--members", type=int, default=50)
    r.add_argument("--gpus", type=int, default=10)
    r.add_argument("--budget", type=float, required=True, help="hard cap in USD for this run")
    r.add_argument("--max-minutes", type=float, default=45)
    r.add_argument("--max-dph", type=float, default=0.45)
    r.add_argument("--per-country", type=int, default=2)
    r.add_argument("--kill-after", type=int, help="destroy one busy host after this many jobs are done (recovery demo)")
    r.add_argument("--ref-dates", help="also fetch ECMWF numbers for these earlier starts (to score them)")
    r.add_argument("--towns-ij", help="towns grid index file to send to hosts")
    r.add_argument("--no-ref", action="store_true", help="skip the ECMWF reference jobs")
    r.add_argument("--one-host", action="store_true", help="put every job on one GPU")
    r.add_argument("--alpha", type=float, default=1.0, help="scale of the starting perturbations (1 = as ECMWF)")
    r.add_argument("--gpu-models", help="comma list of Vast GPU names to rent, e.g. 'RTX 3090,RTX 4090'")
    r.add_argument("--exclude-machines", help="comma list of Vast machine ids not to rent")
    r.add_argument("--files-url", default="https://squall.38-49-216-59.sslip.io/files",
                   help="public URL whose /prep/<date>/ serves --prep-dir to the GPUs")
    r.add_argument("--prep-dir", help="publish the shared ensemble mean here (a folder your hosts can download from)")
    r.add_argument("--run-id")
    r.add_argument("--out", default="runs")
    r.set_defaults(f=cmd_run)
    s = sub.add_parser("score")
    s.add_argument("run_id")
    s.add_argument("--out", default="runs")
    s.set_defaults(f=cmd_score)
    b = sub.add_parser("busy", help="GPU-busy hours from the nvidia-smi logs")
    b.add_argument("run_ids", nargs="+")
    b.add_argument("--out", default="runs")
    b.set_defaults(f=cmd_busy)
    pg = sub.add_parser("page", help="build the static page data")
    pg.add_argument("--www", required=True)
    pg.add_argument("--live")
    pg.add_argument("--record", help="comma list of record run ids")
    pg.add_argument("--daily", help="comma list of daily run ids")
    pg.add_argument("--butterfly", default="evidence/butterfly/butterfly.json")
    pg.add_argument("--towns", help="towns.json")
    pg.add_argument("--towns-run", help="take town values from this run (same start date as --live)")
    pg.add_argument("--speed", default="evidence/speed.json")
    pg.add_argument("--out", default="runs")
    pg.set_defaults(f=cmd_page)
    v = sub.add_parser("verify", help="re-compute every headline number from evidence/ and check sha256")
    v.add_argument("--evidence", default="evidence")
    v.set_defaults(f=cmd_verify)
    a = p.parse_args(argv)
    if a.cmd == "run" and not (a.date or a.dates):
        p.error("give --date or --dates")
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
