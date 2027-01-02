"""Win probability for a chase.

    python -m models.predict RUNS_NEEDED BALLS_LEFT WICKETS_LEFT
"""

import argparse

import joblib
import pandas as pd

from .features import FEATURES, add_rates
from .train import MODEL_PATH


def win_probability(saved: dict, runs_needed: int, balls_left: int, wickets_left: int) -> float:
    if runs_needed < 1 or not 1 <= balls_left <= 120 or not 1 <= wickets_left <= 10:
        raise ValueError("Need runs of 1 or more, balls 1-120 and wickets 1-10")
    state = add_rates(pd.DataFrame([{
        "runs_needed": runs_needed, "balls_left": balls_left, "wickets_left": wickets_left}]), saved["par"])
    return float(saved["model"].predict_proba(state[FEATURES])[0, 1])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ("runs_needed", "balls_left", "wickets_left"):
        ap.add_argument(arg, type=int)
    args = ap.parse_args()
    if not MODEL_PATH.exists():
        ap.exit(1, "No model yet. Run: python -m models.train\n")
    try:
        prob = win_probability(joblib.load(MODEL_PATH), **vars(args))
    except ValueError as err:
        ap.error(str(err))
    print(f"Chasing team wins: {prob:.0%}")
