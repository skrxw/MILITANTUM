"""Отчёты по сохранённым расчётам: структура отчёта, TXT, CSV, вложение для почты."""
from i18n import tr
import i18n
import csv
import io
from datetime import datetime
from pathlib import Path

import ai_advisor
import release_model
import expert_db as db

LIMITATIONS = ai_advisor.LIMITATIONS


def details(conn, run_id):
    """(run, totals, recs, avgs) — как в прежней версии."""
    run = db.get_run(conn, run_id)
    if not run:
        raise ValueError('Analysis not found.')
    totals, recs = db.get_run_details(conn, run_id)
    avgs = conn.execute(
        'SELECT a.title,c.name,r.avg_score FROM results r JOIN alternatives a ON a.id=r.alternative_id '
        'JOIN criteria c ON c.id=r.criterion_id WHERE r.run_id=? ORDER BY a.id,c.id', (run_id,)).fetchall()
    return run, totals, recs, avgs


def build_report(conn, run_id, author=None):
    """Единая структура отчёта: по ней строятся предпросмотр, TXT, CSV и письмо."""
    run, totals, recs, _ = details(conn, run_id)
    if not totals:
        raise ValueError('This analysis has no results.')
    advice = ai_advisor.build_advice(conn, run_id)
    criteria = [{'code': c['code'], 'name': c['name'], 'weight': c['weight']}
                for c in db.get_run_weights(conn, run_id)]
    scores = {}
    for r in db.get_run_criteria_avgs(conn, run_id):
        scores.setdefault(r['alternative_id'], {})[r['code']] = r['avg_score']
    ranking = [{'rank': t['rank'], 'title': t['title'], 'total': t['total_score'],
                'scores': scores.get(t['alternative_id'], {})} for t in totals]
    winner = ranking[0]
    summary = (f"Following a weighted comparison of {len(ranking)} candidate tracks, «{winner['title']}» "
               f"is recommended as the lead single with a weighted score of {winner['total']:.2f} out of 10. ")
    if len(ranking) > 1:
        summary += f"The runner-up is «{ranking[1]['title']}» ({ranking[1]['total']:.2f}). "
    summary += f"Method: {run['method']}."
    recommendation = advice['explanation'] + ' ' + (
        'Strong sides: ' + '; '.join(s['title'] for s in advice['strengths']) + '. '
        'Points to improve: ' + ('; '.join(w['title'] for w in advice['weaknesses'])) + '.')
    if i18n.LANG == 'ru':
        summary = (f"По результатам взвешенного сравнения кандидатов (треков: {len(ranking)}) "
                   f"«{winner['title']}» рекомендуется в качестве ведущего сингла с оценкой "
                   f"{winner['total']:.2f} из 10. ")
        if len(ranking) > 1:
            summary += f"Второе место: «{ranking[1]['title']}» ({ranking[1]['total']:.2f}). "
        summary += f"Метод: {tr(run['method'])}."
        recommendation = (tr(advice['explanation']) + ' Сильные стороны: ' +
                          '; '.join(tr(s['title']) for s in advice['strengths']) +
                          '. Что улучшить: ' +
                          '; '.join(tr(w['title']) for w in advice['weaknesses']) + '.')
    try:
        created = datetime.fromisoformat(run['created_at'])
        date_text = created.strftime('%d.%m.%Y, %H:%M' if i18n.LANG == 'ru' else '%d %B %Y, %H:%M')
    except ValueError:
        date_text = run['created_at']
    return {'run_id': run_id, 'created_at': run['created_at'], 'date_text': date_text, 'method': run['method'],
            'author': author or '', 'criteria': criteria, 'ranking': ranking, 'winner': winner,
            'summary': summary, 'recommendation': recommendation, 'rules': advice['rules'],
            'limitations': LIMITATIONS, 'ml': release_model.classify_run(conn, run_id)}


def report_text(conn, run_id, author=None):
    r = build_report(conn, run_id, author)
    lines = ['MILITANTUM — expert system report',
             f"Analysis #{run_id} | {r['created_at']}"] + ([f"Prepared for: {r['author']}"] if r['author'] else []) + [
             f"Method: {r['method']}", '', 'Criterion weights:']
    lines += [f"  {tr(c['name'])}: {c['weight'] * 100:.0f}%" for c in r['criteria']]
    lines += ['', 'Ranking:']
    lines += [f"{t['rank']}. {t['title']} — {t['total']:.2f}/10" for t in r['ranking']]
    lines += ['', 'Average expert scores by criterion:']
    for t in r['ranking']:
        for c in r['criteria']:
            lines.append(f"{t['title']} | {tr(c['name'])}: {t['scores'].get(c['code'], 0):.2f}")
    lines += ['', 'Summary:', r['summary'], '', 'Final recommendation:', r['recommendation'],
              '', 'Triggered rules (IF–THEN):'] + [f'{code}: {tr(text)}' for code, text in r['rules']]
    lines += ['', 'Release readiness (local ML):']
    for item in r['ml']:
        lines.append(f"{item['title']}: {tr(item['category'])} — {tr(item['action'])}")
        lines.append('Centroid distances: ' + ', '.join(f'{name}: {value:.2f}' for name, value in item['distances'].items()))
    lines.append(release_model.LIMITATION)
    return '\n'.join(tr(line) for line in lines + ['', tr('Limitations') + ': ' + tr(r['limitations'])])


def report_csv(conn, run_id, author=None):
    """Плоская таблица: одна строка = один трек. Разделитель «;» открывается в Excel (RU)."""
    r = build_report(conn, run_id, author)
    out = io.StringIO()
    w = csv.writer(out, delimiter=';', lineterminator='\r\n')
    w.writerow([tr(x) for x in ['Analysis', 'Date', 'Rank', 'Track', 'Weighted score'] + [c['name'] for c in r['criteria']] + ['Recommended']])
    for t in r['ranking']:
        w.writerow([run_id, r['created_at'], t['rank'], t['title'], f"{t['total']:.2f}"]
                   + [f"{t['scores'].get(c['code'], 0):.2f}" for c in r['criteria']]
                   + [tr('yes' if t['rank'] == 1 else 'no')])
    return out.getvalue()


def report_pdf(conn, run_id, author=None):
    import pdf_report
    return pdf_report.render(build_report(conn, run_id, author), report_text(conn, run_id, author))


def export(conn, run_id, path, author=None):
    path = Path(path)
    if path.suffix.lower() == '.pdf':
        path.write_bytes(report_pdf(conn, run_id, author))
    elif path.suffix.lower() == '.csv':
        path.write_text(report_csv(conn, run_id, author), encoding='utf-8-sig', newline='')
    else:
        path.write_text(report_text(conn, run_id, author), encoding='utf-8')


def attachment(conn, run_id, fmt, author=None):
    """Вложение для письма: (имя_файла, bytes, mime)."""
    if fmt.upper() == 'PDF':
        return (f'militantum_analysis_{run_id}.pdf', report_pdf(conn, run_id, author), 'application/pdf')
    if fmt.upper() == 'CSV':
        return (f'militantum_analysis_{run_id}.csv', report_csv(conn, run_id, author).encode('utf-8-sig'), 'text/csv')
    return (f'militantum_analysis_{run_id}.txt', report_text(conn, run_id, author).encode('utf-8'), 'text/plain')
