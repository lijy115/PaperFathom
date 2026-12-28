"""Source, date and coverage regression fixtures. No external service required."""
import unittest
from datetime import date
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError
from paperfathom import collector, health
from paperfathom.classifier import load_rules


class Sources(unittest.TestCase):
    def test_serial_cache(self):
        c=collector.Client(load_rules()["sources"])
        with patch.object(c,"request",return_value=b"feed") as get:
            c.get("arxiv",dict(a=2,b=1))
            c.get("arxiv",dict(b=1,a=2))
            self.assertEqual(get.call_count,1)

    def test_pause_on_daily_429(self):
        c=collector.Client(dict(load_rules()["sources"],incremental=True))
        err=HTTPError("https://example.org",429,"",{"Retry-After":"7"},None)
        with patch("paperfathom.collector.urlopen",side_effect=err) as invoke,patch("time.sleep"):
            for topic in ("vision","model"):
                with self.assertRaises(HTTPError):
                    c.get("arxiv",{"q":topic})
            self.assertEqual(invoke.call_count,1)
            self.assertEqual(c.calls[-1]["retry_after"],7)

    def test_atom(self):
        frame=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A &amp; B</title><link href="https://example.org"/><published>2026-12-28T02:10:00+08:00</published></entry></feed>'
        row=next(collector.parse_rss(frame))
        self.assertEqual(row["published_at"][:10],"2026-12-27")
        self.assertEqual(row["title"],"A & B")

    def test_not_modified(self):
        c=collector.Client(load_rules()["sources"])
        with patch.object(c,"get",side_effect=HTTPError("https://example.org",304,"",{},None)):
            _,audit=collector.collect(c,"msr",date(2026,12,28),date(2026,12,28))
            self.assertEqual(audit["status"],"unchanged")

    def test_neurips_track(self):
        from paperfathom.proceedings import candidates
        from paperfathom.quality import identify
        rules=load_rules()
        spec=rules["sources"]["directories"]["neurips24"]
        sample='<a title="paper title" href="/paper_files/paper/2024/hash/ab123-Abstract-Conference.html">World Models for Video</a><span class="paper-authors">A Example, B Example</span>'
        for suffix,expected in [("Conference","main"),("Datasets_and_Benchmarks_Track","dataset"),("Workshop",None)]:
            rows=list(candidates("neurips24",spec,sample.replace("Conference",suffix)))
            if not expected:
                self.assertFalse(rows)
                continue
            identify(rows[0],rules["watchlist"])
            self.assertEqual(rows[0]["track"],expected)

    def test_acl_authority(self):
        from paperfathom.proceedings import candidates
        spec=load_rules()["sources"]["directories"]["acl26"]
        sample='<strong><a href=/2026.acl-long.12/>World Models in Vision</a></strong><a href=/people/example/>A Example</a>'
        self.assertEqual(next(candidates("acl26",spec,sample))["published_at"],"2026")

    def test_precision(self):
        for value in ["2026","2026-12","2026-02-29","invalid",None]:
            self.assertEqual(health.publication_day({"date":value}),"")
        self.assertEqual(health.publication_day({"date":"2028-02-29"}),"2028-02-29")

    def test_frontier(self):
        rows=[dict(kind="paper",date=d,added="2026-12-28",id=str(i),level=2,
                   first_indexed_at="2026-12-28T01:01:01Z",version="v2",
                   version_at="2026-12-28T02:00:00Z" if i==0 else None)
              for i,d in enumerate(["2026-11-01","2026-12-22","2026-12-21","2026-12-29"])]
        with patch("paperfathom.quality.formal",return_value=True):
            stats=health.daily_counts(rows,"2026-12-28",{},dict(status="partial",source_status={}),{}, {})
        self.assertEqual(stats["frontier"],["1"])
        self.assertEqual(stats["backfill"],["0"])
        self.assertEqual(stats["versions"],["0"])

    def test_weathering(self):
        data={"msr":{"statuses":{"ok":1},"latest_content":"2026-12-01"}}
        f=health.freshness(data,[],{},dict(msr={"kind":"news"}),"2026-12-28T00:00:00+00:00")
        self.assertEqual(f["msr"]["state"],"stale")
        self.assertIsNone(f["msr"]["selected"])
