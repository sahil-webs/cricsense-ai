"""The agent as a LangGraph graph.

    START -> guard -> think <-> act
                        |
                      verify -> END        (verify can send it back to think once)

    python -m agent.graph "How many sixes has Rohit Sharma hit?"
"""

import json
import operator
import sys
import time
from functools import lru_cache
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from . import llm
from .guardrails import check_question, unsupported_numbers
from .prompt import SYSTEM
from .simple_agent import tool_specs
from .tools import read_only, run_tool
from .tracing import Trace

MAX_STEPS = 8            # LLM calls per question
MAX_RESULT_CHARS = 12_000
LIMIT_MESSAGE = "I could not finish this within the step limit. Try a simpler question."


class State(TypedDict):
    messages: Annotated[list[dict], operator.add]  # each node adds to the list
    given: str               # what the user wrote, so its numbers count as known
    trace: Trace
    steps: int
    corrections: int
    outcome: str
    answer: str


@lru_cache
def system_prompt() -> str:
    con = read_only()
    first, last = con.execute("SELECT MIN(date), MAX(date) FROM matches").fetchone()
    con.close()
    return SYSTEM.format(first=first, last=last)


def guard(state: State) -> dict:
    refusal = check_question(state["messages"][-1]["content"])
    return {"outcome": "refused", "answer": refusal} if refusal else {}


def think(state: State) -> dict:
    started = time.perf_counter()
    reply, usage = llm.chat(state["messages"], tool_specs())
    state["trace"].step("llm", started, **usage)
    return {"messages": [reply], "steps": state["steps"] + 1}


def act(state: State) -> dict:
    results = []
    for call in state["messages"][-1]["tool_calls"]:
        name, args = call["function"]["name"], call["function"]["arguments"]
        started = time.perf_counter()
        result = run_tool(name, args)
        state["trace"].step("tool", started, tool=name, arguments=args, error=result.get("error"))
        results.append({"role": "tool", "tool_call_id": call["id"],
                        "content": json.dumps(result, default=str)[:MAX_RESULT_CHARS]})
    return {"messages": results}


def verify(state: State) -> dict:
    last = state["messages"][-1]
    if last.get("tool_calls"):  # stopped while still asking for tools
        return {"outcome": "step_limit", "answer": LIMIT_MESSAGE}
    answer = (last.get("content") or "").strip()
    if not answer:
        return {"outcome": "error", "answer": "I could not write an answer. Please try again."}
    evidence = " ".join([state["given"]] + [m["content"] for m in state["messages"] if m["role"] == "tool"])
    bad = unsupported_numbers(answer, evidence)
    if not bad:
        return {"outcome": "answered", "answer": answer}
    state["trace"].step("check", time.perf_counter(), error=f"Numbers without a source: {', '.join(bad)}")
    if state["corrections"] == 0 and state["steps"] < MAX_STEPS:
        return {"corrections": 1, "messages": [{"role": "user", "content":
                f"Automatic check: these numbers are not in any tool result: {', '.join(bad)}. Get them from a tool "
                "or leave them out, then answer the original question again."}]}
    return {"outcome": "unverified", "answer":
            f"{answer}\n\nNote: I could not trace these numbers to the data: {', '.join(bad)}."}


@lru_cache
def graph():
    g = StateGraph(State)
    for node in (guard, think, act, verify):
        g.add_node(node.__name__, node)
    g.add_edge(START, "guard")
    g.add_conditional_edges("guard", lambda s: END if s["outcome"] else "think", [END, "think"])
    g.add_conditional_edges(
        "think", lambda s: "act" if s["messages"][-1].get("tool_calls") and s["steps"] < MAX_STEPS else "verify",
        ["act", "verify"])
    g.add_edge("act", "think")
    g.add_conditional_edges("verify", lambda s: END if s["outcome"] else "think", [END, "think"])
    return g.compile()


def ask(question: str, history: list[dict] = ()) -> dict:
    """Answer one question. `history` holds earlier {"role", "content"} messages, oldest first."""
    trace = Trace(question)
    messages = [{"role": "system", "content": system_prompt()}, *history, {"role": "user", "content": question}]
    try:
        end = graph().invoke({"messages": messages, "given": " ".join(m["content"] for m in messages[1:]), "trace": trace, "steps": 0, "corrections": 0,
                              "outcome": "", "answer": ""}, {"recursion_limit": 4 * MAX_STEPS})
        outcome, answer = end["outcome"], end["answer"]
    except llm.NotConfigured:
        raise
    except Exception as err:  # provider down, rate limit, bad key
        trace.step("crash", trace.start, error=f"{type(err).__name__}: {err}"[:500])
        outcome, answer = "error", "The assistant is unavailable right now. Please try again in a minute."
    trace.finish(outcome, answer)
    steps = trace.record["steps"]
    return {"answer": answer, "outcome": outcome, "trace_id": trace.record["id"], "ms": trace.record["ms"],
            "tools": [{"tool": s["tool"], "arguments": s["arguments"], "error": s["error"]}
                      for s in steps if s["kind"] == "tool"],
            "cost_usd": sum(s.get("cost_usd") or 0 for s in steps)}


if __name__ == "__main__":
    out = ask(" ".join(sys.argv[1:]))
    for t in out["tools"]:
        print(f"[{t['tool']}] {t['arguments']}")
    print("\n" + out["answer"])
