import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api.limits import Limiter
from api.main import app

client = TestClient(app)


def test_page_and_validation(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert "CricSense" in client.get("/").text
    assert client.post("/win-probability", json={"runs_needed": 5, "balls_left": 0, "wickets_left": 3}).status_code == 422
    assert client.post("/ask", json={"question": "x" * 501}).status_code == 422


def test_predictions_and_missing_key(real_data, monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    easy = client.post("/win-probability", json={"runs_needed": 5, "balls_left": 30, "wickets_left": 8}).json()
    assert easy["chasing_team_win_percent"] > 90
    ball = client.post("/next-ball", json={"over": 5, "innings": 1, "wickets_lost": 1}).json()
    assert sum(ball["percent_chance"].values()) == pytest.approx(100, abs=0.5)
    assert client.get("/health").json()["status"] == "ok"
    assert client.post("/ask", json={"question": "hi"}).status_code == 503


def test_club_needs_the_right_key(tmp_path, monkeypatch):
    monkeypatch.setenv("CLUB_DB", str(tmp_path / "c.db"))
    key = client.post("/club/teams", json={"name": "Test CC"}).json()["key"]
    good = {"X-Team-Key": key}
    csv = "date,opponent,player,runs,balls,out\n2026-01-01,X,P,50,30,yes\n"
    assert client.post("/club/batting", content=csv, headers=good).json() == {"rows_saved": 1}
    assert client.post("/club/batting", content="bad", headers=good).status_code == 422
    assert client.post("/club/batting", content="x" * 200_001, headers=good).status_code == 413
    assert client.get("/club/report", headers=good).json()["batting"][0]["runs"] == 50
    assert client.get("/club/report", headers={"X-Team-Key": "guess"}).status_code == 401


def test_limits():
    one = Limiter(per_client=2, window=60, total=3)
    one.check("a"), one.check("a"), one.check("b")
    for who in ("a", "c"):
        with pytest.raises(HTTPException):
            one.check(who)
