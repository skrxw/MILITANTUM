import unittest, sqlite3
from unittest.mock import patch
from datetime import date
import music_catalog as m, library_db, release_planner
class MusicTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:'); self.c.row_factory=sqlite3.Row; self.c.execute('PRAGMA foreign_keys=ON'); library_db.init(self.c,[]); release_planner.init(self.c); m.init(self.c)
        self.row=dict(id='r1',kind='recording',title='Example',artist='Artist',album='Album',date='2025',duration='3:10',release_id='')
    def tearDown(self):self.c.close()
    def test_favorites(self):
        m.favorite(self.c,self.row);m.favorite(self.c,self.row);self.assertEqual(m.favorites(self.c),[self.row]);m.unfavorite(self.c,'r1');self.assertEqual(m.favorites(self.c),[])
    def test_import(self):
        tid=m.import_track(self.c,self.row);self.assertEqual(library_db.list_tracks(self.c)[0]['title'],'Example');self.assertTrue(tid)
        with self.assertRaises(ValueError):m.import_track(self.c,self.row)
        library_db.delete(self.c,tid);m.import_track(self.c,self.row)
    def test_artist_not_track(self):
        with self.assertRaises(ValueError):m.import_track(self.c,dict(self.row,kind='artist'))
    @patch('music_catalog.request')
    def test_search(self,req):
        req.return_value={'recordings':[{'id':'r1','title':'Example','length':190000,'artist-credit':[{'name':'Artist'}],'releases':[{'title':'Album','id':'rel','date':'2025'}]}]}; r=m.mb_search('Example')[0]; self.assertEqual((r['artist'],r['duration'],r['release_id']),('Artist','3:10','rel'))
    @patch('music_catalog.request',return_value={'releases':[]})
    def test_recent(self,req):
        m.search('','release',date(2026,12,24));self.assertIn('2026-11-24 TO 2026-12-24',req.call_args.args[1]['query'])
    @patch('music_catalog.request',return_value={'results':[{'trackId':123,'trackName':'Example','artistName':'Artist','trackTimeMillis':190000,'previewUrl':'https://example.com/preview'}]})
    def test_itunes(self,req):
        r=m.itunes_search('Example')[0]; self.assertEqual(r['duration'],'3:10'); self.assertEqual(r['id'],'itunes:123'); self.assertTrue(r['preview']); self.assertNotIn('api_key',req.call_args.args[1])
    @patch('music_catalog.mb_search',return_value=[{'id':'fallback'}])
    @patch('music_catalog.itunes_search',side_effect=TimeoutError)
    def test_fallback(self,first,second):self.assertEqual(m.search('fallback')[0]['id'],'fallback')
    def test_upcoming(self):
        tid=m.import_track(self.c,self.row);self.c.execute("INSERT INTO release_plans(track_id,title,artist,album,release_date,status,checklist) VALUES(?,?,?,?,?,?,?)",(tid,'Example','Artist','Album','2026-12-25','Scheduled',15));self.assertEqual(len(m.upcoming(self.c,date(2026,12,24))),1)
