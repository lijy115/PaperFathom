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

    def test_verified_proceedings_title_all_pages(self):
        from unittest.mock import Mock
        from paperfathom.classifier import load_rules
        from paperfathom.collector import paper_page
        client=Mock()
        client.policy=load_rules()["sources"]
        client.get.return_value=b'{"message":{"total-results":0,"items":[]}}'
        query="CONF International Geoscience and Remote Sensing Symposium"
        for year,offset in [(2026,0),(2026,20),(2025,0)]:
            paper_page(client,"crossref",query,date(year,1,1),date(year,12,28),20,offset)
            args=client.get.call_args.args[1]
            self.assertEqual("container-title:IGARSS 2026 - 2026 IEEE "+query[5:] in args["filter"],year==2026)
            self.assertEqual(args["offset"],offset)
            self.assertEqual(args["query.title"],"remote sensing foundation model")
            self.assertEqual(args["query.container-title"],query[5:])

    def test_cikm_resume_uses_verified_edition_only_in_2026(self):
        from unittest.mock import Mock
        from paperfathom.classifier import load_rules
        from paperfathom.collector import paper_page
        rules=load_rules()
        client=Mock()
        client.policy=rules["sources"]
        client.get.return_value=b'{"message":{"total-results":0,"items":[]}}'
        name=next(row[1] for row in rules["watchlist"]["conference_identity"] if row[0]=="CIKM")
        # Crossref DOI 10.1145/3799682.3841123, ACM main proceedings.
        title="Proceedings of the 35th ACM International Conference on Information and Knowledge Management"
        for yr,offset in [(2026,0),(2026,40),(2025,0),(2027,0)]:
            paper_page(client,"crossref","CONF "+name,date(yr,9,30),date(yr,11,13),20,offset)
            args=client.get.call_args.args[1]
            self.assertEqual("container-title:"+title in args["filter"],yr==2026)
            self.assertIn("type:proceedings-article",args["filter"])
            self.assertEqual(args["offset"],offset)
            self.assertEqual(args["query.title"],"vision language model")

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
        with patch.dict(os.environ,{"PF_VERIFIED":""}):
            old=health.tasks(h,{},[],{},[],specs)
        specs["feed"]=dict(kind="news")
        h["feed"]=dict(statuses={"ok":1},checked_at=LATER,last_success=LATER)
        with patch.dict(os.environ,{"PF_VERIFIED":"123,"+LATER}):
            new=health.tasks(h,old,[dict(ai=dict(at=LATER))],dict(stamp=LATER,health={"hn":{"status":"ok"}}),[],specs)
        self.assertEqual(old["papers"],new["papers"])
        for task in ("trending","news","reading","deployment"):
            self.assertEqual(new[task]["last_success_at"],LATER)

    def test_news_schedule_receipts(self):
        h={"feed":dict(statuses={"ok":1},checked_at=LATER,last_success=LATER)}
        for minute,slot in [(11,"07:11"),(41,"06:41")]:
            with patch.dict(os.environ,dict(PF_START=LATER,PF_SLOT=f"{minute} * * * *",GITHUB_RUN_ID="123")):
                task=health.tasks(h,{},[],{},[],{"feed":{"kind":"news"}})["news"]
                self.assertEqual(task["scheduled_at"][11:16],slot)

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

