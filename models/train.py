"""Train win probability models and compare them with a run-rate baseline.

    python -m models.train
"""

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ingest.load import ROOT

from .features import FEATURES, load_chases, split_by_time

MODEL_PATH = ROOT / "data" / "win_model.joblib"

# The baseline sees only the required run rate, like a fan reading the scoreboard.
CANDIDATES = {
    "run-rate baseline": ["required_rate"],
    "logistic regression": FEATURES,
}


def main() -> None:
    train, valid, _ = split_by_time(load_chases())
    print(f"Train: {train.match_id.nunique()} matches, {len(train)} balls")
    print(f"Check: {valid.match_id.nunique()} matches, {len(valid)} balls\n")

    print(f"{'model':<22}{'Brier':>8}{'log loss':>10}   (lower is better)")
    always = [train["won"].mean()] * len(valid)
    print(f"{'same guess every ball':<22}{brier_score_loss(valid['won'], always):>8.4f}"
          f"{log_loss(valid['won'], always):>10.4f}")
    for name, cols in CANDIDATES.items():
        model = make_pipeline(StandardScaler(), LogisticRegression())
        model.fit(train[cols], train["won"])
        prob = model.predict_proba(valid[cols])[:, 1]
        print(f"{name:<22}{brier_score_loss(valid['won'], prob):>8.4f}"
              f"{log_loss(valid['won'], prob):>10.4f}")

    joblib.dump(model, MODEL_PATH)  # the last candidate, which uses every feature

    # Calibration: when the model says 70%, does the team win about 70% of the time?
    print("\nmodel says   actually won   balls")
    bins = valid.assign(prob=prob, bin=(prob * 5).astype(int).clip(max=4))
    for b, g in bins.groupby("bin"):
        print(f"{20 * b:>3}-{20 * b + 20:>3}%   {g['won'].mean():>10.0%}   {len(g):>7}")


if __name__ == "__main__":
    main()
