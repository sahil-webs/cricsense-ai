"""Print a batter's or bowler's record.

    python -m ingest.stats "V Kohli"
"""

import sqlite3
import sys

from .load import DEFAULT_DB

BATTING = """
SELECT SUM(b.runs_batter) AS runs,
       SUM(b.faced)       AS balls,
       (SELECT COUNT(*) FROM wickets w JOIN innings i USING (match_id, innings)
         WHERE w.player_out_id = p.player_id AND i.is_super_over = 0
           AND w.wicket_type NOT IN ('retired hurt', 'retired not out')) AS outs
FROM players p JOIN ball_facts b ON b.batter_id = p.player_id
WHERE p.name = ? GROUP BY p.player_id
"""

BOWLING = """
SELECT SUM(b.legal) AS balls, SUM(b.runs_conceded) AS runs, SUM(b.bowler_wickets) AS wickets
FROM players p JOIN ball_facts b ON b.bowler_id = p.player_id
WHERE p.name = ? GROUP BY p.player_id
"""


def batting(con, name):
    return con.execute(BATTING, (name,)).fetchall()


def bowling(con, name):
    return con.execute(BOWLING, (name,)).fetchall()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    con = sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)
    bat, bowl = batting(con, sys.argv[1]), bowling(con, sys.argv[1])
    if not bat and not bowl:
        sys.exit("No such player. Cricsheet uses initials, for example 'V Kohli'.")
    for runs, balls, outs in bat:
        avg = f"{runs / outs:.2f}" if outs else "-"
        sr = f"{100 * runs / balls:.2f}" if balls else "-"
        print(f"Batting: {runs} runs, {balls} balls, average {avg}, strike rate {sr}")
    for balls, runs, wkts in bowl:
        eco = f"{6 * runs / balls:.2f}" if balls else "-"
        print(f"Bowling: {wkts} wickets, {balls} balls, {runs} runs, economy {eco}")
