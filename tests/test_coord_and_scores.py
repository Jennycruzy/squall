import json
import os

import numpy as np

from squall import cli, receipts, score
from squall.coord import canon, files_for


def test_canon_strips_retry_tag():
    assert canon("mem 2026-11-01 7 retry") == "mem 2026-11-01 7"
    assert canon("ref 2026-11-01 retry") == "ref 2026-11-01"
    assert files_for("mem 2026-11-01 7")[0] == "m_2026-11-01_07.npz"
    assert files_for("ref 2026-11-01") == ["r_2026-11-01.npz"]


def test_plans():
    p = cli.plan_record(["2026-11-01", "2026-11-03"], 50)
    assert len(p) == 2 and p[0][0] == "ref 2026-11-01" and len(p[0]) == 52
    q = cli.plan_live("2026-11-29", 50, 10, ["2026-11-28"])
    jobs = [j for h in q for j in h]
    assert len(jobs) == 52 and jobs.count("ref 2026-11-28") == 1
    assert len([j for h in cli.plan_live("2026-11-29", 50, 10) for j in h]) == 51
    assert max(len(h) for h in q) - min(len(h) for h in q) <= 2


def test_busy_seconds():
    txt = "2026/11/29 10:00:00.000, 97 %, 9000 MiB\n2026/11/29 10:00:10.000, 3 %, 9000 MiB\nbad line\n"
    assert receipts.busy_seconds(txt) == (10, 20)


def _fake_run(tmp, date="2026-11-01", members=4):
    raw = tmp / "run" / "raw"
    raw.mkdir(parents=True)
    rng = np.random.default_rng(0)
    shape = (181, 360)
    truth = {f"truth_{k}_d{d:02d}": rng.normal(size=shape).astype(np.float32) for k in score.FIELDS for d in range(0, 11)}
    ref = dict(truth)
    for k in score.FIELDS:
        for d in range(1, 11):
            t = truth[f"truth_{k}_d{d:02d}"]
            ref[f"hres_{k}_d{d:02d}"] = t + 1.0
            ref[f"ens_{k}_d{d:02d}"] = t + 0.5
            ref[f"ensvar_{k}_d{d:02d}"] = np.full(shape, 4.0, np.float32)
    np.savez(raw / f"r_{date}.npz", **ref)
    for m in range(members + 1):
        off = 0.25 if m == 0 else (0.1 if m % 2 else -0.1)
        np.savez(raw / f"m_{date}_{m:02d}.npz",
                 **{f"{k}_d{d:02d}": truth[f"truth_{k}_d{d:02d}"] + off for k in score.FIELDS for d in range(1, 11)})
    return tmp / "run"


def test_score_run_known_answers(tmp_path):
    rd = _fake_run(tmp_path)
    out = score.score_run(str(rd))
    r = [x for x in out["dates"][0]["rows"] if x["field"] == "Z500" and x["day"] == 3][0]
    assert abs(r["ecmwf_hres"] - 1.0) < 1e-5
    assert abs(r["ecmwf_ens_mean"] - 0.5) < 1e-5
    assert abs(r["squall_single"] - 0.25) < 1e-5
    assert abs(r["squall_ens_mean"]) < 1e-5  # +0.1 and -0.1 members cancel
    assert abs(r["ecmwf_spread"] - 2.0) < 1e-5
    t = out["table"][0]
    assert t["starts"] == 1 and t["squall_lower_on"] == 1
    assert "beats" in score.verdict(t)


def test_verify_detects_tampering(tmp_path, capsys):
    rd = _fake_run(tmp_path)
    s = score.score_run(str(rd))
    ev = tmp_path / "evidence"
    (ev / "record").mkdir(parents=True)
    json.dump(s, open(ev / "record" / "scores.json", "w"))
    receipts.write_manifest(str(ev))
    assert receipts.verify(str(ev)) == 0
    p = ev / "record" / "scores.json"
    p.write_text(p.read_text().replace('"date"', '"date" ', 1))
    assert receipts.verify(str(ev)) == 1


