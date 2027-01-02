# Step 2: win probability

Goal: given a chase (runs needed, balls left, wickets left), estimate the chance of winning.

## 1. How it works

```
database -> features.py -> train.py -> win_model.joblib -> predict.py / the agent
            match state     learns from      saved
            before a ball   old matches      model
```

- A **feature** is something the model looks at. A **label** is the answer it learns from: did the chasers win?
- **Logistic regression** gives each feature a weight, adds them up, and squeezes the total to between 0 and 1.
- **Gradient boosting** builds many small decision trees, each one fixing the mistakes of those before it.
- **Brier score** is the average squared gap between the prediction and what happened. Lower is better.
- **Log loss** is similar, but punishes confident wrong answers much harder.
- **Calibration:** when the model says 70%, does the team win about 70% of the time?

## 2. Choosing the model (scored on 2023-24)

| Model | Brier | Log loss |
|---|---|---|
| Run-rate baseline | 0.1637 | 0.4994 |
| Logistic regression | 0.1508 | 0.4612 |
| Gradient boosting | 0.1498 | 0.4551 |
| **Logistic against par** (chosen) | **0.1441** | **0.4392** |

The fancier model barely helped. A better **feature** helped much more.

## The final test, and what went wrong

This is the best story in the project. Learn it well.

1. I chose a model on 2023-24, then tested it once on 2025-26. It scored 0.1418. The baseline scored 0.1425,
   so the model had **almost no advantage**. When it said 45%, teams won 72% of the time.
2. I looked for the cause. The average target had risen from about 165 to 197. Old seasons taught the model that
   big chases fail, and that was no longer true. This is called **data drift**.
3. The fix: measure each chase against **par**, the average first innings of the season *before*. That number
   is known before the match, so it does not leak.
4. I chose the fix using seasons up to 2024 only, training on earlier years and scoring the next one. The Brier
   score there went from 0.1500 to 0.1482, and on 2022-24 from 0.1448 to 0.1420.
5. On 2025-26 it then scored **0.1153** against 0.1425 for the baseline.

**Be honest about step 5.** It was the second look at the test seasons, and the first look gave me the idea. So
0.1153 is probably a little optimistic. The clean proof will be the 2027 season. The chart also shows the model is
still a bit too cautious: teams it gives 75% win about 87% of the time.

## 3. Traps avoided

| Trap | What we did |
|---|---|
| Features include the ball being predicted | Add up only earlier balls (`1 PRECEDING`), with a test |
| Balls of one match in both train and test | Split by date, so a match is on one side only |
| Training on the future | Always train on earlier seasons |
| Model learns nonsense ("more runs needed is better") | Checked that the chance never rises with runs needed, or falls with wickets |
| Confusing matches | Left out ties, abandoned and rain-affected matches |

## 4. Read the code

`models/features.py`: `CHASES` builds the match state, `PAR` finds each season's average, and `add_rates` combines
them. In `load_chases`, `pars.shift()` gives each season the par of the one before. That one word prevents a leak.

## 5. Interview questions

**Why start with a baseline?** A score means nothing alone. The baseline exposed that my first model had no edge in 2025-26.

**Why not accuracy?** It treats 51% and 99% as the same answer. We care whether the probability is right.

**Why logistic regression over gradient boosting?** It scored better with the right features, is easier to explain,
and gives smooth answers.

**How do you know nothing leaks?** Only earlier balls, only earlier seasons, par from the season before, and a unit test.

**Is 137,887 balls a lot of data?** Less than it looks. Balls in one match share one result, so the honest size is
nearer 1,185 matches.

**How would you watch this in production?** Recalculate the Brier score and calibration after each season. Alert if
it moves towards the baseline. That is how you catch drift.

## 6. How to improve it

Add the strength of the batters left, the bowlers' remaining overs, and the venue's par. Keep each only if it helps
on seasons it has not seen.
