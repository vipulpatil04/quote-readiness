# FAQ

Every candidate gets this same FAQ, and it doesn't change during the hiring round. If your question isn't here, email **bhushan.kinge@betterdirect.com**. We reply within one business day. Don't wait on us: write down your assumption in DECISIONS.md and keep going.

---

## Time and submission

**When is it due?**
Within 6 days of receiving the assessment. We expect about 15–17 hours of work. Please don't spend more than that.

**What if I can't finish?**
Send what you have by the deadline. Use DECISIONS.md to say what's unfinished, what you cut and why. A smaller system that you measured beats a bigger one that you didn't.

**Do I have to follow the time split between the tasks?**
No. It's a guide to the size of each part. Tell us roughly how long each took.

**How do I submit?**
Push to a **private** repository on your own GitHub account, invite **bd-bkinge** as a collaborator, and email us the link.

**Can I ask for more time?**
Email us before the deadline and tell us why.

## Models and hardware

**Which model should I use, and what should I serve it with?**
That's yours to work out. We don't recommend a model, a size, a runtime or settings. Tell us what you chose, what else you tried and how you decided.

**Can I use a hosted model, such as a commercial API?**
Not in the system you submit. It runs on open-weight models that you serve yourself. See `README.md`.

**I don't have a GPU, or mine is small. What do I do?**
That is the question we're asking. We have the same problem at a larger scale. Show us what you tried, what you measured, what you settled on and what it cost you. We score the reasoning and the evidence, not the speed.

**My runs are slow. Will that count against me?**
No. Tell us your hardware and timings. If a full run is too slow, run a subset, say which, and say what you'd do to make the full run practical.

**My machine has a large GPU. Is that an advantage?**
Not by itself. Use what you have, and in MODELS.md tell us what you would change with half of it. We may ask you to work under a tighter limit on the call.

**Can I use a cloud GPU or a free notebook service?**
We don't expect you to spend money, and you don't need to. If you do use compute that isn't your own machine, you must still serve an open-weight model on it yourself, be able to run it live on the call, and say in MODELS.md what you would do without it.

**Can I use AI coding assistants to help me build it?**
Yes, any you like, hosted or not. We expect you to. The files are public, so your assistant may read them. Tell us about it in AI_LOG.md.

**Can I use a vision model to read scanned pages?**
Yes, if it is open-weight and you serve it. So can a conventional text-recognition tool that you run yourself.

**What does "replaceable by configuration" mean?**
On the call we'll give you the address, key and model name of a different model server that speaks the OpenAI-compatible chat API. Pointing your system at it should need no code change. Embeddings and text recognition stay as you built them.

## Scope

**Do I need a user interface?**
Yes: the chat interface in Task 3, running locally. We don't score how it looks. We score whether a rep can check every cited fact, and whether someone can walk through the steps behind any answer and see where a wrong one went wrong.

**Can I use a ready-made chat application?**
Not one that brings its own document search, such as Open WebUI or AnythingLLM: the retrieval and the agent have to be yours, and the interface has to call them. User-interface libraries such as Streamlit, Gradio or Chainlit, or a frontend you write, are fine.

**Can I use a tracing tool for the step view?**
Yes, if it is open source and you run it yourself, with nothing hosted. The citation and source views, and the link between an answer and its steps, are still yours to build. The JSON Lines trace on disk is required either way.

**Does the interface need its own retrieval or agent?**
No, and it shouldn't have one. It calls the same code as your command line and your evals, so what we see in the interface is what you measured.

**Can I use an agent framework?**
Yes. You must be able to explain what it does on your behalf, and the trace of steps and tool calls is still required.

**What counts as "the agent chooses its own tools and steps"?**
The model decides what to do next based on what it has found so far. Two different solicitations should lead to different sequences of steps. A fixed script that runs the same calls in the same order for every input doesn't count. Constraining the model where it is unreliable is fine, and often wise on a small model: tell us where you did it and why.

**Do the PDF and the answers need sources?**
Yes. Every fact should point to the file and the page, sheet or section it came from.

**How polished should the PDF be?**
Clean and readable by a sales rep with ten minutes to decide. We aren't scoring graphic design.

**Do I have to handle every file perfectly?**
No, and you probably can't in the time. We want you to know which files went well, which went badly, and how you know.

**What should the agent do when the documents don't contain the answer?**
Say so. A made-up answer is worse than no answer.

**Are these in scope?**
No, none of these:
- logins, user accounts or several people using it at once (the chat interface is for one person on your machine)
- fine-tuning or training a model
- deployment, containers or cloud infrastructure
- pricing the quote, or finding products and suppliers
- sending anything to anyone
- files beyond the ones in `data/`

If you think one of them matters, say so in ARCHITECTURE.md.

## The data

**Are these real documents?**
Yes. They're real solicitations published on SAM.gov, the US government's public contracting site, and the files are exactly as published. `data/README.md` links to each notice.

**Can I look at the notices on SAM.gov?**
Yes.

**Can I change the files, or add my own?**
Don't change the files in `data/`. You may add your own test files. Tell us what you added and why.

**Some files look broken, scanned or oddly laid out. Is that a mistake?**
No. This is what arrives every day.

**Do I need to understand government contracting?**
No. ASSESSMENT.md explains every term you need. If a document uses a term you don't know, look it up or make an assumption and write it down.

**What are the files in `examples/`?**
`questions.json` has ten sample questions with the answers and sources we'd accept. `intake-schema.json` lists the fields the intake sheet must contain. The examples show the kind of thing we'll ask. They aren't the test.

## Evals

**What do you mean by evals?**
A set of cases with known right answers, a way to score your system against them, and a habit of re-scoring after each change. We want to see yours, and how it changed what you built.

**How many test cases do I need?**
Enough that you'd trust the number. Tell us how many you have, how you chose them and what they don't cover.

**Can I use the ten example questions as my test set?**
You can start from them. Ten isn't enough, and they don't cover the task.

**Do I really have to score the task, not just the answers?**
Yes, for at least two solicitations. Write down by hand what the intake sheet should say and which conflicts a rep needs to see, then score your output against it, counting conflicts raised wrongly as well as ones missed. A system that answers questions well can still produce a package a rep can't use, and only a task score shows that.

**Can an AI tool write my expected answers?**
It can draft them. Mark each case as checked by you against the documents or not, and report scores on the checked ones separately. We trust a small checked set more than a large unchecked one.

**What if a task run doesn't finish?**
Keep its output and trace anyway, and say why it stopped. We'd rather see "3 of 8 runs hit the step limit, and here's why" than two hand-picked successes.

**Can a model score the answers?**
Yes, where exact matching doesn't work. Tell us how you checked that the scoring model itself is right.

## Writing it up

**How long should the documents be?**
ARCHITECTURE.md two to three pages; the others a page or two each. Specific beats long.

**Can I use AI to help write them?**
Yes. They have to be accurate, and the reasoning has to be yours. We'll ask you about them on the call.

## "How should the system behave in this situation?"

Many questions about behaviour have more than one reasonable answer. For those, our answer is:

> **Pick one, make it visible in the output, and tell us why.**

Put that choice in DECISIONS.md.

## The call

**What happens after I submit?**
We'll schedule a 90-minute video call to walk through your project together. Please have it running on your own setup, on the models you serve, with the tools you normally use, ready to share your screen. We'll spend most of the call in your chat interface. If you need any adjustments for the call, let us know.
