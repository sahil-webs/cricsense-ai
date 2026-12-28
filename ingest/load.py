"""Build data/cricsense.db from the Cricsheet zip.

    python -m ingest.load
"""

import argparse
import json
import sqlite3
import zipfile
from pathlib import Path

from .parse import parse_match

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = Path(__file__).with_name("schema.sql")
DEFAULT_ZIP = ROOT / "data" / "raw" / "ipl_json.zip"
DEFAULT_DB = ROOT / "data" / "cricsense.db"
# Parents before children, so foreign keys always find their target.
TABLE_ORDER = ("matches", "players", "innings", "deliveries", "wickets")


def insert_match(con: sqlite3.Connection, rows: dict[str, list[dict]]) -> None:
    for table in TABLE_ORDER:
        if not rows[table]:
            continue
        cols = list(rows[table][0])
        sql = (f"INSERT INTO {table} ({', '.join(cols)}) "
               f"VALUES ({', '.join(':' + c for c in cols)})")
        if table == "players":  # the same player appears in many files
            sql += " ON CONFLICT (player_id) DO UPDATE SET name = excluded.name"
        con.executemany(sql, rows[table])


def create_db(path: str | Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA.read_text())
    return con


def load_zip(zip_path: Path, db_path: Path) -> int:
    """Rebuild from scratch in a temp file, then swap, so a crash keeps the old database."""
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = create_db(tmp)
    count = 0
    with zipfile.ZipFile(zip_path) as zf, con:  # `with con` = one transaction
        for name in sorted(zf.namelist()):
            if not name.endswith(".json"):
                continue
            try:
                insert_match(con, parse_match(Path(name).stem, json.loads(zf.read(name))))
            except Exception as err:
                raise RuntimeError(f"Could not load {name}") from err
            count += 1
    con.close()
    tmp.replace(db_path)
    return count


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zip", type=Path, default=DEFAULT_ZIP)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = ap.parse_args()
    print(f"Loaded {load_zip(args.zip, args.db)} matches into {args.db}")
