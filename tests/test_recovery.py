"""Recovery invariants. Fixtures use synthetic IDs and an explicit UTC clock."""
import copy
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from paperfathom import (ai,bulletin,catalog,collector,health,markets,news,
                         proceedings,publication,publisher,recovery,tracker)
from paperfathom.classifier import load_rules, ROOT
from test_newsdesk import report

NOW=datetime(2026,12,30,3,25,tzinfo=timezone.utc)
STAMP=NOW.isoformat()
DAY=NOW.date()


def page(total,*ids,cursor="next"):
    items=[dict(DOI="10.9999/"+k,title=["Visual model "+k],URL="https://example.org/"+k,
                published={"date-parts":[[2026,12,29]]}) for k in ids]
    return json.dumps({"message":{"total-results":total,"items":items,"next-cursor":cursor}}).encode()


class Replies:
    def __init__(self,*replies):
        self.calls=[]
        self.replies=iter(replies)
        self.policy=dict(sources={"crossref":dict(kind="paper",date="pub-date")},pages=8,page_size=2)

    def get(self,name,args=None):
        self.calls.append(dict(at=STAMP,query=args))
        obj=next(self.replies)
        if isinstance(obj,Exception):
            raise obj
        return obj


class Retrieval(unittest.TestCase):
    def test_material_order_and_host_specific_retry_survive_next_runner(self):
        rows=[dict(kind="paper",id="paper-"+format(i,"024x"),title="Vision "+str(i),
                   authors=["Author"],doi="10.9999/"+str(i).zfill(3),
                   quality={"state":"INDEXED" if i>=25 else "REVIEW"}) for i in range(48)]
        rows[-1].update(status="retracted",_licensed="No longer eligible.")
        rows[-2]["alerts"]=["withdrawal"]
        calls=[]
        checks={}
        waits=[]
        def fetch(keys,origin):
            calls.append((origin,list(keys)))
            if origin=="crossref":
                raise HTTPError("https://example.org/",429,"rate limited",{"Retry-After":"10000"},None)
            for key in keys:
                yield key,"Vision "+str(int(key.split("/")[-1])),"Independent secondary abstract. "*5,False,None
        start=datetime.now(timezone.utc)
        collector.recover_material(rows,fetch=fetch,sleep=waits.append,checks=checks)
        self.assertEqual([a for a,b in calls],["crossref","epmc","epmc","epmc"])
        self.assertEqual(calls[0][1],[r["doi"] for r in rows[25:41]])
        self.assertGreaterEqual(waits[0],1)
        self.assertEqual(checks["crossref"]["batches"],1)
        self.assertEqual(checks["crossref"]["http"],429)
        self.assertGreaterEqual(datetime.fromisoformat(checks["crossref"]["next_retry"]),start+timedelta(seconds=9999))
        self.assertEqual(checks["epmc"]["matched"],46)
        self.assertNotIn("_licensed",rows[-1])
        self.assertFalse(any("_licensed" in r for r in rows))
        self.assertNotIn("material",rows[-2])
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            ai.write_checked(folder/"material-checks.json",checks)
            saved=collector.material_checks(folder)
            self.assertEqual(checks,saved)
            with tempfile.TemporaryDirectory() as other:
                second=collector.material_checks(Path(other),{"material_checks":saved})
            calls.clear()
            collector.recover_material([dict(kind="paper",doi="10.9999/050",title="Vision 50")],
                                       fetch=fetch,sleep=lambda d:None,checks=second)
            self.assertEqual([a for a,b in calls],["epmc"])
            self.assertFalse(collector.material_blocked(second,"crossref",now=start+timedelta(hours=4)))
            self.assertNotIn("https:",json.dumps(second))

    def test_material_empty_and_failed_batches_preserve_grants_and_do_not_fake_checks(self):
        import hashlib
        title="Vision model"
        receipt=dict(license="CC BY 4.0",found=True,title=hashlib.sha256(title.encode()).hexdigest(),
                     fingerprint="a"*64,source="crossref",version=None)
        rows=[dict(kind="paper",doi="10.9999/01",title=title,material=dict(receipt)),
              dict(kind="paper",doi="10.9999/02",title="Different title")]
        checks={}
        def fetch(keys,origin):
            raise HTTPError("https://example.org/",403 if origin=="crossref" else 503,"blocked",{},None)
        collector.recover_material(rows,fetch=fetch,sleep=lambda d:None,checks=checks)
        self.assertEqual(rows[0]["material"],receipt)
        self.assertNotIn("_licensed",rows[0])
        self.assertNotIn("material",rows[1])
        self.assertEqual(checks["crossref"]["error"],"denied")
        self.assertEqual(checks["epmc"]["error"],"upstream")
        self.assertTrue(all(collector.material_blocked(checks,key) for key in checks))

    def test_material_cooldown_does_not_block_unrelated_apis(self):
        later=(NOW+timedelta(hours=2)).isoformat()
        history={"crossref":{"next_retry":later,"errors":{"throttled":1}}}
        self.assertTrue(collector.material_blocked({},"crossref",history,NOW))
        self.assertFalse(collector.material_blocked({},"epmc",history,NOW))
        self.assertFalse(collector.material_blocked({},"crossref",history,NOW+timedelta(hours=2)))
        checks={"acl":{"last_id":"two"}}
        rows=[{"id":k} for k in ("one","two","three")]
        self.assertEqual(collector.rotate_material(rows,checks,"acl",2),[rows[2],rows[0]])

    def test_epmc_xml_throttle_propagates_to_the_host(self):
        from io import BytesIO
        key="10.9999/1"
        item={"doi":key,"pmcid":"PMC123","license":"cc by","title":"Vision"}
        page=BytesIO(json.dumps({"resultList":{"result":[item]}}).encode())
        err=HTTPError("https://example.org/",429,"slow down",{"Retry-After":"45"},None)
        with patch.object(collector,"urlopen",side_effect=[page,err]) as call:
            with self.assertRaises(HTTPError):
                list(collector.lookup([key],"epmc"))
        self.assertEqual(call.call_count,2)

    def test_edition_batch_stops_at_first_upstream_error(self):
        papers=[dict(id=str(i),doi=f"10.9999/{i}",title=f"Vision {i}") for i in range(24)]
        checks={}
        err=HTTPError("https://example.org/",500,"upstream",{},None)
        with patch.object(publication,"fetch",side_effect=err) as call:
            publication.lookup(papers,{},str(DAY),checks=checks)
        self.assertEqual(call.call_count,1)
        self.assertEqual(checks["crossref"]["http"],500)
        self.assertTrue(collector.material_blocked(checks,"crossref"))

    def test_admitted_licensed_papers_use_remaining_capacity_without_downgrading_evidence(self):
        history=[dict(task=k,accepted=40,open=0,history=0,day="2026-12-27",amount=0,pilot=0)
                 for k in ("pilot","expand")]
        rows=[dict(id=f"paper-{i:024x}",title="Vision evaluation "+str(i),kind="paper",level=2,
                   doi=f"10.9999/{i}",authors=["Researcher"],quality={"state":state},evidence="E2")
              for i,state in enumerate(("INDEXED","FEATURED","REVIEW","EXCLUDED"))]
        rows[1]["signals"]={"key":ai.source_key(rows[1])}
        def fetch(keys,origin):
            for key in keys:
                yield key,rows[int(key.split("/")[-1])]["title"],"Visual generalization is evaluated on two independent datasets. "*2,True,None
        collector.recover_material(rows,fetch=fetch,sleep=lambda d:None)
        self.assertTrue(all(r["evidence"]=="E2" for r in rows))
        jobs=ai.select(rows,history,"details","2026-12-27")
        self.assertEqual([r["id"] for r,j in jobs],[rows[1]["id"],rows[0]["id"]])
        self.assertTrue(all(j["full"] for r,j in jobs))
        rows[0]["_licensed"]+="corrupted"
        self.assertEqual(len(ai.select(rows,history,"details","2026-12-27")),1)

    def test_material_titles_preserve_words_and_indices(self):
        for label,source,expected in (
                ("S2D network","S&lt;sup&gt;2&lt;/sup&gt;D network",True),
                ("<i>Model</i> evaluation","Model evaluation",True),
                ("A <em>visual</em> corpus","A visual corpus",True),
                ("S2D network","S<sup>3</sup>D network",False),
                ("Network and optimization","Network",False),
                ("Model evaluation","<i>Model evaluation",False)):
            with self.subTest(label=label,source=source):
                item=dict(kind="paper",title=label,authors=["Author"],doi="10.9999/a")
                def fetch(keys,origin):
                    yield keys[0],source,"Study of supervised transfer on two separate test sets. "*3,False,None
                collector.recover_material([item],fetch=fetch,sleep=lambda seconds:None)
                self.assertEqual(item["material"]["found"],expected)
                self.assertEqual(item["title"],label)
                self.assertNotIn("_licensed",item)

    def test_rights_without_text_cannot_license_a_different_excerpt(self):
        item=dict(kind="paper",title="Model evaluation",authors=["Author"],doi="10.9999/a",
                  _licensed="Transient text from the previous version.")
        def fetch(keys,origin):
            if origin=="crossref":
                yield keys[0],item["title"],None,True,None
            else:
                yield keys[0],item["title"],"Separately sourced description of evaluation. "*3,False,None
        collector.recover_material([item],fetch=fetch,sleep=lambda seconds:None)
        self.assertTrue(item["material"]["found"])
        self.assertIsNone(item["material"]["license"])
        self.assertNotIn("_licensed",item)

    def check(self,*replies,offset=0):
        client=Replies(*replies)
        result,audit=collector.collect(client,"crossref",DAY,DAY,"computer vision",offset,True)
        return result,audit,client

    def test_directory_identity_and_abstract_evidence_are_separate(self):
        rules=load_rules()
        with closing(catalog.connect(":memory:")) as db:
            for i,level in enumerate(("E0","E1")):
                proof=dict(via=["crossref","miccai"],camera="0001-Paper55555.html",lncs="12345")
                if i:
                    proof.update(abstract_source="miccai",fingerprint=ai.sha("verified abstract"))
                raw=dict(source="crossref",type="book-chapter",published_at="2026-09-20",doi=f"10.9999/abc{i}",
                         title="Visual learning for medical image segmentation",url=f"https://doi.org/10.9999/abc{i}",
                         directory_proof=proof,authors=["A. Author"])
                rows,conflicts=catalog.consolidate(db,[(raw,None,i)],STAMP,rules)
                self.assertEqual(conflicts,[])
                self.assertEqual(rows[0]["verification"],proof)
                self.assertEqual(rows[0]["evidence"],level)

    def test_target_queries_follow_registered_conference_record_types(self):
        from paperfathom import pipeline
        rules=load_rules()
        client=Replies()
        client.policy=rules["sources"]
        for code,title,*_ in rules["watchlist"]["conference_identity"]:
            if code not in ("AAAI","MICCAI"):
                continue
            params,filters=collector.crossref_query(client,"CONF "+title,DAY,DAY)
            self.assertEqual(params,{})
            if code=="AAAI":
                self.assertIn("issn:2374-3468,type:journal-article",filters)
            else:
                self.assertIn("container-title:"+title+" – MICCAI 2026,type:book-chapter",filters)
        row=dict(title="World models for visual learning",type="journal-article",
                 venue="Proceedings of the AAAI Conference on Artificial Intelligence",
                 doi="10.1609/aaai.v40i48.12345",published_at="2026-03-01")
        candidates=[row,dict(row,doi=None),dict(row,venue="AAAI Magazine",doi="10.1609/aaai.v40i3.12345"),
                    dict(row,doi="10.1609/aaai.v39i1.12345",published_at="2025-03-01")]
        audits,selected,_=pipeline.screen([("target/AAAI/2026",candidates,dict(source="crossref"))],rules)
        self.assertEqual(audits[0]["rejected"]["unverified_track"],len(candidates))
        self.assertFalse(selected)

    def test_rotation_reaches_each_eligible_journal_inside_one_window(self):
        from paperfathom import pipeline,serials
        rules=load_rules()
        policy=rules["sources"]
        config=policy["targeted"]
        eligible=set(serials.directory(rules["watchlist"])["journals"])
        last=policy["last_ok"]={}
        for i in range(config["window"]):
            if i in (1,6,8):
                continue
            end=DAY+timedelta(days=i)
            jobs=pipeline.target_windows(rules,end)
            self.assertLessEqual(len(jobs),config["per_run"])
            for label,q,lo,hi in jobs:
                key=("crossref",label)
                if label.count("/")==1:
                    self.assertIn(label.split("/")[1],eligible)
                    self.assertTrue(q.startswith("ISSN "))
                    self.assertEqual((hi-lo).days+1,config["window"])
                    if key in last:
                        self.assertLessEqual(lo,date.fromisoformat(last[key])+timedelta(days=1))
                    last[key]=str(hi)
        self.assertEqual({label.split("/")[1] for _,label in last},eligible)

    def test_oldest_journal_recovers_without_skipping_days_or_stealing_a_page(self):
        from paperfathom import pipeline,serials
        rules=load_rules()
        policy=rules["sources"]
        eligible=list(serials.directory(rules["watchlist"])["journals"])
        last=policy["last_ok"]={("crossref","target/"+j):str(DAY) for j in eligible}
        first,second=["target/"+j for j in eligible[:2]]
        for label in (first,second):
            last["crossref",label]=str(DAY-timedelta(days=70))
        policy["catchup"]={("crossref",first):[[str(DAY),str(DAY),17]]}
        jobs=pipeline.target_windows(rules,DAY)
        self.assertNotIn(first,[x[0] for x in jobs])
        self.assertEqual(jobs[0][0],second)
        self.assertEqual(jobs[0][2:],(DAY-timedelta(days=69),DAY-timedelta(days=40)))
        self.assertEqual(policy["catchup"]["crossref",first][0][-1],17)

    def test_europe_pmc_sweep_delta_and_recovery_use_all_configured_topics(self):
        from paperfathom import pipeline
        full=load_rules()
        terms=full["keywords"]["queries"]
        policy=full["sources"]
        policy["sources"].update(policy["extensions"])
        policy.update(incremental=True)
        expect={label:q for label,q,*_ in terms}
        self.assertTrue(any("Medical" not in label for label in expect))
        def fetched(client,name,lo,hi,q,offset=0,*args):
            return [],dict(source=name,start=str(lo),end=str(hi),query=q,calls=[],status="ok",
                           limited=False,offset=offset)
        with patch.object(pipeline,"collect",side_effect=fetched):
            sweep=pipeline.by_source(("epmc",policy,terms,DAY,7))
        self.assertEqual({label:a["query"] for label,_,a in sweep},expect)
        policy["supplement"]={"epmc":"fresh"}
        with patch.object(collector,"collect",side_effect=fetched):
            delta=health.resume(collector.Client(policy),"epmc",policy,terms,DAY)
        self.assertEqual({label:a["query"] for label,_,a in delta},expect)
        key="Computer Vision"
        policy.update(supplement={"epmc":"retry"},catchup={("epmc",key):[[str(DAY),str(DAY),100]]})
        with patch.object(collector,"collect",side_effect=fetched):
            [(label,_,audit)]=health.resume(collector.Client(policy),"epmc",policy,terms,DAY)
        self.assertEqual((label,audit["query"],audit["offset"]),(key,expect[key],100))

    def test_arxiv_category_dates_advance_from_last_success_without_jumping(self):
        from paperfathom import pipeline
        policy=load_rules()["sources"]
        key="category/cs.CV"
        end=date(2027,1,4)
        last=date(2026,12,29)
        policy.update(incremental=True,last_ok={("arxiv",key):str(last)})
        def fetch(client,name,lo,hi,*args):
            self.assertEqual(lo,hi)
            return [],dict(source=name,start=str(lo),end=str(hi),calls=[],status="ok",limited=lo.day==31)
        with patch.object(pipeline,"collect",side_effect=fetch):
            result=pipeline.by_source(("arxiv",policy,[],end,7))
        self.assertEqual([a["start"]for _,_,a in result],["2026-12-30","2026-12-31"])
        policy.update(catchup={("arxiv",key):[["2026-12-31","2026-12-31",100]]})
        with patch.object(pipeline,"collect",side_effect=fetch) as retry:
            pipeline.by_source(("arxiv",policy,[],end,7))
        retry.assert_called_once()
        self.assertEqual(retry.call_args.args[4:],(key,100,True))
        policy.update(last_ok={("arxiv",key):"2026-12-31"},catchup={},daily_days=2)
        with patch.object(pipeline,"collect",side_effect=fetch):
            result=pipeline.by_source(("arxiv",policy,[],end,7))
        self.assertEqual([a["start"]for _,_,a in result],["2027-01-01","2027-01-02"])

    def test_arxiv_rechecks_only_provisional_category_dates_after_utc_close(self):
        from paperfathom import pipeline
        policy=load_rules()["sources"]
        key="category/cs.CV"
        policy.update(incremental=True,last_ok={("arxiv",key):"2027-01-01"})
        seen=[dict(topic=key,start=d,end=d,at=stamp)for d,stamp in (
            ("2026-12-30","2026-12-30T06:00:00+08:00"),
            ("2026-12-31","2027-01-01T03:00:00+00:00"),
            ("2027-01-01","2027-01-01T05:00:00+00:00"))]
        with closing(catalog.connect(":memory:")) as db:
            db.execute("INSERT INTO runs VALUES(?,?,?)",("prior",STAMP,json.dumps({"arxiv":{"receipts":seen}})))
            pipeline.defer_papers(policy,db,datetime(2027,1,1,23,55,tzinfo=timezone.utc))
            self.assertEqual(policy["early_category_days"],{date(2026,12,30)})
            pipeline.defer_papers(policy,db,datetime(2027,1,2,0,1,tzinfo=timezone.utc))
            self.assertEqual(policy["early_category_days"],{date(2026,12,30),date(2027,1,1)})
        with patch.object(pipeline,"collect",return_value=([],dict(status="ok",limited=False))) as fetch:
            pipeline.by_source(("arxiv",policy,[],date(2027,1,2),7))
        self.assertEqual([c.args[2]for c in fetch.call_args_list],[date(2026,12,30),date(2027,1,1)])

    def test_previous_month_gap_survives_weekly_sweep_and_delta(self):
        from paperfathom import pipeline
        end=DAY+timedelta(days=-DAY.toordinal()%7)
        last=end-timedelta(days=11)
        policy=load_rules()["sources"]
        policy["last_ok"]={("crossref","Vision"):str(last),("hf",""):str(last)}
        def fetch(client,name,lo,hi,*args):
            return [],dict(source=name,start=str(lo),end=str(hi),calls=[],status="ok",limited=False)
        with patch.object(pipeline,"collect",side_effect=fetch):
            result=pipeline.by_source(("crossref",policy,[("Vision","vision")],end,7))
            self.assertEqual(result[0][2]["start"],str(last-timedelta(days=1)))
            result=pipeline.by_source(("hf",policy,[],end,7))
            days=[(a["start"],a["end"]) for _,_,a in result]
            self.assertIn((str(last+timedelta(days=1)),str(end-timedelta(days=policy["daily_days"]))),days)
        policy.update(supplement={"hf":"fresh","crossref":"fresh"})
        with patch.object(collector,"collect",side_effect=fetch):
            for source in ("crossref","hf"):
                [(_,_,audit)]=health.resume(collector.Client(policy),source,policy,[("Vision","vision")],end)
                self.assertEqual((audit["start"],audit["end"]),(str(last+timedelta(days=1)),str(end)))

    def test_only_recent_windows_can_use_their_spare_capacity(self):
        today=str(DAY)
        earlier=str(DAY-timedelta(days=14))
        for mixed,cap,want in [(True,84,24),(False,84,60),(False,30,30)]:
            schedule=load_rules()["sources"]
            catchup={("crossref","Vision"):[[today,today,0]]}
            if mixed:
                catchup[("crossref","Language")]=[[earlier,earlier,0]]
            schedule.update(catchup=catchup,supplement={"crossref":"retry"},request_budget=cap,time_budget=113)
            client=collector.Client(schedule)
            before=copy.deepcopy(client.policy)
            limits={}
            def fetch(c,name,left,right,*args):
                limits[str(left)]=[c.policy["request_budget"],c.policy["time_budget"]]
                return [],dict(calls=[])
            with patch.object(collector,"collect",side_effect=fetch):
                health.resume(client,"crossref",schedule,[("Vision","vision"),("Language","language")],DAY)
            self.assertEqual(limits[today],[want,113])
            self.assertEqual(client.policy,before)
            if mixed:
                self.assertEqual(limits[earlier],[20,113])

    def test_primary_crossref_uses_spare_pages_before_splitting(self):
        walk=load_rules()["sources"]["crossref_walk"]
        self.assertLessEqual(walk["primary_pages"]*len(load_rules()["keywords"]["queries"]),64)
        first=Replies(page(1,"1"))
        first.policy.update(primary_sweep=True,crossref_walk=walk)
        _,small=collector.collect(first,"crossref",DAY,DAY,"vision")
        self.assertEqual((first.calls[0]["query"]["rows"],small["resume"]),(650,False))
        for primary in (False,True):
            c=Replies(*(page(8,str(n),str(n+1)) for n in range(1,9,2)),page(8))
            c.policy.update(primary_sweep=primary,crossref_walk=dict(walk,rows=2,retry_rows=2))
            rows,audit=collector.collect(c,"crossref",DAY-timedelta(days=1),DAY,"vision")
            self.assertEqual((len(rows),len(c.calls)),(8,5) if primary else (2,1))
            self.assertEqual(audit["limited"],not primary)
            self.assertEqual(audit.get("terminal"),"empty" if primary else None)
        for q,expected in [("ISSN 1234-5678",350),("CONF Vision",500)]:
            c=Replies(page(0))
            c.policy.update(primary_sweep=True,crossref_walk=walk)
            collector.collect(c,"crossref",DAY,DAY,q)
            self.assertEqual(c.calls[0]["query"]["rows"],expected)

    def test_primary_pubmed_rejects_overlap_and_keeps_real_position(self):
        for overlap in (False,True):
            c=Replies()
            c.policy.update(sources=load_rules()["sources"]["sources"],pages=1,page_size=24,primary_sweep=True)
            def batch(off,size):
                return [dict(title="Paper",pmid=str(i),url="https://example.org/"+str(i)) for i in range(off,off+size)]
            with patch.object(collector,"paper_page",side_effect=[
                    (batch(0,100),118),(batch(99 if overlap else 100,18),118)]) as calls:
                rows,a=collector.collect(c,"pubmed",DAY,DAY,"vision")
            self.assertEqual([v.args[-2:] for v in calls.call_args_list],[(100,0),(100,100)])
            self.assertEqual(len(rows),100 if overlap else 118)
            self.assertEqual(a["limited"],overlap)
            self.assertEqual(a.get("error"),"repeated_page" if overlap else None)
            self.assertFalse(a["resume"])

    def test_primary_hf_follows_a_full_page_and_detects_duplicate_ids(self):
        def listing(start,count):
            return json.dumps([{"paper":{"title":"Paper","id":"2612."+str(i).zfill(5)}} for i in range(start,start+count)])
        for repeat in (False,True):
            c=Replies(listing(0,50),listing(49 if repeat else 50,8))
            c.policy.update(sources=load_rules()["sources"]["sources"],pages=1,primary_sweep=True)
            rows,a=collector.collect(c,"hf",DAY,DAY)
            self.assertEqual([x["query"]["p"]for x in c.calls],[0,1])
            self.assertEqual(len(rows),50 if repeat else 58)
            self.assertEqual(a["limited"],repeat)

    def test_arxiv_release_lag_ages_weekly_topics_in_the_primary_run(self):
        from paperfathom import pipeline
        end=DAY+timedelta(days=-DAY.toordinal()%7)
        for primary,shift,lag,expected in ((True,0,1,13),(False,0,1,6),(True,1,1,2),(True,0,18,19)):
            today=end+timedelta(days=shift)
            stop=today-timedelta(days=lag)
            policy=load_rules()["sources"]
            policy.update(incremental=True,primary_sweep=primary,
                          last_ok={("arxiv","vision"):str(stop),("arxiv","category/cs.CV"):str(today)})
            with patch.object(pipeline,"collect",return_value=([],dict(status="ok",limited=False))) as run:
                pipeline.by_source(("arxiv",policy,[("vision","vision")],today,7))
            run.assert_called_once()
            self.assertEqual(run.call_args.args[2:5],(today-timedelta(days=expected),today,"vision"))

    def test_arxiv_release_lag_revisits_each_milestone_only_once(self):
        from paperfathom import pipeline
        day=date(2026,12,29)
        for observed,elapsed,due in ((0,0,False),(0,1,True),(1,3,False),(1,4,True),
                                     (4,6,False),(4,7,True),(7,24,False)):
            stamp=str(day+timedelta(days=observed))+"T01:30:00Z"
            row=dict(topic="category/cs.CV",start=str(day),end=str(day),at=stamp)
            actual=pipeline.category_rechecks({"receipts":[row]},str(day),day+timedelta(days=elapsed))
            self.assertEqual(actual,{day} if due else set())

    def test_arxiv_day_follows_real_pages_and_checks_revisions_and_totals(self):
        def batch(*ids):
            return [dict(arxiv_id="2612.0000"+i,title="Vision",url="https://example.org/paper") for i in ids]
        key="category/cs.CV"
        for second,total,error in [(("3","4"),5,None),(("2v2","4"),5,"repeated_page"),
                                    (("3","4"),6,"total_changed")]:
            c=Replies()
            c.policy.update(sources=load_rules()["sources"]["sources"],pages=1,primary_sweep=True)
            with patch.object(collector,"paper_page",side_effect=[
                    (batch("1","2v1"),5),(batch(*second),total),(batch("5"),5)]) as pages:
                rows,a=collector.collect(c,"arxiv",DAY,DAY,key)
            self.assertEqual(a.get("error"),error)
            self.assertEqual(a["limited"],bool(error))
            self.assertEqual(len(rows),2 if error else 5)
            self.assertEqual([q.args[-1] for q in pages.call_args_list],[0,2] if error else [0,2,4])

    def test_single_day_proof_requires_contiguous_query_pages_across_restarts(self):
        day=str(DAY)
        def observe(step,offset,count,limited,db):
            audit=dict(source="hf",topic="",start=day,end=day,offset=offset,returned=count,
                       total=None,status="ok",limited=limited,calls=[{}],resume=bool(offset))
            stamp=(NOW+timedelta(hours=step)).isoformat()
            h={}
            tracker.remember(db,dict(batch=str(step),collected_at=stamp,health={"hf":h},audits=[audit]))
            return h
        with closing(catalog.connect(":memory:")) as db:
            first=observe(1,0,50,True,db)
            self.assertEqual(first["queue"][0]["page_chain"]["through"],50)
            second=observe(2,50,50,True,db)
            last=observe(3,100,3,False,db)
            self.assertEqual(last["queue"],[])
            self.assertEqual(last["last_complete"],day)
            proof=last["receipts"][0]
            self.assertEqual((proof["offset"],proof["returned"]),(100,3))
            chain=proof["page_chain"]
            self.assertEqual((chain["through"],chain["runs"],chain["requests"]),(103,3,3))
            for changed in (dict(offset=50),dict(query="different"),dict(total=110)):
                audit=dict(source="hf",start=day,end=day,offset=100,returned=3,calls=[{}],
                           status="ok",limited=False,total=None)
                audit.update(changed)
                self.assertIsNone(tracker.page_chain(audit,second["queue"][0],proof["at"]))
        with closing(catalog.connect(":memory:")) as db:
            tail=observe(1,50,3,False,db)
            self.assertNotIn("page_chain",tail["receipts"][0])
            self.assertIsNone(tail["last_complete"])
        with closing(catalog.connect(":memory:")) as db:
            before=observe(1,0,53,False,db)["receipts"][0]
            follow=observe(2,50,3,False,db)["receipts"][0]
            self.assertEqual((follow["at"],follow["returned"]),(before["at"],53))
            self.assertEqual(follow["followup"]["offset"],50)

    def test_single_day_proof_restarts_an_unprovable_resume_at_the_day_boundary(self):
        day=str(DAY)
        def observe(db,step,offset,count,total,limited):
            scan=dict(source="arxiv",topic="vision",query="vision",start=day,end=day,offset=offset,
                      returned=count,total=total,status="ok",limited=limited,calls=[{}],resume=bool(offset))
            state={}
            stamp=(NOW+timedelta(hours=step)).isoformat()
            tracker.remember(db,dict(batch=str(step),collected_at=stamp,health={"arxiv":state},audits=[scan]))
            return state
        for legacy in (True,False):
            with closing(catalog.connect(":memory:")) as db:
                if legacy:
                    db.execute("insert into checkpoints values(?,?,?,?)",
                               ("arxiv","vision",None,json.dumps([[day,day,100]])))
                else:
                    observe(db,1,0,100,104,True)
                result=observe(db,2,100,8,108,False)
                self.assertEqual(result["queue"][0]["window"],[day,day,0])
                self.assertEqual(result["queue"][0]["reason"],"unproven_prefix")
                self.assertIsNone(result["last_complete"])
                self.assertFalse(result["receipts"])
                self.assertEqual(result["resumed"],0)
                done=observe(db,3,0,108,108,False)
                self.assertEqual(done["last_complete"],day)
                self.assertEqual(done["queue"],[])

    def test_primary_page_limits_are_validated(self):
        from paperfathom.classifier import validate
        for keys,invalid in [(("preprint_pages",),33),(("crossref_walk","primary_pages"),7),
                             (("sources","hf","primary_pages"),0),(("sources","pubmed","primary_pages"),True),
                             (("sources","arxiv","primary_pages"),5),(("sources","arxiv","resume_pages"),0)]:
            rules=copy.deepcopy(load_rules())
            obj=rules["sources"]
            for key in keys[:-1]:
                obj=obj[key]
            obj[keys[-1]]=invalid
            with self.assertRaisesRegex(ValueError,keys[-1]):
                validate(rules)

    def test_crossref_resume_changes_page_size_but_requires_a_terminal_page(self):
        for resume,size in [(False,350),(True,650)]:
            c=Replies(page(1,"1"))
            c.policy["crossref_walk"]=load_rules()["sources"]["crossref_walk"]
            rows,a=collector.collect(c,"crossref",DAY,DAY,"vision",0,resume)
            self.assertEqual(c.calls[0]["query"]["rows"],size)
            self.assertEqual((len(rows),a["position"],a["terminal"]),(1,1,"short"))

    def test_pubmed_recovery_uses_saved_offset_and_rejects_unstable_results(self):
        def batch(i,n):
            return [dict(title="Paper",pmid=str(j),url="https://example.org/"+str(j)) for j in range(i,i+n)]
        for reason in ("complete","total_changed","repeated_page"):
            c=Replies()
            c.policy.update(sources=load_rules()["sources"]["sources"],pages=1,page_size=24)
            starts=[]
            def lookup(client,name,query,start,end,n,offset):
                client.calls.append(dict(at=STAMP,query={"retstart":offset,"retmax":n}))
                starts.append((n,offset))
                if len(starts)==1:
                    return batch(offset,n),134
                return batch(123 if reason=="repeated_page" else offset,10),135 if reason=="total_changed" else 134
            with patch.object(collector,"paper_page",side_effect=lookup):
                rows,a=collector.collect(c,"pubmed",DAY,DAY,"vision",24,True)
            self.assertEqual(starts,[(100,24),(100,124)])
            self.assertEqual(len(rows),110 if reason=="complete" else 100)
            self.assertEqual(a.get("error","complete"),reason)
            self.assertEqual(a["limited"],reason!="complete")
            if reason!="complete":
                with closing(catalog.connect(":memory:")) as db:
                    a.update(topic="Vision")
                    tracker.remember(db,dict(batch="1",collected_at=STAMP,health={},audits=[dict(a,
                                     resume=False,status="ok",returned=24,offset=0,error=None)]))
                    tracker.remember(db,dict(batch="2",collected_at=STAMP,health={},audits=[a]))
                    self.assertEqual(tracker.pending(db)[("pubmed","Vision")],[[str(DAY),str(DAY),0]])
        c=Replies()
        c.policy.update(sources=load_rules()["sources"]["sources"],pages=1,page_size=24)
        with patch.object(collector,"paper_page",return_value=(batch(0,24),25)) as lookup:
            rows,a=collector.collect(c,"pubmed",DAY,DAY,"vision")
            self.assertEqual(lookup.call_count,1)
            self.assertEqual(len(rows),24)
            self.assertTrue(a["limited"])

    def test_hf_resumes_from_page_two_and_requires_distinct_ids(self):
        def listing(start,count):
            return json.dumps([{"paper":{"title":"Paper","id":"2612."+str(i).zfill(5)}} for i in range(start,start+count)])
        for repeated in (False,True):
            c=Replies(listing(50,50),listing(98 if repeated else 100,3))
            c.policy.update(sources=load_rules()["sources"]["sources"],pages=1)
            rows,a=collector.collect(c,"hf",DAY,DAY,None,50,True)
            self.assertEqual([x["query"]["p"] for x in c.calls],[1,2])
            self.assertEqual(len(rows),50 if repeated else 53)
            self.assertEqual(a["limited"],repeated)
            if repeated:self.assertEqual(a["error"],"repeated_page")

    def test_count_at_full_page_needs_terminal_probe(self):
        rows,a,c=self.check(page(4,"1","2"),page(4,"3","4"),page(4),offset=120)
        self.assertEqual((len(rows),a["terminal"],a["pages"],a["limited"]),(4,"empty",3,False))
        self.assertTrue(all("offset" not in x["query"] for x in c.calls))
        self.assertEqual(c.calls[0]["query"]["cursor"],"*")
        self.assertEqual(a["position"],4)
        self.assertEqual(a["offset"],120)

    def test_deposit_intervals_resume_across_restores(self):
        def fixture(key,when):
            data=json.loads(page(1,key))
            data["message"]["items"][0]["created"]={"date-parts":[list(when.timetuple()[:3])]}
            return json.dumps(data).encode()
        oldest=DAY-timedelta(days=90)
        fresh=oldest+timedelta(days=1)
        first=Replies(fixture("old",oldest))
        limits=dict(partition_after=2,slices_per_run=1)
        first.policy["crossref_walk"]=limits
        rows,a=collector.collect(first,"crossref",DAY,DAY,"computer vision",2,True)
        self.assertTrue(a["limited"])
        self.assertEqual(len(rows),1)
        self.assertIn("until-created-date:"+str(oldest),first.calls[0]["query"]["filter"])
        # Persist only interval receipts, not the short-lived API cursor.
        a["topic"]="Computer Vision"
        with closing(catalog.connect(":memory:")) as db:
            db.execute("INSERT INTO checkpoints VALUES(?,?,?,?)",("crossref",a["topic"],None,json.dumps([[str(DAY),str(DAY),2]])))
            state={"crossref":{}}
            tracker.remember(db,dict(health=state,audits=[a],batch="c",collected_at=STAMP))
            ticket=json.loads(json.dumps(state["crossref"]["queue"][0]))
            self.assertEqual(ticket["partitions"]["completed"][0]["total"],1)
        for expected in (2,3):
            second=Replies(fixture("new",fresh),page(expected))
            second.policy.update(crossref_walk=limits,deposit_checkpoint=ticket["partitions"])
            rows,a=collector.collect(second,"crossref",DAY,DAY,"computer vision",2,True)
            self.assertIn("from-created-date:"+str(fresh),second.calls[0]["query"]["filter"])
            self.assertEqual(second.calls[1]["query"]["rows"],0)
            self.assertEqual(len(rows),1)
            self.assertEqual(a["position"],2)
            if expected==2:
                self.assertFalse(a["limited"])
                self.assertEqual(a["terminal"],"partitioned")
            else:
                self.assertTrue(a["limited"])
                self.assertEqual(a["error"],"total_changed")
        inconsistent=Replies(fixture("wrong",fresh))
        inconsistent.policy["crossref_walk"]=limits
        rows,a=collector.collect(inconsistent,"crossref",DAY,DAY,"computer vision",2,True)
        self.assertFalse(rows)
        self.assertTrue(a["limited"])
        self.assertEqual(a["status"],"failed")

    def test_small_incomplete_day_uses_partitions_even_without_lane_limits(self):
        import time
        day=str(DAY)
        for cursor in (0,246):
            client=Replies(page(0),page(0),page(0))
            client.blocked=set()
            client.started=time.monotonic()
            client.policy.update(crossref_walk=dict(partition_after=4200))
            before=copy.deepcopy(client.policy)
            window=[day,day,cursor]
            job=dict(topic="Vision",window=window,reason="short_page",query="vision")
            schedule=dict(history={"crossref":{"queue":[job]}},catchup={("crossref","Vision"):[window]},
                          supplement={"crossref":"resume"},catchup_budget=1,request_budget=10,time_budget=60)
            [(topic,rows,a)]=health.resume(client,"crossref",schedule,[],DAY)
            self.assertEqual(a["terminal"],"partitioned")
            self.assertEqual(a["offset"],cursor)
            self.assertEqual(client.policy,before)
            self.assertIn("until-created-date",client.calls[0]["query"]["filter"])

    def test_deposit_interruption_preserves_proofs(self):
        client=Replies(page(0),collector.BudgetError())
        client.policy["crossref_walk"]=dict(partition_after=1)
        rows,a=collector.collect(client,"crossref",DAY,DAY,"computer vision",10,True)
        self.assertTrue(a["limited"])
        self.assertEqual(a["error"],"budget")
        self.assertEqual(len(a["partitions"]["completed"]),1)
        replay=Replies(page(0),page(0),page(0))
        replay.policy.update(crossref_walk=dict(partition_after=1),deposit_checkpoint=a["partitions"])
        rows,a=collector.collect(replay,"crossref",DAY,DAY,"world model",10,True)
        self.assertIn("until-created-date",replay.calls[0]["query"]["filter"])
        self.assertFalse(a["limited"])
        self.assertEqual(a["terminal"],"partitioned")

    def test_replay_expired_cursor(self):
        for code in [400,404,410]:
            rows,a,c=self.check(page(3,"a","b"),HTTPError("",code,"gone",{},None),
                                page(3,"a","b"),page(3,"c"))
            self.assertEqual(len(rows),3)
            self.assertEqual(c.calls[2]["query"]["cursor"],"*")
            self.assertEqual(a["terminal"],"short")
            self.assertTrue(a["relocated"])

    def test_abnormal_pages_preserve_gaps(self):
        for stream,reason in [
            ([page(4,"a","b"),page(4,"a","b")],"repeated_page"),
            ([page(3,"a","b"),page(4,"c")],"total_changed"),
            ([page(4,"a"),page(4,"b")],"short_page"),
            ([page(2)],"short_page"),
            ([page(4,"a","b",cursor="")],"missing_cursor"),
            ([page(3,"a","b"),TimeoutError()],"timeout"),
            ([page(4,"a","b"),collector.BudgetError()],"budget")]:
            rows,a,c=self.check(*stream)
            self.assertTrue(a["limited"])
            self.assertEqual(a["error"],reason)
            self.assertNotIn("terminal",a)
        self.assertEqual(self.check(page(0))[1]["terminal"],"empty")
        self.assertEqual(self.check(page(2,"a"),page(2,"b"))[1]["terminal"],"short")

    def test_limit_and_outage(self):
        for code in (429,500,502,503,504):
            rows,a,c=self.check(page(6,"a","b"),HTTPError("",code,"",{"Retry-After":"91"},None))
            self.assertEqual(a["status"],"partial")
            self.assertEqual(a["error"],"throttled" if code==429 else "upstream")
            self.assertEqual(len(rows),2)
        self.assertEqual(collector.retry_seconds("91"),91)

    def test_interval_checkpoint_survives_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(3):
                with catalog.connect(Path(tmp)/"checkpoint.sqlite3") as db:
                    a=dict(source="crossref",topic="vision",query="vision",start="2026-12-29",end="2026-12-30",
                        offset=0,walk="cursor",position=2,limited=True,status="ok",returned=2,calls=[{}])
                    if i==1:
                        self.assertEqual(len(tracker.pending(db)["crossref","vision"]),2)
                        a.update(start="2026-12-30",resume=True,error="budget",status="partial")
                    if i==2:
                        self.assertIn(["2026-12-30","2026-12-30",2],tracker.pending(db)["crossref","vision"])
                        a.update(terminal="short",limited=False,resume=True,position=3,returned=3)
                    tracker.remember(db,dict(health={"crossref":{}},batch=str(i),collected_at=STAMP,audits=[a]))
                    if i==2:
                        self.assertFalse(tracker.pending(db))
                        self.assertEqual(db.execute("SELECT last_ok FROM checkpoints").fetchone()[0],str(DAY))
                db.close()

    def test_round_robin_no_starvation(self):
        jobs=[("same"+str(i),"v",DAY,DAY,0,True) for i in range(12)]
        jobs.extend([("target/ACL/2026","CONF ACL",DAY-timedelta(days=90),DAY,0,True),
                     ("target/C/2025","ISSN 1234",DAY,DAY,0,True),("miss","v",DAY,DAY,0,True)])
        history=[dict(topic="miss",window=[str(DAY),str(DAY),0],retry=(NOW+timedelta(minutes=30)).isoformat())]
        order=list(health.fair_windows(jobs,history,DAY,NOW))
        self.assertEqual({lane for lane,_ in order[:3]},{"recent","journal","conference"})
        self.assertNotIn("miss",{job[0] for _,job in order})

    def test_preprint_boundary_and_version(self):
        old=dict(window=["2026-12-27","2026-12-29"],position=360)
        data=dict(doi="10.1101/1234",title="Computer vision for medical image segmentation",abstract="Medical image segmentation methods",
                  server="biorxiv",authors="A Example",date="2026-12-29",version="2")
        def reply(url):
            self.assertIn("/2026-12-27/2026-12-29/360/",url)
            return dict(messages=[dict(status="ok",count=1,total=361,cursor=360)],collection=[data])
        items,state=publication.preprint_window("biorxiv",old,NOW,load_rules(),pages=1,reader=reply)
        self.assertEqual(state["window"],["2026-12-29","2026-12-30"])
        self.assertEqual(state["receipts"][-1]["count"],361)
        self.assertEqual(items[0][0]["version"],"v2")
        _,closed=publication.preprint_window("biorxiv",old,NOW,load_rules(),pages=1,reader=reply,through_day=DAY-timedelta(days=1))
        self.assertFalse(closed["window"])
        _,changed=publication.preprint_window("biorxiv",dict(old,total=364),NOW,load_rules(),pages=1,reader=reply)
        self.assertIn("total_changed",changed["errors"])
        self.assertEqual(changed["position"],0)
        self.assertTrue(changed["next_retry"])

    def test_bmvc_metadata_joins_publication_number_title_and_affiliations(self):
        from paperfathom.quality import identify
        rules=load_rules()
        spec=rules["sources"]["directories"]["bmvc25"]
        t="World Models for Multimodal Video Generation"
        line=('<tr id="paper"><td><span><strong>38</strong></span></td>'
              '<td><strong><a href="/proceedings/38/">'+t+'</a></strong><br />'
              'A Example (Research Group (Vision)); B Example (Institute, City)<br />'
              '<a href="draft.pdf">PDF</a></td></tr>')
        markup='<title>British Machine Vision Conference 2025: Proceedings</title><table>'+line+'</table>'
        picked,size,_=proceedings.directory_snapshot("bmvc25",spec,rules,markup)
        self.assertEqual((size,len(picked)),(1,1))
        paper=picked[0]
        identify(paper,rules["watchlist"])
        self.assertEqual(paper["authors"],["A Example","B Example"])
        self.assertEqual(paper["url"],"https://bmvc2025.bmva.org/proceedings/38/")
        self.assertEqual((paper["venue_code"],paper["track"],paper["published_at"]),("BMVC","main","2025"))
        self.assertIsNone(paper["doi"])
        self.assertIsNone(paper["abstract"])
        for broken in (markup.replace("2025","2026"),markup.replace("/38/","/48/"),
                       markup.replace("</table>",""),markup.replace("</table>",line+"</table>"),
                       markup.replace("</table>","<tr></tr></table>"),markup.replace("City)","City")):
            with self.assertRaises(ValueError):
                proceedings.directory_snapshot("bmvc25",spec,rules,broken)
        with patch.object(bulletin,"robot_rules",return_value=(None,"robots_unavailable")), \
             patch.object(bulletin,"read_public") as fetch:
            with self.assertRaises(ValueError):
                proceedings.official_index(spec)
            fetch.assert_not_called()
        article=('<title>'+t+'</title><h2 id="abstract">Abstract</h2>'
                 +("Test text for abstract verification. "*7)+'<br><h2>Citation</h2>private notes')
        self.assertNotIn("Citation",proceedings.bmvc_abstract(article))
        self.assertEqual(proceedings.bmvc_abstract(article.replace("<br>","<script>")),"")
        self.assertEqual(proceedings.bmvc_abstract(article.split("<br>")[0]),"")
        with patch.object(bulletin,"robot_rules",return_value=(unittest.mock.Mock(can_fetch=lambda *_:True,
                crawl_delay=lambda *_:0),"")),patch.object(bulletin,"read_public",return_value=article):
            proceedings.read_page(paper)
        self.assertIsNone(paper["abstract"])
        self.assertEqual(paper["directory_proof"]["via"],["bmvc25"])
        self.assertEqual(paper["directory_proof"]["fingerprint"],ai.sha(proceedings.bmvc_abstract(article)))

    def test_main_program_evidence_binds_the_edition_position_byline_and_doi(self):
        from paperfathom import quality
        watch = load_rules()["watchlist"]
        for code,(year,title,number,size,_) in quality.PROGRAMS.items():
            r=dict(kind="paper", title="Vision in low light", authors=["Example One","Example Two"],
                   venue=f"{year} IEEE/CVF {title} ({code})",publisher="IEEE",
                   record_type="proceedings-article",doi=f"10.1109/{code.lower()}{number}.{year}.00052",
                   status="published",published_at=year)
            quality.identify(r,watch)
            # A deposited CVPR main volume carries an independent main-track signal.
            original="main" if code=="CVPR" else "unknown"
            self.assertEqual(r["track"],original)
            self.assertNotIn("AcceptedPapers",r["proceedings"])
            for bad in (0,False,size+1,"2"):
                self.assertFalse(quality.program_binding(r,code,bad))
            r["program_check"]=quality.program_binding(r,code,42)
            quality.identify(r,watch)
            self.assertEqual(r["track"],"main")
            self.assertEqual(r["proceedings"],f"https://{code.lower()}.thecvf.com/Conferences/{year}/AcceptedPapers")
            for change in [dict(title="Correction"),dict(authors=r["authors"][::-1]),
                           dict(doi=r["doi"][:-1]+"7"),dict(venue=r["venue"]+" Workshops"),
                           dict(publisher="Other"),dict(record_type="book"),
                           dict(program_check=r["program_check"].replace("42-","41-"))]:
                self.assertFalse(quality.accepted_program(dict(r,**change),code))
            stale=dict(r,title="New research")
            quality.identify(stale,watch)
            self.assertEqual(stale["track"],original)
            self.assertNotIn("AcceptedPapers",stale["proceedings"])

    def test_iclr_program_requires_byline_before_ingestion(self):
        from paperfathom.quality import identify
        rules=load_rules()
        spec=rules["sources"]["directories"]["iclr26"]
        titles=["World Models for Multimodal Video Generation","Remote Sensing Foundation Models for Satellite Images"]
        lines=[f'<li><a href="/virtual/2026/poster/{i}">{t}</a></li>'for i,t in enumerate(titles,1)]
        def page(lines):
            return '<html><title>ICLR 2026 Papers</title><ul>'+''.join(lines)+'</ul></html>'
        pool,total,rev=proceedings.directory_snapshot("iclr26",spec,rules,page(lines))
        self.assertEqual((total,len(pool)),(2,2))
        for bad in [page(lines+lines[:1]),page(lines).replace("2026 Papers","2025 Papers"),
                    page(lines).replace("poster/2","poster/two"),page(lines).removesuffix("</html>")]:
            with self.assertRaises(ValueError):
                proceedings.directory_snapshot("iclr26",spec,rules,bad)
        with self.assertRaises(ValueError):
            proceedings.directory_snapshot("iclr26",dict(spec,url="https://example.org/"),rules,page(lines))
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        def step(old,checks):
            return proceedings.ingest_directory(db,"iclr26",spec,rules,STAMP,old,pool,total,rev,metadata_checks=checks)
        initial=step({},0)
        self.assertFalse(initial['directory_complete'])
        self.assertEqual(initial["failed_entries"],0)
        self.assertEqual(initial["remaining_entries"],2)
        self.assertEqual(initial["added"],0)
        seen=[]
        def fetch(item):
            seen.append(item['url'])
            body=(f'<h1 class="event-title">{item["title"]}</h1><div class="event-organizers">'
                  'Example Alpha ⋅ <span>Beta Example</span> ⋅ Gamma Example</div>'
                  '<div class="abstract-text-inner">'+'Text used only to check a fingerprint. '*8+'</div>')
            proceedings.iclr_metadata(item,body)
            self.assertIsNone(item["abstract"])
            self.assertEqual(len(item["authors"]),3)
            self.assertEqual(item["directory_proof"]["abstract_source"],"iclr26")
        with patch.object(proceedings,"read_page",side_effect=fetch):
            partial=step(initial,1)
            self.assertFalse(partial["directory_complete"])
            self.assertEqual(partial["next_position"],1)
            complete=step(partial,1)
            self.assertTrue(complete["directory_complete"])
            self.assertEqual(complete["matched_entries"],2)
            self.assertEqual(step(complete,1)["added"],0)
        self.assertEqual(len(set(seen)),2)
        self.assertEqual(len(seen),2)
        self.assertEqual(db.execute("select count(*) from entries").fetchone()[0],2)
        for item in pool:
            identify(item,rules["watchlist"])
            self.assertEqual(item["venue_code"],"ICLR")
            self.assertEqual(item["track"],"main")
            self.assertEqual(item["proceedings"],spec["url"])

    def test_iclr_program_keeps_access_and_title_failures_pending(self):
        rules=load_rules()
        spec=rules["sources"]["directories"]["iclr25"]
        body=('<html><title>ICLR 2025 Papers</title><li><a href="/virtual/2025/poster/123">'
              'World Models for Multimodal Video Generation</a></li></html>')
        pool,total,rev=proceedings.directory_snapshot("iclr25",spec,rules,body)
        row=pool[0]
        html='<h1 class="event-title">'+row["title"]+'</h1><div class="event-organizers">Author Name</div>'
        for bad in [html.replace(row["title"],"Different entry"),html+"<meta name='robots' content='noai'>",
                    html.replace("Author Name",""),html.replace("Author Name","https://example.org/")]:
            with self.assertRaises(ValueError):
                proceedings.iclr_metadata(dict(row),bad)
        with patch.object(bulletin,"robot_rules",return_value=(None,"robots_http_403")), \
             patch.object(bulletin,"read_public") as read,closing(catalog.connect(":memory:")) as db:
            status=proceedings.ingest_directory(db,"iclr25",spec,rules,STAMP,{},pool,total,rev,metadata_checks=1)
            self.assertFalse(status["directory_complete"])
            self.assertEqual(status["failed_entries"],1)
            self.assertEqual(status["remaining_entries"],1)
            self.assertEqual(status["added"],0)
            self.assertTrue(status["next_retry"])
            read.assert_not_called()

    def test_web_conference_2025_container(self):
        from paperfathom.quality import identify
        article=dict(venue="Proceedings of the ACM on Web Conference 2025",record_type="proceedings-article")
        identify(article,load_rules()["watchlist"])
        self.assertEqual(article["venue_code"],"WWW")
        self.assertEqual(article["venue_year"],"2025")

    def test_neurips_track_and_unparsed_paper_guards(self):
        from paperfathom.quality import identify
        rules=load_rules()
        spec=rules["sources"]["directories"]["neurips25"]
        markup=('<p>1 papers</p><a title="paper title" href="/paper_files/paper/2025/hash/ab001-'
                'Abstract-Position_Paper_Track.html">World Models for Multimodal Video Generation</a>'
                '<span class="paper-authors">A Example</span>')
        picked,size,_=proceedings.directory_snapshot("neurips25",spec,rules,markup)
        self.assertEqual((size,len(picked)),(1,1))
        identify(picked[0],rules["watchlist"])
        self.assertEqual(picked[0]["track"],"position")
        for truncated in (markup.replace("1 papers","1,001 papers"),
                          markup+markup.replace("ab001","ab002").replace("Position_Paper","Unknown")):
            with self.assertRaisesRegex(ValueError,"count mismatch"):
                proceedings.directory_snapshot("neurips25",spec,rules,truncated)

    def test_ijcai_sections_separate_main_demos_and_journal_reprints(self):
        from paperfathom.quality import identify
        rules=load_rules()
        spec=rules["sources"]["directories"]["ijcai26"]
        def section(heading,order):
            return (f'<h2 class="volume-section">{heading}</h2><div class="paper-row__text">'
                    f'<a class="title" href="/proceedings/2026/{order}">Medical Image Segmentation '
                    f'with Vision Foundation Models {order}</a>'
                    '<a href="https://ijcai.org/authors/test">Test Author</a></div>')
        markup=('<p data-all="3 papers"></p>'+section("Demo Track",7)
                +section("Main Track",61)+section("Journal Track",3))
        picked,size,_=proceedings.directory_snapshot("ijcai26",spec,rules,markup)
        self.assertEqual((size,len(picked)),(3,2))
        for row in picked:
            identify(row,rules["watchlist"])
        self.assertEqual([row["track"] for row in picked],["demo","main"])
        with self.assertRaisesRegex(ValueError,"track boundaries"):
            proceedings.directory_snapshot("ijcai26",spec,rules,markup.replace("volume-section","missing"))
        with self.assertRaisesRegex(ValueError,"directory year"):
            proceedings.directory_snapshot("ijcai26",spec,rules,markup.replace("2026/61","2025/61"))

    def test_rehydrated_paper_backoff_applies_to_primary_and_manual_scans(self):
        from paperfathom.pipeline import defer_papers
        with closing(catalog.connect(":memory:")) as db:
            rules=load_rules()["sources"]
            rules["sources"].update(rules["extensions"])
            retry=(NOW+timedelta(minutes=5)).isoformat()
            prior={k:dict(errors={"throttled":1},next_retry=retry)
                   for k in ("arxiv","pubmed","crossref","hf","epmc")}
            prior["hf"].update(errors={"parse":1},retry_after=300)
            prior["epmc"]["errors"]={"budget":1}
            db.execute("INSERT INTO runs VALUES (?,?,?)",("restored",STAMP,json.dumps(prior)))
            db.execute("INSERT INTO runs VALUES (?,?,?)",("resumed",STAMP,json.dumps({"arxiv":{"errors":{}}})))
            early=copy.deepcopy(rules)
            defer_papers(early,db,NOW)
            self.assertEqual(set(rules["sources"])-set(early["sources"]),{"pubmed","crossref","hf"})
            after=copy.deepcopy(rules)
            defer_papers(after,db,NOW+timedelta(minutes=5))
            self.assertEqual(set(rules["sources"]),set(after["sources"]))

    def test_index_backoff_survives_restore_without_disabling_primary_retrieval(self):
        from paperfathom.pipeline import defer_papers
        row=dict(doi="10.9999/index",title="Medical vision models")
        problem=HTTPError("https://example.org",429,"busy",{"Retry-After":"14445"},None)
        with patch.object(collector,"urlopen",side_effect=problem) as call:
            state=collector.abstract_index([row])
            self.assertEqual((state["http"],state["state"],state["inspected"]),(429,"throttled",0))
            self.assertGreaterEqual((datetime.fromisoformat(state["next_retry"])-
                                     datetime.fromisoformat(state["checked_at"])).total_seconds(),14445)
            with closing(catalog.connect(":memory:")) as db:
                status={"crossref":dict(index_check=state)}
                db.execute("INSERT INTO runs VALUES(?,?,?)",("reloaded",STAMP,json.dumps(status)))
                policy=copy.deepcopy(load_rules()["sources"])
                defer_papers(policy,db,NOW)
                self.assertIn("crossref",policy["sources"])
                self.assertEqual(collector.abstract_index([row],policy["index_check"]),state)
            call.assert_called_once()
        data=dict(doi="https://doi.org/"+row["doi"],title="Other title",
                  abstract_inverted_index={str(i):[i] for i in range(60)})
        with patch.object(collector,"urlopen") as call:
            read=call.return_value.__enter__.return_value.read
            read.return_value=json.dumps(dict(results=[data])).encode()
            self.assertEqual(collector.abstract_index([row])["verified"],0)
            self.assertNotIn("index_hash",row)
            data["title"]=row["title"]
            read.return_value=json.dumps(dict(results=[data])).encode()
            self.assertEqual(collector.abstract_index([row])["verified"],1)
            self.assertEqual(set(row),{"doi","title","index_hash"})
            self.assertIsNone(collector.abstract_index([row]))
            self.assertEqual(call.call_count,2)

    def test_multi_paragraph_abstract_stops_at_the_signed_section(self):
        title="Spatial vision and world models"
        first="This paper evaluates several vision models across multiple datasets."
        second="Independent evaluation includes a comparison of landmark alignment and temporal consistency."
        article=f"<title>{title}</title><section><h2>Abstract</h2><p>{first}</p><p>{second}</p></section>"
        article+="<section><h2>References</h2><p>Unrelated</p></section>"
        self.assertEqual(proceedings.abstract_text(article),first+" "+second)
        self.assertEqual(proceedings.abstract_text(article.replace(second,"<script>unsafe</script>")),"")
        self.assertEqual(proceedings.abstract_text('<div class="abstract"><p>One</p> <p>Two</p></div>'),"One Two")
        item=dict(title=title,url="https://ijcai.org/proceedings/2026/169",source="ijcai26")
        robots=unittest.mock.Mock(can_fetch=lambda *_:True,crawl_delay=lambda *_:0)
        with patch.object(bulletin,"robot_rules",return_value=(robots,"")),patch.object(proceedings,"download",return_value=article):
            proceedings.read_page(item)
        self.assertNotIn("abstract",item)
        self.assertEqual(item["directory_proof"]["fingerprint"],ai.sha(first+" "+second))

    def test_directory_host_backoff_and_fairness(self):
        dirs={k:dict(url="https://"+host+".example/"+k+"/") for k,host in
              (("one","a"),("two","a"),("active","b"),("stale","c"),("first","d"))}
        problem=HTTPError(dirs["one"]["url"],429,"Slow down",{"Retry-After":"97000"},None)
        history={"one":dict(checked_at=STAMP,**proceedings.directory_failure(problem,{},NOW)),
                 "active":dict(checked_at=STAMP,directory_complete=False),
                 "stale":dict(checked_at=(NOW-timedelta(days=8)).isoformat(),directory_complete=True)}
        self.assertEqual(proceedings.directory_queue(dirs,history,NOW+timedelta(days=1)),["first","stale","active"])
        self.assertEqual(set(proceedings.directory_queue(dirs,history,NOW+timedelta(seconds=97000))),set(dirs))
        unavailable=proceedings.directory_failure(HTTPError("url",403,"Denied",{},None),{},NOW)
        self.assertGreaterEqual(datetime.fromisoformat(unavailable["next_retry"]),NOW+timedelta(days=1))
        self.assertFalse(proceedings.directory_failure(TimeoutError(),{},NOW)["host_limited"])

    def test_reject_unrelated_or_incomplete_volumes(self):
        source=dict(parser="pmlr",url="https://proceedings.mlr.press/v7/",year="2026",venue="MIDL")
        body=('<div class="paper"><p class="title">Paper</p><span class="authors">A Author</span>'
              '<a href="https://proceedings.mlr.press/v7/paper.html">Article</a></div>')
        self.assertEqual(proceedings.directory_snapshot("midl",source,load_rules(),body)[1],1)
        for invalid in (body.replace("/v7/","/v8/"),body.replace("A Author",""),body+'<p class="title">Lost</p>'):
            with self.assertRaises(ValueError):
                proceedings.directory_snapshot("midl",source,load_rules(),invalid)

    def test_revision_aware_directory(self):
        rules=load_rules()
        name="acl26"
        spec=rules["sources"]["directories"][name]
        items=[dict(kind="paper",source=name,authors=["A Example"],url=f"https://aclanthology.org/2026.acl-long.{i}/",
                    venue="ACL 2026 Main Conference",title=f"World models for visual learning {i}",
                    published_at="2026",type="proceedings-article",abstract=None) for i in (1,2,3)]
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        def step(pool,prior,revision):
            return proceedings.ingest_directory(db,name,spec,rules,STAMP,prior,pool,15,revision,limit=1)
        one=step(items[:2],{},"v1")
        self.assertFalse(one["directory_complete"])
        two=step(items[:2],one,"v1")
        self.assertTrue(two["directory_complete"])
        self.assertEqual(two["processed_entries"],2)
        self.assertEqual(step(items[:2],two,"v1")["added"],0)
        third=step(items[::-1],two,"v2")
        self.assertTrue(third["directory_complete"])
        self.assertEqual(third["matched_entries"],3)
        self.assertEqual(third["excluded_entries"],12)
        self.assertEqual(third["added"],1)



