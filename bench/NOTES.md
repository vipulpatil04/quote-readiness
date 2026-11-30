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
