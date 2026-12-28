import unittest
from contextlib import closing
from datetime import date
from unittest.mock import Mock

from paperfathom import ai, catalog, classifier, collector, deep, quality, pipeline


class Discovery(unittest.TestCase):
    rules=classifier.load_rules()

    def test_distinct_lanes(self):
        cases={"Dense Prediction for Image Restoration":"A01","Visual Question Answering":"A02",
               "Robot World Models via Latent Dynamics":"A03","Medical Image Reconstruction":"B02",
               "Satellite Land Cover Classification":"B03","Visual Token Compression":"A09",
               "Self-Supervised Learning for Vision":"A04"}
        for t,k in cases.items():
            self.assertIn(k,classifier.discovery(dict(title=t),self.rules),t)

    def test_guarded_terms(self):
        for title in ["Financial Token Merging","Customer segmentation","A clip of a coin",
                      "Cognitive Psychology and a World Model","Hyperspectral Image Classification for Food Quality",
                      "SAM in accounting","Future vision for an agent","Graph reasoning for enterprise"]:
            self.assertFalse(classifier.discovery(dict(title=title),self.rules),title)
        r=dict(title="Visual Token Merging evaluated on Remote Sensing tasks")
        self.assertIn("B03",quality.resolve(r,self.rules)["validation"])
        self.assertNotIn("B03",r["domains"])

    def test_category_lane(self):
        client=Mock()
        client.get.return_value=b"<feed><totalResults>0</totalResults></feed>"
        day=date(2026,12,26)
        self.assertEqual(collector.paper_page(client,"arxiv","category/cs.CV",day,day,25,0),([],0))
        expr=client.get.call_args.args[1]["search_query"]
        self.assertIn("cat:cs.CV AND submittedDate:",expr)
        self.assertNotIn("abs:",expr)
        items=[dict(title="Dense Prediction for Images"),dict(title="Financial Token Pruning")]
        self.assertEqual(len(pipeline.screen([("category/cs.CV",items,{})],self.rules)[1]),1)

    def test_aliases_and_conflicts(self):
        with closing(catalog.connect(":memory:")) as db:
            item=dict(title="Image Restoration",pmcid="PMC1234567",doi="10.1234/example")
            uid=catalog.register(db,item,"2026-12-25")[0]
            keys=dict(openalex_id="W123456",forum_id="Xyz_891",dblp_id="conf/cvpr/Lee23")
            other=catalog.register(db,dict(item,**keys),"2026-12-28")
            self.assertEqual(other[:2],(uid,"2026-12-25"))
            for k,v in keys.items():
                self.assertEqual(catalog.register(db,{k:v},"2026-12-28")[0],uid)
            self.assertIsNone(catalog.register(db,dict(item,pmcid="PMC1234568"),"2026-12-29"))

    def test_title_collision_is_not_a_merge(self):
        a=dict(title="Vision Language",id="a",kind="paper",quality={},authors=["One"])
        b=dict(a,id="b",quality={},authors=["Two"])
        catalog.counterpart_review([a,b])
        self.assertEqual(a["quality"]["counterparts"],{"b":[]})
        self.assertEqual(b["id"],"b")

    def test_rights_and_detached_tables(self):
        row=dict(title="Testing imaging",doi="10.1234/test",authors=["Wang, Y"])
        doc=('<article article-type="research-article" xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>'
             '<article-id pub-id-type="doi">10.1234/test</article-id><article-id pub-id-type="pmcid">PMC1234</article-id>'
             '<article-id pub-id-type="pmcid-ver">PMC1234.1</article-id><contrib contrib-type="author">'
             '<name><surname>Wang</surname></name></contrib><title-group><article-title>Testing imaging</article-title></title-group>'
             '<permissions><license><license-p><ext-link xlink:href="https://creativecommons.org/licenses/by/4.0/"/>'
             '</license-p></license></permissions><abstract>Example abstract</abstract></article-meta></front>'
             '<body><sec id="intro"><title>Introduction</title>'+'sample '*1100+'</sec>'
             '<sec id="result"><title>Experimental results</title></sec><sec id="end"><title>Conclusion and limits</title></sec>'
             '</body><floats-group><table-wrap id="t01"><caption>Validation sample</caption>'
             '<table><tr><td>test cell</td></tr></table></table-wrap></floats-group></article>').encode()
        sections,tables,code=deep.parse_pmc(doc,row,"PMC1234")
        self.assertEqual(code,"PMC1234.1")
        self.assertEqual(tables,["t01"])
        self.assertIn("test cell",sections["t01"])
        for a,b in [(b"by/4",b"by-nc/4"),(b"Wang",b"Chen"),(b"PMC1234.1",b"PMC9999.1"),(b"10.1234",b"10.4321"),(b"td>",b"th>")]:
            with self.assertRaises(ValueError):
                deep.parse_pmc(doc.replace(a,b),row,"PMC1234")

    def test_depth_requires_evidence(self):
        r=dict(body_check={"source":"arxiv"})
        self.assertEqual(quality.depth(r,None),0)
        r.update(title_zh="速览",brief="导读")
        self.assertEqual(quality.depth(r,None),1)
        r.update(ai=dict(basis="abstract",abstract_zh="摘要"))
        self.assertEqual(quality.depth(r,None),2)
        r.update(evidence="E2",deep=dict(fingerprint="hash",reviews=[dict(model=m,sufficient=True) for m in deep.FAMILIES]))
        self.assertEqual(quality.depth(r,None),3)
        self.assertEqual(quality.depth(r,72),4)
        self.assertEqual(quality.depth(dict(r,status="retracted"),72),0)

    def test_profile_and_legacy(self):
        r=dict(id="paper-test",arxiv_id="2601.12345",version="v2",title="Survey of remote sensing datasets",domains=["B03"])
        self.assertEqual(set(ai.review_profile(r)),{"综述","B03","数据集"})
        cached={deep.cache_key(r,deep.LEGACY):dict(state="paired")}
        self.assertEqual(deep.previous(r,cached)[1]["state"],"paired")
        self.assertFalse(deep.previous(dict(r,version="v3"),cached)[1])
        self.assertLess(deep.priority(r,set(),{r["id"]}),deep.priority(dict(r,id="other",level=4),set(),{r["id"]}))
