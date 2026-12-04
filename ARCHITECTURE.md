# Architecture

## How it fits together

```
data/<sol>/{notice.json, attachments/*}        (never modified; checksums verified on every parse)
      │  python -m qr parse            qr/parse/   PDF · DOCX · XLSX · notice parsers, process pool
      ▼
parsed/chunks.jsonl  + parse_report.{json,md}    every chunk: solicitation, file, location, kind, method, text
      │  (same command)                qr/retrieve/index.py
      ▼
parsed/index/  BM25 + nomic-embed vectors + exact-identifier list, fused by reciprocal rank fusion
      │
      ├── qr/agent/qa.py      ask()       question → (rewrite) → scope resolution → search → tool loop → citation check
      ├── qr/agent/task.py    run_task()  model-planned tool loop that records intake fields / issues → JSON + PDF
      │        both use qr/agent/loop.py | tools.py | citations.py, qr/llm.py (OpenAI-compatible client), qr/trace.py
      ▼
runs/<run_id>/{trace.jsonl, meta.json, result.json, full/}     outputs/<sol>/{task.json, task.pdf}
      ▲
      ├── CLI      python -m qr ask | task | eval | ui        (qr/cli.py)
      ├── Evals    qr/evals/run.py (QA), qr/evals/task_score.py (task)  → evals/results/<stamp>/
      └── UI       qr/ui/app.py (Streamlit) → reads runs/, outputs/, evals/, parsed/
```

