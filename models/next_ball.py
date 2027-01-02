"""Chance of each result on the next ball.

    python -m models.next_ball             # compare with simple methods and save

Two simple methods live here. next_ball_gru.py compares them with a neural network.
"""

import sqlite3

import joblib
import pandas as pd
from sklearn.compose import make_column_transformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ingest.load import DEFAULT_DB, ROOT

MODEL_PATH = ROOT / "data" / "next_ball.joblib"
OUTCOMES = ["dot", "one", "two or three", "four", "six", "wicket", "extra"]
FEATURES = ["over", "innings", "wickets_lost", "batter_balls"]

BALLS = """
SELECT b.match_id, b.date, b.innings, b.over, b.ball, b.batter_id, b.bowler_id,
       COALESCE(SUM(out_now) OVER earlier, 0) AS wickets_lost,
       COALESCE(SUM(faced) OVER (PARTITION BY b.match_id, b.innings, b.batter_id ORDER BY b.over, b.ball
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS batter_balls,
       CASE WHEN out_now > 0 THEN 5
            WHEN wides + noballs > 0 THEN 6
            WHEN runs_batter = 0 THEN 0
            WHEN runs_batter = 1 THEN 1
            WHEN runs_batter <= 3 THEN 2
            WHEN runs_batter <= 5 THEN 3
            ELSE 4 END AS outcome
FROM (SELECT f.*, (SELECT COUNT(*) FROM wickets w
                    WHERE w.match_id = f.match_id AND w.innings = f.innings AND w.over = f.over
                      AND w.ball = f.ball AND w.wicket_type NOT IN ('retired hurt', 'retired not out')) AS out_now
      FROM ball_facts f) b
WINDOW earlier AS (PARTITION BY b.match_id, b.innings ORDER BY b.over, b.ball
                   ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
ORDER BY b.date, b.match_id, b.innings, b.over, b.ball
"""


def load_balls() -> pd.DataFrame:
    con = sqlite3.connect(f"file:{DEFAULT_DB}?mode=ro", uri=True)
    return pd.read_sql(BALLS, con)


def situation_model():
    return make_pipeline(
        make_column_transformer(
            (OneHotEncoder(), ["over"]),
            (StandardScaler(), ["innings", "wickets_lost", "batter_balls"])),
        LogisticRegression(max_iter=1000))


def next_ball_chances(model, over: int, innings: int, wickets_lost: int, batter_balls: int) -> dict[str, float]:
    """`over` is the over being bowled, 1 to 20, as people say it."""
    if not (1 <= over <= 20 and innings in (1, 2) and 0 <= wickets_lost <= 9 and 0 <= batter_balls <= 120):
        raise ValueError("Need over 1-20, innings 1 or 2, wickets lost 0-9 and batter balls 0-120")
    row = pd.DataFrame([[over - 1, innings, wickets_lost, batter_balls]], columns=FEATURES)
    return dict(zip(OUTCOMES, model.predict_proba(row)[0].round(3).tolist()))


def main() -> None:
    balls = load_balls()
    train, valid = balls[balls.date < "2023"], balls[(balls.date >= "2023") & (balls.date < "2025")]
    labels = range(len(OUTCOMES))
    share = train["outcome"].value_counts(normalize=True).sort_index()
    print(f"{len(train)} balls to learn from, {len(valid)} to score\nlog loss, lower is better")
    print(f"same guess every ball   {log_loss(valid.outcome, [share] * len(valid), labels=labels):.4f}")
    model = situation_model().fit(train[FEATURES], train["outcome"])
    print(f"match situation         {log_loss(valid.outcome, model.predict_proba(valid[FEATURES]), labels=labels):.4f}")
    joblib.dump(situation_model().fit(balls[balls.date < "2025"][FEATURES], balls[balls.date < "2025"]["outcome"]), MODEL_PATH)
    print(f"Saved {MODEL_PATH.name}, learned from all matches before 2025")


if __name__ == "__main__":
    main()
