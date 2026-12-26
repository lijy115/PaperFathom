import json
import unittest
from paperfathom.catalog import connect
from paperfathom.classifier import load_rules
from paperfathom.reading import cues, question, review


class Reading(unittest.TestCase):
    def setUp(self):
        self.rules=load_rules()
        self.db=connect(":memory:")
        self.addCleanup(self.db.close)
        self.item=dict(title="Attention for medical image segmentation with CT",domains=["B02"])
        self.db.execute("INSERT INTO entries VALUES(?,?,?,?,?)",("paper-1","paper","d","d",json.dumps(self.item)))

    def test_clues_and_question(self):
        self.assertIn("分割",cues(self.item,self.rules))
        self.assertIn("患者",question(self.item))
        self.assertEqual(review(self.db,self.rules)["calls"],0)

    def test_model_selection_only(self):
        def go(callback):
            return review(self.db,self.rules,"demo",8080,1,callback)
        go(lambda *_:["99%"])
        self.assertEqual(self.db.execute("select count(*) from readings").fetchone()[0],0)
        def fail(*args):
            raise OSError()
        self.assertEqual(go(fail)["calls"],1)
        go(lambda *_:["分割"])
        self.assertEqual(go(fail)["cached"],1)
        with self.assertRaises(ValueError):
            review(self.db,self.rules,"demo",8080,21)
