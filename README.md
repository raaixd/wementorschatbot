# WeMentors Assistant

[![CI](https://github.com/raaixd/wementorschatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/raaixd/wementorschatbot/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688)

The chat assistant on the [WeMentors](https://wementors.vercel.app) website. It answers parents' and students' questions about programs, classes and demo bookings from a curated knowledge base, and points them to the team when it has no confirmed answer.

**[Live site](https://wementors.vercel.app)**

![The chat window: welcome screen and a reply with contact buttons](docs/images/chat.png)

## Features

- **Grounded answers** from a 59-entry knowledge base, with a fixed "not confirmed" reply when the model cannot find the fact
- **Fixed safety replies**, written in code, for possible self-harm, a distressed child, additional needs, child safety, data privacy, mentor personal details, outcome guarantees and "are you a real person?"
- **Output filters** that block false booking claims, prices, unknown phone numbers or emails, and promised results
- **Works without a model:** if the model fails or no key is set, stored answers are used
- **Mobile-friendly chat window** with welcome cards, WhatsApp, call and email buttons, and reduced-motion support
- **No fake bookings:** the assistant never claims to have booked anything. Visitors use the demo form or contact the team

## How It Answers

```mermaid
flowchart TD
    Q[Visitor message] --> R{Fixed rule applies?}
    R -- yes --> F[Fixed reply]
    R -- no --> P{Matches a pre-written answer<br/>or a recent first answer?}
    P -- yes --> A
    P -- no --> M{Model available?}
    M -- yes --> L[Model reads the whole knowledge base<br/>and recent conversation]
    L --> V{Reply passes filters?}
    V -- yes --> A[Answer, or 'not confirmed']
    V -- no or error --> S[Routed engine: stored answers]
    M -- no --> S
```

The default, `ANSWER_MODE=full_kb`, sends the whole knowledge base (about 4,500 tokens) with each model call. `ANSWER_MODE=routed` instead uses keyword routing and retrieval to choose what the model sees. The routed engine is also the backup, and it does not call the model a second time after a failure.

### Speed: pre-written answers

Asking the model takes 0.7 to 4 seconds. Common questions are therefore answered from text written ahead of time with the same model, prompt and filters ([`knowledge/fast_answers.json`](knowledge/fast_answers.json), made by `scripts/generate_fast_answers.py`). A message uses one only when nearly every meaningful word in it is explained by a single stored phrasing of that question ([`backend/app/fastpath.py`](backend/app/fastpath.py)); different grade numbers, extra details, two questions at once and bare follow-ups such as "tell me more" go to the model. The model's answer to a first message is also remembered in memory, so the same question asked again is instant. If the first model has not answered within 1.6 seconds, the next model is asked too and the first answer wins; the whole call is still capped at 4 seconds, and after a model failure the backup search makes no second network call.

Measured on a local server with the real model, every question asked for the first time (`evaluation/latency/benchmark.py`):

| Question set | Mean before | Mean after | Median before | Median after | Answered in under 0.1 s |
|---|---:|---:|---:|---:|---:|
| 37 mixed questions | 1,418 ms | 436 ms | 934 ms | 9 ms | 20 of 37 |
| 65 fresh questions, written after the matcher | 1,223 ms | 337 ms | 960 ms | 6 ms | 42 of 65 |

Questions that need the model (specific, personal or multi-part) take about as long as before, so the mean falls less than the median. On the 65 fresh questions, 40 of 45 that should match a stored answer did, none matched the wrong one, and all 20 that should go to the model did (`evaluation/latency/matcher_accuracy.py`). Limits: the questions were written and labelled by the developers, not by real visitors, and the matcher was adjusted once after seeing its first misses on that set (filler words such as "have" and "offer" are ignored). Set `FAST_ANSWERS_ENABLED=false` to turn all of this off.

### Why the whole knowledge base

Both designs answered the same informal, multi-turn parent questions, including traps meant to draw a false "yes". Answers were graded pass or fail without labels.

| Design | Round 1 | Round 2 | Total |
|---|---:|---:|---:|
| Routing and retrieval, then the model | 30/43 | 20/35 | **50/78 (64%)** |
| Fixed rules, then the model with the whole knowledge base | 37/43 | 32/35 | **69/78 (88%)** |

**Limits:** the questions were written and graded during development by the same party that made the change. They were not collected from real parents or graded independently, and the two styles are sometimes recognisable. Treat the result as a strong hint, and repeat it on real questions with the [comparison tool](evaluation/runners/compare_real_questions.py).

## Quick Start

```bash
git clone https://github.com/raaixd/wementorschatbot.git
cd wementorschatbot

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt

cp backend/.env.example backend/.env    # optional: add a model key
cd backend
python -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000> for the website and chat. API docs are at `/docs`.

## Configuration

Settings are read from `backend/.env`. See [`.env.example`](backend/.env.example) for the full list.

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | Enables Gemini. Groq and Anthropic keys also work |
| `ANSWER_MODE` | `full_kb` | `full_kb` or `routed` |
| `HYBRID_RETRIEVAL_ENABLED` | `false` | Adds embedding search to the routed engine |
| `FAST_ANSWERS_ENABLED` | `true` | Use pre-written and recent answers before calling the model |
| `LLM_HEDGE_AFTER_SECONDS` | `1.6` | Ask the next model too if the first is this slow; `0` turns it off |
| `LLM_TOTAL_BUDGET_SECONDS` | `8` | Longest a reply may spend on models, backup provider included, before the stored-answer backup |
| `RATE_LIMIT_MAX_REQUESTS` | `20` | Requests per client per window |
| `ADMIN_API_KEY` | empty | Enables `/admin/analytics` |

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Status, knowledge base size and active model |
| `POST` | `/chat` | Send a message |
| `POST` | `/chat/clear` | Clear a conversation |
| `POST` | `/feedback` | Rate a reply |
| `GET` | `/admin/analytics` | Usage summary (needs the admin key) |

## Development

```bash
SKIP_DOTENV=1 pytest              # automated tests; SKIP_DOTENV stops them calling a real model
ruff format . && ruff check .     # formatting and lint, also run in CI
```

Tests without a real model do not show how one behaves. Before changing prompts or answer logic, also try the change with a key set.

### Updating the knowledge base

1. Edit [`knowledge/wementors_kb.json`](knowledge/wementors_kb.json).
2. Regenerate the embeddings with `python scripts/generate_kb_embeddings.py` (needs `GEMINI_API_KEY` in the environment).
3. Regenerate the pre-written answers with `python scripts/generate_fast_answers.py` and read every changed answer in `knowledge/fast_answers.json`; visitors see them as written. A test fails until this is done, so a stored answer never outlives the facts it came from.
4. Run the tests.

Facts still waiting on the team are listed in [Open Questions](docs/OPEN_QUESTIONS.md).

## Project Structure

```
├── index.html              Website and chat window
├── api/index.py            Vercel entry point
├── backend/
│   ├── app/
│   │   ├── main.py         API routes
│   │   ├── conversation.py Answer pipeline and routed engine
│   │   ├── policy.py       Fixed safety rules
│   │   ├── llm.py          Model providers, prompts and output filters
│   │   ├── scope.py        What may be answered with "yes"
│   │   ├── presentation.py Final wording and fallbacks
│   │   ├── retrieval.py    Lexical and hybrid search
│   │   └── ...             Config, database, rate limiting, embeddings
│   └── tests/
├── knowledge/              Knowledge base and embeddings
├── evaluation/             Benchmarks and the comparison tool
└── scripts/                Embedding generation and feedback export
```

## Retrieval Benchmark

These figures describe the routed engine's search step, on 156 queries. They come from the committed [report](evaluation/reports/conditional_hybrid_benchmark_report.md), which predates the fixes of 26 November 2026 and has not been rerun.

| Metric | Lexical | Hybrid |
|---|---:|---:|
| Recall@1 | 72.00% | 76.00% |
| MRR | 0.7733 | 0.8000 |
| Answer correctness | 78.85% | 82.69% |
| False positive rate | 0.0% | **60.0% (worse)** |
| In-memory retrieval latency | 8.81 ms | 10.22 ms (worse) |

The false positive rate rests on only 5 negative cases (3 of 5), too few to measure it well. "Correct" means at least half of the expected keywords appeared, not a human judgement. The separate [lexical baseline](evaluation/reports/baseline_report.md) misses its targets for intent accuracy (35.71% against 90%), answer correctness and unknown-question handling.

## Deployment

Pushes to `main` deploy to Vercel. Set the model key in the Vercel project settings. Pull requests get a preview build.

## Known Limitations

- On Vercel, conversation history is stored in `/tmp`. It is not shared between instances or kept across restarts, so follow-up questions can lose context.
- The rate limiter is in memory, per instance.
- Safety rules match set phrases and cannot catch every way of saying something.
- Session IDs are bearer values. There is no other authentication.
- `conversation.py`, the routed engine, is large and relies heavily on pattern matching.

## License

No license file is included.
