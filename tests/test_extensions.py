import json
import unittest
from unittest.mock import Mock,patch
from paperfathom.catalog import connect,register
from paperfathom.classifier import load_rules
from paperfathom.collector import parse_epmc
from paperfathom.resources import lookup_cards
from paperfathom.reviewer import refine


class Extensions(unittest.TestCase):
    def test_pmid_alias(self):
        item = next(parse_epmc([dict(id="90",pmid="90",source="MED",title="Image",doi="10.1111/abc")]))
        db = connect(":memory:")
        self.addCleanup(db.close)
        uid = register(db,dict(pmid="90"),"old")[0]
        self.assertEqual(register(db,item,"new")[:2],(uid,"old"))
        self.assertEqual(register(db,dict(doi="10.1111/ABC"),"new")[0],uid)

    def test_resource_evidence(self):
        with patch("paperfathom.resources.urlopen") as get:
            a = dict(tags=["arxiv:2401.12345"],private=False,id="research/model")
            get.return_value.__enter__.return_value.read.return_value=json.dumps([
                a,dict(a,private=True),dict(a,tags=[]),dict(a,id="../private")])
            cards = lookup_cards("2401.12345","models")
            self.assertEqual(len(cards),1)
            self.assertEqual(cards[0]["relation"],"cites")

    def test_verified_venue(self):
        x = dict(status="preprint",title="Medical image segmentation",directions=[],domains=[],
                 models=[],topics=[],focus=False,issn=["0278-0062"],venue="TMI")
        refine(x,load_rules())
        self.assertNotIn("venue_code",x)
        x["status"]="published"
        refine(x,load_rules())
        self.assertEqual(x["venue_code"],"TMI")
        x.update(issn=[],venue="Proceedings of CVPR Workshops")
        refine(x,load_rules())
        self.assertEqual(x["track"],"workshop")
