"""Compare win probability models on 2023-24, then save the chosen one.

    python -m models.train                 # compare and save
    python -m models.train --final-test    # score the chosen recipe on 2025 onwards
"""

import argparse
import sqlite3

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ingest.load import DEFAULT_DB, ROOT

from .features import FEATURES, STATE, load_chases, season_pars, split_by_time

MODEL_PATH = ROOT / "data" / "win_model.joblib"
CHART_PATH = ROOT / "docs" / "calibration.png"


def logistic():
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))


def boosting():
    # Needing more runs can never help, so the model is not allowed to learn that it does.
    return HistGradientBoostingClassifier(
        learning_rate=0.05, max_iter=200, max_depth=2, min_samples_leaf=500,
        monotonic_cst={"runs_needed": -1, "balls_left": 1, "wickets_left": 1, "required_rate": -1},
        early_stopping=False, random_state=0)


# The baseline sees only the required run rate, like a fan reading the scoreboard.
BASELINE = "run-rate baseline"
CHOSEN = "logistic against par"
CANDIDATES = {
    BASELINE: (logistic, ["required_rate"]),
    "logistic regression": (logistic, STATE),
    CHOSEN: (logistic, FEATURES),
    "gradient boosting": (boosting, STATE),
}


def fit(name: str, df: pd.DataFrame):
    make, cols = CANDIDATES[name]
    return make().fit(df[cols], df["won"])


def predict(name: str, model, df: pd.DataFrame):
    return model.predict_proba(df[CANDIDATES[name][1]])[:, 1]


def show_scores(train: pd.DataFrame, test: pd.DataFrame, names) -> None:
    print(f"Learned from {train.match_id.nunique()} matches, scored on {test.match_id.nunique()}\n")
    print(f"{'model':<22}{'Brier':>8}{'log loss':>10}   (lower is better)")
    for name in names:
        prob = predict(name, fit(name, train), test)
        print(f"{name:<22}{brier_score_loss(test['won'], prob):>8.4f}{log_loss(test['won'], prob):>10.4f}")


def calibration(df: pd.DataFrame, prob, bins: int = 10) -> pd.DataFrame:
    """When the model says 70%, does the team win about 70% of the time?"""
    df = df.assign(said=prob, bin=(prob * bins).astype(int).clip(max=bins - 1))
    return df.groupby("bin").agg(said=("said", "mean"), won=("won", "mean"),
                                 balls=("won", "size"), matches=("match_id", "nunique"))


def draw_calibration(table: pd.DataFrame, seasons: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 5.4), dpi=160)
    ax.plot([0, 1], [0, 1], color="#9c9c9c", lw=1, ls=(0, (4, 4)))
    ax.text(0.71, 0.66, "perfect", color="#666666", fontsize=9, rotation=42)
    ax.plot(table["said"], table["won"], color="#257de0", lw=2, marker="o", ms=8,
            markeredgecolor="white", markeredgewidth=2)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_xlabel("Model's win probability", color="#666666")
    ax.set_ylabel("Share of balls where the chasing team won", color="#666666")
    ax.set_title(f"Is the win probability honest? ({seasons})", loc="left", color="#191919", fontsize=12)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    ax.grid(color="#ececec", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors="#666666")
    fig.tight_layout()
    fig.savefig(CHART_PATH)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--final-test", action="store_true")
    final = ap.parse_args().final_test
    train, valid, test = split_by_time(load_chases())
    seen = pd.concat([train, valid])

    if final:
        show_scores(seen, test, [BASELINE, CHOSEN])
        table = calibration(test, predict(CHOSEN, fit(CHOSEN, seen), test))
        print("\n", table.round(2).to_string())
        draw_calibration(table, "2025-26 seasons")
        print(f"\nChart: {CHART_PATH}")
    else:
        show_scores(train, valid, CANDIDATES)
        # The scores above judge the recipe. The saved model then learns from every match.
        latest_par = season_pars(sqlite3.connect(DEFAULT_DB)).iloc[-1]
        joblib.dump({"model": fit(CHOSEN, pd.concat([seen, test])), "par": latest_par}, MODEL_PATH)
        print(f"\nSaved '{CHOSEN}', learned from all matches. Par for new chases: {latest_par:.0f}")


if __name__ == "__main__":
    main()
