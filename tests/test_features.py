import pandas as pd
import pytest

from ingest.load import create_db, insert_match
from ingest.parse import parse_match
from models.features import load_chases, split_by_time
from models.predict import win_probability
from tests.test_ingest import MAIN, ball, match


def test_state_is_known_before_the_ball_and_ignores_the_ball_itself():
    chase = {"team": "Mumbai Indians", "target": {"runs": 15, "overs": 20}, "overs": [
        {"over": 0, "deliveries": [
            ball("A One", "X Bowl", 4),
            ball("A One", "X Bowl", 0, {"wides": 1}),
            ball("A One", "X Bowl", 0, wickets=[("A One", "bowled")]),
            ball("B Two", "X Bowl", 6)]}]}
    con = create_db(":memory:")
    insert_match(con, parse_match("1", match([MAIN, chase], {"winner": "Mumbai Indians"})))
    rows = load_chases(con)[["runs_needed", "balls_left", "wickets_left", "won"]]
    assert rows.values.tolist() == [
        [15, 120, 10, 1], [11, 119, 10, 1], [10, 119, 10, 1], [10, 118, 9, 1]]


def test_split_never_trains_on_the_future():
    df = pd.DataFrame({"date": ["2022-05-29", "2023-03-31", "2024-05-26", "2025-03-22"]})
    train, valid, test = split_by_time(df)
    assert [len(train), len(valid), len(test)] == [1, 2, 1]


def test_impossible_match_state_is_rejected():
    with pytest.raises(ValueError):
        win_probability(None, runs_needed=10, balls_left=0, wickets_left=5)
