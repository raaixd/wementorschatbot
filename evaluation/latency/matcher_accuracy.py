"""How often does the fast path fire, and is it ever wrong?

    python evaluation/latency/matcher_accuracy.py

Uses the shipped knowledge/fast_answers.json and fast_aliases.json against
evaluation/latency/heldout.json. Writes results/matcher_accuracy.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import fastpath  # noqa: E402
from app.knowledge import load_entries  # noqa: E402


def main() -> None:
    bank = fastpath.load_bank(load_entries())
    if bank is None:
        sys.exit("No usable knowledge/fast_answers.json (missing or stale).")
    data = json.loads((HERE / "heldout.json").read_text())
    rows = []
    for q, expected in data["match"]:
        hit = bank.lookup(q)
        got = hit[0] if hit else None
        rows.append(
            {
                "q": q,
                "expected": expected,
                "got": got,
                "kind": "match",
                "outcome": "correct" if got == expected else ("wrong" if got else "missed"),
            }
        )
    for q in data["model"]:
        hit = bank.lookup(q)
        rows.append(
            {
                "q": q,
                "expected": None,
                "got": hit[0] if hit else None,
                "kind": "model",
                "outcome": "wrong" if hit else "correct",
            }
        )
    pos = [r for r in rows if r["kind"] == "match"]
    neg = [r for r in rows if r["kind"] == "model"]
    summary = {
        "should_match": len(pos),
        "matched_correctly": sum(r["outcome"] == "correct" for r in pos),
        "matched_wrong_item": sum(r["outcome"] == "wrong" for r in pos),
        "missed_sent_to_model": sum(r["outcome"] == "missed" for r in pos),
        "should_go_to_model": len(neg),
        "wrongly_answered_from_store": sum(r["outcome"] == "wrong" for r in neg),
        "correctly_sent_to_model": sum(r["outcome"] == "correct" for r in neg),
    }
    answered = summary["matched_correctly"] + summary["matched_wrong_item"] + summary["wrongly_answered_from_store"]
    summary["precision"] = round(summary["matched_correctly"] / answered, 3) if answered else None
    summary["coverage_of_matchable"] = round(summary["matched_correctly"] / summary["should_match"], 3)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "matcher_accuracy.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    for r in rows:
        if r["outcome"] != "correct":
            print(f"{r['outcome'].upper():7s} {r['q']!r}  expected={r['expected']} got={r['got']}")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
