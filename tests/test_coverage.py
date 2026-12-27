import unittest
from datetime import date,timedelta
from paperfathom.classifier import load_rules
from paperfathom.tracker import compact,subtract
from paperfathom.reviewer import refine


class Coverage(unittest.TestCase):
    def test_compaction_preserves_days_and_progress(self):
        days = [str(date(2026,1,1)+timedelta(days=i)) for i in range(10)]
        raw = [[days[0],days[6],0],[days[1],days[5],0],[days[4],days[9],0],
               [days[3],days[3],48],[days[3],days[3],24]]
        queue = compact(raw)
        self.assertIn([days[3],days[3],48],queue)
        self.assertEqual(compact(queue),queue)
        for d in days:
            self.assertEqual(sum(a<=d<=b for a,b,_ in queue),1)
        self.assertEqual(subtract(raw[0],days[2],days[6]),[[days[0],days[1],0]])
        with self.assertRaises(ValueError):
            subtract([days[3],days[0],0],days[0],days[4])

    def classify(self,title):
        row=dict(title=title,directions=["A03","A04","A01"],domains=["B02","B03"],topics=["T04"],
                 models=["CLIP"],facets={},focus=True)
        refine(row,load_rules())
        return row

    def test_context_roles(self):
        self.assertNotIn("A03",self.classify("Financial markets as a world model")["directions"])
        self.assertNotIn("B03",self.classify("Hyperspectral imaging for digital pathology")["domains"])
        self.assertNotIn("A01",self.classify("Our vision for social innovation")["directions"])
        self.assertFalse(self.classify("Image recognition using foundation models")["focus"])
        self.assertFalse(self.classify("Medical image segmentation as a downstream task")["focus"])

    def test_domain_counterexamples(self):
        for title in ("Speaker Verification via a Structured Speaker World Model",
                      "A Unified World Model in Human Posterior Parietal Cortex"):
            row=self.classify(title)
            self.assertNotIn("A03",row["directions"])
            self.assertNotIn("T04",row["topics"])
            self.assertFalse(row["focus"])
        self.assertIn("A03",self.classify("Speaker verification in a robotics environment simulator")["directions"])
        self.assertNotIn("B02",self.classify("Vision-based foot gesture recognition")["domains"])
        self.assertIn("B02",self.classify("Foot gesture recognition for patient rehabilitation")["domains"])

    def test_ambiguous_models(self):
        self.assertNotIn("MAE",self.classify("MAE mean absolute error")["models"])
        self.assertIn("MAE",self.classify("MAE masked autoencoder")["models"])
        self.assertNotIn("SAM",self.classify("SAM for system administration")["models"])
        self.assertIn("SAM",self.classify("Segment Anything with SAM")["models"])
        self.assertNotIn("CLIP",self.classify("A video clip of a robot")["models"])
