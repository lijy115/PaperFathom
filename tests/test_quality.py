"""Read-only regressions on the immutable local V0.1.0 acceptance sample."""
from collections import Counter
import hashlib
import json
import unittest
from urllib.parse import parse_qs, urlsplit

from paperfathom.catalog import identity
from paperfathom.classifier import ROOT, classify, load_rules, news_category, normalized
from paperfathom.pipeline import verify_manifest

BATCH = ROOT / "data" / "runs" / "20261226T132902372154Z"
MANIFEST_SHA = "ec1ec2b41718808c72ea55ba01b9e5a1032dfac9662cb9bd9888fe94c29dfc58"


@unittest.skipUnless(BATCH.is_dir(), "V0.1.0 acceptance sample is local only")
class HistoricalQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = BATCH / "SHA256SUMS"
        if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA:
            raise ValueError("unexpected V0.1.0 sample fingerprint")
        verify_manifest(manifest)
        cls.papers, cls.news, cls.meta = [
            json.loads((BATCH / name).read_text("utf-8"))
            for name in ("papers.json", "news.json", "status.json")]
        cls.audits = cls.meta["audits"]
        cls.rules = load_rules()
        # Freeze the exact V0.1 keyword sets for replay. Current policy is tested independently.
        terms=cls.rules["keywords"]["terms"]
        terms["remote"]=["remote sensing","earth observation","satellite imagery","satellite image","geospatial","aerial image","hyperspectral","遥感","地球观测","卫星影像","高光谱"]
        terms["world"]=["world model","world modeling","world modelling","world simulator","世界模型","世界模拟器"]
        terms["vlm"]=terms["vlm"][:6]
        cls.rules["watchlist"]["models"]=cls.rules["watchlist"]["models"][:13]
        cls.rules["watchlist"]["datasets"]=cls.rules["watchlist"]["datasets"][:12]

    def test_evidence_and_roles(self):
        self.assertEqual(len(self.papers), 353)
        self.assertEqual(Counter(x["evidence"] for x in self.papers), {"E0": 77, "E1": 276})
        for x in self.papers:
            self.assertEqual(bool((x["abstract"] or "").strip()), x["evidence"] == "E1")
            self.assertIsNone(x["publication_status"])
            self.assertEqual(x["grade"], "U")

    def test_replay(self):
        # This calibration must not reclassify the accepted sample.
        for x in self.papers + self.news:
            with self.subTest(entry=x["id"]):
                replay = classify(x, self.rules, historical=True)
                self.assertIsNotNone(replay)
                self.assertEqual(replay, {key: x[key] for key in replay})
        for x in self.news:
            self.assertEqual(news_category(x, self.rules) or "专题动态", x["category"])

    def test_topic_distribution(self):
        # Unique per query, E1, title-only match count, truncated source queries.
        expected = [(30,30,10,3), (46,34,25,3), (48,37,24,3), (45,37,35,3), (20,15,16,1),
                    (38,32,33,3), (29,18,21,2), (39,34,35,3), (25,16,19,2), (36,26,19,2)]
        titles = {x["id"]: classify({"title": x["title"]}, self.rules)["queries"] for x in self.papers}
        actual = []
        for t in self.meta["topics"]:
            topic = t["topic"]
            rows = [x for x in self.papers if topic in x["matched_topics"]]
            actual.append((len(rows), sum(x["evidence"] == "E1" for x in rows),
                           sum(topic in titles[x["id"]] for x in rows),
                           sum(a["limited"] for a in self.audits if a["topic"] == topic)))
        self.assertEqual(actual, expected)
        self.assertEqual(Counter(len(x["matched_topics"]) for x in self.papers), {1: 350, 2: 3})

    def test_retained_merge_evidence(self):
        per_query, pairs = Counter(), Counter()
        for paper in self.papers:
            obs = paper["observations"]
            per_query.update(o["audit"] for o in obs)
            if len(obs) == 1:
                continue
            self.assertEqual(len(obs), 2)
            left, right = obs
            common = set(identity(left)[0]) & set(identity(right)[0])
            pair = tuple(sorted((left["source"], right["source"])))
            prefix = "arxiv:" if "arxiv" in pair else "doi:"
            self.assertTrue(any(k.startswith(prefix) for k in common))
            pairs[pair] += 1
        self.assertEqual(pairs, {("arxiv","arxiv"): 2, ("arxiv","hf"): 4, ("crossref","pubmed"): 2})
        # Accounting gap, not a ninth independently identified duplicate.
        gaps = [(i, a["source"], a["topic"], a["kept"], per_query[i])
                for i, a in enumerate(self.audits) if a["source"] in ("arxiv","hf","crossref","pubmed")
                and a["kept"] != per_query[i]]
        self.assertEqual(gaps, [(17, "crossref", "Hyperspectral Image Classification", 9, 8)])
        self.assertEqual(sum(per_query.values()), 361)

    def test_truncated_queries_and_empty_terms(self):
        truncated = [a for a in self.audits if a["limited"]]
        self.assertEqual(Counter(a["source"] for a in truncated), {"arxiv":9,"crossref":10,"pubmed":6})
        for a in truncated:
            self.assertGreater(a["total"], a["returned"])
            self.assertEqual(a["returned"], 16)
        zero = [a for a in self.audits if a["returned"] == 0]
        self.assertEqual(len(zero), 3)
        for a in zero:
            call, = a["calls"]
            params = parse_qs(urlsplit(call["url"]).query)
            self.assertEqual((a["source"], a["status"], call["status"], a["total"]),
                             ("pubmed", "ok", 200, 0))
            self.assertEqual(params["term"], [f'"{a["query"]}"[Title/Abstract]'])
            self.assertEqual(params["datetype"], ["pdat"])

    def test_news_scope(self):
        self.assertEqual(Counter(x["source"] for x in self.news), {"msr":3, "hf_blog":19})
        self.assertEqual(sum(bool(x["directions"]) for x in self.news), 4)
        self.assertEqual(sum(bool(x["abstract"]) for x in self.news), 3)
        self.assertEqual(len({normalized(x["title"]) for x in self.news}), 22)
        self.assertEqual(len({x["url"] for x in self.news}), 22)
