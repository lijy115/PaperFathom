import json
import shutil
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from paperfathom.catalog import connect
from paperfathom.classifier import ROOT, load_rules
from paperfathom.digest import issue, feed, local
from paperfathom.pipeline import run
from paperfathom.publisher import encode, link, publish, restore, read_archive
from paperfathom.reviewer import academic
from test_pipeline import fixture


class Publish(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ("rules", "web"):
            shutil.copytree(ROOT/folder,self.root/folder)
        shutil.copyfile(ROOT/"VERSION",self.root/"VERSION")

    def test_archive_roundtrip(self):
        run(root=self.root,fetch=fixture)
        publish(self.root,True)
        path = self.root/"data"/"public"
        before = read_archive(path)
        with self.assertRaises(ValueError):
            restore(self.root)
        (self.root/"data"/"paperfathom.sqlite3").rename(self.root/"original")
        restore(self.root)
        publish(self.root,True)
        self.assertEqual(read_archive(path),before)
        catalog = json.loads((self.root/"site"/"catalog.json").read_bytes())
        self.assertEqual(len(catalog["issues"]),1)
        self.assertFalse(any("abstract" in x or "observations" in x for x in catalog["rows"]))
        self.assertEqual(len(ET.parse(self.root/"site"/"rss.xml").findall("channel/item")),1)
        (path/"issues.json").write_text("[]")
        with self.assertRaisesRegex(ValueError,"checksum"):
            read_archive(path)

    def test_news_only_retains_papers(self):
        _, previous=run(root=self.root,fetch=fixture)
        publish(self.root,True)
        def feed_only(args):
            if args[0] in ("msr","hf_blog"):
                return fixture(args)
            return [(None,[],dict(source=args[0],start="2026-01-01",end="2026-01-02",
                                  query=None,calls=[],warnings=[],limited=False,status="ok",returned=0))]
        _, news=run(root=self.root,fetch=feed_only,news_only=True)
        from paperfathom.classifier import load_rules
        feeds=load_rules(self.root)["sources"]
        expected={k for group in ("sources","daily_feeds","extensions") for k,v in feeds[group].items()
                  if v["kind"]=="news" and v.get("enabled",True)}
        self.assertEqual(set(news["health"]),expected)
        self.assertGreaterEqual(set(news["health"]),{"msr","hf_blog","nasa","google","deepmind",
                                              "openai","spectrum","nvidia","aws","github_blog","mit","pytorch",
                                              "techcrunch","verge","wired","ars","unite","mitreview","tom","sth","amd","appleml",
                                              "amazon","berkeley","robotics","phys","techx","quantum","ithome","leiphone","science","aiblog",
                                              "silicon","sci","radiology","spacenews","eos","huggingfacepapers","torchrel","vllm","cvlib"})
        self.assertNotIn("arxiv",news["health"])
        publish(self.root,True)
        rows,_,coverage=read_archive(self.root/"data"/"public")
        self.assertEqual(len(rows),3)
        self.assertEqual(coverage["meta"]["health"]["arxiv"]["checked_at"],previous["collected_at"])

    def test_separate_recovery(self):
        from paperfathom.pipeline import snapshot, recover
        run(root=self.root,fetch=fixture)
        name,count = snapshot(self.root)
        self.assertEqual(count,3)
        key = name.split("/")[-1]
        copy = self.root/recover(key,self.root)
        self.assertEqual(copy.read_bytes(),(self.root/name/"paperfathom.sqlite3").read_bytes())
        with self.assertRaises(FileExistsError):
            recover(key,self.root)
        with self.assertRaises(ValueError):
            recover("../",self.root)

    def test_prevent_unapproved_public_data(self):
        from paperfathom.publisher import validate_rows
        raw=dict(id="paper-"+"b"*24,kind="paper",url="https://example.org/")
        for patch in [{"abstract":"private"},{"evidence":"E1","grade":"S"},{"repo_info":{"email":"no"}}]:
            with self.assertRaises(ValueError):
                validate_rows([{**raw,**patch}])

    def test_issue_revisions(self):
        db = connect(":memory:")
        self.addCleanup(db.close)
        x = dict(added="2026-01-02",date="2026-01-02",kind="news",id="n",title="News")
        stamp="2026-01-01T17:00:00+00:00"
        self.assertEqual(local(stamp),"2026-01-02")
        for title in ("a","a","b"):
            x["title"]=title
            issue(db,[x],stamp)
        issue(db,[x],"2026-01-02T19:00:00+00:00")
        issues = [json.loads(p) for p, in db.execute("select payload from issues")]
        self.assertEqual([(v["number"],v["revision"]) for v in issues],[(1,1),(1,2)])
        guids = [ET.fromstring(feed([v],{"n":x})).findtext("channel/item/guid") for v in issues]
        self.assertEqual(len(set(guids)),1)

    def test_safety(self):
        self.assertIsNone(link("javascript:void(0)"))
        self.assertIsNone(link("https://github.com/user/repo?private=yes"))
        with self.assertRaises(ValueError):
            encode("reader"+chr(64)+"example.org")

    def test_evidence(self):
        review = dict.fromkeys("PIEGT",5)
        rules = load_rules()
        self.assertEqual(academic("E2",[review]*2,rules),(100,"S"))
        self.assertEqual(academic("E2",[review],rules),(None,"U"))
        for evidence in ["E0","E1"]:
            self.assertEqual(academic(evidence,[review]*2,rules),(None,"U"))

    def test_plan_integrity(self):
        import re
        text=(ROOT/"paper_fathom_plan.md").read_text("utf8")
        self.assertEqual(len(re.findall(r"(?m)^## \d{2}　", text)),15)
        self.assertEqual(len(re.findall(r"(?m)^## Appendix [A-D]　",text)),4)
        self.assertEqual(re.findall(r"(?m)^\| (D\d\d) ",text),[f"D{i:02}" for i in range(1,41)])
        self.assertLessEqual(set(re.findall(r"\]\(#([^)]+)\)",text)),set(re.findall(r'<a id="([^"]+)"',text)))
