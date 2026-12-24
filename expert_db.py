"""SQLite-хранилище экспертной системы выбора лид-сингла.

Хранит критерии (с весами), альтернативы (треки-кандидаты), экспертов, оценки,
результаты расчётов, веса, использованные в каждом расчёте, и рекомендации.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).resolve().parent / "militantum_expert.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS criteria (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    code    TEXT UNIQUE NOT NULL,
    name    TEXT NOT NULL,
    weight  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS alternatives (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    code  TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experts (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluations (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    expert_id      INTEGER NOT NULL REFERENCES experts(id),
    alternative_id INTEGER NOT NULL REFERENCES alternatives(id),
    criterion_id   INTEGER NOT NULL REFERENCES criteria(id),
    score          REAL NOT NULL,
    created_at     TEXT NOT NULL,
    UNIQUE(expert_id, alternative_id, criterion_id)
);

CREATE TABLE IF NOT EXISTS calc_runs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at          TEXT NOT NULL,
    method              TEXT NOT NULL,
    winner_alternative_id INTEGER REFERENCES alternatives(id)
);

CREATE TABLE IF NOT EXISTS results (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES calc_runs(id),
    alternative_id INTEGER NOT NULL REFERENCES alternatives(id),
    criterion_id  INTEGER NOT NULL REFERENCES criteria(id),
    avg_score     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS totals (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES calc_runs(id),
    alternative_id INTEGER NOT NULL REFERENCES alternatives(id),
    total_score   REAL NOT NULL,
    rank          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS run_weights (
    run_id       INTEGER NOT NULL REFERENCES calc_runs(id),
    criterion_id INTEGER NOT NULL REFERENCES criteria(id),
    weight       REAL NOT NULL,
    PRIMARY KEY (run_id, criterion_id)
);

CREATE TABLE IF NOT EXISTS recommendations (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES calc_runs(id),
    alternative_id INTEGER REFERENCES alternatives(id),
    rule_code     TEXT NOT NULL,
    rule_text     TEXT NOT NULL
);
"""

# Критерии и стартовые веса (сумма = 1.0)
DEFAULT_CRITERIA = [
    ("hook", "Memorability (hook)", 0.25),
    ("originality", "Originality", 0.15),
    ("commercial", "Commercial potential", 0.25),
    ("production", "Production quality", 0.20),
    ("concept_fit", "Fit with album concept", 0.15),
]
DEFAULT_WEIGHTS = {code: w for code, _name, w in DEFAULT_CRITERIA}

DEFAULT_ALTERNATIVES = [
    ("tomorrow", "завтра (tomorrow)"),
    ("carcosa", "каркас (carcosa)"),
    ("flow_away", "утекай (flow away)"),
    ("perfume", "парфюм (perfume)"),
]

DEFAULT_EXPERTS = [
    "Label A&R manager",
    "Music producer",
    "Streaming playlist curator",
]

# Русские названия из прежней версии -> английские (миграция существующих баз)
LEGACY_EXPERT_NAMES = {
    "A&R-менеджер лейбла": DEFAULT_EXPERTS[0],
    "Музыкальный продюсер": DEFAULT_EXPERTS[1],
    "Куратор плейлистов стриминговой платформы": DEFAULT_EXPERTS[2],
}

