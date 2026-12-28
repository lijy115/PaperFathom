import json
import unittest
from paperfathom.catalog import connect
from paperfathom.classifier import load_rules, classify
from paperfathom.news import group, attention
from paperfathom.resources import refresh
from paperfathom.reviewer import annotate


class EventTests(unittest.TestCase):
    def test_d27(self):
        self.assertEqual(attention(12,24,2,1),70)
        self.assertIsNone(attention(25,24,2,1))
        self.assertIsNone(attention(12,24,2,1,0))

    def test_archive_attention_and_window(self):
        items=[dict(id="a",url="https://example.org/a",published_at="2026-01-01T00:00:00Z")]
        for stamp in ("2026-01-02T00:00:00Z","2026-01-04T02:00:00Z"):
            group(items,stamp,load_rules()["scoring"]["event_attention"])
        self.assertEqual(len(items[0]["heat_history"]),2)
        self.assertIsNone(items[0]["heat"]["72"])
        self.assertGreater(items[0]["heat"]["720"],20)
        self.assertNotIn("grade",items[0])

    def test_story_identity_and_review(self):
        clock="2026-01-02T14:00:00Z"
        sample=[dict(id=str(i),url="https://m"+str(i)+".example.org/launch",
                 published_at="2026-01-02T10:00:00Z",title=s) for i,s in enumerate([
                 "Introducing Gemini 3.2","谷歌发布Gemini 3.2","Introducing Gemini 3.3",
                 "Official release of the new vision framework on Linux",
                 "Official release of the new vision framework on Linux"])]
        scheme=load_rules()["scoring"]["event_attention"]
        group(sample,clock,scheme)
        self.assertEqual(sample[0]["reports"],["0","1"])
        self.assertNotEqual(sample[0]["event"],sample[2]["event"])
        self.assertEqual(sample[4]["attribution"]["copy"],"3")
        self.assertEqual(sample[4]["chains"],1)
        self.assertEqual(len(sample[0]["heat"]),7)
        self.assertGreater(sample[0]["heat"]["24"],sample[2]["heat"]["24"])
        self.assertEqual(sample[0]["advances"],[])
        self.assertEqual(len(sample[0]["samples"]),1)
        original=sample[0]["event"]
        group(sample,clock,dict(scheme,bindings={"1":{"key":"separate"}}))
        self.assertEqual(sample[0]["reports"],["0"])
        group(sample,clock,scheme)
        self.assertEqual(sample[0]["event"],original)
        self.assertEqual(len(sample[0]["samples"]),1)

    def test_shared_origin(self):
        rows=[dict(id=str(i),url="https://example.org/"+str(i),origin="A",event_key="B",
                   published_at="2026-01-01T12:00:00Z") for i in range(3)]
        group(rows,"2026-01-01T20:00:00Z")
        self.assertEqual(rows[0]["chains"],1)
        self.assertEqual(len(set(x["event"] for x in rows)),1)
        rows[-1]["disputed"]=True
        group(rows,"2026-01-01T20:00:00Z")
        self.assertIsNone(rows[0]["heat"]["24"])

    def test_later_notice_in_history(self):
        from paperfathom.digest import feed
        stamp="2026-01-02T00:00:00+00:00"
        lead=dict(id="a",title="Introducing Gemini 3",url="https://example.org/a",published_at=stamp)
        other=dict(lead,id="b",title="Introducing Gemini 3.1")
        note=dict(lead,id="c",url="https://example.org/c",title="Correction to Gemini 3",published_at="2026-01-02T02:00:00Z")
        independent=dict(lead,id="d",url="https://elsewhere.org/d",title="Introducing Gemini 4")
        records=[lead,other,note,independent,dict(note,id="e",title="Correction to Gemini 4")]
        group(records,"2026-01-02T04:00:00Z")
        self.assertEqual(lead["event_notice"],"c")
        self.assertNotEqual(note["event"],lead["event"])
        self.assertIsNone(lead["heat"]["24"])
        for r in (other,independent):
            self.assertNotIn("event_notice",r)
        old=dict(day="2026-01-02",published=stamp,number=1,revision=1,groups={"news":["a"]},
                 briefs={"a":{"text":"旧结论"}})
        rss=feed([old],{"a":lead}).decode()
        self.assertIn("更正或撤回提示",rss)
        self.assertNotIn("旧结论",rss)
        self.assertEqual(old["briefs"]["a"]["text"],"旧结论")

    def test_technical_correction_is_not_notice(self):
        item=dict(id="id",url="https://example.org/a",published_at="2026-01-01T12:00:00Z",
                  title="Color correction for image generation with Gemma 3")
        group([item],"2026-01-01T20:00:00Z")
        self.assertIsNotNone(item["heat"]["24"])
        self.assertNotIn("event_notice",item)

    def test_story_history_and_limits(self):
        r=dict(id="a",url="https://example.org/one",published_at="2026-01-01T00:00:00Z")
        policy=load_rules()["scoring"]["event_attention"]
        group([r],"2026-01-01T02:00:00Z",policy)
        group([r],"2026-01-01T12:00:00Z",policy)
        self.assertEqual(len(r["samples"]),2)
        self.assertLessEqual(r["heat"]["72"],40)
        self.assertIsNone(r["heat"]["6"])
        self.assertGreater(r["samples"][0][1],r["samples"][1][1])

    def test_outbound_sources(self):
        from paperfathom.publisher import validate_rows
        rules=load_rules()["scoring"]["event_attention"]
        key=next(iter(rules["outbound"]))
        item=dict(id=key,url="https://example.org/post",published_at="2026-12-26T08:00:00Z",kind="news")
        group([item],"2026-12-27T00:00:00Z",rules)
        self.assertEqual(item["attribution"]["cited"],rules["outbound"][key])
        self.assertEqual(item["reports"],[key])
        for url in ["javascript:alert(1)","https://arxiv.org.example.com/abs/2603.28069",
                    "https://github.com/../repo","https://huggingface.co/org/name?token=x"]:
            item["attribution"]["cited"]=[url]
            with self.assertRaisesRegex(ValueError,"research citation"):
                validate_rows([item])

    def test_issue_privacy(self):
        from paperfathom.publisher import public_board
        sample=[dict(number=6,state="open",comments=0,created_at="2026-12-28",category="untrusted text",user="hidden")]
        result=public_board(json.dumps(sample))
        self.assertNotIn("hidden",str(result))
        self.assertNotIn("untrusted",str(result))
        self.assertEqual(result[0]["category"],9)
        self.assertIsNone(public_board("invalid"))
        self.assertEqual(public_board("[]"),[])

    def test_event_cache(self):
        from paperfathom.ai import request_for
        r=dict(id="r",kind="news",title="New model report")
        ev=dict(identity="story",reports=["New model report","Other title"],steps=[])
        first=request_for(r,event=ev)
        self.assertEqual(first["key"],request_for(r,event=ev)["key"])
        self.assertNotEqual(first["key"],request_for(r,event=dict(ev,steps=["update"]))["key"])
        self.assertFalse(first["full"])

    def test_resource_lookup(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        for i,url in enumerate(["https://github.com/example/project","https://example.org/repo"]):
            db.execute("INSERT INTO entries VALUES(?,?,?,?,?)",(str(i),"paper","d","d",json.dumps({"repository":url})))
        seen=[]
        def fetch(slug):
            seen.append(slug)
            return dict(license="MIT")
        self.assertEqual(refresh(db,fetch,pause=lambda _:None)["checked"],1)
        self.assertEqual(seen,["example/project"])

    def label(self,title,abstract=""):
        raw=dict(title=title,abstract=abstract,evidence="E1")
        rules=load_rules()
        raw.update(classify(raw,rules))
        row=dict(raw)
        annotate(raw,row,rules)
        return row

    def test_disambiguation(self):
        self.assertNotIn("B03",self.label("Medical hyperspectral microscopy")["domains"])
        self.assertNotIn("A04",self.label("A vision of foundation models in finance")["directions"])
        self.assertNotIn("CLIP",self.label("A video clip")["models"])
        self.assertNotIn("A03",self.label("Learning behavior","a world model of politics")["directions"])
        self.assertFalse(self.label("Noise robust learning","medical image segmentation")["focus"])
        self.assertEqual(self.label("Retraction notice for computer vision")["status"],"notice")
