# AI log

## Tools used

- **Claude Code** (VS Code extension, model Claude Opus 5.5) for planning, writing most of the code, running
  benchmarks and evals, and drafting the documents. I reviewed every diff in VS Code's Source Control view and made
  all git commits myself.
- No AI tool is used at run time except the local open-weight models described in MODELS.md.

## Key prompts (paraphrased from the session)

1. "Read ASSESSMENT.md, README.md, FAQ.md; tell me what they expect, which files and tasks" → task breakdown + plan.
2. "Give me the next 10 minutes of work as manual commands, and how to track time" → git/time-tracking setup
   (`tstart`/`tstop`/`tsum` writing `.timelog`).
3. "Start models" → install Ollama, benchmark qwen3 4b / 8b / 4b-instruct, tool-call checks (MODELS.md table).
4. "Start parser" → survey all 33 files first (scans, hidden sheets, form fields), then per-type parsers + report.
5. "Start agent" → hybrid retrieval, JSONL tracer, tool-loop QA with citation check.
6. "Look into the failure and tell me how to proceed" → eval trace analysis, qa-v2/v3 fixes.
7. "Let's complete the whole thing today" → task agent, UI, task scoring, docs.

## Where the AI was wrong or unhelpful, and how it was caught

| # | What the AI did | How it was caught | Fix |
|---|---|---|---|
| 1 | Claimed `contacts`/`attachments` in notice.json were Python-literal strings | Printing the raw JSON value showed real lists; its own debug print had str()-ed them | Corrected; parser accepts both |
| 2 | Garble detector (common-word ratio) missed a font with +3 shifted encoding ("'XH WR WKH" = "Due to the") | OCR spot check flagged 30% text/OCR overlap on that page | Added no-vowel-token ratio; page re-read by OCR |
| 3 | Spreadsheet header detection picked a merged title row (every column "Period: Option Base...") | Reading sample row chunks | Count distinct values per row |
| 4 | Per-file result cap made most BOM rows unreachable (E7 line 1.10 not in top 40) and later hid E1's storage row | Debugging ranks for a failing eval question | Exact-identifier ranking list; cap only for cross-solicitation search |
| 5 | Recommended `qwen3:4b` and `think=false` | Benchmark: 776 tokens/74 s despite the flag (the tag is a thinking-only model) | Switched to `qwen3:4b-instruct` |
| 6 | First CPU-vs-GPU comparison was invalid | Numbers showed "GPU" runs at 100% CPU in `ollama ps` | Unload model between configurations; re-measured |
| 7 | Used `pkill -f <pattern>`, which matched and killed its own shell (exit 144) — twice | Tool exit code | Kill by PID list instead |
| 8 | Reported an eval as "failed" | Exit code came from `tee` writing to a missing directory; Python had finished | Check output before concluding; create log dirs |
| 9 | Task agent v1: model searched for 9 turns and recorded nothing; context compaction every turn broke Ollama's prompt cache (25 s → 250 s turns) | Reading the live trace | Record-only turns after 2 gathering turns; compact once per cycle |
| 10 | Task agent v2: let the model record many fields in one call; output hit max_tokens after 795 s and the server rejected the truncated JSON | Trace error step (500 "unexpected end of JSON") | ≤5 fields per call, short quotes, recover from cut-off calls |
| 12 | Task agent v4: the loop design let the model spend all 20 turns on intake fields, so FA460026Q0077 finished with 0 conflicts; a single client timeout ended the 7571TE26Q00072 run as "error" | First two batch results (completion line + trace) | task-v5: reserved issue phase + timeout retry; batch restarted, the v4 runs are kept in `runs/` |
| 13 | Repeated mistake 7: `pgrep -f batch.sh` inside a kill command matched its own shell again (exit 144) | Tool exit code | Look up PIDs with `ps`, then kill the numbers |
| 11 | Expected task answers were drafted by the AI | — | Marked `checked_by_human: false` until I verified each against the documents |

## What I decided myself

Which solicitations to hand-check, the time budget and cuts, running everything on my own laptop rather than a cloud
GPU, fixing the NVIDIA driver, and doing all git operations myself.
