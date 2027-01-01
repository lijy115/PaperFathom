"""V2.4.1. Tests use fixed public-style fixtures only."""
import json
import unittest
from paperfathom import ai, bulletin, markets, news, publisher
from paperfathom.classifier import load_rules
from test_newsdesk import report


class Wire(unittest.TestCase):
    stamp="2026-12-29T08:00:00Z"

    def setUp(self):
        rules=load_rules()
        self.policy=dict(rules["scoring"]["event_attention"],sources={},window_hours=rules["scoring"]["news"]["window_hours"])
        self.assertEqual(self.policy["window_hours"],24)

    def test_month_translation_is_scoped_to_the_matching_official_period(self):
        src="Output up by 1.2% in the euro area. The result covers October 2026 and September 2025."
        zh="欧元区产出在2026年10月增长1.2%。"
        en="Output in the euro area rose 1.2% in October 2026."
        markets.check_indicator(zh,en,src)
        for check in (markets.check_market,bulletin.safe_strings):
            check([zh,en],src,indicator=True)
            with self.assertRaises(ValueError):
                check([zh],src)
            for bad in ("2026年9月","2025年10月","2026年10月31日","2026年10月3%","2026年10.2月"):
                with self.assertRaises(ValueError):
                    check([zh.replace("2026年10月",bad)],src,indicator=True)
        for other in ("September 2025","October 2025","September 2026"):
            with self.assertRaises(ValueError):
                markets.check_indicator(zh,en.replace("October 2026",other),src)
        for wrong in (zh.replace("增长","下降"),zh.replace("1.2%","1.2个百分点"),
                      zh.replace("1.2%","1.2万元"),zh+"另计2026年10月31日。"):
            with self.assertRaises(ValueError):
                markets.check_indicator(wrong,en,src)
        with self.assertRaises(ValueError):
            markets.check_indicator(zh,en.replace("rose","fell"),src)

    def test_checked_quarter_and_trade_units(self):
        src="The international goods trade deficit was €18.3 bn in the third quarter of 2026."
        zh="欧元区货物贸易逆差在2026年第三季度达到€18.3 bn。"
        markets.check_indicator(zh,src,src)
        for original,change in (("€","$"),("18.3","18.4"),("bn","million"),("三","二")):
            with self.assertRaises(ValueError):
                markets.check_indicator(zh.replace(original,change),src,src)

    def test_eurostat_repair_needs_unchanged_release_and_unanimous_review(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from copy import deepcopy
        source="https://ec.europa.eu/eurostat/en/web/products-euro-indicators/w/4-28122026-ap"
        feeds=load_rules()["sources"]["daily_feeds"]
        released="2026-12-28T10:00:00+00:00"
        body=("In October 2026, services output in the euro area rose 1.2%. "
              "This was the first seasonally adjusted estimate for the reporting period.")
        r=report("news-"+"a"*24,"Services output up by 1.2% in the euro area",url=source,
                 published_at=released,sources=["eurostat"],abstract=body,backfill=True,ingestion_mode="backfill",
                 source_type="official",category="财经市场")
        bulletin.acquire([r],feeds,history=True,allowed=set())
        r["check"].update(review=bulletin.REPAIR,decline="claim",rejections=1)
        draft=dict(title_zh="欧元区服务业产出增长",title_en="Services output rises in the euro area",
                   brief="据欧盟统计局初估，2026年10月欧元区经季节调整的服务业产出增长1.2%。",
                   brief_en="The initial estimate shows seasonally adjusted services output in the euro area rose 1.2% in October 2026.",
                   entities=["Eurostat"])
        entry=dict(source=source,origin="eurostat",published=released,source_key=ai.source_key(r),
                   revision=bulletin.REPAIR,material=r["check"]["digest"],proposal=draft)
        checks=dict.fromkeys(bulletin.CHECKS,True)
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai,"ROOT",Path(tmp)):
            edits=Path(tmp)/"rules"/"edits.yaml"
            edits.parent.mkdir()
            edits.write_text(json.dumps({r["id"]:entry}),encoding="utf8")
            for mismatch in (dict(backfill=False),dict(ingestion_mode="live"),dict(published_at=self.stamp),
                             dict(_excerpt=body+" Updated."),dict(source_type="media"),dict(url=source+"?other")):
                self.assertIsNone(bulletin._release_proposal(dict(r,**mismatch)))
            bulletin.acquire([r],feeds,history=True,allowed=set())
            job=next(bulletin.repair_briefs([r]))[1][0]
            self.assertEqual(job["revision"],bulletin.REVIEW)
            for key in bulletin.CHECKS:
                with self.assertRaises(ValueError):
                    bulletin.accept(deepcopy(job),{**checks,key:False})
            self.assertNotIn("story",r)
            self.assertEqual(bulletin.accept(job,checks),1)
            self.assertTrue(bulletin.usable_story(r))
            self.assertEqual(r["story"]["brief"],draft["brief"])
            self.assertIsNone(bulletin._release_proposal(r))

    def test_treasury_review_needs_prior_claim_rejection_and_direct_material(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from copy import deepcopy
        url="https://home.treasury.gov/news/press-releases/op730/"
        body=("The Treasury reported net inflows in October 2026. Net foreign private inflows "
              "exceeded net foreign official outflows during the month.")
        r=report("news-"+"b"*24,"Treasury international capital data",url=url,published_at=self.stamp,
                 backfill=True,ingestion_mode="backfill",source_type="official",category="财经市场",
                 sources=["ustreasury"],_excerpt=body,_via="metadata")
        draft=dict(title_zh="美国十月国际资本净流入",title_en="U.S. records net capital inflows",
                   brief="美国财政部的十月数据显示，境外私人部门资金净流入超过了境外官方部门资金净流出。",
                   brief_en="The Treasury reported that private net inflows outweighed official net outflows in October.",
                   entities=["美国财政部"])
        entry=dict(origin="ustreasury",source=url,published=self.stamp,material=ai.sha(body),
                   source_key=ai.source_key(r),proposal=draft,revision=bulletin.REPAIR)
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai,"ROOT",Path(tmp)):
            edits=Path(tmp)/"rules"/"edits.yaml"
            edits.parent.mkdir()
            edits.write_text(json.dumps({r["id"]:entry}),encoding="utf8")
            self.assertIsNone(bulletin._release_proposal(r))
            r["check"]=dict(at=self.stamp,via="metadata",result="material",digest=ai.sha(body),
                            review=bulletin.REPAIR,decline="claim",rejections=1)
            self.assertEqual(bulletin._release_proposal(r),entry)
            for change in (dict(_via="feed"),dict(_excerpt=body+" Update."),dict(ingestion_mode="live"),
                           dict(check=dict(r["check"],decline="content")),dict(event_notice=True)):
                self.assertIsNone(bulletin._release_proposal(dict(r,**change)))
            for other in (url.replace(".gov/",".gov.example.org/"),url+"?ref=home",url.replace("https:","http:")):
                changed=dict(r,url=other)
                altered=dict(entry,source=other,source_key=ai.source_key(changed))
                edits.write_text(json.dumps({r["id"]:altered}),encoding="utf8")
                self.assertIsNone(bulletin._release_proposal(changed))
            edits.write_text(json.dumps({r["id"]:entry}),encoding="utf8")
            self.assertEqual(bulletin._recheck_terms(r,bulletin.REPAIR,r["check"]),bulletin.REVIEW)
            r["check"].update(review=bulletin.REVIEW,previous=dict(count=1,decline="claim",
                              review=bulletin.REPAIR,digest=ai.sha(body)))
            for k in ("decline","rejections"):
                del r["check"][k]
            job=next(bulletin.repair_briefs([r]))[1][0]
            checks=dict.fromkeys(bulletin.CHECKS,True)
            with self.assertRaises(ValueError):
                bulletin.accept(deepcopy(job),dict(checks,translations_agree=False))
            self.assertNotIn("story",r)
            self.assertEqual(bulletin.accept(job,checks),1)
            self.assertEqual(r["story"]["brief"],draft["brief"])
            self.assertIsNone(bulletin._release_proposal(r))

    def test_us_fiscal_index_rollover_partial_and_untrusted_slices(self):
        from datetime import date
        from unittest.mock import Mock,patch
        from paperfathom import collector
        config=load_rules()["sources"]
        name="ustreasury"
        spec=config["daily_feeds"][name]
        client=collector.Client(dict(config,sources={name:spec}))
        def sample(year):
            entry=dict(sectionSlug="press-releases",date=f"{year}-01-01",datetime=f"{year}-01-01T16:00:00Z",
                       url=f"/news/press-releases/id{year}/",title="Treasury announces investment fund rules")
            return dict(category="press-releases",count=1,items=[entry],range=dict(startYear=year,endYear=year))
        def shard(year):
            return dict(startYear=year,endYear=year,count=1,path=f"/news-data/press-releases/search/{year}.json")
        def get(index,*parts):
            config["news_mode"]="backfill"
            client.get=Mock(side_effect=[json.dumps(item) for item in (index,*parts)])
            return collector.us_fiscal(client,name,date(2025,12,30),date(2026,1,2),{})
        with patch.object(collector.time,"sleep"),patch.object(bulletin,"read_public",return_value="User-agent: *\nAllow: /"):
            current=shard(2026)
            first=dict(category="press-releases",searchShards=[current,shard(2025)],total=2)
            rows=get(first,sample(2026),sample(2025))
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]["published_at"],"2026-01-01T16:00:00+00:00")
            self.assertEqual(rows[0]["abstract"],"")
            self.assertTrue(rows[0]["url"].startswith("https://home.treasury.gov/news/press-releases/"))
            self.assertEqual(len(get(dict(first,searchShards=[shard(2025)],total=1),sample(2025))),1)
            for invalid in (dict(first,total=1),dict(first,searchShards=[current,current]),
                            dict(first,searchShards=[current],total=1),
                            dict(first,searchShards=[dict(current,path="//example.org/search/2026.json"),shard(2025)])):
                with self.assertRaises(ValueError):
                    get(invalid)
                self.assertEqual(client.get.call_count,1)
            for changes in (dict(datetime="2026-01-01"),dict(date="2025-12-25"),
                            dict(url="/not/official"),dict(url="//example.org/news/press-releases/id1/"),
                            dict(title=""),dict(sectionSlug="unknown")):
                bad=sample(2026)
                bad["items"][0].update(changes)
                with self.assertRaises(ValueError):
                    get(first,bad)
            with self.assertRaises(ValueError):
                get(first,dict(sample(2026),items=[]))
            for slug in ("statements-remarks","testimonies",".","readouts"):
                other=sample(2026)
                other["items"][0]["sectionSlug"]=slug
                self.assertEqual(len(get(first,other,sample(2025))),1)
            with patch.object(bulletin,"read_public",return_value="User-agent: *\nDisallow: /news-data/"):
                with self.assertRaises(collector.PublisherPolicyError):
                    get(first)
                client.get.assert_not_called()

    def test_us_fiscal_release_verifies_metadata_against_the_exact_record(self):
        from unittest.mock import patch
        spec=load_rules()["sources"]["daily_feeds"]["ustreasury"]
        title="Treasury announces investment fund rules"
        self.assertTrue(markets.admit(title,"ustreasury"))
        for excluded in ("Readout of a meeting on capital investment","Stock picks for funds","Secretary remarks on financial markets"):
            self.assertFalse(markets.admit(excluded,"ustreasury"))
        base="https://home.treasury.gov/news/press-releases/id2026"
        page=('<link rel="canonical" href="'+base+'"><meta property="og:title" content="'+title+'">'
              '<time datetime=2026-01-01T16:00:00Z></time><meta name="description" content="The department issued '
              'new reporting requirements for investment fund managers following a public consultation.">')
        def acquire(body):
            row=report("test",title,sources=["ustreasury"],url=base+"/",published_at="2026-01-01T16:00:00+00:00")
            def fetch(url,size):
                if url.endswith("/robots.txt"):
                    return "User-agent: *\nAllow: /"
                self.assertEqual(url,row["url"])
                return body
            with patch.object(bulletin.time,"sleep"):
                bulletin.acquire([row],{"ustreasury":spec},history=True,read=fetch)
            return row["check"]["result"]
        self.assertEqual(acquire(page),"material")
        for other in (page.replace(title,"Markets statement"),page.replace("16:00","15:59"),
                      page.replace("00Z","00"),page.replace(base,base+"8"),page+page,
                      page+'<meta name="robots" content="nosnippet">'):
            self.assertEqual(acquire(other),"no_description")
        for url in (base+"?id=1",base.replace("gov/","gov.example.org/"),base.replace("https:","http:")):
            self.assertFalse(bulletin.permitted("home.treasury.gov",spec,url))

    def test_fiscal_recheck_accepts_only_the_matching_official_continuation(self):
        from unittest.mock import patch
        url="https://home.treasury.gov/news/press-releases/op730"
        title="Treasury updates the investment fund reporting rules"
        stamp="2026-01-01T16:00:00Z"
        spec=load_rules()["sources"]["daily_feeds"]["ustreasury"]
        opening=("WASHINGTON – The Treasury Department issued an updated set of reporting rules for "
                 "investment fund managers following a public consultation with investor groups. "
                 "The proposal reflects feedback from")
        continued=opening+" small firms on how the department can simplify the filing process."
        meta=(f'<link rel="canonical" href="{url}"><meta property="og:title" content="{title}">'
              f'<time datetime="{stamp}"></time><meta name="description" content="{opening}">')
        body='<div class="text field--name-field-news-body field__item"><p>'+continued+'</p></div>'
        row=report("test",title,sources=["ustreasury"],url=url,published_at=stamp)
        def review(html,record=row,claimed=opening):
            doc=bulletin.FiscalRelease()
            doc.feed(html)
            return bulletin.fiscal_description(record,html,doc,claimed)
        self.assertEqual(review(meta+body),continued)
        self.assertEqual(review(meta+'<aside>'+body+'</aside>'+body),continued)
        rate=meta.replace("reporting rules","1.5% reporting rules")
        self.assertEqual(review(rate+body.replace("reporting rules","15% reporting rules"),
                                claimed=opening.replace("reporting rules","1.5% reporting rules")),"")
        self.assertEqual(review(rate+body.replace("reporting rules","-1.5% reporting rules"),
                                claimed=opening.replace("reporting rules","1.5% reporting rules")),"")
        for variant in (body+body,body.replace("investment","community"),
                        body.replace("news-body","news-body-copy"),
                        body.replace("process.","process"),body.replace("small","sponsor"),
                        body.replace("small","“small”"),body.replace("small",'<img src="cover">small'),
                        body.replace("small","©"),body.replace("small","long "*160),
                        f"<blockquote>{body}</blockquote>",f"<script>{body}</script>"):
            self.assertEqual(review(meta+variant),"")
        for variant in (meta.replace(stamp,"2026-01-01T17:00:00Z"),meta.replace(title,"Other"),
                        meta.replace(url,url+"8"),meta+'<meta name="robots" content="nosnippet">'):
            self.assertEqual(review(variant+body),"")
        self.assertEqual(review(meta+body,dict(row,sources=["fedwire"])),"")
        self.assertEqual(review(meta+body,claimed=opening[:-8]),"")
        self.assertEqual(review(meta.replace(opening,continued)+body,claimed=continued),"")
        def fetch(address,size):
            if address.endswith("robots.txt"):
                return "User-agent: *\nAllow: /"
            self.assertEqual(url,address)
            return meta+body
        with patch.object(bulletin.time,"sleep"):
            bulletin.acquire([row],{"ustreasury":spec},read=fetch)
            self.assertEqual(row["_excerpt"],opening)
            row["check"].update(decline="omitted",rejections=1)
            bulletin.acquire([row],{"ustreasury":spec},read=fetch,history=True)
            self.assertEqual(row["_excerpt"],continued)
            self.assertEqual(row["check"]["digest"],ai.sha(continued))
            self.assertEqual(row["check"]["previous"]["digest"],ai.sha(opening))
            row["check"].update(decline="omitted",rejections=1)
            bulletin.acquire([row],{"ustreasury":spec},read=fetch,history=True)
            self.assertNotIn("_excerpt",row)
            self.assertNotIn("story",row)

    def test_indicator_code_date_and_public_policy(self):
        from unittest.mock import Mock,patch
        from paperfathom import collector,static
        from paperfathom.classifier import indicator_feed,validate
        rules=load_rules()
        spec=rules["sources"]["daily_feeds"]["eurostat"]
        self.assertEqual(spec["url"],indicator_feed())
        feed=dict(sources={"eurostat":spec},feed_days=2)
        client=collector.Client(feed)
        item="""<entry><link href="https://ec.europa.eu/eurostat/product?code=2-28122026-ap"/>
          <title>Euro area annual inflation</title><published>2026-12-28T10:00:00Z</published>
          <updated>2026-12-29T14:00:00Z</updated>
          <summary>The monthly release contains updated inflation figures and a new estimate for the euro area.</summary></entry>"""
        prefix='<feed xmlns="http://www.w3.org/2005/Atom">'
        policy=Mock(can_fetch=Mock(return_value=True))
        with patch.object(bulletin,"robot_rules",return_value=(policy,"")),patch.object(client,"get") as get:
            get.return_value=(prefix+item+"</feed>").encode()
            one,=collector.euro_indicators(client,"eurostat")
            self.assertEqual(one["published_at"],"2026-12-28T10:00:00+00:00")
            self.assertEqual(one["source_updated_at"],"2026-12-29T14:00:00+00:00")
            self.assertEqual(one["url"],"https://ec.europa.eu/eurostat/en/web/products-euro-indicators/w/2-28122026-ap")
            self.assertEqual(one["url"],publisher.link(one["url"]))
            old=dict(one,sources=["eurostat"])
            self.assertIn("CC BY 4.0",static.indicator_credit(old))
            self.assertEqual(static.indicator_credit(dict(one,sources=["other"])),"")
            for invalid in [item+item,item.replace("28122026","29122026"),item.replace("published","created"),
                            item.replace("ec.europa.eu","example.org"),item.replace("-ap","-ap/../other")]:
                get.return_value=(prefix+invalid+"</feed>").encode()
                with self.assertRaises(ValueError):
                    collector.euro_indicators(client,"eurostat")
            get.reset_mock()
            policy.can_fetch.return_value=False
            with self.assertRaises(collector.PublisherPolicyError):
                collector.euro_indicators(client,"eurostat")
            get.assert_not_called()
        spec["url"]+="&extra=1"
        with self.assertRaises(ValueError):
            validate(rules)
        self.assertTrue(markets.admit("GDP in the euro area","eurostat"))
        self.assertFalse(markets.admit("Trade for unrelated countries","eurostat"))
        self.assertFalse(markets.admit("Euro area conference announced","eurostat"))

    def test_indicator_retry_requires_identical_publisher_title_and_timestamp(self):
        from unittest.mock import patch
        from paperfathom import collector
        spec=load_rules()["sources"]["daily_feeds"]["eurostat"]
        feeds=dict(sources={"eurostat":spec},feed_days=30)
        entry=dict(url="https://ec.europa.eu/eurostat/en/web/products-euro-indicators/w/2-28122026-ap",
                   title="Euro area annual inflation",published_at="2026-12-28T10:00:00+00:00",
                   abstract="The statistical office released an updated estimate of annual inflation for the reporting month.")
        target=report("news-"+"4"*24,entry["title"],url=entry["url"],published_at=entry["published_at"],sources=["eurostat"])
        for update in [dict(title="A different indicator"),dict(published_at="2026-12-29T13:00:00Z"),{}]:
            with patch.object(collector,"euro_indicators",return_value=[dict(entry,**update)]):
                bulletin.backread([target],feeds)
                self.assertEqual(bool(target.get("abstract")),not update)

    def test_boundary(self):
        for at,expected in [("2026-12-28T07:59:59Z",False),("2026-12-28T08:00:00Z",False),
                            ("2026-12-28T08:00:01Z",True),(self.stamp,True),("2026-12-29T08:00:01Z",False)]:
            row=report("a","Observation",published_at=at,news_level="E1",eligible=True)
            news.group([row],self.stamp,self.policy)
            self.assertEqual(len(news.ranking([row])),int(expected))

    def test_copy_backfill_and_new_step(self):
        old=report("a","Product preview",published_at="2026-12-24T08:00:01Z",eligible=True,news_level="E1")
        copy=report("b","Repost",published_at=self.stamp)
        fresh=report("c","Launch",published_at=self.stamp,backfill=True)
        self.policy["bindings"]={"a":{"key":"joint"},"b":{"key":"joint","copy":"a","step":"launch"},
                                 "c":{"key":"joint","step":"launch"}}
        news.group([copy,old,fresh],self.stamp,self.policy)
        self.assertEqual(old["event_at"],old["published_at"])
        self.assertEqual(news.ranking([old]),[])
        fresh.pop("backfill")
        news.group([old,copy,fresh],self.stamp,self.policy)
        self.assertEqual(old["event_at"],self.stamp)
        self.assertEqual(old["heat_parts"]["24"]["chains"],1)
        self.assertEqual(len(news.ranking([old,old])),1)

    def test_separate_rolling_and_historical_samples(self):
        row=report("a","Observation",published_at=self.stamp,news_level="E1",eligible=True)
        news.group([row],self.stamp,self.policy)
        first=row["samples"][0]
        self.assertEqual(first[1],row["heat"]["720"])
        self.assertEqual(first[6],row["heat"]["24"])
        row["samples"]=[first[:6]]
        news.group([row],"2026-12-29T10:00:00Z",self.policy)
        self.assertEqual(len(row["samples"][0]),6)
        self.assertEqual(row["samples"][1][6],row["heat"]["24"])

    def test_facets(self):
        a=report("a","NVIDIA releases AI chip and reports earnings",desk="芯片与算力",nature="产品发布",reports=["a","b"])
        b=report("b","临床医学影像与遥感卫星",desk="医学科技",reports=["a","b"])
        markets.sections([a,b],{})
        self.assertEqual(a["desk"],"芯片与算力")
        self.assertEqual(set(a["sections"]),set(markets.SECTIONS)-{"科研开源"})
        self.assertEqual(len(markets.LEGACY),12)
        markets.sections([b,a],{})
        self.assertEqual(len(a["sections"]),6)

    def test_spam_and_financial_numbers(self):
        self.assertTrue(markets.admit("外匯基金發行債券","hkbulletins"))
        self.assertFalse(markets.admit("薦股 热门股票 目标价 买入","hkbulletins"))
        self.assertFalse(markets.admit("荐股 目标价","other"))
        self.assertTrue(markets.admit("SEC proposes a securities trading rule","secwire"))
        markets.check_market(["同比 8%"],"Sales increased 8% YoY")
        for claim in ["增长 8%","$8 million","同比 8","盘后 8","NASDAQ","目标价"]:
            with self.assertRaises(ValueError):
                markets.check_market([claim],"Reported 8 users")
        r=report("m","Federal Reserve statement",category="财经市场")
        job=bulletin.request([r],"flash")
        self.assertIn("market",json.loads(job["raw"])["text"]["format"]["schema"]["properties"]["items"]["items"]["properties"])

    def test_business_revenue_requires_explicit_source_measurement(self):
        for metric in ("处理器收入","芯片收入","產品收入","销售收入","業務收入","營業收入"):
            with self.subTest(metric=metric):
                markets.check_market(["Business revenue grew 8%"],metric+"增长8%")
                markets.check_market([metric+"增长8%"],"Business revenue grew 8%")
        for other in ("工资收入","税收收入","个人收入","净利润","投资收益","家庭收入","收入","net income"):
            with self.subTest(other=other),self.assertRaises(ValueError):
                markets.check_market(["Revenue grew 8%"],other+"增长8%")
        with self.assertRaises(ValueError):
            markets.check_market(["净利润下降8%"],"处理器收入下降8%")

    def test_revenue_forecasts_must_keep_the_estimate_qualification(self):
        src="上期业务收入增长4%。分析师预计本期产品收入将增长7.5%，芯片收入将增长8%。"
        markets.check_market(["Revenue rose 4%. Analysts forecast revenue growth of 7.5% and 8%.",
                              "研究机构预计产品收入增长7.5%。"],src)
        for wrong in ("Revenue grew 7.5%.","芯片收入增长8%。","Sales revenue was up 8%.",
                      "Revenue grew 8%. Analysts estimate revenue will rise 4%.",
                      "产品收入增长7.5%，预计明年将继续增长。"):
            with self.subTest(wrong=wrong),self.assertRaises(ValueError):
                markets.check_market([wrong],src)
        with self.assertRaises(ValueError):
            markets.check_market(["本季度芯片收入下降8%。"],"Analysts expect chip revenue to decline 8%.")

    def test_financial_claims_in_a_technology_story_use_the_same_checks(self):
        r=report("tech","研究机构分析手机芯片业务变化",_excerpt="分析师预计手机处理器收入下降8%，厂商同时开发服务器处理器。")
        item=dict(i=0,desk="芯片与算力",nature="媒体报道",title_zh="分析师预计芯片业务承压",
                  title_en="Analysts expect pressure on chip revenue",
                  brief="报告称分析师预计该企业手机处理器收入下降8%，该企业还在开发服务器处理器。",
                  brief_en="Analysts forecast an 8% drop in mobile chip revenue.",entities=[])
        self.assertFalse(bulletin.market_item(r))
        for wrong in ("Mobile chip revenue fell 8%.","Analysts expect net income to decline 8%."):
            job=bulletin.request([r],"flash")
            with self.assertRaises(ValueError):
                bulletin.accept(job,{"items":[dict(item,brief_en=wrong)]})
            self.assertEqual(job["declines"],["claim"])
            self.assertNotIn("story",r)
        self.assertEqual(bulletin.accept(bulletin.request([r],"flash"),{"items":[item]}),1)
        self.assertEqual(r["story"]["desk"],"芯片与算力")

    def test_market_identifiers_and_periods(self):
        source="Q4 revenue 8亿元. NASDAQ: NVDA and NYSE: IBM. Shares rose 1% YoY."
        markets.check_market(["Q4 营收 8亿元","NASDAQ: NVDA","股价上涨 1%"],source)
        for claim in ("NYSE: NVDA","NASDAQ: IBM","Q1 营收 8亿元","净利润 8亿元","8亿港元",
                      "收盘价为 8亿元","$TSLA","股价下跌 1%","环比 1%","盘中 1%","建议持有"):
            with self.subTest(claim=claim),self.assertRaises(ValueError):
                markets.check_market([claim],source)

    def test_amount_integrity_before_desk_assignment(self):
        for source,claim in [("Revenue 1685.7亿美元","1685.7 billion dollars"),
                             ("RMB6 billion","US$6 billion"),("60亿元","60 billion"),
                             ("-US$6 billion","US$6 billion"),("$2m","$2b"),
                             ("4.19 million","4.19 billion"),("12億港元","12港元"),
                             ("-2.4%","2.4%"),("26.40港元","26.40美元"),("8 million","8%")]:
            with self.subTest(claim=claim),self.assertRaisesRegex(ValueError,"unsupported market claim"):
                bulletin.safe_strings([claim],source)
        bulletin.safe_strings(["HK$26.40","60%","2027 Cadillac"],"价格26.40港元，比例60％，2027")
        bulletin.safe_strings(["USD 4.19 billion"],"US$4.19 billion")
        bulletin.safe_strings(["Q4","4.2 GHz"],"Q4 CPU runs at 4.2 GHz")
        self.assertFalse(markets.amounts("2027 Cadillac, 2026 European releases"))
        with self.assertRaises(ValueError):
            markets.check_market(["7 crore"],"7 lakh")

    def test_bilingual_correction_is_atomic_and_requires_both_earlier_texts(self):
        uid="news-"+"a"*24
        story=dict(level="E1",model=ai.MODEL,at=self.stamp,entities=[],refs=[uid],nature="媒体报道",
                   desk="政策与产业",brief="先前导读。",brief_en="Earlier report.",fingerprint="8"*64)
        row=report(uid,"Software release",story=story)
        edit=dict(source=row["url"],reference="https://example.org/update",reason="Correct the release stage",
                  fingerprint=story["fingerprint"],before=ai.sha(story["brief_en"]),
                  before_zh=ai.sha(story["brief"]),brief="软件尚在开发中。",brief_en="The software is in development.")
        for key in ("before_zh","brief"):
            partial=dict(edit)
            del partial[key]
            publisher.apply_news_edits([row],{uid:partial})
            self.assertIs(row["story"],story)
        for change in (dict(before="0"*64),dict(before_zh="0"*64),dict(brief=""),dict(brief_en=" "),
                       dict(brief=None),dict(brief_en=[]),dict(fingerprint="9"*64)):
            publisher.apply_news_edits([row],{uid:dict(edit,**change)})
            self.assertIs(row["story"],story)
        publisher.apply_news_edits([row],{uid:edit})
        self.assertEqual(row["story"],dict(story,brief=edit["brief"],brief_en=edit["brief_en"]))
        corrected=row["story"]
        publisher.apply_news_edits([row],{uid:edit})
        self.assertIs(row["story"],corrected)
        self.assertEqual(story["brief_en"],"Earlier report.")

    def test_verified_correction_preserves_prior_reading(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        uid="news-"+"c"*24
        story=dict(level="E1",model=ai.MODEL,at=self.stamp,entities=[],refs=[uid],nature="媒体报道",
                   desk="芯片与算力",brief_en="An earlier rendering.",fingerprint="1"*64)
        row=report(uid,"Chip revenue",story=story)
        edit=dict(source=row["url"],reference="https://example.org/release",reason="Correct scale",
                  fingerprint=story["fingerprint"],before=ai.sha(story["brief_en"]),brief_en="Verified scale.")
        for override in (dict(source="https://example.org/new"),dict(fingerprint="2"*64),
                         dict(before="3"*64),dict(reference=""),dict(reason="")):
            publisher.apply_news_edits([row],{uid:dict(edit,**override)})
            self.assertIs(row["story"],story)
        prior=dict(row)
        publisher.apply_news_edits([row],{uid:edit})
        publisher.apply_news_edits([row],{uid:dict(edit,brief_en="Unexpected second edit.")})
        self.assertEqual(row["story"],dict(story,brief_en=edit["brief_en"]))
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"readings.json"
            publisher.retain_analysis(path,[prior],[row])
            publisher.retain_analysis(path,[prior],[row])
            self.assertEqual([x["story"] for x in ai.read_checked(path).values()],[story])

    def test_reviewed_references_can_be_published(self):
        bindings=self.policy["bindings"]
        for uid,decision in bindings.items():
            ref=decision.get("reference")
            if ref:
                with self.subTest(report=uid):
                    self.assertTrue(ref.startswith("https://") and publisher.link(ref))

    def test_balance(self):
        rows=[dict(eligible=True,event=str(i),id=str(i),reports=[str(i)],sections=["财经市场"] if i<6 else ["医学科技"],
                   event_at=self.stamp,heat={"24":100-i}) for i in range(9)]
        self.assertEqual([r["id"] for r in news.ranking(rows)],list("012678"))
