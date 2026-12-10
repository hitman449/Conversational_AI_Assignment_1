"""Command-line interface for CraftTrack (useful on BITS Prayogshala terminals).

Usage:  python cli.py [--session NAME] [--reset-db]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from crafttrack import config, db, seed  # noqa: E402
from crafttrack.dialogue import DialogueManager  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="CraftTrack conversational assistant (CLI)")
    ap.add_argument("--session", default="cli", help="session id (state is persisted per session)")
    ap.add_argument("--reset-db", action="store_true", help="reseed the demo database before starting")
    args = ap.parse_args()

    conn = db.connect(config.DB_PATH)
    db.init_schema(conn)
    if args.reset_db or not db.list_crafts(conn):
        seed.seed(conn)
    dm = DialogueManager(conn, session_id=args.session)
    print("CraftTrack (Group 68). Type 'help' for examples, 'quit' to exit.\n")
    while True:
        try:
            text = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        reply = dm.handle(text)
        print("bot> " + reply.text.replace("\n", "\nbot> ") + "\n")
        if reply.intent == "goodbye":
            break


if __name__ == "__main__":
    main()
