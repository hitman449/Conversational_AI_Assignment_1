"""Show what the NLU module understands from a sentence (intent, confidence, top-3, entities).

Usage:  python scripts/nlu_demo.py "used 2 kg silk yarn on ORD-1002" "Mark weving done for 1002"
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("CRAFTTRACK_TODAY", "2026-12-10")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from crafttrack import db, seed  # noqa: E402
from crafttrack.nlu import NLU  # noqa: E402


def main() -> None:
    sentences = sys.argv[1:] or [
        "used 2 kg silk yarn on ORD-1002",
        "new order for 3 blue pottery vases due 20 dec",
        "Mark weving done for 1002",
        "ORD-1002 ka status batao",
        "haan",
    ]
    conn = db.connect(":memory:")
    seed.seed(conn)
    nlu = NLU(conn)
    for text in sentences:
        r = nlu.parse(text)
        print(f"\nInput     : {text}")
        print(f"Intent    : {r.intent}  (confidence {r.confidence:.2f})")
        print(f"Top-3     : {', '.join(f'{i} {p:.2f}' for i, p in r.ranking)}")
        print(f"Entities  : {r.entities}")


if __name__ == "__main__":
    main()
