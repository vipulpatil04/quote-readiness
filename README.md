# Quote-readiness agent: project guide

> **Start with [ASSESSMENT.md](ASSESSMENT.md).** It explains the task. This guide covers the rules.

You set up the whole project yourself. This folder contains only the documents, the solicitation files in `data/` (see `data/README.md`) and two example files in `examples/`.

When you submit, replace this guide with your own README.

## Models

There are three rules. Everything else is your decision.

1. **Open-weight models only, and you serve them.** That covers the language model, the embedding model and anything that reads scanned pages. Nothing in the system may call a service where a provider runs the model for you.
2. **The language model is replaceable by configuration.** On the call we'll give you the address of a different model server that speaks the OpenAI-compatible chat API, and ask you to point your system at it. That must be a change to configuration, not to code. How you configure it is up to you; document it.
3. **You can run it in front of us.** On the call you start the system yourself, on your own setup, and run it live.

We don't tell you which models to use, how big they should be, what to serve them with, or what hardware to run on. Use what you have. We don't expect you to spend money. If you use compute that isn't your own machine, you still serve the models on it yourself, and MODELS.md says what it would take to rely on it and what you would do without it.

## Stack

- **Preferred:** Python. If you choose something else, explain why in DECISIONS.md.
- **Libraries and frameworks:** your choice, including agent frameworks. You must be able to explain what any framework does on your behalf.
- **Storage:** your choice, as long as you run it yourself with nothing to sign up for.
- **Interface:** a local web chat interface (Task 3) plus a command line. Any user-interface library or frontend you like. We don't score how it looks.

## Hard requirements

- **No third-party services at run time:** no hosted models, no hosted vector stores, no hosted parsing or text-recognition services, no hosted tracing or analytics. Everything the system talks to, the chat interface included, is something you started.
- **From a fresh clone, your README gets us running:** the setup steps, how to get and serve the models, and one command for each of these:
  - parse the files in `data/`
  - ask a question
  - run the task on one solicitation and produce the PDF
  - run your evals
  - start the chat interface, and the address to open it at
- **Every run leaves a trace on disk,** for questions and for the task: one record per step, in order, as JSON Lines. Add any fields you like, but every record has at least these:

  | Field | What |
  |---|---|
  | `run_id` | The same for every step of one run |
  | `step` | 1, 2, 3… in the order things happened |
  | `parent_step` | The step that caused this one, or null |
  | `kind` | For example `retrieval`, `model_call`, `tool_call`, `validation`, `error`, `final` |
  | `tool` | The tool's name, or null |
  | `input` | The arguments, the query, or the prompt sent |
  | `output` | What came back (shorten long results, and say where the full result is kept) |
  | `latency_ms` | How long the step took |
  | `tokens_in`, `tokens_out` | For model calls; null otherwise |
  | `model` | Which model served the step, for model calls |
  | `prompt_version` | Which version of your prompts was used |
  | `error` | The error, or null |

  Keys and secrets never go into a trace.
- **Your README states** your hardware (memory, and GPU with its memory if any), each model with its size and format, what serves it, and how long a full parse and one task run took.

## Advice

- Parse once and keep the results. Don't re-parse on every question.
- Measure before you decide. "It felt slow" and "it seemed worse" aren't reasons.
- Before you submit, clone your repository into a new folder and follow your own README.
