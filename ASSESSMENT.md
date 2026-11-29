# AI Engineer: Take-Home Assessment

**Better Direct**

> The documents in this assessment are real, public solicitations from SAM.gov, exactly as the government published them. The quotes from "the team" below are illustrative.

---

## How this works

There are three tasks. Each builds on the one before.

| Task | What | Time |
|---|---|---|
| 1 | A parsing pipeline for PDF, Word and Excel files | about 4 hours |
| 2 | An agent that answers questions, completes a task, and produces a PDF | about 6 hours |
| 3 | A chat interface over the agent that shows every step it took | about 3 hours |
| | Running the models yourself, alongside all three | about 2 hours |
| | Evals and write-ups, alongside all three | about 2 hours |

**You have 6 days. We expect about 15–17 hours of work.**

**Please don't spend more than 17 hours. A smaller system that you measured and can explain beats a bigger one that you can't. Tell us what you cut.**

**The system runs on open-weight models that you serve yourself.** No hosted model APIs. Which models, how they are served and on what hardware is for you to work out: we don't give a recommended setup. How you get there with the hardware you have is a large part of what we're looking at. See "Running the models" below.

**Use any AI coding tools you like to build it. We expect you to.**

---

## The company

Better Direct resells IT products and services (laptops, servers, networking gear, software licenses, support contracts) to US government agencies.

Agencies publish what they want to buy as a **solicitation**. A solicitation is rarely one document. It's a package: a main document, a statement of what's needed, a price sheet to fill in, forms, and often later **amendments** that change some of it. The files arrive as PDFs, Word documents and spreadsheets, written by different people at different times. Some are scans. They don't always agree with each other.

A sales rep has to read the whole package, work out exactly what is being asked for, and decide whether and how to answer, usually within days. If the package is unclear or contradicts itself, the rep can send questions to the government's **contracting officer**, but only before a questions deadline.

We receive hundreds of these a week. Reading them is where the time goes, and misreading them is where the mistakes come from.

### Words you'll see

| Term | Meaning |
|---|---|
| Solicitation | An agency's published request to buy something. Also called an RFQ (request for quote) or RFP (request for proposal). |
| Notice | The solicitation's page on SAM.gov, the government's public contracting site. Each has a notice ID. |
| Attachment | One file in the solicitation package. |
| Amendment | A later change to the solicitation. It may change quantities, dates or requirements, or answer vendors' questions. The latest amendment wins. |
| Contracting officer | The government employee running the purchase. Questions go to them. |
| Statement of work (SOW) | The description of what's needed. Also appears as a statement of requirements, a performance work statement (PWS), or "salient characteristics". |
| Line item (CLIN) | One thing being bought: a product or service, with a quantity and a unit. |
| Brand name / brand name or equal | "Brand name" means only that exact product is acceptable. "Or equal" means another product is acceptable if it meets the listed characteristics. |
| Salient characteristics | The features an "or equal" product must have. |
| Set-aside | A restriction on who may bid, for example small businesses only. |
| NAICS code | A six-digit code for the type of business the purchase falls under. |
| Response deadline | When the quote is due. Always has a date, a time and a time zone. |
| Period of performance | For services and subscriptions, the dates the work covers. |

---

## What we heard from the team

**A sales rep**

> "When a new solicitation lands I open every attachment. I'm looking for the same things each time: what they want, how many, by when, where it ships, whether it's brand-name only, whether we're even allowed to bid, and what I have to send back. It's in a different place every time. Sometimes it's in the PDF, sometimes it's only in the spreadsheet."

> "The thing that burns me is when two attachments disagree. The statement of work says 40 units and the price sheet says 45. Or the notice says quotes are due Friday and the PDF says Thursday. If I don't catch it and ask before the questions deadline, I'm guessing."

> "Half of what I ask the contracting officer is the same kind of question. I'd take a draft I can fix over a blank page."

> "If a tool tells me the due date, I need to see where it got it. I'm not putting my name on a quote because a computer said so."

**A sales manager**

> "I'd like to be able to ask things across everything we've received. Which of these need a site visit? Which are small-business only? What's due this week?"

