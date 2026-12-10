# Individual contribution matrix - Group 68

> Fill in names, registration numbers, commit IDs and video timestamps. Each member should commit
> their own module from their own GitHub account so the history matches this table.

| Member | Registration No. | Technical contribution (module) | Owned files / functions | Video timestamp | Demonstrated component | Repository evidence |
|---|---|---|---|---|---|---|
| Member 1 - Pratyush Praveen | 2025AB05252 | NLU: intent classifier, entity extraction, date parsing | `src/crafttrack/nlu.py` (`IntentClassifier`, `EntityExtractor`, `parse_date`, `NLU.parse`), `src/crafttrack/data/intents.json`, `tests/test_nlu.py`, `tests/data/nlu_holdout.json`, `scripts/evaluate_nlu.py` | [mm:ss-mm:ss] | Runs `scripts/evaluate_nlu.py`; shows entities for typo/ambiguous inputs | [commit] |
| Member 2 - NAIB MOHAMMED ADIL | 2025AB05321 | Data layer: SQLite schema, repository, synthetic seed data, session persistence | `src/crafttrack/db.py`, `src/crafttrack/seed.py`, `src/crafttrack/config.py`, `docs/diagrams/datamodel.dot` | [mm:ss-mm:ss] | Seeds DB, inspects tables, shows state persisting across restart | [commit] |
| Member 3 - Karthick S | 2025AA05226 | Rules engine (R1-R7) and tool layer with explicit execution statuses | `src/crafttrack/rules.py`, `src/crafttrack/tools.py`, `tests/test_rules_tools.py` | [mm:ss-mm:ss] | Blocked stage, failed QC rework, courier outage (`CRAFTTRACK_SIMULATE_OUTAGE=courier`) | [commit] |
| Member 4 - LAD Tejas Kishore Veena | 2025AA05206 | Dialogue manager, response generation, Streamlit UI and CLI | `src/crafttrack/dialogue.py`, `src/crafttrack/nlg.py`, `app.py`, `cli.py`, `tests/test_dialogue.py`, `scripts/run_scenarios.py` | [mm:ss-mm:ss] | Multi-turn context, slot filling, confirmations, UI walkthrough | [commit] |

## Challenge and resolution per member (fill in / adapt in your own words)

- **Member 1:** Order numbers and dates were being read as quantities ("20 Dec" -> 20 pieces, "ORD-1002" -> 1002). Resolved by masking order ids, customer refs and month-anchored date spans before quantity extraction; regression test `test_order_number_not_read_as_quantity`.
- **Member 2:** Creating an order must copy the craft's stage template atomically; a partial insert would leave an order with no stages. Resolved with a single `with conn:` transaction in `insert_order` plus `CHECK` constraints (stock >= 0, qty > 0).
- **Member 3:** The bot must never claim success for an external action. Resolved by the `ActionStatus` enum, two-step dispatch (PENDING_APPROVAL -> SIMULATED) and rollback to `ready_for_dispatch` when the courier tool is unavailable.
- **Member 4:** A bare reply like "ORD-1002" to "Which order?" was classified as a new `order_status` request and abandoned the open task. Resolved in `_fills_missing`: a short message that answers the open slot continues the frame; test `test_N1_unknown_order_recovers`.

## AI assistance disclosure
See `docs/AI_ASSISTANCE.md`.
