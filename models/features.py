"""One row per ball of every chase: the match state just BEFORE that ball, and who won."""

import sqlite3

import numpy as np
import pandas as pd

from ingest.load import DEFAULT_DB

STATE = ["runs_needed", "balls_left", "wickets_left", "required_rate"]
# 12 an over was very hard in 2009 and is common now. So we also measure the chase against
# "par": the average first innings of the season BEFORE, which is known before the match.
# The log says that going from 6 to 12 an over hurts more than going from 30 to 36.
FEATURES = ["need_vs_par", "balls_left", "wickets_left", "rate_vs_par", "log_rate_vs_par"]

# ROWS ... 1 PRECEDING adds up only earlier balls. Including the current ball
# would leak its result into the features.
CHASES = """
WITH chase AS (
    SELECT b.*, i.target_runs, m.winner,
           (SELECT COUNT(*) FROM wickets w
             WHERE w.match_id = b.match_id AND w.innings = b.innings
               AND w.over = b.over AND w.ball = b.ball
               AND w.wicket_type NOT IN ('retired hurt', 'retired not out')) AS wickets_fallen
    FROM ball_facts b
    JOIN innings i USING (match_id, innings)
    JOIN matches m USING (match_id)
    WHERE b.innings = 2
      AND m.result = 'win'          -- ties and abandoned matches have no clear label
      AND m.method IS NULL          -- rain-changed targets are a different problem
      AND i.target_overs = 20
)
SELECT match_id, date, over, ball,
       target_runs - COALESCE(SUM(runs_total) OVER earlier, 0)   AS runs_needed,
       120         - COALESCE(SUM(legal) OVER earlier, 0)        AS balls_left,
       10          - COALESCE(SUM(wickets_fallen) OVER earlier, 0) AS wickets_left,
       winner = batting_team                                     AS won
FROM chase
WINDOW earlier AS (PARTITION BY match_id ORDER BY over, ball
                   ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
ORDER BY date, match_id, over, ball
"""


PAR = """
SELECT CAST(substr(date, 1, 4) AS INTEGER) AS year, AVG(total) AS par
FROM (SELECT b.match_id, b.date, SUM(b.runs_total) AS total
      FROM ball_facts b JOIN matches m USING (match_id)
      WHERE b.innings = 1 AND m.result = 'win' AND m.method IS NULL GROUP BY b.match_id)
GROUP BY year ORDER BY year
"""


def add_rates(df: pd.DataFrame, par) -> pd.DataFrame:
    """`par` is one number, or one per row."""
    rate = 6 * df["runs_needed"] / df["balls_left"]
    return df.assign(required_rate=rate, need_vs_par=df["runs_needed"] / par,
                     rate_vs_par=rate / (par / 20), log_rate_vs_par=np.log(rate / (par / 20)))


def season_pars(con: sqlite3.Connection) -> pd.Series:
    return pd.read_sql(PAR, con).set_index("year")["par"]


def load_chases(con: sqlite3.Connection | None = None) -> pd.DataFrame:
    if con is None:
        con = sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)
    df = pd.read_sql(CHASES, con)
    df = df[df["balls_left"] > 0]  # a miscounted over can leave an extra ball at the end
    pars = season_pars(con)
    # shift() gives each season the par of the one before. The first season has none, so it uses its own.
    before = pars.shift().fillna(pars.iloc[0])
    return add_rates(df, df["date"].str[:4].astype(int).map(before))


def split_by_time(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Learn from the past, choose on 2023-24, and keep 2025 onwards for one final test."""
    train = df[df["date"] < "2023"]
    valid = df[(df["date"] >= "2023") & (df["date"] < "2025")]
    test = df[df["date"] >= "2025"]
    return train, valid, test
