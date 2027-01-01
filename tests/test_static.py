"""Offline checks for the publication surface, independent of production data."""
import hashlib
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from paperfathom.classifier import ROOT
from paperfathom.digest import BASE, feed
from paperfathom.pipeline import run
from paperfathom.publisher import publish, read_archive, encode, views
from paperfathom.static import (aliases, checked_sizes, citation, external, inventory, jsdata, stage,
                                permitted, public_base, reader_paper, resources, route, sitemap)
from test_pipeline import fixture


class Static(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("web","rules"):
            shutil.copytree(ROOT/name,self.root/name)
        shutil.copyfile(ROOT/"VERSION",self.root/"VERSION")
        self.site = self.root/"site"

    def prepare(self):
        run(root=self.root,fetch=fixture)
        publish(self.root,True)
        return read_archive(self.root/"data/public")

    def test_detail_projection_preserves_checks_and_leaves_source_intact(self):
        row = dict(id="id1", title="Paper", display_title="Paper", kind="paper", doi="10.1234/paper",
                   assessment=dict(academic=72, rubric=["A01"], relevance=dict(title=15), range=[30, 72]),
                   quality=dict(previous={"level": 2}, checks=["A03"], R=92, Q={"score": 72}),
                   verification=dict(camera=True, lncs=1234, related="10.1234/earlier",
                                     abstract_source="openalex", fingerprint="digest"),
                   material=dict(found=True, license="CC BY 4.0", fingerprint="digest"))
        before = jsdata(row)
        projected = reader_paper(row)
        self.assertEqual(jsdata(row), before)
        self.assertLess(len(jsdata(projected)), len(before))
        self.assertEqual(projected["material"], dict(found=True, license="CC BY 4.0"))
        self.assertEqual(projected["verification"], dict(camera=True, lncs=1234, related="10.1234/earlier",
                                                        abstract_source="openalex"))
        self.assertEqual(projected["assessment"], dict(academic=72, rubric=["A01"]))
        self.assertEqual(projected["quality"], dict(checks=["A03"], R=92, Q={"score": 72}))
        self.assertNotIn("display_title", projected)
        for title in ("Title <i>notes</i>", "A &lt; B"):
            self.assertEqual(reader_paper(dict(row, title=title, display_title=title))["display_title"], title)
        self.assertEqual(reader_paper(dict(row, display_title="Alternative"))["display_title"], "Alternative")
        # Older unassessed versions use the legacy evidence ranges and the full relevance trace.
        del row["quality"]
        self.assertEqual(reader_paper(row)["assessment"], row["assessment"])

    def test_staged_recheck_preserves_sizes_order_and_coverage(self):
        files = {f"{n:03d}.html":("字"*n).encode() for n in range(260,-1,-1)}
        for name,data in files.items():
            (self.root/name).write_bytes(data)
        expected = [(name,len(files[name])) for name in sorted(files)]
        for parallel in (False,True):
            self.assertEqual(list(checked_sizes(self.root,files,parallel=parallel).items()),expected)

    def test_parallel_recheck_aborts_on_failed_or_missing_content(self):
        first = self.root/"first.html"
        first.write_bytes(b"\xff")
        names = {"first.html","missing.html"}
        for parallel in (False,True):
            with self.assertRaises(UnicodeDecodeError):
                checked_sizes(self.root,names,parallel=parallel)
        first.write_bytes(b"ok")
        with self.assertRaises(FileNotFoundError):
            checked_sizes(self.root,names,parallel=True)
        with patch("paperfathom.static.inspect_file",side_effect=ValueError("credential")) as guard:
            with self.assertRaisesRegex(ValueError,"credential"):
                checked_sizes(self.root,["first.html"],parallel=True)
            guard.assert_called_once_with("site/first.html",b"ok")

    def test_papers_entry_and_permanent_tabs(self):
        self.prepare()
        tabs=["latest","","preprints","conferences","journals","explore"]
        paths=["papers/"+(key+"/" if key else "") for key in tabs]
        for path in ["","daily/","news/","venues/",*paths]:
            html=(self.site/path/"index.html").read_text("utf8")
            sidebar=html.split("<aside>")[1].split("</aside>")[0]
            link=re.search(r'<a href="([^"]+)"[^>]*data-section="papers"[^>]*>',sidebar)
            self.assertEqual(urljoin(BASE+path,link[1]),BASE+"papers/latest/")
            self.assertEqual('aria-current="page"' in link[0],path in paths or path=="venues/")
            self.assertIn(f'rel="canonical" href="{BASE}{path}"',html)
            if path not in paths:
                continue
            block=html.split(" data-paper-nav>")[1].split("</div>")[0]
            items=re.findall(r'<a href="([^"]+)" data-paper-tab="([^"]*)"([^>]*)>',block)
            self.assertEqual([slug for _,slug,_ in items],tabs)
            self.assertEqual([urljoin(BASE+path,href) for href,_,_ in items],[BASE+p for p in paths])
            self.assertEqual([slug for _,slug,attrs in items if 'aria-current="page"' in attrs],
                             [tabs[paths.index(path)]])
            self.assertNotIn('id="forward"',html)

    def test_documents_and_csp(self):
        rows,issues,_ = self.prepare()
        for prefix in ("","papers/","news/","venues/","code/","daily/","daily/archive/",
                       "saved/","search/","mail/","thanks/","feedback/","home/"):
            html=(self.site/prefix/"index.html").read_text("utf8")
            if prefix not in {"search/","venues/","home/"}:
                import base64
                self.assertIn('id="snapshot"',html)
                self.assertLess(html.index('id="snapshot"'),html.index('id="toast"'))
                script=re.search(r"<script>(.*?)</script>",html,re.S)[1]
                digest=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
                self.assertIn("'sha256-"+digest+"'",html)
                self.assertNotIn("script-src 'unsafe-inline'",html)
                self.assertNotIn('class="prebuilt"',html)
            self.assertIn("script-src 'self'",html)
            self.assertIn("base-uri 'none'",html)
            self.assertEqual(len(re.findall(r"<h1(?: |>)",html)),1)
            self.assertNotIn('href="#/',html)
            self.assertIn(f'href="{BASE}{prefix if prefix!="home/" else ""}"',html)
            self.assertIn('name="description"',html)
            for name in ["og:image","og:title","og:url","og:type","twitter:card","twitter:image"]:
                self.assertIn('"'+name+'"',html)
            self.assertTrue(json.loads(re.search(r'application/ld\+json">(.*?)</script>',html)[1])["@graph"])
        for row in rows:
            part = "papers" if row["kind"]=="paper" else "news"
            content = (self.site/part/row["id"]/"index.html").read_text("utf8")
            self.assertIn(row["url"],content.split("<main")[1].split("</main>")[0])
            self.assertIn('src="../../app.js',content)
            self.assertIn('href="../../style.css',content)
        for issue in issues:
            self.assertIn(issue["day"],(self.site/"daily"/issue["day"]/"index.html").read_text("utf8"))
        self.assertIn("noindex",(self.site/"404.html").read_text("utf8"))

    def test_same_data_is_identical_across_roots(self):
        rows,issues,_ = self.prepare()
        def hashes(root):
            return {k:hashlib.sha256((root/k).read_bytes()).digest() for k in inventory(root)}
        expect = hashes(self.site)
        target=self.root/"other"
        for folder in ("rules","web","data"):
            shutil.copytree(self.root/folder,target/folder)
        shutil.copyfile(ROOT/"VERSION",target/"VERSION")
        publish(target,True)
        self.assertEqual(hashes(target/"site"),expect)
        portable = json.loads((target/"site/catalog.json").read_bytes())
        with stage(target,portable,views,encode):
            pass
        self.assertEqual(hashes(target/"site"),expect)
        self.assertEqual((rows,issues),read_archive(target/"data/public")[:2])

    def test_failed_validation_keeps_previous_site(self):
        self.prepare()
        first = (self.site/"index.html").read_bytes()
        with patch("paperfathom.static.sitemap",return_value={"sitemap.xml":b"malformed"}):
            with self.assertRaises(ET.ParseError):
                publish(self.root)
        self.assertEqual(first,(self.site/"index.html").read_bytes())
        private = self.site/"daily"/"unknown.db"
        private.write_bytes(b"do not remove")
        with self.assertRaises(ValueError):
            publish(self.root)
        self.assertEqual(private.read_bytes(),b"do not remove")

    def test_unsafe_paths(self):
        for bad in ["../","papers/a","news/news-../","daily/2026-02-30","//example.org","daily/..","code/a/b"]:
            with self.assertRaises(ValueError):
                route(bad)
        for bad in [".env","../rss.xml","papers/../../index.html","records/x.json","data/db.sqlite3","404/index.html"]:
            self.assertFalse(permitted(bad))
        with patch.dict("os.environ",PAPERFATHOM_SITE="https://example.org/writing"):
            self.assertEqual(public_base(),"https://example.org/writing/")
        with patch.dict("os.environ",PAPERFATHOM_SITE="https://example.org/../"):
            with self.assertRaises(ValueError):
                public_base()

    def test_escaping_and_citation(self):
        hostile = '</script><script>alert(1)</script>&"表达式'
        self.assertNotIn("<",jsdata({"x":hostile}))
        self.assertEqual(json.loads(jsdata({"x":hostile}))["x"],hostile)
        paper = dict(title=hostile,authors=["A & B"],url="https://example.org/document",
                     pdf="https://arxiv.org/abs/2401.12345",added="2026-12-10")
        entity,markup = citation(paper)
        self.assertNotIn("citation_publication_date",markup)
        self.assertNotIn("citation_pdf",markup)
        self.assertNotIn("<script>",markup)
        self.assertEqual(entity["author"][0]["name"],"A & B")
        paper.update(doi="10.1000/test",published_at="2026-01-01",pdf="https://arxiv.org/pdf/2401.12345v2")
        self.assertIn('citation_pdf_url',citation(paper)[1])
        for url in ["javascript:alert(1)","//example.org","https://u"+chr(64)+"example.org","https://example.org/a\nb"]:
            with self.assertRaises(ValueError):
                external(url)

    def test_resource_identity_and_merges(self):
        uid = "paper-"+"a"*24
        row = dict(kind="paper",id=uid,repository="https://github.com/demo/test",
                   url="https://example.org/work",doi="10.1000/test",pmid="111")
        item=resources([row])[row["repository"]]
        self.assertEqual(item["aliases"],["code-"+uid])
        alt = {**row,"title":"revised","id":"paper-"+"b"*24}
        self.assertEqual(resources([alt])[row["repository"]]["id"],item["id"])
        self.assertEqual(len(resources([alt,row])),1)
        self.assertRegex(item["id"],r"^r-[0-9a-f]{24}$")
        self.assertEqual(set(aliases([row]).values()),{uid})
        self.assertEqual(aliases([row],{alt["id"]:uid})[alt["id"]],uid)
        with self.assertRaises(ValueError):
            aliases([row,alt])
        with self.assertRaises(ValueError):
            aliases([row],{"../":uid})

    def test_sitemap_coverage(self):
        rows,issues,_=self.prepare()
        urls=[e.text for e in ET.parse(self.site/"sitemap.xml").iterfind(".//{*}loc")]
        self.assertEqual(len(urls),len(set(urls)))
        for url in urls:
            self.assertTrue(url.startswith(BASE) and url.endswith("/"))
            self.assertNotRegex(url,r"#|\?|saved/|search/|404\.html")
            self.assertTrue((self.site/url[len(BASE):]/"index.html").exists())
        for row in rows:
            indexed=row["kind"]=="news" or row["level"]>=2
            self.assertEqual(any(url.endswith("/"+row["id"]+"/") for url in urls),indexed)
            if not indexed:
                body=(self.site/"papers"/row["id"]/"index.html").read_text("utf8")
                self.assertIn("noindex,follow",body)
                self.assertIn(row["title"],body)
        self.assertIn(BASE+"daily/"+issues[-1]["day"]+"/",urls)

    def test_sitemap_partition(self):
        urls={BASE+str(i)+"/":"2026-01-01" for i in range(9)}
        maps=sitemap(urls,limit=3,size=448)
        self.assertTrue(ET.fromstring(maps.pop("sitemap.xml")).tag.endswith("sitemapindex"))
        found=[]
        for content in maps.values():
            self.assertLessEqual(len(content),448)
            items=ET.fromstring(content).findall(".//{*}loc")
            self.assertLessEqual(len(items),3)
            found.extend(i.text for i in items)
        self.assertEqual(sorted(found),sorted(urls))

    def test_rss_identities(self):
        for day in ("2026-12-26","2026-12-27","2026-12-28"):
            i=dict(day=day,published=day+"T01:00:00+00:00",revision=1,number=1,groups={})
            expected=BASE+("#/daily/"+day if day<"2026-12-28" else "daily/"+day+"/")
            for rev in (1,2):
                i["revision"]=rev
                item=ET.fromstring(feed([i],{})).find("channel/item")
                self.assertEqual(item.findtext("guid"),expected)
                self.assertEqual(item.findtext("link"),BASE+"daily/"+day+"/")
                self.assertIn("+0000",item.findtext("pubDate"))
