"""The tools the LLM may call. Every number in an answer must come from one of these.

The agent, the MCP server and the tests all use the same TOOLS list.
"""

import difflib
import json
import sqlite3
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

import joblib

from ingest.load import DEFAULT_DB
from ingest.names import PLAYER_ALIASES
from models import next_ball as nb
from models import train as win
from models.predict import win_probability as win_prob
from rag.search import search

MAX_ROWS, MAX_SECONDS = 50, 3
TABLES = {"matches", "players", "innings", "deliveries", "wickets", "ball_facts"}


def read_only() -> sqlite3.Connection:
    return sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)


# ---------------------------------------------------------------- SQL

def query_stats(sql: str) -> dict:
    """Run SQL written by the LLM. Four limits apply: read-only file, listed tables, time, rows."""
    con = read_only()

    def allow(action, arg1, arg2, db, source):
        if action == sqlite3.SQLITE_READ:
            return sqlite3.SQLITE_OK if arg1 in TABLES or arg1 == "" else sqlite3.SQLITE_DENY
        ok = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE)
        return sqlite3.SQLITE_OK if action in ok else sqlite3.SQLITE_DENY

    deadline = time.monotonic() + MAX_SECONDS
    con.set_authorizer(allow)
    con.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)  # no giant strings
    try:
        cur = con.execute(sql)
        if cur.description is None:
            raise ValueError("Only SELECT queries are allowed")
        rows = cur.fetchmany(MAX_ROWS + 1)
        return {"columns": [c[0] for c in cur.description], "rows": rows[:MAX_ROWS],
                "more_rows_not_shown": len(rows) > MAX_ROWS}
    except sqlite3.OperationalError as err:
        if "interrupted" in str(err):
            raise ValueError(f"Query took longer than {MAX_SECONDS} seconds") from err
        raise
    finally:
        con.close()


