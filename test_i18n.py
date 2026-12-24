import unittest
import i18n

class LocaleTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language('en')
    def test_switch(self):
        i18n.set_language('ru')
        self.assertEqual(i18n.tr('Analytics'), 'Аналитика')
        self.assertEqual(i18n.tr('All analyses'), 'Все анализы')
        self.assertEqual(i18n.tr('PDF'), 'PDF')
        self.assertEqual(i18n.tr('MILITANTUM'), 'MILITANTUM')
        i18n.set_language('en')
        self.assertEqual(i18n.tr('All analyses'), 'All analyses')
    def test_dynamic(self):
        i18n.set_language('ru')
        self.assertEqual(i18n.tr('Analysis #4'), 'Анализ №4')
        self.assertIn('100%', i18n.tr('TOTAL WEIGHT: 198% — MUST BE 100%'))

    def test_remaining_labels(self):
        i18n.set_language('ru')
        pairs = {
            '02 / Artist dossier': '02 / Досье артиста',
            '01 / Biography': '01 / Биография',
            'Label A&R manager': 'A&R-менеджер лейбла',
            'MEMORABILITY (HOOK)': 'ЗАПОМИНАЕМОСТЬ',
            'Not configured': 'Не настроено',
            'View all 11 tracks': 'Все треки (11)',
            'MILITANTUM / ARCHIVE / 2024—2026': 'MILITANTUM / АРХИВ / 2024—2026',
        }
        for original, translated in pairs.items():
            self.assertEqual(i18n.tr(original), translated)
        i18n.set_language('en')
        for original in pairs:
            self.assertEqual(i18n.tr(original), original)

    def test_report_language_preserves_ranking(self):
        import tempfile
        from pathlib import Path
        import expert_db, expert_system, reports
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.db'
            expert_db.init_db(path)
            conn = expert_db.connect(path)
            try:
                *_, run = expert_system.compute_results(conn)
                en = reports.build_report(conn, run, 'Alina')
                i18n.set_language('ru')
                ru = reports.build_report(conn, run, 'Alina')
                self.assertEqual(en['ranking'], ru['ranking'])
                self.assertEqual(en['criteria'], ru['criteria'])
                text = reports.report_text(conn, run, 'Alina')
                for fragment in ('Взвешенная оценка', 'Сильные стороны', 'Что улучшить', 'Сработавшие правила', 'Доработать перед релизом'):
                    self.assertIn(fragment, text)
                for fragment in ('Following a weighted comparison', 'The biggest advantage', 'Refine before release', 'Strong sides:', 'Commercial potential', 'IF the weighted score'):
                    self.assertNotIn(fragment, text)
                i18n.set_language('en')
                self.assertIn('Following a weighted comparison', reports.report_text(conn, run))
            finally:
                conn.close()
