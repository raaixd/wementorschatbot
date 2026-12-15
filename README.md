# WeMentors Assistant

[![CI](https://github.com/raaixd/wementorschatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/raaixd/wementorschatbot/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688)
![Deployed on Vercel](https://img.shields.io/badge/deploy-Vercel-black)

The chat assistant for [WeMentors Academy](https://wementors.co). It answers parents' and students' questions about programs, classes and demo bookings from a curated knowledge base. When it has no confirmed answer, it says so and points visitors to the team.

**[Live demo](https://wementors.vercel.app)** · [How it answers](#how-it-answers) · [Getting started](#getting-started) · [Adding it to the website](#adding-it-to-the-website) · [Evaluation](docs/EVALUATION.md)

![The chat window: a reply with the demo and contact buttons](docs/images/chat.png)

## Highlights

- **Grounded answers.** Every reply comes from a 61-entry knowledge base. When a fact is missing, the assistant gives a fixed "not confirmed" reply instead of guessing.
- **Safety first.** Sensitive topics get fixed replies written in code, never model text:
  - possible self-harm, or a distressed child;
  - additional needs;
  - child safety and data privacy;
  - mentors' personal details;
  - guaranteed results;
  - "are you a real person?"
- **Output filters.** Model replies are blocked if they:
  - claim a booking was made;
  - quote prices;
  - give phone numbers or emails that are not the academy's;
  - promise results.
- **No fake bookings.** The assistant never says it booked anything. Visitors use the demo form or contact the team.
- **Fast.**
  - About 60 common questions are answered instantly from pre-written answers.
  - The model connection is opened before the first question arrives.
  - A slow model is raced against a second one.
  - [Measurements](docs/EVALUATION.md).
- **Always answers.** If the model is slow, fails or has no key, stored answers take over within a fixed time budget.
- **A chat window that behaves.**
  - Works on phones and supports screen readers and reduced motion.
  - Keeps the conversation across page reloads.
  - Offers "Try again" on errors.
  - Has WhatsApp, call and email buttons.

## How it answers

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
    V -- no, error or out of time --> S[Backup engine: stored answers]
    M -- no --> S
```

1. **Fixed rules** ([`policy.py`](backend/app/policy.py)) handle safety and other sensitive topics first.
2. **Pre-written answers** ([`fastpath.py`](backend/app/fastpath.py)) handle common questions. They are used only when the message closely matches a stored question and does not refer back to the conversation.
3. **The model** handles everything else. The default model is `gemini-3.5-flash-lite`, and Groq and Anthropic also work.
   - With `ANSWER_MODE=full_kb`, the default, the model reads the whole knowledge base (about 7,000 prompt tokens) plus the recent conversation.
   - Each call is capped at `LLM_TIMEOUT_SECONDS`, and the whole reply at `LLM_TOTAL_BUDGET_SECONDS`.
4. **The backup engine** ([`conversation.py`](backend/app/conversation.py)) answers from stored text when the model is unavailable or its reply fails the filters. It makes no further network calls.

Replies over 2,000 characters are trimmed at a paragraph or sentence break where one exists. [Why the whole knowledge base is sent](docs/EVALUATION.md#why-the-whole-knowledge-base).

## Getting started

Requires Python 3.12.

```bash
git clone https://github.com/raaixd/wementorschatbot.git
cd wementorschatbot

python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt

cp backend/.env.example backend/.env   # optional: add a model key
cd backend
python -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000> for a copy of the website with the chat. The API docs are at `/docs`. Without a model key, the assistant runs on fixed rules and stored answers only.

## Configuration

Settings are read from `backend/.env`. The full list is in [`.env.example`](backend/.env.example).

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | Enables Gemini. `GROQ_API_KEY` and `ANTHROPIC_API_KEY` also work |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model used for answers |
| `ANSWER_MODE` | `full_kb` | `full_kb` (whole knowledge base) or `routed` (retrieval first) |
| `FAST_ANSWERS_ENABLED` | `true` | Use pre-written and recent answers before calling the model |
| `LLM_TIMEOUT_SECONDS` | `4` | Longest a single model call may take |
| `LLM_HEDGE_AFTER_SECONDS` | `1.6` | Also ask the next model if the first is this slow. `0` turns it off |
| `LLM_TOTAL_BUDGET_SECONDS` | `8` | Longest a reply may spend on models, backup provider included |
| `HYBRID_RETRIEVAL_ENABLED` | `false` | Adds embedding search to the routed engine |
| `RATE_LIMIT_MAX_REQUESTS` | `20` | Requests per client per window (`RATE_LIMIT_WINDOW_SECONDS`, default 60) |
| `ADMIN_API_KEY` | empty | Enables `/admin/analytics` |

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Status, knowledge base size and active model |
| `POST` | `/chat` | Send a message. Optional `history` carries recent turns, so context survives a server restart |
| `POST` | `/chat/clear` | Clear a conversation |
| `POST` | `/feedback` | Rate a reply |
| `GET` | `/admin/analytics` | Usage summary (needs the admin key) |

## Adding it to the website

`index.html` is a test copy of the WeMentors site with the chat window built in. To add the same chat window to the real site file:

```bash
python scripts/embed_chatbot.py path/to/wementors.html path/to/wementors-with-chatbot.html
```

The script only adds three things:
- a style block;
- the chat markup;
- one script.

It checks that every existing line of the site is unchanged and refuses to write the file otherwise. The page talks to `https://wementors.vercel.app` unless it sets `window.CHATBOT_API_URL` first. Run it again on a newer copy of the site to get a new combined file.

## Development

```bash
SKIP_DOTENV=1 pytest              # tests; SKIP_DOTENV keeps them off the real model
ruff format . && ruff check .     # formatting and lint, also run in CI
```

CI runs both on every pull request. The tests do not show how a real model behaves. Before changing prompts or answer logic, also try the change with a key set.

### Updating the knowledge base

1. Edit [`knowledge/wementors_kb.json`](knowledge/wementors_kb.json). Where the website and the knowledge base disagree, the website wins.
2. Regenerate the embeddings: `python scripts/generate_kb_embeddings.py`. This needs `GEMINI_API_KEY` in the environment.
3. Regenerate the pre-written answers: `python scripts/generate_fast_answers.py`. Then read every changed answer in `knowledge/fast_answers.json`, because visitors see them exactly as written. A test fails until this is done, so a stored answer never outlives the facts it came from.
4. Run the tests.

Facts still waiting on the WeMentors team are listed in [Open Questions](docs/OPEN_QUESTIONS.md).

## Project structure

```
├── index.html                Test copy of the website, with the chat window
├── api/index.py              Vercel entry point
├── backend/
│   ├── app/
│   │   ├── main.py           API routes
│   │   ├── policy.py         Fixed safety rules
│   │   ├── fastpath.py       Pre-written and recent answers
│   │   ├── llm.py            Model providers, prompts, time budget and output filters
│   │   ├── scope.py          What may be answered with "yes"
│   │   ├── conversation.py   Answer pipeline and backup engine
│   │   ├── presentation.py   Final wording and fallbacks
│   │   ├── retrieval.py      Lexical and hybrid search
│   │   └── ...               Config, database, rate limiting, embeddings
│   └── tests/
├── knowledge/                Knowledge base, pre-written answers and embeddings
├── evaluation/               Benchmarks, question sets and the comparison tool
├── scripts/                  Website embedding, answer and embedding generation
└── docs/                     Evaluation notes and open questions
```

## Deployment

The backend runs on Vercel in the Mumbai region (`bom1`).
- Pushing to `main` deploys to production.
- Pull requests get a preview build. Previews have no model key, so they run on fixed rules and stored answers.
- Set the model key in the Vercel project settings.

Files the server does not need (tests, docs, evaluation) are left out of the deployment by `.vercelignore`.

## Known limitations

- Conversation data on Vercel is stored in `/tmp`, separately on each server instance, and is lost on restart. The chat window sends recent turns with each message, so follow-up questions keep their context, but analytics and feedback are not durable.
- The rate limiter is in memory, per instance.
- Safety rules match set phrases and cannot catch every way of saying something.
- Session IDs are bearer values. There is no other authentication.
- `conversation.py`, the backup engine, is large and relies heavily on pattern matching.

## License

No license file is included.
