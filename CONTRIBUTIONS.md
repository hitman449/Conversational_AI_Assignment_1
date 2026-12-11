# Individual contribution matrix - Group 68

Coordinator: Pratyush Praveen (2025AB05252).


| Member | Registration No. | Technical contribution (module) | Owned files / functions | Demonstrated component | Repository evidence |
|---|---|---|---|---|---|
| Member 1 - Pratyush Praveen (coordinator) | 2025AB05252 | NLU: intent classifier, entity extraction, date parsing, Hinglish support | `src/crafttrack/nlu.py` (`IntentClassifier`, `EntityExtractor`, `parse_date`, `NLU.parse`, `EXACT`), `src/crafttrack/data/intents.json`, `tests/test_nlu.py`, `tests/data/nlu_holdout.json`, `scripts/evaluate_nlu.py`, `scripts/nlu_demo.py` | `nlu_demo.py`, `evaluate_nlu.py`, Hinglish in CLI chat | `e14690b`, `7e13848` |
| Member 2 - NAIB MOHAMMED ADIL | 2025AB05321 | Data layer: SQLite schema, repository, synthetic seed data, session persistence, order history | `src/crafttrack/db.py` (`SCHEMA`, `insert_order`, `save_session`), `src/crafttrack/seed.py`, `src/crafttrack/config.py`, `tests/test_db.py` | Seeding, schema, persistence across restart | `3e46723`, `7dbe2c4`  |
| Member 3 - Karthick S | 2025AA05226 | Rules engine (R1-R8) and tool layer with explicit execution statuses | `src/crafttrack/rules.py` (`check_*`, `order_progress`, R8 in `check_material`), `src/crafttrack/tools.py` (`ActionStatus`, `Tools`), `tests/test_rules_tools.py` | Blocked stage, R8, two-step dispatch, courier outage | `d51373b` |
| Member 4 - LAD Tejas Kishore Veena | 2025AA05206 | Dialogue manager, response generation, Streamlit UI and CLI | `src/crafttrack/dialogue.py`, `src/crafttrack/nlg.py` (`qty_unit`), `app.py`, `cli.py`, `tests/test_dialogue.py`, `scripts/run_scenarios.py` | Multi-turn context, slot filling, confirmations, UI walkthrough | `6156197` |

## Technical challenge and resolution per module

- **Member 1 (NLU, Pratyush):** Adding 16 Hinglish/informal hold-out sentences dropped intent accuracy from 100% to 82.6%
  (test `test_holdout_intent_accuracy` failed), and one-word replies such as "haan"/"nahi" were not understood, so
  confirmations broke. Resolved with 31 Hinglish training examples and exact-match rules for short replies
  (a statistical model is unreliable on one-word input). Accuracy 0.957 on 46 sentences (commit `e14690b`).
- **Member 2 (Data, NAIB MOHAMMED ADIL):** Building one chronological timeline from three tables with different columns, where QC notes may be empty.
  Resolved with a `UNION ALL ... ORDER BY ts` query using `COALESCE/NULLIF`; test in a separate file `tests/test_db.py`.
  Earlier design point: `insert_order` copies the stage template in one transaction so an order never exists without stages.
- **Member 3 (Rules/Tools, Karthick S):** The new rule (R8) had to block material logging during rework and be explainable before any
  write, so it lives in `rules.check_material` (called by the tool layer first); a passing re-inspection lifts it.
  Earlier design point: `ActionStatus` + rollback on courier outage so the bot never claims false success.
- **Member 4 (Dialogue/UI, LAD Tejas Kishore Veena):** Streamlit reruns the script on every interaction, so the example buttons and the chat box feed one
  handler (`chat_input(...) or clicked`); pluralising only countable units avoids "kgs".
  Earlier design point: a bare "ORD-1002" answering "Which order?" continues the open task (`_fills_missing`).
