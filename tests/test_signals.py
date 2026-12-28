import json
import unittest
from unittest.mock import patch
from copy import deepcopy
from datetime import date
from paperfathom import ai,notes
from paperfathom.static import analysis


def sample():
    r=dict(id="paper-"+"a"*24,kind="paper",title="Video generation",status="preprint",level=2,evidence="E1",
           arxiv_id="2301.11000",version="v1",authors=["Author"],url="https://arxiv.org/abs/2301.11000v1")
    r["signals"]=dict(source="openalex",digest="c"*64,key=ai.source_key(r),checked=date.today().isoformat(),
                      terms=["simulation","action conditioning"])
    r["ai"]=dict(basis="title",one_line="视频生成研究")
    return r


class SignalTests(unittest.TestCase):
    def test_contact_filter_preserves_only_bounded_keypoint_metrics(self):
        from paperfathom.collector import contains_contact
        self.assertFalse(contains_contact("PCK@0.10 and PCK@0.5."))
        for bad in ("user@example.org","PCK@0.10.example","other@0.10","x.PCK@0.10","PCK@0.10 author@example.com"):
            self.assertTrue(contains_contact(bad))

    def test_acl_origin_binds_publisher_identifier(self):
        from paperfathom.collector import acl_origin
        r=dict(doi="10.18653/2026.emnlp-main.2167",url="https://example.org/untrusted")
        self.assertEqual(acl_origin(r),"https://aclanthology.org/2026.emnlp-main.2167/")
        for wrong in ("10.18653/2026.nonacl.1","10.18653/2026.acl-long.2/unsafe","10.1111/2026.aacl-long.1"):
            self.assertIsNone(acl_origin(dict(r,doi=wrong)))

    def test_pmc_uses_bounded_identifier_and_exact_doi(self):
        r=sample()
        r["doi"]="10.1234/example"
        r["body_check"]=dict(source="pmc",ref="PMC123456",doi=r["doi"],extent=4,
                             locations=["abstract","methods","results","discussion"],
                             digest="b"*64,key=ai.source_key(r),checked=date.today().isoformat())
        notes.check(r)
        self.assertIn("https://pmc.ncbi.nlm.nih.gov/articles/PMC123456/",analysis(r))
        self.assertIn("4 节",analysis(r))
        for wrong in ("PMC123/../", "PMC123?x=1", "PMC0", "PMC1x", "PMC999999999999999"):
            with self.assertRaises(ValueError):
                notes.check(dict(r,body_check=dict(r["body_check"],ref=wrong)))
        r["doi"]="10.1234/unrelated"
        with self.assertRaises(ValueError):
            notes.check(r)
        notes.refresh(r)
        self.assertNotIn("body_check",r)

    def test_text_receipt_has_no_review_effect(self):
        r=sample()
        r["body_check"]=dict(source="arxiv",extent=4,locations=["abstract","methods","results","discussion"],
                             digest="b"*64,key=ai.source_key(r),checked=date.today().isoformat())
        notes.check(r)
        self.assertIn("2301.11000v1",analysis(r))
        self.assertNotIn("全文评价",analysis(r))
        r["body_check"]["source"]="arxiv_pdf"
        self.assertEqual(notes.destination(r),"https://arxiv.org/pdf/2301.11000v1")
        self.assertIn("4 页",analysis(r))
        self.assertEqual(r["evidence"],"E1")
        r["version"]="v2"
        notes.refresh(r)
        self.assertNotIn("body_check",r)
        self.assertNotIn("signals",r)

    def test_no_unsupported_claims_or_public_input(self):
        r=sample()
        r["abstract"]="private material"
        j=notes.job(r)
        self.assertNotIn(b"private material",j["raw"])
        self.assertIn("摘要索引词",analysis(r))
        self.assertNotIn("中文摘要",analysis(r))
        with self.assertRaises(ValueError):
            notes.parse(r,j,dict(guide="实验表明作者在多项指标取得了突破",question="实验是否设置了对照？"))
        with self.assertRaises(ValueError):
            notes.parse(r,j,dict(guide="请核实训练集中的30个场景",question="实验是否设置了对照？"))
        r["signals"]["body"]="not permitted"
        with self.assertRaises(ValueError):
            notes.check(r)

    @patch.object(ai,"now",lambda:"2026-12-27T12:00:00+08:00")
    def test_budget_and_cache_bound_to_terms(self):
        r=sample()
        old=deepcopy(r["ai"])
        j=notes.job(r)
        item=(r,j)
        b=ai.reserve([item],"insights",ai.now()[:10])
        def fake(raw,key):
            obj=dict(guide="建议区分视频生成与模拟任务中对动作的控制。",question="保持初始条件不变时，动作会改变预测结果吗？")
            return 200,dict(status="completed",model=ai.MODEL,usage=dict(input_tokens=70,output_tokens=20),
                            output=[dict(type="message",content=[dict(type="output_text",text=json.dumps(obj))])])
        ai.execute([item],b,"fixture",fake)
        self.assertEqual((b["open"],b["notes"],b["abstracts"],b["titles"]),(0,1,0,0))
        self.assertEqual(b["history"],b["amount"])
        self.assertEqual(r["ai"],old)
        notes.check(r)
        r["signals"]["terms"][0]="different"
        with self.assertRaises(ValueError):
            notes.check(r)
        r["alerts"]=[{}]
        notes.refresh(r)
        self.assertNotIn("signals",r)

    def test_untrusted_fields_and_translation_precedence(self):
        r=sample()
        r["signals"]["terms"].append("<script>")
        with self.assertRaises(ValueError):
            notes.check(r)
        r["ai"]["abstract_zh"]="有独立凭据的译文"
        notes.refresh(r)
        self.assertNotIn("signals",r)
