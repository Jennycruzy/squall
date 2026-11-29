"""Applies evidence/PROTOCOL-SPREAD.txt. Usage:
  python deploy/spread_eval.py tune <runs_dir> <out_dir>          -> chooses alpha from the tuning runs
  python deploy/spread_eval.py test <runs_dir> <out_dir> <alpha> <run_id>  -> held-out comparison and verdict
Reference truth files come from the record run (runs/record/raw/r_<date>.npz)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from squall.spread import ensemble_scores, summarise, verdict  # noqa: E402

TUNE_DATES = ["2026-11-03", "2026-11-09"]
TEST_DATES = ["2026-11-13", "2026-11-15", "2026-11-19"]
MEMBERS = range(1, 21)


def scores(runs, run_id, dates):
    ref = os.path.join(runs, "record", "raw")
    rows = []
    for d in dates:
        rows += ensemble_scores(os.path.join(runs, run_id, "raw"), ref, d, MEMBERS)
    return rows


def main():
    mode, runs, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    if mode == "tune":
        res = {}
        for a in (1.5, 2.0):
            s = summarise(scores(runs, {1.5: "spread-a1.5", 2.0: "spread-a2.0"}[a], TUNE_DATES))
            res[str(a)] = {"mean_abs_1_minus_ratio": s["mean_abs_1_minus_ratio"], "summary": s}
        base = summarise(scores(runs, "record", TUNE_DATES))
        res["1.0 (record, for reference)"] = {"mean_abs_1_minus_ratio": base["mean_abs_1_minus_ratio"]}
        best = min((1.5, 2.0), key=lambda a: (round(res[str(a)]["mean_abs_1_minus_ratio"], 6), a))
        res["chosen_alpha"] = best
        json.dump(res, open(os.path.join(out, "tune.json"), "w"), indent=1)
        print({k: (v["mean_abs_1_minus_ratio"] if isinstance(v, dict) else v) for k, v in res.items()})
    else:
        alpha, run_id = float(sys.argv[4]), sys.argv[5]
        base, fix = summarise(scores(runs, "record", TEST_DATES)), summarise(scores(runs, run_id, TEST_DATES))
        v = verdict(base, fix)
        json.dump({"alpha": alpha, "dates": TEST_DATES, "members": "1-20", "baseline": base, "fixed": fix, "verdict": v},
                  open(os.path.join(out, "test.json"), "w"), indent=1)
        print(json.dumps(v, indent=1))
        for t0, t1 in zip(base["table"], fix["table"]):
            if t0["day"] in (1, 5, 10):
                print(f"{t0['field']:5s} d{t0['day']:02d} ratio {t0['ratio']:.2f}->{t1['ratio']:.2f}  "
                      f"rmse {t0['rmse_mean']:.3f}->{t1['rmse_mean']:.3f}  crps {t0['crps']:.3f}->{t1['crps']:.3f}")


if __name__ == "__main__":
    main()
