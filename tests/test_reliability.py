import io
import json
import socket
import ssl
import unittest
from datetime import date
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from paperfathom.classifier import load_rules
from paperfathom.collector import Client, category, collect
from paperfathom.pipeline import by_source
from paperfathom.catalog import connect
from paperfathom.tracker import diagnostics, remember, pending


class Recovery(unittest.TestCase):
    def setUp(self):
        self.rules = load_rules()["sources"]
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def test_isolated_throttle(self):
        from paperfathom.pipeline import isolated_failure
        recent={"arxiv":{"continuation":True,"statuses":{"failed":1}}}
        old={"arxiv":{"statuses":{"ok":1}},"hf":{"statuses":{"ok":2}}}
        self.assertTrue(isolated_failure(recent,old))
        self.assertFalse(isolated_failure(recent,{}))
        self.assertFalse(isolated_failure(recent,{"arxiv":old["arxiv"]}))
        recent["arxiv"]["continuation"]=False
        self.assertFalse(isolated_failure(recent,old))

    def test_error_taxonomy(self):
        for exc, expected in [(URLError(socket.gaierror()), "dns"), (ssl.SSLError(), "tls"),
                              (TimeoutError(), "timeout"), (ValueError(), "parse")]:
            self.assertEqual(category(exc),expected)
        self.rules["request_budget"] = 0
        _, scan = collect(Client(self.rules),"arxiv",date.today(),date.today(),"vision")
        self.assertTrue(scan["deferred"])
        self.assertEqual(scan["error"],"budget")

    def test_listing_lag_preserves_earlier_days(self):
        bad = HTTPError("https://example.org",400,"",{},io.BytesIO(b'must be less than or equal to'))
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value.status = 200
        response.__enter__.return_value.read.side_effect = [b'[]',b'[{"paper":{"id":"2601.12345","title":"a"}}]']
        with patch("paperfathom.collector.urlopen",side_effect=[bad,response,response]), patch("time.sleep"):
            result = by_source(("hf",self.rules,[],date(2026,1,3),7))
        scans = [a for _,_,a in result]
        self.assertEqual([a["returned"] for a in scans],[0,0,1])
        self.assertEqual(scans[0]["error"],"listing_delay")
        stamp = "2026-01-03T00:00:00+00:00"
        h = diagnostics(self.db,"hf",scans,stamp,"a")
        self.assertEqual(h["state"],"partial")
        remember(self.db,dict(batch="a",collected_at=stamp,health={"hf":h},audits=scans))
        self.assertEqual(pending(self.db)["hf",""],[["2026-01-03","2026-01-03",0]])
        second = diagnostics(self.db,"hf",scans[:1],stamp,"b")
        self.assertEqual(second["last_success"],h["last_success"])
        self.assertEqual(second["failures"],1)

    def test_retry_after_circuit_breaker(self):
        bad = HTTPError("https://example.org",429,"",{"Retry-After":"120"},None)
        c = Client(self.rules)
        with patch("paperfathom.collector.urlopen",side_effect=bad) as request:
            for _ in range(2):
                self.assertEqual(collect(c,"arxiv",date.today(),date.today(),"vision")[1]["error"],"throttled")
            self.assertEqual(request.call_count,1)
