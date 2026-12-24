"""«ИИ-рекомендации» MILITANTUM.

Это собственная ИИ-функция проекта — экспертная система на правилах
(не нейросеть). Она объясняет результат сохранённого расчёта: почему выиграл
именно этот трек, где его сильные и слабые стороны, что улучшить. Каждая фраза
строится только из данных расчёта (оценки, веса, сработавшие правила ЕСЛИ–ТО);
вымышленных процентов «уверенности» и статистики прослушиваний здесь нет.
"""
import expert_db as db

STRONG = 8.0   # средняя оценка критерия >= STRONG — сильная сторона
WEAK = 7.0     # средняя оценка критерия < WEAK — слабая сторона

LIMITATIONS = (
    "This is a rule-based expert system (IF–THEN rules and weighted scoring), not a neural network. "
    "It relies on subjective expert scores and the weights you set, and it does not analyse audio or "
    "predict real listening numbers. Starter scores are demonstration data and can be changed. "
    "Use the result as structured evidence, not as an automatic creative decision."
)

# Типовые советы по слабому критерию (подбираются правилом, а не придумываются моделью)
IMPROVEMENT_TIPS = {
    "hook": "Strengthen the memorable element: shorten the intro, bring the hook or chorus earlier, repeat the main melodic motif.",
    "originality": "Add a distinctive element (arrangement, sound design or vocal treatment) that separates the track from the rest of the catalogue.",
    "commercial": "Consider a shorter radio edit and positioning for playlists; check the track against the target audience before release.",
    "production": "Plan additional mixing and mastering before release (rule R3 fires when production quality is below 6).",
    "concept_fit": "Align the track with the album concept: artwork, sequencing and visual language, or reconsider it as a non-lead track.",
}


def latest_run_id(conn):
    runs = db.get_runs(conn)
    return runs[0]["id"] if runs else None


def build_advice(conn, run_id=None):
    """Возвращает словарь с рекомендациями по расчёту или None, если расчётов нет."""
    if run_id is None:
        run_id = latest_run_id(conn)
    if run_id is None or not db.get_run(conn, run_id):
        return None
    run = db.get_run(conn, run_id)
    totals, recs = db.get_run_details(conn, run_id)
    if not totals:
        return None

    criteria = db.get_run_weights(conn, run_id)
    names = {c["code"]: c["name"] for c in criteria}
    weights = {c["code"]: c["weight"] for c in criteria}
    avgs = {}
    for r in db.get_run_criteria_avgs(conn, run_id):
        avgs.setdefault(r["alternative_id"], {})[r["code"]] = r["avg_score"]

    winner = totals[0]
    runner = totals[1] if len(totals) > 1 else None
    w_avg = avgs.get(winner["alternative_id"], {})

    strengths, weaknesses = [], []
    for code, name in names.items():
        value = w_avg.get(code)
        if value is None:
            continue
        everyone = [avgs[t["alternative_id"]][code] for t in totals if code in avgs.get(t["alternative_id"], {})]
        best, worst = max(everyone), min(everyone)
        if value >= STRONG:
            strengths.append({"code": code, "title": f"{name}: {value:.1f} / 10",
                              "text": f"High expert score (at least {STRONG:.0f}); weight in the model {weights[code] * 100:.0f}%."})
        elif value >= WEAK and value == best and len(everyone) > 1:
            strengths.append({"code": code, "title": f"{name}: {value:.1f} / 10",
                              "text": "The best score among the compared tracks."})
        if value < WEAK:
            weaknesses.append({"code": code, "title": f"{name}: {value:.1f} / 10",
                               "text": f"Below {WEAK:.0f} — the experts see room for improvement here."})
        elif value == worst and value < best and value < STRONG and len(everyone) > 1:
            weaknesses.append({"code": code, "title": f"{name}: {value:.1f} / 10",
                               "text": "The lowest score among the compared tracks."})

    # Что решило выбор: критерий с наибольшим взвешенным преимуществом над вторым местом
    explanation = (f"«{winner['title']}» takes first place with a weighted score of "
                   f"{winner['total_score']:.2f} out of 10")
    if runner:
        explanation += f", {winner['total_score'] - runner['total_score']:.2f} ahead of «{runner['title']}»."
        r_avg = avgs.get(runner["alternative_id"], {})
        gains = sorted(((w_avg[c] - r_avg[c]) * weights[c], c) for c in names if c in w_avg and c in r_avg)
        if gains and gains[-1][0] > 0:
            gain, code = gains[-1]
            explanation += (f" The biggest advantage comes from «{names[code]}» "
                            f"(+{gain:.2f} weighted points over the runner-up).")
        else:
            explanation += " The winner does not lead on any single criterion; its advantage comes from the overall balance."
    else:
        explanation += "."

    improvements = [{"title": w["title"].split(":")[0],
                     "text": IMPROVEMENT_TIPS.get(w["code"], "Discuss this criterion with the experts and re-score after changes.")}
                    for w in weaknesses]
    if not weaknesses:
        weaknesses.append({"code": "", "title": "No weak criteria", "text": f"Every criterion of the winner is at least {WEAK:.0f}."})

    return {
        "run_id": run_id,
        "created_at": run["created_at"],
        "method": run["method"],
        "winner": winner["title"],
        "winner_alternative_id": winner["alternative_id"],
        "score": winner["total_score"],
        "ranking": [(t["rank"], t["title"], t["total_score"]) for t in totals],
        "explanation": explanation,
        "strengths": strengths or [{"code": "", "title": "No standout criteria",
                                    "text": f"No criterion reached {STRONG:.0f} or led the comparison."}],
        "weaknesses": weaknesses,
        "improvements": improvements,
        "rules": [(r["rule_code"], r["rule_text"]) for r in recs],
        "limitations": LIMITATIONS,
    }
