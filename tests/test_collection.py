import gzip
import json
from paperfathom.collector import decode_body
import unittest
from datetime import date
from unittest.mock import patch
from urllib.error import HTTPError

from paperfathom.classifier import load_rules
from paperfathom.collector import (Client, collect, parse_arxiv, parse_crossref, parse_hf,
                                   parse_pubmed, parse_rss)


DAY = date(2026, 1, 2)
ATOM = b"""<feed xmlns="urn:atom"><totalResults>2</totalResults>
<entry><title>Test</title><id>https://arxiv.org/abs/2601.99999v2</id>
<published>2026-01-01T12:03:00Z</published><updated>2026-01-02T13:03:00Z</updated>
<author><name>A</name></author></entry></feed>"""
MED = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
<ArticleTitle>Study <i>A</i></ArticleTitle><Abstract><AbstractText>x</AbstractText>
<AbstractText>y</AbstractText></Abstract><Journal><JournalIssue><PubDate>
<Year>2026</Year><Month>Jan</Month></PubDate></JournalIssue></Journal>
</Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""


class Collection(unittest.TestCase):
    def setUp(self):
        self.client = Client(dict(load_rules()["sources"], page_size=1))

    def test_gzip_and_plain_feeds(self):
        rss=b"<rss><channel><item><title>Test</title></item></channel></rss>"
        for data in (rss,gzip.compress(rss)):
            self.assertEqual(next(parse_rss(decode_body(data)))["title"],"Test")

    def test_gzip_truncated(self):
        with self.assertRaises(ValueError):
            decode_body(gzip.compress(ATOM)[:-5])

    def test_gzip_limits_and_entities(self):
        for data in (gzip.compress(b"x"*500),gzip.compress(b"<!ENTITY"),b"x"*500):
            with self.assertRaises(ValueError):
                decode_body(data,limit=128)

    def test_atom(self):
        row = next(parse_arxiv(ATOM))
        self.assertEqual(row["arxiv_id"], "2601.99999v2")
        self.assertNotEqual(row["first_public_at"], row["version_at"])
        self.assertEqual(row["authors"], ["A"])

    def test_crossref(self):
        obj = {"message":{"items":[{"title":["test"],"abstract":"<p>abc</p>",
                                    "published":{"date-parts":[[2025]]}}]}}
        row = next(parse_crossref(json.dumps(obj)))
        self.assertEqual(row["abstract"], "abc")
        self.assertEqual(row["published_at"], "2025")
        self.assertIsNone(row["venue"])

    def test_pubmed_search_and_fetch(self):
        with patch.object(self.client, "get", side_effect=[
                b'{"esearchresult":{"idlist":["1"],"count":"1"}}', MED]) as send:
            rows, audit = collect(self.client, "pubmed", DAY, DAY, "vision")
            self.assertEqual(send.call_count, 2)
        self.assertEqual(audit["status"], "ok")
        self.assertEqual(rows[0]["title"], "Study A")
        self.assertEqual(rows[0]["abstract"], "x y")
        self.assertEqual(rows[0]["published_at"], "2026-01")

    def test_listing_date_is_not_publication(self):
        sample = [{"paper":{"title":"test","id":"2601.99999","publishedAt":"2026-01-01"},
                   "publishedAt":"2026-01-02"}]
        row = next(parse_hf(json.dumps(sample)))
        self.assertNotEqual(row["first_public_at"], row["listed_at"])

    def test_rss_timezone_and_unknown(self):
        rss = b"""<rss><channel><item><title>Test</title><link>https://example.org/a</link>
        <pubDate>Fri, 02 Jan 2026 01:00:00 +0800</pubDate></item><item/></channel></rss>"""
        rows = list(parse_rss(rss))
        self.assertTrue(rows[0]["published_at"].startswith("2026-01-01"))
        self.assertIsNone(rows[1]["published_at"])

    def test_pagination(self):
        with patch.object(self.client, "get", side_effect=[ATOM, ATOM.replace(b"99999", b"99998")]) as send:
            rows, audit = collect(self.client, "arxiv", DAY, DAY, "vision")
        self.assertFalse(audit["limited"])
        self.assertEqual(len(rows), 2)
        self.assertEqual([c.args[1]["start"] for c in send.call_args_list], [0, 1])
        self.assertIn('(ti:"vision" OR abs:"vision")', send.call_args.args[1]["search_query"])

    def test_partial_page_and_malformed(self):
        with patch.object(self.client, "get", side_effect=[ATOM, TimeoutError()]):
            rows, audit = collect(self.client, "arxiv", DAY, DAY, "vision")
        self.assertEqual(len(rows), 1)
        self.assertEqual(audit["status"], "partial")
        with patch.object(self.client, "get", return_value=b"<html/>"):
            self.assertEqual(collect(self.client,"arxiv",DAY,DAY,"vision")[1]["status"], "failed")

    def test_retry_and_backoff(self):
        error = HTTPError("https://example.org", 429, "", {"Retry-After":"5"}, None)
        with patch("paperfathom.collector.urlopen", side_effect=[error, TimeoutError()]) as send, \
                patch("paperfathom.collector.time.sleep") as pause:
            rows, audit = collect(self.client, "arxiv", DAY, DAY, "vision")
            self.assertEqual(send.call_count, 2)
            self.assertGreater(pause.call_args.args[0], 4)
            self.assertEqual(audit["status"], "failed")
            self.assertEqual(len(audit["calls"]), 2)
            self.assertFalse(rows)
