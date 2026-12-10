"""Natural-language understanding (Member 1).

Two parts:
  * IntentClassifier - TF-IDF (word 1-2 grams + char 2-5 grams) -> multinomial logistic
    regression, trained at start-up on data/intents.json (~200 synthetic utterances).
    Training takes well under a second, so no model file needs to be shipped.
  * EntityExtractor  - deterministic regex + fuzzy matching against the live database
    vocabulary (crafts, stages, QC checkpoints, materials), plus a small date parser.

Why not an LLM for Phase I: the domain vocabulary is closed and small, every action has
safety rules, and results must be reproducible for grading. A classical classifier is
fast, offline, deterministic (fixed random_state) and explainable. LLM-based phrasing and
retrieval are planned for Phase II.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from . import config, db

DATA_FILE = Path(__file__).parent / "data" / "intents.json"

ORDER_RE = re.compile(r"\b(?:ord(?:er)?[\s#:-]*)(\d{4})\b", re.I)
BARE_ORDER_RE = re.compile(r"\b(1\d{3})\b")          # "for 1002" when context implies order
CUSTOMER_RE = re.compile(r"\bcust-?\d+\b", re.I)
REFERENCE_RE = re.compile(r"\b(it|its|that|this|same order|that order|this order|the order)\b", re.I)
NEXT_STAGE_RE = re.compile(r"\bnext (stage|step)\b", re.I)

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "a dozen": 12,
}
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

FAIL_RE = re.compile(r"\b(fail(ed|s|ing)?|reject(ed)?|defect(s|ive)?|not ok|not okay|did ?n[o']?t pass|not passed|bad)\b", re.I)
PASS_RE = re.compile(r"\b(pass(ed|es)?|ok(ay)?|fine|good|clear(ed)?|clean|approved|no issues?)\b", re.I)
NOTES_RE = re.compile(r"(?:because|due to|reason[:\s]|notes?[:\s]|,|\s-\s)\s*(.+)$", re.I)

# Short-utterance overrides: classifiers are unreliable on one-word inputs.
EXACT = {
    "yes": "affirm", "y": "affirm", "yeah": "affirm", "yep": "affirm", "ok": "affirm", "okay": "affirm",
    "confirm": "affirm", "approve": "affirm", "approved": "affirm", "sure": "affirm", "go ahead": "affirm",
    "no": "deny", "n": "deny", "nope": "deny", "reject": "deny", "don't": "deny",
    "cancel": "cancel", "stop": "cancel", "reset": "cancel", "never mind": "cancel", "abort": "cancel",
    "haan": "affirm", "haan ji": "affirm", "ji": "affirm", "theek hai": "affirm", "nahi": "deny", "na": "deny",
    "rehne do": "cancel", "chhodo": "cancel",
    "help": "help", "hi": "greet", "hello": "greet", "bye": "goodbye", "exit": "goodbye", "quit": "goodbye",
}


@dataclass
class NLUResult:
    text: str
    intent: str
    confidence: float
    ranking: list[tuple[str, float]]
    entities: dict = field(default_factory=dict)


# ---------------------------------------------------------------- intent classifier
def _mask(text: str) -> str:
    """Replace identifiers/numbers with placeholders so the classifier generalises."""
    t = text.lower()
    t = ORDER_RE.sub(" ordref ", t)
    t = CUSTOMER_RE.sub(" custref ", t)
    t = re.sub(r"\d+(\.\d+)?", " num ", t)
    return re.sub(r"\s+", " ", t).strip()


class IntentClassifier:
    def __init__(self, data_file: Path = DATA_FILE):
        data = json.loads(Path(data_file).read_text(encoding="utf-8"))
        X, y = [], []
        for intent, examples in data.items():
            for ex in examples:
                X.append(_mask(ex))
                y.append(intent)
        self.pipeline = Pipeline(
            [
                ("features", FeatureUnion([
                    ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True)),
                    ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
                ])),
                ("clf", LogisticRegression(C=12.0, max_iter=3000, random_state=42)),
            ]
        )
        self.pipeline.fit(X, y)
        self.labels = list(self.pipeline.classes_)
        self.n_examples = len(X)

    def predict(self, text: str) -> tuple[str, float, list[tuple[str, float]]]:
        key = text.lower().strip(" .!?")
        if key in EXACT:
            return EXACT[key], 1.0, [(EXACT[key], 1.0)]
        probs = self.pipeline.predict_proba([_mask(text)])[0]
        ranking = sorted(zip(self.labels, probs), key=lambda p: p[1], reverse=True)[:3]
        ranking = [(str(l), round(float(p), 3)) for l, p in ranking]
        return ranking[0][0], ranking[0][1], ranking


# ---------------------------------------------------------------- entity extraction
def _best_phrase(text: str, phrases: list[str], cutoff: float = 0.84) -> Optional[str]:
    """Longest exact phrase match; otherwise fuzzy match over word n-grams (typo tolerance)."""
    t = text.lower()
    exact = [p for p in phrases if re.search(r"\b" + re.escape(p.lower()) + r"\b", t)]
    if exact:
        return max(exact, key=len)
    words = re.findall(r"[a-z]+", t)
    best, best_score = None, cutoff
    for p in phrases:
        n = len(p.split())
        for i in range(len(words) - n + 1):
            gram = " ".join(words[i:i + n])
            if len(gram) < 4:
                continue
            score = SequenceMatcher(None, gram, p.lower()).ratio()
            if score > best_score:
                best, best_score = p, score
    return best


def parse_date(text: str, today: date = None) -> Optional[date]:
    today = today or config.today()
    t = text.lower()
    if m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", t):        # dd/mm/yyyy (Indian format)
        try:
            return date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
    if "day after tomorrow" in t:
        return today + timedelta(days=2)
    if re.search(r"\btomorrow\b", t):
        return today + timedelta(days=1)
    if re.search(r"\btoday\b", t):
        return today
    if m := re.search(r"\bin (\d+|a|one|two|three) (day|days|week|weeks)\b", t):
        n = {"a": 1, "one": 1, "two": 2, "three": 3}.get(m[1]) or int(m[1])
        return today + timedelta(days=n * (7 if "week" in m[2] else 1))
    if re.search(r"\bnext week\b", t):
        return today + timedelta(days=7)
    mon = "|".join(MONTHS)
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({mon})[a-z]*\b", t) or None
    day_first = True
    if not m:
        m = re.search(rf"\b({mon})[a-z]*\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t)
        day_first = False
    if m:
        d, mo = (int(m[1]), MONTHS[m[2]]) if day_first else (int(m[2]), MONTHS[m[1]])
        try:
            cand = date(today.year, mo, d)
        except ValueError:
            return None
        return cand if cand >= today else date(today.year + 1, mo, d)
    return None


_MON_ALT = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
_DATE_SPAN_RE = re.compile(
    rf"\b(\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}/\d{{4}}|\d{{1,2}}(st|nd|rd|th)?\s+(?:{_MON_ALT})[a-z]*"
    rf"|(?:{_MON_ALT})[a-z]*\s+\d{{1,2}}(st|nd|rd|th)?|in \d+ (days?|weeks?))\b",
    re.I,
)


class EntityExtractor:
    def __init__(self, conn):
        self.conn = conn
        self.refresh()

    def refresh(self) -> None:
        """Load vocabulary from the database so new crafts/materials are recognised."""
        self.craft_aliases: dict[str, str] = {}
        for c in db.list_crafts(self.conn):
            self.craft_aliases[c["name"].lower()] = c["code"]
            for a in c["aliases"].split(","):
                if a.strip():
                    self.craft_aliases[a.strip().lower()] = c["code"]
        self.stages = sorted({s.lower() for s in db.all_stage_names(self.conn)})
        rows = self.conn.execute(
            "SELECT DISTINCT qc_checkpoint FROM stage_templates WHERE qc_checkpoint IS NOT NULL"
        ).fetchall()
        self.checkpoints = sorted({r[0].lower() for r in rows})
        # single-word shortcuts users actually type
        self.checkpoint_aliases = {"colour fastness": "colour fastness test", "color fastness": "colour fastness test",
                                   "crack": "crack check", "glaze check": "glaze and firing check",
                                   "weave check": "weave density and defect check", "wax check": "wax detail check",
                                   "pigment check": "pigment and line check", "final": "final inspection"}
        self.stage_aliases = {"weave": "weaving", "dye": "dyeing", "firing": "glazing and firing",
                              "glazing": "glazing and firing", "packing": "final packing", "casting": "mould casting",
                              "pouring": "metal pouring", "drawing": "outline drawing", "colouring": "colour filling",
                              "wax": "wax modelling", "polish": "polishing", "frame": "framing", "yarn": "yarn preparation",
                              "clay prep": "clay preparation", "paper prep": "paper preparation", "mould": "moulding",
                              "dry": "drying", "paint": "painting", "finish": "finishing", "warp": "warping"}
        self.materials = [m["name"] for m in db.list_materials(self.conn)]
        self.material_aliases = {"zari": "zari thread", "silk": "silk yarn", "dye": "natural dye", "clay mix": "quartz clay mix",
                                 "quartz": "quartz clay mix", "cobalt": "cobalt oxide pigment", "brass": "brass scrap",
                                 "wax": "beeswax", "paper": "handmade paper", "pigment": "natural pigment",
                                 "frame": "wooden frame", "frames": "wooden frame", "sheets": "handmade paper"}

    def extract(self, text: str, intent: str = "") -> dict:
        ent: dict = {}
        t = text.strip()
        low = t.lower()

        if m := ORDER_RE.search(t):
            ent["order_id"] = f"ORD-{m[1]}"
        elif intent not in ("create_order", "log_material", "check_stock") and (m := BARE_ORDER_RE.search(t)):
            ent["order_id"] = f"ORD-{m[1]}"
        if m := CUSTOMER_RE.search(t):
            ent["customer_ref"] = m[0].upper().replace("CUST", "CUST-").replace("--", "-")
        if REFERENCE_RE.search(t):
            ent["reference"] = True

        if (craft := _best_phrase(low, list(self.craft_aliases))):
            ent["craft_code"] = self.craft_aliases[craft]

        # QC checkpoint first (so "final inspection" isn't read as a stage), then stage
        cp_vocab = self.checkpoints + list(self.checkpoint_aliases)
        if intent in ("record_qc", "") and (cp := _best_phrase(low, cp_vocab, cutoff=0.88)):
            ent["checkpoint"] = self.checkpoint_aliases.get(cp, cp)
        if NEXT_STAGE_RE.search(low):
            ent["stage"] = "__next__"
        elif intent in ("complete_stage", "record_qc", "order_status", ""):
            stage_vocab = self.stages + list(self.stage_aliases)
            if (st := _best_phrase(low, stage_vocab)):
                ent["stage"] = self.stage_aliases.get(st, st)

        if intent in ("log_material", "check_stock", ""):
            if (mat := _best_phrase(low, self.materials + list(self.material_aliases))):
                ent["material"] = self.material_aliases.get(mat, mat)

        if (d := parse_date(low)):
            ent["due_date"] = d

        # quantity: strip ids and dates first so "ORD-1002" or "20 dec" aren't read as quantities
        q_text = ORDER_RE.sub(" ", t)
        q_text = CUSTOMER_RE.sub(" ", q_text)
        q_text = _DATE_SPAN_RE.sub(" ", q_text)
        if intent not in ("create_order", "log_material", "check_stock"):
            q_text = BARE_ORDER_RE.sub(" ", q_text)
        if m := re.search(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", q_text):
            ent["quantity"] = float(m[1])
        else:
            for w, n in NUM_WORDS.items():
                if re.search(rf"\b{w}\b", q_text.lower()):
                    ent["quantity"] = float(n)
                    break

        if FAIL_RE.search(low):
            ent["qc_result"] = "fail"
        elif PASS_RE.search(low):
            ent["qc_result"] = "pass"
        if intent == "record_qc" and (m := NOTES_RE.search(t)):
            note = m[1].strip(" .")
            if len(note) > 3:
                ent["notes"] = note
        return ent


class NLU:
    """Facade used by the dialogue manager."""

    def __init__(self, conn):
        self.classifier = IntentClassifier()
        self.extractor = EntityExtractor(conn)

    def parse(self, text: str) -> NLUResult:
        intent, conf, ranking = self.classifier.predict(text)
        if conf < config.INTENT_CONFIDENCE_THRESHOLD:
            intent = "unclear"
        entities = self.extractor.extract(text, intent if intent != "unclear" else "")
        return NLUResult(text, intent, conf, ranking, entities)
