"""Автотесты бэкенда MILITANTUM (запуск: python -m unittest -v  или  python test_backend.py).
Графический интерфейс тестами не покрывается — см. README (ручная проверка)."""
import csv
import io
import tempfile
import unittest
from pathlib import Path
import re

import accounts
import ai_advisor
import analytics
import expert_db
import expert_system
import library_db
import mail_service
import reports


class TestMilitantum(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.acc = accounts.Accounts(self.root / 'accounts.db')
        self.db_path = self.root / 'test.db'
        expert_db.init_db(self.db_path)
        self.conn = expert_db.connect(self.db_path)
        library_db.init(self.conn, [('Test', '2026', 'Producer', 'Writer')])

    def tearDown(self):
        self.acc.conn.close()
        self.conn.close()
        self.temp.cleanup()

    def register(self):
        return self.acc.register('Alina', 'test@example.com', 'Password123', 'Password123')

    # --- аккаунты ---------------------------------------------------------
    def test_registration_login(self):
        uid = self.register()
        self.assertEqual(uid, self.acc.login('TEST@example.com', 'Password123'))
        with self.assertRaises(ValueError): self.register()
        with self.assertRaises(ValueError): self.acc.login('test@example.com', 'wrong')
        self.assertNotEqual('Password123', self.acc.conn.execute('SELECT password FROM users').fetchone()[0])
        profile = self.acc.profile(uid)
        self.assertTrue(profile['created_at'] and profile['last_login'])

    def test_validation(self):
        for values in [('', 'x@example.com', 'Password123', 'Password123'), ('Name', 'wrong', 'Password123', 'Password123'),
                       ('Name', 'x@example.com', 'short', 'short'), ('Name', 'x@example.com', 'Password123', 'Password456')]:
            with self.assertRaises(ValueError): self.acc.register(*values)

    def test_profile_password(self):
        uid = self.register()
        self.acc.update(uid, 'New name', 'About me')
        self.assertEqual(self.acc.profile(uid)['name'], 'New name')
        with self.assertRaises(ValueError): self.acc.change_password(uid, 'wrong', 'NewPass123', 'NewPass123')
        self.acc.change_password(uid, 'Password123', 'NewPass123', 'NewPass123')
        self.assertEqual(uid, self.acc.login('test@example.com', 'NewPass123'))

    def test_reset(self):
        uid = self.register()
        messages = []
        self.acc.request_reset('test@example.com', lambda *args: messages.append(args))
        code = re.search(r'Code: (\d{6})', messages[0][2]).group(1)
        with self.assertRaises(ValueError): self.acc.verify_reset_code('test@example.com', '000000' if code != '000000' else '111111')
        self.acc.verify_reset_code('test@example.com', code)          # проверка не расходует код
        self.acc.reset('test@example.com', code, 'NewPass123', 'NewPass123')
        self.assertEqual(uid, self.acc.login('test@example.com', 'NewPass123'))
        with self.assertRaises(ValueError): self.acc.reset('test@example.com', code, 'Another123', 'Another123')

    def test_old_accounts_database_is_migrated(self):
        import sqlite3
        old = self.root / 'old.db'
        c = sqlite3.connect(old)
        c.executescript("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, bio TEXT NOT NULL DEFAULT '', recovery TEXT, recovery_until REAL, attempts INTEGER DEFAULT 0, recovery_sent REAL DEFAULT 0);")
        c.close()
        acc = accounts.Accounts(old)
        try:
            uid = acc.register('Old', 'old@example.com', 'Password123', 'Password123')
            self.assertEqual(acc.login('old@example.com', 'Password123'), uid)
        finally:
            acc.conn.close()

    # --- каталог ----------------------------------------------------------
    def test_crud(self):
        library_db.save(self.conn, ('New', '2025', 'P', 'W'))
        row = library_db.list_tracks(self.conn)[-1]
        library_db.save(self.conn, ('Changed', '2026', 'P', 'W', 'Album', '4:12', 'Draft', 'hotel'), row['id'])
        row = library_db.list_tracks(self.conn)[-1]
        self.assertEqual((row['title'], row['album'], row['duration'], row['status'], row['cover']), ('Changed', 'Album', '4:12', 'Draft', 'hotel'))
        library_db.delete(self.conn, row['id'])
        self.assertEqual(len(library_db.list_tracks(self.conn)), 1)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0], 3)

    def test_track_validation(self):
        for bad in [('', '2025', 'P', 'W'), ('T', '2025', 'P', 'W', '', '99:99', 'Published', ''),
                    ('T', '2025', 'P', 'W', '', '', 'Unknown', ''), ('T', '2025', 'P', 'W', '', '', 'Draft', 'nope')]:
            with self.assertRaises(ValueError): library_db.save(self.conn, bad)

    def test_search_filter_sort(self):
        library_db.save(self.conn, ('Bravo', 'July 10, 2026', 'P', 'W', 'A', '3:00', 'Draft', ''))
        library_db.save(self.conn, ('Alpha', 'June 13, 2025', 'P', 'W', 'A', '4:30', 'Published', ''))
        rows = library_db.list_tracks(self.conn)
        self.assertEqual([r['title'] for r in library_db.filter_tracks(rows, sort='A — Z')], ['Alpha', 'Bravo', 'Test'])
        self.assertEqual(library_db.filter_tracks(rows, sort='Newest first')[0]['title'], 'Bravo')
        self.assertEqual([r['title'] for r in library_db.filter_tracks(rows, status='Draft')], ['Bravo'])
        self.assertEqual([r['title'] for r in library_db.filter_tracks(rows, year='2025')], ['Alpha'])
        self.assertEqual([r['title'] for r in library_db.filter_tracks(rows, query='alp')], ['Alpha'])
        self.assertEqual(library_db.total_duration(rows), '7:30')
        self.assertEqual(library_db.years(rows), ['2026', '2025'])

    def test_old_track_table_is_migrated(self):
        import sqlite3
        old = sqlite3.connect(':memory:')
        old.row_factory = sqlite3.Row
        old.executescript("CREATE TABLE tracks(id INTEGER PRIMARY KEY,title TEXT NOT NULL, released TEXT NOT NULL, producers TEXT NOT NULL,writers TEXT NOT NULL); INSERT INTO tracks(title,released,producers,writers) VALUES('Old','2024','p','w');")
        library_db.init(old, [])
        row = library_db.list_tracks(old)[0]
        self.assertEqual((row['title'], row['status']), ('Old', 'Published'))
        self.assertIn(library_db.cover_of(row), library_db.COVERS)

    def test_guest_catalogue(self):
        guest = library_db.guest_connection()
        self.assertGreaterEqual(len(library_db.list_tracks(guest)), 8)

    # --- экспертная система ----------------------------------------------
    def test_calculation_history_export(self):
        totals, avgs, recs, run = expert_system.compute_results(self.conn)
        self.assertEqual(len(totals), 4)
        self.assertTrue(recs)
        weights = {r['id']: r['weight'] for r in expert_db.get_criteria(self.conn)}
        for aid, (value, rank) in totals.items():
            self.assertAlmostEqual(value, sum(avgs[aid][k] * w for k, w in weights.items()))
            self.assertTrue(1 <= value <= 10)
        self.assertEqual(expert_db.get_runs(self.conn)[0]['id'], run)
        for ext in ('txt', 'csv'):
            path = self.root / f'report.{ext}'
            reports.export(self.conn, run, path)
            self.assertIn('Weighted score' if ext == 'csv' else 'MILITANTUM', path.read_text(encoding='utf-8-sig'))

    def test_hand_calculated_example(self):
        """Ручной расчёт: у «завтра» средние оценки известны из стартовых данных."""
        totals, avgs, _, _ = expert_system.compute_results(self.conn)
        alt = {a['code']: a['id'] for a in expert_db.get_alternatives(self.conn)}
        # carcosa: hook 5.667, orig 8.667, comm 5.333, prod 8.333, concept 8.667
        expected = 0.25 * (17 / 3) + 0.15 * (26 / 3) + 0.25 * (16 / 3) + 0.20 * (25 / 3) + 0.15 * (26 / 3)
        self.assertAlmostEqual(totals[alt['carcosa']][0], expected, places=6)

    def test_weights_validation_and_effect(self):
        with self.assertRaises(ValueError): expert_db.set_weights(self.conn, {'hook': .5, 'originality': .5, 'commercial': .5, 'production': 0, 'concept_fit': 0})
        with self.assertRaises(ValueError): expert_db.set_weights(self.conn, {'hook': 1})
        # все 100% на оригинальность -> побеждает «каркас» (самая высокая оригинальность)
        expert_db.set_weights(self.conn, {'hook': 0, 'originality': 1, 'commercial': 0, 'production': 0, 'concept_fit': 0})
        totals, avgs, recs, run = expert_system.compute_results(self.conn)
        winner = min(totals.items(), key=lambda kv: kv[1][1])[0]
        self.assertEqual(self.conn.execute('SELECT code FROM alternatives WHERE id=?', (winner,)).fetchone()[0], 'carcosa')
        saved = {r['code']: r['weight'] for r in expert_db.get_run_weights(self.conn, run)}
        self.assertEqual(saved['originality'], 1)
        expert_db.set_weights(self.conn, expert_db.DEFAULT_WEIGHTS)
        self.assertAlmostEqual(sum(c['weight'] for c in expert_db.get_criteria(self.conn)), 1.0)

    def test_candidate_selection(self):
        ids = [a['id'] for a in expert_db.get_alternatives(self.conn)][:2]
        totals, _, _, _ = expert_system.compute_results(self.conn, ids)
        self.assertEqual(set(totals), set(ids))
        with self.assertRaises(ValueError): expert_system.compute_results(self.conn, ids[:1])

    def test_new_candidate_needs_scores(self):
        new_id = expert_db.ensure_alternative(self.conn, 'Brand new track')
        self.assertEqual(new_id, expert_db.ensure_alternative(self.conn, 'Brand new track'))
        ids = [new_id, expert_db.get_alternatives(self.conn)[0]['id']]
        with self.assertRaises(ValueError): expert_system.compute_results(self.conn, ids)
        for crit in expert_db.get_criteria(self.conn):
            expert_db.save_evaluation(self.conn, expert_db.DEFAULT_EXPERTS[0], f'track_{new_id}', crit['code'], 9)
        self.conn.commit()
        totals, _, _, _ = expert_system.compute_results(self.conn, ids)
        self.assertEqual(totals[new_id][1], 1)       # 9 по всем критериям — первое место

    def test_incomplete_evaluations(self):
        self.conn.execute('DELETE FROM evaluations WHERE criterion_id=1')
        self.conn.commit()
        with self.assertRaises(ValueError): expert_system.compute_results(self.conn)
        with self.assertRaises(ValueError): expert_db.save_evaluation(self.conn, expert_db.DEFAULT_EXPERTS[0], 'tomorrow', 'hook', 11)
        with self.assertRaises(ValueError): expert_db.save_evaluation(self.conn, expert_db.DEFAULT_EXPERTS[0], 'tomorrow', 'hook', 0)

    def test_rules_r4(self):
        _, _, recs, _ = expert_system.compute_results(self.conn)
        self.assertTrue(all(r['rule_code'].startswith('R') for r in recs))

    # --- аналитика, ИИ, отчёты -------------------------------------------
    def test_analytics_from_database(self):
        self.assertEqual(analytics.summary(self.conn)['runs'], 0)
        self.assertIsNone(ai_advisor.build_advice(self.conn))
        _, _, _, r1 = expert_system.compute_results(self.conn)
        expert_system.compute_results(self.conn, [a['id'] for a in expert_db.get_alternatives(self.conn)][:2])
        s = analytics.summary(self.conn)
        self.assertEqual(s['runs'], 2)
        self.assertTrue(1 <= s['avg_winning'] <= s['max_winning'] <= 10)
        self.assertEqual(len(analytics.run_series(self.conn)), 2)
        self.assertEqual(sum(n for _, n in analytics.wins_distribution(self.conn)), 2)
        stats = analytics.track_stats(self.conn)
        self.assertEqual(sum(t['wins'] for t in stats), 2)
        self.assertEqual(len(analytics.run_series(self.conn, 1)), 1)
        run_id, profile = analytics.criteria_profile(self.conn)
        self.assertEqual(len(profile), 5)

    def test_ai_advice_matches_calculation(self):
        totals, _, _, run = expert_system.compute_results(self.conn)
        advice = ai_advisor.build_advice(self.conn, run)
        best = min(totals.items(), key=lambda kv: kv[1][1])
        self.assertAlmostEqual(advice['score'], best[1][0])
        self.assertIn(advice['winner'], advice['explanation'])
        self.assertTrue(advice['strengths'] and advice['weaknesses'] and advice['limitations'])
        self.assertNotIn('%', advice['explanation'])        # никаких «процентов уверенности»

    def test_csv_is_valid_table(self):
        _, _, _, run = expert_system.compute_results(self.conn)
        rows = list(csv.reader(io.StringIO(reports.report_csv(self.conn, run)), delimiter=';'))
        self.assertEqual(len(rows), 5)                      # заголовок + 4 трека
        self.assertEqual({len(r) for r in rows}, {11})
        self.assertEqual(rows[1][2], '1')
        name, data, mime = reports.attachment(self.conn, run, 'CSV')
        self.assertTrue(name.endswith('.csv') and data.startswith(b'\xef\xbb\xbf') and mime == 'text/csv')

    def test_report_contains_author_and_rules(self):
        _, _, _, run = expert_system.compute_results(self.conn)
        text = reports.report_text(self.conn, run, 'Alina')
        for part in ('Prepared for: Alina', 'Ranking:', 'Triggered rules', 'Limitations'):
            self.assertIn(part, text)

    def test_missing_run(self):
        with self.assertRaises(ValueError): reports.export(self.conn, 999, self.root / 'x.txt')

    def test_email_requires_configuration(self):
        import os
        keys = [k for k in os.environ if k.startswith('MILITANTUM_SMTP_')]
        saved = {k: os.environ.pop(k) for k in keys}
        original = mail_service.ENV_FILE
        mail_service.ENV_FILE = self.root / 'missing.env'
        try:
            with self.assertRaises(ValueError) as ctx: mail_service.send_email('a@example.com', 's', 't')
            self.assertIn('not configured', str(ctx.exception))
            with self.assertRaises(ValueError): mail_service.send_email('bad-address', 's', 't')
        finally:
            mail_service.ENV_FILE = original
            os.environ.update(saved)

    def test_env_file_parsing(self):
        import os
        env = self.root / 'test.env'
        env.write_text('# comment\nMILITANTUM_TEST_KEY="value"\nBAD LINE\n', encoding='utf-8')
        mail_service.load_env_file(env)
        self.assertEqual(os.environ.get('MILITANTUM_TEST_KEY'), 'value')
        os.environ.pop('MILITANTUM_TEST_KEY')

    # --- изоляция данных --------------------------------------------------
    def test_isolation(self):
        another = self.root / 'other.db'
        expert_db.init_db(another)
        other = expert_db.connect(another)
        try:
            library_db.init(other, [])
            self.assertEqual(len(library_db.list_tracks(other)), 0)
            self.assertEqual(len(library_db.list_tracks(self.conn)), 1)
            expert_system.compute_results(self.conn)
            self.assertEqual(len(expert_db.get_runs(other)), 0)
        finally:
            other.close()

    def test_legacy_russian_names_are_renamed(self):
        self.conn.execute("UPDATE experts SET name='Музыкальный продюсер' WHERE name=?", (expert_db.DEFAULT_EXPERTS[1],))
        self.conn.execute("UPDATE criteria SET name='Оригинальность' WHERE code='originality'")
        self.conn.commit()
        expert_db.init_db(self.db_path)
        self.assertEqual(self.conn.execute("SELECT name FROM experts WHERE id=2").fetchone()[0], expert_db.DEFAULT_EXPERTS[1])
        self.assertEqual(self.conn.execute("SELECT name FROM criteria WHERE code='originality'").fetchone()[0], 'Originality')


    # --- история и отчёты -------------------------------------------------
    def make_run(self):
        alts = [a['id'] for a in expert_db.get_alternatives(self.conn)]
        _t, _a, _r, run_id = expert_system.compute_results(self.conn, alts)
        return run_id

    def test_history_filter_and_sort(self):
        self.make_run()
        self.make_run()
        runs = analytics.load_runs(self.conn)
        self.assertEqual(len(runs), 2)
        self.assertEqual([r['id'] for r in analytics.filter_runs(runs, sort='Newest first')], [2, 1])
        self.assertEqual([r['id'] for r in analytics.filter_runs(runs, sort='Oldest first')], [1, 2])
        self.assertEqual(len(analytics.filter_runs(runs, query='#2')), 1)
        self.assertEqual(analytics.filter_runs(runs, query='no-such-track'), [])
        self.assertEqual(len(analytics.filter_runs(runs, winner=runs[0]['winner'])), 2)
        self.assertEqual(analytics.filter_runs(runs, winner='Nobody'), [])

    def test_report_csv_is_valid(self):
        run_id = self.make_run()
        text = reports.report_csv(self.conn, run_id, 'Alina')
        rows = list(csv.reader(io.StringIO(text), delimiter=';'))
        self.assertGreater(len(rows), 1)
        self.assertEqual(len({len(r) for r in rows}), 1)           # у всех строк одинаковое число столбцов
        self.assertEqual([r[-1] for r in rows[1:]].count('yes'), 1)  # ровно один рекомендованный трек
        name, data, mime = reports.attachment(self.conn, run_id, 'CSV')
        self.assertTrue(name.endswith('.csv') and data.startswith(b'\xef\xbb\xbf') and mime == 'text/csv')

    def test_report_export_files(self):
        run_id = self.make_run()
        for ext in ('txt', 'csv'):
            path = self.root / f'report.{ext}'
            reports.export(self.conn, run_id, path, 'Alina')
            self.assertTrue(path.read_text(encoding='utf-8-sig').strip())

    def test_send_without_smtp_is_honest(self):
        import os
        saved = {k: os.environ.pop(k, None) for k in list(os.environ) if k.startswith('MILITANTUM_SMTP')}
        original = mail_service.ENV_FILE
        try:
            mail_service.load_env_file = lambda *a, **k: None
            self.assertFalse(mail_service.is_configured())
            with self.assertRaises(ValueError): mail_service.send_email('a@example.com', 'x', 'y')
        finally:
            for k, v in saved.items():
                if v is not None: os.environ[k] = v


if __name__ == '__main__':
    unittest.main(verbosity=2)
