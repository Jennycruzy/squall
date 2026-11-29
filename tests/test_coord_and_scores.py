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