# Стартовые оценки экспертов (1-10) — чтобы расчёт был демонстрируем сразу
# после первого запуска. code_alt, expert_name, code_crit -> score
SEED_EVALUATIONS = [
    # завтра (tomorrow)
    ("tomorrow", DEFAULT_EXPERTS[0], "hook", 7), ("tomorrow", DEFAULT_EXPERTS[0], "originality", 6),
    ("tomorrow", DEFAULT_EXPERTS[0], "commercial", 8), ("tomorrow", DEFAULT_EXPERTS[0], "production", 7),
    ("tomorrow", DEFAULT_EXPERTS[0], "concept_fit", 8),
    ("tomorrow", DEFAULT_EXPERTS[1], "hook", 7), ("tomorrow", DEFAULT_EXPERTS[1], "originality", 7),
    ("tomorrow", DEFAULT_EXPERTS[1], "commercial", 7), ("tomorrow", DEFAULT_EXPERTS[1], "production", 8),
    ("tomorrow", DEFAULT_EXPERTS[1], "concept_fit", 7),
    ("tomorrow", DEFAULT_EXPERTS[2], "hook", 8), ("tomorrow", DEFAULT_EXPERTS[2], "originality", 6),
    ("tomorrow", DEFAULT_EXPERTS[2], "commercial", 9), ("tomorrow", DEFAULT_EXPERTS[2], "production", 7),
    ("tomorrow", DEFAULT_EXPERTS[2], "concept_fit", 8),
    # каркас (carcosa)
    ("carcosa", DEFAULT_EXPERTS[0], "hook", 6), ("carcosa", DEFAULT_EXPERTS[0], "originality", 9),
    ("carcosa", DEFAULT_EXPERTS[0], "commercial", 5), ("carcosa", DEFAULT_EXPERTS[0], "production", 8),
    ("carcosa", DEFAULT_EXPERTS[0], "concept_fit", 9),
    ("carcosa", DEFAULT_EXPERTS[1], "hook", 6), ("carcosa", DEFAULT_EXPERTS[1], "originality", 9),
    ("carcosa", DEFAULT_EXPERTS[1], "commercial", 6), ("carcosa", DEFAULT_EXPERTS[1], "production", 9),
    ("carcosa", DEFAULT_EXPERTS[1], "concept_fit", 9),
    ("carcosa", DEFAULT_EXPERTS[2], "hook", 5), ("carcosa", DEFAULT_EXPERTS[2], "originality", 8),
    ("carcosa", DEFAULT_EXPERTS[2], "commercial", 5), ("carcosa", DEFAULT_EXPERTS[2], "production", 8),
    ("carcosa", DEFAULT_EXPERTS[2], "concept_fit", 8),
    # утекай (flow away)
    ("flow_away", DEFAULT_EXPERTS[0], "hook", 8), ("flow_away", DEFAULT_EXPERTS[0], "originality", 7),
    ("flow_away", DEFAULT_EXPERTS[0], "commercial", 7), ("flow_away", DEFAULT_EXPERTS[0], "production", 8),
    ("flow_away", DEFAULT_EXPERTS[0], "concept_fit", 6),
    ("flow_away", DEFAULT_EXPERTS[1], "hook", 7), ("flow_away", DEFAULT_EXPERTS[1], "originality", 7),
    ("flow_away", DEFAULT_EXPERTS[1], "commercial", 7), ("flow_away", DEFAULT_EXPERTS[1], "production", 7),
    ("flow_away", DEFAULT_EXPERTS[1], "concept_fit", 6),
    ("flow_away", DEFAULT_EXPERTS[2], "hook", 8), ("flow_away", DEFAULT_EXPERTS[2], "originality", 6),
    ("flow_away", DEFAULT_EXPERTS[2], "commercial", 8), ("flow_away", DEFAULT_EXPERTS[2], "production", 7),
    ("flow_away", DEFAULT_EXPERTS[2], "concept_fit", 6),
    # парфюм (perfume)
    ("perfume", DEFAULT_EXPERTS[0], "hook", 5), ("perfume", DEFAULT_EXPERTS[0], "originality", 6),
    ("perfume", DEFAULT_EXPERTS[0], "commercial", 6), ("perfume", DEFAULT_EXPERTS[0], "production", 6),
    ("perfume", DEFAULT_EXPERTS[0], "concept_fit", 5),
    ("perfume", DEFAULT_EXPERTS[1], "hook", 5), ("perfume", DEFAULT_EXPERTS[1], "originality", 5),
    ("perfume", DEFAULT_EXPERTS[1], "commercial", 5), ("perfume", DEFAULT_EXPERTS[1], "production", 6),
    ("perfume", DEFAULT_EXPERTS[1], "concept_fit", 5),
    ("perfume", DEFAULT_EXPERTS[2], "hook", 6), ("perfume", DEFAULT_EXPERTS[2], "originality", 5),
    ("perfume", DEFAULT_EXPERTS[2], "commercial", 6), ("perfume", DEFAULT_EXPERTS[2], "production", 5),
    ("perfume", DEFAULT_EXPERTS[2], "concept_fit", 5),
]