def test_runner_defines_everything_main_calls():
    """Every module-level name the host runner calls must exist (a missing one crashes paid GPUs at setup)."""
    import ast
    import builtins
    import inspect
    from squall.host import runner
    tree = ast.parse(inspect.getsource(runner))
    defined = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    defined |= {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    defined |= {a.asname or a.name for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    local = set()
    for f in ast.walk(tree):
        if isinstance(f, (ast.FunctionDef, ast.Lambda)):
            local |= {a.arg for a in f.args.args}
            if isinstance(f, ast.FunctionDef):
                local |= {n.name for n in ast.walk(f) if isinstance(n, ast.FunctionDef) and n is not f}
        if isinstance(f, (ast.Import, ast.ImportFrom)):
            local |= {(a.asname or a.name).split(".")[0] for a in f.names}
        if isinstance(f, (ast.Assign, ast.For, ast.With, ast.comprehension, ast.ExceptHandler, ast.NamedExpr)):
            for t in ast.walk(f):
                if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store):
                    local.add(t.id)
            if isinstance(f, ast.ExceptHandler) and f.name:
                local.add(f.name)
            if isinstance(f, ast.With):
                for it in f.items:
                    if it.optional_vars is not None and isinstance(it.optional_vars, ast.Name):
                        local.add(it.optional_vars.id)
    called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    missing = called - defined - local - set(dir(builtins))
    assert not missing, f"runner calls undefined names: {missing}"


def test_setup_crash_aborts_run(tmp_path, monkeypatch):
    import subprocess
    from squall import coord
    r = coord.Run("t", [["mem 2026-11-29 0"]], 1, 1.0, 10, out_root=str(tmp_path))
    h = coord.Host({"gpu": "RTX 3090", "country": "US", "geo": "X, US", "dph": 0.2}, "squall-t")
    h.iid, h.state, h.ssh, h.t_created = 1, "setup", ("x", 1), 0
    r.hosts.append(h)

    def fake_ssh(host, cmd, timeout=60, data=None):
        out = b"123\nTRACEBACKS 1\n" if "done.log" in cmd else b"NameError: name 'get_model' is not defined\n"
        return subprocess.CompletedProcess(cmd, 0, out, b"")
    monkeypatch.setattr(coord, "ssh", fake_ssh)
    r.poll(h)
    assert r.fatal and "get_model" in r.fatal


def test_host_network_failure_loses_host_not_run(tmp_path, monkeypatch):
    import subprocess
    from squall import coord
    r = coord.Run("t", [["mem 2026-11-29 0"]], 1, 1.0, 10, out_root=str(tmp_path))
    h = coord.Host({"gpu": "RTX A5000", "country": "US", "geo": "X, US", "dph": 0.2}, "squall-t")
    h.iid, h.state, h.ssh, h.t_created = 1, "setup", ("x", 1), 0
    r.hosts.append(h)

    def fake_ssh(host, cmd, timeout=60, data=None):
        out = b"123\nTRACEBACKS 1\n" if "done.log" in cmd else b"RuntimeError: model download failed from every source\n"
        return subprocess.CompletedProcess(cmd, 0, out, b"")
    monkeypatch.setattr(coord, "ssh", fake_ssh)
    monkeypatch.setattr(coord.vast, "destroy", lambda iid: None)
    monkeypatch.setattr(r, "orphan", lambda jobs: None)
    r.poll(h)
    assert r.fatal is None and h.state == "lost"


def test_speedup():
    single = {"run_id": "a", "minutes": 26.0, "hosts": [{"gpu": "V100", "jobs_done": [f"mem d {m}" for m in range(52)] + ["ref d"]}]}
    multi = {"run_id": "b", "minutes": 65.0, "hosts": [{"gpu": "x", "jobs_done": ["mem d 1"]}] * 10}
    sp = receipts.speedup(single, multi, 500)
    assert sp["single_forecasts"] == 52 and abs(sp["one_gpu_estimate_minutes"] - 250.0) < 1e-9 and sp["speedup"] == round(250 / 65, 2)


def test_spread_scores_and_verdict(tmp_path):
    from squall import spread as sp
    rd = _fake_run(tmp_path, members=6)   # members +-0.1 around truth: tiny spread, tiny error
    rows = sp.ensemble_scores(str(rd / "raw"), str(rd / "raw"), "2026-11-01", range(1, 7))
    r = [x for x in rows if x["field"] == "Z500" and x["day"] == 3][0]
    assert r["members"] == 6 and r["rmse_mean"] < 1e-5 and abs(r["spread"] - 0.1095) < 1e-3
    base = sp.summarise(rows)
    wider = sp.summarise([dict(x, ratio=1.0, crps=x["crps"] * 0.5) for x in rows])
    v = sp.verdict(base, wider)
    assert v["verdict"] in ("FIXED", "IMPROVED") and v["gap_after"] == 0.0


def test_gpu_gaps(tmp_path):
    from squall import spread as sp
    rd = _fake_run(tmp_path, members=1)
    g = sp.gpu_gaps({"a": str(rd / "raw"), "b": str(rd / "raw")}, str(rd / "raw"), ["2026-11-01"])
    assert g["pairs"]["a|b"]["2026-11-01"][9] == 0.0 and abs(g["spread"]["2026-11-01"][0] - 2.0) < 1e-6


def test_run_without_key_explains(monkeypatch, capsys):
    monkeypatch.delenv("VAST_API_KEY", raising=False)
    assert cli.main(["run", "--date", "2026-11-29", "--budget", "1"]) == 2
    assert "VAST_API_KEY" in capsys.readouterr().out