> "When it doesn't know, it has to say it doesn't know. A wrong answer that sounds right costs us more than no answer."

**The engineering lead**

> "We run our own models on our own hardware, and there is never as much of it as we'd like. Whatever gets built has to work on a model we can host, and I need to be able to change the model without rewriting the system."

> "Anyone can make it work with unlimited GPU. I'd like to know what you do when the model you wanted doesn't fit."

> "I don't trust a demo. I want to know how you'd tell me it got worse after someone changed a prompt."

> "Documents are written by strangers. Assume one of them will eventually contain something that tries to steer the agent."

---

## Task 1: Parse the documents (about 4 hours)

`data/` contains 8 solicitations, one folder each. Each folder has the solicitation's `attachments/` (33 files in total: PDFs, Word documents and spreadsheets) and a `notice.json`, the public SAM.gov notice record: title, dates, contacts and the description text shown on the notice page. The notice record is part of the package, and it doesn't always agree with the attachments either.

Not all eight are things we would sell. Deciding that is part of reading a solicitation.

Build a pipeline that turns every file into a form the rest of your system can search and reason over.

- **Tables stay tables.** A quantity has to remain attached to its line item, and a value to its column heading.
- **Everything keeps its origin.** For any piece of content, you can say which file it came from and where in it: the page, the sheet, the section.
- **Know how well it went.** For each file, report what parsed well, what didn't, and how you know. We'd rather read "pages 4–6 of this file are a scan and my text recognition lost the table" than find it ourselves.

Many of these files are hard on purpose. Expect pages that look digital but have no text to extract, text that extracts in the wrong order or as gibberish, tables that run across many pages, filled forms whose values sit apart from their labels, and spreadsheets with hidden columns, hidden sheets and headers that don't start on row 1. You won't get all of them right. Decide where your time is best spent and tell us why.

## Task 2: The agent (about 6 hours)

Build one agent over the parsed documents. It does three things.

### 2a. Answer questions

Given a question about the solicitations, it answers with sources (file and location), or says clearly that the documents don't say. Questions may be about one solicitation or across all of them. `examples/questions.json` shows the kind of thing we'll ask.

### 2b. Carry out a task: the quote-readiness package

Given one solicitation, the agent prepares what a rep needs before starting a quote. It has three parts:

1. **An intake sheet.** The facts of the solicitation, in the fields listed in `examples/intake-schema.json`: who is buying, what, how many, by when, where, under what restrictions, and what has to be submitted. Each fact has a source.
   - Fill in every field even when you judge the solicitation is not something we would sell. A rep may disagree with the verdict, and still needs the facts.
   - When an amendment changes a fact, show the value it replaced and where the old value came from, so a rep can see what moved.
2. **Conflicts and gaps.** Anything in the package that disagrees with something else in the package, or that a rep would need and can't find. For each: what the issue is, and where each side of it appears.
   - Report each issue once. A conflict that isn't real, or one the package already resolves (for example, a later amendment or a published answer settles it), costs a rep time. We count those against you, just as we count missed ones.
3. **Draft questions for the contracting officer.** For each conflict or gap worth asking about, a question the rep could send, written so the contracting officer can answer it without a follow-up. Don't ask what the package already answers.

**The agent must choose its own tools and plan its own steps.** You build the tools; the model decides which to call and in what order, based on what it finds. A fixed script that runs the same steps for every solicitation is not what we're asking for. Where you constrain the model because it is unreliable, say where and why.

Every run, of a question or of the task, leaves a **trace** on disk: each step, the tool called, what it was called with, what came back, and how long and how many tokens it took. `README.md` lists the fields every trace event must have. Task 3 reads these traces.

Run the task on **all eight** solicitations and keep the outputs. Some runs will not finish; that is information, not something to hide.

### 2c. Produce a PDF

Turn the output of 2b into a PDF that a rep could read in ten minutes and act on. Each fact shows its source.

## Task 3: The chat interface (about 3 hours)

The rep and the engineering lead both need to see what the system did, not just what it said. Build a local web interface over your agent.

### 3a. Chat over the documents

