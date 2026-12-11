# AI assistance disclosure

Tool: Claude (Anthropic), used through claude.ai by Pratyush Praveen.

| What | Commit(s) | Notes |
|---|---|---|
| Initial scaffold: all modules under `src/crafttrack/`, `app.py`, `cli.py`, tests, scenario/evaluation scripts, Graphviz diagrams, first draft of the report | `d74dbaa` | Prompt (summary): "Help me complete Assignment 1 Phase I for Group 68 - Traditional craft production order and quality-tracking assistant (Python, Streamlit, SQLite)." |
| NLU Hinglish extension (hold-out sentences, training examples, exact-match short replies) | `e14690b` | Drafted with Claude, reviewed, run and evaluated by Pratyush (locally and on BITS Prayogshala). |
| `scripts/nlu_demo.py` | `7e13848` | Drafted with Claude for the video demonstration. |
| `db.order_history` + `tests/test_db.py` (module 2) | `4df09c7` | Drafted with Claude, committed by Pratyush. |
| Rule R8 + test (module 3) | `d51373b` | Drafted with Claude, committed by Pratyush. |
| Unit pluralisation, Streamlit example buttons + test (module 4) | `6156197` | Drafted with Claude, committed by Pratyush. |
| Report updates, evidence regeneration | later commits | Generated with `report/build_report.py`, `scripts/run_scenarios.py`, `scripts/evaluate_nlu.py`. |

All AI-generated code was run against the full test suite before committing. Each module owner explains and runs
their module in the Microsoft Stream video.
