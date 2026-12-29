# Step 2: win probability

Goal: given a chase (runs needed, balls left, wickets left), estimate the chance of winning.

## Build log

| Piece | Status |
|---|---|
| Features, baseline, logistic regression | Done |
| Gradient boosting, calibration chart, final test on 2025-26 | Next |
| FastAPI service | After that |

## 1. How it works

```
database -> features.py -> train.py -> win_model.joblib -> predict.py
            match state     learns from      saved          answers one
            before a ball   old matches      model          question
```

- A **feature** is something the model looks at: runs needed, balls left, wickets left, required rate.
- A **label** is the answer it learns from: did the chasing team win?
- **Training** finds how much each feature matters, using past matches.

**Logistic regression** gives each feature a weight, adds them up, and squeezes the total into a
number between 0 and 1. It is simple, fast and easy to explain, so we start there.

## 2. Results on 2023-24 (141 matches the model did not train on)

| Model | Brier | Log loss |
|---|---|---|
| Same guess every ball | 0.2535 | 0.7001 |
| Run-rate baseline | 0.1637 | 0.4994 |
| Logistic regression | **0.1508** | **0.4612** |

Lower is better for both.

- **Brier score:** the average squared gap between the prediction and what happened. Say 90% and win:
  0.01. Say 90% and lose: 0.81.
- **Log loss:** similar, but punishes confident wrong answers much harder.
- **Calibration:** when the model says 60-80%, teams won 77% of the time. A good sign, though the
  20-40% group won 40%, so the model is a little too pessimistic there.

The baseline sees only the required rate. The gain comes from knowing wickets and balls left too.

## 3. The traps we avoided

| Trap | What we did |
|---|---|
| **Leakage:** features include the result of the ball being predicted | Add up only earlier balls (`1 PRECEDING`), with a test |
| **Same match in train and test** | Split by date, so a whole match is on one side |
| **Training on the future** | Train to 2022, check on 2023-24 |
| **Testing again and again on the same data** | 2025-26 stays locked until the final model is chosen |
| **Confusing matches** | Left out ties, abandoned and rain-affected matches |

## 4. Interview questions

**Why start with a baseline?**
A score means nothing alone. 0.1508 is only good because the simple method gets 0.1637.

**Why not use accuracy?**
Accuracy treats 51% and 99% as the same answer. We care whether the probability itself is right.

**How do you know the model is not leaking the result?**
Features use only earlier balls, a unit test checks that on a handmade match, and train and test are
separate matches from separate years.

**You have 105,437 training rows. Is that a lot?**
Less than it looks: they come from 906 matches, and balls in one match share one result. The honest
sample size is closer to the number of matches.

**What can this model not see?**
Who is batting or bowling, the pitch, dew, and the venue. It covers only full 20-over chases.

**How would you improve it?**
Try gradient boosting, then add venue scoring. Keep each only if the 2023-24 score improves.
