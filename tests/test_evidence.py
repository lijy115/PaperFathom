import unittest
from paperfathom.classifier import load_rules
from paperfathom.news import group
from paperfathom.reviewer import assessment,reviewed_score


class Evidence(unittest.TestCase):
    def setUp(self):
        self.rules=load_rules()
        self.row=dict(version="v1",evidence="E1",directions=["A03"],domains=["B01"],clues={"video":"video"})

    def test_unknown_is_not_zero(self):
        a = assessment(self.row,self.rules["scoring"])
        self.assertIsNone(a["relevance"]["goal"])
        self.assertEqual(a["rubric"],["A03"])
        self.assertGreater(a["range"][1],a["range"][0])
        self.assertIsNone(a["academic"])

    def test_review_provenance(self):
        r=dict(reviewer="one",version="v1",material="full text",date="2026-01-01",confidence="high",
               verified=True,scores=dict.fromkeys("PIEGT",5),reasons=dict.fromkeys("PIEGT","verified passage"))
        rs=[r,dict(r,reviewer="two")]
        self.assertIsNone(reviewed_score(self.row,rs,self.rules))
        self.row["evidence"]="E2"
        self.assertIsNone(reviewed_score(self.row,rs,self.rules))
        for x in rs:
            x["confirmed"]=True
        self.assertEqual(reviewed_score(self.row,rs,self.rules)["score"],100)
        self.assertIsNone(reviewed_score(self.row,[r,r],self.rules))
        rs[1]["version"]="v2"
        self.assertIsNone(reviewed_score(self.row,rs,self.rules))

    def test_cross_language_release(self):
        records=[dict(title=t,id=str(i),url="https://example.org/"+str(i),published_at="2026-01-01T10:00:00Z")
                 for i,t in enumerate(["Introducing Gemma 3.1","正式发布 Gemma 3.1","Introducing Gemma 3.2",
                                       "Correction Gemma 3.1","Gemma 3.1 weights released"])]
        group(records,"2026-01-01T11:00:00Z")
        self.assertEqual(len(set(x["event"] for x in records)),4)
        self.assertEqual(records[0]["chains"],1)
        self.assertIsNone(records[3]["heat"]["24"])
