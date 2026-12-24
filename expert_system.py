"""Экспертная система MILITANTUM.

Задача: выбор наиболее подходящего трека для выпуска в качестве лид-сингла
альбома «Welcome To Militantum» среди нескольких треков-кандидатов.

Метод — балльная оценка с весовыми коэффициентами:
  1. несколько экспертов ставят каждому треку оценки 1..10 по пяти критериям;
  2. по каждому критерию оценки экспертов усредняются;
  3. итог трека = сумма (средняя оценка критерия x вес критерия), веса дают 100%;
  4. треки ранжируются по итогу, а база правил ЕСЛИ–ТО даёт рекомендации.

Метод выбран, потому что кандидатов немного, критерии неравноценны (нужны веса),
экспертов несколько (нужно усреднение), а расчёт легко объяснить и проверить.
"""

from __future__ import annotations

import sqlite3

import expert_db as db

METHOD_NAME = "Weighted scoring (weighted mean of expert scores)"

# Пороги правил (шкала 1..10)
HIGH = 8
MID = 7
LOW = 6


def compute_results(conn: sqlite3.Connection, alternative_ids=None):
    """Считает средние и взвешенные оценки, ранжирует треки, применяет правила
    ЕСЛИ–ТО и сохраняет расчёт в БД.

    alternative_ids — какие треки сравнивать (None = все кандидаты).
    Возвращает (totals_by_alt, per_criterion_avg, recommendations, run_id).
    """
    criteria = db.get_criteria(conn)
    alternatives = db.get_alternatives(conn)
    if alternative_ids is not None:
        wanted = set(alternative_ids)
        alternatives = [a for a in alternatives if a["id"] in wanted]
    if len(alternatives) < 2:
        raise ValueError("Select at least two tracks to compare.")

    weights = {c["id"]: c["weight"] for c in criteria}
    if abs(sum(weights.values()) - 1) > 1e-6:
        raise ValueError(f"Criterion weights must total exactly 100% (now {sum(weights.values()) * 100:.0f}%).")

    evaluations = conn.execute(
        """SELECT alternative_id, criterion_id, AVG(score) AS avg_score
           FROM evaluations GROUP BY alternative_id, criterion_id"""
    ).fetchall()
    ids = {a["id"] for a in alternatives}
    # per_criterion_avg[alt_id][crit_id] = среднее по экспертам
    per_criterion_avg: dict[int, dict[int, float]] = {a["id"]: {} for a in alternatives}
    for row in evaluations:
        if row["alternative_id"] in ids:
            per_criterion_avg[row["alternative_id"]][row["criterion_id"]] = row["avg_score"]

    for alt in alternatives:
        missing = [c["name"] for c in criteria if c["id"] not in per_criterion_avg[alt["id"]]]
        if missing:
            raise ValueError(f"«{alt['title']}» has no expert score for: {', '.join(missing)}. "
                             "Enter the scores before running the analysis.")

    weighted_total = {
        alt["id"]: sum(per_criterion_avg[alt["id"]][cid] * w for cid, w in weights.items())
        for alt in alternatives
    }
    ranking = sorted(weighted_total.items(), key=lambda kv: kv[1], reverse=True)
    totals_by_alt = {alt_id: (total, rank + 1) for rank, (alt_id, total) in enumerate(ranking)}

    alt_by_id = {a["id"]: a for a in alternatives}
    crit_by_code = {c["code"]: c for c in criteria}
    recommendations = apply_rules(ranking, per_criterion_avg, crit_by_code, alt_by_id)

    run_id = db.save_run(
        conn,
        method=METHOD_NAME,
        winner_alternative_id=ranking[0][0],
        per_criterion_avg=per_criterion_avg,
        totals_by_alt=totals_by_alt,
        recommendations=recommendations,
        weights=weights,
    )
    return totals_by_alt, per_criterion_avg, recommendations, run_id