- Choose one solicitation or all eight, and ask questions in a chat. Follow-up questions work ("and what about the second one?").
- Every fact in an answer carries a citation. Clicking it opens the source: the file, the page, sheet or cell, and the quoted text, next to the parsed content it came from. For a PDF, show the page itself.
- When the documents don't say, the answer says so and shows what was searched.
- The answer shows which model produced it and which server it came from.
- A rep can mark an answer right or wrong, and correct it. Corrections are saved where your evals can use them.

### 3b. Show the steps

Under every answer, a "show steps" view lets someone walk through how it was produced, in order:

1. how the question was rewritten or split, if it was
2. what retrieval returned, with scores and which method found each passage
3. what was reranked or filtered, and which passages went into the prompt
4. the prompt sent to the model and the raw output that came back
5. every tool call, its arguments and its result
6. the citation check: which quoted sources were confirmed and which failed
7. why the system answered, or declined to
8. time and tokens for each step

The aim: from this view alone, without re-running anything, a person can tell whether a wrong answer was a parsing, retrieval, prompting, model or checking failure.

### 3c. Runs

- Start the quote-readiness task on a solicitation from the interface, watch its steps as they happen, then read the intake sheet, conflicts and draft questions, and download the PDF.
- A list of past runs (questions and tasks) with status (finished, incomplete, stopped at a limit), steps, tool errors, repeated calls, time and tokens.
- Two runs side by side: the same solicitation before and after a change, or two different solicitations.
- Your latest eval results and the parse report, readable in the interface.

### Rules for the interface

- **It drives the same code your command line and your evals use.** No second retrieval path or second agent built for the demo. Say in ARCHITECTURE.md how you made sure of that.
- **The retrieval is yours.** Don't use a ready-made chat application that brings its own document search (for example Open WebUI or AnythingLLM). User-interface libraries are fine (for example Streamlit, Gradio, Chainlit, or your own frontend), and so is a self-hosted open-source tracing tool for part of 3b, as long as you run it and the citation and source views are your own.
- **It runs locally, started by one command, with nothing to sign up for.** The rules in `README.md` apply to it like everything else.
- **We don't score how it looks.** We score whether a rep can trust an answer and whether an engineer can find out why one was wrong.

---

## Running the models

You are in the position we are in: you have to run the models yourself, on hardware that is probably smaller than you'd like.

- **You choose everything.** The language model, the embedding model, anything you use to read scanned pages, how each is served, and what it runs on. We don't recommend a model, a size, a runtime or settings.
- **Open-weight models only, served by you.** No service where a provider runs the model and you send it text. `README.md` has the exact rule.
- **Use the hardware you have.** We don't expect you to buy or rent anything. If your machine has no GPU, or not enough of one, that is the problem to solve, and it is one we solve every week.
- **Show your work.** We want to see what you tried, what didn't fit or was too slow, what you did about it, and what each choice cost you, in numbers: memory used, speed, and the effect on your eval scores.

There is no right answer here. A candidate with a small laptop who measured three options and can explain the trade-off will do better than one with a large GPU who ran the first thing that worked.

---

## Evals

We want to see how you know your system works, and how you'd know if it stopped working.

- Build your own test set and your own scoring for the parts that matter: parsing, finding the right content, answers, and the task.
- **The task is scored, not just the answers.** For at least two solicitations, write down by hand what the full intake sheet should say and which conflicts and gaps a rep needs to see. Score your task output against that: intake fields right, wrong and missing; conflicts found, missed, and raised wrongly. Include the task score in whatever would stop you releasing a change.
- **Mark which cases you checked yourself.** For every test case, say whether you verified the expected answer against the documents or an AI tool wrote it. Report scores on the hand-checked cases separately.
- **Run more than once.** Run the task at least three times on the same solicitation with the same settings, and report how much the scores move.
- **Completion.** Report how many of the eight task runs finished, and for each: steps, tool errors, repeated calls, time and tokens.
- One command runs it and saves the results, with the model, settings and date.
- Show us **one real case** where your evals caught a problem, and what you changed.

We'll run questions of our own, which you haven't seen, on the call.

---

## What you get

