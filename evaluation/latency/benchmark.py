"""Measure how long the chat endpoint takes to answer.

    python evaluation/latency/benchmark.py --base http://127.0.0.1:8000 --label before
    python evaluation/latency/benchmark.py --base https://wementors.vercel.app --label live

Every question is sent with a brand-new session, as a real visitor's first
message would be, except the 'followup' pairs which reuse one session.
Time is wall-clock from sending the request to receiving the full reply, so
it includes the network and everything the server does.

Output: evaluation/latency/results/<label>.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent


def post(base: str, message: str, session: str, timeout: float = 60.0):
    body = json.dumps({"message": message, "session_id": session}).encode()
    req = urllib.request.Request(
        base.rstrip("/") + "/chat",
        data=body,
        headers={"Content-Type": "application/json", "Origin": "https://www.wementors.co"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
            status = resp.status
    except urllib.error.HTTPError as exc:
        return {"ms": (time.perf_counter() - t0) * 1000, "status": exc.code, "reply": "", "intent": "http_error"}
    except Exception as exc:  # noqa: BLE001
        return {"ms": (time.perf_counter() - t0) * 1000, "status": 0, "reply": "", "intent": type(exc).__name__}
    return {
        "ms": (time.perf_counter() - t0) * 1000,
        "status": status,
        "reply": data.get("reply", ""),
        "intent": data.get("intent", ""),
    }


def pct(values, p):
    s = sorted(values)
    if not s:
        return 0.0
    k = min(len(s) - 1, max(0, round((p / 100) * (len(s) - 1))))
    return s[k]


def summarize(rows):
    ms = [r["ms"] for r in rows]
    return {
        "n": len(ms),
        "mean_ms": round(statistics.mean(ms), 1) if ms else 0,
        "median_ms": round(statistics.median(ms), 1) if ms else 0,
        "p90_ms": round(pct(ms, 90), 1),
        "max_ms": round(max(ms), 1) if ms else 0,
        "errors": sum(1 for r in rows if r["status"] != 200),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--gap", type=float, default=3.4, help="seconds between requests (live rate limit is 20/min)")
    ap.add_argument("--repeat-welcome", type=int, default=0, help="also repeat the welcome set N more times")
    ap.add_argument("--groups", default="welcome,unique,safety,followup", help="add heldout for the 65 fresh questions")
    args = ap.parse_args()

    qs = json.loads((HERE / "questions.json").read_text())
    groups = args.groups.split(",")
    rows = []

    def run(group, q, sess, turn=1):
        r = post(args.base, q, sess)
        r.update({"group": group, "question": q, "turn": turn})
        rows.append(r)
        print(f"{r['ms']:7.0f} ms  {group:8s} {r['intent'][:28]:28s} {q[:60]}", flush=True)
        time.sleep(args.gap)

    if "heldout" in groups:
        held = json.loads((HERE / "heldout.json").read_text())
        qs["heldout"] = [q for q, _ in held["match"]] + held["model"]
    for g in ("welcome", "unique", "safety", "heldout"):
        if g in groups:
            for q in qs[g]:
                run(g, q, str(uuid.uuid4()))
    if "followup" in groups:
        for pair in qs["followup"]:
            sess = str(uuid.uuid4())
            for i, q in enumerate(pair, 1):
                run("followup", q, sess, i)
    for rep in range(args.repeat_welcome):
        for q in qs["welcome"]:
            run("welcome_repeat", q, str(uuid.uuid4()))

    out = {"label": args.label, "base": args.base, "overall": summarize(rows), "by_group": {}, "rows": rows}
    for g in sorted({r["group"] for r in rows}):
        out["by_group"][g] = summarize([r for r in rows if r["group"] == g])
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"{args.label}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({"overall": out["overall"], "by_group": out["by_group"]}, indent=1))


if __name__ == "__main__":
    main()
