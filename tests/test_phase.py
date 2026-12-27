"""Regression checks for verifiable public source material."""
import unittest
from paperfathom import quality
from paperfathom.ai import sha
from paperfathom.classifier import load_rules


class Research(unittest.TestCase):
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
