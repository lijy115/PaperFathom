"""Regression checks for verifiable public source material."""
import unittest
from paperfathom import quality
from paperfathom.ai import sha
from paperfathom.classifier import load_rules


class Research(unittest.TestCase):
    def test_digest_order_survives_archive(self):
        from paperfathom.digest import feed,ordered_groups
        g={"archive":["a"],"featured":["f"],"A01":["b"],"notice":["w"]}
        issue=dict(day="2026-12-27",number=1,revision=2,published="2026-12-27T06:17:00+08:00",groups=g)
        restored=dict(issue,groups=dict(sorted(g.items())))
        rows={k:{"title":k} for k in "afbw"}
        self.assertEqual(list(ordered_groups(issue)),["notice","featured","A01","archive"])
        self.assertEqual(feed([issue],rows),feed([restored],rows))

    def test_collection_paths(self):
        from paperfathom.static import route,collections
        self.assertEqual(route("venues/cvpr/2026"),"venues/cvpr/2026/")
        with self.assertRaises(ValueError):
            route("venues/../2026")
        r=dict(kind="paper",level=2,id="x",venue_code="CVPR",status="published",title="test",topics=["T04"],date="2024-01-01",published_at="2026-01-02")
        self.assertEqual(collections([r])["venues/cvpr/2026"]["ids"],["x"])
        meeting=dict(r,venue_code="MICCAI",venue_kind="conference",venue="MICCAI 2026",issue_at="2027")
        self.assertIn("venues/miccai/2026",collections([meeting]))
        self.assertNotIn("venues/miccai/2027",collections([meeting]))
        self.assertNotIn("venues/cvpr",collections([dict(r,status="preprint")]))
        self.assertNotIn("papers/topics/medical-3d",collections([r]))
        self.assertIn("papers/topics/world-models",collections([r]))

    def test_review_boundary(self):
        from paperfathom import deep
        r=dict(title="Research",arxiv_id="2401.12345",version="v1",id="paper-test")
        raw=('<title>Research</title>License: CC BY 4.0 </a> arXiv:2401.12345v1'
             '<article><div class="ltx_abstract">Test abstract here</div>'
             '<section id="S1" class="ltx_section">Intro '+'study '*1300+
             '</section><section id="S2" class="ltx_section">Experiments and results'
             '<figure id="S2.T1" class="ltx_table"><table id="S2.T1.1">sample</table></figure>'
             '</section><section id="S3" class="ltx_section">Conclusions and limitations</section>'
             '<section id="bib" class="ltx_bibliography">Excluded</section></article>')
        sections,t=deep.parse(raw,r)
        self.assertEqual(t,["S2.T1"])
        self.assertNotIn("Excluded",sections["S3"])
        for bad in ("CC BY","</article>","arXiv:","</table>"):
            with self.assertRaises(ValueError):
                deep.parse(raw.replace(bad,""),r)
        self.assertNotEqual(deep.cache_key(r),deep.cache_key(dict(r,version="v2")))
        with self.assertRaises(ValueError):
            deep.identity(dict(r,version="../v1"))
        for model in deep.FAMILIES:
            job=deep.ai.review_job(r,sections,model,True,True)
            self.assertFalse(deep.ai.reserve([(r,job)],"deep","2026-12-27")["calls"])
            self.assertNotIn("十一张表",job["raw"].decode())

    def test_jats_license_required(self):
        from paperfathom.collector import pmc_permission
        xml=('<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>'
             '<article-id pub-id-type="doi">10.1234/ID</article-id><permissions>'
             '<license xlink:href="https://creativecommons.org/licenses/by/4.0/"/>'
             '</permissions></article-meta></front></article>')
        self.assertTrue(pmc_permission(xml,"10.1234/id"))
        self.assertFalse(pmc_permission(xml.replace("/by/","/by-nd/"),"10.1234/id"))
        self.assertFalse(pmc_permission(xml,"10.1234/other"))

    def test_directory_scope_and_host(self):
        from paperfathom.proceedings import candidates
        registry=load_rules()["sources"]["directories"]
        page=('<div class="paper"><p class="title">Visual token compression</p>'
              '<span class="authors">A Smith,&nbsp;B Smith</span>'
              '<a href="https://proceedings.mlr.press/v267/s25.html">abs</a></div>')
        one=list(candidates("pmlr",registry["pmlr"],page))
        self.assertEqual(one[0]["authors"],["A Smith","B Smith"])
        self.assertEqual(list(candidates("pmlr",registry["pmlr"],page.replace("mlr.press","invalid.org"))),[])
        self.assertEqual(list(candidates("pmlr",registry["pmlr"],page.replace("Visual token compression","Pricing"))),[])

    def test_ecva_year_and_doi(self):
        from paperfathom.proceedings import candidates
        source=load_rules()["sources"]["directories"]["ecva"]
        page=('<dt class="ptitle"><a href=papers/eccv_2024/abc.php>World models</a></dt>'
              '<dd>First, Second</dd><a href="https://link.springer.com/chapter/10.1007/book_1">DOI</a>')
        self.assertEqual(next(candidates("ecva",source,page))["doi"],"10.1007/book_1")
        self.assertFalse(list(candidates("ecva",source,page.replace("2024","2023"))))

    def test_online_first(self):
        from paperfathom.collector import parse_crossref
        sample=b'{"message":{"items":[{"published-online":{"date-parts":[[2025,8,8]]},"published-print":{"date-parts":[[2026,1]]},"volume":"3"}]}}'
        item=next(parse_crossref(sample))
        self.assertEqual((item["published_at"],item["issue_at"],item["volume"]),("2025-08-08","2026-01","3"))

    def test_cursor_and_journal(self):
        from datetime import date
        from unittest.mock import Mock
        from paperfathom.collector import paper_page
        c=Mock()
        c.get.return_value=b'{"message":{"next-cursor":"abc","total-results":3,"items":[{"title":["Title"]}]}}'
        for offset in (0,1):
            paper_page(c,"crossref","ISSN 0162-8828",date.today(),date.today(),1,offset)
        self.assertEqual(c.get.call_args.args[1]["cursor"],"abc")
        for call in c.get.call_args_list:
            self.assertEqual(call.args[1]["sort"],"created")
            self.assertIn("from-pub-date:",call.args[1]["filter"])
        c.get.return_value=b'{"esearchresult":{"count":"0","idlist":[]}}'
        paper_page(c,"pubmed","ISSN 0278-0062",date.today(),date.today(),10,0)
        self.assertIn("[Journal]",c.get.call_args.args[1]["term"])
        self.assertIn("MeSH",c.get.call_args.args[1]["term"])
        issn=load_rules()["watchlist"]["issn"]
        self.assertGreaterEqual(len(issn),55)
        self.assertEqual(sum(map(len,issn.values())),len({n for xs in issn.values() for n in xs}))

    def test_abstract_rights(self):
        state=quality.material_state
        self.assertEqual(state({"verification":{"abstract_source":"openalex"}}),"index")
        self.assertEqual(state({"verification":{"abstract_source":"miccai"}}),"rights")
        self.assertEqual(state({"material":{"found":True}}),"rights")
        self.assertEqual(state({"material":{"license":"CC BY 4.0","fingerprint":"a"*64}}),"licensed")
        self.assertEqual(state({"ai":{"basis":"title"},"evidence":"E0"}),"missing")

    def test_camera_ready_identity(self):
        watch=load_rules()["watchlist"]
        r=dict(venue="Medical Image Computing and Computer Assisted Intervention MICCAI 2026",
               authors=["A B"],title="Example",doi="10.1007/abc",verification=dict(
               doi="10.1007/abc",title=sha("Example"),lead="a b",camera="0461-Paper1498.html",lncs="16883"))
        quality.identify(r,watch)
        self.assertEqual(r["track"],"main")
        self.assertTrue(r["pdf"].endswith("/1498_paper.pdf"))
        r["verification"]["camera"]="../trap"
        with self.assertRaises(ValueError):
            quality.identify(r,watch)