class Wire(unittest.TestCase):
    def test_paused_metadata_source_remains_archived_without_new_acquisition(self):
        rules=load_rules()
        feeds=rules["sources"]
        feeds["sources"].update(feeds["daily_feeds"])
        feeds["sources"].update(feeds["extensions"])
        spec=feeds["sources"]["bbc"]
        self.assertFalse(spec["enabled"])
        self.assertEqual(spec["hold"],"metadata_permission")
        r=dict(self.row,sources=["bbc"],url="https://example.org/item")
        r.pop("abstract",None)
        prior=copy.deepcopy(r)
        with patch.object(collector.Client,"get")as fetch,patch.object(bulletin,"read_public")as read:
            bulletin.backread([r],feeds)
            bulletin.acquire([r],feeds["sources"],history=True,read=read)
        fetch.assert_not_called()
        read.assert_not_called()
        self.assertEqual(r,prior)
        self.assertEqual(bulletin.editorial_rows([r,self.row],feeds["sources"]),[self.row])
        status=dict(gaps=0,health={"bbc":dict(last_success=STAMP,enabled=True,failures=1)})
        recovery.coverage(status,[r],rules,3)
        item=status["health"]["bbc"]
        self.assertFalse(item["enabled"])
        self.assertEqual((item["last_success"],item["hold"]),(STAMP,"metadata_permission"))
        self.assertEqual(status["coverage"]["failed_news"],0)
        item.update(statuses={"ok":1},checked_at=STAMP)
        observed=health.freshness(status["health"],[],{},feeds["sources"],STAMP)
        self.assertEqual(observed["bbc"]["state"],"paused")
        collector.prepare_feeds(feeds,None,NOW)
        self.assertNotIn("bbc",feeds["sources"])

    def setUp(self):
        rules=load_rules()
        self.policy=dict(rules["scoring"]["event_attention"],sources={},window_hours=24)
        self.fed="https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a.htm"
        self.source={"fedwire":{"url":self.fed,"market":True,"source_type":"official"}}
        self.row=report("news-"+"a"*24,"Federal Reserve issues FOMC statement",url=self.fed,
                        sources=["fedwire"],published_at=STAMP)
        self.text="The Committee provided details of the timing of the next public policy meeting and the text of its collective decision."

    def test_scheduled_recheck_is_bounded_fair_and_respects_delays(self):
        earlier=(NOW-timedelta(days=2)).isoformat()
        recent=(NOW-timedelta(hours=1)).isoformat()
        row=dict(self.row,published_at=earlier,first_seen_at=earlier,news_level="E0",
                 check=dict(review=bulletin.VERSION,at=earlier,result="material"))
        other=dict(row,id="news-"+"f"*24,sources=["science"])
        accepted=[row,dict(row,id="news-"+"b"*24),other]
        sources={"fedwire":{},"science":{}}
        for change in (dict(news_level="E1"),dict(published_at=recent),dict(first_seen_at=recent),
                       dict(summary_from="other"),dict(sources=["blocked"]),dict(event_notice=True),
                       dict(_restored={"news_level":"E2"}),dict(check=dict(retry=(NOW+timedelta(days=1)).isoformat())),
                       dict(check=dict(at=recent,review=bulletin.REPAIR,rejections=2))):
            self.assertEqual(bulletin.overdue_briefs([dict(row,**change)],sources,STAMP),[])
        self.assertEqual(bulletin.overdue_briefs(accepted,sources,STAMP,limit=2),[row,other])
        self.assertEqual(bulletin.overdue_briefs(accepted,sources,STAMP,limit=0),[])
        with self.assertRaisesRegex(ValueError,"only repair"):
            bulletin.run("evidence",False,catchup=True)

    def test_schedule_keeps_archive_requests_away_from_credentials(self):
        text=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        evidence,review=text.split("      - name: Recheck overdue evidence",1)[1].split("      - name: Edit the digest",1)
        self.assertIn("github.event.schedule == '41 * * * *'",evidence)
        self.assertIn("evidence catchup",evidence)
        self.assertNotIn("OPENAI_API_KEY",evidence)
        self.assertIn("steps.recheck.outcome == 'success'",review)
        self.assertIn("edit catchup",review)
        self.assertIn("PF_REFRESH_START < 1800",review)

    def test_live_and_repair_evidence_are_disjoint(self):
        rows=[dict(id="a",_excerpt="live"),dict(id="b",_excerpt="archive",_scheduled_brief=True)]
        delta=bulletin.editor_inputs(copy.deepcopy(rows),False)
        repair=bulletin.editor_inputs(copy.deepcopy(rows),True)
        self.assertEqual([x["id"] for x in delta],["a","b"])
        self.assertEqual([x["_excerpt"] for x in delta if x.get("_excerpt")],["live"])
        self.assertEqual([x["_excerpt"] for x in repair],["archive"])
        self.assertFalse(bulletin.editor_inputs([rows[0]],True))

    def test_only_preprint_pages_get_the_extended_timeout(self):
        with patch("urllib.request.urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value=b"{}"
            publication.fetch("https://api.biorxiv.org/details/biorxiv/a/b/90/json")
            self.assertEqual(fetch.call_args.kwargs["timeout"],55)
            publication.fetch("https://example.org/metadata")
            self.assertEqual(fetch.call_args.kwargs["timeout"],22)

    def test_access_exceptions_and_official_release(self):
        for outcome,expected in [(404,"material"),(403,"robots_http_403"),(503,"robots_http_503"),
                                 (None,"robots_unavailable"),(200,"robots")]:
            def read(url,size):
                if url.endswith("/robots.txt"):
                    if outcome==200:
                        return "User-agent: *\nDisallow: /"
                    if outcome is None:
                        raise TimeoutError()
                    raise HTTPError("",outcome,"",{},None)
                self.assertEqual(outcome,404)
                return "<p>"+self.text+"</p>"
            r=dict(self.row)
            with patch.object(bulletin.time,"sleep"):
                bulletin.acquire([r],self.source,read=read)
            self.assertEqual(r["check"]["result"],expected)
            self.assertEqual(bool(r.get("_excerpt")),outcome==404)
            bulletin.metadata(r)

    def test_editorial_backoff_prevents_article_reads_and_preserves_evidence(self):
        old=dict(result="material",review=bulletin.REPAIR,digest=ai.sha(self.text),rejections=1,via="feed")
        unavailable=dict(self.row,check=copy.deepcopy(old))
        cached=dict(self.row,id="news-"+"b"*24,abstract=self.text)
        read=unittest.mock.Mock(side_effect=AssertionError("unexpected publisher request"))
        bulletin.acquire([unavailable,cached],self.source,read=read,allowed={})
        read.assert_not_called()
        self.assertNotIn("_excerpt",unavailable)
        self.assertEqual(unavailable["check"],old)
        self.assertEqual(cached["_excerpt"],self.text)

    def test_editorial_mix_and_material_filter(self):
        self.assertFalse(bulletin.clean("Abstract 3D digital art featuring a deeply intricate network of glowing blue strands","Launch"))
        self.assertEqual(bulletin.clean("/* layout */ .title {color: gray} "+self.text,"Launch"),self.text)
        rows=[dict(self.row,id=f"news-{i:024x}",title="Committee update",abstract=self.text,
                   sources=["fedwire" if i<4 else "research" if i<12 else "institute"]) for i in range(14)]
        bulletin.acquire(rows,self.source,history=True)
        rows[0]["check"]["rejections"]=1
        rows[7]["check"]["rejections"]=2
        rows[9]["event_notice"]="correction"
        jobs=next(bulletin.repair_briefs(rows))[1]
        self.assertTrue(jobs[0]["market"])
        self.assertTrue(all(len({bulletin.market_item(x) for x in j["batch"]})==1 for j in jobs))
        self.assertEqual(len({x["sources"][0] for x in jobs[1]["batch"]}),2)
        self.assertEqual({x["id"] for j in jobs for x in j["batch"]},
                         {x["id"] for i,x in enumerate(rows) if i not in (7,9)})
        self.assertNotIn(rows[0],jobs[0]["batch"])
        with self.assertRaisesRegex(ValueError,"schema"):
            bulletin.accept(jobs[0],{"items":[]})

    def test_history_restores_only_the_exact_published_release(self):
        svc="https://api.github.com/repos/group/package/releases"
        link="https://github.com/group/package/releases/tag/v1"
        feeds={"sources":{"code":dict(release=True,url=svc,delay=1)}}
        def recover(title,when):
            row=dict(self.row,title="Release",url=link,sources=["code"],published_at=STAMP)
            result=[dict(html_url=link,name=title,published_at=when,body=self.text)]
            with patch.object(collector.Client,"get",return_value=json.dumps(result).encode()) as get:
                bulletin.backread([row],feeds)
                get.assert_called_once_with("code")
            return row.get("abstract")
        self.assertEqual(recover("Release",STAMP),self.text)
        self.assertIsNone(recover("Release","2026-12-01T00:00:00Z"))
        self.assertIsNone(recover("Other title",STAMP))
        spec={"url":"https://www.nasa.gov/earth/feed/"}
        self.assertTrue(bulletin.permitted("science.nasa.gov",spec,"https://science.nasa.gov/earth/weather/"))
        self.assertFalse(bulletin.permitted("science.nasa.gov",spec,"https://science.nasa.gov/other/"))
        self.assertFalse(bulletin.permitted("science.nasa.gov",spec,"https://science.nasa.gov/earth/../other/"))

    def test_publisher_pause_survives_restore_without_inventing_article_requests(self):
        until=NOW+timedelta(days=2)
        for policy,status in [(False,429),(False,503),(True,429),(True,503)]:
            a=dict(self.row)
            b=dict(self.row,id="news-"+"b"*24,url=self.fed+"-followup")
            hits=[]
            def read(url,size):
                hits.append(url)
                if not policy and url.endswith("/robots.txt"):
                    return "User-agent: *\nAllow: /"
                raise HTTPError(url,status,"",{"Retry-After":"172800"},None)
            with patch.object(bulletin.time,"sleep"),patch.object(ai,"now",return_value=STAMP):
                bulletin.acquire([a,b],self.source,read=read)
            self.assertEqual(len(hits),1 if policy else 2)
            self.assertEqual(a["check"]["result"],("robots_" if policy else "")+"http_"+str(status))
            self.assertGreaterEqual(news.instant(a["check"]["retry"]),until)
            self.assertGreaterEqual(news.instant(a["check"]["origin_retry"]),until)
            self.assertNotIn("check",b)
            bulletin.metadata(a)
            cloned=json.loads(json.dumps(a))
            denied=unittest.mock.Mock(side_effect=AssertionError("no metadata requests during backoff"))
            with patch.object(ai,"now",return_value=(NOW+timedelta(hours=25)).isoformat()):
                bulletin.acquire([cloned,b],self.source,read=denied)
                # A feed excerpt can be processed without requesting the website.
                cloned["abstract"]=self.text
                bulletin.acquire([cloned,b],self.source,read=denied)
            denied.assert_not_called()
            self.assertIn("_excerpt",cloned)
            self.assertEqual(cloned["check"]["origin_retry"],a["check"]["origin_retry"])
            self.assertEqual(cloned["check"]["result"],"material")
            bulletin.metadata(cloned)
            with tempfile.TemporaryDirectory() as tmp,closing(catalog.connect(Path(tmp)/"snapshot.sqlite3")) as db:
                db.execute("insert into entries values(?,?,?,?,?)",(cloned["id"],"news",STAMP,STAMP,json.dumps(cloned)))
                for delta,wanted in [(25,{"peer"}),(49,{"peer","fedwire"})]:
                    feeds=dict(sources={"fedwire":dict(self.source["fedwire"],kind="news"),
                                        "peer":dict(kind="news",url="https://example.org/feed")},feed_days=7)
                    collector.prepare_feeds(feeds,db,NOW+timedelta(hours=delta))
                    self.assertEqual(set(feeds["sources"]),wanted)

    def test_article_failures_back_off_per_report_and_recover_without_resetting_rejections(self):
        stamp=NOW
        r=dict(self.row,check=dict(result="material",digest="b"*64,via="metadata",rejections=1,
                                   at=(NOW-timedelta(days=3)).isoformat(),review=bulletin.REPAIR,decline="claim"))
        hits=[]
        def unavailable(url,size):
            if url.endswith("robots.txt"):
                return "User-agent: *\nAllow: /"
            hits.append(url)
            raise TimeoutError("not public")
        for i,hours in enumerate((1,4,12,24,24),1):
            with patch.object(ai,"now",return_value=stamp.isoformat()),patch.object(bulletin.time,"sleep"):
                bulletin.acquire([r],self.source,history=True,read=unavailable)
                bulletin.acquire([r],self.source,history=True,read=unavailable)
            proof=r["check"]
            self.assertEqual((len(hits),proof["retry_step"],proof["access"]),(i,min(4,i),"timeout"))
            self.assertEqual(proof["rejections"],1)
            self.assertNotIn("not public",json.dumps(proof))
            stamp+=timedelta(hours=hours)
            self.assertEqual(news.instant(proof["retry"]),stamp)
            bulletin.metadata(r)
        for bad in ({"access":"raw message"},{"access":"connection","retry_step":True},{"retry_step":5}):
            with self.assertRaises(ValueError):
                bulletin.metadata(dict(r,check=dict(r["check"],**bad)))
        with patch.object(ai,"now",return_value=stamp.isoformat()),patch.object(bulletin.time,"sleep"):
            bulletin.acquire([r],self.source,history=True,read=lambda url,size:
                "User-agent: *\nAllow: /" if url.endswith("robots.txt") else f'<meta name="description" content="{self.text}">')
        self.assertEqual(r["check"]["result"],"material")
        self.assertNotIn("access",r["check"])
        self.assertNotIn("retry_step",r["check"])
        self.assertEqual(r["check"]["previous"]["count"],1)
        bulletin.metadata(r)

    def test_archive_timeout_and_origin_failures_are_bounded(self):
        old=dict(self.row,check=dict(result="unavailable",at=STAMP))
        with patch.object(bulletin,"read_public") as read,patch.object(bulletin.time,"monotonic",return_value=0):
            bulletin.article_metadata(read,old,True,50)
            read.assert_called_with(self.fed,262144,timeout=15)
            for row,history,deadline in [(self.row,True,60),(old,False,60),(old,True,10)]:
                bulletin.article_metadata(read,row,history,deadline)
                read.assert_called_with(self.fed,262144)
        for status,expected in ((403,1),(500,3)):
            rows=[dict(self.row,id="news-"+x*24,url=self.fed+x)for x in "abcde"]
            calls=[]
            def failing(url,size):
                if url.endswith("robots.txt"):
                    return "User-agent: *\nAllow: /"
                calls.append(url)
                raise HTTPError(url,status,"",{},None)
            with patch.object(bulletin.time,"sleep"),patch.object(ai,"now",return_value=STAMP):
                bulletin.acquire(rows,self.source,read=failing)
                bulletin.acquire(rows,self.source,read=failing)
            self.assertEqual(len(calls),expected)
            self.assertEqual(sum("check" in x for x in rows),expected)
            self.assertTrue(bulletin.publisher_pauses(rows,NOW))
            self.assertFalse(bulletin.publisher_pauses(rows,NOW,feeds=True))
            if status==403:
                self.assertNotIn("retry_step",rows[0]["check"])
                self.assertGreaterEqual(news.instant(rows[0]["check"]["retry"]),NOW+timedelta(days=1))
            else:
                self.assertEqual(rows[0]["check"]["access"],"upstream")
            for row in rows:bulletin.metadata(row)

    def test_structured_description_requires_original_canonical_title_and_time(self):
        r=report("news-"+"a"*24,"Updated science report",published_at=STAMP)
        spec={"science":{"url":"https://example.org/feed"}}
        def attempt(change=None,*,robots="",canonical=None,duplicate=False):
            item={"@type":"NewsArticle","datePublished":STAMP,"headline":r["title"],"description":self.text,
                  "mainEntityOfPage":{"@id":r["url"]},"articleBody":"Do not use unrelated or unlicensed article text. "*10}
            item.update(change or {})
            page='<link rel="canonical" href="'+(canonical or r["url"])+'">'+robots
            page+='<script type="application/ld+json">'+json.dumps({"@graph":[item]*(2 if duplicate else 1)})+'</script>'
            row=dict(r)
            with patch.object(bulletin.time,"sleep"):
                bulletin.acquire([row],spec,read=lambda url,size:"User-agent: *\nAllow: /" if url.endswith("robots.txt") else page)
            bulletin.metadata(row)
            return row.get("_excerpt")
        self.assertEqual(attempt(),self.text)
        for change in [{"@type":"Comment"},{"isAccessibleForFree":False},{"datePublished":NOW.date().isoformat()},
                       {"datePublished":(NOW-timedelta(days=1)).isoformat()},{"headline":"Another title"},
                       {"url":"https://example.org/other"},{"mainEntityOfPage":None},{"description":""}]:
            self.assertIsNone(attempt(change),change)
        self.assertIsNone(attempt(canonical="https://example.org/other"))
        self.assertIsNone(attempt(duplicate=True))
        self.assertIsNone(attempt(robots='<meta name="robots" content="nosnippet">'))

    def test_unavailable_publishers_report_only_bounded_failure_classes(self):
        import io
        from contextlib import redirect_stdout
        from urllib.error import URLError
        for reason,exc in [("timeout",URLError(TimeoutError("private"))),("byte_limit",ValueError("response too large")),
                           ("invalid",ValueError("private")),("connection",OSError("private")),
                           ("charset",UnicodeError("private")),("protocol",ai.HTTPException("private"))]:
            for stage in ("article","policy"):
                def read(url,size):
                    if url.endswith("robots.txt") and stage=="article":
                        return "User-agent: *\nAllow: /"
                    raise exc
                row=dict(self.row)
                log=io.StringIO()
                with redirect_stdout(log),patch.object(bulletin.time,"sleep"):
                    bulletin.acquire([row],self.source,read=read)
                self.assertEqual(log.getvalue().splitlines()[0],f"Evidence access fedwire {stage} {reason} 1")
                self.assertNotIn("private",log.getvalue())
                self.assertEqual(row["check"]["result"],"unavailable" if stage=="article" else "robots_unavailable")
                self.assertNotIn("_excerpt",row)
                self.assertNotIn("private",json.dumps(row))
                bulletin.metadata(row)

    def test_repeated_publisher_directives_cannot_mask_a_restriction(self):
        from email.message import Message
        with patch.object(bulletin,"build_opener") as opener:
            response=opener.return_value.open.return_value.__enter__.return_value
            response.headers=Message()
            response.headers["Content-Type"]="text/html"
            response.headers["X-Robots-Tag"]="all"
            response.headers["X-Robots-Tag"]="nosnippet"
            self.assertEqual(bulletin.read_public(self.fed,262144),"")
            response.read.assert_not_called()
            _,reason=bulletin.robot_rules("example.org",bulletin.read_public)
            self.assertEqual(reason,"robots_unavailable")
            response.read.assert_not_called()

    def test_publisher_robots_response_is_complete_and_decodable(self):
        import gzip
        from email.message import Message
        body=b"User-agent: *\nDisallow: /sensitive"
        for payload,mime,block,allowed in [(gzip.compress(body),"text/plain",False,True),
                                           (gzip.compress(body)[:-6],"text/plain",False,False),
                                           (body,"application/json",False,False),
                                           (b"x"*131073,"text/plain",False,False),
                                           (b"\xff\xfa","text/plain",False,False),
                                           (body,"text/plain",True,False)]:
            with patch.object(bulletin,"build_opener") as opener:
                response=opener.return_value.open.return_value.__enter__.return_value
                response.headers=Message()
                response.headers["Content-Type"]=mime
                if block:
                    response.headers["X-Robots-Tag"]="noai"
                response.read.side_effect=lambda size:payload[:size]
                rules,reason=bulletin.robot_rules("example.org",bulletin.read_public)
                self.assertEqual(reason,"" if allowed else "robots_unavailable")
                self.assertFalse(rules.can_fetch("PaperFathom","https://example.org/sensitive"))

    def test_publisher_receipts_compare_instants_across_offsets(self):
        rows=[]
        for suffix,at,retry in [
                ("a","2026-12-31T23:30:00Z","2027-01-01T01:00:00Z"),
                ("b","2027-01-01T07:00:00+08:00","2027-01-01T00:00:00Z"),
                ("c","2026-12-31T23:10:00Z","2026-12-31T23:59:00Z")]:
            rows.append(report("news-"+suffix*24,"Research update",url="https://example.org/"+suffix,
                               check={"at":at,"retry":retry,"result":"unavailable"}))
        seen=[]
        def fetch(url,size):
            seen.append(url)
            return "User-agent: *\nAllow: /" if url.endswith("robots.txt") else ""
        with patch.object(bulletin.time,"sleep"),patch.object(ai,"now",return_value="2027-01-01T08:00:00+08:00"):
            bulletin.acquire(rows,{"science":{"url":"https://example.org/feed"}},limit=1,read=fetch)
        self.assertEqual(seen,["https://example.org/robots.txt","https://example.org/b"])
        self.assertEqual(rows[0]["check"]["retry"],"2027-01-01T01:00:00Z")
        self.assertEqual(rows[1]["check"]["retry"],"2027-01-02T08:00:00+08:00")
        self.assertEqual(rows[2]["check"]["result"],"unavailable")

    def test_publisher_crosslinks_require_the_exact_feed_host_and_path(self):
        nasa={"url":"https://www.nasa.gov/earth/feed/"}
        phys={"url":"https://phys.org/rss-feed/technology-news/"}
        for spec,other,host,path in [
                (nasa,phys,"science.nasa.gov","svs/eic-earth-mapping/"),
                (phys,nasa,"techxplore.com","news/2026-11-robotic-mapping.html")]:
            url="https://"+host+"/"+path
            self.assertTrue(bulletin.permitted(host,spec,url))
            self.assertFalse(bulletin.permitted(host,other,url))
            self.assertFalse(bulletin.permitted("elsewhere.example",spec,url))
            for bad in [url+"?redirect=bad",url+"../",url.replace(host,host+".example"),
                        url.replace(host,host+":8443"),url.replace("https:","http:"),
                        url.replace(path,"login"),url.replace(path,"news/2026-13-test.html")]:
                self.assertFalse(bulletin.permitted(host,spec,bad))

    def test_publisher_crosslinks_validate_headlines_and_obey_robots(self):
        spec={"phys":{"url":"https://phys.org/rss-feed/technology-news/","source_type":"media"}}
        url="https://techxplore.com/news/2026-11-robotic-mapping.html"
        title="New satellite imagery and mapping"
        def read_article(label,extra="",deny=False):
            row=report("news-"+"a"*24,title,sources=["phys"],url=url)
            def fetch(page,size):
                if page.endswith("robots.txt"):
                    return "User-agent: *\nDisallow: /" if deny else "User-agent: *\nAllow: /"
                self.assertFalse(deny)
                self.assertEqual(page,url)
                return f'<title>{label}</title>{extra}<meta name="description" content="{self.text}">'
            with patch.object(bulletin.time,"sleep"):
                bulletin.acquire([row],spec,read=fetch,history=True)
            return row["check"]["result"]
        self.assertEqual(read_article(title+" - Tech Xplore"),"material")
        self.assertEqual(read_article("Another headline"),"no_description")
        self.assertEqual(read_article(title,"<title>Conflicting page</title>"),"no_description")
        self.assertEqual(read_article(title,'<meta name="robots" content="nosnippet">'),"no_description")
        self.assertEqual(read_article(title,deny=True),"robots")

    def test_chinese_participants_do_not_authorize_numerical_claims(self):
        for value in ("合资格结算参与者","結算參與者可參考公告","公司参加说明会"):
            self.assertFalse(bulletin._numeric_claim(value))
        for value in ("參拾元","参万元","参与者增加三名","一名参与者","結算參與者兩位","盘后上涨5%"):
            self.assertTrue(bulletin._numeric_claim(value))

    def test_official_proposal_needs_fresh_evidence_unanimous_checks_and_local_validation(self):
        url="https://www.info.gov.hk/gia/general/202612/09/P2026120900001.htm"
        spec={"hkbulletins":dict(url=url,source_type="official",market=True)}
        text=self.text+" 衍生產品收市後交易時段，合資格結算參與者可在銀行營業時間外完成保證金支付。"
        r=dict(self.row,abstract=text,category="财经市场",sources=["hkbulletins"],url=url,
               backfill=True,ingestion_mode="backfill",published_at=STAMP)
        bulletin.acquire([r],spec,history=True)
        r["check"].update(review=bulletin.SESSION,decline="claim",rejections=1)
        proposed=dict(title_zh="公布盘后付款安排",title_en="After-hours payments announced",
                      brief="公告明确，合资格结算参与者可在银行营业时间外支付保证金。",
                      brief_en="Eligible clearing participants can pay margin outside banking hours.",
                      entities=[])
        entry=dict(source=url,origin="hkbulletins",published=STAMP,source_key=ai.source_key(r),
                   revision=bulletin.SESSION,material=r["check"]["digest"],proposal=proposed)
        yes=dict.fromkeys(bulletin.CHECKS,True)
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai,"ROOT",Path(tmp)):
            path=Path(tmp)/"rules"/"edits.yaml"
            path.parent.mkdir()
            def write():
                path.write_text(json.dumps({r["id"]:entry}),encoding="utf8")
            write()
            self.assertEqual(bulletin._release_proposal(r),entry)
            for record in (dict(r,check={}),dict(r,backfill=False),dict(r,source_type="media"),
                           dict(r,check=dict(r["check"],decline="omitted"))):
                self.assertIsNone(bulletin._release_proposal(record))
            for mutation in (dict(material=None),dict(revision=[]),dict(proposal=None),dict(source=""),
                             dict(proposal=dict(proposed,entities=[123]))):
                path.write_text(json.dumps({r["id"]:dict(entry,**mutation)}),encoding="utf8")
                self.assertIsNone(bulletin._release_proposal(r))
            write()
            stale=dict(r,abstract=text+" New version.")
            bulletin.acquire([stale],spec,history=True)
            self.assertNotEqual(stale["check"]["review"],bulletin.REVIEW)
            bulletin.acquire([r],spec,history=True)
            job=next(bulletin.repair_briefs([r]))[1][0]
            self.assertEqual(job["revision"],bulletin.REVIEW)
            self.assertNotIn("story",r)
            for refusal in ({},dict(yes,attributed=False),dict(yes,titles_supported=1),dict(yes,other=True)):
                with self.assertRaises(ValueError):
                    bulletin.accept(job,refusal)
                self.assertNotIn("story",r)
            exhausted=copy.deepcopy(r)
            exhausted["check"].update(decline="omitted",rejections=1)
            bulletin.acquire([exhausted],spec,history=True)
            self.assertFalse(next(bulletin.repair_briefs([exhausted]))[1])
            proposed["brief"]+="收入增长9%。"
            write()
            with self.assertRaises(ValueError):
                bulletin.accept(job,yes)
            unsafe=next(bulletin.repair_briefs([r]))[1][0]
            with self.assertRaises(ValueError):
                bulletin.accept(unsafe,yes)
            self.assertNotIn("story",r)
            proposed["brief"]=proposed["brief"].split("收入")[0]
            write()
            self.assertEqual(bulletin.accept(job,yes),1)
            self.assertTrue(bulletin.usable_story(r))
            before=copy.deepcopy(r["story"])
            publisher.apply_news_edits([r],{r["id"]:entry})
            self.assertEqual(r["story"],before)
            bulletin.metadata(r)

    def test_market_units_require_the_same_literal_and_session(self):
        equivalents=(("收市後交易時段","after-hours trading"),("盤後交易","盘后交易"),
                     ("盤前交易","pre-market trading"),("4.75%","4.75 percent"),
                     ("0.14个百分点","0.14 percentage points"),("1個百分點","1 percentage point"),
                     ("14个基点","14 basis points"),("5個基點","5 bps"))
        for original,translated in equivalents:
            markets.check_market([translated],original)
            markets.check_market([original],translated)
        for output,evidence in [("收市後公布","pre-market trading"),("盘中公布","收市後交易"),
                                ("premarket","收市後交易時段"),("盘后","盘前"),
                                ("0.14 percentage points","0.14"),("0.14%","0.14个百分点"),
                                ("0.14个百分点","0.14基点"),("0.14 percent","0.14 basis points"),
                                ("14 basis points","0.14个百分点"),("14基点","-14 bps"),
                                ("year-over-year","quarter-over-quarter")]:
            with self.subTest(output=output),self.assertRaises(ValueError):
                markets.check_market([output],evidence)

    def test_statistical_changes_must_agree_in_both_languages(self):
        zh="比重为4.75%，比上年提高0.14个百分点"
        en="The share rose by 0.14 percentage points to 4.75 percent"
        markets.check_statistics(zh,en,zh)
        for invalid in (en.replace("rose","fell"),en.replace("percent","basis"),
                        en.replace("4.75","4.57"),"The share was 4.75%"):
            with self.assertRaises(ValueError):
                markets.check_statistics(zh,invalid,zh)
        with self.assertRaises(ValueError):
            markets.check_statistics(zh,en,zh.replace("提高","下降"))

    def test_only_rejected_session_claims_receive_one_isolated_review(self):
        url="https://www.info.gov.hk/gia/general/202612/09/P2026120900001.htm"
        spec={"hkbulletins":dict(url=url,source_type="official",market=True)}
        text=self.text+" 衍生產品收市後交易時段"
        r=dict(self.row,abstract=text,category="财经市场",sources=["hkbulletins"],url=url)
        bulletin.acquire([r],spec,history=True)
        r["check"].update(review=bulletin.ACTION,decline="claim",rejections=1)
        for change in [dict(url=url.replace("gov.hk","gov.hk.example")),dict(abstract=self.text),
                       dict(check=dict(r["check"],decline="omitted"))]:
            other=dict(copy.deepcopy(r),**change)
            bulletin.acquire([other],spec,history=True)
            self.assertNotEqual(other["check"]["review"],bulletin.SESSION)
        bulletin.acquire([r],spec,history=True)
        self.assertEqual(r["check"]["previous"]["review"],bulletin.ACTION)
        job=next(bulletin.repair_briefs([r]))[1][0]
        self.assertEqual(job["revision"],bulletin.SESSION)
        with self.assertRaises(ValueError):
            bulletin.request([r,self.row],"flash",True)
        r["check"].update(decline="claim",rejections=1)
        bulletin.acquire([r],spec,history=True)
        self.assertFalse(next(bulletin.repair_briefs([r]))[1])
        self.assertEqual(len(bulletin._failed_reviews(r["check"])),2)

    def test_statistical_review_requires_freshly_authenticated_percentage_point_material(self):
        url="https://www.stats.gov.cn/sj/zxfb/202612/t20261230_12345.html"
        row=dict(self.row,category="财经市场",url=url,sources=["nbswire"],
                 _via="metadata",_excerpt="同口径核算的占比分别比上期提高0.14个百分点。")
        prior=dict(count=1,decline="claim")
        check=bulletin._recheck_terms
        self.assertEqual(check(row,bulletin.REPAIR,prior),bulletin.STATISTIC)
        for change in (dict(_via="feed"),dict(_excerpt="比上期提高0.14%"),
                       dict(sources=["other"]),dict(url=url.replace("www.","archive."))):
            self.assertEqual(check(dict(row,**change),bulletin.REPAIR,prior),bulletin.REPAIR)
        row["check"]=dict(review=bulletin.STATISTIC)
        job=next(bulletin.repair_briefs([row]))[1][0]
        self.assertEqual(job["revision"],bulletin.STATISTIC)
        self.assertIn(b"percentage points",job["raw"])
        row["check"].update(decline="claim",rejections=1)
        self.assertFalse(next(bulletin.repair_briefs([row]))[1])

    def test_isolated_market_review_can_only_recover_an_attributed_action(self):
        r=dict(self.row,abstract=self.text+" The central bank kept the policy rate at 4%.",category="财经市场")
        bulletin.acquire([r],self.source,history=True)
        r["check"].update(decline="claim",rejections=2)
        bulletin.acquire([r],self.source,history=True)
        self.assertEqual(r["check"]["previous"]["count"],2)
        job=next(bulletin.repair_briefs([r]))[1][0]
        self.assertEqual(job["revision"],bulletin.ACTION)
        with self.assertRaises(ValueError):
            bulletin.request([r,self.row],"flash",True)
        item=dict(i=0,desk="财经市场",nature="官方发布",title_zh="央行公布政策利率决定",
                  title_en="Central bank announces decision",brief="央行宣布维持政策利率，并公布下一次公开政策会议的时间安排。",
                  brief_en="The central bank kept the policy rate and provided the next meeting schedule.",
                  entities=[],market={k+s:"" for k in markets.FIELDS for s in ("","_en")})
        with self.assertRaises(ValueError):
            bulletin.accept(job,{"items":[dict(item,title_en="Policy rate at 4%")]})
        self.assertNotIn("story",r)
        stale=copy.deepcopy(r)
        stale["check"].update(decline="claim",rejections=1)
        bulletin.acquire([stale],self.source,history=True)
        self.assertFalse(next(bulletin.repair_briefs([stale]))[1])
        job=next(bulletin.repair_briefs([r]))[1][0]
        bulletin.accept(job,{"items":[item]})
        self.assertTrue(bulletin.usable_story(r))
        bulletin.metadata(r)
        self.assertFalse(next(bulletin.repair_briefs([r]))[1])

    def test_history_uses_the_prior_grade_even_when_live_rediscovery_replaced_the_wrapper(self):
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        rules=load_rules()
        raw=dict(self.row,source="fedwire",category="财经市场",ingestion_mode="incremental")
        first=catalog.consolidate(db,[(raw,None,1)],STAMP,rules)[0][0]
        first.update(news_level="E0",eligible=False)
        old=dict(first,_restored=first)
        db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(old),first["id"]))
        refreshed=catalog.consolidate(db,[(raw,None,2)],(NOW+timedelta(minutes=25)).isoformat(),rules)[0][0]
        self.assertNotIn("_restored",refreshed)
        fresh=dict(self.row,id="new")
        sibling=dict(self.row,id="sibling",summary_from="sourced",news_level="E1")
        self.assertEqual(bulletin.recovery_ids([old]),{first["id"]})
        self.assertEqual(bulletin.recovery_ids([refreshed,fresh,sibling]),{first["id"],"sibling"})
        self.assertNotIn(fresh["id"],bulletin.recovery_ids([fresh]))

    def test_scheduled_editor_distinguishes_old_e0_from_first_live_review(self):
        old=dict(self.row,news_level="E0",eligible=False)
        fresh=dict(self.row,id="news-"+"b"*24)
        provisional=dict(old,id="news-"+"c"*24,ingestion_mode="incremental",published_at=STAMP,first_seen_at=STAMP)
        provisional.pop("check",None)
        provisional["_restored"]=dict(provisional)
        attempted=dict(provisional,id="news-"+"d"*24)
        attempted["_restored"]=dict(provisional["_restored"],id=attempted["id"],check=dict(result="material"))
        for row in (old,fresh,provisional,attempted):
            row.update(check=dict(result="material",via="feed",digest=ai.sha(self.text)))
        def plan(rows,*args):
            # Planning computes temporary grades for all rows. Capture the prior grade first.
            for row in rows:
                row["news_level"]="E0"
            yield "wire",[dict(model=ai.MODEL,upper=1,batch=rows)]
        def settle(wave,bucket,key):
            job=wave[0][1]
            for row in job["batch"]:
                row["story"]=dict(prompt=bulletin.VERSION,source_key=ai.source_key(row),refs=[row["id"]],at=STAMP,
                    title_zh="政策声明",title_en="Policy statement",brief="央行宣布下次会议安排。",
                    brief_en=self.text,desk="财经市场",nature="官方发布",level="E1",model=ai.MODEL,entities=[])
            job["inspected"]=True
            bucket.update(calls=1,open=0)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"data"/"public"
            folder.mkdir(parents=True)
            ai.write_checked(folder/"newsroom.json",{})
            with closing(catalog.connect(root/"data"/"paperfathom.sqlite3")) as db, db:
                db.execute("insert into runs values(?,?,?)",("fixture",STAMP,"{}"))
                for row in (old,fresh,provisional,attempted):
                    db.execute("insert into entries values(?,?,?,?,?)",(row["id"],"news",STAMP,STAMP,json.dumps(row)))
            env=dict(OPENAI_API_KEY="fixture",GITHUB_REPOSITORY="lijy115/PaperFathom",GITHUB_REF="refs/heads/main")
            rules=load_rules()
            with (patch.dict("os.environ",env),patch("subprocess.check_output",return_value=b"fixture"),
                  patch("paperfathom.classifier.load_rules",return_value=rules),patch.object(ai,"now",return_value=STAMP),
                  patch.object(ai,"load_ledger",return_value=[]),patch.object(bulletin,"plan",plan),
                  patch.object(ai,"controlled",settle)):
                bulletin.run("edit",False,root)
            receipts=ai.read_checked(folder/"newsroom.json")
            self.assertTrue(receipts[old["id"]]["check"]["recovered"])
            self.assertNotIn("recovered",receipts[fresh["id"]]["check"])
            self.assertTrue(receipts[provisional["id"]]["check"]["first_live"])
            self.assertTrue(receipts[attempted["id"]]["check"]["recovered"])
            bulletin.merge_cache([provisional],receipts)
            self.assertFalse(bulletin.historical_brief(provisional))
            self.assertFalse(bulletin.unreviewed_live(provisional["_restored"],(NOW+timedelta(hours=24)).isoformat()))
            self.assertFalse(bulletin.unreviewed_live(dict(provisional["_restored"],backfill=True),STAMP))
            self.assertFalse(bulletin.unreviewed_live(dict(provisional["_restored"],ingestion_mode="recovery"),STAMP))
            # The same observation, if repaired by an archive job, remains historical.
            with (patch.dict("os.environ",env),patch("subprocess.check_output",return_value=b"fixture"),
                  patch("paperfathom.classifier.load_rules",return_value=rules),patch.object(ai,"now",return_value=STAMP),
                  patch.object(ai,"load_ledger",return_value=[]),patch.object(bulletin,"plan",plan),
                  patch.object(ai,"controlled",settle)):
                ai.write_checked(folder/"newsroom.json",{})
                bulletin.run("edit",True,root)
            history=ai.read_checked(folder/"newsroom.json")
            self.assertTrue(history[provisional["id"]]["check"]["recovered"])
            self.assertNotIn("first_live",history[provisional["id"]]["check"])
            # A pending cache from a pre-fix runner must be safe on resume too.
            receipts[old["id"]]["check"].pop("recovered")
            bulletin.merge_cache([old,fresh],receipts)
            self.assertTrue(bulletin.historical_brief(old))
            self.assertFalse(bulletin.historical_brief(fresh))

    def test_omission_waits_for_new_evidence_and_failed_claim_changes_request(self):
        row=dict(self.row,abstract=self.text)
        bulletin.acquire([row],self.source,history=True)
        first=bulletin.request([row],"flash",True)
        with self.assertRaises(ValueError):
            bulletin.accept(first,{"items":[]})
        row["check"].update(decline=first["declines"][0],rejections=1)
        bulletin.metadata(row)
        self.assertFalse(next(bulletin.repair_briefs([row]))[1])
        bulletin.acquire([row],self.source,history=True)
        self.assertNotIn("_excerpt",row)
        row["check"]["decline"]="claim"
        bulletin.acquire([row],self.source,history=True)
        self.assertNotEqual(first["key"],bulletin.request([row],"flash",True)["key"])
        row["abstract"]+=" The committee also published revised documentation."
        bulletin.acquire([row],self.source,history=True)
        self.assertNotIn("decline",row["check"])
        self.assertTrue(next(bulletin.repair_briefs([row]))[1])

    def test_restored_community_ownership_before_grouping(self):
        rows=[dict(self.row),dict(self.row,ingestion_mode="recovery"),
              dict(self.row,first_seen_at=(datetime.fromisoformat(STAMP)+timedelta(hours=24)).isoformat())]
        self.assertEqual([news.historical_report(x) for x in rows],[False,True,True])

    def test_replayed_ledger_keeps_distinct_failure_receipts_without_charging_a_retry(self):
        r=dict(self.row,abstract=self.text)
        bulletin.acquire([r],self.source,history=True)
        proof=r["check"]
        proof.update(rejections=2,decline="omitted")
        entry=dict(digest=ai.sha("earlier"),count=1,review=bulletin.REPAIR,decline="claim")
        proof["previous"]=entry
        staged=dict(proof,rejections=1)
        staged.pop("decline")
        staged.pop("previous")
        old=copy.deepcopy(proof)
        cache={r["id"]:dict(check=staged)}
        for _ in range(2):
            bulletin.merge_cache([r],cache)
            self.assertEqual(r["check"],old)
            self.assertEqual(staged["rejections"],1)
            self.assertFalse(next(bulletin.repair_briefs([r]))[1])
        new=dict(digest=proof["digest"],via="feed",review=bulletin.SESSION,at=STAMP,result="material")
        merged=bulletin.retain_rejections(new,old)
        self.assertNotIn("rejections",merged)
        self.assertNotIn("decline",merged)
        self.assertEqual(bulletin._failed_reviews(merged),bulletin._failed_reviews(old))
        self.assertEqual(bulletin.retain_rejections(merged,old),merged)
        self.assertNotIn("previous",new)
        bulletin.metadata(dict(r,check=merged))

    def test_material_receipts_exclude_already_declined_and_unsuitable_briefs_from_active_queue(self):
        row=dict(self.row,news_level="E0",check=dict(result="material",at=STAMP))
        self.assertEqual(bulletin.brief_queue(row),"pending")
        self.assertEqual(bulletin.brief_queue(dict(row,title="Offer: shopping discount")),"screened")
        self.assertIsNone(bulletin.brief_queue(dict(row,news_level="E1")))
        self.assertIsNone(bulletin.brief_queue(dict(row,check=dict(result="robots"))))
        for outcome in (dict(rejections=2),dict(decline="omitted",rejections=1),
                        dict(review=bulletin.SESSION,decline="claim",rejections=1)):
            self.assertEqual(bulletin.brief_queue(dict(row,check=dict(row["check"],**outcome))),"declined")

    def test_alternating_feed_and_description_never_reset_failed_reviews(self):
        row=dict(self.row)
        for suffix in ("The decision was unanimous.", "The minutes were released.", "The vote was public."):
            row["abstract"]=self.text+" "+suffix
            bulletin.acquire([row],self.source,history=True)
            self.assertIn("_excerpt",row)
            row["check"].update(rejections=1,decline="omitted")
            bulletin.metadata(row)
        last=copy.deepcopy(row["check"])
        for suffix in ("The decision was unanimous.", "The minutes were released.")*2:
            row["abstract"]=self.text+" "+suffix
            bulletin.acquire([row],self.source,history=True)
            self.assertNotIn("_excerpt",row)
            self.assertEqual(row["check"],last)
        row["abstract"]=self.text+" The committee issued a correction."
        bulletin.acquire([row],self.source,history=True)
        self.assertIn("_excerpt",row)
        bulletin.metadata(row)
        for damaged in ([{}],[dict(last["previous"],decline="unknown")],[last["previous"]]*4):
            with self.assertRaisesRegex(ValueError,"review history"):
                bulletin.metadata(dict(row,check=dict(last,alternates=damaged)))

    def test_interrupted_archive_batches_keep_a_bounded_repair_window(self):
        from urllib.parse import parse_qs,urlsplit
        spec=dict(url="https://www.info.gov.hk/gia/rss/general_zh.xml")
        url="https://www.info.gov.hk/gia/general/202612/28/P2026122800012.htm"
        today=date(2027,1,28)
        row=dict(title="Announcement",published_at="2026-12-28T09:00:00+00:00",
                 ingestion_mode="backfill",first_seen_at="2027-01-27T04:00:00+00:00",backfill=True)
        seen=[]
        def read(link):
            args=parse_qs(urlsplit(link).query)
            seen.append((args["start"][0],args["end"][0]))
            return json.dumps({"timestamps":[],"data-files":[]})
        bulletin._archived_bulletins(spec,{url:row},today,read=read)
        self.assertEqual(seen,[("20261228","20270126"),("20270127","20270127")])
        for change in (dict(first_seen_at="2026-12-29T01:00:00+00:00"),dict(ingestion_mode="live"),
                       dict(first_seen_at="2027-01-31T04:00:00+00:00"),dict(backfill=False)):
            bulletin._archived_bulletins(spec,{url:dict(row,**change)},today,read=read)
        self.assertEqual(len(seen),2)

    def test_daily_archive_requires_verified_release_metadata_and_origin(self):
        from io import BytesIO
        from zipfile import ZipFile
        spec=dict(url="https://www.info.gov.hk/gia/rss/general_zh.xml")
        link="https://www.info.gov.hk/gia/general/202612/28/P2026122800012.htm"
        original=dict(title="Committee update",published_at="2026-12-28T09:00:00+00:00",backfill=True)
        stream=BytesIO()
        with ZipFile(stream,"w") as z:
            z.writestr("http%3A%2F%2Fwww.info.gov.hk%2Fgia%2Frss%2F/20261229-1045-general_zh.xml",
                       f"<rss><channel><item><title>Committee update</title><link>{link}</link>"
                       f"<pubDate>Mon, 28 Dec 2026 17:00:00 +0800</pubDate><description>{self.text}</description>"
                       "</item></channel></rss>")
            z.writestr("schema.pdf","ignored")
        archive=stream.getvalue()
        name="e"*64+"-20261229.zip"
        file=dict(filename=name,timestamp="20261229",period="D",size=len(archive))
        host="historical-resource-archive-daily.oss-cn-hongkong.aliyuncs.com"
        def run(row,origin=host):
            def read(url):
                if "/list-file-versions?" in url:
                    return json.dumps({"timestamps":["20261228-1045","20261229-1045"],"data-files":[file]})
                if "/get-file?" in url:
                    raise HTTPError(url,302,"",{"Location":"https://"+origin+"/"+name},None)
                self.assertTrue(url.startswith("https://"+host+"/"))
                return archive
            bulletin._archived_bulletins(spec,{link:row},DAY,read=read)
            return row
        self.assertEqual(run(dict(original)),dict(original,abstract=self.text))
        for change in (dict(backfill=False),dict(title="Different"),dict(published_at=STAMP),
                       dict(published_at="2026-12-28T09:10:00+00:00"),dict(check=dict(via="feed",decline="omitted"))):
            self.assertNotIn("abstract",run(dict(original,**change)))
        with self.assertRaisesRegex(ValueError,"archive origin"):
            run(dict(original),"other.example.org")
        file["size"]+=1
        with self.assertRaisesRegex(ValueError,"archive size"):
            run(dict(original))

    def test_legacy_omission_survives_origin_rejection(self):
        first=ai.sha(self.text)
        row=dict(self.row,url="https://other.example.org/unlisted",
                 check=dict(at=STAMP,result="material",review=bulletin.REPAIR,via="feed",digest=ai.sha("later"),
                            rejections=1,decline="omitted",previous=dict(count=1,digest=first,review=bulletin.REPAIR)))
        bulletin.acquire([row],self.source,history=True)
        self.assertEqual(row["check"]["result"],"unlisted_origin")
        row["abstract"]=self.text
        bulletin.acquire([row],self.source,history=True)
        self.assertNotIn("_excerpt",row)
        bulletin.metadata(row)

    def test_alternating_retry_recovers_its_original_rejection_count(self):
        row=dict(self.row,abstract=self.text)
        bulletin.acquire([row],self.source,history=True)
        row["check"].update(rejections=1,decline="content")
        row["abstract"]+=" Another reading of the same statement."
        bulletin.acquire([row],self.source,history=True)
        row["check"].update(rejections=1,decline="omitted")
        row["abstract"]=self.text
        bulletin.acquire([row],self.source,history=True)
        self.assertEqual(row["check"]["rejections"],1)
        self.assertEqual(row["check"]["decline"],"content")
        self.assertIn("_excerpt",row)
        row["check"].update(rejections=2)
        bulletin.acquire([row],self.source,history=True)
        self.assertNotIn("_excerpt",row)

    def test_editorial_retry_is_versioned_and_bounded(self):
        r=dict(self.row,abstract=self.text)
        bulletin.acquire([r],self.source)
        r["check"].update(rejections=2)
        bulletin.acquire([r],self.source,history=True)
        self.assertIn("_excerpt",r)
        self.assertEqual(r["check"]["previous"]["count"],2)
        job=bulletin.request([r],"flash",True)
        self.assertEqual(job["revision"],bulletin.REPAIR)
        self.assertTrue(job["revision"].startswith("desk-"))
        r["check"]["rejections"]=2
        bulletin.acquire([r],self.source,history=True)
        self.assertNotIn("_excerpt",r)
        r["abstract"]+=" A new statement is available."
        bulletin.acquire([r],self.source,history=True)
        self.assertIn("_excerpt",r)
        bulletin.metadata(r)

    def test_statistics_recovery_requires_a_signed_timed_release_and_new_prose(self):
        heading="统计核算公开发布"
        summary="统计部门按原有规则整理了公开的统计档案，并发布了上个核算年度的分类汇总资料。"
        body="本期核算覆盖主要行业的统计单位，公告说明了各项数据来源、核算方法与不确定性，并列出修订后的行业分类。"
        url="https://www.stats.gov.cn/sj/zxfb/202612/t20261230_12345.html"
        html=('<meta name="ContentSource" content="国家统计局"><meta name="ArticleTitle" content="'+heading+'">'
              '<meta name="PubDate" content="2026/12/30 11:25"><div class="txt-content"><p>'+body+
              '</p><table><tr><td><p>'+summary+'</p></td></tr></table></div>')
        spec={"nbswire":dict(url=url,adapter="statistics",source_type="official",market=True)}
        row=dict(self.row,title=heading,url=url,sources=["nbswire"],abstract=summary,published_at=STAMP,
                 check=dict(review=bulletin.REPAIR,digest=ai.sha(summary),rejections=2,decline="omitted"))
        self.assertEqual(bulletin.press_excerpt(row,html),body)
        styled=html.replace("<p>","<style>p {line-height:2}</style><p>").replace(body,"<span>"+body+"</span>")
        self.assertEqual(bulletin.press_excerpt(row,styled),body)
        for doc in [html.replace("国家统计局",""),html.replace("11:25","11:26"),html.replace(heading,"异名"),
                    html.replace(body,""),html+"不得转载"]:
            self.assertFalse(bulletin.press_excerpt(row,doc))
        read=lambda u,n: "" if u.endswith("robots.txt") else html
        with patch("paperfathom.bulletin.time.sleep"):
            bulletin.acquire([row],spec,read=read,history=True)
            self.assertEqual(row["_excerpt"],body)
            self.assertEqual(row["check"]["previous"]["digest"],ai.sha(summary))
            row["check"].update(decline="omitted",rejections=1)
            bulletin.acquire([row],spec,read=read,history=True)
            self.assertNotIn("_excerpt",row)
            self.assertEqual(len(bulletin._failed_reviews(row["check"])),2)

    def test_repaired_e0_readable_without_rejuvenation(self):
        row=dict(self.row,check={"recovered":True})
        row["story"]=dict(prompt=bulletin.VERSION,source_key=ai.source_key(row),refs=[row["id"]],at=STAMP,
            title_zh="政策声明",title_en="Public statement",brief="正式决议有详细记录。",brief_en=self.text,
            desk="财经市场",nature="官方发布",level="E2")
        self.policy["sources"]=self.source
        for _ in range(2):
            bulletin.prepare([row],self.policy)
            news.group([row],STAMP,self.policy)
            bulletin.promote([row])
            markets.sections([row],self.source)
            self.assertTrue(row["eligible"])
            self.assertIsNone(row["heat"]["24"])
            self.assertFalse(news.ranking([row]))

    def test_official_series_are_not_reprints_or_new_developments(self):
        base="https://www.stats.gov.cn/sj/zxfb/202612/t20261229_"
        releases=[report("sector"+str(i),"2025年全国"+name+"产业增加值占GDP比重报告",
                         sources=["nbswire"],url=base+str(100+i)+".html",backfill=True)
                  for i,name in enumerate(["农业","文化","旅游"])]
        text="外匯基金票據投標結果"
        auction="https://www.info.gov.hk/gia/general/202612/"
        tenders=[report("bid"+day,title,sources=["hkbulletins"],backfill=True,
                        url=auction+day+"/P202612"+day+suffix+".htm")
                 for day,title,suffix in [("08",text,"001"),("15",text,"002"),
                                         ("22","兩年期政府債券投標的結果","003"),
                                         ("22","五年期政府債券投標的結果","004")]]
        tenders[-1]["id"]="other-term"
        rows=releases+tenders
        self.policy["semantic"]=[dict(left=a["id"],right=b["id"],outcome="same",confidence=1)
                                 for a,b in zip(rows,rows[1:])]
        self.assertEqual(len(news.assign(rows,self.policy)),len(rows))
        self.assertFalse(news.candidates(releases,self.policy,True))
        copy_row=dict(tenders[0],id="other-report",url=tenders[0]["url"]+"?utm_source=feed")
        self.assertEqual(len(news.assign([tenders[0],copy_row],self.policy)),1)
        news.group(rows,STAMP,self.policy)
        self.assertEqual(len({row["event"] for row in rows}),len(rows))
        self.assertFalse(news.ranking(rows))

    def test_headline_boilerplate_cannot_join_different_questions_or_suppliers(self):
        suffix="? How It Works, What It Costs and Where It Fails"
        examples=[("What Is XYZ"+suffix,"What Is an Agent Framework"+suffix),
                  ("West Energy signs deal to serve 1 GW of data center load",
                   "East Energy enters 20-year 4.4GW hyperscale data center deal")]
        for left,right in examples:
            with self.subTest(left=left):
                a,b=report("first",left),report("second",right)
                self.assertTrue(news._conflict(news._features(a,self.policy),news._features(b,self.policy)))
                self.assertEqual(len(news.assign([a,b],self.policy)),2)

    def test_backfill_keeps_top_ten_and_all_scoring_components(self):
        rows=[]
        self.policy["bindings"]={}
        for i in range(14):
            key=str(i)
            self.policy["bindings"][key]=dict(key="item"+key,step="release")
            rows.append(report(key,"Research group "+key+" presents a new model",eligible=True,news_level="E2",
               desk="人工智能",sources=["pub"+key],nature="官方发布",
               published_at=(NOW-timedelta(minutes=50*i)).isoformat()))
        self.policy["bindings"].update(old=dict(key="item0",step="release"),
                                       bridge=dict(key="item6",step="launch"))
        def measure(batch,community=()):
            news.group(batch,STAMP,self.policy,community)
            markets.sections(batch,{})
            return [(r["event"],r["id"],r["heat"]["24"],r["heat_parts"]["24"],
                     r["event_at"],r["advances"],r["live_market"]) for r in news.ranking(batch)]
        a=measure(copy.deepcopy(rows))
        self.assertEqual(len(a),10)
        history=[report("old","Financial announcement",ingestion_mode="recovery",desk="财经市场",
                   sources=["other"],eligible=True,news_level="E3",published_at=(NOW-timedelta(hours=18)).isoformat()),
                 report("bridge","Research announcement",ingestion_mode="backfill",
                   sources=["history"],eligible=True,news_level="E3",published_at=STAMP)]
        activity=dict(news="old",url=history[0]["url"],current=True,parts=dict(growth=50),seen=STAMP,
                      items=[{"discussion":"https://example.org/chat"}])
        b=measure(history+rows,[activity])
        self.assertEqual(a,b)
        self.assertEqual(a[:5],b[:5])
        self.assertFalse(set(("old","bridge"))&{x[1] for x in b})
        self.assertIn("old",rows[0]["reports"])

    def test_sourced_correction_survives_archival_separation(self):
        data=[report("a","A new technical release",eligible=True,news_level="E1",published_at=STAMP),
              report("b","Correction: release withdrawn",ingestion_mode="backfill",published_at=STAMP)]
        self.policy["bindings"]={"a":{"key":"release"},"b":{"key":"release"}}
        news.group(data,STAMP,self.policy)
        self.assertFalse(news.ranking(data))

    def test_canonical_public_time_and_spam(self):
        self.assertFalse(markets.admit("財政司司長結束訪問成都","hkfinance"))
        self.assertTrue(markets.admit("財政預算案公眾諮詢正式展開","hkfinance"))
        self.assertFalse(markets.admit("Guaranteed returns, buy now","ecbwire"))
        self.assertFalse(markets.admit("Banks to offer work experience","uktreasury"))
        self.assertFalse(markets.admit("Minister appoints new investment adviser","uktreasury"))
        self.assertTrue(markets.admit("Investment in national infrastructure","uktreasury"))
        self.assertTrue(markets.admit("2026年11月份社会消费品零售总额","nbswire"))

    def test_restored_feed_batch_reports_multiple_sources(self):
        from paperfathom import pipeline
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        rules=load_rules()
        item=dict(self.row,source="fedwire",category="财经市场",ingestion_mode="live")
        first=catalog.consolidate(db,[(item,None,1)],STAMP,rules)[0][0]
        first.pop("source")
        first["sources"]=["fedwire","secwire"]
        db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(dict(first,_restored=first)),first["id"]))
        replay=dict(item,ingestion_mode="recovery",backfill=True)
        later=catalog.consolidate(db,[(replay,None,2)],(NOW+timedelta(days=1)).isoformat(),rules)[0]
        topics,totals=pipeline.summarize(rules,[],[],later,[],{})
        meta=dict(version="test",collected_at=STAMP,totals=totals,topics=topics,audits=[],health={})
        result=pipeline.report(meta,[],later,rules)
        self.assertIn("fedwire · secwire",result)
        self.assertNotIn("source",later[0])
        self.assertEqual(first,later[0]["_restored"])

    def test_duplicate_replay_preserves_publication_and_identity(self):
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        rules=load_rules()
        item=dict(self.row,source="fedwire",category="财经市场",ingestion_mode="live")
        first=catalog.consolidate(db,[(item,None,1)],STAMP,rules)[0][0]
        replay=dict(item,ingestion_mode="backfill",backfill=True,published_at="2026-12-11T12:00:00Z")
        later=catalog.consolidate(db,[(replay,None,2)],(NOW+timedelta(days=1)).isoformat(),rules)[0][0]
        self.assertEqual(first["id"],later["id"])
        self.assertEqual(later["published_at"],STAMP)
        self.assertEqual(later["ingestion_mode"],"live")
        self.assertFalse(later.get("backfill"))