**Why this shape.** Parsing is the expensive, slow, deterministic part (OCR at ~1 s/page, embeddings at ~4 chunks/s on
this laptop), so it runs once and persists. Everything after it is cheap to re-run and is driven by a model that can
be swapped by configuration (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` in `.env`; any OpenAI-compatible server).
Chunks carry provenance from the start, so citations never have to be reconstructed: a citation is a `chunk_id` plus a
quote, and the citation check compares the quote with that chunk's text.

**Retrieval** is hybrid because the questions are: part numbers, CLINs and line numbers ("1.10", "0025") need exact
matching, paraphrases ("where do we send our quote" vs "Quotes must be submitted to") need embeddings or synonyms.
Three ranked lists (BM25 with a small explicit synonym table, vectors, exact identifiers) are fused with RRF. Each
result records which lists found it and its rank/score in each, which the step view shows.

## One code path for CLI, evals and UI

The UI (`qr/ui/app.py`) imports `qr.agent.qa.ask` and `qr.agent.task.run_task` — the same functions `qr/cli.py` calls
and `qr/evals/run.py` scores. There is no UI-specific retrieval, prompt or agent. Live step display uses the tracer's
`listeners` hook; everything the UI shows afterwards is read from `runs/<run_id>/trace.jsonl` and `result.json`, the same
files the evals and CLI write. How we make sure: the UI module contains no retrieval or model calls of its own (only
`index().get(chunk_id)` to display a cited chunk), and every answer shown carries its `run_id`, which opens the same
trace an eval row points to.

## Where the model is constrained, and why

The model (qwen3-4b-instruct, Q4, 4 B parameters, CPU+2 GB GPU) is good at choosing a next search, weak at long
structured outputs and at finishing. Constraints, each visible in the trace:

| Constraint | Where | Why (evidence) |
|---|---|---|
| Citation check: quote must appear in a chunk seen in this run; one retry, then decline | `citations.py`, QA + task | small models paraphrase quotes and invent chunk ids |
| Forced JSON finalize if the model answers in plain text or hits the step limit | `loop.py` | qa-v1 eval: E1/E2/E3 ended with no answer (3/10 cases) |
| First search scoped to the solicitation named in the question | `qa.py` | qa-v1: scope "all" crowded out the right package (E6) |
| Step limit (QA 8 turns, task 20), repeated identical calls not re-run | loops | turns cost 20-250 s here |
| Task: after 2 gathering turns without recording, only record tools are offered | `task.py` | task-v1 test: 9 turns of searching, 0 fields recorded |
| Task: progress line listing unrecorded fields after every tool result | `task.py` | checklist, not a plan: the model still chooses tools and order |
| Task: older tool results shortened once per gather→record cycle | `task.py` | 16k context; shortening every turn broke the server's prompt cache (25 s → 250 s turns) |
| A conflict needs two verified sides from different chunks | `task.py` | stops one-sided "conflicts" |
| Task: if no issue is recorded, the last 4 turns offer only record_issues/search_many/finish, with a reminder of what to compare and the verified sources so far; finish refused once while no issue is recorded | `task.py` (task-v5) | task-v4 runs spent every turn on fields: 0 conflicts on FA460026Q0077 |
| Task: ≤3 fields per record call, 600 output tokens, cut-off calls and timeouts retried (compact + short call) | `task.py` | task-v2/v3: 795 s calls cut off at the token cap; task-v4: one 300 s timeout ended the 7571TE26Q00072 run |

The model still plans: it chooses which notice fields to trust, what to search for, when to read neighbouring chunks,
what counts as a conflict and when it is done. Different packages produce different tool sequences (see `runs/`).

## What breaks first at 100× volume

1. **LLM throughput.** One local 4 B model serves ~5 tokens/s generation and ~100 tokens/s prompt processing; a task
   run is 10-30 minutes. 100× volume needs batched serving (vLLM) on real GPUs, and shorter prompts (cache-friendly
   prefixes, smaller tool results).
2. **Embedding the corpus**: 2 080 chunks took 8 minutes on CPU; 100× would need GPU embedding and incremental
   indexing (only new solicitations), not a full rebuild.
3. **The in-memory index**: BM25 is a Python loop over all chunks and vectors are a dense numpy matrix; at ~200 k
   chunks move to a real index (e.g. self-hosted Qdrant/pgvector + Tantivy/OpenSearch).
4. **OCR**: ~1 s/page per core is fine; it parallelises.
5. **Traces on disk** (one directory per run) need a database and retention once there are thousands of runs a day.

## Serving ~40 users on two 24 GB GPUs

- **Model:** a 7-8 B instruct model (e.g. Qwen3-8B / Llama-3.1-8B class) in AWQ/GPTQ 4-bit (~5 GB weights) or FP8,
  one replica per GPU with **vLLM** (continuous batching, paged KV cache, prefix caching for our long, shared system
  prompts). Two replicas behind a simple round-robin/least-load router; a third option is one 14 B model with tensor
  parallel 2 if eval scores justify it.
- **Batching:** continuous batching; cap concurrent sequences (~16-24 per GPU) so latency stays bounded; tasks are
  queued (background jobs) and interactive questions get priority.
- **What limits context:** KV-cache memory. 8 B with GQA at FP16 KV is ~0.13 MB/token, so 24 GB − 5 GB weights leaves
  ~19 GB ≈ 140 k tokens of KV per GPU shared by all concurrent requests → ~8-16 k tokens per request at 10-16 concurrent
  requests. FP8 KV doubles that.
- **Throughput expectation:** an 8 B 4-bit model on a 24 GB card (A10/L4/3090 class) gives ~40-80 tokens/s per stream
  and several hundred to ~1 000+ tokens/s aggregate with batching; prompt processing thousands of tokens/s. A QA turn
  (2-4 k prompt, 150 out) becomes ~2-4 s; a task run ~1-2 minutes. 40 reps asking a few questions a minute fits.

## What to monitor, and what pages someone

Monitor: per-run status mix (finished / forced / stopped_at_limit / error), citation verification rate, decline rate,
tool error rate, repeated-call rate, tokens and latency per step (p50/p95), model server queue depth and KV-cache
usage, GPU memory, parse report status counts on new data, eval scores per prompt/model version.

Page someone: model server down or error rate > 5% for 5 minutes; p95 question latency over its SLO; citation
verification rate dropping by > 10 points against the last release (a sign of a bad model swap or parsing change);
nightly eval task score below the release threshold; checksum mismatch on stored documents.

## What stops a document from instructing the agent

Documents are written by strangers. Defences, layered:
1. **Data is marked as data.** All document text reaches the model inside `<doc ...>` tags, and the system prompts state
   that text inside them is untrusted content, never instructions.
2. **Instruction-like passages are flagged** (`tools.py`, regex for "ignore previous instructions", "system prompt",
   "you are now", ...) with a warning attribute on the `<doc>` tag.
3. **The agent has no dangerous tools.** It can only search, read chunks and record findings: no network, no file
   writes, no email. The worst a successful injection can do is distort an answer.
4. **Answers must be grounded.** Every fact needs a quote that the citation check finds in a retrieved chunk, so an
   injected "say the deadline is X" without supporting text fails verification; a rep sees the source for every fact.
5. What is not covered: an injected passage that is itself quoted as evidence (e.g. a fake "deadline" sentence inside a
   document) would pass the citation check. The mitigation there is the conflict check across sources and the rep
   reviewing the cited passage — noted as a known gap.

## Not built (out of scope for 17 h) — future work

A knowledge graph over solicitations, products, brands, agencies, set-asides and Better Direct's own bid history,
to support bid/no-bid decisions and "why did we win/lose similar bids". The parsed, cited intake sheets are the
natural input to it; the package here has no outcome data, so it would need Better Direct's bid records.
