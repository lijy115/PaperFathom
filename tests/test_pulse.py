"""Offline regression fixtures, kept separate from real observations."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from paperfathom import pulse as p
from paperfathom.static import NAV, AUX, route
from paperfathom.ai import write_checked


class Community(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f=Path(self.tmp.name)/"pulse.json"
        self.start=1800000000
        self.repo=dict(title="sample/vision",url="https://github.com/sample/vision",
                       platform="GitHub",kind="repo",counts=[4,2],created=p.iso(self.start))
        self.hn=p.hn_item(dict(type="story",id=77,title="A new computer vision tool",
                               url=self.repo["url"],time=self.start,score=230,descendants=11))
        self.items={}

    def project(self,rows=()):
        write_checked(self.f,dict(samples=self.items,health={}))
        return p.project(self.f,rows)["events"]

    def test_initial_and_missing(self):
        self.assertFalse(self.project())
        p.observe(self.items,self.repo,self.start)
        x=self.project()[0]
        self.assertIsNone(x["parts"]["growth"])
        self.assertTrue(all(v is None for v in x["items"][0]["growth"].values()))

    def test_growth_and_missing_history(self):
        for day in (0,23,29,30):
            p.observe(self.items,dict(self.repo,counts=[4+day,2]),self.start+day*86400)
        x=self.project()[0]
        for d,obs in x["items"][0]["growth"].items():
            self.assertEqual(obs["delta"],[int(d),0])
        self.assertIsNone(p.change([[self.start,2,0],[self.start+300,8,0]],1))

    def test_repeated_samples_and_release(self):
        for i in (0,0,2,4):
            p.observe(self.items,dict(self.repo,counts=[4+i,2],release=str(i)),self.start+3600*i)
        self.assertEqual(len(self.items),1)
        self.assertEqual(len(next(iter(self.items.values()))["history"]),3)
        self.assertTrue(self.project()[0]["items"][0]["rising"])

    def test_shared_event_and_identity(self):
        p.observe(self.items,self.hn,self.start)
        uid=self.project()[0]["id"]
        p.observe(self.items,self.repo,self.start)
        p.observe(self.items,self.hn,self.start)
        events=self.project([dict(kind="news",url=self.repo["url"],id="report",event="versioned"),
                             dict(kind="paper",id="p",repository=self.repo["url"])])
        self.assertEqual(len(events),1)
        x=events[0]
        self.assertEqual((x["id"],x["event"],x["papers"],len(x["platforms"])),(uid,"versioned",["p"],2))
        self.assertEqual(route("trending/"+uid),"trending/"+uid+"/")

    def test_unknown_and_scale(self):
        self.assertIsNone(p.scale("GitHub",[None,None]))
        self.assertGreater(p.scale("Hacker News",[100,100]),p.scale("GitHub",[100,100]))
        self.assertEqual(p.scale("GitHub",[1000000,1000000]),20)
        self.assertEqual(p.scale("GitHub",[-1,0],True),0)

    def test_news_and_topic_boundaries(self):
        self.assertIn("媒体报道",p.industry("世界模型突破，机器人动作规划","quantum",True))
        self.assertIsNone(p.industry("Cloud AI customer story about financial management","aws"))
        self.assertIsNone(p.industry("机器人培训班限时报名","ithome"))
        self.assertIn("开源项目",p.industry("v2.3.4","vllm",False,True))
        self.assertIn("工业智能",p.industry("Digital twins for factory automation","nvidia"))
        self.assertIn("媒体报道",p.industry("Robot motion planning","spectrum"))
        self.assertIsNone(p.industry("Holiday gift guide for AI","aws"))
        self.assertIn("H11",p.classify("medical image models"))
        self.assertIn("H12",p.classify("remote sensing"))
        self.assertIsNone(p.hn_item(dict(type="comment",title="AI")))

    def test_hub_private_and_missing_counter(self):
        rows=list(p.hub("models",False,lambda _: [{"private":True},dict(id="org/model",likes=3,
                createdAt=p.iso(self.start),tags=["license:mit","arxiv:1234.12345"])]))
        self.assertEqual(len(rows),1)
        p.observe(self.items,rows[0],self.start)
        self.assertEqual(self.project()[0]["items"][0]["counts"],[3,None])

    def test_no_arbitrary_fields_or_protocol(self):
        for values in [dict(url="javascript:void(0)"),dict(secret="private"),dict(counts=[-1,2]),
                       dict(url="https://example.org/a?private=1"),dict(url="https://example.org/<script>")]:
            with self.assertRaises(ValueError):
                p.observe(self.items,dict(self.repo,**values),self.start)
        with self.assertRaises(ValueError):
            route("trending/../news")

    def test_persist_and_tamper(self):
        p.observe(self.items,self.repo,self.start)
        self.project()
        self.f.write_text(self.f.read_text().replace("sample","changed"))
        with self.assertRaises(ValueError):
            p.project(self.f,[])

    def test_failure_and_intervals(self):
        p.observe(self.items,self.repo,self.start)
        self.project()
        config=p.load_rules()["sources"]["community"]
        self.assertTrue(config["x_pending"] and config["reddit_pending"])
        with patch.object(p,"github",side_effect=lambda *a:iter(())) as gh, patch.object(p,"hub",return_value=[]), patch.object(p,"stories",return_value=[]):
            p.refresh(self.f,config,self.start//3600)
            p.refresh(self.f,config,self.start//3600+1)
            self.assertEqual(gh.call_count,3)
        with patch.object(p,"stories",side_effect=OSError):
            p.refresh(self.f,config,self.start//3600+2)
        self.assertEqual(len(p.project(self.f,[])["events"]),1)
        self.assertEqual(p.read_checked(self.f)["health"]["hn-new"]["status"],"failed")

    def test_brand_schedule_and_sections(self):
        self.assertEqual(list(NAV),["","daily","news","trending","papers","code","saved"])
        self.assertEqual(list(NAV.values()),["总览","今日日报","热点新闻","实时快讯","学术论文","开源资源","我的收藏"])
        self.assertEqual(list(AUX),["mail","thanks","feedback"])
        y=(p.ROOT/".github/workflows/refresh.yml").read_text("utf8")
        self.assertIn("17 22 * * *",y)
        self.assertIn("cron: '11 * * * *'",y)
        self.assertIn("cron: '41 * * * *'",y)
        self.assertIn("PF_NEWS_LIGHT:",y)
        self.assertIn("paperfathom.bulletin evidence",y)
        self.assertNotIn("github.event_name == 'schedule' ||",y)
        self.assertIn("python -m paperfathom.pulse",y)
        for f in ("web/app.js","web/index.html","paperfathom/static.py","paperfathom/digest.py"):
            self.assertNotIn("研海",(p.ROOT/f).read_text("utf8"))
        self.assertNotRegex((p.ROOT/"README.md").read_text("utf8"),"[一-鿿]")
