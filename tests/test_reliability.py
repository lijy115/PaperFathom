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

    def test_rejected_future_listing_waits_for_utc_without_blocking_other_dates(self):
        from datetime import datetime
        from paperfathom.pipeline import defer_papers
        rejected = "2027-01-02"
        stamp = "2027-01-01T21:00:00+00:00"
        scan = dict(source="hf", status="failed", error="listing_delay", limited=False,
                    start=rejected, end=rejected, returned=0, calls=[{"retry_after": 90}])
        state = {"hf": {"errors":{"listing_delay":1}}}
        remember(self.db,dict(batch="lag",collected_at=stamp,health=state,audits=[scan]))
        ticket = state["hf"]["queue"][0]
        self.assertEqual(ticket["retry"],"2027-01-02T00:00:00+00:00")
        self.rules["catchup"] = pending(self.db)
        end=date.fromisoformat(rejected)
        for when,count in (("2027-01-01T23:59:59+00:00",0),(ticket["retry"],1)):
            defer_papers(self.rules,self.db,datetime.fromisoformat(when))
            with patch("paperfathom.pipeline.collect",return_value=([],{})) as fetch:
                by_source(("hf",self.rules,[],end,7))
            dates = [q.args[2] for q in fetch.call_args_list]
            self.assertEqual(dates.count(end),count)
            self.assertIn(date(2026,12,31),dates)
            self.assertIn(date(2027,1,1),dates)
        self.assertEqual(pending(self.db),{("hf",""):[[rejected,rejected,0]]})
        # A longer server wait wins even when the UTC date has become available.
        scan["calls"][0]["retry_after"]=14400
        remember(self.db,dict(batch="server",collected_at=stamp,health=state,audits=[scan]))
        self.assertEqual(state["hf"]["queue"][0]["retry"],"2027-01-02T01:00:00+00:00")

    def test_delta_does_not_replay_held_listings_or_restart_existing_pages(self):
        from paperfathom.health import resume
        from datetime import datetime, timezone, timedelta
        days=["2026-12-31","2027-01-01","2027-01-02"]
        delay=[days[1],days[1],0]
        paged=[days[0],days[0],50]
        later=(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat()
        self.rules.update(catchup={("hf",""):[delay,paged]},include_delta=True,
                          supplement={"hf":"retry"},last_ok={("hf",""):"2026-12-29"},
                          history={"hf":{"queue":[dict(topic="",window=delay,retry=later)]}})
        with patch("paperfathom.collector.collect",side_effect=lambda *args:([],{})) as fetch:
            resume(Client(self.rules),"hf",self.rules,[],date.fromisoformat(days[2]))
        requested=[(str(q.args[2]),str(q.args[3]),q.args[5]) for q in fetch.call_args_list]
        self.assertCountEqual(requested,[("2026-12-30","2026-12-30",0),
                                        (days[0],days[0],50),(days[2],days[2],0)])

    def test_retry_after_circuit_breaker(self):
        bad = HTTPError("https://example.org",429,"",{"Retry-After":"120"},None)
        c = Client(self.rules)
        with patch("paperfathom.collector.urlopen",side_effect=bad) as request:
            for _ in range(2):
                self.assertEqual(collect(c,"arxiv",date.today(),date.today(),"vision")[1]["error"],"throttled")
            self.assertEqual(request.call_count,1)
