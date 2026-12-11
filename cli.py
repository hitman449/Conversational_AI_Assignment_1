"""Command-line interface for CraftTrack (useful on BITS Prayogshala terminals).

Usage:  python cli.py [--session NAME] [--reset-db] [--once TEXT] [--no-color]
"""

import argparse
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent / "src"))

from crafttrack import config, db, seed  # noqa: E402
from crafttrack.dialogue import DialogueManager  # noqa: E402
from crafttrack.nlg import colorize_status_tags  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="CraftTrack conversational assistant (CLI)")
    ap.add_argument("--session", default="cli", help="session id (state is persisted per session)")
    ap.add_argument("--reset-db", action="store_true", help="reseed the demo database before starting")
    ap.add_argument("--once", metavar="TEXT", help="handle a single utterance and exit (for scripts/demos)")
    ap.add_argument("--no-color", action="store_true", help="disable ANSI colour on status tags")
    return ap


def prompt_label(dm: DialogueManager) -> str:
    oid = dm.state.get("active_order") or "-"
    return f"you[{oid}|t{dm.state.get('turn', 0)}]> "


def should_color(no_color: bool) -> bool:
    return (not no_color) and sys.stdout.isatty()


def format_bot_line(text: str, color: bool) -> str:
    body = colorize_status_tags(text) if color else text
    return "bot> " + body.replace("\n", "\nbot> ") + "\n"


def run_utterance(dm: DialogueManager, text: str, color: bool) -> str:
    reply = dm.handle(text)
    print(format_bot_line(reply.text, color))
    if reply.suggestions:
        print("next> " + " | ".join(reply.suggestions) + "\n")
    return reply.intent


def main(argv: Optional[list[str]] = None) -> int:
    """REPL loop: persist session state in SQLite, print each bot reply, exit on goodbye."""
    args = build_parser().parse_args(argv)
    color = should_color(args.no_color)

    conn = db.connect(config.DB_PATH)
    db.init_schema(conn)
    if args.reset_db or not db.list_crafts(conn):
        seed.seed(conn)
    dm = DialogueManager(conn, session_id=args.session)

    if args.once is not None:
        intent = run_utterance(dm, args.once, color)
        return 0 if intent != "error" else 1

    print("CraftTrack (Group 68). Type 'help' for examples, 'quit' to exit.")
    print("Also: what's next | summary | repeat | /state /history /reset\n")
    while True:
        try:
            text = input(prompt_label(dm))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        stripped = text.strip().lower()
        if stripped in {"q", "quit", "exit"}:
            run_utterance(dm, "quit", color)
            break
        intent = run_utterance(dm, text, color)
        if intent == "goodbye":
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
