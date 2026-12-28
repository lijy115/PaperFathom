import unittest
from contextlib import closing
from datetime import date
from unittest.mock import Mock

from paperfathom import proceedings, ai, catalog, classifier, collector, deep, quality, pipeline


class Discovery(unittest.TestCase):
    def test_first_release_map(self):
        from paperfathom.publisher import atlas
        row=dict(id="a",first_public_at="2026-12-28",directions=["A01","A01","A02"],domains=["B02"])
        data=atlas([row,row,dict(row,id="b",first_public_at="2026-12-12"),dict(row,id="c",first_public_at="2026")],"2026-12-28")
        self.assertEqual(data["7"]["edges"]["A01-B02"],1)
        self.assertEqual(data["30"]["sample"],2)
        self.assertEqual(sum(data["7"]["fields"]["A01"]),1)

    def test_compact_evidence_roundtrip(self):
        import json
        sections={"sec"+str(i)+"-research-text-version-long":("paper evidence "*105+str(i)) for i in range(50)}
        original=ai.evidence_blocks(sections)
        compact=ai.short_blocks(original)
        for model in deep.FAMILIES:
            job=ai.review_job({"title":"Paper"},sections,model,True,general=True)
            self.assertTrue(job["compact"])
            self.assertLessEqual(len(job["raw"]),99000)
            payload=json.loads(json.loads(job["raw"])["input"])
            self.assertEqual("".join(payload["sections"].values()),"".join(sections.values()))
            self.assertEqual(payload["section_starts"],{k:v[0] for k,v in compact.items() if v[1]==0})
            self.assertEqual(list(compact.values()),list(original.values()))
            scores={k:dict(score=3,citation=code,reason="核对章节") for k,code in zip(ai.SEVEN,list(compact)[::50])}
            def assess():
                result=dict(scores,sufficient=True,gap="未复现")
                reply=dict(status="completed",output=[dict(type="message",content=[dict(type="output_text",text=json.dumps(result))])])
                return ai.verify_assessment(reply,model,sections,indexed=True,seven=True,compact=True)
            for dim,anchor in assess()["anchors"].items():
                section,offset,phrase=compact[scores[dim]["citation"]]
                self.assertEqual(anchor,dict(section=section,offset=offset,hash=ai.sha(phrase)))
            scores["problem"]["citation"]="B0000"
            with self.assertRaisesRegex(ValueError,"citation"):
                assess()

    def test_compact_preserves_both_size_limits(self):
        row=dict(title="Example")
        model=deep.FAMILIES[0]
        self.assertFalse(ai.review_job(row,{"abstract1":"Research method "*4},model,True,general=True)["compact"])
        for source in ["x"*88001,"研究"*22000]:
            with self.assertRaisesRegex(ValueError,"oversize"):
                ai.review_job(row,{"abstract1":source},model,True,general=True)

    def test_reference_evidence(self):
        refs=proceedings.reference_keys(dict(reference=[{"DOI":"10.1000/ABC"},{"DOI":"10.1000/abc"},
                                                        {"DOI":"malformed"},{"article-title":"No DOI"}]))
        self.assertEqual(refs,["10.1000/abc"])
        study=dict(doi="10.1000/xyz",authors=["Maria García"],institutions=["Example University"])
        peer=dict(study,doi=refs[0])
        self.assertEqual(proceedings.link_evidence(study,peer,[],[]),["authors","institutions"])
        self.assertEqual(proceedings.link_evidence(study,peer,refs,[]),["cites","authors","institutions"])
        self.assertEqual(proceedings.link_evidence(peer,study,[],refs),["cited_by","authors","institutions"])

    def test_reference_batch_stable_on_replay_and_failure(self):
        from unittest.mock import patch
        from pathlib import Path
        import tempfile,shutil,json
        with tempfile.TemporaryDirectory() as tmp,patch.object(proceedings.time,"sleep"):
            root=Path(tmp)
            shutil.copytree(classifier.ROOT/"rules",root/"rules")
            (root/"data").mkdir()
            store=root/"data/paperfathom.sqlite3"
            seed=dict(title="A medical imaging study",doi="10.1234/example",level=3,authors=["Test Author"],
                      kind="paper",sources=["crossref"],institutions=["Example University"])
            with closing(catalog.connect(store)) as db,db:
                seed["id"]=catalog.register(db,seed,"2026-01-01")[0]
                db.execute("UPDATE entries SET payload=?",(json.dumps(seed),))
            def fetch(url):
                data=[{"DOI":seed["doi"],"title":[seed["title"]],"reference":[{"DOI":"10.1234/second"}]}] if "select=" in url else [
                    {"DOI":"10.1234/second","title":["Medical image segmentation"],
                     "URL":"https://doi.org/10.1234/second","type":"journal-article",
                     "published":{"date-parts":[[2025,4,9]]},"author":[{"family":"Test","given":"New"}]}]
                return json.dumps(dict(message=dict(items=data)))
            for n,get in enumerate((fetch,fetch,Mock(side_effect=TimeoutError))):
                with patch.object(proceedings,"datetime",wraps=proceedings.datetime) as dt:
                    dt.now.return_value=proceedings.datetime.fromisoformat("2026-12-2"+str(5+n)+"T10:01:00+00:00")
                    proceedings.connections(root,get)
            with closing(catalog.connect(store)) as db:
                rows=[json.loads(x[0]) for x in db.execute("SELECT payload FROM entries")]
                self.assertEqual(len(rows),2)
                r=next(x for x in rows if x["id"]!=seed["id"])
                self.assertEqual(r["connections"][seed["id"]],["cited_by"])
                h=json.loads(db.execute("SELECT health FROM runs ORDER BY stamp DESC LIMIT 1").fetchone()[0])["crossref_links"]
                self.assertEqual(h["statuses"],{"ok":0,"failed":1})
                self.assertIsNotNone(h["last_success"])

    def test_links_have_separate_schedule(self):
        workflow=(classifier.ROOT/".github/workflows/refresh.yml").read_text("utf8")
        step=workflow.split("name: Expand a bounded set")[1].split("- name:")[0]
        for gate in ["!inputs.news_only","!inputs.trending_only","!inputs.compensate","17 22 * * *","inputs.connections"]:
            self.assertIn(gate,step)
        self.assertNotIn("OPENAI_API_KEY",step)

    def test_held_out_sets(self):
        # Independent model-assisted title labels, no access to admission scores.
        seen=set()
        for name,size in (("reference",173),("blind",132),("holdout",84)):
            lines=(classifier.ROOT/"tests"/(name+".tsv")).read_text("utf8").splitlines()
            self.assertEqual(len(lines),size)
            for line in lines:
                uid,truth,_,split=line.split()
                self.assertNotIn(uid,seen)
                seen.add(uid)
                if name=="holdout":
                    self.assertIn(split,("new","stress"))
                    self.assertIn(truth,("core","outside","unclear"))
        self.assertEqual(len(seen),389)

    def test_verdict(self):
        policy=self.rules["scoring"]
        scores=dict.fromkeys(ai.SEVEN,3)
        v=dict(reviewer="a",verified=True,scores=scores)
        other=dict(v,reviewer="b")
        q={"score":None}
        self.assertEqual(quality.decision([v,v],policy,q),"pending")
        self.assertEqual(quality.decision([v,dict(other,verified=False)],policy,q),"insufficient")
        self.assertEqual(quality.decision([v,dict(other,scores=dict(scores,problem=5))],policy,q),"disagreement")
        self.assertEqual(quality.decision([v,dict(other,scores=dict.fromkeys(ai.SEVEN,4))],policy,q),"boundary" if policy["eligibility"]["review_gap"]>20 else "disagreement")
        boundary=dict(v,scores=dict.fromkeys(ai.SEVEN,4))
        self.assertEqual(quality.decision([boundary,dict(boundary,reviewer="b")],policy,q),"boundary")
        self.assertEqual(quality.decision([v,other],policy,{"score":60}),"rated")

    def test_content_failure_isolated_transport_stops(self):
        from unittest.mock import patch
        job=dict(raw=b"{}",upper=6000000)
        model=deep.FAMILIES[0]
        def run(reply):
            receipt=dict(model=model,accepted=0,amount=0)
            with patch.object(ai,"call",return_value=reply),patch.object(ai,"meter",return_value={"amount":1234}):
                verdict=deep.review(job,dict(reviews=[]),{},"",receipt)
                self.assertEqual(receipt["failed"],1)
                return verdict,receipt["amount"]
        self.assertEqual(run((200,dict(model=model,usage={},output=[]))),("evidence",1234))
        self.assertEqual(run((429,{})),("stop",0))
        self.assertEqual(run((503,{})),("stop",job["upper"]))

    def test_all_profiles(self):
        for label in ("B02","B03","A03","A02","理论","系统","综述","基准","数据集","A01"):
            row=dict(quality=dict(checks=[label]),title="Research")
            self.assertEqual(ai.review_profile(row),[label])
            self.assertIn(label,self.rules["scoring"]["checklist"])

    def test_unsupported_and_supported_context(self):
        for title in ("Gravitational Lensing Images and Galaxy Clusters","Visual Acuity in Eye Care"):
            row=dict(title=title)
            self.assertTrue(quality.resolve(row,self.rules)["peripheral"])
        self.assertFalse(quality.resolve(dict(title="Medical image segmentation in retinal screening"),self.rules)["peripheral"])

    rules=classifier.load_rules()

    def test_distinct_lanes(self):
        cases={"Dense Prediction for Image Restoration":"A01","Visual Question Answering":"A02",
               "Robot World Models via Latent Dynamics":"A03","Medical Image Reconstruction":"B02",
               "Satellite Land Cover Classification":"B03","Visual Token Compression":"A09",
               "Self-Supervised Learning for Vision":"A04"}
        for t,k in cases.items():
            self.assertIn(k,classifier.discovery(dict(title=t),self.rules),t)

    def test_guarded_terms(self):
        for title in ["Financial Token Merging","Customer segmentation","A clip of a coin",
                      "Cognitive Psychology and a World Model","Hyperspectral Image Classification for Food Quality",
                      "SAM in accounting","Future vision for an agent","Graph reasoning for enterprise"]:
            self.assertFalse(classifier.discovery(dict(title=title),self.rules),title)
        r=dict(title="Visual Token Merging evaluated on Remote Sensing tasks")
        self.assertIn("B03",quality.resolve(r,self.rules)["validation"])
        self.assertNotIn("B03",r["domains"])

    def test_category_lane(self):
        client=Mock()
        client.get.return_value=b"<feed><totalResults>0</totalResults></feed>"
        day=date(2026,12,26)
        self.assertEqual(collector.paper_page(client,"arxiv","category/cs.CV",day,day,25,0),([],0))
        expr=client.get.call_args.args[1]["search_query"]
        self.assertIn("cat:cs.CV AND submittedDate:",expr)
        self.assertNotIn("abs:",expr)
        items=[dict(title="Dense Prediction for Images"),dict(title="Financial Token Pruning")]
        self.assertEqual(len(pipeline.screen([("category/cs.CV",items,{})],self.rules)[1]),1)

    def test_aliases_and_conflicts(self):
        with closing(catalog.connect(":memory:")) as db:
            item=dict(title="Image Restoration",pmcid="PMC1234567",doi="10.1234/example")
            uid=catalog.register(db,item,"2026-12-25")[0]
            keys=dict(openalex_id="W123456",forum_id="Xyz_891",dblp_id="conf/cvpr/Lee23")
            other=catalog.register(db,dict(item,**keys),"2026-12-28")
            self.assertEqual(other[:2],(uid,"2026-12-25"))
            for k,v in keys.items():
                self.assertEqual(catalog.register(db,{k:v},"2026-12-28")[0],uid)
            self.assertIsNone(catalog.register(db,dict(item,pmcid="PMC1234568"),"2026-12-29"))

    def test_title_collision_is_not_a_merge(self):
        a=dict(title="Vision Language",id="a",kind="paper",quality={},authors=["One"])
        b=dict(a,id="b",quality={},authors=["Two"])
        catalog.counterpart_review([a,b])
        self.assertEqual(a["quality"]["counterparts"],{"b":[]})
        self.assertEqual(b["id"],"b")

    def test_rights_and_detached_tables(self):
        row=dict(title="Testing imaging",doi="10.1234/test",authors=["Wang, Y"])
        doc=('<article article-type="research-article" xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>'
             '<article-id pub-id-type="doi">10.1234/test</article-id><article-id pub-id-type="pmcid">PMC1234</article-id>'
             '<article-id pub-id-type="pmcid-ver">PMC1234.1</article-id><contrib contrib-type="author">'
             '<name><surname>Wang</surname></name></contrib><title-group><article-title>Testing imaging</article-title></title-group>'
             '<permissions><license><license-p><ext-link xlink:href="https://creativecommons.org/licenses/by/4.0/"/>'
             '</license-p></license></permissions><abstract>Example abstract</abstract></article-meta></front>'
             '<body><sec id="intro"><title>Introduction</title>'+'sample '*1100+'</sec>'
             '<sec id="result"><title>Experimental results</title></sec><sec id="end"><title>Conclusion and limits</title></sec>'
             '</body><floats-group><table-wrap id="t01"><caption>Validation sample</caption>'
             '<table><tr><td>test cell</td></tr></table></table-wrap></floats-group></article>').encode()
        sections,tables,code=deep.parse_pmc(doc,row,"PMC1234")
        self.assertEqual(code,"PMC1234.1")
        self.assertEqual(tables,["t01"])
        self.assertIn("test cell",sections["t01"])
        import json,hashlib
        info=dict(pmcid="PMC1234",version=1,is_pmc_openaccess=True,is_manuscript=False,is_historical_ocr=False,
                  is_retracted=False,doi=row["doi"],license_code="CC BY",
                  xml_url="s3://pmc-oa-opendata/PMC1234.1/PMC1234.1.xml?md5="+hashlib.md5(doc,usedforsecurity=False).hexdigest())
        listing=b"<list><IsTruncated>false</IsTruncated><CommonPrefixes><Prefix>PMC1234.1/</Prefix></CommonPrefixes></list>"
        def provider(path):
            return listing if path.startswith("?") else json.dumps(info).encode() if path.endswith(".json") else doc
        self.assertEqual(deep.pmc_copy(row,"PMC1234",provider),(sections,tables,code))
        for key,bad in [("is_manuscript",True),("is_retracted",True),("license_code","CC BY-NC"),("xml_url",""),("version",2)]:
            previous=info[key]
            info[key]=bad
            with self.assertRaises(ValueError):
                deep.pmc_copy(row,"PMC1234",provider)
            info[key]=previous
        for a,b in [(b"by/4",b"by-nc/4"),(b"Wang",b"Chen"),(b"PMC1234.1",b"PMC9999.1"),(b"10.1234",b"10.4321"),(b"td>",b"th>")]:
            with self.assertRaises(ValueError):
                deep.parse_pmc(doc.replace(a,b),row,"PMC1234")

    def test_depth_requires_evidence(self):
        r=dict(body_check={"source":"arxiv"})
        self.assertEqual(quality.depth(r,None),0)
        r.update(title_zh="速览",brief="导读")
        self.assertEqual(quality.depth(r,None),1)
        r.update(ai=dict(basis="abstract",abstract_zh="摘要"))
        self.assertEqual(quality.depth(r,None),2)
        r.update(evidence="E2",deep=dict(fingerprint="hash",reviews=[dict(model=m,sufficient=True) for m in deep.FAMILIES]))
        self.assertEqual(quality.depth(r,None),3)
        self.assertEqual(quality.depth(r,72),4)
        self.assertEqual(quality.depth(dict(r,status="retracted"),72),0)

    def test_profile_and_legacy(self):
        r=dict(id="paper-test",arxiv_id="2601.12345",version="v2",title="Survey of remote sensing datasets",domains=["B03"])
        self.assertEqual(set(ai.review_profile(r)),{"综述","B03","数据集"})
        cached={deep.cache_key(r,deep.LEGACY):dict(state="paired")}
        self.assertEqual(deep.previous(r,cached)[1]["state"],"paired")
        self.assertFalse(deep.previous(dict(r,version="v3"),cached)[1])
        self.assertLess(deep.priority(r,set(),{r["id"]}),deep.priority(dict(r,id="other",level=4),set(),{r["id"]}))