@lru_cache
def _players() -> list[dict]:
    con = read_only()
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT p.player_id, p.name, SUM(role = 'bat') AS balls_batted, SUM(role = 'bowl') AS balls_bowled,
               MIN(year) AS first_year, MAX(year) AS last_year
        FROM (SELECT batter_id AS player_id, 'bat' AS role, substr(date, 1, 4) AS year FROM ball_facts
              UNION ALL SELECT bowler_id, 'bowl', substr(date, 1, 4) FROM ball_facts)
        JOIN players p USING (player_id) GROUP BY player_id""").fetchall()
    con.close()
    return [dict(r) for r in rows]


def _first_name_fits(typed: str, stored: str) -> bool:
    """'Virat' fits 'V' and 'VK'. 'Shaheen' does not fit 'Shahid', which is a full name."""
    if stored.isupper():  # initials
        return stored[0].lower() == typed[0]
    return difflib.SequenceMatcher(None, typed, stored.lower()).ratio() >= 0.8


def find_player(name: str) -> dict:
    """'Virat Kohli' -> 'V Kohli'. The data stores initials, and people do not type them."""
    words = name.replace(".", " ").lower().split()
    if not words:
        raise ValueError("Give a player name")
    target = PLAYER_ALIASES.get(" ".join(words), " ".join(words)).lower()
    exact = [p for p in _players() if p["name"].lower() == target]
    if exact:
        return {"players": exact, "sure": len(exact) == 1}

    surnames = {p["name"].split()[-1].lower() for p in _players()}
    close = [words[-1]] if words[-1] in surnames else difflib.get_close_matches(words[-1], surnames, n=1, cutoff=0.8)
    found = [p for p in _players() if p["name"].split()[-1].lower() in close
             and (len(words) == 1 or any(_first_name_fits(words[0], part) for part in p["name"].split()[:-1]))]
    found.sort(key=lambda p: -(p["balls_batted"] + p["balls_bowled"]))
    return {"players": found[:5], "sure": len(found) == 1}


# ---------------------------------------------------------------- models

@lru_cache
def _model(path: str):
    return joblib.load(path)


def win_probability(runs_needed: int, balls_left: int, wickets_left: int) -> dict:
    prob = win_prob(_model(str(win.MODEL_PATH)), runs_needed, balls_left, wickets_left)
    return {"chasing_team_win_percent": round(100 * prob),
            "required_runs_per_over": round(6 * runs_needed / balls_left, 2),
            "limits": "Learned from IPL 20-over chases and recent scoring levels. Does not know the venue, pitch, batters or bowlers."}


def next_ball(over: int, innings: int, wickets_lost: int, batter_balls_faced: int = 0) -> dict:
    chances = nb.next_ball_chances(_model(str(nb.MODEL_PATH)), over, innings, wickets_lost, batter_balls_faced)
    return {"percent_chance": {k: round(100 * v, 1) for k, v in chances.items()},
            "limits": "Uses the match situation only, not who is batting or bowling."}


# ---------------------------------------------------------------- bowling suggestion

PHASES = {"powerplay": (0, 5), "middle": (6, 14), "death": (15, 19)}
# How many balls of evidence the wider average is worth. A judgement call, not a fitted value.
PHASE_PRIOR, MATCHUP_PRIOR = 120, 60


def _shrink(runs: float, balls: float, prior_rate: float, prior_balls: float) -> float:
    """Pull a small sample towards a wider average: 2 good balls should not beat 200."""
    return (runs + prior_rate * prior_balls) / (balls + prior_balls)


def bowling_options(over: int, bowlers: list[str], batter: str | None = None) -> dict:
    """Rank the given bowlers by expected runs for this over, with the evidence behind each one."""
    if not 1 <= over <= 20:
        raise ValueError("over must be 1-20")
    if not 1 <= len(bowlers) <= 11:
        raise ValueError("Give 1 to 11 bowlers")
    phase, (lo, hi) = next((n, r) for n, r in PHASES.items() if r[0] <= over - 1 <= r[1])
    con = read_only()
    totals = "SELECT COALESCE(SUM(runs_conceded), 0), COALESCE(SUM(legal), 0), COALESCE(SUM(bowler_wickets), 0) FROM ball_facts"
    # Scoring has risen over the years, so compare with the recent league, from 2023.
    league = con.execute(f"{totals} WHERE over BETWEEN ? AND ? AND date >= '2023'", (lo, hi)).fetchone()
    league_rate = league[0] / league[1]

    def resolve(name):
        hits = find_player(name)["players"]
        return hits[0] if hits else None

    bat = resolve(batter) if batter else None
    if batter and not bat:
        raise ValueError(f"No player found for {batter}")
    options, unknown = [], []
    for name in bowlers:
        b = resolve(name)
        if not b or not b["balls_bowled"]:
            unknown.append(name)
            continue
        runs, balls, wkts = con.execute(
            f"{totals} WHERE bowler_id = ? AND over BETWEEN ? AND ? AND date >= '2023'",
            (b["player_id"], lo, hi)).fetchone()
        rate = _shrink(runs, balls, league_rate, PHASE_PRIOR)
        row = {"bowler": b["name"], f"{phase}_balls_since_2023": balls, f"{phase}_runs": runs,
               f"{phase}_wickets": wkts}
        if bat:
            m_runs, m_balls, m_wkts = con.execute(
                f"{totals} WHERE bowler_id = ? AND batter_id = ?", (b["player_id"], bat["player_id"])).fetchone()
            rate = _shrink(m_runs, m_balls, rate, MATCHUP_PRIOR)
            row |= {"balls_to_batter_all_seasons": m_balls, "runs_to_batter": m_runs, "times_dismissed_batter": m_wkts}
        support = balls + (row.get("balls_to_batter_all_seasons") or 0)
        row |= {"expected_runs_this_over": round(6 * rate, 1),
                "evidence": "strong" if support >= 300 else "moderate" if support >= 90 else "weak"}
        options.append(row)
    con.close()
    options.sort(key=lambda r: r["expected_runs_this_over"])
    return {"phase": phase, "batter": bat and bat["name"], "league_runs_per_over_in_phase": round(6 * league_rate, 1),
            "options_best_first": options, "not_found": unknown,
            "limits": "Ranks by expected runs only. Does not know overs left, form today, pitch or dew."}


def search_rules(query: str) -> dict:
    hits = search(query)
    if not hits:
        return {"passages": [], "note": "No source fits this question. Say you don't know."}
    return {"passages": hits}


# ---------------------------------------------------------------- registry

@dataclass(frozen=True)
class Tool:
    fn: Callable[..., dict]
    description: str
    properties: dict
    required: tuple[str, ...]

    def schema(self) -> dict:
        return {"type": "object", "properties": self.properties, "required": list(self.required),
                "additionalProperties": False}


def _int(text: str) -> dict:
    return {"type": "integer", "description": text}


def _str(text: str) -> dict:
    return {"type": "string", "description": text}


TOOLS = {
    "find_player": Tool(find_player,
        "Find a player's id and stored name. The database uses initials ('V Kohli'), so call this before "
        "query_stats whenever the question names a player. Results are sorted by balls played. If 'sure' is "
        "false and the years do not settle who is meant, say which player you used. An empty list means not in the data.",
        {"name": _str("Player name as the user typed it")}, ("name",)),
    "query_stats": Tool(query_stats,
        "Run one read-only SQLite SELECT over IPL ball-by-ball data. Use for any historical statistic.",
        {"sql": _str("A single SELECT statement")}, ("sql",)),
    "win_probability": Tool(win_probability,
        "Chance that the chasing team wins an IPL 20-over match from this state.",
        {"runs_needed": _int("Runs still needed"), "balls_left": _int("Legal balls left, 1-120"),
         "wickets_left": _int("Wickets in hand, 1-10. If the user did not say, ask them")},
        ("runs_needed", "balls_left", "wickets_left")),
    "next_ball": Tool(next_ball,
        "Chance of a dot, one, two or three, four, six, wicket or extra on the next ball.",
        {"over": _int("Over being bowled, 1-20"), "innings": _int("1 or 2"),
         "wickets_lost": _int("Wickets already lost, 0-9"),
         "batter_balls_faced": _int("Balls the batter has faced, 0 if unknown")},
        ("over", "innings", "wickets_lost")),
    "bowling_options": Tool(bowling_options,
        "Rank named bowlers for an over, with the evidence for each. Needs the bowlers' names: ask if missing.",
        {"over": _int("Over to be bowled, 1-20"),
         "bowlers": {"type": "array", "items": {"type": "string"}, "description": "Bowlers available"},
         "batter": _str("Batter on strike, if known")}, ("over", "bowlers")),
    "search_rules": Tool(search_rules,
        "Search articles on cricket rules and terms (dismissals, extras, powerplay, super over, DLS, reviews).",
        {"query": _str("What to look up")}, ("query",)),
}


def run_tool(name: str, arguments: str | dict) -> dict:
    """Never raises: the LLM gets the error as text, so it can correct itself."""
    try:
        args = json.loads(arguments or "{}") if isinstance(arguments, str) else arguments
        if name not in TOOLS:
            raise ValueError(f"No tool called {name}. Choose from {', '.join(TOOLS)}")
        tool = TOOLS[name]
        unknown, missing = set(args) - set(tool.properties), set(tool.required) - set(args)
        if unknown or missing:
            raise ValueError(f"Wrong arguments. Missing: {sorted(missing)}. Unknown: {sorted(unknown)}")
        return tool.fn(**args)
    except Exception as err:
        return {"error": f"{type(err).__name__}: {err}"}
