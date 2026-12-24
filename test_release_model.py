import tempfile
import unittest
from pathlib import Path
import expert_db as db
import expert_system
import release_model as ml

class TestReleaseModel(unittest.TestCase):
    def test_high_scores(self):
        self.assertEqual(ml.predict([9, 8.5, 8.5, 9, 8.5])["category"], "Release candidate")

    def test_medium_scores(self):
        self.assertEqual(ml.predict([7, 6.5, 7, 6, 7.5])["category"], "Refine before release")

    def test_low_scores(self):
        self.assertEqual(ml.predict([4.5, 4, 4.5, 3.5, 4])["category"], "Rework and reassess")

    def test_invalid(self):
        for scores in ([0]*5, [11]*5, [float("nan")]*5, [8]*4):
            with self.assertRaises(ValueError):
                ml.predict(scores)

    def test_learning(self):
        self.assertEqual(ml.fit({"a": [(1,2,3,4,5),(3,4,5,6,7)]})["a"], (2,3,4,5,6))

    def test_saved_runs_three_datasets(self):
        examples = [([9,8.5,8.5,9,8.5], "Release candidate"),
                    ([7,6.5,7,6,7.5], "Refine before release"),
                    ([4.5,4,4.5,3.5,4], "Rework and reassess")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.db"
            db.init_db(path)
            with db.connect(path) as conn:
                ids = [a["id"] for a in db.get_alternatives(conn)][:2]
                alternatives = db.get_alternatives(conn)[:2]
                for values, expected in examples:
                    for alt in alternatives:
                        for expert in db.DEFAULT_EXPERTS:
                            for code, value in zip(ml.FEATURES, values):
                                db.save_evaluation(conn, expert, alt["code"], code, value)
                    _, _, _, run = expert_system.compute_results(conn, ids)
                    got = ml.classify_run(conn, run)
                    self.assertEqual(len(got), 2)
                    self.assertTrue(all(r["category"] == expected for r in got))
                self.assertEqual(len(db.get_runs(conn)), 3)


class TestPDF(unittest.TestCase):
    def test_pdf_export_and_attachment(self):
        import reports
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            db.init_db(path)
            conn = db.connect(path)
            try:
                _, _, _, run = expert_system.compute_results(conn)
                pdf = Path(tmp) / "report.pdf"
                reports.export(conn, run, pdf, "Алина")
                self.assertTrue(pdf.read_bytes().startswith(b"%PDF-"))
                name, data, mime = reports.attachment(conn, run, "PDF")
                self.assertTrue(name.endswith(".pdf") and data.startswith(b"%PDF-"))
                self.assertEqual(mime, "application/pdf")
                self.assertIn("Release readiness", reports.report_text(conn, run))
            finally:
                conn.close()

if __name__ == "__main__":
    unittest.main()
