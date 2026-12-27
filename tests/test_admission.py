"""Scope labels in reference.tsv were assigned by a separate title read before calibration."""
import hashlib
import json
import unittest
from datetime import date
from unittest.mock import Mock

from paperfathom import ai, quality
from paperfathom.classifier import ROOT, load_rules, classify
from paperfathom.collector import proceedings,paper_page
from paperfathom.pipeline import target_windows
from paperfathom.publisher import read_archive


def compare(rows,extended=False):
    by={r["id"]:r for r in rows}
    totals={}
    for line in ((ROOT/"tests/reference.tsv").read_text("utf8").splitlines()+
                 ((ROOT/"tests/blind.tsv").read_text("utf8").splitlines() if extended else [])):
        uid,label,venue,split=line.split()
        r=by[uid]
        def count(metric,ok):
            pair=totals.setdefault(split+"_"+metric,[0,0])
            pair[0]+=int(ok)
            pair[1]+=1
        if label=="core":
            count("indexed",quality.formal(r))
            count("retained",r["level"]>=1)
        if label=="outside":
            count("outside",not quality.formal(r))
        if label=="notice":
            count("notice",r["quality"]["state"]=="NOTICE")
        if label!="unclear" and r["level"]>=3:
            count("picks",label=="core")
        if venue!="-":
            count("proceedings",r.get("status")=="published" and
                  (r.get("track")=="findings" if venue=="findings" else r.get("venue_code")==venue.replace("_"," ")))
    return totals


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules=load_rules()

    def paper(self,title,evidence="E1"):
        row=dict(id="paper-"+"a"*24,kind="paper",title=title,level=2,directions=[],topics=[],domains=[],
                 grade="U",date="2026-12-26",evidence=evidence,sources=["crossref"],doi="10.9999/example",
                 status="published",url="https://example.org/paper")
        return row

    def decide(self,r,model=None):
        return quality.assess(r,self.rules,"2026-12-27",quality.prior(r),model)

    def test_replay_uses_final_rubric(self):
        from paperfathom.publisher import rate_paper
        from paperfathom.reviewer import assessment
        r=self.paper("World model for visual navigation in dynamic scenes")
        r.update(clues={"model":"world model"},focus=True,facets={},directions=["A01"])
        old=quality.prior(r)
        rate_paper(r,self.rules,"2026-12-27",old,{})
        self.assertEqual(r["assessment"],assessment(r,self.rules["scoring"]))
        initial=json.dumps(r,sort_keys=True)
        rate_paper(r,self.rules,"2026-12-27",old,{})
        self.assertEqual(initial,json.dumps(r,sort_keys=True))
        health={"paper":{"statuses":{"ok":1,"failed":1}}}
        self.assertEqual(quality.report([r],health,0)["partial_failures"],["paper"])

    def test_confounds(self):
        for title in ("Our vision for hospital management","Mean absolute error of clip duration",
                      "Philosophy of world models","Multimodal sensor fusion","SAM as a clinical abbreviation"):
            r=self.paper(title)
            self.decide(r)
            self.assertFalse(quality.formal(r))
            self.assertNotIn("B01",r["domains"])
        r=self.paper("Aerial hyperspectral classification with Indian Pines")
        self.decide(r)
        self.assertIn("B03",r["domains"])
        for title in ("Hyperspectral honey classification","Computer vision attendance system",
                      "Remote rehabilitation monitoring with a vision transformer"):
            r=self.paper(title)
            self.assertEqual(self.decide(r)["level"],0)
            self.assertEqual(r["domains"],["B04"])

    def test_track_is_independent(self):
        for track in ("findings","workshop","challenge","industry","dataset","short","demo"):
            r=dict(venue="CVPR 2026 "+track+" oral",status="unknown")
            quality.identify(r,self.rules["watchlist"])
            self.assertEqual((r["track"],r["presentation"],r["status"]),(track,"oral","unknown"))
        r={"venue":"Proceedings of the 34th ACM International Conference on Multimedia","date":"2026"}
        quality.identify(r,self.rules["watchlist"])
        self.assertEqual((r["venue_code"],r["track"]),("ACM MM","unknown"))

    def test_reading_constraints(self):
        r=self.paper("Visual token compression for multimodal large language models")
        r["ai"]=dict(method="方法",experiments="实验",contribution="贡献",basis="abstract",reason="依据",findings="发现")
        m=dict(scope="core",axis="A09",contribution="method",confidence="high",advice="track")
        self.assertEqual(self.decide(r,m)["level"],3)
        independent=dict(m,basis="abstract",routine="no",model=ai.SECOND)
        self.assertEqual(quality.assess(r,self.rules,"2026-12-27",quality.prior(r),m,independent)["level"],4)
        other=dict(independent,advice="skip")
        self.assertLess(quality.assess(r,self.rules,"2026-12-27",quality.prior(r),m,other)["level"],3)
        self.assertNotEqual(ai.scope_key(r),ai.scope_key(r,True))
        self.assertLess(self.decide(dict(r,grade="C"),m)["level"],4)
        self.assertLess(self.decide(dict(r,grade="D"),m)["level"],3)
        self.assertEqual(self.decide(dict(r,evidence="E0"),m)["level"],1)
        self.assertEqual(self.decide(dict(r,status="notice"),m)["state"],"NOTICE")
        self.assertEqual(self.decide(dict(r,alerts=[1]),m)["level"],0)

    def test_independent_q(self):
        r=self.paper("Method","E2")
        r["study"]={"fingerprint":"valid"}
        policy=self.rules["scoring"]
        dims=policy["quality"]["Q"]
        a=dict(fingerprint="valid",reviewer="a",verified=True,scores=dict.fromkeys(dims,3),evidence=dict.fromkeys(dims,"anchor"))
        b=dict(a,reviewer="b")
        self.assertEqual(quality.evaluate_q(r,[a,b],policy)["score"],60)
        for pair in ([a,a],[a,dict(b,scores=dict.fromkeys(dims,5))],[a,dict(b,evidence={})]):
            self.assertEqual(quality.evaluate_q(r,pair,policy)["grade"],"U")

    def test_cache_and_bounds(self):
        r=self.paper("Vision-language alignment")
        job=ai.scope_job([r])
        obj={k:v.split()[0] for k,v in ai.SCOPE.items()}
        self.assertEqual(ai.parse_scope({"p0":obj},job)["p0"],obj)
        self.assertNotEqual(ai.scope_key(r),ai.scope_key(dict(r,version="v2")))
        with self.assertRaises(ValueError):
            ai.parse_scope({"p0":dict(obj,basis="abstract")},job)
        with self.assertRaises(ValueError):
            ai.parse_scope({"p0":dict(obj,advice="9")},job)

    def test_source_modes(self):
        self.assertEqual(proceedings("pmlr",'<p class="title">A &amp; B</p>'),["A & B"])
        self.assertEqual(proceedings("acl",'<strong><a class=align-middle href=/2025.acl-long.8/>Vision</a></strong>'),["Vision"])
        with self.assertRaises(ValueError):
            proceedings("cvf","unavailable")
        c=Mock()
        c.get.return_value=b'{"message":{"total-results":0,"items":[]}}'
        day=date(2026,12,27)
        for _,query,l,h in target_windows(self.rules,day):
            paper_page(c,"crossref",query,l,h,20,0)
            params=c.get.call_args.args[1]
            self.assertTrue("issn:" in params["filter"] or "query.container-title" in params)
        self.assertNotIn("B01",classify({"title":"Visual study"},self.rules)["domains"])

    def test_seven_dimension_schema(self):
        row=self.paper("Review")
        text={"1":"A detailed method with a comparison of training splits and limitations."}
        for model in ai.REVIEWERS:
            request=json.loads(ai.review_job(row,text,model,True)["raw"])
            fields=request["text"]["format"]["schema"]["required"]
            self.assertEqual(set(fields),set(ai.SEVEN)|{"gap","sufficient"})
            self.assertFalse(request["store"])
            self.assertNotIn("tools",request)
            self.assertEqual(ai.reserve([],"qreview","2026-12-27")["open"],0)

    def test_targeted_audit(self):
        from paperfathom.pipeline import screen,summarize
        row=dict(title="Medical image segmentation with visual representation learning",type="book-chapter",
                 venue="Medical Image Computing and Computer Assisted Intervention – MICCAI 2026",source="crossref")
        audits,items,mentions=screen([("target/MICCAI/2026",[row],dict(source="crossref",returned=1))],self.rules)
        self.assertEqual(len(items),1)
        self.assertEqual(mentions[0,items[0][1]],1)
        topics,_=summarize(self.rules,audits,[],[],[],mentions)
        self.assertEqual(sum(t["kept"] for t in topics),1)

    def test_separate_samples(self):
        seen=set()
        for name,count in (("reference",173),("blind",132)):
            labels=(ROOT/("tests/"+name+".tsv")).read_text("utf8").splitlines()
            self.assertEqual(len(labels),count)
            for line in labels:
                uid,label,venue,split=line.split()
                self.assertNotIn(uid,seen)
                seen.add(uid)
        self.assertEqual(len(seen),305)

    def test_missing_coverage(self):
        r=self.paper("Visual token compression for multimodal large language models")
        m=dict(scope="core",axis="A09",contribution="method",confidence="high",advice="track")
        v=self.decide(r,m)
        self.assertLess(v["P"],75)
        self.assertIn("follow",v["shelves"])
        self.assertNotIn("academic",v["shelves"])
        self.assertEqual(self.decide(dict(r,status="notice"),m)["shelves"],[])

    def test_fixed_reference(self):
        lines=(ROOT/"tests/reference.tsv").read_text("utf8").splitlines()
        self.assertEqual(len({x.split()[0] for x in lines}),173)

    @unittest.skipUnless((ROOT/"data/base12").is_dir(),"private baseline copy")
    def test_historical_receipts(self):
        folder=ROOT/"data/base12"
        rows,issues,_=read_archive(folder)
        self.assertEqual(hashlib.sha256((folder/"2026-12.jsonl").read_bytes()).hexdigest(),
                         "bdf21292ec1543b28cab404828749a3afcb177c39a8c4a9c20af7eae2c988528")
        self.assertEqual(len(issues),25)
        self.assertEqual(sum(x["kind"]=="news" for x in rows),30)
        self.assertEqual(sum(x.get("baseline",False) for x in rows),612)
        receipts=ai.read_checked(ROOT/"data/verification.json")
        for x in rows:
            if x["kind"]!="paper":
                continue
            quality.official(x,receipts.get(x["id"]))
            quality.identify(x,self.rules["watchlist"])
            self.decide(x)
            if x["id"][6:10] in ("83cd","9847","f2df","959c","5017","6dc3"):
                self.assertEqual(x["domains"],["B04"])
                self.assertEqual(x["level"],0)
            if x["id"]=="paper-989d1bdaa0c7463e6cd8cb66":
                self.assertEqual((x["grade"],x["assessment"]["academic"]),("D",52))
                self.assertLess(x["level"],3)
        result=compare(rows)
        for key,(n,total) in result.items():
            if key.endswith(("proceedings","notice")):
                self.assertEqual(n,total)
