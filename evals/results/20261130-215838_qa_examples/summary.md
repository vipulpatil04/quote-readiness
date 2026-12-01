# QA eval: qa_examples.jsonl

2026-11-30T22:44:52-0600 · model `qwen3-4b-instruct-16k` @ http://localhost:11434/v1 · temp 0.2 · prompt `qa-v1` · git `f9b6997+dirty` · scope `all` · repeat 1

**Accuracy 50%** (10 runs) · status ok 70% · facts 65% · source recall 50% · mean 277.4 s/question

Hand-checked cases: none yet

| id | type | pass | status | facts | sources | s | steps | tokens in/out | answer |
|---|---|---|---|---|---|---|---|---|---|
| E1 | table_lookup | ❌ | declined | 0.00 | 0.0 | 269.7 | 20 | 52335/373 | I could not produce a verified answer. |
| E2 | cross_document | ❌ | declined | 0.00 | 0.0 | 492.3 | 17 | 50516/649 | I could not produce a verified answer. |
| E3 | unanswerable | ✅ | declined | 1.00 | None | 413.3 | 15 | 41219/536 | I could not produce a verified answer. |
| E4 | amendment_aware | ✅ | answered | 1.00 | 0.5 | 65.2 | 9 | 7783/234 | Quotes are due on August 18, 2026, at 11:00 AM Chicago time. |
| E5 | table_lookup | ❌ | answered | 0.50 | 1.0 | 231.0 | 11 | 21882/357 | The VA estimates 15,173 CT exam reads per year. The total across all exam types is not explicitly stated in the document |
| E6 | single_fact | ❌ | not_found | 0.50 | 0.0 | 106.8 | 11 | 16171/211 | The documents do not specify where to send the quote or whether a hard copy can be mailed. All instructions for submissi |
| E7 | table_lookup | ✅ | answered | 1.00 | 1.0 | 39.9 | 7 | 4254/171 | The part for line 1.10 is IOSXE-CTRL-MODE with a quantity of 4. |
| E8 | table_lookup | ✅ | answered | 1.00 | 1.0 | 145.6 | 10 | 10722/424 | The SIPI Dell desktops (140A2326Q0259) require two hardware support services: (1) Dell Limited Hardware Warranty Plus Se |
| E9 | table_lookup | ❌ | answered | 0.50 | 1.0 | 133.2 | 10 | 11081/351 | The VA Baltimore neurosurgery navigation RFQ (36C24526Q0502) asks for 4 cranial patient reference arrays, listed in line |
| E10 | cross_solicitation | ✅ | answered | 1.00 | 0.0 | 876.9 | 17 | 49521/800 | The Department of Veterans Affairs issued three notices: one for robotic surgical neurology equipment, one for BCMA barc |
