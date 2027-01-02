import pytest

from agent.guardrails import check_question, unsupported_numbers


@pytest.mark.parametrize("q", ["Who should I bet on?", "best DREAM11 team", "satta tips", "", "x" * 501])
def test_refused(q):
    assert check_question(q)


@pytest.mark.parametrize("q", ["Who was the better bowler?", "How does the alphabet help?", "Kohli's fantasy cover drive"])
def test_allowed(q):
    assert check_question(q) is None


def test_invented_number_is_caught():
    assert unsupported_numbers("He scored 9,336 runs and 412 fours.", '{"rows": [[9336]]}') == ["412"]


def test_rounding_and_small_counts_are_fine():
    assert unsupported_numbers("Strike rate 134.8, about 135, in the top 3.", "134.7964") == []


def test_source_links_are_ignored():
    assert unsupported_numbers("See https://example.org/?oldid=998877", "") == []