class Timing(unittest.TestCase):
    def setUp(self):
        self.meta=dict(health={k:dict(primary_at=STAMP,checked_at=STAMP,last_success=STAMP) for k in health.CORE})
        self.spec={"fast":dict(kind="news",priority=1),"market":dict(kind="news",priority=2,market=True)}

    def test_compensation_from_actual_coverage(self):
        result=recovery.plan(self.meta,self.spec,NOW,"11 * * * *")
        self.assertEqual((result["news"],result["market_due"],result["papers"]),("full",1,"none"))
        for k in self.spec:
            self.meta["health"][k]=dict(last_success=STAMP)
        self.assertEqual(recovery.plan(self.meta,self.spec,NOW,"11 * * * *")["news"],"light")
        self.meta["health"]["crossref"].update(gaps=1,checked_at=(NOW-timedelta(hours=1)).isoformat())
        self.assertEqual(recovery.plan(self.meta,self.spec,NOW,"41 * * * *")["papers"],"retry")
        self.assertEqual(recovery.plan(self.meta,self.spec,NOW+timedelta(days=3),"11 * * * *")["papers"],"primary")
        self.meta["health"]["medrxiv"]=dict(gaps=1,last_success=(NOW-timedelta(hours=1)).isoformat())
        self.assertTrue(recovery.plan(self.meta,self.spec,NOW,"41 * * * *")["editions"])

    def test_audit_states(self):
        def call(status,added=0):
            return dict(checked_at=STAMP,feed_url="https://example.org/rss",requests=1,added=added,statuses={status:1})
        self.assertIsNone(recovery.sample({"one":dict(call("ok"),requests=0)},"11"))
        for statuses,want in [(("ok",),"unchanged"),(("unchanged",),"unchanged"),
                              (("unchanged","failed"),"partial"),(("failed","failed"),"failed")]:
            out=recovery.sample({str(i):call(v) for i,v in enumerate(statuses)},"11")
            self.assertEqual(out["status"],want)
            self.assertEqual(out["unchanged"],statuses.count("unchanged"))
            self.assertEqual(out["failed"],statuses.count("failed"))
        self.assertEqual(recovery.sample({"source":call("ok",3)},"11")["added"],3)

    def test_hourly_outcome_boundaries(self):
        past=(NOW-timedelta(hours=1)).isoformat()
        base=dict(feed_url="https://example.org/",requests=1,checked_at=STAMP)
        evidence=recovery.sample({"a":dict(base,statuses={"ok":1},added=4,backfilled=2),
            "b":dict(base,statuses={"failed":1},checked_at=past),
            "c":dict(base,statuses={"unchanged":1})},"318")
        first,last=[p for _,p in sorted(evidence["hours"].items())]
        self.assertEqual((first["failed"],first["successful"]),(1,0))
        self.assertEqual((last["added"],last["backfilled"],last["unchanged"]),(2,2,1))
        self.assertEqual(evidence["successful_hours"],[STAMP])

    def test_rolling_boundary_inside_one_clock_hour(self):
        # At 03:25 UTC, 02:24 and 02:26 are two distinct rolling bins.
        def poll(minute,status):
            return dict(feed_url="https://example.org/",requests=1,statuses={status:1},
                        checked_at=NOW.replace(hour=2,minute=minute).isoformat())
        point=recovery.sample({"a":poll(1,"failed"),"b":poll(24,"ok"),
                               "c":poll(26,"unchanged"),"d":poll(51,"failed")},"913")
        self.assertEqual(point["successful_hours"],[NOW.replace(hour=2,minute=m).isoformat() for m in (24,26)])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"public").mkdir()
            ai.write_checked(root/"public/polling.json",{"one":point})
            self.assertEqual(recovery.sampling(dict(stamp=STAMP,health={}),{},root,{}),22)

    def test_sampling_excludes_failures_and_backfills(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"public").mkdir()
            polls={}
            for i,(ok,mode) in enumerate([(1,"live"),(1,"backfill"),(0,"live"),(1,"recovery"),(1,"incremental")]):
                at=(NOW-timedelta(hours=i)).isoformat()
                polls[str(i)]=dict(last_ok=at if ok else None,at=at,mode=mode,successful=ok)
            ai.write_checked(root/"public/polling.json",polls)
            meta=dict(health={},stamp=STAMP)
            self.assertEqual(recovery.sampling(meta,{},root,self.spec),22)
            self.assertEqual(len(meta["news_hours"]),2)

    def test_natural_expiry_prevents_deployment_skip(self):
        status={"a":dict(statuses=dict(unchanged=1))}
        meta={"stamp":STAMP}
        self.assertTrue(recovery.can_skip(meta,status,STAMP,[],24))
        record=dict(kind="news",eligible=True,heat={"24":23},event_at=(NOW-timedelta(hours=24)).isoformat())
        self.assertFalse(recovery.can_skip(meta,status,STAMP,[record],24))
        self.assertFalse(recovery.can_skip(meta,{"a":dict(statuses=dict(failed=1))},STAMP,[],24))

    def test_expiring_evidence_refreshes_a_still_live_story(self):
        unchanged={"source":dict(statuses={"unchanged":1})}
        older={"stamp":(NOW-timedelta(minutes=20)).isoformat()}
        lead=dict(kind="news",eligible=True,heat={"24":12.5},event_at=(NOW-timedelta(hours=2)).isoformat())
        companion=dict(lead,eligible=False,published_at=(NOW-timedelta(hours=24)).isoformat())
        self.assertTrue(recovery.can_skip(older,unchanged,STAMP,[lead],24))
        self.assertFalse(recovery.can_skip(older,unchanged,STAMP,iter([companion,lead]),24))
        for other in (dict(companion,backfill=True),dict(companion,ingestion_mode="recovery"),
                      dict(companion,attribution={"copy":True}),
                      dict(companion,published_at=(NOW-timedelta(hours=25)).isoformat())):
            self.assertTrue(recovery.can_skip(older,unchanged,STAMP,[lead,other],24))

    def test_a_not_modified_response_cannot_hide_another_failure_or_change(self):
        meta={"stamp":STAMP}
        tick=dict(statuses={"unchanged":1})
        for outcome in [dict(tick,changed=1),dict(tick,limited=1),dict(tick,errors={"timeout":1}),
                        dict(tick,statuses={"unchanged":1,"failed":1}),dict(tick,statuses={"unchanged":1,"partial":1})]:
            self.assertFalse(recovery.can_skip(meta,{"one":outcome},STAMP,[],24))
        midnight=NOW.replace(hour=16,minute=0,second=0)
        prior={"stamp":(midnight-timedelta(seconds=1)).isoformat()}
        self.assertFalse(recovery.can_skip(prior,{"one":tick},midnight.isoformat(),[],24))
        self.assertFalse(recovery.can_skip(meta,{"one":tick},(NOW-timedelta(seconds=2)).isoformat(),[],24))

    def test_explicit_live_review_does_not_override_history_or_brief_repair(self):
        text=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        self.assertIn("live_editor:",text)
        self.assertIn("inputs.live_editor && inputs.news_only && !inputs.historical_news && !inputs.briefs_only",text)
        self.assertIn("inputs.briefs_only && 'briefs' || inputs.live_editor && inputs.news_only && !inputs.historical_news && 'delta'",text)

    def test_single_writer_with_separate_receipts(self):
        text=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        self.assertIn("queue: max",text)
        self.assertIn("paperfathom.recovery plan",text)
        self.assertNotIn("$(date -u +%H)",text)
        self.assertLess(text.index("paperfathom.recovery poll"),text.index("paperfathom.recovery skip"))
        self.assertIn("ls-remote origin refs/heads/main",text)
        self.assertIn("git -C data/public add -- polling.json",text)


