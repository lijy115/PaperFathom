"""Independent event labels reference the historical news archive, never the training rules."""
import csv
from pathlib import Path
import unittest

from paperfathom.classifier import load_rules
from paperfathom.news import candidates, group, related


NOW = "2026-12-29T08:00:00+00:00"
LABELS = Path(__file__).with_name("event_pairs.tsv")


def report(uid, title, **extra):
    return dict(dict(id=uid, kind="news", title=title, url="https://example.org/"+uid,
                     published_at="2026-12-28T23:00:00Z", sources=["science"]), **extra)


def evaluation(rows):
    """Score every labelled pair in a grouped snapshot, failing on missing observations."""
    index = {r["id"]:r for r in rows}
    with LABELS.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            left,right = index[row["left"]], index[row["right"]]
            predicted = left["event"] == right["event"]
            target = row["relation"] != "different"
            yield dict(row, result=("T" if predicted == target else "F")+("P" if predicted else "N"),
                       event_a=left["event"], event_b=right["event"], source_a=left["url"], source_b=right["url"])


class EventDesk(unittest.TestCase):
    def setUp(self):
        self.policy = load_rules()["scoring"]["event_attention"]

    def test_private_feed_replay_checks_identity_and_never_requests_a_site(self):
        import base64
        import json
        from unittest.mock import patch
        from paperfathom import ai,bulletin
        sources={"press":{"url":"https://example.org/feed","source_type":"media"}}
        r=report("news-"+"3"*24,"Satellite image archive",sources=["press"],first_seen_at=NOW,
                 news_level="E0",backfill=True,check={"result":"robots_http_403"})
        text=("Researchers compared satellite images with ground observations in a coastal wetland "
              "and described their field measurements in the accompanying paper.")
        item=dict(id=r["id"],identity=bulletin.feed_identity(r,sources),excerpt=text,digest=ai.sha(text))
        head="a"*40

        def run(items,row,expires="2026-12-29T08:20:00Z",**changes):
            raw=json.dumps(dict(head=head,expires=expires,items=items)).encode()
            encoded=base64.b64encode(raw).decode()
            env=dict(GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_REF="refs/heads/main",
                     GITHUB_REPOSITORY="lijy115/PaperFathom",GITHUB_SHA=head,
                     PF_FEED_DIGEST=ai.sha(encoded),PF_RETAINED_FEED_PROOFS=encoded)
            env.update(changes)
            with patch.object(ai,"now",return_value=NOW),patch.object(bulletin,"robot_rules",side_effect=AssertionError):
                try:
                    return bulletin.retained_evidence([row],sources,env)
                finally:
                    self.assertNotIn("PF_RETAINED_FEED_PROOFS",env)

        recovered=run([item],dict(r))
        self.assertEqual(len(recovered),1)
        value=recovered[0]
        self.assertEqual(value["check"]["via"],"feed")
        self.assertEqual(value["check"]["digest"],item["digest"])
        self.assertEqual(value["check"]["review"],bulletin.REPAIR)
        self.assertNotIn("abstract",value)
        self.assertNotIn(text,json.dumps(value["check"]))
        self.assertTrue(value["backfill"])
        self.assertEqual(run([item],dict(value)),[])
        self.assertEqual(run([item],dict(r,news_level="E1")),[])
        self.assertEqual(run([item],dict(r,check={"previous":{"review":bulletin.REPAIR,"digest":item["digest"],
                                              "count":2,"decline":"omitted"}})),[])
        for changes in (dict(backfill=False),dict(live_eligible=True),dict(title="Changed"),
                        dict(published_at=NOW),dict(url="https://example.org/other")):
            with self.assertRaises(ValueError):
                run([item],dict(r,**changes))
        for items in ([],[item,item],[dict(item,excerpt="short")],[dict(item,digest="1"*64)],[dict(item,extra=True)]):
            with self.assertRaises(ValueError):
                run(items,dict(r))
        for changes in (dict(expires=NOW),dict(expires="2026-12-29T10:00:00Z"),dict(GITHUB_EVENT_NAME="schedule"),dict(GITHUB_SHA="b"*40),dict(PF_FEED_DIGEST="3"*64),
                        dict(GITHUB_REPOSITORY="example/application"),dict(PF_RETAINED_FEED_PROOFS="")):
            with self.assertRaises(ValueError):
                run([item],dict(r),**changes)

    def test_historical_feed_input_is_isolated_from_the_editor_and_schedules(self):
        from paperfathom.classifier import ROOT
        workflow=(ROOT/".github/workflows/refresh.yml").read_text("utf8")
        slot="secrets.PF_RETAINED_FEED_PROOFS"
        self.assertEqual(workflow.count(slot),1)
        step=next(piece for piece in workflow.split("      - name: ") if slot in piece)
        self.assertIn("bulletin evidence",step)
        self.assertNotIn("OPENAI_API_KEY",step)
        for gate in ("github.event_name == 'workflow_dispatch'","inputs.retained_feed_digest != ''",
                     "inputs.briefs_only","!inputs.collect","!inputs.news_only","!inputs.live_editor"):
            self.assertIn(gate,step)

    def test_failed_lookup_preserves_why_identical_material_was_rejected(self):
        from unittest.mock import patch
        from paperfathom import ai, bulletin
        spec={"press":{"url":"https://example.org/feed","source_type":"media"}}
        text=("The research team compared multiple satellite images with ground observations in a coastal wetland "
              "and described its field measurements in the accompanying paper.")
        for status in ("robots_unavailable","no_description","robots","unavailable"):
            for reason in ("omitted","claim","content"):
                with self.subTest(status=status,reason=reason):
                    row=report("field","Wetland satellite measurements",sources=["press"],news_level="E0",
                               check=dict(at=NOW,result="material",digest=ai.sha(text),via="feed",
                                          rejections=1,decline=reason,review=bulletin.REPAIR))
                    def fetch(page,limit):
                        if page.endswith("/robots.txt"):
                            if status=="robots_unavailable":
                                raise TimeoutError
                            return "User-agent: *\n"+("Disallow: /" if status=="robots" else "Allow: /")
                        if status=="unavailable":
                            raise TimeoutError
                        return "<html></html>"
                    with patch.object(bulletin.time,"sleep"),patch.object(ai,"now",return_value=NOW):
                        bulletin.acquire([row],spec,read=fetch,history=True)
                        self.assertEqual(row["check"]["result"],status)
                        self.assertEqual(row["check"]["decline"],reason)
                        self.assertEqual(row["check"]["rejections"],1)
                        row["abstract"]=text
                        bulletin.acquire([row],spec,read=fetch,history=True)
                        self.assertEqual(row["check"]["decline"],reason)
                        if reason=="omitted":
                            self.assertEqual(bulletin.brief_queue(row),"declined")
                            self.assertNotIn("_excerpt",row)
                        row["abstract"]=text+" Further observations documented seasonal vegetation changes."
                        bulletin.acquire([row],spec,read=fetch,history=True)
                        self.assertEqual(row["_excerpt"],row["abstract"])
                        self.assertNotIn("decline",row["check"])
                        self.assertEqual(row["check"]["previous"]["decline"],reason)

    def test_github_blog_feed_migration_requires_a_matching_article_and_policy(self):
        from unittest.mock import patch
        from paperfathom import bulletin
        url="https://blog.github.com/ai-and-ml/generative-ai/reading-commits/"
        spec=load_rules()["sources"]["daily_feeds"]["github_blog"]
        title="Reading commits"
        header=('<title>Reading commits - The GitHub Blog</title><link href="'+url+'" rel="canonical">'
                '<meta property="article:published_time" content="2026-12-28T23:00:00Z">'
                '<meta name="description" content="A maintainer explains how a team documented its code changes '
                'and compared their release histories for a study of software projects.">')

        def acquire(body,deny=False):
            row=report("git",title,url=url,sources=["github_blog"])
            def fetch(page,limit):
                if page.endswith("/robots.txt"):
                    return "User-agent: *\nDisallow: /" if deny else "User-agent: *\nAllow: /"
                self.assertFalse(deny)
                self.assertEqual(page,url)
                return body
            with patch.object(bulletin.time,"sleep"):
                bulletin.acquire([row],{"github_blog":spec},read=fetch,history=True)
            return row["check"]["result"]

        self.assertEqual(acquire(header),"material")
        for invalid in (header.replace(title,"Other author"),header.replace("23:00","22:59"),
                        header.replace(url,url+"other/"),header.replace("00Z","00"),
                        header+'<meta name="robots" content="nosnippet">',header+header):
            self.assertEqual(acquire(invalid),"no_description")
        self.assertEqual(acquire(header,True),"robots")
        for other in (url+"?ref=other",url.replace("generative-ai","news"),
                      url.replace(".com/",".com.example.org/"),url.replace("https:","http:")):
            self.assertFalse(bulletin.permitted("blog.github.com",spec,other))
        self.assertFalse(bulletin.permitted("blog.github.com",{"url":"https://news.example.org/"},url))

    def test_research_description_needs_the_declared_issuer_identity_and_exact_time(self):
        from copy import deepcopy
        from unittest.mock import patch
        from paperfathom import ai, bulletin
        url = "https://science.nasa.gov/svs/eic-coastal-habitats/"
        spec = {"nasa":dict(url="https://www.nasa.gov/earth/feed/",source_type="research")}
        older = "The research team shares a new look at coastal habitats by satellite."
        passage = ("A NASA research team used aircraft instruments and satellite observations to map coastal habitats. "
                   "The team compared the results with measurements taken by researchers in the field to check seasonal patterns.")
        title = "Coastal habitats"
        row = report("coast",title,url=url,sources=["nasa"],
                     check=dict(result="material",review=bulletin.REPAIR,via="metadata",
                                digest=ai.sha(older),rejections=1,decline="omitted"))
        paragraph = '<p class="wp-block-paragraph">'+passage+'</p>'
        head = ('<title>Coastal habitats - NASA Science</title><link href="'+url+'" rel="canonical">'
                '<meta property="article:published_time" content="2026-12-28T18:00:00-05:00">'
                '<meta name="description" content="'+older+'">')

        def acquire(html, feeds=spec):
            value=deepcopy(row)
            def get(page, limit):
                if page.endswith("/robots.txt"):
                    return "User-agent: *\nAllow: /"
                self.assertEqual(page,url)
                return html
            with patch.object(bulletin.time,"sleep"):
                bulletin.acquire([value],feeds,read=get,history=True)
            return value

        updated=acquire(head+paragraph)
        self.assertEqual(updated["_excerpt"],passage)
        self.assertEqual(updated["check"]["previous"]["digest"],ai.sha(older))
        self.assertNotEqual(updated["check"]["digest"],ai.sha(older))
        for blocked in (head.replace("18:00","18:01")+paragraph,head.replace("-05:00","")+paragraph,
                        head.replace(url,url+"other/")+paragraph,head.replace(title,"Other")+paragraph,
                        head+paragraph+paragraph,head+'<figure>'+paragraph+'</figure>',
                        head+paragraph.replace("NASA","Other"),head+paragraph.replace("field","field courtesy"),
                        head+'<meta name="robots" content="nosnippet">'+paragraph):
            self.assertNotIn("_excerpt",acquire(blocked))
        self.assertNotIn("_excerpt",acquire(head+paragraph,{"nasa":{"url":"https://example.org/feed/"}}))

    def test_labels_are_unique_and_complete(self):
        with LABELS.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertGreaterEqual(len(rows),100)
        self.assertEqual(len(rows),len({frozenset((r["left"],r["right"])) for r in rows}))
        self.assertEqual({r["relation"] for r in rows},{"different","same","update"})
        self.assertEqual({r["language"] for r in rows},{"zh-en","en-zh","zh-zh","en-en"})
        for r in rows:
            self.assertTrue(r["basis"])
            self.assertNotEqual(r["left"],r["right"])
            for key in ("left","right"):
                self.assertRegex(r[key],r"^news-[a-f0-9]{24}$")
        with self.assertRaises(KeyError):
            list(evaluation([]))

    def test_syndication_and_tracking_parameters(self):
        a=report("a","A field test of lunar photometry",url="https://www.example.org/article?utm_source=letter")
        b=report("b","Other wording",url="https://example.org/article?fbclid=4")
        c=report("c",a["title"],origin="Syndicator")
        group([a,b,c],NOW,self.policy)
        self.assertEqual(a["reports"],["a","b","c"])
        self.assertEqual(a["chains"],1)
        self.assertEqual(b["attribution"]["copy"],"a")
        self.assertEqual(c["attribution"]["role"],"repeat")
        self.assertFalse(a["advances"])

    def test_republished_official_headline(self):
        # Same-title publications observed at two official RSS endpoints. Neither is a second witness.
        title="How Gemini 4 is helping scientists accelerate their research"
        a=report("a",title, url="https://blog.google/innovation-and-ai/models-and-research/google-deepmind/gemini-4-accelerating-science/",
                 sources=["aiblog"],published_at="2026-12-15T17:30:00Z")
        b=report("b",title,url="https://deepmind.google/blog/how-gemini-4-is-helping-scientists-accelerate-their-research/",
                 sources=["deepmind"],published_at="2026-12-15T17:53:30Z")
        group([a,b],NOW,self.policy)
        self.assertEqual(a["chains"],1)
        self.assertEqual(b["attribution"]["copy"],"a")
        self.assertEqual(a["event_at"],a["published_at"])

    def test_granular_release_and_conflicts(self):
        rows=[report(str(i),t) for i,t in enumerate([
            "Introducing GPT‑6.3", "正式发布 GPT-6.3", "Introducing GPT-6.3 Mini",
            "Introducing GPT-6.4", "My lab launches an assistant powered by GPT-6.3",
            "Introducing GPT-6.3 at the end of the year"])]
        rows[-1]["published_at"]="2026-11-22T02:30:00Z"
        group(rows,NOW,self.policy)
        self.assertEqual(rows[0]["reports"],["0","1"])
        self.assertEqual(len({r["event"] for r in rows}),5)

    def test_duplicate_evidence_and_progress(self):
        a=report("a","Introducing Qwen 3.1")
        b=report("b","Qwen 3.1 开放权重",published_at="2026-12-29T01:00:00Z")
        c=report("c","Qwen 3.1 weights released",published_at="2026-12-29T01:10:00Z")
        ref="https://huggingface.co/lab/qwen"
        policy=dict(self.policy,outbound={x["id"]:[ref] for x in [a,b,c]})
        group([a,b,c],NOW,policy)
        self.assertEqual(a["reports"],["a","b","c"])
        self.assertEqual(a["advances"],["b"])
        self.assertEqual(a["event_at"],b["published_at"])

    def test_semantic_decisions_have_anchors_and_versions(self):
        a=report("a","Mosaic Labs releases the Beacon toolkit")
        b=report("b","Beacon software from Mosaic enters preview")
        c=report("c","Weather turns cold across the region")
        pairs=candidates([a,b,c],self.policy)
        self.assertEqual(pairs,[("a","b")])
        decision=dict(left="a",right="b",outcome="same",confidence=.99)
        policy=dict(self.policy,semantic=[decision,dict(decision,right="c")])
        group([a,b,c],NOW,policy)
        self.assertEqual(a["reports"],["a","b"])
        self.assertEqual(b["attribution"]["by"],"semantic + anchors")
        self.assertEqual(candidates([a,b,c],policy),[])
        for verdict in (dict(decision,confidence=.6),dict(decision,outcome="different")):
            group([a,b],NOW,dict(self.policy,semantic=[verdict]))
            self.assertNotEqual(a["event"],b["event"])
        a["title"],b["title"]="Introducing Gemini 3.1","Introducing Gemini 3.2"
        group([a,b],NOW,policy)
        self.assertNotEqual(a["event"],b["event"])

    def test_review_alias_and_split(self):
        a,b=report("a","Northbound update"),report("b","Eastbound update")
        group([b,a],NOW,self.policy)
        prior=[r["event"] for r in (a,b)]
        policy=dict(self.policy,bindings={"a":{"key":"joint"},"b":{"key":"joint"}})
        group([a,b],NOW,policy)
        merged=a["event"]
        self.assertEqual(set(a["event_aliases"]),set(prior))
        group([b,a],NOW,policy)
        self.assertEqual(set(a["event_aliases"]),set(prior))
        group([a,b],NOW,self.policy)
        self.assertEqual([r["event"] for r in [a,b]],prior)
        self.assertEqual(a["event_aliases"],[merged])
        self.assertNotIn("event_aliases",b)

    def test_actual_sampling_score_evidence_and_decay(self):
        a=report("a","Introducing Gemma 4",source_type="official",news_level="E2",directions=["A01"])
        group([a],NOW,self.policy)
        self.assertEqual(len(a["samples"]),1)
        self.assertGreater(a["heat"]["720"],40)
        self.assertEqual(a["heat"]["24"],round(sum(a["heat_parts"]["24"]["points"].values()),2))
        group([a],NOW,self.policy)
        self.assertEqual(len(a["samples"]),1)
        group([a],"2026-12-30T00:01:00Z",self.policy)
        self.assertIsNone(a["heat"]["24"])
        self.assertLess(a["samples"][1][1],a["samples"][0][1])

    def test_uncorroborated_and_missing_evidence(self):
        a=report("a","A new industry product",source_type="media",news_level="E1")
        group([a],NOW,self.policy)
        plain=a["heat"]["72"]
        group([a],"2026-12-29T09:00:00Z",self.policy)
        self.assertLess(a["heat"]["72"],plain)
        a["nature"]="未证实消息"
        group([a],"2026-12-29T10:00:00Z",self.policy)
        self.assertLess(a["heat"]["72"],plain*.51)
        a.update(nature="官方发布",news_level="E0",source_type="official")
        group([a],"2026-12-29T11:00:00Z",self.policy)
        self.assertLessEqual(a["heat"]["72"],20)

    def test_verified_reverse_resource_links(self):
        n=report("n","New model release")
        n["attribution"]={"cited":["https://arxiv.org/abs/2601.12345v3","https://huggingface.co/org/model"]}
        p=dict(id="p",kind="paper",arxiv_id="2601.12345")
        q=dict(id="q",kind="paper",cards=[dict(url="https://huggingface.co/org/model",relation="cites")])
        r=dict(id="r",kind="paper",cards=[dict(url="https://huggingface.co/org/model")])
        for _ in range(2):
            related([n,p,q,r])
            self.assertEqual(n["links"],[dict(id="p",by="arxiv_id"),dict(id="q",by="card")])
            self.assertEqual(p["links"],[dict(id="n",by="arxiv_id")])
            self.assertEqual(q["links"],[dict(id="n",by="card")])
            self.assertNotIn("links",r)

    def test_shared_origin_and_exact_discussion(self):
        a=report("a","Introducing Gemini 4",origin="Google")
        b=report("b","谷歌发布 Gemini 4",origin="GOOGLE")
        comment="https://news.ycombinator.com/item?id=451"
        community=[dict(url=a["url"],items=[dict(discussion=comment)],parts={"growth":10000},current=True)]
        group([a,b],NOW,self.policy,community)
        self.assertEqual(a["chains"],1)
        self.assertEqual(a["discussions"],[comment])
        self.assertLessEqual(a["heat_parts"]["72"]["points"]["community"],10)
        self.assertLessEqual(a["heat"]["72"],40)

    def test_credible_versioned_milestones_and_duplicate_code(self):
        rows=[report("a","Introducing Qwen 3.1",source_type="official",news_level="E2"),
              report("b","Qwen 3.1 code available",source_type="official",news_level="E2",
                     published_at="2026-12-29T00:00:00Z"),
              report("c","Qwen 3.1 开放权重",source_type="official",news_level="E2",
                     published_at="2026-12-29T01:00:00Z")]
        group(rows,NOW,self.policy)
        self.assertEqual(rows[0]["advances"],["b","c"])
        self.assertEqual(rows[0]["event_at"],rows[2]["published_at"])

    def test_incompatible_paper_links_and_semantic_conflict(self):
        a,b=report("a","Introducing Qwen 3.1"),report("b","正式发布 Qwen 3.1")
        policy=dict(self.policy,outbound={"a":["https://arxiv.org/abs/2612.12345"],"b":["https://arxiv.org/abs/2612.54321"]},
                    semantic=[dict(left="a",right="b",outcome="same",confidence=1)])
        group([a,b],NOW,policy)
        self.assertNotEqual(a["event"],b["event"])
        policy.pop("outbound")
        a.pop("attribution")
        b.pop("attribution")
        policy["semantic"][0]["outcome"]="different"
        group([a,b],NOW,policy)
        self.assertNotEqual(a["event"],b["event"])

    def test_roundup_and_distinct_models_not_joined(self):
        rows=[report("a","摩尔线程正式发布 MTT S6000 旗舰 GPU"),
              report("b","摩尔线程正式发布 MTT T1000 旗舰 GPU"),
              report("c","早报：摩尔线程正式发布 MTT S6000 旗舰 GPU")]
        group(rows,NOW,self.policy)
        self.assertEqual(len({x["event"] for x in rows}),3)

    def test_zone_order_and_duplicate_measurement(self):
        a=report("a","Introducing Qwen 3.1",published_at="2026-12-29T06:10:00+08:00")
        b=report("b","正式发布 Qwen 3.1",published_at="2026-12-28T22:15:00Z")
        group([b,a],NOW,self.policy)
        self.assertEqual(b["reports"],["a","b"])
        group([b,a],"2026-12-29T16:00:00+08:00",self.policy)
        self.assertEqual(len(a["samples"]),1)
        self.assertEqual(a["samples"][0][0],NOW)

    def test_candidate_budget_and_no_repeated_clusters(self):
        a=report("a","Mosaic Labs releases a Beacon detection framework",_restored=True)
        b=report("b","Beacon software from Mosaic enters preview",_restored=True)
        c=report("c",b["title"],_restored=True)
        b["event"]=c["event"]="existing"
        b["reports"]=c["reports"]=["b","c"]
        self.assertEqual(len(candidates([a,b,c],self.policy,history=True)),1)

    def test_generic_pair_is_not_progress_even_with_model_confidence(self):
        a=report("a","Making safe computing a key advantage")
        b=report("b","Making digital logistics a global advantage")
        policy=dict(self.policy,semantic=[dict(left="a",right="b",outcome="update",confidence=.99)])
        group([a,b],NOW,policy)
        self.assertNotEqual(a["event"],b["event"])
        self.assertEqual(b["advances"],[])

    def test_tutorials_sharing_products_stay_separate(self):
        a=report("a","Run distributed training on a Nebula platform with Oriole 3.1")
        b=report("b","Build a distributed analytics workflow on a Nebula platform with Oriole 3.1")
        policy=dict(self.policy,semantic=[dict(left="a",right="b",outcome="same",confidence=.99)])
        group([a,b],NOW,policy)
        self.assertNotEqual(a["event"],b["event"])

    def test_a_followup_article_needs_a_verifiable_milestone(self):
        a=report("a","Riverside joins local transit pilot in North Park")
        b=report("b","North Park transit observations from Riverside")
        policy=dict(self.policy,semantic=[dict(left="a",right="b",outcome="update",confidence=.99)])
        group([a,b],NOW,policy)
        self.assertEqual(a["event"],b["event"])
        self.assertEqual(b["advances"],[])

    def test_bilingual_recall_requires_separate_decision(self):
        a=report("a","研究团队在盐湖中发现新型古菌",title_en="Researchers discover novel archaea in salt lake",news_level="E1")
        b=report("b","Novel archaea found in pristine salt lake by researchers")
        group([a,b],NOW,self.policy)
        self.assertNotEqual(a["event"],b["event"])
        self.assertEqual(candidates([a,b],self.policy),[("a","b")])
        group([a,b],NOW,dict(self.policy,semantic=[dict(left="a",right="b",outcome="same",confidence=.98)]))
        self.assertEqual(a["event"],b["event"])

    def test_archive_handover_preserves_previous_slugs(self):
        first=report("a","New portable instruments for precision quantum sensing",event_aliases=["old-alias"])
        second=report("b",first["title"],event="old-slug",reports=["b"])
        group([first,second],NOW,dict(self.policy,legacy_events={"original-slug":"a"}))
        self.assertEqual(set(first["event_aliases"]),{"old-alias","old-slug","original-slug"})
        group([first,second],NOW,self.policy)
        self.assertEqual(set(first["event_aliases"]),{"old-alias","old-slug","original-slug"})
