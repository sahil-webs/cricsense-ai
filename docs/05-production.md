# Step 5: production

Goal: run it for real people, safely, and know when it fails.

## 1. The parts

| Part | File | Why |
|---|---|---|
| Web API | `api/main.py` | FastAPI checks every input against a declared shape and rejects bad ones |
| Limits | `api/limits.py` | 10 questions a minute each, 300 a day for everyone, so a bill cannot run away |
| Guardrails | `agent/guardrails.py` | Before: betting and length. After: numbers with no source |
| Tracing | `agent/tracing.py` | One record per question: steps, time, errors, tokens, cost |
| Evaluation | `evals/` | 50 questions with known answers |
| Docker | `Dockerfile` | Packs code, data and models, so it runs the same everywhere |
| CI | `.github/workflows/tests.yml` | Every push builds the data, runs the tests, and builds and starts the image |

## 2. Evaluation

`python -m evals.run` asks the real agent all 50 questions. For each it records: right tool, right answer, time, cost.
Expected stats come from SQL written by hand, so they stay right when new matches arrive.

Without this you cannot know whether a new prompt or model made things better or worse.

## 3. Deploy on Azure

Install the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) and run these in the project folder.
Azure can charge you: check the current free offer, and set a budget alert in the portal under Cost Management first.

```bash
az login
```

```bash
az containerapp up --name cricsense --resource-group cricsense-rg --location centralindia --source . --ingress external --target-port 8000
```

```bash
az containerapp update --name cricsense --resource-group cricsense-rg --cpu 1 --memory 2Gi --min-replicas 0 --max-replicas 1
```

Store the LLM key as a secret, then point the variable at it (shown for Gemini):

```bash
az containerapp secret set --name cricsense --resource-group cricsense-rg --secrets llm-key=YOUR_KEY
```

```bash
az containerapp update --name cricsense --resource-group cricsense-rg --set-env-vars LLM_MODEL=gemini/gemini-flash-latest GEMINI_API_KEY=secretref:llm-key
```

- `--max-replicas 1` matters: limits and club data live inside one container.
- `--min-replicas 0` stops the container when idle. It is cheaper, but the first visit is slow.
- **Club data is lost when the container restarts.** Before real teams rely on it, move club tables to PostgreSQL.
- Delete everything when finished: `az group delete --name cricsense-rg`.

These commands have not been run yet, because they need your Azure account.

## 4. Interview questions

**What is Docker for?** It packs the app with everything it needs, so "works on my machine" means it works anywhere.

**What does CI do?** It runs the checks on every push, so a mistake is found before users find it.

**How do you control LLM cost?** Refuse early, limit steps, limit answer length, limit requests, and record cost per question.

**What happens when the LLM provider is down?** Retries, then a fallback model, then a clear message. The calculator still works.

**What would you change for 1,000 users?** PostgreSQL for club data, Redis for shared limits and cached answers, several
containers, a tracing service with alerts, and a queue if answers take long.
