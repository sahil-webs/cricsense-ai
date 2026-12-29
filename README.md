# CricSense AI

A cricket analyst assistant. Numbers come from SQL or a trained model, never from the LLM's memory.

**Status:** step 1 of 7 (data and SQL) is done. Step 2 (win probability) is in progress.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
curl -o data/raw/ipl_json.zip https://cricsheet.org/downloads/ipl_json.zip
python -m ingest.load             # builds data/cricsense.db
python -m ingest.check            # checks it against rules and published totals
python -m ingest.stats "V Kohli"
python -m models.train            # trains and scores the win probability model
python -m models.predict 48 30 7  # 48 runs needed, 30 balls, 7 wickets left
python -m pytest
```

On Windows, activate with `.venv\Scripts\activate`.

## Measured results

| What | Result |
|---|---|
| Data loaded | 1,243 IPL matches, 295,732 balls, 2008 to 31 May 2026 |
| Published career totals matched | 11 of 11 (5 run totals, 6 wicket totals) |
| Win probability, Brier score on 2023-24 (lower is better) | 0.1508, against 0.1637 for a run-rate baseline |

## Known limits

- The win model covers full 20-over chases only, and does not know the players or the pitch.
- IPL only. Players are stored under Cricsheet's names, for example `V Kohli`.
- The published totals in `ingest/check.py` are for one date and are skipped when newer data is loaded.

## Lessons

- [Step 1: data and SQL](docs/01-data-and-sql.md)
- [Step 2: win probability](docs/02-win-probability.md)

## Data credit

Match data from [Cricsheet](https://cricsheet.org), under the
[Open Data Commons Attribution License](http://opendatacommons.org/licenses/by/1.0/).
