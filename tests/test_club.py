import pytest

from club import store

BAT = b"date,opponent,player,runs,balls,out\n"


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("CLUB_DB", str(tmp_path / "club.db"))
    con = store.connect()
    yield con
    con.close()


def upload(con, key, kind, raw):
    team = store.team_for_key(con, key)
    store.save(con, team[0], kind, store.parse_csv(kind, raw))
    return store.report(con, *team)


def test_teams_cannot_see_each_other(con):
    a, b = store.create_team(con, "A"), store.create_team(con, "B")
    upload(con, a, "batting", BAT + b"2026-01-01,X,Secret,50,30,yes\n")
    assert store.report(con, *store.team_for_key(con, b))["batting"] == []
    assert store.team_for_key(con, "wrong") is None
    assert a not in str(con.execute("SELECT * FROM teams").fetchall())


def test_same_match_twice_is_not_doubled(con):
    key = store.create_team(con, "A")
    raw = BAT + b"2026-01-01,X,P,50,30,yes\n"
    upload(con, key, "batting", raw)
    assert upload(con, key, "batting", raw)["batting"][0]["runs"] == 50


def test_little_data_gives_no_suggestion(con):
    r = upload(con, store.create_team(con, "A"), "batting", BAT + b"2026-01-01,X,P,50,30,yes\n")
    assert r["openers"]["players"] == [] and "Too little data" in r["share_text"]


def test_sample_files_work(con):
    key = store.create_team(con, "A")
    here = store.Path(store.__file__).with_name("sample")
    upload(con, key, "batting", (here / "batting.csv").read_bytes())
    r = upload(con, key, "bowling", (here / "bowling.csv").read_bytes())
    assert r["openers"]["players"] == ["Player C", "Player A"]
    assert r["last_over_bowler"]["players"] == ["Player D"]


@pytest.mark.parametrize("raw, problem", [
    (b"name,runs\nx,1\n", "Columns must be"), (BAT, "no rows"),
    (BAT + b"01/02/2026,X,P,5,3,yes\n", "Line 2: date"), (BAT + b"2026-01-01,X,P,abc,3,yes\n", "Line 2: runs"),
    (BAT + b"2026-01-01,X,P,-5,3,yes\n", "between"), (BAT + b"2026-01-01,X,P,5,3\n", "number of columns"),
    (b"\xff\xfe\x00", "UTF-8")])
def test_bad_files_explain_themselves(raw, problem):
    with pytest.raises(ValueError, match=problem):
        store.parse_csv("batting", raw)


def test_overs_are_not_decimals():
    assert store._overs_to_balls("3.4") == 22
    with pytest.raises(ValueError):
        store._overs_to_balls("3.7")
