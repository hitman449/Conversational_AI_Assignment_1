"""Central configuration, read from environment variables (see .env.example)."""

import os
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]

DB_PATH = Path(os.getenv("CRAFTTRACK_DB_PATH", ROOT_DIR / "data" / "crafttrack.db"))

# Intent classifier confidence below this -> treat as unclear and ask for clarification.
INTENT_CONFIDENCE_THRESHOLD = float(os.getenv("CRAFTTRACK_INTENT_THRESHOLD", "0.35"))

# Orders due within this many days are flagged as "at risk" if steps are incomplete.
AT_RISK_DAYS = int(os.getenv("CRAFTTRACK_AT_RISK_DAYS", "7"))

# Comma-separated list of external tools to simulate as unavailable (e.g. "courier").
# Used to demonstrate graceful recovery from an unavailable tool.
SIMULATED_OUTAGES = {
    t.strip().lower() for t in os.getenv("CRAFTTRACK_SIMULATE_OUTAGE", "").split(",") if t.strip()
}

# Fixed "today" for reproducible tests/transcripts. Empty -> real date.
_FIXED_TODAY = os.getenv("CRAFTTRACK_TODAY", "").strip()


def today() -> date:
    """Return the reference date (fixed via CRAFTTRACK_TODAY for reproducible runs)."""
    if _FIXED_TODAY:
        return date.fromisoformat(_FIXED_TODAY)
    return date.today()


def outages() -> set:
    """Re-read outage setting so tests can toggle it at runtime."""
    return {
        t.strip().lower()
        for t in os.getenv("CRAFTTRACK_SIMULATE_OUTAGE", "").split(",")
        if t.strip()
    }
