"""Web API and page.

    uvicorn api.main:app --reload
"""

import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agent import graph, llm, tools
from agent.guardrails import MAX_QUESTION
from club import store

from .limits import Limiter, client_ip

logging.basicConfig(level=logging.INFO, format="%(message)s")
for noisy in ("httpx", "LiteLLM"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

app = FastAPI(title="CricSense AI")
# Each question costs money, so there is also a daily limit for everyone together.
ask_minute = Limiter(per_client=10, window=60)
ask_day = Limiter(per_client=100, window=86_400, total=int(os.environ.get("ASK_DAILY_LIMIT", 300)))
general = Limiter(per_client=60, window=60)
signup = Limiter(per_client=5, window=86_400, total=100)


def limit(*limiters: Limiter):
    def check(request: Request):
        for limiter in limiters:
            limiter.check(client_ip(request))
    return Depends(check)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    history: list[Turn] = Field(default=[], max_length=6)


class Chase(BaseModel):
    runs_needed: int = Field(ge=1, le=400)
    balls_left: int = Field(ge=1, le=120)
    wickets_left: int = Field(ge=1, le=10)


class Situation(BaseModel):
    over: int = Field(ge=1, le=20)
    innings: Literal[1, 2]
    wickets_lost: int = Field(ge=0, le=9)
    batter_balls_faced: int = Field(default=0, ge=0, le=120)


class NewTeam(BaseModel):
    name: str = Field(min_length=2, max_length=60, pattern=r"\S")


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health():
    with closing(tools.read_only()) as con:
        matches = con.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    return {"status": "ok", "matches": matches, "assistant_ready": bool(os.environ.get("LLM_MODEL"))}


@app.post("/ask", dependencies=[limit(ask_minute, ask_day)])
def ask(q: Question):
    try:
        return graph.ask(q.question, [t.model_dump() for t in q.history])
    except llm.NotConfigured as err:
        raise HTTPException(503, "The assistant has no LLM key yet. The calculator and club mode still work.") from err


@app.post("/win-probability", dependencies=[limit(general)])
def win_probability(c: Chase):
    return tools.win_probability(**c.model_dump())


@app.post("/next-ball", dependencies=[limit(general)])
def next_ball(s: Situation):
    return tools.next_ball(**s.model_dump())


# ---------------------------------------------------------------- club mode

def club_db():
    with closing(store.connect()) as con:
        yield con


Db = Annotated[sqlite3.Connection, Depends(club_db)]


def current_team(con: Db, x_team_key: Annotated[str, Header()]) -> tuple[int, str]:
    team = store.team_for_key(con, x_team_key)
    if not team:
        raise HTTPException(401, "That team key is not right.")
    return team


Team = Annotated[tuple[int, str], Depends(current_team)]


@app.post("/club/teams", dependencies=[limit(signup)], status_code=201)
def new_team(team: NewTeam, con: Db):
    return {"team": team.name.strip(), "key": store.create_team(con, team.name),
            "note": "Save this key. It is shown only once."}


@app.post("/club/{kind}", dependencies=[limit(general)])
async def upload(kind: Literal["batting", "bowling"], request: Request, team: Team, con: Db):
    body = bytearray()
    async for part in request.stream():  # stop early: never hold a huge file in memory
        body += part
        if len(body) > store.MAX_BYTES:
            raise HTTPException(413, f"File is larger than {store.MAX_BYTES // 1000} KB")
    try:
        rows = store.parse_csv(kind, bytes(body))
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    store.save(con, team[0], kind, rows)
    return {"rows_saved": len(rows)}


@app.get("/club/report", dependencies=[limit(general)])
def club_report(team: Team, con: Db):
    return store.report(con, *team)
