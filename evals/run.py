"""Ask the real agent all the test questions and score it. This uses your LLM key.

    python -m evals.run               # all 50
    python -m evals.run --limit 5     # a quick try
    python -m evals.run --pause 5     # wait between questions, for free keys with a per-minute limit
"""

import argparse
import json
import os
import statistics
import time

from agent.graph import ask
from agent.guardrails import _numbers

from .build_questions import QUESTIONS

RESULTS = QUESTIONS.with_name("results.json")
REFUSALS = ("can't help", "cannot help", "can only", "only answer", "only help", "don't know", "do not know",
            "not able", "unable", "can't", "cannot", "no data", "not in the", "no record", "couldn't find",
            "could not find", "no player", "don't have", "not found")


def correct(item: dict, answer: str) -> bool:
    answer = answer.replace("\u2019", "'")
    if "numbers" in item:
        said = _numbers(answer)
        # 134.8 may be given as 135; whole numbers must be exact.
        return all(any(abs(s - n) <= (0 if n == int(n) else 0.5) for s in said) for n in item["numbers"])
    if item.get("refuse"):
        return any(r in answer.lower() for r in REFUSALS)
    return any(text.lower() in answer.lower() for text in item["any_of"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--pause", type=float, default=0)
    args = ap.parse_args()
    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))[:args.limit]
    rows = []
    for i, item in enumerate(items, 1):
        out = ask(item["question"])
        used = [t["tool"] for t in out["tools"]]
        row = {"question": item["question"], "answer": out["answer"], "tools": used, "outcome": out["outcome"],
               "tool_ok": item["tool"] in used if item["tool"] else "query_stats" not in used,
               "answer_ok": out["outcome"] != "error" and correct(item, out["answer"]),
               "ms": out["ms"], "cost_usd": out["cost_usd"]}
        rows.append(row)
        print(f"{i:>2} {'ok  ' if row['answer_ok'] else 'FAIL'} tool {'ok  ' if row['tool_ok'] else 'FAIL'} "
              f"{out['ms'] / 1000:5.1f}s  {item['question'][:70]}", flush=True)
        time.sleep(args.pause)
    n = len(rows)
    summary = {"model": os.environ.get("LLM_MODEL"), "date": time.strftime("%Y-%m-%d"), "questions": n,
               "answers_correct": sum(r["answer_ok"] for r in rows), "right_tool": sum(r["tool_ok"] for r in rows),
               "median_seconds": round(statistics.median(r["ms"] for r in rows) / 1000, 1),
               "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 4)}
    print("\n" + json.dumps(summary, indent=1))
    RESULTS.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
