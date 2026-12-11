# CraftTrack - Traditional craft production order and quality-tracking assistant

BITS Pilani WILP | Conversational AI (S1-26_AIMLCZG521) | Assignment 1 Phase I | **Group 68**

CraftTrack is a conversational assistant for a small traditional-craft workshop (handloom sarees, blue pottery,
Dhokra brass, Madhubani paintings). It tracks orders through their ordered production stages, quality checkpoints
and material usage, and **flags or blocks orders whose required production or quality steps are incomplete**.

## Architecture

```
User -> Streamlit UI (app.py) / CLI (cli.py)
     -> DialogueManager (dialogue.py)   frames, slot filling, context, confirmations, persisted state
        -> NLU (nlu.py)                 TF-IDF + logistic-regression intents; regex/fuzzy entities; dates
        -> Rules (rules.py)             R1-R8 production/quality rules (read-only)
        -> Tools (tools.py)             actions with explicit SUCCESS / SIMULATED / FAILED / PENDING_APPROVAL
        -> NLG (nlg.py)                 template responses with status tags
     -> SQLite via db.py (seed.py loads synthetic data)
```
Diagrams: 
Architecture:
![alt text](docs/diagrams/architecture.png)

Pipeline:
![alt text](docs/diagrams/pipeline.png)

Data model:
![alt text](docs/diagrams/datamodel.png)

### Rules
| ID | Rule |
|---|---|
| R1 | Stages must be completed in sequence |
| R2 | A stage cannot start while the previous stage's QC checkpoint is missing or failed |
| R3 | QC can only be recorded for a completed stage that has a checkpoint |
| R4 | Material must be approved for the craft, and stock must cover the quantity |
| R5 | Dispatch requires all stages done and the latest result of every checkpoint = pass |
| R6 | Orders awaiting dispatch approval or dispatched are frozen |
| R7 | New orders: known craft, quantity 1-500, due date not in the past |
| R8 | No material may be logged while an order is in rework after a failed QC |

## Prerequisites
- Python 3.10+ (tested on 3.13)
- No API keys or external services. All data is synthetic.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # optional; defaults work
export PYTHONPATH=src CRAFTTRACK_TODAY=2026-12-10        # fixed date -> reproducible demo
python -m crafttrack.seed                                # creates data/crafttrack.db
```

## Run
```bash
streamlit run app.py                     # web chat UI on http://localhost:8501
python cli.py --reset-db                 # terminal version (works on Prayogshala without a browser port)
```

## Example inputs and outputs
| Input | Expected behaviour |
|---|---|
| `status of ORD-1002` | Stage checklist, QC state, materials, outstanding items |
| `colour fastness test passed` (next turn) | Reuses ORD-1002; `[SUCCESS] Recorded PASS ...` |
| `mark warping done for ORD-1002` before QC | `[FAILED]` with rule R2 reason |
| `create a new order` | Asks craft, quantity, due date one at a time, then confirms |
| `dispatch ORD-1003` then `yes` | `[PENDING APPROVAL]` then `[SIMULATED]` courier booking |
| `which orders have missing steps` | Failed-QC orders first, then by due date, with at-risk tags |

## Tests and evidence
```bash
python -m pytest -v                      # 54 tests: NLU, rules/tools, dialogue scenarios, negative/edge cases
python scripts/run_scenarios.py          # writes evidence/transcripts/*.md and evidence/scenario_results.json
python scripts/nlu_demo.py               # show intent + entities for sample sentences
python scripts/evaluate_nlu.py           # hold-out intent accuracy, macro-F1, latency -> evidence/nlu_eval.json
CRAFTTRACK_SIMULATE_OUTAGE=courier python cli.py --reset-db   # demo of an unavailable tool
```

## Repository layout
```
src/crafttrack/   config, db, seed (M2) | nlu + data/intents.json (M1) | rules, tools (M3) | dialogue, nlg (M4)
app.py, cli.py    user interfaces (M4)
tests/            pytest suite
scripts/          scenario runner, NLU evaluation
evidence/         transcripts, screenshots, test output, evaluation JSON
docs/             diagrams, AI assistance disclosure
report/           Group_68_A1_PhaseI_Report.pdf
```

## Limitations (Phase I)
- Intent classifier trained on 217 synthetic utterances (incl. 31 Hinglish); hold-out set is small (46) and team-written.
- Template responses; no free-text generation or document retrieval yet.
- Single-user roles: "supervisor approval" is a yes/no in the same chat, not an authenticated role.
- Courier/notification integrations are simulated.
- One active order in context at a time; no coreference across two orders in one sentence.

## Planned Phase II extension
Craft-process knowledge retrieval (RAG over process/QC guidelines with citations), production-time analytics,
material tracking with reorder alerts, and customer-status communication tools with approval.

## Team ownership
See `CONTRIBUTIONS.md`.
