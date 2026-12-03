# Models

## Hardware

HP Pavilion 15 laptop: Intel Core i5-1135G7 (4 cores / 8 threads, 2.4 GHz), **15 GB RAM** (+4 GB swap), ~20 GB free
disk, **NVIDIA GeForce MX450 with 2 GB VRAM** (1.6 GB usable by Ollama), Intel Iris Xe (not used). Ubuntu 24.04,
kernel 7.0.0-42, NVIDIA driver 595.99 (open), CUDA 13.2.

## What runs where

| Job | Model | Size / format | Served by | Why |
|---|---|---|---|---|
| Language model (agent, QA, task) | **qwen3:4b-instruct (2507)** as `qwen3-4b-instruct-16k` | 4.0 B params, Q4_K_M GGUF, 2.5 GB file; 3.3 GB RAM + 657 MB VRAM at 16k context | Ollama 0.40 (llama.cpp), OpenAI-compatible `/v1` | only candidate that calls tools correctly *and* fast enough per step (see below) |
| Embeddings | **nomic-embed-text** v1.5 | 137 M params, F16 GGUF, 274 MB | same Ollama server, `/v1/embeddings` | small, strong for retrieval, 768-d, runs on CPU |
| Scanned pages | **Tesseract 5.3.4** (LSTM, eng) | system package | in-process via pytesseract | ~1 s/page at 300 dpi with 92-96 mean confidence on these scans; no GPU needed |

Configuration (`.env`, copied from `.env.example`): `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TEMPERATURE`,
`LLM_MAX_TOKENS`, optional `LLM_EXTRA_BODY` (JSON, for server-specific flags); `EMBED_BASE_URL`, `EMBED_MODEL`,
`EMBED_DOC_PREFIX`, `EMBED_QUERY_PREFIX`. Pointing the system at another OpenAI-compatible server is an edit to
`.env` only. The 16k-context variant is a two-line Modelfile in `serving/`.

## What I tried, what didn't work, and what I did about it

All numbers measured on the machine above (raw logs: `bench/llm_speed.txt`, `bench/tool_calls.txt`,
`bench/gpu_vs_cpu.txt`, notes: `bench/NOTES.md`).

**1. Model choice: per-step latency decided it.** One tool-calling step ("what is the deadline? use the tool"):

| Model | Thinking | Tokens out | Time | RAM | Correct tool call |
|---|---|---|---|---|---|
| qwen3:4b (2507 thinking tag) | on | 781 | 95 s | 3.2 GB | yes |
| qwen3:4b (2507 thinking tag) | `think=false` | 776 | 74 s | 3.2 GB | yes — flag ignored, the tag is thinking-only |
| qwen3:8b | `think=false` | 41 | 20 s | 5.9 GB | yes |
| **qwen3:4b-instruct (2507)** | none | 41 | **8 s cold / 3 s warm** | 3.2 GB | yes |

An agent run is 5-20 steps, so a thinking model (~1 min of hidden reasoning per step) was not usable. qwen3:8b was the
quality candidate but generates at 6.7 tokens/s vs 12.8 on CPU and needs 5.9 GB, which pushed this 15 GB machine into
swap with a browser open. I kept no Ollama-only flags (`think`) in code so another OpenAI-compatible server still works.

**2. Context window.** Ollama defaults to 4096 tokens; search results + system prompt exceed it. A 16k variant costs
+1.9 GB RAM on CPU (5.1 GB total). 8k vs 16k gave the same speed with the GPU, so I kept 16k for headroom.

**3. The GPU was installed but unused.** `nvidia-smi` failed: the NVIDIA kernel module was installed only for an older
kernel (7.0.0-31), the machine runs 7.0.0-42. Installing `linux-modules-nvidia-595-open-$(uname -r)` (+ the HWE meta
package so kernel updates keep it) fixed it without a reboot. Only 18% of the 4 B model's layers fit in 1.6 GB, but
prompt processing moved to CUDA:

