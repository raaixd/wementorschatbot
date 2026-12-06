"""Pre-write the answers to the questions visitors ask most.

Asking the model costs 0.7-4 seconds. The same answer, written once ahead of
time, costs a few milliseconds. This script asks the production pipeline
(whole knowledge base + persona prompt + every output filter) one canonical
question per knowledge-base entry, plus a few small-talk items, and saves the
answers to knowledge/fast_answers.json. Read the file before committing it:
every answer there is shown to visitors as written.

    set -a; . backend/.env; set +a
    python scripts/generate_fast_answers.py            # all items
    python scripts/generate_fast_answers.py --only founders,what-is-wementors

The file records a hash of the knowledge base and of the persona prompt. When
either changes, a test fails until this script is run again, so a stored answer
can never outlive the facts it was written from.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import config, llm, personality  # noqa: E402
from app.fastpath import EXCLUDED_ENTRY_IDS, EXTRA_ITEMS, OUTPUT_FILE, source_hash  # noqa: E402
from app.knowledge import load_entries  # noqa: E402
from app.retrieval import ScoredEntry  # noqa: E402


def ask(question: str, entries, retries: int = 4, pause: float = 5.0):
    for attempt in range(retries):
        answer = llm.generate_answer(question, [ScoredEntry(e, 1.0) for e in entries], [])
        if answer:
            return answer
        wait = pause * (attempt + 1)
        print(f"   no answer (attempt {attempt + 1}); waiting {wait:.0f}s", flush=True)
        time.sleep(wait)
    return None


def save(stored: dict) -> None:
    out = {
        "_meta": {
            "description": "Answers written ahead of time by scripts/generate_fast_answers.py. Do not edit by hand.",
            "source_hash": source_hash(),
            "model": config.GEMINI_MODEL,
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "persona_prompt_chars": len(personality.PERSONA_SYSTEM_PROMPT),
        },
        "answers": dict(sorted(stored.items())),
    }
    tmp = OUTPUT_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(OUTPUT_FILE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma separated item ids; keeps the other stored answers")
    ap.add_argument("--resume", action="store_true", help="keep answers already stored for the current facts")
    ap.add_argument("--pause", type=float, default=6.0, help="seconds between model calls")
    args = ap.parse_args()

    if not config.LLM_ENABLED:
        sys.exit("No model key loaded. Run: set -a; . backend/.env; set +a")

    entries = load_entries()
    items = [(e.id, e.question) for e in entries if e.id not in EXCLUDED_ENTRY_IDS]
    items += [(i["id"], i["question"]) for i in EXTRA_ITEMS]
    fixed = {i["id"]: i["answer"] for i in EXTRA_ITEMS if "answer" in i}
    valid = {i[0] for i in items}
    only = {s for s in args.only.split(",") if s}
    stored = {}
    if OUTPUT_FILE.exists() and (only or args.resume):
        old = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        if only or old.get("_meta", {}).get("source_hash") == source_hash():
            stored = old.get("answers", {})
    stored = {k: v for k, v in stored.items() if k in valid}
    if only:
        items = [i for i in items if i[0] in only]
    elif args.resume:
        items = [i for i in items if i[0] not in stored]

    failed = []
    for n, (item_id, question) in enumerate(items, 1):
        print(f"[{n}/{len(items)}] {item_id}: {question}", flush=True)
        if item_id in fixed:
            stored[item_id] = fixed[item_id]
            save(stored)
            continue
        answer = ask(question, entries)
        if answer is None:
            print(f"   GAVE UP on {item_id}: it will be answered by the model as before", flush=True)
            failed.append(item_id)
            stored.pop(item_id, None)
        else:
            stored[item_id] = answer
            save(stored)
        time.sleep(args.pause)

    save(stored)
    print(f"Wrote {len(stored)} answers to {OUTPUT_FILE}")
    if failed:
        print("Not stored (left to the model):", ", ".join(failed))


if __name__ == "__main__":
    main()
