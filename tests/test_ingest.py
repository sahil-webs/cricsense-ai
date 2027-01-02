import pytest

from ingest.load import create_db, insert_match
from ingest.names import clean_team, clean_venue
from ingest.parse import parse_match
from ingest.stats import batting, bowling


def ball(batter, bowler, runs=0, extras=None, wickets=None, non_striker="B Two"):
    extras = extras or {}
    d = {"batter": batter, "bowler": bowler, "non_striker": non_striker,
         "runs": {"batter": runs, "extras": sum(extras.values()),
                  "total": runs + sum(extras.values())}}
    if extras:
        d["extras"] = extras
    if wickets:
        d["wickets"] = [{"player_out": p, "kind": k} for p, k in wickets]
    return d


def match(innings, outcome):
    return {"info": {
        "teams": ["Delhi Daredevils", "Mumbai Indians"], "season": "2007/08",
        "dates": ["2008-04-18"], "venue": "Wankhede Stadium, Mumbai", "outcome": outcome,
        "toss": {"winner": "Mumbai Indians", "decision": "field"},
        "registry": {"people": {"A One": "a1", "B Two": "b2", "X Bowl": "x1"}},
    }, "innings": innings}


MAIN = {"team": "Delhi Daredevils", "overs": [{"over": 0, "deliveries": [
    ball("A One", "X Bowl", 4),
    ball("A One", "X Bowl", 0, {"wides": 1}),
    ball("A One", "X Bowl", 6, {"noballs": 1}),
    ball("A One", "X Bowl", 0, {"legbyes": 2}),
    ball("A One", "X Bowl", 1, wickets=[("B Two", "run out")]),
    ball("A One", "X Bowl", 0, wickets=[("A One", "bowled")]),
]}]}
SUPER = {"team": "Mumbai Indians", "super_over": True, "overs": [
    {"over": 0, "deliveries": [ball("A One", "X Bowl", 6)]}]}


@pytest.fixture
def con():
    con = create_db(":memory:")
    insert_match(con, parse_match("1", match([MAIN, SUPER],
                 {"result": "tie", "eliminator": "Delhi Daredevils"})))
    yield con
    con.close()


def test_batter_faces_noballs_not_wides_and_super_over_is_excluded(con):
    assert batting(con, "A One") == [(11, 5, 1)]


def test_bowler_not_charged_for_legbyes_or_credited_with_run_out(con):
    # 4 + 1 wide + 7 off the no-ball + 1 = 13 runs, 4 legal balls, 1 wicket
    assert bowling(con, "X Bowl") == [(4, 13, 1)]


def test_run_out_belongs_to_the_player_who_is_out(con):
    assert con.execute("SELECT player_out_id FROM wickets WHERE wicket_type='run out'"
                       ).fetchall() == [("b2",)]


def test_super_over_decides_winner_of_tie(con):
    assert con.execute("SELECT result, winner FROM matches").fetchone() == ("tie", "Delhi Capitals")


def test_abandoned_match_has_no_winner():
    row = parse_match("2", match([], {"result": "no result"}))["matches"][0]
    assert (row["result"], row["winner"]) == ("no result", None)


def test_same_match_cannot_be_loaded_twice(con):
    with pytest.raises(Exception, match="UNIQUE"):
        insert_match(con, parse_match("1", match([MAIN], {"winner": "Mumbai Indians"})))


def test_six_that_was_run_is_not_counted_as_a_hit(con):
    run_six = ball("A One", "X Bowl", 6)
    run_six["runs"]["non_boundary"] = True
    innings = {"team": "Mumbai Indians", "overs": [{"over": 0, "deliveries": [run_six, ball("A One", "X Bowl", 6)]}]}
    insert_match(con, parse_match("9", match([innings], {"winner": "Mumbai Indians"})))
    assert con.execute("SELECT SUM(six), SUM(runs_batter) FROM ball_facts WHERE match_id = '9'").fetchone() == (1, 12)


def test_names():
    assert clean_team("Kings XI Punjab") == "Punjab Kings"
    assert clean_team("Deccan Chargers") == "Deccan Chargers"
    assert clean_venue("Wankhede Stadium, Mumbai") == "Wankhede Stadium"
    assert clean_venue("Feroz Shah Kotla") == "Arun Jaitley Stadium"
