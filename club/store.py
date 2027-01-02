"""Club mode: each team uploads its own scorecards and sees only its own numbers.

Club data lives in its own database file. The LLM's SQL tool opens a different file,
so no question, however clever, can reach another team's data.
"""

import csv
import datetime
import hashlib
import io
import os
import secrets
import sqlite3
from pathlib import Path

from ingest.load import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    team_id INTEGER PRIMARY KEY, name TEXT NOT NULL, key_hash TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS batting_cards (
    team_id INTEGER NOT NULL REFERENCES teams, date TEXT NOT NULL, opponent TEXT NOT NULL, player TEXT NOT NULL,
    runs INTEGER NOT NULL, balls INTEGER NOT NULL, out INTEGER NOT NULL,
    PRIMARY KEY (team_id, date, opponent, player));
CREATE TABLE IF NOT EXISTS bowling_cards (
    team_id INTEGER NOT NULL REFERENCES teams, date TEXT NOT NULL, opponent TEXT NOT NULL, player TEXT NOT NULL,
    balls INTEGER NOT NULL, runs INTEGER NOT NULL, wickets INTEGER NOT NULL,
    PRIMARY KEY (team_id, date, opponent, player));
"""
COLUMNS = {
    "batting": ["date", "opponent", "player", "runs", "balls", "out"],
    "bowling": ["date", "opponent", "player", "overs", "runs", "wickets"],
}
MAX_BYTES, MAX_ROWS = 200_000, 2_000
MIN_INNINGS, MIN_OVERS = 3, 6  # below this we say "too little data"


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(Path(os.environ.get("CLUB_DB", ROOT / "data" / "club.db")), timeout=10, check_same_thread=False)  # one request, possibly two threads
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    return con


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_team(con, name: str) -> str:
    """Return the team's secret key. Only its hash is stored, so a leaked database does not leak keys."""
    key = secrets.token_urlsafe(24)
    with con:
        con.execute("INSERT INTO teams (name, key_hash) VALUES (?, ?)", (name.strip(), _hash(key)))
    return key


def team_for_key(con, key: str) -> tuple[int, str] | None:
    return con.execute("SELECT team_id, name FROM teams WHERE key_hash = ?", (_hash(key),)).fetchone()


def _whole(row: dict, col: str, top: int) -> int:
    try:
        value = int(row[col])
    except ValueError:
        raise ValueError(f"{col} must be a whole number, not '{row[col][:30]}'") from None
    if not 0 <= value <= top:
        raise ValueError(f"{col} must be between 0 and {top}")
    return value


def _overs_to_balls(text: str) -> int:
    """'3.4' means 3 overs and 4 balls, which is 22 balls."""
    overs, _, balls = text.partition(".")
    if not overs.isdigit() or (balls or "0") not in "012345" or int(overs) > 50:
        raise ValueError(f"overs must look like 4 or 3.4, not '{text[:30]}'")
    return 6 * int(overs) + int(balls or 0)


def parse_csv(kind: str, raw: bytes) -> list[dict]:
    if kind not in COLUMNS:
        raise ValueError("kind must be batting or bowling")
    if len(raw) > MAX_BYTES:
        raise ValueError(f"File is larger than {MAX_BYTES // 1000} KB")
    try:
        text = raw.decode("utf-8-sig")  # Excel adds an invisible mark at the start
    except UnicodeDecodeError:
        raise ValueError("Save the file as CSV UTF-8 and try again") from None
    reader = csv.DictReader(io.StringIO(text))
    header = [(h or "").strip().lower() for h in reader.fieldnames or []]
    if sorted(header) != sorted(COLUMNS[kind]):
        raise ValueError(f"Columns must be: {', '.join(COLUMNS[kind])}")
    reader.fieldnames = header
    rows = []
    for line, raw_row in enumerate(reader, start=2):
        if line > MAX_ROWS + 1:
            raise ValueError(f"More than {MAX_ROWS} rows")
        try:
            if None in raw_row or None in raw_row.values():
                raise ValueError("wrong number of columns")
            row = {k: v.strip() for k, v in raw_row.items()}
            try:
                date = datetime.date.fromisoformat(row["date"]).isoformat()
            except ValueError:
                raise ValueError("date must look like 2026-01-31") from None
            if not row["player"] or not row["opponent"] or max(len(row["player"]), len(row["opponent"])) > 60:
                raise ValueError("player and opponent are needed, up to 60 letters")
            clean = {"date": date, "opponent": row["opponent"], "player": " ".join(row["player"].split())}
            if kind == "batting":
                if row["out"].lower() not in ("yes", "no"):
                    raise ValueError("out must be yes or no")
                clean |= {"runs": _whole(row, "runs", 400), "balls": _whole(row, "balls", 400),
                          "out": int(row["out"].lower() == "yes")}
            else:
                clean |= {"balls": _overs_to_balls(row["overs"]), "runs": _whole(row, "runs", 400),
                          "wickets": _whole(row, "wickets", 10)}
        except ValueError as err:
            raise ValueError(f"Line {line}: {err}") from None
        rows.append(clean)
    if not rows:
        raise ValueError("The file has no rows")
    return rows


