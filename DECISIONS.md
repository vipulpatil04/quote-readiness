# Decisions

## Assumptions

- **Solicitation identity.** A solicitation is identified by its folder name. Numbers that differ from the folder
  (e.g. the question in example E2 uses `70Z02326Q72110005` for folder `70Z02326Q72130001`) are mapped through the
  notice record; if a question names one solicitation, the first search is limited to it.
- **Controlling values.** The latest amendment wins. The notice record is treated as part of the package; where it and
  an attachment differ and no amendment settles it, that is reported as a conflict, not silently resolved.
- **"Suitable for an IT reseller"** means the item is IT hardware, software, licences or IT support a reseller could
  supply. Set-asides we may not qualify for (Buy Indian / IEE, 8(a), etc.) are stated as limits, not decided, because
  Better Direct's own certifications aren't in the package.
- **Time zones.** Deadlines are reported as written plus ISO with offset when the source gives a zone; a deadline with no
  zone is reported as such (and is a gap worth a question).
- **Word files** have no fixed pages; citations use section heading + paragraph or table/row index.
- **Hidden spreadsheet content** (hidden sheets/columns) is parsed and marked hidden rather than dropped: it may matter,
  and a rep can see it is hidden.
- **Time logged** counts working time only; long unattended runs (downloads, overnight task runs) were stopped on the
  timer where I remembered to.

## Trade-offs

| Choice | Instead of | Why |
|---|---|---|
| qwen3-4b-instruct Q4 on Ollama | qwen3:8b, thinking models | 3-8 s per step vs 20-95 s; correct tool calls; fits next to a browser in 15 GB (MODELS.md) |
| Ollama (llama.cpp) | vLLM | vLLM needs a GPU with far more than 2 GB; Ollama does CPU+partial GPU offload and speaks the OpenAI API |
| Tesseract OCR | vision LLM | ~1 s/page at 88-96 confidence; a VLM would not fit next to the LLM in 2 GB VRAM. Cost: tables on scanned pages become plain text |
| Hybrid BM25 + vectors + exact-id list (RRF) | vectors only | part numbers / CLINs / line numbers need exact matching (eval E7) |
| Small explicit synonym table | query rewriting by the LLM | one extra LLM call per search is ~20 s here; the table is inspectable (found by eval E6) |
| Deterministic eval scoring (required facts, status, sources) | LLM judge | a 4 B judge would need its own validation; substring facts are transparent. Cost: some correct paraphrases score wrong |
| Model-planned task loop with guard rails | fixed extraction script per field | required by the brief; guard rails documented in ARCHITECTURE.md |
| Streamlit UI | custom frontend | 2 h budget; it calls the same Python functions as the CLI |
| Batch tools (search_many, record_fields) | one search / one field per call | each turn costs 20-60 s; batching keeps a task run to ~10-20 turns |

## What I cut, and why

- **Running the qwen3:8b model through the evals** — a full comparison would not fit the time budget at ~2× the
  per-token cost; tested only for speed and tool-call correctness.
- **Table structure on scanned pages** (FA460026Q0077 pp.5-29, 2015-4265.pdf) — kept as OCR text; reported in the parse
  report.
- **A reranker** (cross-encoder) — another model on a 2 GB GPU; RRF + exact ids were enough for the examples.
- **Live step streaming of task runs in the UI across page reloads** — steps stream while the run is started from the
  UI page; past runs are replayed from the trace.
- **More QA test cases** beyond the 10 examples, and UI corrections feeding back automatically into the case file
  (corrections are saved to `evals/feedback/corrections.jsonl`; turning them into cases is manual).
- **Knowledge graph / bid-history features** — out of scope; described as future work in ARCHITECTURE.md.

## Time spent (approximate, from `.timelog`; corrected for timer left running)

| Part | Hours |
|---|---|
| Setup, reading the brief | 0.5 |
| Models: install, benchmarks, GPU driver fix | 2.0 |
| Task 1 parser + parse report + tests | 3.0 |
| Task 2a QA agent, retrieval, tracer | 2.5 |
| Evals (harness, runs, fixes) | 2.0 |
| Task 2b/2c task agent + PDF | 2.5 |
| Task 3 UI | 1.5 |
| Write-ups | 1.0 |
| **Total** | **~15** |
