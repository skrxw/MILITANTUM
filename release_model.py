"""Локальная supervised ML-модель: классификация готовности трека.

Метод ближайшего центроида. Обучение на небольшом демонстрационном наборе
с вручную заданными классами; не на реальной статистике стримингов.
Результат дополняет, но не заменяет взвешенную экспертную оценку.
"""
import math
import expert_db as db

FEATURES = ("hook", "originality", "commercial", "production", "concept_fit")
NAMES = ("Memorability", "Originality", "Commercial potential", "Production quality", "Album concept fit")
# Размеченные учебные примеры (5 оценок от 1 до 10, метка класса).
TRAINING = {
    "Release candidate": [(9,8,9,9,9),(8,9,8,9,8),(9,9,8,8,9),(8,8,9,8,9),(9,8,8,9,8),(8,9,9,9,9)],
    "Refine before release": [(7,7,7,6,8),(8,6,6,7,7),(6,8,7,7,6),(7,8,6,6,7),(8,7,7,6,7),(6,7,8,7,8)],
    "Rework and reassess": [(4,5,4,3,5),(5,4,5,4,4),(3,5,4,5,4),(5,5,3,4,5),(4,4,5,5,3),(5,3,4,4,5)],
}
ACTIONS = {
    "Release candidate": "Consider for a lead single; validate with the artist and audience.",
    "Refine before release": "Address the weakest criteria, then collect new expert scores.",
    "Rework and reassess": "Prioritize improvements and reassess before scheduling a release.",
}
LIMITATION = "Trained on 18 manually labelled synthetic examples, not real release outcomes. No audio or streaming prediction. Advisory only."


def fit(examples):
    """Обучение: вычисление среднего вектора каждого класса."""
    if not examples or any(not rows for rows in examples.values()):
        raise ValueError("Every class needs labelled examples.")
    return {name: tuple(sum(row[i] for row in rows) / len(rows) for i in range(len(FEATURES)))
            for name, rows in examples.items()}


CENTROIDS = fit(TRAINING)


def predict(values):
    """Классификация по минимальной евклидовой дистанции к центроиду."""
    values = tuple(float(v) for v in values)
    if len(values) != len(FEATURES) or any(not math.isfinite(v) or not 1 <= v <= 10 for v in values):
        raise ValueError("Five finite expert averages from 1 to 10 are required.")
    distances = {name: math.dist(values, center) for name, center in CENTROIDS.items()}
    ordered = sorted(distances, key=distances.get)
    category = ordered[0]
    weakest = min(range(len(values)), key=lambda i: values[i])
    return {"category": category, "action": ACTIONS[category], "distances": distances,
            "weakest": NAMES[weakest], "weakest_score": values[weakest], "values": values}


def classify_run(conn, run_id):
    """Получает сохранённые оценки из SQLite, не изменяя историю расчёта."""
    totals, _ = db.get_run_details(conn, run_id)
    averages = {}
    for row in db.get_run_criteria_avgs(conn, run_id):
        averages.setdefault(row["alternative_id"], {})[row["code"]] = row["avg_score"]
    result = []
    for row in totals:
        scores = averages.get(row["alternative_id"], {})
        if not all(code in scores for code in FEATURES):
            continue
        try:
            predicted = predict(scores[code] for code in FEATURES)
        except ValueError:
            continue
        result.append(dict(predicted, title=row["title"], weighted_score=row["total_score"], rank=row["rank"]))
    return result
