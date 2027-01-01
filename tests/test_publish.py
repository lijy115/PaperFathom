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

    def test_live_check_retries_transient_or_stale_paths_and_rejects_a_torn_release(self):
        import hashlib, io, os, textwrap
        from unittest.mock import patch
        from urllib.parse import urlsplit
        from contextlib import redirect_stdout
        run(root=self.root,fetch=fixture)
        publish(self.root,True)
        site=self.root/"site"
        workflow=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        code=textwrap.dedent(workflow.split("Verify the live catalog matches this run",1)[1]
                             .split("python - <<'PY'",1)[1].split("\n          PY",1)[0])
        env=dict(GITHUB_RUN_ID="42",GITHUB_RUN_ATTEMPT="2",BOARD="",WIDGET="",
                 EXPECTED=json.loads((site/"start.json").read_bytes())["meta"]["stamp"],
                 CHECKSUM=hashlib.sha256((site/"catalog.json").read_bytes()).hexdigest())
        def check(fail):
            visits=[]
            def fetch(url,timeout):
                path=urlsplit(url)
                self.assertTrue(path.path.startswith("/PaperFathom/"))
                item=path.path.removeprefix("/PaperFathom/")
                if item=="catalog.json":
                    visits.append(path.query)
                if len(visits)==1 and item=="catalog.json":
                    return io.BytesIO(b"old catalog")
                if item=="daily/":
                    if len(visits)==2:
                        raise TimeoutError("internal diagnostic detail")
                    if fail or len(visits)==3:
                        return io.BytesIO(b"<h1>stale revision</h1>")
                file=site/item
                return io.BytesIO((file/"index.html" if file.is_dir() else file).read_bytes())
            log=io.StringIO()
            with patch.dict(os.environ,env),patch("time.sleep"),patch("urllib.request.urlopen",fetch),redirect_stdout(log):
                if fail:
                    with self.assertRaisesRegex(SystemExit,"did not pass verification"):
                        exec(code,{})
                else:
                    exec(code,{})
            self.assertIn("daily TimeoutError",log.getvalue())
            self.assertNotIn("internal diagnostic detail",log.getvalue())
            self.assertEqual(len(visits),5 if fail else 4)
            self.assertEqual(len(set(visits)),len(visits))
        check(False)
        check(True)

    def test_issue_parts_restore_latest_and_verify_inventory(self):
        from unittest.mock import patch
        from paperfathom.publisher import archive, issue_parts
        run(root=self.root,fetch=fixture)
        folder=self.root/"data"/"public"
        publish(self.root,True,checkpoint=True)
        rows,original,coverage=read_archive(folder)
        history=[dict(original[0],revision=i) for i in range(1,7)]
        self.assertEqual(dict(issue_parts([])),{"issues.json":encode([])})
        self.assertEqual(dict(issue_parts(history)),{"issues.json":encode(history)})
        ceiling=len(encode(history[:2]))
        def save(items):
            archive(folder,rows,items,coverage["checkpoints"],coverage["meta"])
        with patch("paperfathom.publisher.ISSUE_BYTES",ceiling):
            save(history[:4])
            older=(folder/"issues_part0001.json").read_bytes()
            save(history)
            self.assertEqual((folder/"issues_part0001.json").read_bytes(),older)
            self.assertEqual(json.loads((folder/"issues.json").read_bytes()),history[-2:])
            self.assertTrue(all(f.stat().st_size<=ceiling for f in folder.glob("issues*.json")))
            self.assertEqual(read_archive(folder),(rows,history,coverage))
        # A larger allowance cannot orphan an already published part.
        save(history)
        self.assertEqual(read_archive(folder),(rows,history,coverage))
        first=folder/"issues_part0001.json"
        first.write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError,"checksum"):
            read_archive(folder)
        save(history)
        manifest=folder/"manifest.json"
        header=json.loads(manifest.read_bytes())
        header["issue_count"]-=1
        manifest.write_bytes(encode(header))
        with self.assertRaisesRegex(ValueError,"volume count"):
            read_archive(folder)
        del header["files"][first.name]
        manifest.write_bytes(encode(header))
        with self.assertRaisesRegex(ValueError,"volume inventory"):
            read_archive(folder)
        first.rename(folder/"invalid")
        with self.assertRaisesRegex(ValueError,"volume order"):
            read_archive(folder)

    def test_issue_parts_reject_oversize_and_reordering(self):
        from unittest.mock import patch
        from paperfathom.publisher import issue_parts, joined_issues
        items=[{"day":"2026-12-31","revision":i,"text":"双语报道"} for i in (1,2)]
        with patch("paperfathom.publisher.ISSUE_BYTES",len(encode(items[:1]))-1):
            with self.assertRaisesRegex(ValueError,"oversized issue revision"):
                list(issue_parts(items))
        with self.assertRaisesRegex(ValueError,"missing issue volume"):
            list(issue_parts(items,3))
        with self.assertRaisesRegex(ValueError,"revision order"):
            joined_issues(self.root,{"issues.json":items[::-1]},{"issue_count":2})

    def test_monthly_parts_restore_and_protect_against_missing_shards(self):
        from unittest.mock import patch
        run(root=self.root,fetch=fixture)
        folder=self.root/"data"/"public"
        publish(self.root,True,checkpoint=True)
        expected=read_archive(folder)
        ceiling=max(len(encode(row)) for row in expected[0])
        with patch("paperfathom.publisher.PART_BYTES",ceiling):
            publish(self.root,True,checkpoint=True)
        self.assertEqual(expected,read_archive(folder))
        parts=sorted(folder.glob("*.jsonl"))
        self.assertGreater(len(parts),1)
        self.assertTrue(all(f.stat().st_size<=ceiling for f in parts))
        self.assertTrue(parts[1].name.endswith("_part0002.jsonl"))
        (self.root/"data"/"paperfathom.sqlite3").rename(self.root/"original")
        restore(self.root)
        publish(self.root,True,checkpoint=True)
        self.assertEqual(expected,read_archive(folder))
        index=json.loads((folder/"manifest.json").read_bytes())
        self.assertEqual(set(index["files"]),{f.name for f in parts}|{"issues.json","coverage.json"})
        index["files"][parts[-1].name[:7]+"_part9999.jsonl"]=index["files"].pop(parts[-1].name)
        (folder/"manifest.json").write_bytes(encode(index))
        with self.assertRaisesRegex(ValueError,"part order"):
            read_archive(folder)

    def test_verified_checkpoint_then_final_build(self):
        run(root=self.root,fetch=fixture)
        folder=self.root/"data"/"public"
        with self.assertRaises(ValueError):
            publish(self.root,False,checkpoint=True)
        publish(self.root,True,checkpoint=True)
        before=read_archive(folder)
        self.assertFalse((self.root/"site").exists())
        (self.root/"data"/"paperfathom.sqlite3").rename(self.root/"original")
        restore(self.root)
        publish(self.root,True)
        self.assertEqual(before,read_archive(folder))
        site=self.root/"site"/"catalog.json"
        self.assertEqual(json.loads(site.read_bytes())["rows"],before[0])
        start=json.loads((site.parent/"start.json").read_bytes())
        self.assertNotIn("counts",start["meta"])
        reading=json.loads((site.parent/start["reading"]).read_bytes())
        library=json.loads((site.parent/start["library"]).read_bytes())
        for item in start["issues"]:
            stats=reading["issues"][0].get("stats")
            self.assertEqual(stats,library["issues"][0].get("stats"))
            self.assertEqual(item.get("stats") or {},{k:v for k,v in (stats or {}).items()
                                                      if k in {"indexed","changed","picks","status","news_status"}})
        previous=site.read_bytes()
        publish(self.root,True,checkpoint=True)
        self.assertEqual(previous,site.read_bytes())
        self.assertEqual(before,read_archive(folder))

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
