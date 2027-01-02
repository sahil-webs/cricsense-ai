# CricSense AI

[![tests](https://github.com/sahil-webs/cricsense-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/sahil-webs/cricsense-ai/actions/workflows/tests.yml)

A cricket analyst assistant. Ask about a player, a live chase or a rule, and it answers from ball-by-ball
data, trained models and documents. **Numbers come from SQL or a model, never from the LLM's memory**, and
a check after every answer looks for numbers that have no source.

```
Web page -> FastAPI -> question check -> LangGraph agent <-> LiteLLM <-> any LLM
                                              |
      +-------------+--------------+----------+-------+-----------------+
  find_player   query_stats   win_probability     bowling_options   search_rules
                (SQL, read-    next_ball          (ranked, with     (meaning +
                 only)         (models)            evidence)         keyword search)
                                              |
                                 number check -> answer + trace
Club mode: separate database, one secret key per team. MCP server: the same tools for other AI apps.
```

## Measured results

| What | Result |
|---|---|
| Data | 1,243 IPL matches, 295,732 balls, 2008 to 31 May 2026 |
| Published career figures matched | 16 of 16 |
| Win probability, Brier score on 2025-26 (lower is better) | **0.1153**, against 0.1425 for a run-rate baseline ([a note on this](docs/02-win-probability.md#the-final-test-and-what-went-wrong)) |
| Next ball, log loss on 2023-24 (lower is better) | 1.637 same guess, 1.595 match situation, 1.582 neural network |
| Rule search, held-out questions | right article 10 of 12; silent on 6 of 6 off-topic questions |
| Full assistant on 50 questions | not measured yet: needs an LLM key (`python -m evals.run`) |

![Calibration chart](docs/calibration.png)

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
curl -o data/raw/ipl_json.zip https://cricsheet.org/downloads/ipl_json.zip
python -m ingest.load          # database
python -m ingest.check         # compare with published figures
python -m models.train         # win probability
python -m models.next_ball     # next ball
python -m rag.search           # rules index
uvicorn api.main:app           # open http://localhost:8000
```

The calculator and club mode work without any key. For the assistant, set two variables in the same terminal
before the last command. This example uses Google Gemini, with a key from
[Google AI Studio](https://aistudio.google.com/apikey).

Windows PowerShell:

```powershell
$env:LLM_MODEL = "gemini/gemini-flash-latest"
$env:GEMINI_API_KEY = "your-key"
```

Mac or Linux:

```bash
export LLM_MODEL=gemini/gemini-flash-latest
export GEMINI_API_KEY=your-key
```

For another provider, change both: [LiteLLM's docs](https://docs.litellm.ai/docs/providers) list the names.
Never commit a key.

Other commands:

| Command | What it does |
|---|---|
| `python -m pytest` | Tests. No key needed |
| `python -m evals.rag_eval` | Scores rule search |
| `python -m evals.run` | Asks the real assistant 50 questions and scores it |
| `python -m agent.tracing` | Summary of questions, time, errors and cost |
| `python -m mcp_server.server` | MCP server for apps such as Claude Desktop |

## Known limits

- IPL only. The win model covers full 20-over chases and does not know the players, venue or pitch.
- The number check finds numbers with no source. It cannot tell if a real number is used for the wrong thing.
- Bowling suggestions rank by expected runs. How far small samples are pulled to the average is a judgement.
- Club data is a SQLite file. On a host that resets its disk, it is lost at restart. See [deployment](docs/05-production.md).
- Request limits are held in memory, so they work for one server.

## Lessons

Each one explains the step from scratch, with interview questions and how to optimise it:
[1 Data](docs/01-data-and-sql.md) ·
[2 Win probability](docs/02-win-probability.md) ·
[3 Agent](docs/03-agent.md) ·
[4 RAG](docs/04-rag.md) ·
[5 Production](docs/05-production.md) ·
[6 Next ball and MCP](docs/06-advanced.md) ·
[7 Club mode](docs/07-club-mode.md)

## Credits

Match data from [Cricsheet](https://cricsheet.org), under the
[Open Data Commons Attribution License](http://opendatacommons.org/licenses/by/1.0/). The articles in `rag/docs`
are from Wikipedia, converted to plain text, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/);
each file links to its source version.