class PreprintEditions(unittest.TestCase):
    def setUp(self):
        self.rules=load_rules()
        self.db=catalog.connect(":memory:")
        self.addCleanup(self.db.close)
        self.aid="2612.10101"
        self.sent="2026-12-10T13:00:00Z"

    def paper(self,n=0,number=1):
        key="2612."+str(10101+n)
        ver=f"v{number}" if number else ""
        raw=dict(source="arxiv" if number else "hf",kind="paper",arxiv_id=key+ver,
                 title="Visual world models",venue="arXiv",url="https://arxiv.org/abs/"+key+ver,
                 authors=["Example Author"],first_public_at=self.sent,
                 version_at=self.sent if number else None,abstract="Abstract from the previous edition.")
        row=catalog.consolidate(self.db,[(raw,None,0)],self.sent,self.rules)[0][0]
        row.update(status="preprint",venue="arXiv",versions={ver:self.sent} if number else {})
        self.db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(row),row["id"]))
        return row

    def xml(self,*ids):
        entries="".join(f"""<entry><id>https://arxiv.org/abs/{key}v2</id>
            <title>Visual world models</title><author><name>Example Author</name></author>
            <published>{self.sent}</published><updated>2026-12-23T12:00:00Z</updated></entry>""" for key in ids)
        return f"<feed><totalResults>{len(ids)}</totalResults>{entries}</feed>".encode()

    def test_latest_edition_keeps_identity_and_never_reuses_an_older_private_abstract(self):
        row=self.paper()
        reply=Replies(self.xml(self.aid))
        checks={}
        publication.check_editions(self.db,self.rules,{},checks,fetch=reply.get)
        self.assertEqual(reply.calls[0]["query"],dict(id_list=self.aid,max_results=1))
        self.assertEqual(checks["arxiv_index"]["advanced"],1)
        current=json.loads(self.db.execute("SELECT payload FROM entries").fetchone()[0])
        self.assertEqual(current["id"],row["id"])
        self.assertEqual(current["first_seen_at"],row["first_seen_at"])
        self.assertEqual(current["first_public_at"],self.sent)
        self.assertEqual(current["version"],"v2")
        self.assertFalse(current.get("abstract"))
        self.assertEqual(dict(self.db.execute("SELECT detail,stamp FROM lifecycle WHERE event='version'")),
                         {"v1":self.sent,"v2":"2026-12-23T12:00:00Z"})
        self.assertFalse(self.db.execute("SELECT * FROM checkpoints").fetchall())
        publication.check_editions(self.db,self.rules,{},checks,fetch=reply.get)
        self.assertEqual(len(reply.calls),1)
        self.assertEqual(publication.apply_edition(self.db,current,next(collector.parse_arxiv(self.xml(self.aid))),
                                                   STAMP,self.rules),"current")

    def test_daily_papers_observation_does_not_relabel_unknown_text(self):
        row=self.paper(number=0)
        checks={}
        publication.check_editions(self.db,self.rules,{},checks,fetch=Replies(self.xml(self.aid)).get)
        self.assertEqual(checks["arxiv_index"]["observed"],1)
        self.assertEqual(json.loads(self.db.execute("SELECT payload FROM entries").fetchone()[0]),row)
        self.assertEqual(publication.apply_edition(self.db,row,next(collector.parse_arxiv(self.xml(self.aid))),STAMP,self.rules),"current")
        self.assertEqual(self.db.execute("SELECT detail FROM lifecycle WHERE event='version'").fetchone(),("v2",))

        revision=next(collector.parse_arxiv(self.xml(self.aid)))
        revision.update(arxiv_id=self.aid+"v3",url="https://arxiv.org/abs/"+self.aid+"v3",
                        version_at="2026-12-24T12:00:00Z")
        self.assertEqual(publication.apply_edition(self.db,row,revision,STAMP,self.rules),"advanced")
        current=json.loads(self.db.execute("SELECT payload FROM entries").fetchone()[0])
        self.assertEqual(current["version"],"v3")
        self.assertFalse(current.get("abstract"))

    def test_revisions_reject_unrelated_stale_and_unverified_versions(self):
        row=self.paper()
        item=next(collector.parse_arxiv(self.xml(self.aid)))
        for change in (dict(first_public_at="2026-12-09T13:00:00Z"),dict(doi="10.9999/other"),
                       dict(version_at=self.sent),dict(version_at="2026-12-31T13:00:00Z"),
                       dict(version_at="2026-12-23T13:00:00"),dict(title="A different study"),
                       dict(authors=["Another Author"]),dict(arxiv_id="2612.10102v2"),
                       dict(url="https://example.org/abs/"+self.aid+"v2")):
            self.assertEqual(publication.apply_edition(self.db,row,dict(item,**change),STAMP,self.rules),"review")
        for change in (dict(status="retracted"),dict(doi="10.9999/item"),dict(alerts=["withdrawal"])):
            self.assertFalse(publication.edition_candidate(dict(row,**change)))
        self.assertEqual(self.db.execute("SELECT count(*) FROM entries").fetchone()[0],1)

    def test_revision_slot_handles_partial_results_duplicate_pages_and_cross_runner_retry(self):
        rows=sorted([self.paper(i) for i in range(5)],key=lambda row:row["id"])
        checks={}
        reply=Replies(self.xml(rows[0]["arxiv_id"]))
        publication.check_editions(self.db,self.rules,{},checks,fetch=reply.get,size=2,pages=1)
        state=checks["arxiv_index"]
        self.assertEqual(state["pending"],[rows[1]["id"]])
        self.assertEqual((state["last_id"],state["matched"]),(rows[1]["id"],1))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"material-checks.json"
            ai.write_checked(path,checks)
            saved=collector.material_checks(Path(tmp))
            self.assertEqual(saved,checks)
            for change in (dict(pending=["x"]),dict(observed=5),dict(advanced=-1),dict(extra=1)):
                ai.write_checked(path,{"arxiv_index":dict(state,**change)})
                with self.assertRaises(ValueError):
                    collector.material_checks(Path(tmp))
        reply=Replies(self.xml(rows[1]["arxiv_id"],rows[1]["arxiv_id"]))
        publication.check_editions(self.db,self.rules,{},saved,fetch=reply.get,size=2,pages=1)
        self.assertEqual(reply.calls[0]["query"]["id_list"],rows[1]["arxiv_id"]+","+rows[2]["arxiv_id"])
        self.assertEqual(saved["arxiv_index"]["last_id"],state["last_id"])
        self.assertEqual(saved["arxiv_index"]["errors"],1)
        self.assertEqual(saved["arxiv_index"]["matched"],0)
        self.assertTrue(collector.material_blocked(saved,"arxiv"))

    def test_arxiv_index_honors_shared_server_backoff(self):
        row=self.paper()
        now=datetime.now(timezone.utc)
        reply=Replies(HTTPError("https://example.org",429,"",{"Retry-After":"172800"},None))
        checks={}
        publication.check_editions(self.db,self.rules,{},checks,fetch=reply.get)
        state=checks["arxiv_index"]
        self.assertEqual(state["error"],"throttled")
        self.assertGreaterEqual(news.instant(state["next_retry"]),now+timedelta(seconds=172799))
        self.assertEqual(state["pending"],[row["id"]])
        publication.check_editions(self.db,self.rules,{},checks,fetch=reply.get)
        publication.check_editions(self.db,self.rules,{"arxiv":dict(state,errors={"throttled":1})},{},fetch=reply.get)
        publication.check_editions(self.db,self.rules,{},{"arxiv":state},fetch=reply.get)
        self.assertEqual(len(reply.calls),1)