def connect(path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(path=None) -> None:
    """Создаёт схему и — при первом запуске — наполняет её стартовыми данными."""
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)

        if conn.execute("SELECT COUNT(*) FROM criteria").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO criteria(code, name, weight) VALUES (?, ?, ?)",
                DEFAULT_CRITERIA,
            )
        if conn.execute("SELECT COUNT(*) FROM alternatives").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO alternatives(code, title) VALUES (?, ?)",
                DEFAULT_ALTERNATIVES,
            )
        if conn.execute("SELECT COUNT(*) FROM experts").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO experts(name) VALUES (?)",
                [(name,) for name in DEFAULT_EXPERTS],
            )
        if conn.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0] == 0:
            now = datetime.now().isoformat(timespec="seconds")
            for alt_code, expert_name, crit_code, score in SEED_EVALUATIONS:
                save_evaluation(conn, expert_name, alt_code, crit_code, score, created_at=now)
        # Миграция старых баз: английские названия критериев и экспертов
        for code, name, _w in DEFAULT_CRITERIA:
            conn.execute("UPDATE criteria SET name=? WHERE code=?", (name, code))
        for old, new in LEGACY_EXPERT_NAMES.items():
            conn.execute("UPDATE experts SET name=? WHERE name=?", (new, old))
        conn.commit()
    finally:
        conn.close()


