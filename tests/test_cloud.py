import re
import unittest
from xml.etree import ElementTree as ET
from paperfathom.classifier import ROOT


class Cloud(unittest.TestCase):
    def test_deployment_contract(self):
        text=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        for word in ["workflow_dispatch:", "schedule:", "ref: public-data", "branches: [main]",
                     "pages: write", "id-token: write", "path: site", "github-pages",
                     "cancel-in-progress: false","verify", "paperfathom restore","paperfathom update"]:
            self.assertIn(word,text)
        self.assertLess(text.index("paperfathom restore"),text.index("paperfathom update"))
        self.assertLess(text.index("publish --archive"),text.index("git push"))
        self.assertNotIn("--force",text)
        self.assertNotIn("pull_request_target",text)
        self.assertIn("git merge-base --is-ancestor",text)
        self.assertIn("hashlib.sha256(raw).hexdigest()",text)
        self.assertIn("if: inputs.restore_revision == ''",text)

    def test_isolate_unsafe_item(self):
        from paperfathom.pipeline import screen
        from paperfathom.classifier import load_rules
        bad=dict(title="Computer vision "+"Q:"+chr(47)+"temp",source="arxiv")
        good=dict(title="Computer vision",source="arxiv")
        audits, selected, _ = screen([("Computer Vision",[bad,good],dict(source="arxiv"))],load_rules())
        self.assertEqual(len(selected),1)
        self.assertEqual(audits[0]["rejected"]["unsafe_metadata"],1)

    def test_relative_assets(self):
        html=(ROOT/"web/index.html").read_text("utf8")
        for target in re.findall(r'(?:src|href)="([^"]+)"',html):
            self.assertTrue(target.startswith("./"))
            self.assertTrue(target=="./rss.xml" or (ROOT/"web"/target).is_file())
        self.assertTrue(ET.parse(ROOT/"web/mark.svg").getroot().tag.endswith("svg"))
