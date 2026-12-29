import unittest
from copy import deepcopy

from paperfathom.classifier import classify, load_rules, validate


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_rules()

    def classify(self, title):
        return classify({"title": title}, self.rules)

    def test_queries(self):
        for query, *_ in self.rules["keywords"]["queries"]:
            with self.subTest(query=query):
                self.assertIn(query, self.classify(query)["queries"])

    def test_rule_integrity(self):
        for block, field, invalid in (("watchlist","topics",{}), ("taxonomy","dimensions",{}),
                                      ("scoring","unknown","D"), ("sources","pages",0)):
            rules = deepcopy(self.rules)
            rules[block][field] = invalid
            with self.assertRaises(ValueError):
                validate(rules)
        rules = deepcopy(self.rules)
        rules["keywords"]["queries"][0][2].append("undefined")
        with self.assertRaises(ValueError):
            validate(rules)

    def test_time_and_volume_alone_are_not_world_models(self):
        for title in ("video generation", "3D reconstruction", "temporal prediction",
                      "视频预测和三维重建", "real-world modeling of rainfall"):
            self.assertNotIn("A03", self.classify(title)["directions"])

    def test_taxonomy_labels_and_ambiguity_references(self):
        for field in ("labels", "ambiguity", "term", "source"):
            with self.subTest(field=field):
                rules = deepcopy(self.rules)
                if field == "labels":
                    values = rules["taxonomy"]["dimensions"]["A"]["values"]
                    values["A02"] = values["A01"]
                elif field == "ambiguity":
                    rules["keywords"]["ambiguous"]["UNUSED"] = ["language"]
                elif field == "term":
                    rules["keywords"]["terms"]["world"].append("---")
                else:
                    rules["sources"]["sources"]["arxiv"]["delay"] = 0
                with self.assertRaises(ValueError):
                    validate(rules)

    def test_scoring_contract(self):
        rules = deepcopy(self.rules)
        score = rules["scoring"]
        self.assertEqual({k: 5 * w for k, w in score["academic"].items()},
                         dict(P=20, I=25, E=30, G=15, T=10))
        self.assertEqual(score["eligibility"]["review_gap"], 10)
        self.assertEqual(score["news"]["weights"],
                         dict(independent=3, official=2, new_sources=1, progress=3, community=1))
        self.assertEqual([score["news"][k] for k in
                          ("window_hours", "half_life_hours", "recent_source_hours")], [24, 36, 6])
        del score["news"]["recent_source_hours"]
        with self.assertRaises(ValueError):
            validate(rules)
        score["version"] = "1.0"
        validate(rules)

    def test_invalid_review_and_heat_rules(self):
        for group, key, value in [
                ("academic", "P", 5), ("bands", "A", 79),
                ("eligibility", "minimum", "E1"), ("eligibility", "review_gap", 0),
                ("eligibility", "independent_reviews", 1), ("news", "weights", {}),
                ("news", "recent_source_hours", 73), ("news", "window_hours", 0),
                ("news", "half_life_hours", float("nan"))]:
            with self.subTest(group=group, key=key):
                rules = deepcopy(self.rules)
                rules["scoring"][group][key] = value
                with self.assertRaises(ValueError):
                    validate(rules)

    def test_application_and_world_model_boundaries(self):
        for text, expected in [
                ("medical image segmentation", ["B02"]),
                ("高光谱图像分类", ["B00"]),
                ("Indian Pines 高光谱图像分类", ["B03"]),
                ("remote sensing video prediction", ["B03"]),
                ("MRI hardware calibration", []),
                ("MRI scan with vision transformer", ["B02"])]:
            result = self.classify(text)
            self.assertEqual(result["domains"], expected)
            self.assertNotIn("A03", result["directions"])
        self.assertIn("T12", self.classify("Earth observation world models")["topics"])

    def test_intersections(self):
        result = self.classify("医学影像与地球观测的多模态世界模型")
        self.assertEqual(result["domains"], ["B02", "B03"])
        self.assertIn("A03", result["directions"])
        self.assertTrue({"T09", "T12"} <= set(result["topics"]))
        self.assertIn("T08", self.classify("3D medical vision-language models")["topics"])

    def test_evidence_and_noise(self):
        self.assertNotIn("A02", self.classify("VLM conductivity measurements")["directions"])
        self.assertFalse(self.classify("extracting signals from contact data")["domains"])
        self.assertIsNone(self.classify("Call for Papers in Computer Vision"))
        self.assertEqual(self.classify("Visual features with DINOv3")["mentions"]["models"], ["DINOv3"])
