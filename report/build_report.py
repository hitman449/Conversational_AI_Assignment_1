"""Build the Phase I technical report (DOCX) from the evidence folder.

Usage:  python report/build_report.py   -> report/Group_68_A1_PhaseI_Report.docx
Then convert to PDF (LibreOffice):  soffice --headless --convert-to pdf --outdir report report/Group_68_A1_PhaseI_Report.docx
"""

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "evidence"
OUT = ROOT / "report" / "Group_68_A1_PhaseI_Report.docx"

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Cm(2.2))

st = doc.styles
st["Normal"].font.name = "Calibri"
st["Normal"].font.size = Pt(11)
st["Normal"].paragraph_format.space_after = Pt(5)
for name, size, col in (("Title", 24, "1F3864"), ("Heading 1", 16, "1F3864"), ("Heading 2", 13, "2E5597"), ("Heading 3", 11.5, "2E5597")):
    s = st[name]
    s.font.name = "Calibri"
    s.font.size = Pt(size)
    s.font.bold = True
    s.font.color.rgb = RGBColor.from_string(col)
    s.paragraph_format.space_before = Pt(12 if name != "Title" else 0)
    s.paragraph_format.space_after = Pt(6)
    s.paragraph_format.keep_with_next = True
    rpr = s.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts"); rpr.append(fonts)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(a), "Calibri")

# footer page numbers
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run("Group 68 | A1 Phase I | Page ")
r.font.size = Pt(8)
for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
    run = fp.add_run(); run.font.size = Pt(8)
    if kind:
        el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind); run._r.append(el)
    else:
        el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = text; run._r.append(el)


def shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hex_)
    tcPr.append(sh)


def table(headers, rows, widths=None, size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        run = c.paragraphs[0].add_run(h); run.bold = True; run.font.size = Pt(size)
        shade(c, "D9E2F3")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(str(v)); run.font.size = Pt(size)
            p.paragraph_format.space_after = Pt(0)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return t


def para(text, bold_lead=None, style=None):
    p = doc.add_paragraph(style=style)
    if bold_lead:
        p.add_run(bold_lead).bold = True
    p.add_run(text)
    return p


def bullets(items):
    for it in items:
        if isinstance(it, tuple):
            para(it[1], bold_lead=it[0], style="List Bullet")
        else:
            doc.add_paragraph(it, style="List Bullet")


def code(text, size=8.5):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    pPr = p._p.get_or_add_pPr()
    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), "F3F3F3")
    pPr.append(sh)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        r = p.add_run(line); r.font.name = "Consolas"; r.font.size = Pt(size)
        r._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:hAnsi"), "Consolas")
        if i < len(lines) - 1:
            r.add_break()
    return p


