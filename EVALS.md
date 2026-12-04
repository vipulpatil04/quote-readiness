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
| qa-v3 | synonym table; per-file cap only across solicitations | not re-run: the task batch used all model time (one model job at a time on this laptop); retrieval fixes verified at search level only (E6 answer at rank 1, E1 storage row inside k=6) | | | | |

Hand-checked QA cases are reported separately in each summary (`hand_checked` row); none are flagged yet.

### Task

Latest scoring: `evals/results/<stamp>_task/summary.md` (`python -m qr eval-task`). Expectations are AI-drafted
(`checked_by_human: false`) unless the file says otherwise.

| solicitation | hand-checked | run | prompt | status | fields right/wrong/missing | field acc | issues found | missed | raised wrongly |
|---|---|---|---|---|---|---|---|---|---|
| FA460026Q0077 | yes | 20261203-124148-8b51a4 | task-v2 | error | 1/0/23 of 24 | 4% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261203-124605-d95918 | task-v2 | error | 1/0/23 of 24 | 4% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261203-143944-72e66b | task-v3 | error | 6/3/15 of 24 | 25% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261203-151708-251b60 | task-v4 | stopped_at_limit | 11/8/5 of 24 | 46% | - | G1, G2, G3, G4 | 2 |
| 7571TE26Q00072 | yes | 20261203-154308-b56946 | task-v4 | error | 6/10/8 of 24 | 25% | - | G1, G2 | 0 |
| FA460026Q0077 | yes | 20261203-163008-9ac085 | task-v5 | error | 10/0/14 of 24 | 42% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261204-164429-5d81b5 | task-v5 | stopped_at_limit | 4/2/18 of 24 | 17% | - | G1, G2, G3, G4 | 8 |

**Honest reading:** the task agent is the weak part of this submission. Field accuracy rose from 4% (task-v2) to 42-46%
(task-v4/v5) on FA460026Q0077 as the loop constraints were added, but no run has yet found an expected conflict or gap:
task-v4 spent every turn on fields (fixed in task-v5 by a reserved issue phase), and most runs ended on a model-server
timeout (300 s client timeout; a long tool-call generation at ~5 tok/s on this laptop, or a second job queued behind it).

The final task-v5 run (`20261204-164429-5d81b5`) shows the issue phase working mechanically (it now reports issues:
8 gaps) but not well: most of those gaps are fields it had not searched for ("set-aside not specified") — false gaps
— and the reserved turns cost field coverage (10/24 recorded, 17% right). Next steps, not done: let the issue phase
start when fields are complete rather than at a fixed turn, reject a gap whose field already has a value in the
package (search before accepting), and run on a faster server (`MODELS.md`), where 40+ turns cost minutes, not 30.

### Spread across 3 repeated runs

Not achieved with identical settings: three runs of FA460026Q0077 under one prompt version did not fit the time budget
(each run 17-28 min, several lost to timeouts and one to the laptop sleeping overnight). What exists is one
FA460026Q0077 run per prompt version (table above), which shows change across versions, not run-to-run variance.
`python -m qr task FA460026Q0077 --repeat 3` followed by `python -m qr eval-task` produces the spread table.

### Completion of the eight task runs

| solicitation | status | steps | tool errors | repeated calls | time s | tokens in/out | fields | conflicts | gaps | reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 140A2326Q0259 | error | 8 | 0 | 0 | 1060.3 | 4665/32 | 0/24 | 0 | 0 | model server error: APITimeoutError: Request timed out. |
| 7571TE26Q00072 | error | 30 | 0 | 0 | 1661.7 | 45479/1531 | 15/24 | 0 | 0 | model server error: APITimeoutError: Request timed out. |
| FA460026Q0077 | stopped_at_limit | 46 | 0 | 0 | 1858.4 | 91520/2500 | 10/24 | 0 | 8 | step limit 20 reached |

Only the solicitations listed above have task runs; the other runs were not reached before the deadline. Every run,
including failed and incomplete ones, is kept in `runs/<run_id>/` (trace, meta, partial result).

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
