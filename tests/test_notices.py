import unittest
import json
from xml.etree import ElementTree as ET
from paperfathom.collector import parse_crossref
from paperfathom.publisher import attach_notices
from paperfathom.digest import feed
from paperfathom.catalog import connect,register


class Notices(unittest.TestCase):
    def test_d03_titles_are_not_identifiers(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        first=register(db,dict(title="Test",doi="10.1111/first"),"t")
        second=register(db,dict(title="Test",doi="10.1111/second"),"t")
        self.assertNotEqual(first[0],second[0])

    def test_d14_explicit_targets(self):
        data = {"DOI":"10.2222/notice","update-to":[{"DOI":"10.2222/PAPER","type":"retraction"}]}
        notice = next(parse_crossref(json.dumps({"message":{"items":[data]}})))
        notice.update(kind="paper",id="n",sources=["crossref"])
        target = dict(title="Test",id="p",doi="10.2222/paper",kind="paper",sources=["crossref"],focus=True)
        other = dict(target,id="b",doi="10.2222/other")
        for _ in range(2):
            attach_notices([target,other,notice])
        self.assertEqual(target["alerts"],[dict(id="n",reason="retraction")])
        self.assertFalse(target["focus"])
        self.assertTrue(other["focus"])
        issue = dict(number=1,revision=1,day="2026-12-20",published="2026-12-20T00:00:00+00:00",
                     groups={"A01":["p"]},headlines={"p":"Old title"})
        rss=feed([issue],{"p":target})
        self.assertIn("撤回",ET.fromstring(rss).findtext("channel/item/description"))
        self.assertEqual(issue["headlines"]["p"],"Old title")
