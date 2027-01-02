"""Offline checks for the live-feed adapters and per-source state transitions."""
import json
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from paperfathom import collector, tracker
from paperfathom.classifier import load_rules


NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
DAY = NOW.date()
VALIDATORS = {"ETag": 'W/"bc-75"', "Last-Modified": "Thu, 01 Jan 2026 09:00:00 GMT"}
RSS = b"""<rss><channel><item><title>Robotics platform</title>
    <link>https://example.org/page?utm_source=rss</link>
    <description>Data &amp; code for &lt;b&gt;robots&lt;/b&gt;.</description>
    <pubDate>Thu, 01 Jan 2026 08:00:00 +0800</pubDate></item></channel></rss>"""


def policy(*names):
    data = load_rules()["sources"]
    specs = {**data["sources"], **data["daily_feeds"], **data["extensions"]}
    data["sources"] = {k: specs[k] for k in names}
    return data


def scan(content):
    client = collector.Client(policy("techcrunch"))
    with patch.object(client, "get", return_value=content):
        return collector.collect(client, "techcrunch", DAY, DAY)


class LiveFeeds(unittest.TestCase):
    def test_channels_keep_unique_ids_and_group_same_owner(self):
        data = load_rules()["sources"]
        rows = [k for group in ("sources", "daily_feeds", "extensions")
                for k, s in data[group].items() if s["kind"] == "news"]
        specs = policy(*rows)["sources"]
        self.assertEqual(len(rows), len(specs))
        self.assertEqual(len({s["url"] for s in specs.values()}), len(rows))
        self.assertGreaterEqual(len({s["org"] for s in specs.values()}), 60)
        self.assertEqual(specs["ars"]["org"], specs["wired"]["org"])
        self.assertEqual(specs["deepmind"]["org"], specs["google"]["org"])
        self.assertEqual({k for k,v in specs.items() if not v["enabled"]},{"bbc"})
        for spec in specs.values():
            for key in ("org", "homepage", "source_type", "category", "language", "priority"):
                self.assertTrue(spec[key])
            self.assertIsInstance(spec["enabled"],bool)
            if not spec["enabled"]:
                self.assertEqual(spec["hold"],"metadata_permission")
                self.assertTrue(spec["terms"].startswith("https://"))

    def test_rss_evidence_and_link_cleaning(self):
        rows, audit = scan(RSS)
        self.assertEqual(audit["status"], "ok")
        self.assertEqual(rows[0]["url"], "https://example.org/page")
        self.assertIn("Data & code", rows[0]["abstract"])
        self.assertNotIn("<", rows[0]["abstract"])
        real = "https://example.org/article?id=73"
        self.assertEqual(collector.feed_link(real), real)
        self.assertEqual(collector.feed_link("https://example.org/news?at_campaign=feed&at_medium=rss"),
                         "https://example.org/news")
        self.assertIsNone(collector.feed_link("https://user@example.org/article"))

    def test_mixed_languages_and_no_summary(self):
        first = RSS.split(b"<item>")[1].split(b"</item>")[0]
        zh = first.replace(b"Robotics platform", "机器人开源计划".encode())
        zh = zh.split(b"<description>")[0] + zh.split(b"</description>")[1]
        rows, audit = scan(RSS.replace(b"</channel>", b"<item>" + zh + b"</item></channel>"))
        self.assertEqual(audit["total"], 2)
        self.assertEqual([r["title"] for r in rows], ["Robotics platform", "机器人开源计划"])
        self.assertEqual(rows[1]["abstract"], "")

    def test_feed_citations_are_explicit_public_links(self):
        refs = ["https://arxiv.org/abs/2612.01234v2", "https://github.com/lab/model",
                "https://huggingface.co/datasets/lab/samples", "https://huggingface.co/lab/weights"]
        links = " ".join(f'<a href="{u}">Evidence</a>' for u in refs + [refs[0]])
        for item in (f"<rss><channel><item><description><![CDATA[{links}]]></description></item></channel></rss>",
                     f'<feed xmlns="urn:atom"><entry><content><![CDATA[{links}]]></content></entry></feed>'):
            self.assertEqual(next(collector.parse_rss(item.encode()))["references"], refs)
        for link in ("http://github.com/lab/a", "https://github.com/lab/a/issues/1",
                     "https://example.org/?url=https://github.com/lab/a",
                     "https://huggingface.co/lab/m?download=1", "https://github.com.example.org/lab/a",
                     "https://arxiv.org/abs/not-a-paper"):
            self.assertEqual(collector.cited_resources(link), [])
        many = " ".join(f"https://github.com/lab/sample{i}" for i in range(20))
        self.assertEqual(len(collector.cited_resources(many)), 12)
        self.assertFalse(collector.cited_resources(" " * 8192 + many))

    def test_contact_details_not_forwarded_for_reading(self):
        contact = b"reader" + b"@" + b"example.org"
        rows, _ = scan(RSS.replace(b"Data", contact))
        self.assertEqual(rows[0]["abstract"], "")
        rows, _ = scan(RSS.replace(b"Robotics", contact))
        self.assertFalse(rows)

    def test_updated_is_not_published(self):
        item = b"""<feed xmlns="urn:atom"><entry><title>Change</title>
            <updated>2026-01-01T10:00:00Z</updated>
            <link href="https://example.org/a"/><content>Summary</content></entry></feed>"""
        row = next(collector.parse_rss(item))
        self.assertIsNone(row["published_at"])
        self.assertEqual(row["source_updated_at"], "2026-01-01T10:00:00+00:00")
        self.assertEqual(row["abstract"], "Summary")
        self.assertEqual(scan(item)[1]["status"], "failed")

    def test_rdf_utc_and_untrusted_dates(self):
        item = b"""<rdf:RDF xmlns:rdf="urn:rdf" xmlns:dc="urn:dc" xmlns="urn:rss">
            <channel/><item><dc:date>2025-12-31\nT20:00:00\nZ</dc:date></item></rdf:RDF>"""
        self.assertEqual(next(collector.parse_rss(item))["published_at"], "2025-12-31T20:00:00+00:00")
        self.assertEqual(collector.feed_time("2026-01-01 08:00:00+08:00"), "2026-01-01T00:00:00+00:00")
        self.assertIsNone(collector.feed_time("2026-01-01 08:00:00"))
        self.assertIsNone(collector.feed_time("2026-02-30T08:00:00Z"))
        self.assertIsNone(collector.feed_time("Thu, 01 Jan 2026 08:00:00"))

    def test_releases_publication_and_scope(self):
        sample = dict(name="OpenCV", tag_name="v1", published_at="2026-01-01T01:00:00Z",
                      created_at="2025-01-04T01:00:00Z", body="Release notes",
                      html_url="https://github.com/opencv/opencv/releases/tag/v1")
        payload = json.dumps([sample, dict(sample, draft=True), dict(sample, prerelease=True),
                              dict(sample, html_url="https://github.com/other/app/releases/tag/v1")])
        spec = policy("cvlib")["sources"]["cvlib"]
        rows = list(collector.parse_releases(payload, spec["url"]))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["published_at"][:10], str(DAY))
        self.assertEqual(rows[0]["abstract"], "Release notes")
        refs = "https://github.com/lab/model"
        sample["body"] = f"See [implementation]({refs})"
        self.assertEqual(next(collector.parse_releases(json.dumps([sample]), spec["url"]))["references"], [refs])

    def test_empty_window_distinct_from_invalid_feed(self):
        stale = RSS.replace(b"01 Jan 2026", b"01 Jan 2015")
        rows, state = scan(stale)
        self.assertEqual((rows, state["status"], state["total"]), ([], "ok", 1))
        for broken in (b"<rss><channel/></rss>", b"<html/>", b"", RSS.replace(b"2026", b"9999")):
            self.assertEqual(scan(broken)[1]["status"], "failed")

    def test_priority_backoff_recovery_and_endpoint_change(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(tracker.DDL)
            # A broken source does not pause other sources or inhibit the paper jobs.
            previous = dict(next_retry=(NOW + timedelta(hours=1)).isoformat(), failures=5)
            db.execute("INSERT INTO runs VALUES (?,?,?)", ("a", str(NOW), json.dumps({"ars": previous})))
            data = policy("ars", "openai", "verge", "appleml", "arxiv")
            data["sources"]["verge"]["enabled"] = False
            collector.prepare_feeds(data, db, NOW, light=True)
            self.assertEqual(set(data["sources"]), {"openai", "arxiv"})
            data = policy("ars")
            collector.prepare_feeds(data, db, NOW + timedelta(hours=1), light=True)
            self.assertIn("ars", data["sources"])
            self.assertNotIn("validators", data["sources"]["ars"])
            self.assertEqual(data["sources"]["ars"].get("window", data["feed_days"]), data["feed_days"])
            previous.update(feed_url="https://example.org/old", validators=VALIDATORS)
            db.execute("INSERT INTO runs VALUES (?,?,?)", ("b", str(NOW), json.dumps({"ars": previous})))
            collector.prepare_feeds(data, db, NOW)
            self.assertIn("ars", data["sources"])
            self.assertNotIn("validators", data["sources"]["ars"])

    def test_conditional_headers_and_daily_recheck(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(tracker.DDL)
            client = collector.Client(policy("ars"))
            response = MagicMock(status=200, headers=dict(VALIDATORS, Cookie="not retained"))
            response.read.return_value = RSS
            with patch("paperfathom.collector.urlopen") as get:
                get.return_value.__enter__.return_value = response
                _, audit = collector.collect(client, "ars", DAY, DAY)
            state = dict(last_success=NOW.isoformat(), last_parsed=NOW.isoformat(), checked_at=NOW.isoformat())
            collector.feed_health(client.policy, "ars", [dict(audit, kept=1)], NOW.isoformat(), state)
            self.assertEqual(state["validators"], VALIDATORS)
            self.assertEqual((state["parsed_count"], state["relevant_count"]), (1, 1))
            db.execute("INSERT INTO runs VALUES (?,?,?)", ("a", str(NOW), json.dumps({"ars": state})))
            data = policy("ars")
            collector.prepare_feeds(data, db, NOW + timedelta(hours=1))
            self.assertEqual(data["sources"]["ars"]["window"], 3)
            with patch("paperfathom.collector.urlopen", side_effect=HTTPError("https://example.org",304,"",{},None)) as get:
                rows, audit = collector.collect(collector.Client(data), "ars", DAY, DAY)
                headers = dict(get.call_args.args[0].header_items())
                self.assertEqual(headers["If-none-match"], VALIDATORS["ETag"])
                self.assertEqual(headers["If-modified-since"], VALIDATORS["Last-Modified"])
            self.assertEqual((rows, audit["status"]), ([], "unchanged"))
            collector.feed_health(data, "ars", [audit], NOW.isoformat(), state)
            self.assertEqual(state["state"], "unchanged")
            self.assertEqual(state["validators"], VALIDATORS)
            collector.prepare_feeds(data, db, NOW + timedelta(days=1))
            self.assertNotIn("validators", data["sources"]["ars"])

    def test_invalid_validators_not_forwarded(self):
        self.assertEqual(collector.feed_validators({"ETag": '"a"\r\nOther: 1', "Last-Modified": "future"}), {})
        self.assertEqual(collector.feed_validators({"ETag": '"' + "a"*97 + '"'}), {})

    def test_material_replay_survives_light_304_failure_and_archive_restore(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(tracker.DDL)
            def tick(minutes, light):
                data = policy("ars", "verge")
                collector.prepare_feeds(data, db, NOW + timedelta(minutes=minutes), light=light)
                return data

            def store(data, minute, status):
                stamp = (NOW + timedelta(minutes=minute)).isoformat()
                health = {}
                for name in ("ars", "verge"):
                    state = dict(last_success=stamp, last_parsed=stamp)
                    sample = dict(start="2025-12-30", status=status, calls=[dict(validators=VALIDATORS)],
                                  kept=int(name == "ars" and status == "ok"))
                    collector.feed_health(data, name, [sample], stamp, state)
                    health[name] = state
                # Each cloud job receives only the latest sanitized source receipts.
                db.execute("DELETE FROM runs")
                db.execute("INSERT INTO runs VALUES (?,?,?)", ("restored", stamp, json.dumps(health)))
                self.assertNotIn("abstract", json.dumps(health))
                return health

            first = store(tick(0, True), 0, "ok")
            self.assertEqual(first["ars"]["replay_from"], "2025-12-30")
            self.assertNotIn("replay_from", first["verge"])
            second = tick(30, True)
            self.assertEqual(second["sources"]["ars"]["validators"], VALIDATORS)
            store(second, 30, "unchanged")
            full = tick(60, False)
            self.assertNotIn("validators", full["sources"]["ars"])
            self.assertEqual(full["sources"]["verge"]["validators"], VALIDATORS)
            self.assertEqual(store(full, 60, "failed")["ars"]["replay_from"], "2025-12-30")
            full = tick(90, False)
            self.assertNotIn("validators", full["sources"]["ars"])
            self.assertNotIn("replay_from", store(full, 90, "ok")["ars"])
            self.assertEqual(tick(120, False)["sources"]["ars"]["validators"], VALIDATORS)

    def test_github_limit_is_distinct_from_a_permission_error(self):
        conf = policy("cvlib")
        url = conf["sources"]["cvlib"]["url"]
        start = int(NOW.timestamp())
        for headers, reason, delay in [
                ({"X-RateLimit-Remaining": "17"}, "denied", 0),
                ({"X-RateLimit-Reset": str(start + 91)}, "denied", 0),
                ({"X-RateLimit-Remaining": "0", "x-ratelimit-reset": str(start + 91)}, "throttled", 92),
                ({"Retry-After": "73"}, "throttled", 74),
                ({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "unknown"}, "throttled", 3601)]:
            with self.subTest(headers=headers), patch("paperfathom.collector.time.time", return_value=start), patch(
                    "paperfathom.collector.urlopen", side_effect=HTTPError(url, 403, "", headers, None)) as send:
                rows, audit = collector.collect(collector.Client(conf), "cvlib", DAY, DAY)
                self.assertEqual((rows, send.call_count, audit["error"]), ([], 1, reason))
                call = audit["calls"][0]
                self.assertEqual(call["retry_after"], delay)
                self.assertEqual(call.get("release_pause"), start + delay if delay else None)

    def test_release_pause_survives_restoration_without_faking_a_poll(self):
        start = int(NOW.timestamp())
        data = policy("cvlib", "torchrel", "ars")
        reply = MagicMock()
        reply.__enter__.return_value.status = 200
        reply.__enter__.return_value.read.return_value = b"[]"
        reply.__enter__.return_value.headers = {
            "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(start + 89), "X-Trace": "not-public"}
        visited = []
        def poll(job):
            visited.append(job[0])
            return [(None, *collector.collect(collector.Client(data), job[0], DAY, DAY))]
        with patch("paperfathom.collector.time.time", return_value=start), patch(
                "paperfathom.collector.urlopen", return_value=reply):
            result = list(collector.release_batches([(k,data) for k in data["sources"]], poll))
        self.assertEqual(visited, ["cvlib"])
        self.assertEqual(len(result), 1)
        audit = result[0][2]
        state = {}
        collector.feed_health(data, "cvlib", [audit], NOW.isoformat(), state)
        self.assertEqual(state["release_pause"], start + 90)
        self.assertEqual(state["http_status"], 200)
        self.assertNotIn("not-public", json.dumps(state))
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(tracker.DDL)
            db.execute("INSERT INTO runs VALUES (?,?,?)", ("a", str(NOW), json.dumps({"cvlib": state})))
            for seconds, remaining in [(30, {"ars"}), (90, {"ars", "cvlib", "torchrel"})]:
                current = policy("cvlib", "torchrel", "ars")
                collector.prepare_feeds(current, db, NOW + timedelta(seconds=seconds))
                self.assertEqual(set(current["sources"]), remaining)

    def test_release_requests_respect_delay_across_clients(self):
        conf = policy("cvlib", "torchrel", "ars")
        jobs = [(n, conf) for n in conf["sources"]]
        with patch("paperfathom.collector.time.monotonic", return_value=100), patch(
                "paperfathom.collector.time.sleep") as pause:
            result = list(collector.release_batches(jobs, lambda job: [(None, [], {"calls": [{"status": 200}]})]))
        self.assertEqual(len(result), 2)
        pause.assert_called_once_with(conf["sources"]["cvlib"]["delay"])

    def test_unrelated_statuses_do_not_pause_release_feeds(self):
        data = policy("ars", "cvlib")
        hdr = {"X-RateLimit-Remaining": "0", "Retry-After": "180"}
        self.assertEqual(collector.release_quota(data["sources"]["ars"], 429, hdr), 0)
        other = dict(data["sources"]["cvlib"], url="https://example.org/releases")
        self.assertEqual(collector.release_quota(other, 403, hdr), 0)
        self.assertEqual(collector.category(HTTPError(other["url"], 444, "", {}, None)), "upstream")

    def test_throttle_defers_instead_of_repeated_requests(self):
        client = collector.Client(policy("ars"))
        error = HTTPError("https://example.org", 429, "", {"Retry-After": "120"}, None)
        with patch("paperfathom.collector.urlopen", side_effect=error) as request:
            _, audit = collector.collect(client, "ars", DAY, DAY)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(audit["error"], "throttled")
        self.assertEqual(audit["calls"][0]["retry_after"], 120)

    def test_timeout_retries_and_recovers(self):
        client = collector.Client(policy("ars"))
        response = MagicMock()
        response.__enter__.return_value.read.return_value = RSS
        with patch("paperfathom.collector.time.sleep"), patch(
                "paperfathom.collector.urlopen", side_effect=[TimeoutError(), response]) as request:
            rows, audit = collector.collect(client, "ars", DAY, DAY)
        self.assertEqual(request.call_count, 2)
        self.assertEqual((len(rows), audit["status"]), (1, "ok"))
