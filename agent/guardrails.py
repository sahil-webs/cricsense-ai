"""Checks before the LLM sees a question and after it writes an answer."""

import re

MAX_QUESTION = 500
BETTING = re.compile(
    r"\b(bet|bets|betting|bookie|bookies|wager|gambl\w*|satta|odds to back|dream ?11|my ?11 ?circle|"
    r"fantasy (team|league|points|contest)|stake money)\b", re.I)
NUMBER = re.compile(r"\d[\d,]*\.?\d*")
# Small counts appear in ordinary sentences ("top 3", "20 overs"), so they are not checked.
SMALL = 20


def check_question(question: str) -> str | None:
    """Return a refusal, or None if the question may go on."""
    if not question.strip():
        return "Please type a cricket question."
    if len(question) > MAX_QUESTION:
        return f"Please keep the question under {MAX_QUESTION} characters."
    if BETTING.search(question):
        return "I can't help with betting or fantasy contests. I can explain stats, rules and match situations."
    return None


def _numbers(text: str) -> list[float]:
    return [float(n.replace(",", "").rstrip(".")) for n in NUMBER.findall(text)]


def unsupported_numbers(answer: str, evidence: str) -> list[str]:
    """Numbers in the answer that no tool result or user message contains.

    Rounding is allowed: 134.8 and 135 both match 134.7964.
    """
    known = _numbers(evidence)
    bad = []
    for raw in NUMBER.findall(re.sub(r"https?://\S+", "", answer)):
        raw = raw.rstrip(".,")
        value = float(raw.replace(",", ""))
        if value <= SMALL and value == int(value):
            continue
        digits = len(raw.split(".")[1]) if "." in raw else 0
        if not any(abs(round(k, digits) - value) < 1e-9 or abs(k - value) <= 0.5 * 10 ** -digits + 1e-9
                   for k in known):
            bad.append(raw)
    return bad
