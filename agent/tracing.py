"""One JSON record per question: each step, its time, errors, tokens and cost.

    python -m agent.tracing     # summary of data/traces.jsonl
"""

import json
import logging
import os
import statistics
import time
import uuid
from pathlib import Path

from ingest.load import ROOT

log = logging.getLogger("cricsense.trace")


def trace_path() -> Path:
    return Path(os.environ.get("TRACE_FILE", ROOT / "data" / "traces.jsonl"))


class Trace:
    def __init__(self, question: str):
        self.record = {"id": uuid.uuid4().hex[:12], "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "question": question[:500], "steps": []}
        self.start = time.perf_counter()

    def step(self, kind: str, started: float, **details) -> None:
        self.record["steps"].append({"kind": kind, "ms": round(1000 * (time.perf_counter() - started)), **details})

    def finish(self, outcome: str, answer: str) -> None:
        self.record |= {"outcome": outcome, "answer": answer, "ms": round(1000 * (time.perf_counter() - self.start))}
        line = json.dumps(self.record, default=str)
        log.info(line)  # the cloud keeps stdout after the container is gone
        try:
            with trace_path().open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError as err:  # losing a trace must not lose the answer
            log.warning("Could not write trace: %s", err)


def main() -> None:
    if not trace_path().exists():
        raise SystemExit("No traces yet. Ask a question first.")
    traces = [json.loads(line) for line in trace_path().read_text(encoding="utf-8").splitlines()]
    steps = [s for t in traces for s in t["steps"]]
    outcomes = {o: sum(t["outcome"] == o for t in traces) for o in sorted({t["outcome"] for t in traces})}
    print(f"{len(traces)} questions, outcomes {outcomes}")
    print(f"median {statistics.median(t['ms'] for t in traces):.0f} ms, slowest {max(t['ms'] for t in traces)} ms")
    print(f"tokens in {sum(s.get('tokens_in') or 0 for s in steps)}, out {sum(s.get('tokens_out') or 0 for s in steps)}, "
          f"cost ${sum(s.get('cost_usd') or 0 for s in steps):.4f}")
    for t in traces:
        for s in t["steps"]:
            if s.get("error"):
                print(f"  {t['id']} {s['kind']} {s.get('tool', '')}: {s['error'][:140]}")


if __name__ == "__main__":
    main()