def figure(path, caption, width=16.5):
    doc.add_picture(str(path), width=Cm(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    c = doc.add_paragraph(caption)
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.runs[0].italic = True; c.runs[0].font.size = Pt(9)


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


scen = {s["id"]: s for s in json.loads((EV / "scenario_results.json").read_text())}
nlu_eval = json.loads((EV / "nlu_eval.json").read_text())

# ======================================================================= cover
p = doc.add_paragraph("BITS Pilani WILP | Conversational AI | S1-26_AIMLCZG521")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
doc.add_paragraph()
doc.add_paragraph("CraftTrack", style="Title").alignment = WD_ALIGN_PARAGRAPH.CENTER
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("A conversational assistant for traditional craft production orders and quality tracking"); r.font.size = Pt(14)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("Assignment 1, Phase I: System Design and Core Implementation\nGroup 68"); r.font.size = Pt(12); r.bold = True
doc.add_paragraph()
table(["#", "Member name", "Registration No.", "Role / module"], [
    ["1", "Pratyush Praveen", "2025AB05252", "NLU: intent classification and entity extraction"],
    ["2", "NAIB MOHAMMED ADIL", "2025AB05321", "Data layer: SQLite schema, repository, seed data, session persistence"],
    ["3", "Karthick S", "2025AA05226", "Rules engine (R1-R8) and tool layer with execution statuses"],
    ["4", "LAD Tejas Kishore Veena", "2025AA05206", "Dialogue manager, response generation, Streamlit UI and CLI"],
], widths=[1, 4.5, 3.5, 7.5], size=10)
table(["Item", "Value"], [
    ["Coordinator", "Pratyush Praveen (2025AB05252)"],
    ["GitHub repository (tag assignment-1)", "https://github.com/hitman449/Conversational_AI_Assignment_1/tree/assignment-1"],
    ["Microsoft Stream video", "[link] (see STREAM_LINK.txt)"],
    ["Stack", "Python 3.10+, Streamlit, SQLite, scikit-learn"],
    ["Submission date", "11-12-2026"],
], widths=[6, 10.5], size=10)
page_break()

# ======================================================================= abstract
doc.add_heading("Abstract", 1)
para("Small traditional-craft workshops (handloom weaving, blue pottery, Dhokra metal casting, Madhubani painting) "
     "usually track orders on paper or in chat groups. When a quality check is skipped or a stage is recorded out of "
     "order, the problem shows up only at delivery. CraftTrack is a conversational assistant that lets supervisors, "
     "QC inspectors and production coordinators query and update orders in plain English. It enforces ordered "
     "production stages and quality checkpoints, and flags or blocks orders whose required steps are incomplete.")
para("Phase I delivers a working, reproducible system. A TF-IDF and logistic-regression intent classifier is combined "
     "with regex and fuzzy entity extraction, and a frame-based dialogue manager handles slot filling, context carry-over "
     "and confirmations. Dialogue state persists in SQLite. A rules engine enforces eight production and quality rules, "
     "and a tool layer reports every action as SUCCESS, SIMULATED, FAILED or PENDING_APPROVAL, so the assistant never "
     f"claims a change that did not happen. The system runs as a Streamlit chat UI and a CLI. It passes 54 automated tests "
     f"(10 scripted conversations, including 5 negative/edge scenarios), also verified on BITS Prayogshala. On a {nlu_eval['n_holdout']}-utterance hold-out set that includes Hinglish input it reaches "
     f"{nlu_eval['accuracy']:.0%} intent accuracy with a median parse latency of {nlu_eval['parse_latency_ms']['median']} ms.")

# ======================================================================= 1 problem
doc.add_heading("1. Problem definition", 1)
table(["Item", "Description"], [
    ["Title", "CraftTrack: traditional craft production order and quality-tracking assistant"],
    ["Domain", "Artisan / cottage-industry manufacturing (made-to-order handicrafts)"],
    ["Real-world problem", "Orders pass through several craft-specific stages (e.g. yarn preparation -> dyeing -> warping -> weaving -> finishing). "
     "Quality checkpoints (colour fastness, crack check, final inspection) are skipped or not recorded. Stages are marked done out of order. "
     "Material consumption is not traced to orders. Incomplete orders are discovered only at dispatch."],
    ["Target users", "Workshop supervisor (approves dispatch), QC inspector (records checks), production coordinator (updates stages and materials). "
     "Users are typically non-technical and on a phone or shared PC."],
    ["Expected benefits", "Fewer defective dispatches; an always-current view of what is blocking each order; a traceable audit log; "
     "material stock visibility; updates in natural language without learning a form-based system."],
    ["Boundaries (in scope)", "Orders, stage progression, QC recording, material usage and stock, incomplete/at-risk flagging, dispatch with approval (simulated courier)."],
    ["Out of scope (Phase I)", "Payments and invoicing, real courier/SMS integration, authentication and roles, images, multilingual input, document retrieval (Phase II)."],
    ["Data", "Fully synthetic: 4 craft types, 20 stage templates, 12 materials, 5 demo orders. Customer references are opaque codes (CUST-xx); no personal data."],
], widths=[4, 12.5])

doc.add_heading("1.1 Measurable objectives", 2)
table(["ID", "Objective", "Target", "Phase I result"], [
    ["O1", "Intent accuracy on unseen utterances (hold-out set)", ">= 85%", f"{nlu_eval['accuracy']:.0%} (n={nlu_eval['n_holdout']}), macro-F1 {nlu_eval['macro_f1']}"],
    ["O2", "Rule-violating actions blocked with a stated reason", "100% of rule tests", "100% (R1-R8 tests pass)"],
    ["O3", "No false success: every action reports its true execution status", "0 false claims", "0 in tests and transcripts"],
    ["O4", "Context reuse: order not re-asked in follow-up turns", "All multi-turn tests", "Pass (MT1-MT4)"],
    ["O5", "Graceful handling of invalid / unavailable / incomplete input", "No crash; clear recovery path", "Pass (N1-N10)"],
    ["O6", "Interactive responsiveness", "< 200 ms per turn (CPU)", f"NLU median {nlu_eval['parse_latency_ms']['median']} ms; p95 {nlu_eval['parse_latency_ms']['p95']} ms"],
], widths=[1.2, 7, 3.3, 5])

doc.add_heading("1.2 Functional requirements", 2)
table(["ID", "Requirement"], [
    ["FR1", "Report an order's status: stages done/pending, QC result per checkpoint, materials used, outstanding items, days to due date."],
    ["FR2", "Create an order by collecting craft, quantity and due date across turns, then confirming before writing."],
    ["FR3", "Mark a stage done only if all earlier stages are done and their checkpoints passed (R1, R2)."],
    ["FR4", "Record pass/fail QC results with notes. A fail moves the order to rework_required; a later pass clears it (R3)."],
    ["FR5", "Log material usage against an order, validating craft compatibility and stock; warn at reorder level (R4)."],
    ["FR6", "List orders with missing stages or QC, failed QC first, then by due date, with at-risk flags."],
    ["FR7", "Dispatch only fully complete orders (R5), via a two-step approval; courier booking is simulated and labelled so."],
    ["FR8", "Keep conversation context (active order, open task, pending confirmation) and persist it across restarts."],
    ["FR9", "Ask targeted clarification questions for missing or ambiguous information; decline out-of-scope requests."],
    ["FR10", "Write every attempted action to an audit log with its execution status."],
], widths=[1.4, 15.1])

# ======================================================================= 2 use cases
doc.add_heading("2. Use cases", 1)
para("Five distinct conversational scenarios. Each was executed end-to-end; full transcripts are in Section 6 and evidence/transcripts/.")
table(["ID", "Scenario", "Example user input", "Expected behaviour / output", "Success criteria"], [
    ["UC1", "Check status and find blockers", "\"what is the status of ORD-1002\" -> \"mark warping done for it\"",
     "Checklist showing 2/5 stages and missing colour-fastness QC. Warping attempt refused with rule R2 reason.", "Correct stage/QC state; stage NOT marked; reason names the missing checkpoint."],
    ["UC2", "Record QC and advance production", "\"colour fastness test passed\" -> \"mark the next stage done\"",
     "QC saved; next stage (Warping) resolved automatically and marked done; ORD-1002 reused from context.", "SUCCESS statuses; DB updated; order never re-asked."],
    ["UC3", "Create an order (slot filling)", "\"I want to create an order\" -> \"dhokra\" -> \"8\" -> \"15 jan\" -> \"yes\"",
     "One question per missing slot, summary confirmation, ORD-1006 created with the craft's stage template.", "No slot asked twice; order written only after yes."],
    ["UC4", "Log material usage", "\"log material for this order\" -> \"zari thread\" -> \"4\"",
     "Lists approved materials; asks amount in correct unit; deducts stock; low-stock warning; over-draw refused.", "Stock arithmetic correct; incompatible/insufficient usage FAILED with reason."],
    ["UC5", "Flag incomplete orders and dispatch", "\"which orders have missing steps\" -> \"dispatch ORD-1003\" -> \"yes\"",
     "Failed-QC order first with tags; incomplete order cannot dispatch; complete order goes PENDING_APPROVAL then SIMULATED.", "Correct ordering; status labels accurate; no claim of real shipment."],
], widths=[1.1, 2.6, 3.9, 5, 3.9], size=8.5)

# ======================================================================= 3 NFR
doc.add_heading("3. Non-functional requirements", 1)
bullets([
    ("Reproducibility: ", "a fixed reference date (CRAFTTRACK_TODAY), a deterministic classifier (random_state=42) and a seeded synthetic DB give identical transcripts on every run."),
    ("Safety and honesty: ", "state-changing actions are validated before execution; failures change nothing; external effects are labelled SIMULATED."),
    ("Robustness: ", "empty, over-long (>500 chars) and gibberish input are handled; a top-level guard converts unexpected exceptions to a FAILED reply without crashing."),
    ("Privacy: ", "no credentials or personal data; .env.example contains only non-secret settings."),
    ("Portability: ", "pure Python, CPU only, no network calls; runs on BITS Prayogshala through either the Streamlit UI or the CLI."),
])

# ======================================================================= 4 architecture
page_break()
doc.add_heading("4. Architecture and design", 1)
doc.add_heading("4.1 High-level and component architecture", 2)
figure(ROOT / "docs/diagrams/architecture.png", "Figure 1. High-level architecture. Colours mark module ownership (M1 green, M2 purple, M3 red, M4 yellow/blue).")
para("The system is layered. The presentation layer (Streamlit/CLI) only passes text to the dialogue manager. The dialogue "
     "manager owns conversation state and decides what to ask or do. NLU turns text into an intent and entities. The rules engine "
     "is read-only and explains why an action is or is not allowed. The tool layer is the only code that changes production data, "
     "and every call returns an explicit execution status. All SQL is in the repository module (db.py).")

doc.add_heading("4.2 User-to-response pipeline and data flow", 2)
figure(ROOT / "docs/diagrams/pipeline.png", "Figure 2. Processing of one user turn.", width=9)
table(["Step", "Component", "What happens"], [
    ["1 Pre-processing", "dialogue.handle", "Reject empty or >500-char input; strip whitespace; increment turn counter."],
    ["2 Understanding", "nlu.NLU.parse", "Mask ids/numbers -> TF-IDF features -> logistic regression -> intent + confidence (below 0.35 -> 'unclear'). Entities from regex, fuzzy matching against DB vocabulary, and date parser."],
    ["3-5 Dialogue policy", "DialogueManager._handle", "Resolve an open confirmation (yes/no), continue an open slot-filling frame, or open a new frame."],
    ["6 Context resolution", "_resolve_order / _resolve_stage", "Fill order from message or active order; map stage or checkpoint names to the order's craft-specific sequence number."],
    ["7 Validation", "rules.*", "Check R1-R8; on failure return reasons without touching data."],
    ["8 Execution", "tools.Tools", "Write to SQLite in a transaction; call simulated courier; append to action_log."],
    ["9 Generation", "nlg.*", "Template reply with status tag ([SUCCESS] etc.) and next-step hint."],
    ["10 Persistence", "db.save_session", "Store dialogue state JSON keyed by session id."],
], widths=[3, 4, 9.5])

doc.add_heading("4.3 Data model", 2)
figure(ROOT / "docs/diagrams/datamodel.png", "Figure 3. SQLite schema. Reference data (purple), production records (yellow), audit/session (blue).", width=16)
para("Stage templates are defined per craft and copied into order_stages when an order is created, so later template changes do not "
     "rewrite history. QC results are append-only; the latest result per stage is authoritative, which keeps the fail -> rework -> pass history. "
     "CHECK constraints (stock >= 0, qty > 0, result in pass/fail) provide a second line of defence below the rules engine.")

doc.add_heading("4.4 Dialogue state and context design", 2)
table(["State field", "Type", "Purpose"], [
    ["active_order", "str | null", "Order in focus. Set when the user names an existing order or one is created; reused for 'it', 'that order', or any order-scoped request without an id."],
    ["pending", "{intent, slots, asked}", "Open task frame waiting for missing slots. 'asked' records which slot the last question targeted, so bare answers like '6' or 'ORD-1002' fill it."],
    ["awaiting_confirmation", "{action, params}", "Action proposed by the bot (create order, proposed next stage, dispatch approval). Only 'yes' executes it."],
    ["failed_clarifications", "int", "After two unusable answers the task is dropped (nothing changed) to avoid loops."],
    ["history", "list (last 10)", "Turn log for UI and debugging."],
], widths=[3.7, 3.3, 9.5])
para("Topic switching: if a frame is open and the user makes a confident (>= 0.6) request for a different task that does not answer the "
     "open question, the frame is dropped and the new request handled. A short message that answers the open question (e.g. a bare order id) "
     "continues the frame.")

doc.add_heading("4.5 Module interfaces", 2)
table(["Module (owner)", "Public interface", "Input -> output"], [
    ["nlu.py (M1)", "NLU(conn).parse(text)", "str -> NLUResult(intent, confidence, ranking[top-3], entities{order_id, craft_code, stage, checkpoint, material, quantity, due_date, qc_result, notes, customer_ref, reference})"],
    ["db.py / seed.py (M2)", "connect, init_schema, insert_order, order_stages, mark_stage_done, insert_qc, latest_qc, record_material_usage, log_action, save_session, load_session; seed.seed(conn)", "sqlite3.Connection + params -> rows / ids"],
    ["rules.py (M3)", "order_progress, check_complete_stage, check_qc, check_material, check_dispatch, validate_new_order, find_incomplete_orders, derive_status", "order id / params -> RuleResult(ok, reasons, data) (no side effects)"],
    ["tools.py (M3)", "Tools.create_order, complete_stage, record_qc, log_material, request_dispatch, approve_dispatch, reject_dispatch", "params -> ActionResult(action, status: SUCCESS | SIMULATED | FAILED | PENDING_APPROVAL, message, reasons, data)"],
    ["dialogue.py / nlg.py (M4)", "DialogueManager(conn, session_id).handle(text), reset()", "str -> Reply(text, intent, confidence, statuses, context_used, state)"],
    ["app.py / cli.py (M4)", "streamlit run app.py / python cli.py", "user interaction"],
], widths=[3.3, 6.5, 6.7], size=8.5)

doc.add_heading("4.6 Technology decisions", 2)
table(["Decision", "Choice", "Alternatives considered", "Justification / trade-off"], [
    ["Intent recognition", "TF-IDF (word 1-2 + char 2-5 grams) + logistic regression", "Rasa NLU; fine-tuned BERT; LLM prompting",
     "Closed, small domain vocabulary; trains in ~0.1 s on CPU; deterministic and explainable; char n-grams tolerate typos. Trade-off: needs example utterances for new intents and generalises less than an LLM."],
    ["Entity extraction", "Regex + fuzzy match (difflib) against live DB vocabulary", "spaCy NER; LLM extraction",
     "Entities are ids, codes and a known catalogue; matching against the DB means new materials/stages are recognised without retraining."],
    ["Dialogue management", "Hand-written frame-based policy with explicit state", "Rasa Core; LangChain agent",
     "Every action has preconditions and must be auditable; explicit state makes context use testable. Trade-off: more code per new intent."],
    ["Response generation", "Templates with status tags", "LLM generation",
     "Guarantees the reply matches the actual tool result (no hallucinated success). LLM paraphrasing considered for Phase II."],
    ["Storage", "SQLite (stdlib)", "PostgreSQL; JSON files",
     "Zero setup, transactional, enforces constraints; sufficient for one workshop. Trade-off: single-writer."],
    ["UI", "Streamlit + CLI", "Flask/React; Gradio",
     "Recommended stack for Group 68; chat widgets built in; CLI fallback for terminals without a browser port."],
], widths=[2.6, 3.4, 3.2, 7.3], size=8.5)

doc.add_heading("4.7 Evaluation metrics and why they fit", 2)
bullets([
    ("Intent accuracy and macro-F1 on a hold-out set: ", "wrong intent recognition is the main source of wrong actions; macro-F1 stops frequent intents hiding weak ones."),
    ("Task success rate per scenario: ", "a conversation succeeds only if the database ends in the expected state and the reply reports it correctly. This is checked by assertions on DB state, not only on reply text."),
    ("False-success count: ", "the most harmful failure in this domain is claiming a QC or dispatch happened when it did not. Target is zero."),
    ("Clarification and context metrics: ", "turns needed to complete UC3; the order is never re-asked after it is known (MT1, MT2)."),
    ("Latency: ", "median and p95 NLU parse time over 150 calls (5 repeats x 30 utterances), timed with time.perf_counter on CPU."),
])

# ======================================================================= 5 implementation
page_break()
doc.add_heading("5. Source-code implementation", 1)
doc.add_heading("5.1 Repository structure and startup", 2)
code("""group68-crafttrack/
  app.py  cli.py  README.md  requirements.txt  .env.example  CONTRIBUTIONS.md  STREAM_LINK.txt
  src/crafttrack/  config.py db.py seed.py      (M2)   nlu.py data/intents.json (M1)
                   rules.py tools.py            (M3)   dialogue.py nlg.py       (M4)
  tests/   test_nlu.py  test_rules_tools.py  test_dialogue.py  data/nlu_holdout.json
  scripts/ run_scenarios.py  evaluate_nlu.py
  evidence/ transcripts/ screenshots/ pytest_output.txt nlu_eval.json scenario_results.json
  docs/    diagrams/ AI_ASSISTANCE.md        report/""")
code("""pip install -r requirements.txt
export PYTHONPATH=src CRAFTTRACK_TODAY=2026-12-10
python -m crafttrack.seed          # build demo DB
streamlit run app.py               # chat UI  (or: python cli.py --reset-db)
python -m pytest -v                # 54 tests
python scripts/run_scenarios.py    # regenerate transcripts""")

doc.add_heading("5.2 Key implementation details", 2)
para("Rule check before any write (rules.py). Validation is separate from execution, so the assistant can explain a block before attempting anything:", bold_lead="M3 - ")
code("""def check_complete_stage(conn, order_id, seq):
    ...
    for prev in p["stages"]:
        if prev["seq"] >= seq: break
        if prev["status"] != "done":
            reasons.append(f"Earlier stage '{prev['stage']}' is not done yet (R1).")
        elif prev["checkpoint"] and prev["qc"] != "pass":
            reasons.append(f"Quality checkpoint '{prev['checkpoint']}' after '{prev['stage']}' has ... (R2).")
    return RuleResult(not reasons, reasons, {...})""")
para("Explicit execution status (tools.py). Dispatch has two steps and the external courier is simulated; if it is unavailable, the order is rolled back and the reply says NOT completed:", bold_lead="M3 - ")
code("""class ActionStatus(str, Enum):
    SUCCESS = "SUCCESS"; SIMULATED = "SIMULATED"; FAILED = "FAILED"; PENDING_APPROVAL = "PENDING_APPROVAL"

def approve_dispatch(self, order_id):
    try:
        booking = self._courier_book(order_id)
    except ToolUnavailableError as exc:
        db.set_order_status(self.conn, order_id, "ready_for_dispatch")      # roll back
        return self._finish(ActionResult(..., ActionStatus.FAILED, f"Dispatch of {order_id} was NOT completed.", ...))
    return self._finish(ActionResult(..., ActionStatus.SIMULATED, "... (no real shipment was created)."))""")
para("Masking before classification (nlu.py). Order ids, customer codes and numbers are replaced with placeholders so the classifier learns the request pattern, not the specific id:", bold_lead="M1 - ")
code("""def _mask(text):
    t = ORDER_RE.sub(" ordref ", text.lower()); t = CUSTOMER_RE.sub(" custref ", t)
    return re.sub(r"\\d+(\\.\\d+)?", " num ", t)
Pipeline([("features", FeatureUnion([("word", TfidfVectorizer(ngram_range=(1,2))),
                                     ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2,5)))])),
          ("clf", LogisticRegression(C=12.0, random_state=42))])""")
para("Context resolution (dialogue.py). When a request needs an order and none is given, the active order is reused and the reply says so:", bold_lead="M4 - ")
code("""if "order_id" not in s and "order_id" in REQUIRED[intent] and self.state["active_order"]:
    s["order_id"] = self.state["active_order"]; frame["context_used"] = True
# reply prefix: "(Using ORD-1002 from earlier in our conversation.)\"""")
para("Atomic order creation (db.py). The order row and its copied stage template are written in one transaction:", bold_lead="M2 - ")
code("""with conn:
    conn.execute("INSERT INTO orders ...", (...))
    for t in stage_templates(conn, craft_code):
        conn.execute("INSERT INTO order_stages (order_id, seq, stage_name) VALUES (?, ?, ?)", ...)""")

doc.add_heading("5.3 Application screenshots", 2)
para("Screenshots from the Streamlit UI (local development run). "
     "The sidebar shows live dialogue state; the right panel shows orders, the audit log and stock.")
for f, cap in [("01_uc2_context_multiturn.png", "Figure 4. UC2: QC recorded and next stage completed with the order carried over from context."),
               ("03_uc5_dispatch_approval.png", "Figure 5. UC5: blocked dispatch (FAILED), approval step (PENDING_APPROVAL) and simulated courier booking (SIMULATED)."),
               ("02_uc3_create_order.png", "Figure 6. UC3: order creation through slot filling and confirmation."),
               ("04_negative_inputs.png", "Figure 7. Negative inputs: ambiguous request, incompatible material, out-of-scope question.")]:
    figure(EV / "screenshots" / f, cap, width=15)
para("Execution on BITS Prayogshala (GPU Lab JupyterLab session, 10-12-2026). The browser address bar shows the lab session host.")
for f, cap in [("prayogshala_1_pytest.png", "Figure 8. Prayogshala: repository cloned, dependencies installed, Python 3.12.3, 51 tests passed (state on 10-12-2026)."),
               ("prayogshala_2_nlu_eval.png", "Figure 9. Prayogshala: NLU hold-out evaluation, accuracy 0.957, macro-F1 0.967 on 46 sentences."),
               ("prayogshala_3_cli_chat.png", "Figure 10. Prayogshala: CLI conversation with context carried across turns and explicit SUCCESS statuses.")]:
    figure(EV / "screenshots" / f, cap, width=16)

# ======================================================================= 7 transcripts
page_break()
doc.add_heading("6. Conversation transcripts (five use cases)", 1)
para("Generated by scripts/run_scenarios.py on a freshly seeded database (reference date 2026-12-10). Each bot turn shows the "
     "detected intent, confidence, whether context was reused, and the execution status. Long status listings are shown in full.")


def transcript(sid):
    s = scen[sid]
    doc.add_heading(f"{sid}: {s['title']}", 2)
    para(s["expect"], bold_lead="Expected: ")
    for t in s["turns"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run("User: "); r.bold = True; r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
        p.add_run(t["user"] or "(empty input)")
        meta = f"   [intent: {t['intent']} {t['confidence']:.2f}"
        if t["context_used"]:
            meta += " | context reused"
        if t["statuses"]:
            meta += " | status: " + ", ".join(t["statuses"])
        meta += "]"
        m = p.add_run(meta); m.font.size = Pt(8); m.italic = True; m.font.color.rgb = RGBColor(0x70, 0x70, 0x70)
        code(t["bot"], size=8)


for sid in ("UC1", "UC2", "UC3", "UC4", "UC5"):
    transcript(sid)

# ======================================================================= 8 tests
page_break()
doc.add_heading("7. Testing and results", 1)
doc.add_heading("7.1 Test environment and reproducibility", 2)
table(["Item", "Value"], [
    ["Python / OS", "Python 3.13.18, Linux x86-64, CPU only (no GPU, no network calls)"],
    ["Libraries", "scikit-learn 1.9.1, streamlit 1.68.0, pandas 3.0.5, pytest 9.1.1 (minimum versions in requirements.txt)"],
    ["Model", f"TF-IDF + LogisticRegression(C=12, random_state=42), trained at start-up on {nlu_eval['n_train']} utterances (15 intents); no quantisation/batching (classical model, single request per turn)"],
    ["Reference date", "CRAFTTRACK_TODAY=2026-12-10 (makes due-date calculations repeatable)"],
    ["Workload", f"54 pytest cases; 10 scripted conversations (38 turns); {nlu_eval['n_holdout']}-utterance NLU hold-out set (incl. 16 Hinglish/informal), 5 repeats for latency"],
    ["Commands", "python -m pytest -v;  python scripts/run_scenarios.py;  python scripts/evaluate_nlu.py"],
    ["Prayogshala run", "BITS Prayogshala GPU Lab session, 10-12-2026: Python 3.12.3, pytest 9.2.0 -> 51 passed (state at that date, before the R8/order-history/plural commits); NLU accuracy 0.957 on 46 hold-out sentences; CLI chat verified. Workload is CPU-only, so the GPU was not used. Screenshots: Figures 8-10, evidence/screenshots/prayogshala_*.png"],
], widths=[3.5, 13])

doc.add_heading("7.2 Scenario and functional tests", 2)
para("All tests assert on database state as well as reply text. Actual results are from evidence/pytest_output.txt (54 passed) and the scenario transcripts.")
table(["ID", "Type", "Test", "Expected", "Actual", "Result"], [
    ["S1", "Scenario", "Status of ORD-1002", "2/5 stages; colour-fastness QC missing", "As expected", "Pass"],
    ["S2", "Scenario", "Mark Warping before QC", "FAILED citing R2; stage unchanged", "FAILED; stage pending", "Pass"],
    ["S3", "Scenario", "Create order via 5 turns", "Asks craft, qty, date; confirms; ORD-1006 qty 6", "ORD-1006 created", "Pass"],
    ["S4", "Scenario", "Record colour-fastness pass", "SUCCESS; next stage Warping", "As expected", "Pass"],
    ["S5", "Scenario", "Which orders have missing steps", "ORD-1004 (QC failed) listed before ORD-1002", "As expected", "Pass"],
    ["S6", "Scenario", "Dispatch ORD-1003 + yes", "PENDING_APPROVAL then SIMULATED", "As expected", "Pass"],
    ["MT1", "Multi-turn", "Status 1002 -> QC passed -> next stage -> log yarn", "ORD-1002 reused in 3 turns, never re-asked", "context_used = True x3", "Pass"],
    ["MT2", "Multi-turn", "\"new order for 4 madhubani paintings\" -> \"next week\"", "Only due date asked; craft and qty kept", "As expected", "Pass"],
    ["MT3", "Multi-turn", "Restart dialogue manager, then \"mark it done\"", "Active order restored from SQLite", "Proposes Painting for ORD-1001", "Pass"],
    ["MT4", "Multi-turn", "\"mark it done\" -> \"no\"", "Proposal declined; nothing changed", "Stage still pending", "Pass"],
    ["R8", "Rule", "Log material on ORD-1004 (rework_required)", "FAILED citing R8; allowed again after passing re-inspection", "As expected", "Pass"],
    ["DB1", "Data", "order_history(ORD-1004)", "4 stages + 2 QC, in time order, failure note included", "As expected", "Pass"],
], widths=[1.1, 1.9, 4.4, 4.2, 3.4, 1.2], size=8)

doc.add_heading("7.3 Negative and edge-input tests", 2)
table(["ID", "Input / condition", "Expected", "Actual", "Result"], [
    ["N1", "Unknown order ORD-1099", "Not found + list of real ids + ask again", "As expected; bare 'ORD-1002' continues the task", "Pass"],
    ["N2", "Brass scrap for a saree order", "FAILED, R4, lists allowed materials", "As expected", "Pass"],
    ["N3", "Courier unavailable (CRAFTTRACK_SIMULATE_OUTAGE=courier)", "FAILED 'NOT completed'; rolled back; no SIMULATED claim", "As expected", "Pass"],
    ["N4", "Empty, 600-char, gibberish, out-of-scope input", "Handled without crash; clarify or decline", "As expected", "Pass"],
    ["N5", "\"mark it done\" with no context", "Asks which order", "As expected", "Pass"],
    ["N6", "Invalid stage (glazing for a saree)", "Explains, lists valid stages", "As expected", "Pass"],
    ["N7", "Past due date 2026-11-01", "Rejected at once and re-asked; other slots kept", "As expected", "Pass"],
    ["N8", "\"cancel\" mid slot-filling", "Frame cleared, nothing written", "As expected", "Pass"],
    ["N9", "Two unusable answers in a row", "Task dropped after 2nd, nothing changed", "As expected", "Pass"],
    ["N10", "Stock reply after logging 1 spool", "\"4 spools\" (countable units pluralised, kg/ml not)", "As expected", "Pass"],
], widths=[1.1, 4.7, 4.8, 4.2, 1.3], size=8)

doc.add_heading("7.4 Conversational quality evaluation", 2)
table(["Criterion", "How it is handled", "Evidence"], [
    ["Ambiguous requests", "Low confidence (< 0.35) triggers a clarification offering the top-ranked plausible tasks; 'mark it done' without context asks for the order; with context, the bot proposes the next stage and waits for yes/no.", "N3/N5, MT4, transcript N3"],
    ["Appropriate clarification questions", "One question at a time for the first missing slot, always listing valid options (crafts, stages, approved materials, units).", "UC3, UC4"],
    ["Context retention", "active_order, open frame and pending confirmation persist per session in SQLite.", "UC2, MT1, MT3"],
    ["No re-asking for supplied information", "Slots from earlier turns are kept; only missing ones are asked; a rejected value (past date) is re-asked alone.", "MT2, N7"],
    ["Cannot fulfil a request", "Out-of-scope declined with scope statement; rule-blocked actions return FAILED with the exact rule and reason.", "N2, N4, UC1"],
    ["Honest action reporting", "Status tag on every action reply; audit log records the same status.", "S6, N3, action_log"],
], widths=[3.7, 8.8, 4], size=8.5)

doc.add_heading("7.5 NLU evaluation", 2)
table(["Metric", "Value"], [
    ["Training utterances / intents", f"{nlu_eval['n_train']} / 15 (incl. out_of_scope)"],
    ["Hold-out utterances", f"{nlu_eval['n_holdout']} (phrasings not in the training data)"],
    ["Accuracy / macro-F1", f"{nlu_eval['accuracy']:.3f} / {nlu_eval['macro_f1']:.3f}"],
    ["Training time", f"{nlu_eval['train_time_ms']} ms"],
    ["Parse latency (intent + entities)", f"median {nlu_eval['parse_latency_ms']['median']} ms, p95 {nlu_eval['parse_latency_ms']['p95']} ms over {nlu_eval['parse_latency_ms']['runs']} calls"],
], widths=[6, 10.5])
para("The hold-out result is encouraging but the set is small and was written by the team, so it overstates real-world accuracy. "
     "Phase II will add a larger, independently written test set and confusion-matrix analysis.")

# ======================================================================= 9 limitations
doc.add_heading("8. Limitations and known constraints", 1)
bullets([
    "Intent model trained on 217 synthetic utterances (incl. 31 Hinglish); 2 of 46 hold-out sentences are still misclassified ('saare orders dikhao', 'QC pass ho gaya'), and other unusual phrasing may be too (then a clarification is asked, never a wrong write without a rule check).",
    "Only one order in focus at a time; a sentence that mentions two orders ('move 1002 like 1001') is not resolved.",
    "Supervisor approval is a yes in the same chat; there is no authentication or role separation yet.",
    "Courier booking and notifications are simulated; no customer communication.",
    "Fuzzy matching can confuse similar short words (e.g. 'frame' as a stage alias vs. material); checkpoint names take precedence in QC requests to reduce this.",
    "Template responses are accurate but less natural than generated text.",
    "SQLite single-writer model is adequate for one workshop, not for many concurrent users.",
])
doc.add_heading("Known defects / observations", 2)
bullets([
    "A bare number reply is accepted as quantity only when the bot has just asked for a quantity.",
])

doc.add_heading("9. Planned Phase II extension", 1)
para("Following Appendix A for Group 68: (1) retrieval over craft-process and QC guideline documents with cited passages (RAG), used to "
     "answer 'how' questions and explain failed checks; (2) production-time analytics per stage and craft; (3) richer material tracking "
     "with reorder suggestions; (4) customer-status communication tools with approval before any message is sent; (5) an optional LLM for "
     "paraphrasing and fallback understanding, kept behind the same rule and status layer.")

# ======================================================================= 10 contributions
doc.add_heading("10. Individual contribution matrix", 1)
table(["Member", "Reg. No.", "Technical contribution", "Video timestamp", "Demonstrated component", "Repository evidence"], [
    ["1 Pratyush Praveen", "2025AB05252", "NLU: nlu.py, intents.json, test_nlu.py, evaluate_nlu.py", "[mm:ss-mm:ss]", "Evaluation script; entity extraction on typos/dates; Hinglish handling", "e14690b, 7e13848 (author: Pratyush)"],
    ["2 NAIB MOHAMMED ADIL", "2025AB05321", "Data layer: db.py, seed.py, config.py, data model", "[mm:ss-mm:ss]", "Seeding, schema, session persistence across restart", "4df09c7 - order_history; implemented by Pratyush (AI-assisted), module explained by Adil"],
    ["3 Karthick S", "2025AA05226", "Rules R1-R8 and tools: rules.py, tools.py, test_rules_tools.py", "[mm:ss-mm:ss]", "Blocked stage, QC rework, courier outage", "d51373b - rule R8; implemented by Pratyush (AI-assisted), module explained by Karthick"],
    ["4 LAD Tejas Kishore Veena", "2025AA05206", "Dialogue manager, NLG, UI: dialogue.py, nlg.py, app.py, cli.py, test_dialogue.py", "[mm:ss-mm:ss]", "Multi-turn context, slot filling, UI walkthrough", "6156197 - plurals + UI buttons; implemented by Pratyush (AI-assisted), module explained by Tejas"],
], widths=[2, 1.6, 4.6, 2.2, 3.4, 2.7], size=8)
para("All repository commits were made from Pratyush Praveen's account. The commits for modules 2-4 were implemented by Pratyush with AI assistance and are labelled with the module owner in the commit message; Adil, Karthick and Tejas each explain and run their module in the video. Technical challenges per member: see CONTRIBUTIONS.md.")
table(["Link", "URL"], [["GitHub repository (tag assignment-1)", "https://github.com/hitman449/Conversational_AI_Assignment_1/tree/assignment-1"], ["Microsoft Stream video", "[URL]"]], widths=[6, 10.5])

doc.add_heading("Individual contribution declaration", 2)
para("We declare that the identified contributions are accurate, code and evaluation evidence are authentic, AI assistance is disclosed, "
     "and every member can explain and reproduce their own work.")
table(["Member", "Registration No.", "Owned source files / tasks", "Commit IDs / evidence", "Signature / date"],
      [["Pratyush Praveen", "2025AB05252", "NLU: nlu.py, intents.json, test_nlu.py", "e14690b, 7e13848", ""],
       ["NAIB MOHAMMED ADIL", "2025AB05321", "Data: db.py, seed.py, config.py", "4df09c7 (committed by Pratyush)", ""],
       ["Karthick S", "2025AA05226", "Rules/tools: rules.py, tools.py", "d51373b (committed by Pratyush)", ""],
       ["LAD Tejas Kishore Veena", "2025AA05206", "Dialogue/UI: dialogue.py, nlg.py, app.py, cli.py", "6156197 (committed by Pratyush)", ""]], widths=[1.5, 3, 5, 3.5, 3.5])

doc.add_heading("11. AI assistance disclosure", 1)
para("Claude (Anthropic) was used to generate an initial scaffold of the code, tests, diagrams and a draft of this report "
     "(details in docs/AI_ASSISTANCE.md). Follow-up changes were also drafted with Claude: the Hinglish NLU extension (e14690b, reviewed and run by Pratyush), "
     "and the order_history query (4df09c7), rule R8 (d51373b) and unit pluralisation / UI buttons (6156197), which Pratyush committed for modules 2-4. "
     "Each module owner explains and runs their module in the video.")

doc.add_heading("References", 1)
for ref in [
    "Course handout, Conversational AI (S1-26_AIMLCZG521), BITS Pilani WILP, lectures L1-L8.",
    "D. Jurafsky and J. H. Martin, Speech and Language Processing, 3rd ed. draft, ch. 15 'Chatbots and Dialogue Systems' (frame-based dialogue, slot filling).",
    "F. Pedregosa et al., 'Scikit-learn: Machine Learning in Python', JMLR 12, pp. 2825-2830, 2011.",
    "Streamlit documentation, chat elements (st.chat_message, st.chat_input), https://docs.streamlit.io",
    "SQLite documentation, 'CREATE TABLE' constraints and transactions, https://www.sqlite.org/lang.html",
    "Python Software Foundation, difflib.SequenceMatcher, https://docs.python.org/3/library/difflib.html",
]:
    doc.add_paragraph(ref, style="List Number")

# ======================================================================= appendix
page_break()
doc.add_heading("Appendix A. Negative and edge-case transcripts", 1)
for sid in ("N1", "N2", "N3", "N4", "N5"):
    transcript(sid)

doc.save(OUT)
print("wrote", OUT)
