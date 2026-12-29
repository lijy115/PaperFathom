import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from paperfathom.publisher import views


class Views(unittest.TestCase):
    def test_content_hash_and_partitions(self):
        rows = [dict(kind="paper",id=str(i),date="2026-12-24",added="2026-12-25",
                     directions=["A01","A01"],domains=["B02"],assessment={"grade":"U"})
                for i in range(1021)]
        snapshot = dict(rows=rows,meta={"health":{}},issues=[])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def load(name):
                raw=(root/name).read_bytes()
                self.assertTrue(hashlib.sha256(raw).hexdigest().startswith(name[-21:-5]))
                return json.loads(raw)
            views(root,snapshot)
            start=json.loads((root/"start.json").read_bytes())
            self.assertEqual(len(start["rows"]),6)
            self.assertEqual(start["summary"]["matrix"]["A01B02"],1021)
            self.assertEqual(len(start["search"]),7)
            index=[r for url in start["search"] for r in load(url)]
            self.assertFalse(any("assessment" in r for r in index))
            self.assertEqual(len({x["id"] for r in {i["part"] for i in index} for x in load(r)}),1021)
            snapshot["rows"]=rows[:1]
            views(root,snapshot)
            self.assertEqual(len(list((root/"records").iterdir())),4)
            self.assertNotIn("news",load(json.loads((root/"start.json").read_bytes())["library"]))
            self.assertFalse((root/start["search"][0]).exists())

    def test_wire_uses_news_instead_of_community(self):
        now="2026-12-28T01:30:00+00:00"
        root=dict(id="a",kind="news",title="Notice",brief="Brief",date=now[:10],sources=["lab"],
                  reports=["a","b"],event="one",eligible=True,attribution={"org":"Lab"},event_at=now)
        rows=[root,dict(root,id="b",eligible=False),dict(root,id="c",reports=["c"],event="two",eligible=False),
              dict(root,id="d",reports=["d"],event="three",event_at="2026-11-21T01:30:00+00:00")]
        with tempfile.TemporaryDirectory() as tmp:
            site=Path(tmp)
            views(site,dict(rows=rows,meta={"stamp":now,"health":{}},issues=[],pulse={"events":[]}))
            start=json.loads((site/"start.json").read_bytes())
            load=lambda name:json.loads((site/start[name]).read_bytes())
            self.assertEqual([r["id"] for r in load("wire")["news"]],["a","b"])
            self.assertEqual(len(load("reading")["news"]),4)
