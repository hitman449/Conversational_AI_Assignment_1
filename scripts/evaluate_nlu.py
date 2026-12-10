"""Evaluate the intent classifier on the hold-out set and measure per-turn latency.

Usage:  python scripts/evaluate_nlu.py
Output: evidence/nlu_eval.json (accuracy, macro-F1, per-intent report, confusion pairs, latency)
"""

import json
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("CRAFTTRACK_TODAY", "2026-12-10")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sklearn.metrics import accuracy_score, classification_report, f1_score  # noqa: E402

from crafttrack import db, seed  # noqa: E402
from crafttrack.nlu import NLU  # noqa: E402

REPEATS = 5


def main():
    conn = db.connect(":memory:")
    seed.seed(conn)
    t0 = time.perf_counter()
    nlu = NLU(conn)
    train_ms = (time.perf_counter() - t0) * 1000
    hold = json.loads((ROOT / "tests" / "data" / "nlu_holdout.json").read_text())
    y_true = [y for _, y in hold]
    y_pred, lat = [], []
    for _ in range(REPEATS):
        preds = []
        for text, _ in hold:
            s = time.perf_counter()
            preds.append(nlu.parse(text).intent)
            lat.append((time.perf_counter() - s) * 1000)
        y_pred = preds
    errors = [{"text": t, "true": y, "pred": p} for (t, y), p in zip(hold, y_pred) if y != p]
    res = {
        "n_train": nlu.classifier.n_examples,
        "n_holdout": len(hold),
        "accuracy": round(accuracy_score(y_true, y_pred), 3),
        "macro_f1": round(f1_score(y_true, y_pred, average="macro", zero_division=0), 3),
        "errors": errors,
        "train_time_ms": round(train_ms, 1),
        "parse_latency_ms": {"median": round(statistics.median(lat), 2),
                             "p95": round(sorted(lat)[int(0.95 * len(lat)) - 1], 2), "runs": len(lat)},
        "report": classification_report(y_true, y_pred, zero_division=0, output_dict=True),
    }
    (ROOT / "evidence" / "nlu_eval.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "report"}, indent=2))


if __name__ == "__main__":
    main()
