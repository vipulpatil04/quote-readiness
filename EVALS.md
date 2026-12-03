# Evals

One command per eval, each saving results with model, settings, prompt version, git commit and date under
`evals/results/<stamp>_<set>/` (`summary.md`, `summary.json`, `rows.jsonl`):

```bash
pytest -q tests/                 # parsing: 10 checks on hand-verified facts
python -m qr eval                # QA: evals/cases/qa_examples.jsonl through the same ask() the UI uses
python -m qr eval-task           # task: every task run scored against evals/cases/task_expected/<sol>.json,
                                 #       spread across repeated runs, completion table for all 8 solicitations
```

## What is measured and how it is scored

| Area | Cases | Scoring | Checked by |
|---|---|---|---|
| Parsing | 10 assertions (`tests/test_parse.py`): every chunk has origin, unique ids, no failed files, checksums; scanned PDF read by OCR; gibberish-font page replaced by OCR; spreadsheet header not on row 1 with CLIN attached to title; BOM quantity attached to line item; hidden columns/sheet flagged; form field value next to label; notice deadline | pass/fail | me, against the source files |
| Retrieval | inside QA: `source_recall` = share of expected source files among *verified* citations | 0-1 | — |
| QA answers | 10 cases (`qa_examples.jsonl`, from `examples/questions.json`): required facts (groups of acceptable strings), expected status (answered vs not found), forbidden strings, source files | correct = right status AND all fact groups AND nothing forbidden; deterministic, no judge model | answers provided by Better Direct; my case encodings are AI-drafted (`checked_by_human: false`) |
| Task | per solicitation with a hand-written expectation: 24 intake fields right / wrong / missing; expected conflicts & gaps found / missed; reported issues matching no expectation = raised wrongly | counts + accuracy, recall, precision | see table below |
| Stability | task repeated 3× on FA460026Q0077, same settings | spread of field accuracy and issue counts | — |
| Completion | all 8 task runs: status, steps, tool errors, repeated calls, time, tokens | table | — |

Why deterministic scoring: a 4 B judge model would itself need validation, and substring facts are transparent. The
cost: a correct paraphrase can score wrong (e.g. "18th of August"); acceptable alternatives are listed per case.

## Results

### QA (10 example questions, scope "all", qwen3-4b-instruct-16k, temp 0.2, Ollama on the laptop in MODELS.md)

| Version | Change | Accuracy | Status ok | Facts | Source recall | Mean s/question |
|---|---|---|---|---|---|---|
| qa-v1 (`evals/results/20261130-215838_qa_examples`) | baseline | **5/10** | 70% | 65% | 50% | 277 |
| qa-v2 (partial rerun of the 6 failing cases, `20261201-001351`) | forced JSON finalize; first search scoped to the named solicitation | E2 ✅, E3 ✅ (now a real not_found), E1 2/3 facts, E5/E6 still ❌ | | | | ~500 |
| qa-v3 | synonym table; per-file cap only across solicitations | RESULTS_QA_V3 | | | | |

Hand-checked QA cases are reported separately in each summary (`hand_checked` row); none are flagged yet.

### Task

TASK_RESULTS

### Spread across 3 repeated runs

TASK_SPREAD

### Completion of the eight task runs

TASK_COMPLETION

## A real case where the evals caught a problem

**qa-v1 → qa-v2: the agent often finished without an answer.** The first QA eval scored 5/10. Reading the traces of
the five failures (the step view shows this directly) showed that three of them were not retrieval or knowledge
failures at all: E2 found the 1:00 PM deadline and then wrote it as plain text instead of calling `final_answer`
(twice, so the loop gave up); E3 did the same, and only "passed" because the run ended with a decline — a pass for the
wrong reason; E1 found the right rows and ran out of its 8 turns. Fix: when the model replies without a tool call or
hits the step limit, the loop makes one JSON-mode call that must return `{answer, found, citations}` and runs it
through the same citation check (`qr/agent/loop.py::_finalize`). Re-running the failing cases: E2 passed with the
correct notice citation, E3 became a genuine `not_found`, E1 returned 2 of 3 facts. The same traces showed E6 was a
retrieval miss ("where do we send our quote" vs "Quotes must be submitted to"), which led to the synonym table (qa-v3).

Earlier, at the parsing stage, the OCR spot check caught a PDF page whose text layer was a shifted-font cipher
("'XH WR WKH" = "Due to the"), which the garble detector had passed (`bench/NOTES.md`).

## What the evals don't cover

- Only 10 QA cases, all from the examples; no adversarial or prompt-injection cases are scored.
- Task expectations exist for two solicitations only, drafted with AI help and then checked by me (flag per file).
- Substring scoring can't judge wording quality of draft questions, only whether the right issues were raised.
- No latency SLO is enforced; times are reported.
- The qwen3:8b model was not evaluated end-to-end (time budget).
- UI corrections (`evals/feedback/corrections.jsonl`) are saved but not yet turned into cases automatically.
