"""Publication boundaries and evidence gates. No network or production writes."""
import copy
import hashlib
import unittest

from paperfathom import publication as pub, quality, serials
from paperfathom.classifier import load_rules, normalized


def paper(uid="a", **kw):
    return dict(id=uid,title="Learning visual representations",authors=["A. Reader"],
                kind="paper",level=2,quality=dict(state="INDEXED",codes=[]),**kw)


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules=load_rules()
        cls.watch=cls.rules["watchlist"]

    def compile(self,rows):
        for x in rows:
            pub.apply(x,{},self.watch,"2026-12-28")
            quality.identify(x,self.watch)
        serials.enforce(rows,self.watch)
        return pub.manage(rows,self.watch)

    def test_platform_discovery_needs_identity(self):
        row=paper(sources=["hf"],status="preprint")
        self.assertEqual(sum(self.compile([row]).values()),0)
        self.assertEqual(row["admission_hold"],"identity")

    def test_single_identity_migrates(self):
        row=paper(arxiv_id="2401.01234",version="v1",status="preprint",first_seen_at="2024-01-01")
        self.assertEqual(self.compile([row])["preprint"],1)
        row.update(version="v2",venue="CVPR",status="accepted")
        self.assertEqual(self.compile([row]),dict(conference=1,preprint=0,journal=0))
        self.assertEqual(row["status"],"accepted")
        row.update(record_type="proceedings-article",published_at="2026-03-01")
        self.assertEqual(self.compile([row])["conference"],1)
        self.assertEqual((row["platform"],row["version"],row["id"],row["first_seen_at"]),("arXiv","v2","a","2024-01-01"))

    def test_deposited_link_and_distinct_extension(self):
        early=paper(doi="10.1101/test",platform="medRxiv",status="preprint",first_indexed_at="2025-01-05")
        late=paper("b",doi="10.1111/test",venue="Neural networks : the official journal of the International Neural Network Society",
                   published_at="2026-05-01",status="published",record_type="journal-article")
        self.assertEqual(sum(self.compile([early,late]).values()),2)
        late["linked_preprint"]=early["doi"]
        self.assertEqual(self.compile([early,late]),dict(journal=1,conference=0,preprint=0))
        self.assertEqual(late["first_indexed_at"],early["first_indexed_at"])
        self.assertEqual(early["publication_record"],"b")
        companion=paper("c",doi="10.1111/other",status="published",venue="CVPR",extension_of="b")
        self.assertEqual(sum(self.compile([early,late,companion]).values()),2)
        self.assertEqual(companion["extension_of"],"b")

    def test_miccai_camera_required(self):
        venue="Medical Image Computing and Computer Assisted Intervention – MICCAI 2026"
        x=paper(venue=venue,record_type="book-chapter",status="published",doi="10.1007/example")
        y=copy.deepcopy(x)
        self.assertEqual(sum(self.compile([x]).values()),0)
        y.update(verification=dict(camera="0001-Paper12345.html",lncs="12345",doi=y["doi"],
            title=hashlib.sha256(y["title"].encode()).hexdigest(),lead=normalized(y["authors"][0])))
        self.assertEqual(self.compile([y])["conference"],1)
        self.assertEqual((y["track"],y["venue_code"]),("main","MICCAI"))
        y["verification"]["lead"]="different"
        with self.assertRaises(ValueError):
            self.compile([y])

    def test_earlier_camera_links_are_scoped_to_the_right_year(self):
        x=paper(venue="Medical Image Computing and Computer Assisted Intervention – MICCAI 2025",
                record_type="book-chapter",status="published",doi="10.1007/example")
        x.update(verification=dict(camera="0001-Paper12345.html",lncs="15964",doi=x["doi"],published="2025-09-21",
                 title=hashlib.sha256(x["title"].encode()).hexdigest(),lead=normalized(x["authors"][0])))
        other=copy.deepcopy(x)
        other["verification"]["published"]="2026-09-21"
        self.assertEqual(self.compile([x])["conference"],1)
        self.assertEqual(x["pdf"],"https://papers.miccai.org/miccai-2025/paper/12345_paper.pdf")
        self.assertEqual(sum(self.compile([other]).values()),0)
        for field in ("lead","title","camera","lncs"):
            corrupt=copy.deepcopy(x)
            corrupt["verification"][field]="wrong"
            with self.assertRaises(ValueError):
                self.compile([corrupt])

    def test_aaai_serial_is_a_conference_with_verified_issue_boundaries(self):
        for year,vol,no,expected in [(2026,40,43,"main"),(2026,40,44,"special"),(2026,40,46,"mixed"),
                                      (2025,39,25,"main"),(2025,39,26,"special"),(2025,39,27,"mixed")]:
            row=paper(doi=f"10.1609/aaai.v{vol}i{no}.12345",venue="Proceedings of the AAAI Conference on Artificial Intelligence",
                      volume=str(vol),issue=str(no),published_at=str(year)+"-03-01",status="published",record_type="journal-article")
            self.assertEqual(quality.aaai_issue(row),expected)
            self.assertEqual(quality.aaai_issue(dict(row,issue="12")),"unverified")
            self.assertIsNone(quality.aaai_issue(dict(row,venue="Other Proceedings")))
            if expected!="mixed":
                self.assertEqual(self.compile([row])["conference"],1)
                self.assertEqual(row["track"],"main" if expected=="main" else "unknown")

    def test_ijcnn_not_journal(self):
        row=paper(venue="2026 International Joint Conference on Neural Networks",status="published",record_type="proceedings-article")
        self.assertEqual(self.compile([row])["conference"],1)
        self.assertEqual(row["venue_code"],"IJCNN")
        self.assertEqual(row["track"],"unknown")

    def test_journal_identity_survives_gate(self):
        row=paper(venue="Independent Journal",record_type="journal-article",status="published")
        self.assertEqual(self.compile([row])["journal"],0)
        self.assertEqual(row["publication"],"journal")

    def test_preprint_exclusion(self):
        row=paper(doi="10.20944/preprints.1234",status="preprint")
        self.assertEqual(self.compile([row])["preprint"],0)
        self.assertEqual(row["publisher_rule"],"publisher")

    def test_conflict_rejected(self):
        x=paper(status="preprint",arxiv_id="2401.01234")
        self.compile([x])
        with self.assertRaises(ValueError):
            pub.check([x,x])
        x["publication"]="journal"
        with self.assertRaises(ValueError):
            pub.check([x])

    def test_cannot_reuse_receipt_after_change(self):
        x=paper(doi="10.1111/x",status="unknown")
        source={"title":[x["title"]],"DOI":x["doi"],"type":"journal-article","container-title":["Neural Networks"]}
        proof=pub.receipt(x,source,"2026-12-27")
        self.assertTrue(proof)
        x["title"]="Different study"
        pub.apply(x,{"a":proof},self.watch,"2026-12-28")
        self.assertNotIn("edition_checked",x)
        self.assertIsNone(pub.receipt(x,source,"2026-12-28"))

    def test_cross_server_guard(self):
        sample=dict(server="medrxiv",title="An imaging method",doi="10.1101/2026.12.01",date="2026-12-01",version=2,authors="A; B",abstract="Abstract")
        self.assertIsNone(pub.rxiv_entry("biorxiv",sample))
        record=pub.rxiv_entry("medrxiv",sample)
        self.assertEqual(record["platform"],"medRxiv")
        self.assertIsNone(record["first_public_at"])

    def test_agricultural_mri(self):
        x=paper(directions=["A01"],title_zh="",domains=["B02"])
        x["title"]="Deep learning reveals 3D root architecture in soil using low-field MRI"
        result=quality.resolve(x,self.rules)
        self.assertTrue(result["vertical"])
        self.assertNotIn("B02",x["domains"])
