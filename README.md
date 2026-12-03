# Quote readiness

Reads US government solicitation packages (PDF, Word, Excel, SAM.gov notice), answers questions about them with
citations, and prepares a quote-readiness package (intake sheet, conflicts and gaps, draft questions for the contracting
officer, PDF) — on open-weight models served locally. Every run leaves a step-by-step trace; a local web interface
shows answers, sources and every step.

Docs: [ARCHITECTURE.md](ARCHITECTURE.md) · [MODELS.md](MODELS.md) · [EVALS.md](EVALS.md) · [DECISIONS.md](DECISIONS.md) ·
[AI_LOG.md](AI_LOG.md) · original brief: [ASSESSMENT.md](ASSESSMENT.md), [PROJECT_GUIDE.md](PROJECT_GUIDE.md) (the provided README), [FAQ.md](FAQ.md)

## Hardware and models (what this was built and measured on)

| | |
|---|---|
| Machine | Laptop, Intel i5-1135G7 (4C/8T), **15 GB RAM**, NVIDIA GeForce **MX450 2 GB** (1.6 GB usable), Ubuntu 24.04 |
| Language model | `qwen3:4b-instruct` (Qwen3-4B-Instruct-2507), **4.0 B, Q4_K_M GGUF (2.5 GB)**, 16k context, served by **Ollama 0.40** (OpenAI-compatible API); 18% of layers on the GPU |
| Embeddings | `nomic-embed-text` v1.5, 137 M, F16 GGUF (274 MB), same Ollama server |
| OCR | Tesseract 5.3.4 (system package), 300 dpi |
| Full parse | **~2 min** for 41 files (33 attachments + 8 notices) + **~8.5 min** one-time embedding of 2 080 chunks |
| One question | 40 s - 8 min (median ~2-4 min) |
| One task run | see EVALS.md (completion table; ~10-30 min per solicitation) |

## Setup (fresh clone)

```bash
# system packages
sudo apt install -y tesseract-ocr python3.12-venv
curl -fsSL https://ollama.com/install.sh | sh              # starts the Ollama server on 127.0.0.1:11434

# models (open weights, served locally)
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text
ollama create qwen3-4b-instruct-16k -f serving/Modelfile.qwen3-4b-instruct-16k

# python
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                                       # model server settings live here
```

Optional NVIDIA GPU: install the driver *and* the kernel module for the running kernel
(`sudo apt install linux-modules-nvidia-595-open-$(uname -r)`), then `sudo systemctl restart ollama`. Works without it
(CPU only, ~2-3× slower prompts).

## Commands

| What | Command |
|---|---|
| Parse `data/` (+ build the search index) | `python -m qr parse` → `parsed/chunks.jsonl`, `parsed/parse_report.md` |
| Ask a question | `python -m qr ask "When are quotes due on FA460026Q0077?"` (add `--sol <folder>` to limit scope) |
| Run the task on one solicitation (+ PDF) | `python -m qr task FA460026Q0077` → `outputs/FA460026Q0077/task.pdf` (no argument = all 8) |
| Run the evals | `python -m qr eval` (QA cases) and `python -m qr eval-task` (task scores vs hand-written expectations) |
| Start the chat interface | `python -m qr ui` → open **http://localhost:8501** |
| Parse regression tests | `pytest -q tests/` |

Every question and task writes `runs/<run_id>/trace.jsonl` (one JSON record per step with `run_id, step, parent_step,
kind, tool, input, output, latency_ms, tokens_in, tokens_out, model, prompt_version, error`), plus `meta.json`,
`result.json` and full copies of long step inputs/outputs in `runs/<run_id>/full/`.

## Use a different model server

Edit `.env` only — no code change:

```
LLM_BASE_URL=http://<host>:<port>/v1
LLM_API_KEY=<key>
LLM_MODEL=<model name on that server>
```

Embeddings and OCR stay as built (`EMBED_*` settings point at the local Ollama).

## What is in the repo

| Path | Contents |
|---|---|
| `qr/` | the system: `parse/`, `retrieve/`, `agent/` (qa, task, loop, tools, citations, pdf), `evals/`, `ui/`, `cli.py` |
| `parsed/` | parse output, parse report, search index |
| `outputs/<sol>/` | latest task output (`task.json`, `task.pdf`) per solicitation |
| `runs/` | every run's trace, metadata and result (questions behind the evals, task runs) |
| `evals/cases/` | QA cases and hand-written task expectations; `evals/results/` scored runs; `evals/feedback/` UI corrections |
| `bench/` | raw benchmark logs and notes behind MODELS.md |
| `screenshots/` | the interface |
