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

    def test_privacy_scan(self):
        slash = chr(47)
        for text in ("Q:" + slash + "work", chr(92)*2+"host"+chr(92)+"share",
                     "file:" + slash*3+"item", slash+"home"+slash+"user",
                     "sk-" + "x"*25, "api_key=" + "x"*12):
            with self.assertRaises(ValueError):
                inspect_text(text)
        inspect_text("https://example.org/doi/10.9999/1")
