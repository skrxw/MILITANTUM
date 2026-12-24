import tempfile, unittest, sqlite3
from pathlib import Path
from datetime import date,timedelta
import expert_db,expert_system,library_db,release_planner as p

class ReleasePlannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'demo.db'
        expert_db.init_db(self.path); self.conn=expert_db.connect(self.path); library_db.init(self.conn); p.init(self.conn)
        self.track=library_db.list_tracks(self.conn)[0]['id']; self.future=(date.today()+timedelta(days=7)).isoformat()
    def tearDown(self):
        self.conn.close(); self.tmp.cleanup()
    def save(self,**kw):
        args=dict(track_id=self.track,artist='Demo artist',album='Demo album',release_date=self.future,status='Draft',checklist=0); args.update(kw); return p.save(self.conn,**args)
    def test_create_edit_reopen_delete(self):
        ident=self.save(); self.save(plan_id=ident,status='Scheduled',checklist=15); self.conn.close(); self.conn=expert_db.connect(self.path); p.init(self.conn)
        r=p.list_plans(self.conn)[0]; self.assertEqual((r['status'],r['checklist']),('Scheduled',15)); p.delete(self.conn,ident); self.assertEqual(p.list_plans(self.conn),[])
    def test_checklist_validation(self):
        with self.assertRaises(ValueError): self.save(status='Scheduled',checklist=7)
    def test_date_validation(self):
        with self.assertRaises(ValueError): self.save(release_date='2026-02-30')
        with self.assertRaises(ValueError): self.save(release_date='2000-01-01',status='Scheduled',checklist=15)
        with self.assertRaises(ValueError): self.save(status='Released',checklist=15)
    def test_duplicate(self):
        self.save()
        with self.assertRaises(sqlite3.IntegrityError): self.save()
    def test_analysis_link(self):
        _,_,_,run=expert_system.compute_results(self.conn,[a['id'] for a in expert_db.get_alternatives(self.conn)])
        winner=expert_db.get_run(self.conn,run)['winner']; track=next(r for r in library_db.list_tracks(self.conn) if r['title']==winner)
        self.save(track_id=track['id'],source_run_id=run); r=p.list_plans(self.conn)[0]; self.assertEqual(r['source_run_id'],run); self.assertIsNotNone(r['source_score'])
    def test_track_deletion_preserves_snapshot(self):
        self.save(); library_db.delete(self.conn,self.track); r=p.list_plans(self.conn)[0]; self.assertIsNone(r['track_id']); self.assertTrue(r['title'])
    def test_countdown(self):
        self.assertEqual(p.days_until(self.future),7)
    def test_bad_input(self):
        with self.assertRaises(ValueError): self.save(artist='  ')
        with self.assertRaises(ValueError): self.save(source_run_id=99999)
