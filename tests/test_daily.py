"""Beijing clock, compensation, publication continuity and issue receipts."""
import os
import unittest
from datetime import datetime, date
from unittest.mock import patch
from paperfathom import health
from paperfathom.classifier import ROOT

STAMP="2026-12-28T01:00:00+00:00"
LATER="2026-12-28T07:18:00+00:00"


def sources():
    return {s:dict(statuses={"ok":1},last_success=STAMP,checked_at=STAMP) for s in health.CORE}


class HealthTests(unittest.TestCase):
    def test_checkpoints(self):
        records=sources()
        tick=datetime.fromisoformat(LATER)
        self.assertFalse(health.due(records,tick,True))
        self.assertEqual(set(health.due(records,tick)),set(records))
        records["pubmed"]["gaps"]=1
        records["arxiv"]["last_success"]="2026-12-27T01:00:00+00:00"
        records["hf"]["errors"]={"throttled":1}
        records["hf"]["next_retry"]="2026-12-28T08:00:00+00:00"
        self.assertEqual(health.due(records,tick,True),{"pubmed":"retry","arxiv":"missed"})
        self.assertNotIn("hf",health.due(records,tick))

    def test_retry_offset(self):
        policy=dict(supplement={"pubmed":"retry"},catchup_budget=3,
                    catchup={("pubmed","Medical"):[["2026-12-27","2026-12-28",40]]})
        with patch("paperfathom.collector.collect",return_value=([],{})) as collect:
            health.resume(None,"pubmed",policy,[("Medical","vision")],date(2026,12,28))
            collect.assert_called_once_with(None,"pubmed",date(2026,12,27),date(2026,12,28),"vision",40,True)

    def test_task_boundaries(self):
        group=sources()
        full=health.collection(group,STAMP,expected=health.CORE)
        self.assertEqual(full["status"],"success")
        group["hf"]["statuses"]={"failed":1}
        partial=health.collection(group,LATER,full,health.CORE)
        self.assertEqual(partial["status"],"partial")
        self.assertEqual(partial["last_success_at"],STAMP)
        for h in group.values():
            h["statuses"]={"failed":1}
        fail=health.collection(group,LATER,partial,health.CORE)
        self.assertEqual(fail["status"],"failed")
        self.assertEqual(fail["last_success_at"],STAMP)

    def test_other_tasks_do_not_refresh_papers(self):
        h=sources()
        specs={k:dict(kind="paper") for k in h}
        old=health.tasks(h,{},[],{},[],specs)
        specs["feed"]=dict(kind="news")
        h["feed"]=dict(statuses={"ok":1},checked_at=LATER,last_success=LATER)
        with patch.dict(os.environ,{"PF_VERIFIED":"123,"+LATER}):
            new=health.tasks(h,old,[dict(ai=dict(at=LATER))],dict(stamp=LATER,health={"hn":{"status":"ok"}}),[],specs)
        self.assertEqual(old["papers"],new["papers"])
        for task in ("trending","news","reading","deployment"):
            self.assertEqual(new[task]["last_success_at"],LATER)

    def test_workflow_write_guards(self):
        text=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        self.assertIn("17 2,7,13 * * *",text)
        self.assertIn("group: paperfathom-pages",text)
        writer=text.split("Commit public shards only")[1]
        self.assertLess(writer.index("ls-remote origin refs/heads/public-data"),writer.index("push origin HEAD:public-data"))
        self.assertNotIn("--force",writer)

class CountsTests(unittest.TestCase):
    def test_verified_transition(self):
        old=dict(id="one",kind="paper",added="2026-12-26",date="2025-07-01",level=1,
                 quality={"state":"REVIEW"})
        promoted=dict(old,level=2,quality={"state":"INDEXED"},evidence="E2")
        fresh=dict(promoted,id="two",added="2026-12-28",date="2026-12-28",status="published",
                   published_at="2026-12-28",changed="2026-12-28",version="v2")
        rows=[promoted,fresh]
        health.transitions(rows,{"one":old},STAMP)
        health.transitions(rows,{x["id"]:x.copy() for x in rows},LATER)
        self.assertEqual(promoted["first_indexed_at"],STAMP)
        self.assertEqual(promoted["added"],old["added"])
        task=health.collection(sources(),LATER)
        s=health.daily_counts(rows,"2026-12-28",sources(),task,{"r-a":"2026-12-28"},{})
        self.assertEqual(s["candidates"],["two"])
        self.assertEqual(s["indexed"],["one","two"])
        self.assertEqual(s["backfill"],["one"])
        self.assertEqual(s["published"],["two"])
        self.assertEqual(s["fulltext"],["one","two"])
        self.assertEqual(s["resources"],["r-a"])
        self.assertEqual(s["changed"],["two"])
        self.assertEqual(health.daily_counts(rows,"2026-12-28",sources(),task,{"r-a":"2026-12-28"},s),s)

    def test_unknown_historical_admission(self):
        row=dict(kind="paper",id="legacy",quality={"state":"INDEXED"})
        health.transitions([row],{row["id"]:row.copy()},STAMP)
        self.assertNotIn("first_indexed_at",row)
