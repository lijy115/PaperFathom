"""Operator tests use synthetic data in a private in-memory database."""
from contextlib import closing
from io import BytesIO
from pathlib import Path
import argparse
import json
import sqlite3
import unittest
from unittest.mock import patch

from paperfathom import board


def sample():
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.executescript((board.ROOT / 'backend/schema.sql').read_text(encoding='utf8'))
        db.execute("""INSERT INTO posts(type,nickname,title,content,visibility,issue_number,status,
            fingerprint,created_at,updated_at) VALUES('issue','','Test','材料','public',4,'pending','a','t','t')""")
        db.execute("""INSERT INTO posts(type,parent,nickname,title,content,visibility,official,
            fingerprint,created_at,updated_at) VALUES('reply',1,'PaperFathom','','Reply','public',1,'b','u','u')""")
        db.execute("INSERT INTO likes VALUES(1,'example')")
        db.execute("UPDATE posts SET status='resolved',updated_at='v' WHERE id=1")
        return board.export_pages(lambda q: {
            'revision': 1, 'rows': [dict(r) for r in db.execute("SELECT * FROM " + q['table'] + " ORDER BY rowid")]})


class BoardTests(unittest.TestCase):
    def test_operator_identifies_itself_to_worker(self):
        origin = 'https://paperfathom-board.test.workers.dev'
        with patch.object(board.request, 'build_opener') as opener:
            opener.return_value.open.return_value = BytesIO(b'[]')
            self.assertEqual(board.api({'origin': origin, 'admin': 'example'}, {'view': 'issues'}), [])
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, origin + '/admin?view=issues')
            self.assertTrue(req.get_header('User-agent').startswith('PaperFathom Operator/'))
            self.assertNotIn('example', req.get_header('User-agent'))

    def test_roundtrip(self):
        snap = sample()
        counts = board.restore_check(json.loads(json.dumps(snap)))
        self.assertEqual((counts['posts'], counts['actions'], counts['likes']), (2, 2, 1))
        self.assertNotIn('throttle', snap['tables'])

    def test_restore_pre_ownership_archive(self):
        snap = sample()
        snap['format'] = 1
        del snap['tables']['ownership']
        result = board.restore_check(snap)
        self.assertEqual(result['posts'], 2)
        self.assertEqual(result['likes'], 1)
        self.assertNotIn('ownership', result)

    def test_private_ownership_roundtrip(self):
        snap = sample()
        self.assertEqual(snap['format'], 2)
        rows = snap['tables']['ownership']
        self.assertEqual(rows[0]['post'], 2)
        rows.insert(0, dict(post=1, owner='a' * 64, tag='1234BEEF', edit_count=0,
                            edited_at=None, deleted_at=None, pending_edit='A proposed change',
                            pending_at='w', pending_key='test'))
        self.assertEqual(board.restore_check(snap)['ownership'], 2)
        rows[0].update(pending_edit=None, pending_key=None, pending_at=None,
                       owner=None, tag=None, deleted_at='z')
        with self.assertRaisesRegex(ValueError, 'inconsistent author'):
            board.restore_check(snap)

    def test_additive_migration_never_infers_a_visitor(self):
        sql = (board.ROOT / 'backend/schema.sql').read_text(encoding='utf8')
        old, _ = sql.split('-- Additive ownership migration.')
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript(old)
            db.execute("""INSERT INTO posts VALUES
                (30,'issue',NULL,15,'同名','','历史内容','pending','public',0,'fixture','t','t')""")
            prior = db.execute('SELECT * FROM posts').fetchall()
            for _ in range(2):
                db.executescript(sql)
                self.assertEqual(db.execute('SELECT * FROM posts').fetchall(), prior)
                self.assertEqual(db.execute('SELECT value FROM numbering').fetchone(), (15,))
                self.assertEqual(db.execute('SELECT * FROM ownership').fetchall(), [])
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_resume_detects_mutation(self):
        with self.assertRaises(ValueError):
            board.export_pages(lambda q: {'revision': q['page'], 'rows': [{}] * 100})

    def test_restore_rejects_broken_issue_counter(self):
        snap = sample()
        snap['tables']['numbering'][0]['value'] = 1
        with self.assertRaises(ValueError):
            board.restore_check(snap)

    def test_reject_wrong_parent(self):
        snap = sample()
        snap['tables']['posts'][1]['parent'] = 99
        with self.assertRaises(sqlite3.IntegrityError):
            board.restore_check(snap)

    def test_credentials_not_sent_to_other_host(self):
        with self.assertRaises(ValueError):
            board.api({'origin': 'https://paperfathom-board.test.workers.dev.invalid', 'admin': 'example'})
        self.assertIsNone(board.NoRedirect().redirect_request(None))

    def test_admin_views_and_confirm(self):
        cli = argparse.ArgumentParser()
        board.register(cli.add_subparsers())
        with patch.object(board,'load_private',return_value={}), patch.object(board,'api',return_value=[]) as api:
            for view in board.VIEWS:
                board.run(cli.parse_args(['board',view,'--page','2']))
                api.assert_called_with({}, {'view':view, 'page':2})
            with self.assertRaises(ValueError):
                board.run(cli.parse_args(['board','delete','1','--confirm','2']))
            self.assertEqual(api.call_count,len(board.VIEWS))

    def test_untrusted_backup_file(self):
        with self.assertRaises(ValueError):
            board.run(argparse.Namespace(operation='verify-backup',archive='../other.pf'))
