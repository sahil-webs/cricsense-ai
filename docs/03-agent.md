# Step 3: the agent

Goal: let someone ask in plain English, and have the LLM choose the right tool.

## 1. The idea

An LLM cannot run code. It can only write text. **Tool calling** means we describe our functions to it, and it
replies "please call `win_probability` with these values". Our code runs the function and sends back the result.
Repeat until it writes a normal answer. That loop is the whole idea of an agent.

Read `agent/simple_agent.py` first: it is about 10 lines and has no framework.

## 2. The real version, `agent/graph.py`

```
START -> guard -> think <-> act
           |        |
          END     verify -> END     (verify can send it back to think once)
```

| Node | Job |
|---|---|
| guard | Refuse betting, empty or very long questions before spending money |
| think | Ask the LLM what to do next |
| act | Run the tools it asked for |
| verify | Look for numbers in the answer that no tool returned |

**LangGraph** holds the *state* (messages, step count, outcome) and moves it between nodes. The simple loop is easier
to read; the graph is easier to extend, because a new check is one more node.

## 3. What happens on "48 off 30, 7 wickets left. Our chances?"

1. guard: fine, go on.
2. think: the LLM asks for `win_probability(48, 30, 7)`.
3. act: the model returns 83%.
4. think: the LLM writes an explanation.
5. verify: 83 is in the tool result. Done.

If the user does not give wickets, the instructions say to ask, not guess.

## 4. What can go wrong, and what we do

| Failure | Handling |
|---|---|
| LLM writes bad SQL | The error goes back as text, and it can fix it |
| LLM writes dangerous SQL | Read-only file, list of allowed tables, 3 second limit, 50 rows |
| LLM never stops | 8 steps at most |
| LLM invents a number | Sent back once to fix it, then shown with a warning |
| Provider is down | 2 retries, then `LLM_FALLBACK`, then a polite error. Details go to the trace, not the user |
| Wrong player | `find_player` returns candidates, years and whether it is sure |

## 5. Interview questions

**Why an agent instead of a fixed pipeline?** Questions need different tools in different orders. If every question
followed the same steps, a pipeline would be cheaper and more predictable.

**Why do numbers come from tools?** LLMs write likely text, and a likely number can be wrong.

**How do you stop SQL attacks?** Not by asking the LLM nicely. The database connection itself refuses anything but
reading six tables. Even if the LLM is tricked, nothing can be changed.

**What is prompt injection?** Text in a document or question that tries to give the LLM orders. We say tool results are
data, but the real protection is that no tool can do harm.

**What is LiteLLM for?** One interface for many providers. Changing model is a setting, not new code.

**What can your number check not do?** It proves a number came from a tool. It cannot prove the number answers the
question asked. The 50-question test is for that.

## 6. How to optimise it

Measure with `python -m agent.tracing` first. Then: a smaller model for easy questions, storing answers to repeated
questions, prompt caching for the long instructions, and ready-made tools for the commonest stats so the LLM writes
less SQL.
