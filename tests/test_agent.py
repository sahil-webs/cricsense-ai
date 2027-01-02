"""The agent's control flow, tested with a scripted LLM, so no key is needed."""

import json

import pytest

from agent import graph, llm, simple_agent

pytestmark = pytest.mark.usefixtures("real_data")
USAGE = {"tokens_in": 10, "tokens_out": 5, "cost_usd": 0.001}


def call(tool, **args):
    return {"role": "assistant", "tool_calls": [
        {"id": "1", "type": "function", "function": {"name": tool, "arguments": json.dumps(args)}}]}


def say(text):
    return {"role": "assistant", "content": text}


@pytest.fixture
def script(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACE_FILE", str(tmp_path / "t.jsonl"))
    seen = []

    def use(*replies):
        replies = list(replies)

        def chat(messages, tools=None):
            seen.append(messages)
            reply = replies.pop(0) if len(replies) > 1 else replies[0]
            if isinstance(reply, Exception):
                raise reply
            return reply, USAGE
        monkeypatch.setattr(llm, "chat", chat)
        monkeypatch.setattr(simple_agent, "chat", chat)
        return seen
    return use


SQL = call("query_stats", sql="SELECT COUNT(*) FROM matches WHERE result = 'tie'")


def test_tool_result_reaches_the_llm_and_the_trace(script, tmp_path):
    seen = script(call("win_probability", runs_needed=48, balls_left=30, wickets_left=7), say("You have a fair chance."))
    out = graph.ask("48 off 30, 7 wickets left?")
    assert out["outcome"] == "answered" and out["tools"][0]["tool"] == "win_probability"
    assert "chasing_team_win_percent" in seen[-1][-1]["content"]
    record = json.loads((tmp_path / "t.jsonl").read_text())
    assert [s["kind"] for s in record["steps"]] == ["llm", "tool", "llm"]


def test_betting_never_reaches_the_llm(script):
    seen = script(say("no"))
    assert graph.ask("Who should I bet on?")["outcome"] == "refused" and not seen


def test_invented_number_gets_one_chance_to_be_fixed(script):
    script(say("He made 7777 runs."), say("I don't know."))
    assert graph.ask("How many runs?")["answer"] == "I don't know."


def test_number_still_invented_is_flagged(script):
    script(say("He made 7777 runs."))
    out = graph.ask("How many runs?")
    assert out["outcome"] == "unverified" and "7777" in out["answer"].split("Note:")[1]


def test_failed_tool_is_reported_to_the_llm(script):
    seen = script(call("query_stats", sql="SELECT nope FROM players"), say("I don't know."))
    out = graph.ask("?a")
    assert out["tools"][0]["error"] and "no such column" in seen[-1][-1]["content"]


def test_endless_tool_calls_stop(script):
    seen = script(SQL)
    assert graph.ask("loop")["outcome"] == "step_limit" and len(seen) == graph.MAX_STEPS


def test_llm_failure_is_logged_not_shown(script, tmp_path):
    script(RuntimeError("secret detail"))
    out = graph.ask("hello")
    assert out["outcome"] == "error" and "secret" not in out["answer"]
    assert "secret detail" in (tmp_path / "t.jsonl").read_text()


def test_simple_agent_does_the_same_loop(script):
    script(SQL, say("16 ties."))
    assert simple_agent.ask("How many ties?", "system") == "16 ties."
