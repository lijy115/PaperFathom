import json
import unittest
from unittest.mock import patch
from copy import deepcopy
from datetime import date
from paperfathom import ai,notes
from paperfathom.static import analysis


def sample():
    r=dict(id="paper-"+"a"*24,kind="paper",title="Video generation",status="preprint",level=2,evidence="E1",
           arxiv_id="2301.11000",version="v1",authors=["Author"],url="https://arxiv.org/abs/2301.11000v1")
    r["signals"]=dict(source="openalex",digest="c"*64,key=ai.source_key(r),checked=date.today().isoformat(),
                      terms=["simulation","action conditioning"])
    r["ai"]=dict(basis="title",one_line="视频生成研究")
    return r


class SignalTests(unittest.TestCase):
    def pmlr_sample(self):
        row=dict(kind="paper",id="paper-"+"e"*24,authors=["Sam Lee","Mary Chen"],level=2,
            publication="conference",status="published",title="Learning & inference",venue="ICML 2026",
            venue_code="ICML",date="2026",url="https://proceedings.mlr.press/v306/lee26a.html",
            proceedings="https://proceedings.mlr.press",sources=["icml26"],quality={"state":"INDEXED"})
        tags=[("abstract_html_url",row["url"]),("publication_date","2026/09/29"),("publisher","PMLR"),
              ("title","Learning &amp; inference"),("conference_title","International Conference on Machine Learning"),
              ("author","Sam Lee"),("author","Mary Chen")]
        head="".join(f'<meta name="citation_{key}" content="{value}"/>' for key,value in tags)
        body="We examine the generalization of an image prediction system across independent datasets. "*3
        return row,'<html><head>'+head+'</head><body><div id="abstract" class="abstract">'+body+'</div></body></html>'

    def test_numeric_comparisons_and_detection_thresholds_preserve_author_text(self):
        from paperfathom.collector import pmlr_abstract, contains_contact
        row,page=self.pmlr_sample()
        metric="mAP@0.5 and PCK@0.10"
        self.assertFalse(contains_contact(metric))
        for item in ("mAP@0.5.example","x.mAP@0.5","mAP@0.5a","mAP@0.5 author@example.org"):
            self.assertTrue(contains_contact(item))
        for sign in ("<", "&lt;"):
            text=metric+" with error "+sign+"0.05 and score >0.9"
            article=page.replace("prediction",text)
            self.assertIn(metric+" with error <0.05 and score >0.9",pmlr_abstract(row,article))
            for other in ("<script>","<a href='invalid'>","<0.5abc>","owner@example.com"):
                self.assertIsNone(pmlr_abstract(row,article.replace("and score",other+" and score")))

    def test_corl_2026_requires_the_new_edition_and_its_own_directory(self):
        from paperfathom.classifier import load_rules
        from paperfathom.collector import pmlr_abstract
        directory=load_rules()["sources"]["directories"]["corl26"]
        row,page=self.pmlr_sample()
        row.update(venue="CoRL 2026",venue_code="CoRL",sources=["corl26"],url=directory["url"]+"lee26a.html")
        page=page.replace("v306","v324").replace("2026/09/29","2026/12/31").replace(
            "International Conference on Machine Learning","Conference on Robot Learning")
        self.assertIn("prediction",pmlr_abstract(row,page))
        self.assertIsNone(pmlr_abstract(dict(row,sources=["corl25"]),page))
        self.assertIsNone(pmlr_abstract(dict(row,venue="CoRL 2025"),page))
        self.assertIsNone(pmlr_abstract(row,page.replace("/v324/","/v305/")))

    def test_pmlr_requires_a_reviewed_edition_and_the_exact_byline(self):
        from paperfathom.collector import pmlr_abstract
        r,doc=self.pmlr_sample()
        self.assertIn("prediction",pmlr_abstract(r,doc))
        for key,value in [("url",r["url"]+"?other"),("url",r["url"].replace("v306","v309")),
                          ("url",r["url"].replace("mlr.press","invalid.org")),("sources",["pmlr"]),
                          ("venue","ICML 2025"),("venue_code","MIDL"),("date","2025"),("publisher_rule","excluded"),
                          ("doi","10.1234/conflict"),("authors",["Sam Lee"]),("version","v1"),
                          ("status","withdrawn"),("title","Learning inference"),("quality",{"state":"EXCLUDED"})]:
            self.assertIsNone(pmlr_abstract(dict(r,**{key:value}),doc),key)
        for key,value in [("Mary Chen","Chen Mary"),("lee26a","lee26b"),("Learning &amp;","Learning +"),
                          ("PMLR","Other"),("2026/","2025/"),("Machine Learning","Statistics"),
                          ("prediction","research@example.com"),("prediction","retraction notice"),
                          ("</html>",""),("prediction","<script>example</script>"),("prediction","noai"),
                          ("prediction","CC BY-NC 4.0"),("prediction","all rights reserved")]:
            self.assertIsNone(pmlr_abstract(r,doc.replace(key,value)),key)
        self.assertIsNone(pmlr_abstract(r,doc+doc))

    def test_pmlr_boundaries_backoff_and_cache(self):
        from paperfathom import collector
        from urllib.error import HTTPError
        import hashlib
        r,doc=self.pmlr_sample()
        calls=[]
        def read(url,cap):
            calls.append(url)
            if url.endswith("/robots.txt"):
                return "User-agent: *\nCrawl-delay: 5\nAllow: /"
            if url.endswith("/pmlr-license-agreement.html"):
                return "accepted"
            return doc
        then=[]
        checks={}
        with patch.object(collector,"PMLR_AGREEMENT",hashlib.sha256(b"accepted").hexdigest()):
            collector.pmlr_materials([r],checks,{},1,reader=read,sleep=then.append)
            self.assertEqual(then,[5,5])
            self.assertEqual(calls[-1],r["url"])
            self.assertIn("prediction",r["_licensed"])
            self.assertEqual(r["material"]["license"],"CC BY 4.0")
            self.assertNotIn("prediction",json.dumps(r["material"]))
            self.assertEqual(checks["pmlr"]["matched"],1)
            from tempfile import TemporaryDirectory
            from pathlib import Path
            with TemporaryDirectory() as tmp:
                self.assertEqual(checks,collector.material_checks(Path(tmp),{"material_checks":checks}))
            r.pop("_licensed")
            ready=dict(r,ai={"abstract_zh":"已完成"})
            collector.pmlr_materials([ready],checks,{},1,reader=read,sleep=then.append)
            collector.pmlr_materials([r],checks,{},0,reader=read,sleep=then.append)
            collector.pmlr_materials([r],checks,{},1,reader=read,sleep=then.append,seconds=1)
            self.assertEqual(len(calls),4)
            def limited(url,cap):
                if url==r["url"]:
                    raise HTTPError(url,429,"limit",{"Retry-After":"7200"},None)
                return read(url,cap)
            collector.pmlr_materials([r],checks,{},1,reader=limited,sleep=then.append)
            state=checks["pmlr"]
            self.assertEqual((state["http"],state["error"],state["matched"]),(429,"throttled",0))
            self.assertTrue(collector.material_blocked(checks,"pmlr"))
            collector.pmlr_materials([r],checks,{},1,reader=lambda *a:self.fail("premature retry"))
            self.assertNotIn("_licensed",r)
        checks={}
        collector.pmlr_materials([r],checks,{},1,reader=read,sleep=then.append)
        self.assertEqual(checks["pmlr"]["error"],"configuration")
        self.assertNotIn("_licensed",r)

    def test_pmlr_honors_access_policy_and_date_of_the_volume(self):
        from paperfathom import collector
        r,page=self.pmlr_sample()
        r.update(venue="MIDL 2025",venue_code="MIDL",sources=["midl25"],date="2025",url=r["url"].replace("v306","v301"))
        page=page.replace("v306","v301").replace("International Conference on Machine Learning",
            "The 8th International Conference on Medical Imaging with Deep Learning")
        self.assertIsNotNone(collector.pmlr_abstract(r,page))
        self.assertIsNone(collector.pmlr_abstract(r,page.replace("2026/","2025/")))
        for denial in ("User-agent: *\nDisallow: /","<!DOCTYPE html>"):
            checks={}
            collector.pmlr_materials([r],checks,{},1,reader=lambda *a:denial,sleep=lambda n:self.fail("blocked"))
            self.assertEqual(checks["pmlr"]["requested"],0)
            self.assertTrue(collector.material_blocked(checks,"pmlr"))
            self.assertNotIn("_licensed",r)

    def test_contact_filter_preserves_only_bounded_keypoint_metrics(self):
        from paperfathom.collector import contains_contact
        self.assertFalse(contains_contact("PCK@0.10 and PCK@0.5."))
        for bad in ("user@example.org","PCK@0.10.example","other@0.10","x.PCK@0.10","PCK@0.10 author@example.com"):
            self.assertTrue(contains_contact(bad))

    def test_acl_origin_binds_publisher_identifier(self):
        from paperfathom.collector import acl_origin
        r=dict(doi="10.18653/2026.emnlp-main.2167",url="https://example.org/untrusted")
        self.assertEqual(acl_origin(r),"https://aclanthology.org/2026.emnlp-main.2167/")
        for wrong in ("10.18653/2026.nonacl.1","10.18653/2026.acl-long.2/unsafe","10.1111/2026.aacl-long.1"):
            self.assertIsNone(acl_origin(dict(r,doi=wrong)))

    def test_anthology_main_volume_and_deposit_agree(self):
        from paperfathom.collector import acl_origin
        for name,prefix in [("2026.emnlp-main.44","10.18653/"),("2025.naacl-long.17","10.18653/v1/"),
                            ("2025.emnlp-main.6","10.18653/v1/"),("2026.acl-long.27","10.18653/v1/")]:
            page="https://aclanthology.org/"+name+"/"
            self.assertEqual(acl_origin({"url":page}),page)
            self.assertEqual(acl_origin({"doi":prefix+name}),page)
            self.assertIsNone(acl_origin({"url":page,"doi":prefix+name+"1"}))
            self.assertIsNone(acl_origin({"url":page,"doi":"10.1111/"+name}))
            self.assertIsNone(acl_origin({"url":page+"extra","doi":prefix+name}))
        for name in ("2026.emnlp-industry.2","2026.findings-emnlp.3","2025.naacl-long.0","2025.naacl-long.4/extra"):
            self.assertIsNone(acl_origin({"url":"https://aclanthology.org/"+name+"/"}))

    def anthology_sample(self):
        row=dict(id="paper-"+"a"*24,kind="paper",title="Visual Tokens",authors=["A Example"],
                 level=2,ai={"basis":"title"},evidence="E1",url="https://aclanthology.org/2025.naacl-long.17/",
                 quality={"state":"INDEXED"})
        xml=b"""<collection id="2025.naacl"><volume id="long" type="proceedings">
        <meta><publisher>Association for Computational Linguistics</publisher><year>2025</year>
        <venue>naacl</venue><doi>10.18653/v1/2025.naacl-long</doi></meta>
        <paper id="17"><title>Visual <fixed-case>Tokens</fixed-case></title>
        <author><first>A</first><last>Example</last><affiliation>Institute</affiliation></author>
        <abstract>This article compares visual token sampling protocols on separate image sets
        and reports the effect of sampling on inference cost and segmentation results.</abstract>
        <doi>10.18653/v1/2025.naacl-long.17</doi></paper></volume></collection>"""
        return row,xml

    def test_anthology_rejects_unrelated_grants_authors_and_versions(self):
        from paperfathom.collector import acl_records,acl_abstract
        row,xml=self.anthology_sample()
        for data in (xml.replace(b"Association for Computational Linguistics",b"Other Publisher"),
                     xml.replace(b"proceedings",b"journal"),xml.replace(b"venue>naacl",b"venue>acl"),
                     xml.replace(b"2025.naacl-long</doi>",b"2025.naacl-short</doi>"),b"<!DOCTYPE a>"+xml,
                     xml.replace(b"</volume>",b'<paper id="17"/></volume>')):
            with self.assertRaises(ValueError):
                acl_records(data,"2025.naacl","long")
        for data in (xml.replace(b"Example",b"Someone"),xml.replace(b"Visual",b"Text"),
                     xml.replace(b"long.17",b"long.18"),xml.replace(b"</paper>",b"<withdrawal/></paper>"),
                     xml.replace(b"</paper>",b"<revision/></paper>")):
            origin,records=acl_records(data,"2025.naacl","long")
            self.assertIsNone(acl_abstract(row,origin,records["2025.naacl-long.17"]))
        origin,records=acl_records(xml,"2025.naacl","long")
        self.assertIsNone(acl_abstract(dict(row,doi="10.18653/2025.naacl-long.17"),origin,records["2025.naacl-long.17"]))

    def test_anthology_batch_uses_one_file_and_resumes_after_completed_id(self):
        from paperfathom.collector import acl_materials
        from unittest.mock import MagicMock
        row,xml=self.anthology_sample()
        previous=dict(row,id="paper-"+"0"*24,url="https://aclanthology.org/2025.acl-long.31/",ai={"abstract_zh":"ready"})
        checks={"acl":{"last_id":previous["id"]}}
        opener=MagicMock()
        response=opener.open.return_value.__enter__.return_value
        response.status=200
        response.geturl.return_value="https://api.github.com/repos/acl-org/acl-anthology/contents/data/xml/2025.naacl.xml?ref=master"
        response.read.return_value=xml
        with patch("urllib.request.build_opener",return_value=opener):
            acl_materials([row,previous],checks)
            self.assertIn("visual token",row["_licensed"])
            self.assertNotIn("_licensed",previous)
            self.assertEqual(row["material"]["license"],"CC BY 4.0")
            self.assertEqual((checks["acl"]["requested"],checks["acl"]["matched"]),(1,1))
            acl_materials([row,previous],checks)
            self.assertEqual(opener.open.call_count,1)

    def test_anthology_throttle_and_no_ineligible_work(self):
        from paperfathom.collector import acl_materials
        from urllib.error import HTTPError
        from unittest.mock import MagicMock
        row,_=self.anthology_sample()
        opener=MagicMock()
        opener.open.side_effect=HTTPError("https://api.github.com/",429,"slow",{"Retry-After":"5400"},None)
        checks={}
        with patch("urllib.request.build_opener",return_value=opener):
            acl_materials([dict(row,status="withdrawn"),dict(row,quality={"state":"EXCLUDED"}),
                           dict(row,ai_state="edited"),dict(row,alerts=["notice"])],checks)
            opener.open.assert_not_called()
            acl_materials([row],checks)
            self.assertEqual(checks["acl"]["http"],429)
            self.assertTrue(checks["acl"]["next_retry"])
            acl_materials([row],checks)
            self.assertEqual(opener.open.call_count,1)
            self.assertNotIn("_licensed",row)

    def test_material_rights_are_specific_to_the_publisher(self):
        from paperfathom import collector
        import hashlib
        text="Independent evidence for a formal visual representation study. "*3
        sha=lambda t:hashlib.sha256(t.encode()).hexdigest()
        title="Visual representation"
        old=dict(source="epmc",title=sha(title),version=None,found=True,
                 checked="2026-11-30",license="CC BY 4.0",fingerprint=sha(text))
        for check in ("timeout","inconclusive","revoked","confirmed"):
            item=dict(kind="paper",doi="10.9999/a",title=title,authors=["A Example"],material=old.copy())
            def fetch(keys,origin):
                if origin=="crossref":
                    yield keys[0],title,"A different licensed work cannot supply permission. "*4,False,None
                    return
                if check=="timeout":
                    raise TimeoutError
                yield keys[0],title,text,{"inconclusive":None,"revoked":False,"confirmed":True}[check],None
            checks={}
            collector.recover_material([item],fetch=fetch,sleep=lambda d:None,checks=checks)
            if check=="timeout":
                self.assertEqual(checks["epmc"]["error"],"timeout")
            if check in ("timeout","inconclusive"):
                self.assertEqual(item["material"],old)
            if check=="revoked":
                self.assertIsNone(item["material"]["license"])
            if check=="confirmed":
                self.assertEqual(item["_licensed"],text)
                self.assertEqual(item["material"]["source"],"epmc")
            else:
                self.assertNotIn("_licensed",item)

    def test_pmc_gzip_and_malformed_permissions(self):
        from paperfathom import collector
        from io import BytesIO
        import gzip
        item={"doi":"10.9999/1","pmcid":"PMC123","license":"cc by","title":"Visual Tokens","abstractText":"x"*150}
        doc=b"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
        <article-id pub-id-type="doi">10.9999/1</article-id><permissions>
        <license xlink:href="https://creativecommons.org/licenses/by/4.0/"/>
        </permissions></article-meta></front></article>"""
        for conflict in (doc.replace(b"<permissions>",b'<article-id pub-id-type="doi">10.9999/2</article-id><permissions>'),
                         doc.replace(b"<article ",b'<article article-type="retraction" '),
                         doc.replace(b"</front>",b"<article-meta/></front>")):
            self.assertFalse(collector.pmc_permission(conflict,item["doi"]))
        page=BytesIO(json.dumps({"resultList":{"result":[dict(item,isRetracted="Y")]}}).encode())
        with patch.object(collector,"urlopen",return_value=page) as fetch:
            self.assertEqual(list(collector.lookup([item["doi"]],"epmc")),[])
            self.assertEqual(fetch.call_count,1)
        import zlib
        article=doc.replace(b"<article ",b'<article xmlns="https://jats.nlm.nih.gov/ns/archiving/1.4/" ')
        article=article.replace(b"<permissions>",b'<article-id pub-id-type="pmcid">PMC123</article-id><permissions>')
        header=b'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><GetRecord><record><header>'
        record=(header+b"<identifier>oai:pubmedcentral.nih.gov:123</identifier></header><metadata>"+
                article+b"</metadata></record></GetRecord></OAI-PMH>")
        def verify(raw,encoding="identity"):
            page=BytesIO(json.dumps({"resultList":{"result":[item]}}).encode())
            body=BytesIO(raw)
            body.geturl=lambda:collector.pmc_request_id("PMC123")[1]
            body.status=200
            body.headers={"Content-Encoding":encoding}
            with patch.object(collector,"urlopen",side_effect=[page,body]) as get,patch.object(collector.time,"sleep"):
                value=next(collector.lookup([item["doi"]],"epmc"))[3]
                self.assertIn("metadataPrefix=pmc_fm",get.call_args.args[0].full_url)
                return value
        self.assertTrue(verify(gzip.compress(record),"gzip"))
        self.assertTrue(verify(zlib.compress(record),"deflate"))
        self.assertFalse(verify(record.replace(b"/by/",b"/by-nc/")))
        for invalid in (record.replace(b"PMC123",b"PMC124"),record.replace(b":123",b":456"),
                        record.replace(b"10.9999/1",b"10.9999/2"),record.replace(b"<header>",b'<header status="deleted">'),
                        record.replace(b"</front>",b"</front><body/>"),record.replace(b"</metadata>",article+b"</metadata>"),
                        b"<!DOCTYPE test>"+record,record.replace(b"/archiving/1.4/",b"/other/"),b"<article>"):
            with self.assertRaises((ValueError,collector.ET.ParseError)):
                verify(invalid)
        with self.assertRaises(ValueError):
            verify(zlib.compress(b"x"*1_600_000),"deflate")
        with self.assertRaises(ValueError):
            collector.pmc_request_id("PMC123/../")

    def test_nested_rights_checks_respect_the_batch_deadline(self):
        from paperfathom import collector
        from io import BytesIO
        item={"doi":"10.9999/7","pmcid":"PMC123","license":"cc by","title":"Visual Tokens"}
        page=BytesIO(json.dumps({"resultList":{"result":[item]}}).encode())
        with patch.object(collector,"urlopen",return_value=page) as fetch:
            with self.assertRaises(collector.BudgetError):
                list(collector.lookup([item["doi"]],"epmc",deadline=0))
            self.assertEqual(fetch.call_count,1)
        r=dict(kind="paper",doi=item["doi"],title=item["title"],authors=["A Example"])
        checks={}
        def exhausted(batch,source):
            raise collector.BudgetError("article check budget")
        collector.recover_material([r],fetch=exhausted,checks=checks,sleep=lambda s:None)
        self.assertEqual(checks["epmc"]["error"],"budget")
        self.assertNotIn("material",r)

    def test_failed_article_does_not_starve_peers_across_runs(self):
        from paperfathom import collector
        from io import BytesIO
        from urllib.error import HTTPError
        import hashlib
        rows=[dict(kind="paper",id="paper-"+str(i)*24,doi="10.9999/"+str(i),authors=["Author"],
                   title="Official proceedings "+str(i),level=2) for i in (1,2,3)]
        checks={}
        hits=[]
        for r in rows:
            r["material"]=dict(source="epmc",license="CC BY 4.0",found=True,
                               title=hashlib.sha256(r["title"].encode()).hexdigest(),checked="2020-01-01")
        def response(request,timeout):
            url=request.full_url
            if "search?" in url:
                entries=[dict(doi=r["doi"],title=r["title"],pmcid="PMC"+r["doi"][-1],license="cc by",
                              abstractText="Valid scope and experiments. "*6) for r in rows]
                return BytesIO(json.dumps({"resultList":{"result":entries}}).encode())
            hits.append("PMC"+url.split("gov:")[1].split("&")[0])
            raise HTTPError(url,503,"unavailable",{"Retry-After":"800"},None)
        from unittest.mock import Mock
        policy=Mock(can_fetch=Mock(return_value=True),crawl_delay=Mock(return_value=0))
        with (patch.object(collector,"urlopen",side_effect=response),patch.object(collector.time,"sleep"),
              patch("paperfathom.bulletin.robot_rules",return_value=(policy,"")),
              patch("urllib.request.build_opener",return_value=Mock(open=Mock(side_effect=response)))):
            for r in rows:
                collector.recover_material(rows,seconds=20,checks=checks,sleep=lambda s:None,
                    health={"crossref":{"retry_after":1,"next_retry":"2100-01-01T00:00:00+00:00"}})
                self.assertEqual(checks["pmc_fm"]["last_id"],r["id"])
                self.assertEqual(checks["pmc_fm"]["matched"],0)
                self.assertTrue(collector.material_blocked(checks,"pmc_fm"))
                self.assertEqual(checks["epmc"]["matched"],3)
                self.assertFalse(collector.material_blocked(checks,"epmc"))
                self.assertTrue(all("_licensed" not in x and x["material"]["license"] for x in rows))
                checks["pmc_fm"].pop("next_retry")
        self.assertEqual(hits,["PMC1","PMC2","PMC3"])

    def test_article_policy_hold_does_not_imply_absence(self):
        from paperfathom import collector
        from unittest.mock import Mock
        checks={}
        row={"id":"paper-"+"b"*24}
        items={"10.9999/3":row}
        deferred=set()
        with (patch("paperfathom.bulletin.robot_rules",return_value=(Mock(publisher_delay=7200),"robots_http_429")) as rules,
              patch.object(collector,"pmc_front") as fetch):
            for i in range(2):
                allow=collector.article_approver(items,checks,collector.time.monotonic()+30,deferred)
                self.assertIsNone(allow("10.9999/3","PMC123"))
            self.assertEqual(deferred,set(items))
            self.assertEqual(rules.call_count,1)
            self.assertEqual(checks["pmc_fm"]["error"],"throttled")
            self.assertTrue(collector.material_blocked(checks,"pmc_fm"))
            self.assertFalse(collector.material_blocked(checks,"epmc"))
            fetch.assert_not_called()

    def test_verified_anthology_tracks_keep_adjacent_series_separate(self):
        from paperfathom.classifier import load_rules
        from paperfathom.quality import identify
        watch=load_rules()["watchlist"]
        def track(**row):
            identify(row,watch)
            return row.get("track")
        row=dict(published_at="2025",venue="ACL 2025",url="https://aclanthology.org/2025.acl-long.18/")
        self.assertEqual(track(**row),"main")
        for key in ("2026.acl-long.18","2025.acl-industry.18","2025.findings-acl.18"):
            self.assertNotEqual(track(**dict(row,url="https://aclanthology.org/"+key+"/")),"main")
        venue="Proceedings of the 2026 Conference on Empirical Methods in Natural Language Processing"
        row=dict(venue=venue,published_at="2026",record_type="proceedings-article",
                 doi="10.18653/2026.emnlp-main.145",publisher="Association for Computational Linguistics")
        self.assertEqual(track(**row),"main")
        for variant in [dict(venue=venue+": Industry Track"),dict(doi="10.18653/2026.emnlp-industry.145"),
                        dict(published_at="2025"),dict(publisher="Other Publisher"),dict(record_type="book"),
                        dict(doi="10.18653/2025.emnlp-main.145")]:
            self.assertNotEqual(track(**dict(row,**variant)),"main")

    def test_pmc_uses_bounded_identifier_and_exact_doi(self):
        r=sample()
        r["doi"]="10.1234/example"
        r["body_check"]=dict(source="pmc",ref="PMC123456",doi=r["doi"],extent=4,
                             locations=["abstract","methods","results","discussion"],
                             digest="b"*64,key=ai.source_key(r),checked=date.today().isoformat())
        notes.check(r)
        self.assertIn("https://pmc.ncbi.nlm.nih.gov/articles/PMC123456/",analysis(r))
        self.assertIn("4 节",analysis(r))
        for wrong in ("PMC123/../", "PMC123?x=1", "PMC0", "PMC1x", "PMC999999999999999"):
            with self.assertRaises(ValueError):
                notes.check(dict(r,body_check=dict(r["body_check"],ref=wrong)))
        r["doi"]="10.1234/unrelated"
        with self.assertRaises(ValueError):
            notes.check(r)
        notes.refresh(r)
        self.assertNotIn("body_check",r)

    def test_text_receipt_has_no_review_effect(self):
        r=sample()
        r["body_check"]=dict(source="arxiv",extent=4,locations=["abstract","methods","results","discussion"],
                             digest="b"*64,key=ai.source_key(r),checked=date.today().isoformat())
        notes.check(r)
        self.assertIn("2301.11000v1",analysis(r))
        self.assertNotIn("全文评价",analysis(r))
        r["body_check"]["source"]="arxiv_pdf"
        self.assertEqual(notes.destination(r),"https://arxiv.org/pdf/2301.11000v1")
        self.assertIn("4 页",analysis(r))
        self.assertEqual(r["evidence"],"E1")
        r["version"]="v2"
        notes.refresh(r)
        self.assertNotIn("body_check",r)
        self.assertNotIn("signals",r)

    def test_no_unsupported_claims_or_public_input(self):
        r=sample()
        r["abstract"]="private material"
        j=notes.job(r)
        self.assertNotIn(b"private material",j["raw"])
        self.assertIn("摘要索引词",analysis(r))
        self.assertNotIn("中文摘要",analysis(r))
        with self.assertRaises(ValueError):
            notes.parse(r,j,dict(guide="实验表明作者在多项指标取得了突破",question="实验是否设置了对照？"))
        with self.assertRaises(ValueError):
            notes.parse(r,j,dict(guide="请核实训练集中的30个场景",question="实验是否设置了对照？"))
        r["signals"]["body"]="not permitted"
        with self.assertRaises(ValueError):
            notes.check(r)

    @patch.object(ai,"now",lambda:"2026-12-27T12:00:00+08:00")
    def test_budget_and_cache_bound_to_terms(self):
        r=sample()
        old=deepcopy(r["ai"])
        j=notes.job(r)
        item=(r,j)
        b=ai.reserve([item],"insights",ai.now()[:10])
        def fake(raw,key):
            obj=dict(guide="建议区分视频生成与模拟任务中对动作的控制。",question="保持初始条件不变时，动作会改变预测结果吗？")
            return 200,dict(status="completed",model=ai.MODEL,usage=dict(input_tokens=70,output_tokens=20),
                            output=[dict(type="message",content=[dict(type="output_text",text=json.dumps(obj))])])
        ai.execute([item],b,"fixture",fake)
        self.assertEqual((b["open"],b["notes"],b["abstracts"],b["titles"]),(0,1,0,0))
        self.assertEqual(b["history"],b["amount"])
        self.assertEqual(r["ai"],old)
        notes.check(r)
        r["signals"]["terms"][0]="different"
        with self.assertRaises(ValueError):
            notes.check(r)
        r["alerts"]=[{}]
        notes.refresh(r)
        self.assertNotIn("signals",r)

    def test_untrusted_fields_and_translation_precedence(self):
        r=sample()
        r["signals"]["terms"].append("<script>")
        with self.assertRaises(ValueError):
            notes.check(r)
        r["ai"]["abstract_zh"]="有独立凭据的译文"
        notes.refresh(r)
        self.assertNotIn("signals",r)