class ProductionReceipts(unittest.TestCase):
    def test_analysis_is_bound_to_its_source_version(self):
        old=dict(id="paper-A",kind="paper",version="v1",title="Study one",ai={"brief":"Original"},
                 abstract="not public",_excerpt="not public",material={"version":"v1"})
        new=dict(id="paper-A",kind="paper",version="v2",title="Study two")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"readings.json"
            publisher.retain_analysis(path,[old],[new])
            before=path.read_bytes()
            publisher.retain_analysis(path,[old],[new])
            self.assertEqual(path.read_bytes(),before)
            saved,=ai.read_checked(path).values()
            self.assertEqual(saved["ai"],old["ai"])
            self.assertEqual(saved["version"],"v1")
            self.assertNotIn(b"not public",before)

    def test_hourly_sampling_matches_chart_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta=dict(health={},stamp=STAMP)
            times=[(NOW-timedelta(hours=t)).isoformat() for t in [0,1,1.01,24,24.01]]
            self.assertEqual(recovery.sampling(meta,{"news_hours":times},Path(tmp),{}),21)

    def test_cross_month_and_backfill_do_not_fake_polling(self):
        at=NOW.replace(year=2027,month=1,day=1,hour=2)
        prior=(at-timedelta(hours=12)).isoformat()
        state={k:dict(last_success=prior,checked_at=prior,primary_at=prior) for k in health.CORE}
        self.assertEqual(recovery.plan({"health":state},{},at,"11 * * * *")["papers"],"primary")
        for row in state.values():
            row.update(last_success=at.isoformat(),primary_at=at.isoformat())
        state["market"]=dict(last_success=at.isoformat(),ingestion_mode="backfill")
        plan=recovery.plan({"health":state},{"market":dict(kind="news",market=True)},at,"11 * * * *")
        self.assertEqual((plan["market_due"],plan["news"]),(1,"full"))
        self.assertEqual(health.tasks({"market":state["market"]},{},[],{},[],
            {"market":{"kind":"news"}})["news"]["status"],"unknown")

    def test_conference_prefix_collision_is_corrected_on_republication(self):
        from paperfathom import quality,publication
        watch=load_rules()["watchlist"]
        cases=[
            ("International Conference on Computer Vision and Machine Learning (CVML 2026)","CVML"),
            ("International Conference on Computer Vision and Image Computing (CVIC 2026)","CVIC"),
            ("2026 IEEE 3rd International Conference on Computer Vision and Deep Learning (DLCV)","DLCV"),
            ("Proceedings of the 8th ACM International Conference on Multimedia in Asia","MMAsia")]
        for venue,code in cases:
            for stale in (False,True):
                row=dict(status="published",venue=venue,published_at="2026-12-12",
                         verification={"type":"proceedings-article"},id="stable",title_zh="题名")
                if stale:
                    row.update(venue_code="ACM MM" if code=="MMAsia" else "ICCV",track="main",
                               venue_kind="conference",presentation="oral",proceedings="https://example.org")
                for _ in range(2):
                    quality.identify(row,watch)
                    self.assertEqual(row.get("venue_code"),code)
                    publication.resolve(row,watch)
                    self.assertEqual((row["venue_code"],row["publication"],row["venue_year"],row["track"]),
                                     (code,"conference","2026","unknown"))
                    self.assertFalse(row.get("presentation") or row.get("proceedings"))
                    self.assertEqual((row["id"],row["title_zh"]),("stable","题名"))

    def test_unknown_series_are_not_promoted_by_a_shared_title_prefix(self):
        from paperfathom import quality,publication
        watch=load_rules()["watchlist"]
        for venue,code in [
                ("International Conference on Computer Vision and Image Computing (CVIC 2027)",None),
                ("Proceedings of the 9th ACM International Conference on Multimedia in Asia",None),
                ("2025 IEEE/CVF International Conference on Computer Vision (ICCV)","ICCV"),
                ("2025 IEEE/CVF International Conference on Computer Vision Workshops (ICCVW)","ICCV"),
                ("Proceedings of the 34th ACM International Conference on Multimedia","ACM MM")]:
            row=dict(status="published",venue=venue,record_type="proceedings-article")
            quality.identify(row,watch)
            publication.resolve(row,watch)
            self.assertEqual(row.get("venue_code"),code)
            self.assertEqual(row["publication"],"conference")

    def test_multimedia_container_does_not_swallow_adjacent_series(self):
        from paperfathom.quality import identify
        watch=load_rules()["watchlist"]
        for venue,code in [
                ("Proceedings of the ACM Multimedia Systems Conference 2026",None),
                ("Proceedings of the 2026 ACM International Conference on Multimedia Retrieval","ACM ICMR"),
                ("Proceedings of the 34th ACM International Conference on Multimedia","ACM MM")]:
            row=dict(status="published",venue=venue,record_type="proceedings-article")
            identify(row,watch)
            self.assertEqual(row.get("venue_code"),code)

    def test_older_merge_cannot_overwrite_a_newer_verified_receipt(self):
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        audit=dict(source="crossref",query="q",topic="q",start=str(DAY),end=str(DAY),limited=False,
                   status="ok",walk="cursor",calls=[{"status":200}])
        for offset in (0,-1):
            h=dict(crossref={})
            result=dict(audit,returned=7+offset,completed_at=(NOW+timedelta(hours=offset)).isoformat())
            tracker.remember(db,dict(health=h,audits=[result],collected_at=STAMP,batch=str(offset)))
        self.assertEqual(h["crossref"]["receipts"][0]["returned"],7)
        self.assertEqual(h["crossref"]["receipts"][0]["at"],STAMP)

    def test_multiple_topics_are_not_one_coverage_receipt(self):
        db=catalog.connect(":memory:")
        self.addCleanup(db.close)
        def save(index,topic,start,stop,limited=False):
            audit=dict(source="crossref",query=topic,topic=topic,offset=0,start=start,end=stop,limited=limited,
                       status="ok",returned=1,position=1,walk="cursor",calls=[{"status":200}])
            h=dict(crossref={})
            tracker.remember(db,dict(health=h,audits=[audit],collected_at=STAMP,batch=str(index)))
            return h["crossref"]
        yesterday=str(DAY-timedelta(days=1))
        save(1,"a",yesterday,str(DAY))
        self.assertEqual(save(2,"b",yesterday,yesterday)["last_complete"],yesterday)
        self.assertEqual(save(3,"b",str(DAY),str(DAY),True)["last_complete"],yesterday)
        h=save(4,"b",str(DAY),str(DAY))
        self.assertEqual((h["gaps"],h["last_complete"]),(0,str(DAY)))

    def test_explicit_binding_precedes_a_weak_automated_vote(self):
        rows=[report("r","Vision system announced",published_at=STAMP),
              report("s","More evidence for the vision system",published_at=STAMP,backfill=True)]
        policy={"bindings":{k:{"key":"verified-publication"} for k in ("r","s")},
                "semantic":[dict(left="r",right="s",outcome="different",confidence=.5)],"windows":[24]}
        news.group(rows,STAMP,policy)
        self.assertEqual(rows[0]["reports"],["r","s"])
        self.assertEqual(rows[0]["heat_parts"]["24"]["chains"],1)

    def test_hk_treasury_filter_and_official_clock(self):
        link="https://www.info.gov.hk/gia/general/202612/28/P2026122800111.htm"
        client=Replies()
        client.policy["sources"]["hktreasury"]={}
        client.get=lambda name,route: "香港時間15時36分".encode()
        audit=dict(warnings=[])
        payload=json.dumps({"results":[dict(date="28.12.2026",title=t,link=link)
                             for t in ["稅務協定正式生效","財經事務及庫務局局長發言全文"]],
                            "total-count":2,"returned-count":2})
        with patch.object(bulletin,"robot_rules",return_value=(unittest.mock.Mock(can_fetch=lambda *_:True),"")):
            data=list(collector.fiscal_releases(client,"hktreasury",payload,DAY-timedelta(days=4),DAY,audit))
        self.assertEqual([q["published_at"] for q in data],["2026-12-28T07:36:00+00:00"])
        self.assertEqual(audit["channel_size"],2)

    def test_uk_publication_is_never_an_atom_revision(self):
        stamp="2026-12-29T08:12:00+00:00"
        update="2026-12-30T09:14:00+00:00"
        path="/government/news/market-update"
        title="New capital market investment programme"
        url="https://www.gov.uk"+path
        feed=f"""<feed><entry><title>{title}</title><link href="{url}"/><updated>{update}</updated></entry>
         <entry><title>{title}</title><link href="https://outside.invalid/market"/><updated>{update}</updated></entry>
         <entry><title>Other news</title><link href="{url}"/><updated>{update}</updated></entry></feed>"""
        checked=dict(base_path=path,title=title,locale="en",schema_name="news_article",first_published_at=stamp,
                     links=dict(organisations=[dict(base_path="/government/organisations/hm-treasury")]))
        client=Replies()
        client.policy["sources"]["uktreasury"]={}
        with patch.object(bulletin,"robot_rules",return_value=(unittest.mock.Mock(can_fetch=lambda *_:True),"")):
            for changes in [{},{"withdrawn_notice":{"reason":"Correction"}},{"first_published_at":None},
                            {"title":"Different"},{"links":{}},{"details":{"body":"Third-party copyright"}},
                            {"base_path":"/unrelated"},{"first_published_at":"2026-12-30T10:17:00Z"}]:
                client.get=unittest.mock.Mock(return_value=json.dumps(checked|changes).encode())
                audit=dict(warnings=[])
                rows=list(collector.treasury_releases(client,"uktreasury",feed,DAY-timedelta(days=2),audit))
                client.get.assert_called_once_with("uktreasury",route="https://www.gov.uk/api/content"+path)
                if changes:
                    self.assertEqual(rows,[])
                    self.assertEqual(audit["warnings"],["unverified announcement"])
                else:
                    self.assertEqual(rows[0]["published_at"],stamp)
                    self.assertEqual(rows[0]["source_updated_at"],update)
        client.policy["sources"]["uktreasury"]["release_times"]={url:stamp}
        client.get.reset_mock()
        result=list(collector.treasury_releases(client,"uktreasury",feed.replace(update,stamp),DAY-timedelta(days=2),{}))
        self.assertEqual(len(result),1)
        client.get.assert_not_called()

        # A targeted recovery revalidates the release and uses its official
        # content only when the signed organization, path and clock agree.
        detail="The Treasury confirmed a new investment programme and published the funding timetable."
        checked["details"]={"body":"<p>"+detail+"</p>"}
        with patch.object(bulletin,"robot_rules",return_value=(unittest.mock.Mock(can_fetch=lambda *_:True),"")):
            client.get=unittest.mock.Mock(return_value=json.dumps(checked))
            rows=list(collector.treasury_releases(client,"uktreasury",feed.replace(update,stamp),
                      DAY-timedelta(days=2),dict(warnings=[]),targets={url}))
            self.assertEqual(rows[0]["abstract"],detail)
            client.get.assert_called_once()
            self.assertEqual(list(collector.treasury_releases(client,"uktreasury",feed,
                             DAY-timedelta(days=2),dict(warnings=[]),targets=set())),[])
            client.get.assert_called_once()

    def test_unavailable_policy_is_not_a_parse_failure_or_a_zero_result(self):
        link="https://www.stats.gov.cn/sj/zxfb/202612/t20261229_1200.html"
        xml=f"<rss><channel><item><title>居民消费价格</title><link>{link}</link></item></channel></rss>"
        client=Replies(xml,"<not-xml","<html/>")
        spec=load_rules()["sources"]["daily_feeds"]["nbswire"]
        client.policy["sources"]["nbswire"]=spec
        with patch.object(bulletin,"robot_rules",return_value=(None,"robots_http_503")):
            for key,reason in [("policy_failure","robots_http_503"),("parse_failure","invalid_xml"),
                               ("parse_failure","unexpected_channel")]:
                rows,audit=collector.collect(client,"nbswire",DAY-timedelta(days=2),DAY)
                self.assertFalse(rows)
                self.assertEqual(audit["status"],"failed")
                self.assertEqual(audit["error"],"policy_unavailable" if key=="policy_failure" else "parse")
                state={}
                collector.feed_health(client.policy|{"feed_days":30},"nbswire",[audit],STAMP,state)
                self.assertEqual(state[key],reason)

    def test_statistics_time_and_attribution(self):
        link="https://www.stats.gov.cn/sj/zxfb/202612/t20261229_1200.html"
        payload=f"<rss><channel><item><title>居民消费价格</title><link>{link}</link></item></channel></rss>"
        client=Replies()
        client.policy["sources"]["nbswire"]={}
        audit=dict(warnings=[])
        for author,count in [("国家统计局",1),("An unrelated outlet",0)]:
            client.get=lambda name,route: ('<meta name="PubDate" content="2026/12/29 16:20">'
                                       f'<meta name="ContentSource" content="{author}">').encode()
            with patch.object(bulletin,"robot_rules",return_value=(unittest.mock.Mock(can_fetch=lambda *_:True),"")):
                rows=list(collector.national_statistics(client,"nbswire",payload,DAY-timedelta(days=1),DAY,audit))
            self.assertEqual(len(rows),count)
            if count:
                self.assertEqual(rows[0]["published_at"],"2026-12-29T08:20:00+00:00")
        self.assertEqual(audit["excluded_rights"],1)
