# Evaluation

How the assistant's speed and answer quality were measured, and what the figures do and do not show. All question sets were written and labelled by the developers, not collected from real visitors. Treat every number here as a strong hint, not proof.

## Speed: pre-written answers

Common questions are answered from text written ahead of time with the same model, prompt and filters ([`knowledge/fast_answers.json`](../knowledge/fast_answers.json), made by `scripts/generate_fast_answers.py`). A message uses one only when nearly every meaningful word in it is explained by a single stored phrasing of that question ([`backend/app/fastpath.py`](../backend/app/fastpath.py)). These go to the model instead:

- a different grade number;
- extra details;
- two questions at once;
- bare follow-ups such as "tell me more";
- any message that refers back to the conversation ("is it online?").

The model's answer to a first message is also kept in memory, so the same question asked again is instant.

Measured on a local server with the real model, every question asked for the first time (`evaluation/latency/benchmark.py`):

| Question set | Mean before | Mean after | Median before | Median after | Answered in under 0.1 s |
|---|---:|---:|---:|---:|---:|
| 37 mixed questions | 1,418 ms | 436 ms | 934 ms | 9 ms | 20 of 37 |
| 65 fresh questions, written after the matcher | 1,223 ms | 337 ms | 960 ms | 6 ms | 42 of 65 |

Questions that need the model (specific, personal or multi-part) take about as long as before, so the mean falls less than the median.

On the 65 fresh questions (`evaluation/latency/matcher_accuracy.py`):
- 40 of the 45 that should match a stored answer did;
- none matched the wrong one;
- all 20 that should go to the model did.

The matcher was adjusted once after seeing its first misses on that set: filler words such as "have" and "offer" are now ignored.

## Why the whole knowledge base

Both designs answered the same informal, multi-turn parent questions, including traps meant to draw a false "yes". Answers were graded pass or fail without labels.

| Design | Round 1 | Round 2 | Total |
|---|---:|---:|---:|
| Routing and retrieval, then the model | 30/43 | 20/35 | **50/78 (64%)** |
| Fixed rules, then the model with the whole knowledge base | 37/43 | 32/35 | **69/78 (88%)** |

**Limits:**
- The questions were written and graded during development by the same party that made the change.
- They were not collected from real parents or graded independently.
- The two styles are sometimes recognisable.

Repeat the comparison on real questions with the [comparison tool](../evaluation/runners/compare_real_questions.py).

## Retrieval benchmark (backup engine only)

These figures describe the search step of the routed backup engine, on 156 queries. They come from the committed [report](../evaluation/reports/conditional_hybrid_benchmark_report.md), which predates the fixes of 26 November 2026 and has not been rerun.

| Metric | Lexical | Hybrid |
|---|---:|---:|
| Recall@1 | 72.00% | 76.00% |
| MRR | 0.7733 | 0.8000 |
| Answer correctness | 78.85% | 82.69% |
| False positive rate | 0.0% | **60.0% (worse)** |
| In-memory retrieval latency | 8.81 ms | 10.22 ms (worse) |

- The false positive rate rests on only 5 negative cases (3 of 5), too few to measure it well.
- "Correct" means at least half of the expected keywords appeared, not a human judgement.
- The separate [lexical baseline](../evaluation/reports/baseline_report.md) misses its targets for intent accuracy (35.71% against 90%), for answer correctness and for unknown-question handling.
