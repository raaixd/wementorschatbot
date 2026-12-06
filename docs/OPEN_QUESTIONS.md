# Open Questions

Facts only the WeMentors team can supply. Until they are answered, the bot says it has no confirmed information.

## Conflicts between the website and the knowledge base

| # | Question | Detail |
|---|---|---|
| 1 | Is **Social Studies** taught beyond the demo form? | The booking form on wementors.co lists it for Grades 3–8, so the bot says so. The course cards and `middle-school-subjects` do not. |
| 2 | Are **State Boards** supported? | The knowledge base says yes. The website FAQ lists only CBSE, ICSE, IGCSE and IB. |
| 3 | Is the **24-hour** reply promise accurate? | The website and `demo-response-time` promise it. |
| 3a | Is **Business English** still offered under Confident Speaker? | wementors.co lists Spoken English, Public Speaking and Interview Skills. The bot's fixed backup replies and `confident-speaker-business-english` also mention Business English and Conversation. |
| 3b | Should wementors.co list **IELTS**? | The site names it only as a form option ("IELTS Training"). The bot describes Academic & General preparation, mock evaluations and speaking clinics, none of which the site publishes yet. |

## Sensitive topics (answered by fixed replies today)

| # | Question |
|---|---|
| 4 | What support exists for children with additional learning, developmental or physical needs? |
| 5 | How are mentors vetted? What child-safety procedures apply? |
| 6 | How is personal data stored, used and shared? |
| 7 | Please verify the crisis helplines in `backend/app/policy.py` (112 and Tele-MANAS) against official sources. |

## Common questions with no published answer

| # | Question |
|---|---|
| 8 | What are the regular class timings? Are weekends or evenings available? |
| 9 | How much notice does a demo need? |
| 10 | Are classes recorded? Is homework given? Are certificates awarded? Since when has the academy run? |
| 11 | How long is each course, and how can parents pay? |
| 12 | Can a parent attend the demo? Is any software needed? |

## Adding an answer

1. Edit `knowledge/wementors_kb.json`.
2. Regenerate embeddings: `python scripts/generate_kb_embeddings.py` (needs `GEMINI_API_KEY` in the environment).
3. Regenerate the pre-written answers: `python scripts/generate_fast_answers.py`, then read the changed answers.
4. Run `pytest`.

The "Which curricula are supported?" answer is not pre-written (see `EXCLUDED_ENTRY_IDS` in `backend/app/fastpath.py`) until question 2 above is settled.
