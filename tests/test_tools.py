import pytest

from agent.tools import find_player, query_stats, run_tool

pytestmark = pytest.mark.usefixtures("real_data")


@pytest.mark.parametrize("sql", [
    "DELETE FROM players", "DROP TABLE players", "PRAGMA table_info(players)", "ATTACH 'x' AS y",
    "SELECT * FROM sqlite_master", "SELECT 1; DROP TABLE players", "SELECT load_extension('x')",
    "SELECT randomblob(100000000)"])
def test_dangerous_sql_is_blocked(sql):
    assert "error" in run_tool("query_stats", {"sql": sql})


def test_slow_sql_is_stopped():
    result = run_tool("query_stats", {"sql": "SELECT COUNT(*) FROM deliveries a, deliveries b, deliveries c"})
    assert "longer than" in result["error"]


def test_long_results_are_cut_and_say_so():
    result = query_stats("SELECT * FROM players")
    assert len(result["rows"]) == 50 and result["more_rows_not_shown"]


@pytest.mark.parametrize("typed, stored", [
    ("Virat Kohli", "V Kohli"), ("Kholi", "V Kohli"), ("Varun Chakravarthy", "CV Varun"),
    ("Rinku Singh", "RK Singh"), ("Hardik Pandya", "HH Pandya")])
def test_names_people_type(typed, stored):
    assert find_player(typed)["players"][0]["name"] == stored


@pytest.mark.parametrize("typed", ["Shaheen Afridi", "Babar Azam"])
def test_absent_player_is_not_swapped_for_another(typed):
    assert find_player(typed)["players"] == []


def test_bowler_ranking_shows_its_evidence():
    out = run_tool("bowling_options", {"over": 19, "bowlers": ["Starc", "Bumrah", "Nobody Atall"], "batter": "Hardik Pandya"})
    assert [o["bowler"] for o in out["options_best_first"]] == ["JJ Bumrah", "MA Starc"]
    assert out["not_found"] == ["Nobody Atall"]
    assert all("evidence" in o for o in out["options_best_first"])


def test_bad_arguments_come_back_as_text():
    assert "Missing" in run_tool("win_probability", "{}")["error"]
    assert "error" in run_tool("win_probability", "not json")
    assert "No tool" in run_tool("nope", {})["error"]
