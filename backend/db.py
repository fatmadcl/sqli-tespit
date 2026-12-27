"""Analiz geçmişi için SQLite katmanı."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "history.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    query TEXT NOT NULL,
    is_sqli INTEGER NOT NULL,
    probability REAL NOT NULL,
    confidence REAL NOT NULL,
    danger_level INTEGER NOT NULL,
    danger_label TEXT NOT NULL,
    model TEXT NOT NULL,
    details TEXT NOT NULL
);
"""


@contextmanager
def connect(path: Path = DB_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init(path: Path = DB_PATH) -> None:
    with connect(path) as con:
        con.executescript(SCHEMA)


def insert(rec: dict, path: Path = DB_PATH) -> tuple[int, str]:
    with connect(path) as con:
        cur = con.execute(
            "INSERT INTO analyses (query, is_sqli, probability, confidence, danger_level, danger_label, model, details)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (rec["query"], int(rec["is_sqli"]), rec["probability"], rec["confidence"], rec["danger_level"],
             rec["danger_label"], rec["model"], json.dumps(rec["details"], ensure_ascii=False)))
        row = con.execute("SELECT created_at FROM analyses WHERE id=?", (cur.lastrowid,)).fetchone()
        return cur.lastrowid, row["created_at"]


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["is_sqli"] = bool(d["is_sqli"])
    d["details"] = json.loads(d["details"])
    return d


def list_(search: str = "", result: str = "all", limit: int = 500, path: Path = DB_PATH) -> dict:
    where, args = [], []
    if search:
        where.append("query LIKE ? ESCAPE '\\'")
        esc = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        args.append(f"%{esc}%")
    if result == "sqli":
        where.append("is_sqli = 1")
    elif result == "safe":
        where.append("is_sqli = 0")
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    with connect(path) as con:
        rows = con.execute(f"SELECT * FROM analyses {clause} ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
        counts = con.execute("SELECT COUNT(*) AS total, COALESCE(SUM(is_sqli),0) AS sqli FROM analyses").fetchone()
    return {"items": [_row(r) for r in rows], "returned": len(rows),
            "total": counts["total"], "total_sqli": counts["sqli"], "total_safe": counts["total"] - counts["sqli"]}


def get(item_id: int, path: Path = DB_PATH) -> dict | None:
    with connect(path) as con:
        r = con.execute("SELECT * FROM analyses WHERE id=?", (item_id,)).fetchone()
    return _row(r) if r else None


def delete_one(item_id: int, path: Path = DB_PATH) -> bool:
    with connect(path) as con:
        return con.execute("DELETE FROM analyses WHERE id=?", (item_id,)).rowcount > 0


def clear(path: Path = DB_PATH) -> int:
    with connect(path) as con:
        n = con.execute("DELETE FROM analyses").rowcount
        con.execute("DELETE FROM sqlite_sequence WHERE name='analyses'")
        return n
