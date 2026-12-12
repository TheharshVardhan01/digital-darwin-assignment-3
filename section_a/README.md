# Section A — Multi-agent loan KYC system with MCP (Kosh Finance)

An orchestrator and three sub-agents decide loan applications (approve / reject / escalate with reason codes K01–K07)
using three MCP servers that run over stdio.

## Install (Python 3.11)
```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env           # then fill in LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
```
Any OpenAI-compatible endpoint works. Locally I used Ollama: `ollama pull qwen2.5:3b`,
`LLM_BASE_URL=http://localhost:11434/v1`, `LLM_API_KEY=ollama`, `LLM_MODEL=qwen2.5:3b`.
If no LLM is configured, the system still runs in a deterministic fallback mode (described below).

## Run
```bash
python -m app.run --input data/eval_cases.jsonl --output out/
```
- `DATA_DB` (SQLite path) and `DOCS_DIR` (folder of `<doc_id>.txt`) are read from the environment or `.env`.
- Outputs: `out/results.jsonl` (one line per case: `case_id`, `status`, `final_answer`, `citations`),
  `out/traces/<case_id>.jsonl` (one step per line: `step, agent, event, tool, args, status, latency_ms`, plus
  `chosen_by`), and `out/notes/<case_id>.json`, which holds each case's shared agent notes for debugging.

## Test
```bash
make eval          # Windows without GNU make: mingw32-make eval, or run the two commands in the Makefile
make test          # 10 unit tests for the rules, name matching, masking and parsing
```
`make eval` runs the 20 cases in `data/eval_cases.jsonl` and writes `eval/results.json`.

| Metric | qwen2.5:3b (Ollama) | No LLM (fallback only) |
|---|---|---|
| answer_accuracy | 1.00 | 1.00 |
| correct_abstained (5 abstained or unclear cases) | 1.00 | 1.00 |
| subagent_accuracy | 1.00 | 1.00 |
| tool_choice_accuracy | 1.00 | 1.00 |
| citation_accuracy | 1.00 | 1.00 |
| LLM calls per case | 1–7 (limit 10) | 0 |

There are 20 cases. 15 are answered: one for each rule K01–K07, two with several codes (K03+K05 and K01+K03), and
6 approvals. The approvals include a name written with initials and a title, a rejection 91 days ago (just outside
the K02 window), an applicant ID that resolves to the one open case, and a request with no `as_of`. 2 are unclear
(no ID; an applicant with two open cases) and 3 that cannot be answered (CIBIL score, a case that does not exist,
an interest rate). These are my own cases, so a perfect score shows the pipeline is consistent; it does not prove
the system generalises. The weakest part on unseen data is document parsing (see Limitations).

## Architecture
```
cases.jsonl -> Orchestrator --plan--> (unclear? -> needs_clarification | unsupported? -> abstained)
                  | delegate {from,to,goal,inputs}            shared notes per case (dict)
                  +--> classifier_agent  -- doc_store: case_docs, doc_get_text (+product_get)
                  +--> extractor_agent   -- parses texts in notes (regex first, LLM for gaps)
                  +--> verifier_agent    -- case_db: case_get, applicant_get, case_history
                  |                         kyc_rules: required_docs, name_match_score, validate_id_format, evaluate_rules
                  +--> final: decision + reason codes + officer note (LLM, checked) + citations
```
- **MCP servers** (`servers/`, `mcp==2.3.0`, stdio): `doc_store`, `case_db`, `kyc_rules`. The app starts them as
  subprocesses and **discovers their tools at runtime** with `list_tools`.
- **Tool choice is not hard-coded.** Each sub-agent receives the tool schemas from its servers as OpenAI function
  specs, and the LLM decides which tools to call, with which arguments, and may make several calls at once.
  After at most 2 LLM rounds, a **schema-driven fallback** calls any tool on the agent's servers whose required
  arguments it can fill from the notes and that has not been called yet. Every trace line records `chosen_by`
  (`llm` or `fallback`). In the eval run, the LLM chose 77 of the 138 sub-agent tool calls and the fallback added
  61 (mostly `name_match_score`, which needs the extracted names).
