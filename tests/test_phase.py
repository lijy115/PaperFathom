"""Regression checks for verifiable public source material."""
import unittest
from paperfathom import quality
from paperfathom.ai import sha
from paperfathom.classifier import load_rules


class Research(unittest.TestCase):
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