def apply_rules(ranking, per_criterion_avg, crit_by_code, alt_by_id):
    """База из шести правил ЕСЛИ–ТО (R1–R6). Правила смотрят на средние оценки
    по критериям и на итоговый взвешенный балл (шкала 1..10)."""
    recs = []

    def crit_avg(alt_id, code):
        cid = crit_by_code[code]["id"]
        return per_criterion_avg.get(alt_id, {}).get(cid, 0.0)

    for alt_id, total in ranking:
        title = alt_by_id[alt_id]["title"]

        # R1: сильный коммерческий потенциал + оригинальность -> лид-сингл
        if crit_avg(alt_id, "commercial") >= HIGH and crit_avg(alt_id, "originality") >= MID:
            recs.append({"alternative_id": alt_id, "rule_code": "R1",
                         "rule_text": f"«{title}»: IF commercial potential ≥ {HIGH} AND originality ≥ {MID}, "
                                      f"THEN recommend the track as the lead single."})
        # R2: низкий итоговый балл -> не для сингла
        if total < LOW:
            recs.append({"alternative_id": alt_id, "rule_code": "R2",
                         "rule_text": f"«{title}»: IF the weighted score < {LOW}, THEN do not recommend it as a single; "
                                      f"consider it as a bonus track or for the booklet."})
        # R3: слабый продакшн -> доработать перед релизом
        if crit_avg(alt_id, "production") < LOW:
            recs.append({"alternative_id": alt_id, "rule_code": "R3",
                         "rule_text": f"«{title}»: IF production quality < {LOW}, THEN recommend additional "
                                      f"mixing/mastering before release."})
        # R5: высокая запоминаемость, но слабый коммерческий потенциал -> плейлисты
        if crit_avg(alt_id, "hook") >= HIGH and crit_avg(alt_id, "commercial") < LOW:
            recs.append({"alternative_id": alt_id, "rule_code": "R5",
                         "rule_text": f"«{title}»: IF memorability ≥ {HIGH} AND commercial potential < {LOW}, "
                                      f"THEN recommend it for playlists, not for radio."})
        # R6: все критерии высокие -> кандидат на хит
        if all(crit_avg(alt_id, code) >= HIGH for code in crit_by_code):
            recs.append({"alternative_id": alt_id, "rule_code": "R6",
                         "rule_text": f"«{title}»: IF all criteria ≥ {HIGH}, THEN the track is a strong hit candidate."})

    # R4: разрыв между 1 и 2 местом меньше 0.3 -> решает оригинальность
    if len(ranking) >= 2:
        (first_id, first_total), (second_id, second_total) = ranking[0], ranking[1]
        if abs(first_total - second_total) < 0.3:
            first_orig, second_orig = crit_avg(first_id, "originality"), crit_avg(second_id, "originality")
            winner_id = first_id if first_orig >= second_orig else second_id
            recs.append({"alternative_id": winner_id, "rule_code": "R4",
                         "rule_text": f"IF the gap between «{alt_by_id[first_id]['title']}» and "
                                      f"«{alt_by_id[second_id]['title']}» is < 0.3, THEN originality is the tie-breaker: "
                                      f"prefer «{alt_by_id[winner_id]['title']}»."})

    if not recs and ranking:
        top_id = ranking[0][0]
        recs.append({"alternative_id": top_id, "rule_code": "R0",
                     "rule_text": f"No special rule fired — the choice follows the weighted score: "
                                  f"«{alt_by_id[top_id]['title']}»."})
    return recs


def build_explanation(ranking, alt_by_id):
    """Короткое текстовое объяснение выбора. ranking = [(alt_id, total), ...] по убыванию."""
    if not ranking:
        return "No data for the calculation — enter expert scores first."
    winner_id, winner_total = ranking[0]
    lines = [f"Recommended lead single: «{alt_by_id[winner_id]['title']}» "
             f"(weighted score {winner_total:.2f} out of 10)."]
    if len(ranking) > 1:
        lines.append(f"Second place: «{alt_by_id[ranking[1][0]]['title']}» ({ranking[1][1]:.2f}).")
    return "\n".join(lines)
