import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from paperfathom.classifier import ROOT
from paperfathom.pipeline import inspect_text, run, snapshot, verify


def fixture(args):
    name, _, queries, end, _ = args
    title = "Computer vision research"
    row = {"source": name, "url": "https://example.org/test", "title": title}
    if name in ("hf_blog", "msr"):
        row.update(kind="news", published_at="2026-01-01")
    elif name in ("pubmed", "crossref"):
        row.update(doi="10.9999/test")
    else:
        row.update(arxiv_id="2601.99999")
    label = queries[0][0] if name in ("arxiv", "crossref", "pubmed") else None
    audit = dict(source=name, start=str(end), end=str(end), query=label, calls=[],
                 warnings=[], limited=False, status="ok", returned=1)
    return [(label, [row], audit)]


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "迁移 work"
        shutil.copytree(ROOT / "rules", self.root / "rules")
        shutil.copyfile(ROOT / "VERSION", self.root / "VERSION")

    def build(self):
        return run(root=self.root, end=date(2026, 1, 3), fetch=fixture)

    def test_identity_replay_and_migration(self):
        first, meta = self.build()
        self.assertEqual(meta["totals"]["paper"]["unique"], 2)
        self.assertEqual(meta["totals"]["paper"]["merged"], 2)
        self.assertEqual(meta["totals"]["news"]["unique"], 1)
        self.assertEqual(meta["topics"][0]["unique"], 2)
        second, _ = self.build()
        self.assertNotEqual(first, second)

        def seen(folder):
            return {x["id"]:x["first_seen_at"] for x in
                    json.loads((folder / "papers.json").read_text("utf-8"))}

        self.assertEqual(seen(first), seen(second))
        path, count = snapshot(self.root)
        self.assertEqual(count, 3)
        self.assertTrue((self.root / path / "SHA256SUMS").exists())
        moved = self.root.parent / "second directory"
        shutil.copytree(self.root, moved)
        self.assertGreater(verify(moved), 10)
        self.assertEqual(seen(first), seen(run(root=moved, fetch=fixture)[0]))

    def test_tamper(self):
        folder, _ = self.build()
        (folder / "report.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            verify(self.root)

    def test_missing_manifest(self):
        folder, _ = self.build()
        (folder / "SHA256SUMS").unlink()
        with self.assertRaisesRegex(ValueError, "manifest"):
            verify(self.root)

    def test_empty_and_failure_are_separate(self):
        def missing(args):
            label, _, audit = fixture(args)[0]
            audit.update(returned=0)
            if args[0] == "pubmed":
                audit.update(warnings=["HTTP 429"], status="failed")
            return [(label, [], audit)]
        folder, meta = run(root=self.root, fetch=missing)
        self.assertEqual(meta["health"]["pubmed"]["statuses"], {"failed": 1})
        self.assertEqual(meta["health"]["hf"]["statuses"], {"ok": 1})
        self.assertEqual(meta["totals"]["paper"]["unique"], 0)
        self.assertTrue((folder / "report.md").is_file())
        verify(self.root)

    def test_failed_output_keeps_previous(self):
        good, _ = self.build()
        with patch("paperfathom.pipeline.write_batch", side_effect=OSError()):
            self.assertRaises(OSError, self.build)
        self.assertEqual(list(good.parent.iterdir()), [good])
        verify(self.root)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            run(root=self.root, days=0, fetch=fixture)
        with self.assertRaises(ValueError):
            run(root=self.root, pages=11, fetch=fixture)
        with self.assertRaises(ValueError):
            snapshot(self.root)

    def test_restored_math_is_not_a_network_path(self):
        from paperfathom.pipeline import _inspect_cell
        value = {"ai": {"abstract_zh": "夹角（" + chr(92) + "alpha）为 360^" + chr(92) + "circ。"}}
        for ascii_only in (True, False):
            _inspect_cell(json.dumps(value, ensure_ascii=ascii_only))
        with self.assertRaisesRegex(ValueError, "local-path"):
            inspect_text(json.dumps(value))

    def test_escaped_paths_and_credentials_are_never_skipped(self):
        from paperfathom.pipeline import _inspect_cell
        back, slash = chr(92), chr(47)
        for path in (back * 2 + "host" + back + "share", "Q:" + back + "work",
                     slash + "home" + slash + "user", "file:" + slash * 3 + "item"):
            encoded = "".join(back + "u%04x" % ord(c) for c in path)
            for text in (json.dumps([{"ai": [path]}]), '{"' + encoded + '":1}',
                         '{"fields":["' + encoded + '"]}', json.dumps(path)):
                with self.assertRaisesRegex(ValueError, "local-path"):
                    _inspect_cell(text)
        with self.assertRaisesRegex(ValueError, "credential"):
            _inspect_cell('{"api' + back + 'u005fkey":"' + "x" * 18 + '"}')
        with self.assertRaisesRegex(ValueError, "duplicate database key"):
            _inspect_cell('{"value":"' + back + 'u4e00","value":2}')
        with self.assertRaisesRegex(ValueError, "local-path"):
            _inspect_cell('{"bad":"Q:' + back + 'work')

    def test_database_scan_reads_legacy_json_and_detects_real_paths(self):
        import sqlite3
        from contextlib import closing
        from paperfathom.pipeline import scan_database
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "replay.sqlite3"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE entries(payload text)")
                db.execute("INSERT INTO entries VALUES (?)", (json.dumps({"math": chr(92) + "circ。"}),))
            scan_database(path)
            with closing(sqlite3.connect(path)) as db, db:
                network = chr(92) * 2 + "test" + chr(92) + "documents"
                db.execute("INSERT INTO entries VALUES (?)", (json.dumps({"restored": [network]}),))
            with self.assertRaisesRegex(ValueError, "local-path"):
                scan_database(path)

    def test_privacy_scan(self):
        slash = chr(47)
        for text in ("Q:" + slash + "work", chr(92)*2+"host"+chr(92)+"share",
                     "file:" + slash*3+"item", slash+"home"+slash+"user",
                     "sk-" + "x"*25, "api_key=" + "x"*12):
            with self.assertRaises(ValueError):
                inspect_text(text)
        inspect_text("https://example.org/doi/10.9999/1")

    def test_full_release_scan_across_blocks_and_case_variants(self):
        from paperfathom.pipeline import _credential, SECRET
        body = "x" * 25
        padding = "." * 65536
        entries = [prefix + body for prefix in ("GHp_", "gho_", "ghu_", "ghs_", "ghr_",
                                                "gİthub_pat_", "ſK-", "sk-")]
        entries.extend(key + '" : "' + body for key in ("APIKEY", "apı-key", "api_key", "PASSWORD",
                                                         "aUtHorizaTion", "access_token"))
        entries.extend(("-" * 5 + "BEGIN PRIVATE KEY", "-" * 5 + "BEGIN RSA PRIVATE KEY",
                        "password" + " " * 70000 + "=" + body))
        for entry in entries:
            for size in (255, 65525, 65534, 65535, 65536):
                text = padding[:size] + entry
                match = SECRET.search(text)
                self.assertIsNotNone(match)
                self.assertEqual(_credential(text).span(), match.span())
        first = padding + "\n" + entries[-1] + "\n" + entries[0]
        with self.assertRaisesRegex(ValueError, "^credential line 2$"):
            inspect_text(first)
        inspect_text(padding + "API reference, authorization pending, password policy, github_pat_")

    def test_full_release_paths_preserve_diagnostic_location(self):
        slash, back = chr(47), chr(92)
        values = ["Q:" + slash, "xFILE:" + back, "ı:" + slash, back * 2 + "host" + back + "share"]
        values.extend(slash + root + slash for root in (
            "Home", "root", "Users", "TMP", "private", "var", "opt", "mnt", "usr", "etc"))
        for text in values:
            with self.assertRaisesRegex(ValueError, "^local-path line 3$"):
                inspect_text("https://example.org/\n\n" + text)
        inspect_text("https://example.org/users/person " + back * 3 + "host" + back + "share")