Everything is in **the attached quote-readiness.zip**:

- `ASSESSMENT.md` (this document) and `FAQ.md`
- `README.md`, the setup rules: local models, the endpoint variables, the hard requirements
- `data/`: the 8 solicitations, one folder each, with the attachments exactly as published and the notice record; `data/README.md` lists them with their SAM.gov links
- `examples/questions.json`: ten sample questions with acceptable answers and sources
- `examples/intake-schema.json`: the fields of the intake sheet

There's no starter code and no model setup. You'll need git.

To get started:

1. Unzip `quote-readiness.zip`.
2. In the unzipped folder, run `git init` and make your first commit before you change anything, so we can see what you added.
3. Push it to a **private** repository on your own GitHub account.
4. **Set up the project yourself.** See `README.md`.

---

## What we value

- **The whole system, not one feature.** This role owns our AI layer end to end. We want to see that you think about what happens before and after the model call: what goes in, what comes out, what breaks, and who finds out.
- **Measurement over impressions.** "It looked right when I tried it" isn't evidence. Numbers from a test set you built are.
- **Honesty about what doesn't work.** Tell us which files defeated your parser and which questions your agent gets wrong. It counts in your favor.
- **Judgment about the model.** Knowing when to let the model decide, and when not to, is the skill. So is knowing what a smaller or slower model costs you, and choosing anyway.
- **Owning your decisions, including the ones your AI tools made.** We'll ask about them.

We're not testing how many features you finished, or how the PDF or the interface looks.

---

## Questions

Email **bhushan.kinge@betterdirect.com**. We reply within one business day.

Don't wait on us. If something is unclear, write down the assumption you made in DECISIONS.md and keep going. A clearly stated assumption is a good answer.

Common questions are answered in **FAQ.md**, next to this document. Every candidate gets the same answers.

---

## What to submit

Within 6 days of receiving this document, email us a link to:

1. **A private GitHub repository** with **bd-bkinge** invited as a collaborator. Include the output of your own runs: the parse report, your eval results, and for all eight solicitations the trace, the task output and the PDF (or, for a run that didn't finish, what it produced and why it stopped). Include the traces of the question runs behind your eval results, so the interface can open them, and a few screenshots of the interface.
2. **README.md** with setup and run steps, as `README.md` in this folder describes.
3. **ARCHITECTURE.md** (two to three pages), covering:
   - how the system fits together, and why
   - how the chat interface uses the same code as the command line and evals
   - where you constrained the model, and why
   - what breaks first if we send it 100 times the volume
   - how you would serve the model for about forty users on two GPUs of 24 GB each: which model, quantized or not, how requests are batched, what limits the context length, what throughput you'd expect
   - what you would monitor in production, and what would page someone
   - what stops a document from giving the agent instructions
4. **MODELS.md**, covering:
   - the hardware you had: memory, GPU and its memory if any
   - the models you chose for each job, how each is served, and why
   - what you tried that didn't fit, was too slow or wasn't good enough, and what you did about it
   - your measurements: memory used, speed, and what each choice did to your eval scores
   - what you would change with half the memory you had, and with ten times as much
   - how we reproduce your setup
5. **EVALS.md**, covering:
   - what you measure and how each thing is scored
   - your results, with the model and settings used, and the hand-checked cases reported separately
   - the task scores for the solicitations you wrote expected outputs for
   - how much scores moved across repeated runs
   - the case where your evals caught a problem
   - what your evals don't cover
6. **DECISIONS.md**, covering:
   - the assumptions you made
   - the trade-offs you chose, and why
   - what you cut, and why
   - roughly how long you spent on each part
7. **AI_LOG.md**, covering:
   - the AI tools you used to build this
   - your key prompts
   - where the AI was wrong or unhelpful, and how you caught it

---

## After you submit

We'll schedule a 90-minute video call to walk through your project together. Please have it running on your own setup, on the models you serve, with the tools you normally use, ready to share your screen. Most of the call happens in your chat interface: we'll ask questions in it and use the step view to walk through answers with you. If it won't run on the day, don't worry.

If you need any adjustments for the call, let us know.
