"""Check the loaded database against rules that must hold and published figures.

    python -m ingest.check
"""

import sqlite3
import sys

from .load import DEFAULT_DB
from .stats import batting, bowling

# Each query returns the rows that break a rule, so an empty result is a pass.
RULES = {
    "extras equal the sum of their types": """
        SELECT * FROM deliveries
        WHERE extras <> wides + noballs + byes + legbyes + penalty""",
    # The source records the target separately from the balls, so this
    # tests that no first-innings run was lost or counted twice.
    "target is first innings total + 1 (no D/L)": """
        SELECT i2.match_id, i2.target_runs, t.total
        FROM innings i2
        JOIN matches m ON m.match_id = i2.match_id AND m.method IS NULL
        JOIN (SELECT match_id, SUM(runs_total) AS total
              FROM ball_facts WHERE innings = 1 GROUP BY match_id) t
          ON t.match_id = i2.match_id
        WHERE i2.innings = 2 AND i2.target_runs <> t.total + 1""",
    "at most 10 wickets in an innings": """
        SELECT match_id, innings FROM wickets WHERE wicket_type <> 'retired hurt'
        GROUP BY match_id, innings HAVING COUNT(*) > 10""",
    # 419155 is a real umpiring error (a seven-ball over), marked as
    # "miscounted_overs" in the source file.
    "at most 120 legal balls in an innings": """
        SELECT match_id, innings, SUM(legal) FROM ball_facts
        WHERE match_id <> '419155'
        GROUP BY match_id, innings HAVING SUM(legal) > 120""",
    "winner is one of the two teams": """
        SELECT match_id FROM matches WHERE winner NOT IN (team_a, team_b)""",
}

# Published career totals (ESPNcricinfo figures, via Wikipedia's list of IPL
# records), after the final on 31 May 2026. Update these with newer data.
PUBLISHED_AS_OF = "2026-05-31"
PUBLISHED_RUNS = {"V Kohli": 9336, "RG Sharma": 7329, "S Dhawan": 6769,
                  "DA Warner": 6565, "KL Rahul": 5815}
PUBLISHED_SIXES = {"CH Gayle": 357, "RG Sharma": 323, "V Kohli": 316, "MS Dhoni": 264,
                   "AB de Villiers": 251}
PUBLISHED_WICKETS = {"YS Chahal": 233, "B Kumar": 226, "SP Narine": 207,
                     "PP Chawla": 192, "R Ashwin": 187, "JJ Bumrah": 187}


def main() -> int:
    con = sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)
    failures = 0

    def report(label, ok, detail=""):
        nonlocal failures
        failures += not ok
        print("PASS" if ok else "FAIL", label, detail)

    for label, sql in RULES.items():
        bad = con.execute(sql).fetchall()
        report(label, not bad, bad[:5] or "")

    latest = con.execute("SELECT MAX(date) FROM matches").fetchone()[0]
    if latest != PUBLISHED_AS_OF:
        print(f"SKIP published totals: data ends {latest}, figures are for {PUBLISHED_AS_OF}")
    else:
        for name, expected in PUBLISHED_RUNS.items():
            got = batting(con, name)[0][0]
            report(f"{name} runs", got == expected, f"{got} (published {expected})")
        for name, expected in PUBLISHED_SIXES.items():
            got = con.execute("SELECT SUM(six) FROM ball_facts JOIN players ON player_id = batter_id "
                              "WHERE name = ?", (name,)).fetchone()[0]
            report(f"{name} sixes", got == expected, f"{got} (published {expected})")
        for name, expected in PUBLISHED_WICKETS.items():
            got = bowling(con, name)[0][2]
            report(f"{name} wickets", got == expected, f"{got} (published {expected})")
    return failures


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
