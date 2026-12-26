import json
import sqlite3
import unittest
from unittest.mock import Mock

from paperfathom.catalog import connect, consolidate
from paperfathom.classifier import load_rules
from paperfathom.collector import paper_page
from paperfathom.tracker import migrate, pending, remember
from datetime import date


class Tracker(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def test_version_and_rich_history(self):
        for k in [1, 2, 1]:
            x = dict(source="arxiv", title="Computer Vision", url="https://arxiv.org",
                     arxiv_id=f"2601.11111v{k}", _position=1, _page=1)
            if k == 1:
                x["abstract"] = "Research"
            t = str(self.db.execute("select count(*) from observations").fetchone()[0]+1)
            rows, _ = consolidate(self.db, [(x, "CV", 0)]*2, t, load_rules(), t)
        self.assertEqual(rows[0]["version"], "v2")
        self.assertEqual(rows[0]["evidence"], "E1")
        self.assertEqual(rows[0]["last_substantive_update"], "2")
        self.assertEqual(self.db.execute("select count(*) from observations").fetchone()[0], 3)
        self.assertEqual(self.db.execute("select count(*) from lifecycle where event='version'").fetchone()[0], 2)
        migrate(self.db)
        self.assertEqual(self.db.execute("select count(*) from migrations").fetchone()[0], 1)

    def test_rollback_malformed(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("create table entries(id text primary key,payload text)")
            db.execute("insert into entries values('a','{}')")
            db.commit()
            with self.assertRaises(ValueError):
                migrate(db)
            self.assertEqual(db.execute("pragma user_version").fetchone()[0], 0)
            self.assertEqual(db.execute("select count(*) from entries").fetchone()[0], 1)
            self.assertFalse(db.execute("select name from sqlite_master where name='runs'").fetchone())
        db.close()

    def test_split_and_resume(self):
        a = dict(source="arxiv", topic="CV", query="vision", start="2026-01-01",
                 end="2026-01-07", status="ok", returned=8, limited=True)
        def store(n):
            remember(self.db, dict(batch=str(n), collected_at="now", health={}, audits=[a]))
            return pending(self.db)["arxiv", "CV"]
        q = store(1)
        self.assertEqual(q[0][1], "2026-01-04")
        a.update(resume=True, start=q[0][0], end=q[0][1], limited=False)
        self.assertEqual(store(2), q[1:])

    def test_completed_window_clears_covered_backlog(self):
        a=dict(source="crossref",topic="test",query="term",start="2026-01-01",end="2026-01-07",
               status="ok",returned=8,limited=True)
        for i in range(2):
            remember(self.db,dict(batch=str(i),collected_at="t",health={},audits=[a]))
        self.assertEqual(len(pending(self.db)["crossref","test"]),2)
        a.update(limited=False,returned=13)
        remember(self.db,dict(batch="3",collected_at="t",health={},audits=[a]))
        self.assertFalse(pending(self.db))

    def test_pubmed_fallback(self):
        client = Mock()
        client.get.return_value = json.dumps({"esearchresult": {"idlist": [], "count": 0}})
        paper_page(client, "pubmed", "3D medical vision language", date.today(), date.today(), 8, 0)
        self.assertEqual(client.get.call_count, 4)