def save(con, team_id: int, kind: str, rows: list[dict]) -> None:
    """Uploading the same match again replaces it, so totals are never doubled."""
    cols = list(rows[0])
    with con:
        con.executemany(
            f"INSERT OR REPLACE INTO {kind}_cards (team_id, {', '.join(cols)}) "
            f"VALUES (:team_id, {', '.join(':' + c for c in cols)})",
            [{**r, "team_id": team_id} for r in rows])


def report(con, team_id: int, name: str) -> dict:
    bat = con.execute("""
        SELECT player, COUNT(*), SUM(runs), SUM(balls), SUM(out), MAX(runs)
        FROM batting_cards WHERE team_id = ? GROUP BY player ORDER BY SUM(runs) DESC""", (team_id,)).fetchall()
    bowl = con.execute("""
        SELECT player, COUNT(*), SUM(balls), SUM(runs), SUM(wickets)
        FROM bowling_cards WHERE team_id = ? GROUP BY player ORDER BY SUM(wickets) DESC, SUM(runs)""",
        (team_id,)).fetchall()
    batting = [{"player": p, "innings": n, "runs": r, "balls": b, "best": hi,
                "runs_per_innings": round(r / n, 1), "average": round(r / o, 1) if o else None,
                "strike_rate": round(100 * r / b, 1) if b else None} for p, n, r, b, o, hi in bat]
    bowling = [{"player": p, "matches": n, "overs": f"{b // 6}.{b % 6}", "runs": r, "wickets": w,
                "economy": round(6 * r / b, 2) if b else None} for p, n, b, r, w in bowl]

    ready = sorted((x for x in batting if x["innings"] >= MIN_INNINGS), key=lambda x: -x["runs_per_innings"])
    openers = ({"players": [x["player"] for x in ready[:2]],
                "reason": "; ".join(f"{x['player']}: {x['runs_per_innings']} runs per innings over {x['innings']} innings, "
                                    f"strike rate {x['strike_rate']}" for x in ready[:2])}
               if len(ready) >= 2 else
               {"players": [], "reason": f"Too little data. Two batters need at least {MIN_INNINGS} innings each."})
    balls = {p: b for p, _, b, _, _ in bowl}
    steady = sorted((x for x in bowling if balls[x["player"]] >= 6 * MIN_OVERS), key=lambda x: (x["economy"], -x["wickets"]))
    last_over = ({"players": [steady[0]["player"]],
                  "reason": f"{steady[0]['player']}: economy {steady[0]['economy']} over {steady[0]['overs']} overs, "
                            f"{steady[0]['wickets']} wickets"}
                 if steady else
                 {"players": [], "reason": f"Too little data. A bowler needs at least {MIN_OVERS} overs."})

    def line(label, pick):
        return f"{label}: {' and '.join(pick['players']) or 'no suggestion'}\n  {pick['reason']}"

    text = "\n".join([
        f"{name} - team report", "",
        "Top batters", *([f"  {x['player']}: {x['runs']} runs in {x['innings']} innings" for x in batting[:3]] or ["  none yet"]),
        "Top bowlers", *([f"  {x['player']}: {x['wickets']} wickets, economy {x['economy']}" for x in bowling[:3]] or ["  none yet"]),
        "", line("Openers to consider", openers), line("Last-over bowler to consider", last_over), "",
        "Scorecards hold totals, not every ball, so this cannot show who did well as an opener or in last overs.",
        "No win probability here: that model learned from IPL matches and does not fit club cricket."])
    return {"team": name, "batting": batting, "bowling": bowling, "openers": openers,
            "last_over_bowler": last_over, "share_text": text}
