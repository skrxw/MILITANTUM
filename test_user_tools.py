import sqlite3
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch
from contextlib import closing
import os
import user_tools
import mail_service
from accounts import Accounts

class TestUserTools(unittest.TestCase):
    def test_password_feedback(self):
        self.assertIn('Too short', user_tools.password_feedback('abc')[0])
        self.assertIn('minimum', user_tools.password_feedback('abcdefgh')[0])
        self.assertIn('12+', user_tools.password_feedback('abcdefghijkl')[0])

    def test_local_smtp_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'.env'
            user_tools.write_smtp_config(path,'smtp.example.com','465','Alice@example.com','sample-password')
            with patch.object(mail_service,'ENV_FILE',path), patch.dict(os.environ,{},clear=True):
                self.assertEqual(mail_service.settings()['user'],'alice@example.com')
                self.assertEqual(mail_service.settings()['port'],'465')
                user_tools.write_smtp_config(path,'smtp.example.com','587','Alice@example.com','updated-password')
                self.assertEqual(mail_service.settings()['port'],'587')
                self.assertEqual(mail_service.settings()['password'],'updated-password')

    def test_reject_invalid_smtp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'.env'
            for args in [('bad host','465','alice@example.com','test'),('smtp.example.com','99999','alice@example.com','test'),('smtp.example.com','465','not-an-email','test'),('smtp.example.com','465','alice@example.com','a\nb')]:
                with self.assertRaises(ValueError):
                    user_tools.write_smtp_config(path,*args)
            self.assertFalse(path.exists())

    def test_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); d=root/'data';d.mkdir()
            with closing(sqlite3.connect(d/'user_1.db')) as c:
                c.execute('CREATE TABLE tracks (name TEXT)')
                c.execute('INSERT INTO tracks VALUES (?)',('test song',))
                c.commit()
            (d/'.env').write_text('SECRET=do not copy')
            output=root/'backup.zip'
            user_tools.backup_databases(d,output)
            with ZipFile(output) as z:
                self.assertEqual(z.namelist(),['data/user_1.db'])
                z.extractall(root/'restored')
            with closing(sqlite3.connect(root/'restored/data/user_1.db')) as c:
                self.assertEqual(c.execute('SELECT name FROM tracks').fetchone()[0],'test song')
                self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_daily_backup_once(self):
        from datetime import date
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with closing(sqlite3.connect(root/'user_1.db')) as c:
                c.execute('CREATE TABLE t (v TEXT)')
                c.commit()
            first = user_tools.daily_backup(root,date(2026,12,23))
            self.assertTrue(first.exists())
            self.assertIsNone(user_tools.daily_backup(root,date(2026,12,23)))
            self.assertTrue(user_tools.daily_backup(root,date(2026,12,24)).exists())

    def test_signup_last_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Accounts(Path(tmp)/'accounts.db')
            try:
                user=a.register('Demo User','demo@example.com','longpassword','longpassword')
                self.assertTrue(a.profile(user)['last_login'])
            finally:
                a.conn.close()

if __name__=='__main__': unittest.main()