class EditionTests(unittest.TestCase):
    def setUp(self):
        import sqlite3
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE issues(day,revision,payload)")
        self.row=dict(id="sample",kind="paper",date="2026-12-27",added="2026-12-27",
                      first_seen_at="2026-12-27T08:00:00+00:00",level=3,title="Vision research",
                      reason="符合主题",directions=["A01"],domains=["B01"],status="preprint",
                      quality={"state":"RECOMMENDED","P":80})
        self.stats=health.daily_counts([],STAMP[:10],sources(),health.collection(sources(),STAMP),{},{})

    def publish(self,status="success",rows=None,stamp=STAMP):
        import json
        from paperfathom.digest import issue
        issue(self.db,[self.row] if rows is None else rows,stamp,dict(self.stats,status=status))
        return [json.loads(v[0]) for v in self.db.execute("SELECT payload FROM issues ORDER BY revision")]

    def composite(self):
        from paperfathom.digest import compose
        paper=dict(self.row,id="paper-a",ai={"basis":"abstract","one_line":"研究对照了两种视觉学习方法。"})
        rows=[paper,dict(paper,id="paper-b"),dict(paper,id="paper-c",ai={"basis":"title"})]
        for key in ("a","b"):
            rows.append(dict(id="news-"+key,kind="news",published_at=STAMP,event="event-a",
                             sources=["press"],reports=["news-a","news-b"],title="New vision models"))
        rows.append(dict(rows[-1],id="news-c",published_at="2026-12-27"))
        base=dict(id="event-b",title="Project",platforms=["GitHub"],first=STAMP,items=[{}])
        pulse={"events":[base,dict(base,id="event-c",rid="r-d"),dict(base,id="event-e",news="news-a")]}
        stats=dict(picks=["paper-a"],frontier=["paper-a","paper-b","paper-c"],backfill=["paper-b"],resources=["r-d"])
        return compose(STAMP[:10],rows,stats,pulse,{},{"news":dict(status="partial",finished_at=STAMP)},{})

    def test_daily_de_duplicates_and_checks_evidence(self):
        data=self.composite()
        self.assertEqual(len(data["reports"]),2)
        self.assertEqual(data["events"],["news-a"])
        self.assertEqual(data["health"],{"news":"partial"})
        self.assertEqual(data["outlets"],["press"])
        self.assertNotIn("front",data["columns"])
        ids=[x["id"] for group in data["columns"].values() for x in group]
        self.assertCountEqual(ids,["news-b","paper-a","event-b","r-d"])

    def test_digest_cache_and_attribution(self):
        from paperfathom import digest, ai
        data=self.composite()
        job=ai.digest_job(data)
        key=job["key"]
        p=dict(source="s0",text="报道关注视觉模型。")
        hit=dict(at=STAMP,kind="combined",paragraphs=[p])
        result=digest.editorial(data,{key:hit})
        self.assertEqual(result["summary"][0]["id"],job["labels"]["s0"])
        for bad in ([p,p],[dict(p,source="s404")],[dict(p,text="模型提升42%")],[dict(p,text="<b>研究</b>")]):
            self.assertNotIn("summary",digest.editorial(data,{key:dict(hit,paragraphs=bad)}))
        with patch.object(ai,"now",return_value=STAMP),patch.object(ai,"execute") as send:
            ai.plan_bulletin([],[],{key:hit},None,None,None,data)
            send.assert_not_called()
        values={name:"" for name in job["labels"]}
        values.update(s0="报道关注视觉模型。",s1="这个社区项目正在跟踪。",s2="模型提升42%")
        parsed=ai.digest_sentences(values,job)
        self.assertEqual([p["source"] for p in parsed],["s0","s1"])
        with self.assertRaises(ValueError):
            ai.digest_sentences(dict(values,extra="other"),job)
        with self.assertRaises(ValueError):
            ai.digest_sentences(dict(values,s1=""),job)
        data["columns"]["lead"][0]["title"]="Other news"
        self.assertNotEqual(ai.digest_job(data)["key"],key)

    def test_daily_rebuild_and_guid(self):
        import json
        from xml.etree import ElementTree as ET
        from paperfathom import digest
        data=self.composite()
        def update():
            digest.issue(self.db,[],STAMP,stats=self.stats,digest=data)
            return [json.loads(v[0]) for v in self.db.execute("SELECT payload FROM issues ORDER BY revision")]
        first,=update()
        self.assertEqual(update(),[first])
        data["columns"]["open"][0]["title"]="New project"
        prior,second=update()
        self.assertEqual(first,prior)
        self.assertEqual(digest.feed([first],{}),digest.feed([json.loads(json.dumps(first,sort_keys=True))],{}))
        self.assertEqual(first["number"],second["number"])
        self.assertEqual(second["revision"],2)
        def guid(i):
            feed=ET.fromstring(digest.feed([i],{}))
            self.assertIn("今日日报",feed.findtext("channel/title"))
            return feed.findtext("channel/item/guid")
        self.assertEqual(guid(first),guid(second))

    def test_feedback_review_and_withdrawal(self):
        from paperfathom.publisher import board_snapshot
        issue=dict(number=12,created_at=STAMP,updated_at=STAMP,title="[功能建议] public feature",
                   state="closed",body="可否增加领域筛选",user={"login":"example"},comments=1,labels=[{"name":"public-feedback"}])
        owner=dict(id=212563614)
        event=dict(event="labeled",label=issue["labels"][0],actor=owner,created_at=STAMP)
        reply=dict(user={"id":0},author_association="OWNER",created_at=STAMP,updated_at=STAMP,body="已记录")
        def snapshot():
            return board_snapshot(lambda p: [reply] if "/comments" in p else [event] if "/events" in p else [issue])
        row,=snapshot()
        self.assertEqual(row["category"],1)
        self.assertNotIn("progress",row)
        self.assertNotIn("reply",row)
        reply["user"]=owner
        issue["state_reason"]="completed"
        self.assertEqual(snapshot()[0]["reply"],reply["body"])
        self.assertEqual(snapshot()[0]["progress"],"resolved")
        issue["updated_at"]=LATER
        self.assertEqual(snapshot(),[])
        issue["updated_at"]=STAMP
        issue["body"]="private"+"@"+"example.org"
        self.assertEqual(snapshot(),[])
        issue.update(body="公开反馈",labels=[])
        self.assertEqual(snapshot(),[])

    def test_confirmed_zero(self):
        for state in ("waiting","running","unknown","failed","delayed","partial"):
            self.assertEqual(self.publish(state),[])
        report,=self.publish()
        self.assertTrue(report["zero"])
        self.assertFalse(report["stats"]["indexed"])
        self.assertEqual(report["groups"]["revisit"],["sample"])
        self.assertFalse(report["retrospective"]["sample"]["admitted"])
        self.assertEqual(self.publish(stamp=LATER),[report])
        self.assertEqual(self.publish("failed"),[report])

    def test_empty_success_archive(self):
        from paperfathom.digest import feed
        from xml.etree import ElementTree as ET
        report,=self.publish(rows=[])
        self.assertEqual(report["groups"],{})
        item=ET.fromstring(feed([report],{})).find("channel/item")
        self.assertIn("暂无符合",item.findtext("description"))
        self.assertTrue(item.findtext("link").endswith("/daily/2026-12-28/"))

    def test_new_and_revised(self):
        report,=self.publish()
        r=dict(self.row,first_indexed_at=LATER)
        self.stats["indexed"]=["sample"]
        first,second=self.publish(rows=[r],stamp=LATER)
        self.assertEqual(first,report)
        self.assertFalse(second["zero"])
        self.assertEqual(second["revision"],2)
        self.assertEqual(second["published"],first["published"])
        self.assertEqual(second["number"],first["number"])
        self.assertEqual([first,second],self.publish(rows=[r],stamp=LATER))

    def test_sourced_order(self):
        from paperfathom import ai,digest
        rows=[dict(self.row,id=str(i),ai=dict(basis="title",title_zh="视觉研究"+str(i))) for i in range(3)]
        with patch.object(ai,"current"):
            job=ai.bulletin_job(rows,"2026-12-27")
        for ids in ([],["p0","p0"],["invented"]):
            self.assertRaises(ValueError,ai.bulletin_order,{"order":ids},job)
        order=ai.bulletin_order({"order":["p1","p2"]},job)
        data={"receipt":dict(kind="digest",day="2026-12-27",order=order,at=STAMP)}
        lead=digest.overview("2026-12-27",rows,data)
        self.assertEqual(lead["method"],"selection")
        self.assertEqual(lead["items"][0]["id"],order[0]["id"])
        for row in rows:
            row["alerts"]=["withdrawn"]
        self.assertEqual(digest.overview("2026-12-27",rows,data)["items"],[])

    def test_cached_order_costs_nothing(self):
        from paperfathom import ai
        with patch.object(ai,"bulletin_job",return_value={"key":"cached"}),patch.object(ai,"execute") as send:
            ai.plan_bulletin([],[],{"cached":{}},None,None,None)
            send.assert_not_called()

    def test_interrupted_quota_allows_read_only_audit(self):
        from paperfathom import ai
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d,patch.object(ai,"now",return_value=STAMP):
            path=Path(d)/"usage.json"
            reservation=dict(ai.reserve([],"digest","2026-12-28"),open=120)
            ai.save(path,[reservation])
            self.assertRaises(ValueError,ai.load_ledger,path)
            self.assertEqual(ai.load_ledger(path,audit_only=True),[reservation])
            self.assertRaises(ValueError,ai.balance,[reservation],"2026-12-28")

    def test_overlap_and_idempotent_dedup(self):
        sample=sources()
        for source in sample.values():
            source["identified"]={}
        sample["crossref"]["identified"]={"p1":2,"p2":1}
        sample["pubmed"]["identified"]={"p1":1}
        task=health.collection(sample,STAMP)
        counts=health.daily_counts([],STAMP[:10],sample,task,{},{})
        self.assertEqual(counts["duplicates"],2)
        self.assertTrue(counts["complete_audit"])
        counts["day"]=STAMP[:10]
        again=health.daily_counts([],STAMP[:10],sample,task,{},counts)
        self.assertEqual(again["duplicates"],2)
        sample["crossref"]["checked_at"]=LATER
        self.assertEqual(health.daily_counts([],STAMP[:10],sample,task,{},counts)["duplicates"],5)
