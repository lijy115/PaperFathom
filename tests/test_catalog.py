import unittest

from paperfathom.catalog import connect, consolidate, doi_key
from paperfathom.classifier import load_rules


def paper(source="crossref", **values):
    return dict(title="Computer Vision", source=source, url="https://example.org/" + source, **values)


class Catalog(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.rules = load_rules()

    def merge(self, *rows, day="2026-01-01"):
        return consolidate(self.db, [(x, "Computer Vision", i) for i, x in enumerate(rows)],
                           day, self.rules)

    def test_doi(self):
        self.assertEqual(doi_key("  https://doi.org/10.1234%2FA.B  "), "10.1234/a.b")
        self.assertIsNone(doi_key("no ID"))

    def test_same_doi_across_sources(self):
        rows, conflicts = self.merge(paper(doi="10.1234/AA"),
                                     paper("pubmed", pmid="123", doi="doi:10.1234/aa", abstract="text"))
        self.assertFalse(conflicts)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evidence"], "E1")
        self.assertEqual(rows[0]["grade"], "U")
        self.assertIsNone(rows[0]["first_public_at"])
        self.assertEqual(len(rows[0]["observations"]), 2)

    def test_preprint_and_first_seen(self):
        v1 = paper("arxiv", arxiv_id="2601.99999v1")
        rows, _ = self.merge(v1, paper("hf", arxiv_id="2601.99999"),
                              paper(doi="10.48550/arXiv.2601.99999"))
        self.assertEqual(len(rows), 1)
        update, _ = self.merge(paper("arxiv", arxiv_id="2601.99999v2"), day="2026-01-04")
        self.assertEqual(update[0]["id"], rows[0]["id"])
        self.assertEqual(update[0]["first_seen_at"], "2026-01-01")
        self.assertEqual(update[0]["version"], "v2")

    def test_ambiguous_identity(self):
        rows, conflicts = self.merge(paper(doi="10.1234/a"), paper("pubmed", doi="10.1234/b", pmid="2"),
                                     paper("arxiv", doi="10.1234/a", pmid="2"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(conflicts), 1)
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
