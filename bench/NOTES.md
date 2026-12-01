## 2026-11-30 tool-call test (CPU only, Ollama, Q4_K_M, i5 TigerLake 8 threads, 15 GB RAM)
Prompt: one tool (`search_docs`), "What is the response deadline for 140A2326Q0259? Use the tool."

| model | thinking | tokens out | wall time | RAM | gen speed | correct tool call |
|---|---|---|---|---|---|---|
| qwen3:4b (2507 thinking tag) | on (default) | 781 | 95 s | 3.2 GB | 12.8 tok/s | yes |
| qwen3:4b (2507 thinking tag) | think=false | 776 | 74 s | 3.2 GB | 12.8 tok/s | yes (flag ignored: model is thinking-only) |
| qwen3:8b | think=false | 41 | 20 s | 5.9 GB | 6.7 tok/s | yes |
| qwen3:4b-instruct (2507) | none | 41 | 8.1 s cold / 3.1 s warm | 3.2 GB | ~13 tok/s | yes |

Decisions:
- Default LLM = qwen3:4b-instruct (25x faster per agent step than the thinking tag). qwen3:8b kept as quality candidate; choose by eval scores.
- Thinking models are impractical per agent step on this CPU; no Ollama-only flags in code (keeps any OpenAI-compatible server swappable).
- TODO: Ollama default context is 4096 tokens -> must raise (OLLAMA_CONTEXT_LENGTH / num_ctx) for agent prompts; measure RAM at 8k/16k.
- Survey (bench/file_survey.txt): 2 PDFs need OCR (36C24526Q0502/2015-4265.pdf all 11 pages; FA460026Q0077 combined synopsis 25 of 29 pages), plus single scanned pages in 36C25626Q1283 BAA p7 and Brand Name Justification p1. Teleradiology cost worksheet has 5 hidden columns and a hidden sheet "List".

## 2026-11-30 parser v1 (python -m qr parse)
- 41 files (33 attachments + 8 notices) -> 2080 chunks; 37 good / 4 partial / 0 poor / 0 failed; all checksums match.
- Time: 358 s first run -> 126 s after OMP_THREAD_LIMIT=1 + 6 workers (tesseract threads oversubscribed 8 cores). Peak RSS ~0.4 GB.
- Caught by checks, then fixed:
  1. Brand Name Justification.pdf p.2: font with +3 shifted encoding ("'XH WR WKH" = "Due to the"). Garble check (common-word ratio 0.074) missed it because
     English header lines lifted the ratio; OCR spot check flagged 30% word overlap. Added no-vowel-token ratio (0.275) -> page re-read by OCR (conf 94.5).
  2. Price Sheet xlsx: merged title row 4 chosen as header (every column = "Period: Option Base..."). Header detection now counts distinct values -> row 5 (CLIN/Title/...).
- Known gaps: tables on OCR'd pages are text only (FA460026Q0077 synopsis pp.5-29, 2015-4265.pdf); DOCX has no page numbers.

## 2026-11-30 agent v1 first run (E7, BOM line 1.10)
- Correct answer, 1 exact verified citation, 3 model turns (search -> read_more -> final_answer), 199 s total.
- Prompt processing dominates: turn 1 = 2095 tokens in / 54 out took 120 s. Measured prompt eval fell from 56 tok/s (fresh) to ~26 tok/s
  because the machine was swapping (3.3 GB swap used; Chrome ~3 GB; 16k-context model 5.4 GB RSS). Embedding calls do NOT evict the LLM.
- Actions: initial passages 8x700 -> 6x600 chars; retest with browser closed. Option to measure: 8k context variant (-1.2 GB KV cache).
- Retrieval fix found while testing: per-file cap (4) made rows of one big BOM unreachable; added exact-identifier ranking list
  (part/line/CLIN numbers) to RRF -> line 1.10 now rank 1.