- **Agent messages** are JSON `{from, to, goal, inputs}`. They are stored in the notes and logged as `delegate`
  events.

## Key design choices (and why)
1. **Rules are deterministic code, not LLM judgement.** K01–K07 live in `servers/rules.py` and are exposed through
   `kyc_rules.evaluate_rules`. Decisions are reproducible, unit-tested and explainable, and a weak or swapped model
   cannot change a rule. The LLM is used where language matters: understanding the request, choosing tools,
   classifying or extracting from documents the parser cannot handle, and writing the officer note.
2. **Cheap deterministic first, LLM for the rest.** Classification uses keyword scores (English and Hindi), and
   only unclear documents go to the LLM. Extraction uses labelled-line regexes, and the LLM fills only the fields
   still missing (prompt: "null if not present, never guess"). This keeps LLM calls to 1–7 per case.
3. **IDs are never invented.** Case and applicant IDs are taken only from the request text with a regex; the LLM's
   plan cannot add one. With no ID, or more than one open case, the status is `needs_clarification` with a question.
   Questions the data cannot answer (credit score, interest rate) or a case that does not exist give `abstained`.
4. **Aadhaar safety (K07).** `doc_store` masks every 12-digit number (`XXXX XXXX 1234`) before text leaves the
   server, and returns `unmasked_aadhaar_found`. Traces and results pass through the same mask again. A full
   number therefore never reaches the LLM, the trace or the output. It is flagged as Aadhaar when written 4-4-4 or
   placed after an Aadhaar keyword, so a 12-digit consumer number is masked but not flagged.
5. **Errors.** Every tool call is retried once and then raises `ToolFailed`, which gives `abstained` with a reason.
   If an LLM call fails or the budget is used up, the agent falls back, and a crash inside one case only abstains
   that case. LLM calls are capped at 10 per case in `app/infra.py`.
6. **Officer note.** It is written by the LLM and kept only if it mentions every reason code; otherwise a template
   built from the rule details is used. It is cut to 100 words.

## Interpretation choices
- All time windows count back from `as_of`; if `as_of` is missing, the current IST time is used. K02 uses
  60 days and K03 uses 90 days, inclusive.
- Monthly income is **net (take-home) pay** from the salary slip, or gross pay when net is absent.
  K05 means `income < 3 × emi_inr`.
- K04 compares the DOBs printed on the documents. K06 compares the applicant's DB name with the name on each
  document and fires if any score is below 0.85.
- Dates are read day-first (Indian format): `14/03/1991`, `14-03-1991`, `14.03.1991`, `12-Aug-1985` and ISO.
- `final_answer.extracted.name` and `dob` are taken from the ID card first, then the salary slip, then the
  address proof.
- For abstained or clarification answers, `final_answer.decision` is null and `abstain_reason` or
  `clarification_question` holds the text (also copied to `officer_note`).

## Data (`data/`, made up; rebuild with `python data_gen.py`)
- `kosh.db`: applicants 220, cases 350, products 3, documents 42, so **615 rows**. The tables and columns match the
  assignment exactly.
- `docs/D0001.txt … D0042.txt`: 42 documents (Aadhaar or PAN cards, electricity bills, bank statements, salary
  slips, gold valuation certificates). Many are in mixed Hindi and English, for example `वेतन पर्ची / Salary Slip`
  and `बैंक खाता विवरण`.
- `eval_cases.jsonl` (input format) and `eval_expected.jsonl` (expected status, decision, codes, agents, tools and
  citations).

## Limitations
- The regex parser is tuned to "Label: value" layouts. Other layouts depend on the LLM, and a 3B model can misread
  them, so a larger model would be safer on unseen data.
- Name matching is string-based (token and character similarity), so transliteration variants such as
  "Mohd." and "Mohammed" score lower.
