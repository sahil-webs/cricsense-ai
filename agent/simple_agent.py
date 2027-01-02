"""The whole idea of an agent, without a framework. graph.py is the real one.

    python -m agent.simple_agent "How many sixes has Rohit Sharma hit?"
"""

import json
import sys

from .llm import chat
from .tools import TOOLS, run_tool


def tool_specs() -> list[dict]:
    return [{"type": "function", "function": {"name": n, "description": t.description, "parameters": t.schema()}}
            for n, t in TOOLS.items()]


def ask(question: str, system: str, max_steps: int = 8) -> str:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    for _ in range(max_steps):                          # a limit, so it can never loop forever
        reply, _ = chat(messages, tool_specs())         # 1. the LLM decides
        messages.append(reply)
        if not reply.get("tool_calls"):
            return reply["content"]                     # 3. no tool wanted: this is the answer
        for call in reply["tool_calls"]:                # 2. run what it asked for, show it the result
            result = run_tool(call["function"]["name"], call["function"]["arguments"])
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
    return "I could not finish this within the step limit."


if __name__ == "__main__":
    from .graph import system_prompt
    print(ask(" ".join(sys.argv[1:]), system_prompt()))
