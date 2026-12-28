"""Publication identity, admission and exclusion regressions."""
from datetime import date, timedelta
import unittest

from paperfathom import serials, quality, digest, health
from paperfathom.classifier import load_rules
from paperfathom.pipeline import target_windows


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_rules()
        cls.watch = cls.rules["watchlist"]

    def test_checksum(self):
        self.assertEqual(serials.issn("1872826x"),"1872-826X")
        for bad in ("1872-8261","X872826X","1234567","..",""):
            self.assertIsNone(serials.issn(bad))
        for value in self.watch["excluded_publisher"]["identifiers"]:
            self.assertEqual(serials.issn(value),value)

    def test_title_does_not_imply_publisher(self):
        for venue in ("Remote Sensing of Environment","Journal of Remote Sensing",
                      "GIScience & Remote Sensing","Science of Remote Sensing",
                      "ISPRS Journal of Photogrammetry and Remote Sensing"):
            self.assertIsNone(serials.publisher_status(dict(venue=venue,title="MDPI Remote Sensing"),self.watch))
        self.assertIsNone(serials.publisher_status(dict(url="https://notmdpi.com"),self.watch))

    def test_publisher_provenance(self):
        for key,value,why in (("doi","10.3390/ambiguous","pending"),("issn_l","2072-4292","issn"),
                              ("url","https://www.mdpi.com/","publisher"),("eissn",["14248220"],"issn"),
                              ("publisher","MDPI AG","publisher"),("venue","Journal of Imaging","journal")):
            self.assertEqual(serials.publisher_status({key:value},self.watch),why)
        self.assertEqual(serials.publisher_status(dict(url="https://[",verification={"publisher":"MDPI"}),self.watch),"publisher")

    def test_preprint_and_confirmed_related(self):
        pub=dict(id="p",title="Specific same research",publisher="MDPI")
        pre=dict(id="a",title=pub["title"],arxiv_id="2310.00001")
        self.assertEqual(serials.exclusions([pub,pre],self.watch),{"p":"publisher","a":"pending"})
        pub["verification"]={"related":"10.48550/arXiv.2310.00001"}
        self.assertEqual(serials.exclusions([pub,pre],self.watch)["a"],"related")

    def test_history_is_preserved(self):
        row=dict(id="old",kind="paper",title="Header",venue="Remote Sensing",level=3,focus=True,
                 first_indexed_at="2026-12-27",quality=dict(state="INDEXED",codes=[]),ai={"title":"old"})
        for _ in range(2):
            serials.enforce([row],self.watch)
        self.assertEqual(row["first_indexed_at"],"2026-12-27")
        self.assertEqual(row["level"],0)
        self.assertEqual(row["ai"],{"title":"old"})
        self.assertFalse(row["focus"])
        self.assertEqual(row["quality"]["codes"],["publisher_journal"])

    def test_ijaeog_identity(self):
        for key,value in [("issn",["1569-8432"]),("issn_l","15698432"),("eissn","1872-826X")]:
            row={key:value,"venue":"","status":"published"}
            quality.identify(row,self.watch)
            self.assertEqual(row["venue_code"],"IJAEOG")
        old=dict(issn=["0303-2434"],venue=self.watch["venue_names"]["IJAEOG"],venue_code="IJAEOG")
        quality.identify(old,self.watch)
        self.assertNotIn("venue_code",old)

    def test_textbooks_are_not_conferences(self):
        for venue in ("Handbook of Medical Image Computing and Computer Assisted Intervention", "Eurographics"):
            row=dict(venue=venue,status="published")
            if venue=="Eurographics":
                row["verification"]={"type":"book"}
            quality.identify(row,self.watch)
            self.assertNotIn("venue_code",row)

    def test_kdd_requires_conference_identity(self):
        for prefix in ("IEE Colloquium on", "2010 Third International Conference on"):
            row=dict(venue=prefix+" Knowledge Discovery and Data Mining",status="published",
                     venue_code="KDD",venue_kind="conference",track="unknown")
            quality.identify(row,self.watch)
            self.assertNotIn("venue_code",row)
        row=dict(venue="Proceedings of the 32nd ACM SIGKDD Conference on Knowledge Discovery and Data Mining",status="published")
        quality.identify(row,self.watch)
        self.assertEqual(row["venue_code"],"KDD")
        self.assertEqual(row["track"],"unknown")

    def test_specific_imaging_terms(self):
        for title in ("A Surgical VFM for procedure recognition", "Deep learning for human radiographs",
                      "Visual thyroid nodule classification with multimodal reasoning"):
            row=dict(title=title)
            quality.resolve(row,self.rules)
            self.assertIn("B02",row["domains"])
        row=dict(title="Surgical checklist management")
        quality.resolve(row,self.rules)
        self.assertNotIn("B02",row["domains"])

    def test_subject_quartile(self):
        fixture={"jcr":{"journals":{"sample":[["VISION","Q2",1],["MED","Q1",2]]}},
                 "category_match":{"B02":"MED"}}
        row=dict(venue_kind="journal",venue_code="sample",status="published")
        self.assertEqual(serials.categories(row,fixture),["Q1","Q2"])
        row["domains"]=["B02"]
        self.assertEqual(serials.categories(row,fixture),["Q1"])
        row["status"]="preprint"
        self.assertEqual(serials.categories(row,fixture),[])

    def test_directory_eligibility(self):
        index=serials.directory(self.watch)
        self.assertIn("IJAEOG",index["journals"])
        self.assertNotIn("IJRS",index["journals"])
        self.assertTrue({"CVPR","WWW","CIKM","WSDM"}<=set(index["conferences"]))
        for k,(title,owner,first,second,ranks) in index["journals"].items():
            self.assertIsNone(serials.publisher_status(dict(venue=title,publisher=owner,issn=[first,second]),self.watch))
            self.assertTrue(any(r[1] in ("Q1","Q2") and r[2]>0 for r in ranks),k)

    def test_rotating_targets(self):
        eligible=serials.directory(self.watch)["journals"]
        cycle={target_windows(self.rules,date(2026,12,31)+timedelta(days=i))[0][0].split("/")[1]
               for i in range(len(eligible))}
        self.assertEqual(cycle,set(eligible))

    def test_admission_midnight(self):
        self.assertEqual(digest.local("2026-12-31T15:59:59Z"),"2026-12-31")
        self.assertEqual(digest.local("2026-12-31T16:00:00Z"),"2027-01-01")
        self.assertEqual(digest.local(None),"")
        self.assertFalse(health.historical("2026-12","2026-12-21"))
        self.assertTrue(health.historical("2025","2026-12-21"))
