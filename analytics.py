"""Статистика по сохранённым расчётам (раздел Analytics). Только SQL-запросы к базе
пользователя — никаких демонстрационных чисел."""
import expert_db as db

_LAST_RUNS = "(SELECT id FROM calc_runs ORDER BY id DESC LIMIT ?)"


def _limit(limit):
    return limit if limit else 1_000_000


def summary(conn, limit=None):
    """Число анализов, средний и максимальный итог победителя, лучший трек."""
    rows = conn.execute(
        f"""SELECT t.run_id, a.title, t.total_score FROM totals t
            JOIN alternatives a ON a.id = t.alternative_id
            WHERE t.rank = 1 AND t.run_id IN {_LAST_RUNS}""", (_limit(limit),)).fetchall()
    if not rows:
        return {"runs": 0, "avg_winning": None, "max_winning": None, "best_track": None, "best_wins": 0}
    scores = [r["total_score"] for r in rows]
    wins = {}
    for r in rows:
        wins[r["title"]] = wins.get(r["title"], 0) + 1
    best = max(wins.items(), key=lambda kv: (kv[1], kv[0]))
    return {"runs": len(rows), "avg_winning": sum(scores) / len(scores), "max_winning": max(scores),
            "best_track": best[0], "best_wins": best[1]}


def run_series(conn, limit=12):
    """[(run_id, created_at, winner, score)] от старых к новым — для столбчатой диаграммы."""
    rows = conn.execute(
        f"""SELECT t.run_id, r.created_at, a.title, t.total_score FROM totals t
            JOIN calc_runs r ON r.id = t.run_id JOIN alternatives a ON a.id = t.alternative_id
            WHERE t.rank = 1 AND t.run_id IN {_LAST_RUNS} ORDER BY t.run_id""", (_limit(limit),)).fetchall()
    return [(r["run_id"], r["created_at"], r["title"], r["total_score"]) for r in rows]


def wins_distribution(conn, limit=None):
    rows = conn.execute(
        f"""SELECT a.title, COUNT(*) AS wins FROM totals t JOIN alternatives a ON a.id = t.alternative_id
            WHERE t.rank = 1 AND t.run_id IN {_LAST_RUNS} GROUP BY a.id ORDER BY wins DESC, a.title""",
        (_limit(limit),)).fetchall()
    return [(r["title"], r["wins"]) for r in rows]


def track_stats(conn, limit=None):
    """По каждому треку: число анализов, средний итог, лучший итог, победы, доля побед."""
    rows = conn.execute(
        f"""SELECT a.title, COUNT(*) AS analyses, AVG(t.total_score) AS avg_score, MAX(t.total_score) AS best,
                   SUM(CASE WHEN t.rank = 1 THEN 1 ELSE 0 END) AS wins
            FROM totals t JOIN alternatives a ON a.id = t.alternative_id
            WHERE t.run_id IN {_LAST_RUNS} GROUP BY a.id
            ORDER BY avg_score DESC""", (_limit(limit),)).fetchall()
    return [{"title": r["title"], "analyses": r["analyses"], "avg": r["avg_score"], "best": r["best"],
             "wins": r["wins"], "win_rate": 100.0 * r["wins"] / r["analyses"]} for r in rows]


def criteria_profile(conn, run_id=None):
    """Для диаграммы критериев: [(название, оценка победителя, среднее по кандидатам)] по расчёту."""
    if run_id is None:
        runs = db.get_runs(conn)
        if not runs:
            return None, []
        run_id = runs[0]["id"]
    totals, _ = db.get_run_details(conn, run_id)
    if not totals:
        return None, []
    winner_id = totals[0]["alternative_id"]
    per = {}
    for r in db.get_run_criteria_avgs(conn, run_id):
        per.setdefault(r["name"], {})[r["alternative_id"]] = r["avg_score"]
    out = []
    for name, by_alt in per.items():
        out.append((name, by_alt.get(winner_id, 0.0), sum(by_alt.values()) / len(by_alt)))
    return run_id, out


SORTS = ['Newest first', 'Oldest first', 'Highest score', 'Lowest score', 'Winner A–Z']


def load_runs(conn):
    """Список расчётов: id, дата, победитель, итог победителя, число треков."""
    rows = conn.execute(
        """SELECT r.id, r.created_at, r.method, a.title AS winner,
                  (SELECT t.total_score FROM totals t WHERE t.run_id = r.id AND t.rank = 1) AS score,
                  (SELECT COUNT(*) FROM totals t WHERE t.run_id = r.id) AS tracks
           FROM calc_runs r LEFT JOIN alternatives a ON a.id = r.winner_alternative_id""").fetchall()
    return [dict(r) for r in rows]


def filter_runs(runs, query='', winner='', sort='Newest first'):
    """Поиск по номеру, дате и победителю + фильтр по победителю + сортировка. Чистая функция — её можно тестировать."""
    q = (query or '').strip().casefold()
    out = [r for r in runs
           if (not winner or r['winner'] == winner)
           and (not q or q in f"#{r['id']} {r['id']} {r['created_at']} {r['winner'] or ''} {r['method']}".casefold())]
    if sort == 'Oldest first':
        out.sort(key=lambda r: r['id'])
    elif sort == 'Highest score':
        out.sort(key=lambda r: -(r['score'] or 0))
    elif sort == 'Lowest score':
        out.sort(key=lambda r: (r['score'] or 0))
    elif sort == 'Winner A–Z':
        out.sort(key=lambda r: (r['winner'] or '').casefold())
    else:
        out.sort(key=lambda r: -r['id'])
    return out