def get_criteria(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM criteria ORDER BY id").fetchall()


def get_alternatives(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM alternatives ORDER BY id").fetchall()


def get_experts(conn: sqlite3.Connection):
    return conn.execute("SELECT * FROM experts ORDER BY id").fetchall()


def save_evaluation(
    conn: sqlite3.Connection,
    expert_name: str,
    alternative_code: str,
    criterion_code: str,
    score: float,
    created_at: str | None = None,
) -> None:
    if not 1 <= score <= 10:
        raise ValueError("Score must be between 1 and 10.")
    expert = conn.execute("SELECT id FROM experts WHERE name=?", (expert_name,)).fetchone()
    alternative = conn.execute(
        "SELECT id FROM alternatives WHERE code=?", (alternative_code,)
    ).fetchone()
    criterion = conn.execute(
        "SELECT id FROM criteria WHERE code=?", (criterion_code,)
    ).fetchone()
    if not (expert and alternative and criterion):
        raise ValueError("Unknown expert, track or criterion.")

    conn.execute(
        """INSERT INTO evaluations(expert_id, alternative_id, criterion_id, score, created_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(expert_id, alternative_id, criterion_id)
           DO UPDATE SET score=excluded.score, created_at=excluded.created_at""",
        (expert["id"], alternative["id"], criterion["id"], score,
         created_at or datetime.now().isoformat(timespec="seconds")),
    )


def get_evaluations(conn: sqlite3.Connection):
    return conn.execute(
        """SELECT e.name AS expert, a.title AS alternative, c.name AS criterion,
                  ev.score, ev.created_at
           FROM evaluations ev
           JOIN experts e ON e.id = ev.expert_id
           JOIN alternatives a ON a.id = ev.alternative_id
           JOIN criteria c ON c.id = ev.criterion_id
           ORDER BY a.id, e.id, c.id"""
    ).fetchall()


def save_run(
    conn: sqlite3.Connection,
    method: str,
    winner_alternative_id: int,
    per_criterion_avg: dict,
    totals_by_alt: dict,
    recommendations: list,
    weights: dict | None = None,
) -> int:
    """Сохраняет результаты расчёта и рекомендации, возвращает id запуска."""
    now = datetime.now().isoformat(timespec="seconds")
    cur = conn.execute(
        "INSERT INTO calc_runs(created_at, method, winner_alternative_id) VALUES (?, ?, ?)",
        (now, method, winner_alternative_id),
    )
    run_id = cur.lastrowid

    for alt_id, crit_scores in per_criterion_avg.items():
        for crit_id, avg in crit_scores.items():
            conn.execute(
                "INSERT INTO results(run_id, alternative_id, criterion_id, avg_score) VALUES (?, ?, ?, ?)",
                (run_id, alt_id, crit_id, avg),
            )

    for alt_id, (total, rank) in totals_by_alt.items():
        conn.execute(
            "INSERT INTO totals(run_id, alternative_id, total_score, rank) VALUES (?, ?, ?, ?)",
            (run_id, alt_id, total, rank),
        )

    # Снимок весов: в истории видно, с какими весами получен результат
    if weights is None:
        weights = {c["id"]: c["weight"] for c in get_criteria(conn)}
    for crit_id, weight in weights.items():
        conn.execute(
            "INSERT INTO run_weights(run_id, criterion_id, weight) VALUES (?, ?, ?)",
            (run_id, crit_id, weight),
        )

    for rec in recommendations:
        conn.execute(
            "INSERT INTO recommendations(run_id, alternative_id, rule_code, rule_text) VALUES (?, ?, ?, ?)",
            (run_id, rec.get("alternative_id"), rec["rule_code"], rec["rule_text"]),
        )

    conn.commit()
    return run_id


def get_runs(conn: sqlite3.Connection):
    return conn.execute(
        """SELECT r.id, r.created_at, r.method, a.title AS winner
           FROM calc_runs r
           LEFT JOIN alternatives a ON a.id = r.winner_alternative_id
           ORDER BY r.id DESC"""
    ).fetchall()


def get_run_details(conn: sqlite3.Connection, run_id: int):
    totals = conn.execute(
        """SELECT a.id AS alternative_id, a.title, t.total_score, t.rank
           FROM totals t JOIN alternatives a ON a.id = t.alternative_id
           WHERE t.run_id=? ORDER BY t.rank""",
        (run_id,),
    ).fetchall()
    recs = conn.execute(
        """SELECT a.title AS alternative, rc.rule_code, rc.rule_text
           FROM recommendations rc LEFT JOIN alternatives a ON a.id = rc.alternative_id
           WHERE rc.run_id=?""",
        (run_id,),
    ).fetchall()
    return totals, recs


# --------------------------------------------------------------------------
# Веса, кандидаты и данные расчётов
# --------------------------------------------------------------------------
def set_weights(conn: sqlite3.Connection, weights: dict) -> None:
    """Сохраняет веса {код_критерия: доля}. Сумма должна быть ровно 1 (100%)."""
    codes = {c["code"] for c in get_criteria(conn)}
    if set(weights) != codes:
        raise ValueError("Weights must be set for every criterion.")
    if any(not 0 <= w <= 1 for w in weights.values()):
        raise ValueError("Each weight must be between 0% and 100%.")
    total = sum(weights.values())
    if abs(total - 1) > 1e-6:
        raise ValueError(f"Weights must total exactly 100% (now {total * 100:.0f}%).")
    with conn:
        for code, w in weights.items():
            conn.execute("UPDATE criteria SET weight=? WHERE code=?", (w, code))


def ensure_alternative(conn: sqlite3.Connection, title: str) -> int:
    """Делает трек каталога кандидатом экспертной системы; возвращает id."""
    title = title.strip()
    row = conn.execute("SELECT id FROM alternatives WHERE title=?", (title,)).fetchone()
    if row:
        return row["id"]
    if not title:
        raise ValueError("Track title is empty.")
    with conn:
        n = conn.execute("SELECT COALESCE(MAX(id),0)+1 FROM alternatives").fetchone()[0]
        cur = conn.execute("INSERT INTO alternatives(code, title) VALUES (?, ?)", (f"track_{n}", title))
    return cur.lastrowid


def get_run(conn: sqlite3.Connection, run_id: int):
    return conn.execute(
        """SELECT r.id, r.created_at, r.method, r.winner_alternative_id, a.title AS winner
           FROM calc_runs r LEFT JOIN alternatives a ON a.id = r.winner_alternative_id
           WHERE r.id=?""",
        (run_id,),
    ).fetchone()


def get_run_weights(conn: sqlite3.Connection, run_id: int):
    """Веса, с которыми был сделан расчёт (для старых расчётов — текущие веса)."""
    rows = conn.execute(
        """SELECT c.id, c.code, c.name, rw.weight
           FROM run_weights rw JOIN criteria c ON c.id = rw.criterion_id
           WHERE rw.run_id=? ORDER BY c.id""",
        (run_id,),
    ).fetchall()
    return rows or get_criteria(conn)


def get_run_criteria_avgs(conn: sqlite3.Connection, run_id: int):
    return conn.execute(
        """SELECT a.id AS alternative_id, a.title, c.id AS criterion_id, c.code, c.name, r.avg_score
           FROM results r JOIN alternatives a ON a.id = r.alternative_id
           JOIN criteria c ON c.id = r.criterion_id
           WHERE r.run_id=? ORDER BY a.id, c.id""",
        (run_id,),
    ).fetchall()
