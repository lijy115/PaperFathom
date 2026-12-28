import unittest
from contextlib import closing
from datetime import date
from unittest.mock import Mock

from paperfathom import catalog, classifier, collector, quality, pipeline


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