| Same 3k-token prompt | Layers on GPU | VRAM | RAM | Prompt tok/s | Gen tok/s | Wall |
|---|---|---|---|---|---|---|
| 16k ctx, CPU only (`num_gpu 0`) | 0% | 0 | 5.1 GB | 33 | 4.9 | 111 s |
| **16k ctx, GPU auto** | 18% | 657 MiB | 3.3 GB | **106** | 5.0 | **45 s** |
| 8k ctx, GPU auto | 29% | 697 MiB | 2.1 GB | 106 | 5.1 | 47 s |

Prompt processing 3.2× faster; generation unchanged (memory-bandwidth bound on the CPU). One QA question (E7) went
from 199 s to 95 s. Benchmark pitfall I hit: after a `num_gpu 0` request Ollama kept the CPU-only runner for later
requests, so my first "GPU" numbers were CPU numbers — I re-measured with the model unloaded between configurations.

**4. Memory pressure was a hidden 2× slowdown.** With Chrome open (~3 GB) the machine used 3.3 GB of swap and prompt
processing fell from 56 to 26 tokens/s. Closing the browser was as important as the GPU.

**5. OCR.** Tesseract at 300 dpi read the scanned pages at 88-96 mean confidence, ~1 s/page. Running 4 workers × default
OpenMP threads oversubscribed 8 threads (1-page PDFs took 30-100 s); `OMP_THREAD_LIMIT=1` + 6 workers cut the full
parse from 358 s to 126 s. A vision LLM would not fit next to the LLM in 2 GB VRAM and would be far slower per page.

**6. Embeddings.** 2 080 chunks embedded in 504 s on CPU (~4 chunks/s), once per parse; a query embeds in ~0.1-0.4 s.

## Measurements: what each choice did to the eval scores

| Configuration | QA examples (10) | Mean time / question | Notes |
|---|---|---|---|
| qwen3-4b-instruct-16k, qa-v1, GPU | 5/10 | 277 s | 3 failures = no final answer (fixed in qa-v2) |
| qwen3-4b-instruct-16k, qa-v3, GPU | see EVALS.md | | forced finalize, scoped search, synonyms |

Task (quote-readiness) runs: completion and timing per solicitation in EVALS.md. qwen3:8b was not run through the full
eval: at ~2× the per-token time and with the machine swapping, a full task run would not have fitted the time budget.
That is a measured cost/benefit judgement, not a quality measurement, and it is the first thing I would test with more
time.

## With half the memory (7-8 GB RAM, no GPU)

Run the same 4 B model at 8k context (2.1 GB) on CPU only, or step down to a 1.5-3 B instruct model; keep Tesseract
and nomic (both small). Expect ~2-3× slower questions (prompt processing 33 tokens/s instead of 106) and fewer task
runs finishing within the step limit; I would cut passages per search further and lean more on BM25.

## With ten times as much (e.g. 150 GB RAM, a 24 GB GPU)

Serve a 14-32 B instruct model (Qwen3-14B/32B class, 4-bit AWQ) with vLLM on the GPU, use a GPU embedding model with a
larger context (bge-m3) and a cross-encoder reranker, and use a vision-language model (e.g. Qwen2.5-VL 7B) for
scanned price schedules where OCR loses table structure. Run the task with fewer constraints (no forced record turns)
and measure whether they are still needed.

## Reproduce

```bash
sudo apt install -y tesseract-ocr
curl -fsSL https://ollama.com/install.sh | sh          # Ollama 0.40.x
ollama pull qwen3:4b-instruct && ollama pull nomic-embed-text
ollama create qwen3-4b-instruct-16k -f serving/Modelfile.qwen3-4b-instruct-16k
# optional GPU (NVIDIA): driver + kernel module for the running kernel, then: sudo systemctl restart ollama
cp .env.example .env
```
