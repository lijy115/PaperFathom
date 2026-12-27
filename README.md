<img src="web/mark.svg" alt="研海" width="64">

# PaperFathom · 研海

[访问研海](https://lijy115.github.io/PaperFathom/) · [科研日报](https://lijy115.github.io/PaperFathom/daily/) · [RSS](https://lijy115.github.io/PaperFathom/rss.xml) · [更新记录](CHANGELOG.md) · [MIT](LICENSE)

PaperFathom tracks computer vision, multimodal AI and world models in general research, medical imaging and remote sensing.

An Automated Platform for Scholarly Discovery, Analysis and Tracking

**Explore the depths of research. 探索学术之海，洞见科研前沿。**

研海追踪计算机视觉、多模态、世界模型和医学影像、遥感影像应用。目标是让研究者在每天 5～15 分钟内发现值得精读的研究，并沿出处了解后续进展。

![研海真实首页](web/previews/home.png)

[学术论文](web/previews/papers.png) · [热点新闻](web/previews/news.png) · [科研日报](web/previews/daily.png) · [手机首页](web/previews/mobile-home.png)

截图取自 2026-12-27 的正式站点。数据量随每日更新变化。

## 论文筛选与公开证据

[正式论文库](https://lijy115.github.io/PaperFathom/papers/)按研究身份去重。检索返回量包含各来源重复命中，累计候选包含未通过复核的历史题录。L2 正式收录、L3 重点推荐、L4 每日精选候选进入默认检索和矩阵。L0、L1、通知仍可通过原链接及收藏查看。日报按新进展选材，精选可以为空。来源声誉、站内关注与新闻热度均不能替代方法证据。

研究相关度 R 考察主题、目标、方法、任务、领域和专题。阅读推荐度 P 按已知权重折算，详情显示可用权重。缺摘要时保留核心线索待复核。U 表示没有完成正式评价，摘要支持的推荐只表示值得跟踪。七维 Q 要求全文、两份独立评阅、证据定位与分歧检查。旧五维分数单列，D 限于 L2，C 限于 L3。配置见 [评分规则](rules/scoring.yaml)。

首轮复评固定于 public-data 的 `e81bac907604306be64d97a2017d95f383ca88c5`。Crossref 核对 DOI 与出版类型，OpenAlex 只保存倒排摘要校验结果，DataCite 同名作者匹配仅供关联核查。会议轨道与展示形式独立处理。会议目录运行 `python -m paperfathom.collector` 做限量可用性核查，目录命中不会自动收录。检索采用滚动期刊和会议补查，题录覆盖不代表整届覆盖。

V1.2.1　按题名、第一作者、DOI 和 LNCS 卷号复核 MICCAI 主会记录。区分摘要定位、权利待核、可分析材料和已解读。定向补查同时限量续查四个旧窗口。访问验证页不代替摘要，许可不明时不生成译文。

V1.2.2　手动模式 directories 按原始题名、稳定标识和研究词表检查 PMLR、ECVA、ACL 与 IJCAI，单源每批最多新增三条，日常轮转一个目录。只保留元数据和来源链接。目录可用性、摘要状态和发表轨道分别核验，不能推算整届录用率。

V1.2.3　由 Crossref 逐项匹配 60 种期刊、95 个 ISSN。journal_registry 每行依次记录出版机构、印刷与电子 ISSN。区分在线日期和卷期，分离近月、历史与 PubMed 期刊窗口。短期游标不跨运行器复用，持久检查点使用日期和偏移。

V1.2.4　按正式身份与材料等级补查，Europe PMC 逐项核对 DOI 与 JATS 许可。维护十七项科研术语和量纲检查，复用有效旧译。手动 daily 与每日流程均执行范围复核。未能确认授权时只保留题名线索，摘要空缺继续排队。

V1.2.5　RQ-2 使用固定权重分母，首次公开时间参与时效判断。P 按阅读顺序展示，C 反映材料与意见一致性。L4 不代表正式学术评级。五个入口分开呈现预印本与学术精选等集合。保留原 173 条参考标注，新增 132 条按题名独立进行的 AI 辅助范围判断，cal 用于校准，blind 留作评测。未获专家复核，不能外推全库。

V1.3.0　优先筛查原 61 篇 L4。deep 在既有账本内对明确 CC BY 4.0 的版本化 arXiv HTML 试点最多十二组，定时流程最多一组。保留七维评阅、章节块偏移与指纹，不发布受限正文。缺表、截断、难以验证的测量或评阅分歧均保守处理。图像和附录未做视觉核验。

V1.4.0　按稳定 ID 建立会刊、年份与研究专题页面。仅有正式收录记录时才生成目录，区分卷期、在线与收录时间，研海站内数不代表会议总录用量。可跳转至论文库继续筛选，并沿用原有收藏与阅读状态。

V1.5.0　论文库提供趋势、矩阵和局部关系图。趋势按首次公开、正式发表或本站收录对照，不足量时只显示计数。关系图按模型、数据集、任务、作者同名和方向等规则生成，连线不代表引用。迁移方案需独立验证。浏览器验收包含 430 像素宽度、专题、图谱和结果数量对照。

每日北京时间 06:17 按现有预算运行。手动工作流用 `collect=false`、`analysis=scope` 进行按批语义复核，开销计入原账本。每批最多 42 篇，每次最多 6 篇，输入限公开题名和已获准的中文摘要。复用分支中的 reviews.json 与 verification.json。高推荐二次核查使用 `analysis=challenge`，与七维全文评阅 `analysis=qreview` 分开。后者限已核验许可和全文指纹的试点，逐维定位证据，保留既有评价。仅补查会刊可用 `python -m paperfathom targets` 或手动 `collect=false` 和 `analysis=sources`。重建使用 `analysis=off_mode`，不会发起模型调用。tests/reference.tsv 是开发前按标题独立标注的 AI 辅助范围样本，dev 用于校准，hold 留作评估，不能代表全库准确率。

## 永久网址与检索

[论文库](https://lijy115.github.io/PaperFathom/papers/) · [新闻](https://lijy115.github.io/PaperFathom/news/) · [会刊](https://lijy115.github.io/PaperFathom/venues/) · [资源](https://lijy115.github.io/PaperFathom/code/) · [日报归档](https://lijy115.github.io/PaperFathom/daily/archive/) · [Sitemap](https://lijy115.github.io/PaperFathom/sitemap.xml)

Python 在发布时从已审核的题录生成可独立打开的 HTML。论文和新闻使用稳定 ID，资源使用经校验的公开链接摘要，日报使用北京时间出刊日。同日修订共用地址。旧式分享链接由浏览器校验后替换为目录地址。关闭脚本仍能阅读正文、查阅引用和浏览目录，筛选、历史链接转换、收藏及导出需要脚本。收藏保存在原站浏览器的 pf1 键中。迁移到其他域名前请先导出收藏。

每个可索引页面包含标题、描述、规范网址、结构化数据和品牌分享卡片。学术引文信息只复用原作记录。收藏、搜索、跳转与错误页排除在站点地图外。沿用原有两期 RSS 身份，链接指向新地址。未接管域名根目录，也未提交站长平台，实际抓取与收录由搜索服务决定。

构建时可设置 PAPERFATHOM_SITE 为目标公开 HTTPS 基址。默认使用本项目 Pages 网址。正文和公共资源按目录深度生成相对路径。日常发布确定性全量生成，临时目录通过清单、链接及内容扫描后再替换预览。站点地图达到 45,000 条或接近 45 MB 时自动分片。产物达到 750 MB 时提醒检查容量。[GitHub Pages 限制](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)和[站点地图规范](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap)是当前容量规划依据。

## 浏览与性能

九种视口已在本机 Chrome、Edge 检查。浏览器验证包括收藏确认与重新导入、紧凑列表、组合筛选、矩阵与趋势点击、目录、复制引用、导出和断网重试。首页展示分源动态和最近检查结果。原有 65 条参考译名与新增校对译名均按原文指纹对应，数据更新后以实际可用数为准。更正与撤回依赖 Crossref 明示关联，按 DOI 对应后标记原论文并从重点跟踪移除。未覆盖的通知仍需查阅出版方。

首页提供真实 HTML，并只请求 start.json 作为数据补充。论文、资源、报道和单期日报在本页携带相关条目。列表、搜索、收藏按需加载紧凑索引。公开完整分片仍保留按年月、每片至多 128 篇的组织方式。索引每千篇一片，以内容指纹标记版本。catalog.json 保留为可核对的完整公开数据。全站搜索仍在浏览器内对完整索引执行，规模增长后需要继续评估移动设备内存。

本地先构建并启动 serve。使用 node tests/browser.cjs 检查真实视口和主要交互，使用 node tests/scale.cjs 在临时浏览器内对 1 千至 10 万条合成测试记录计时。测试不输出合成题录，时间只涵盖内存筛选、搜索和 12 条列表构造，不包含网络下载或整页绘制。

## 证据与科研日报

同发布方、同明确模型版次的后续更正和撤回可提示读者查看原始通知。受影响的旧事件暂停热度计算，日报与 RSS 不再引用其旧导读。未能确定版本和来源的消息仍需核查。

2026-12-27 样本 30 条新闻按来源链形成 30 个事件，没有强行合并。用 8.9 试算规则逐窗口排序，保留分项和原始时间。72 小时旧式权重配置仅作历史兼容，不与当前分数混算。同日添加的历史新闻单列。资源卡首次观测与实际发布日期分开。

相关度依据统一规划 8.3 分五项。题名占 25，摘要目标 30，方法 20，任务应用 15，辅助依据 10。可见区间是已获支持分值到所有缺项取上限的范围，缺项保留未知。摘要目标只提取显式目标句中的术语，不能证明创新。学术评价单独要求可合法核验的全文、两份带依据的独立记录和边界确认。社区与迁移缺少证据时不计算数值。

新闻按原始链接或明确的实体、版次、动作对齐，使用规划 8.9 的四个时间窗口，未证实的实质进展不加分。转载和机构关系仍需核查。运行 python -m paperfathom digest 可从最近成功批次重新编发当日选材、静态阅读页和 RSS，同内容不新增修订。

## 中文阅读与模型边界

参考译名按原题指纹匹配，优先于模型译名。AI 内容标明模型、时间及题名或摘要依据。严格限定输出字段和编号，拒绝新增链接和不受材料支持的数字。题名级导读只解释主题。原始摘要不进入公开库，中文摘要译文仅采用逐篇核准的 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 材料，保留作者、来源、许可及译文说明。原作者和发布机构保有各自权利。

一篇获准摘要包含大量日期和统计量，自动翻译在数值校验时被拦截。[研海校订稿](https://lijy115.github.io/PaperFathom/papers/?analysis=edited)由 Codex 辅助，逐项核对原文数字。来源、许可、版本与作者绑定在 rules/edits.yaml，独立于自动模型计数。正文评阅按节号与原文位置定位，证据片段只保留偏移和校验指纹。

研海在可信主分支使用 [Responses API](https://developers.openai.com/api/docs/quickstart) 和 [严格结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs)。请求使用 store=false、默认服务层、无工具。请留意[平台保留说明](https://developers.openai.com/api/docs/guides/your-data)。优先采用同步小批以便逐批核算，未使用 Batch。网页、预览、PR、历史重建与普通推送不触发付费请求。

对数字核验未通过的摘要，维护者可执行一次带数值标记的 repair 复核。precision 仅限手动触发，用已定价的 gpt-6.1-terra 对仍待复核且有可用许可材料的论文独立重译，每篇至多一次，每批至多 12 篇。题名、摘要各自检查标记和数量，恢复原文数字后再走通用校验。拒绝的结果不进入网站。仅对明确开放许可的单篇试点评阅全文文字、表格及图注。study 可在同版正文上补齐缺失的独立评阅，每种模型上限两次，已完成或计费不明的请求跳过。学术评分仍受双评一致性和边界规则约束。

模型限额共用同一本账。仅在执行步骤注入仓库 Secret `OPENAI_API_KEY`。按[标准短上下文报价](https://developers.openai.com/api/docs/pricing)计量输入、缓存读写及输出，整数纳美元记账。缺少写入明细时按未命中部分全部写入保守计。费率配置到期即暂停，需经维护者复核。北京时间单日和滚动 32 天、历史与试验各自计限，80% 降低处理量，90% 暂停，保守预留不超过 95%。运行器先将本批总预留快进提交到数据分支，成功后才发请求。只保存项目汇总用量和额度统计，不含账户、明细、请求或响应。中断产生的未关账批次会锁住调用，核对真实用量后按保守上界结算。超时项保留预留且不自动重投。禁止直接清空账本。

[GitHub Models 官方说明](https://docs.github.com/en/github-models) 已确认原推理服务退役。

本地自备免费模型并启动兼容服务后，可使用 review --model 名称 --port 8080 --budget 5 对标题线索排序。只连回环地址，零预算默认停用。rules/prompts.md 控制每日限额、请求上限和提示版本。只接受候选键，拒绝无依据的自由生成内容。本地线索选择与云端阅读分开运行。

## 来源扩展与资源边界

每日 update 增加 [Europe PMC](https://www.ebi.ac.uk/training/online/courses/embl-ebi-programmatically/europe-pmc-programmatically/) 医学影像题录和 [MIT News 人工智能 RSS](https://news.mit.edu/rss) 标题、时间与原文链接。news 保留首批五个新闻源的单独重试。Europe PMC 使用 FIRST_PDATE，优先按 PMID、DOI 归并。未公开原始响应、文本或图像。Crossref 抽查九种期刊的 ISSN，会议轨道需要出版记录，未注明主会的保留未定。

[Hugging Face Hub](https://huggingface.co/docs/hub/en/api) 每轮轮换八篇，按 arXiv 标签关联公开模型与数据集卡。引用不能证明作者身份、训练完整、下载权限或复现成功。历史卡片未在限量搜索中出现时仍保留。GitHub 公开请求失败时保留上次核验时间。ESA 候选地址未通过，NVIDIA 和 OpenAI 的 RSS 只完成访问测试。

## 补查与分类复核

日常按来源分别请求，优先十个主题的新数据。从上次成功日期向前重叠一天，按主题错峰回查七天。长时间停机从末次记录补起。每源每轮最多 18 个历史窗口，优先每题一轮。重叠区间保留覆盖日和已推进的单日页码。coverage 中的 queue 记录日期、偏移、起因和实际尝试。旧时间缺失留空。created、retired 是窗口键进出，含拆分、合并和游标改变，resumed 表示补查请求完成。索引动态变化可能使偏移分页漂移，仍需周期复扫。

附录 B 的 55 组提示词保留。历史基线的 353 篇按原查询规则回放，公开分类先后两版中世界模型 44 → 43，遥感 48 → 49，计算机视觉 294 → 297。18 篇标记可能应用现有模型。每主题按稳定 ID 排序首条抽查题名及可用摘要，例 WorldRUA、WithinGRPO、Compressor-VLA。该检查属于规则与模型辅助复核，未获得独立人工金标准，不能推断总体精确率或召回率。

## 采集诊断

北京时间 06:17 为计划时刻。2026-12-27 的定时事件在 09:34:51 创建并启动，build 在 7 秒后开始，执行 167 秒，采集截止 09:37:27，deploy 执行 11 秒，09:38:08 完成。创建前差值 3 小时 17 分 51 秒，未发现本项目排队相应时长的证据。保留错峰调度。来源页分别列出尝试、成功、失败、延迟和分页缺口。多源命中的新增按来源统计，不能直接相加。历史缺失的失败原因和上次成功时间保留未知。

## 当前范围

当前版本 V1.5.0。已核验[完整规划](paper_fathom_plan.md)，合入 22 项工程核对、扩展词表与会刊池。参见[检索质量复核](CHANGELOG.md#历史批次复核)和[调研](REFERENCE_REVIEW.md)。

七个入口覆盖总览、新闻、论文、会刊、开源线索、日报和私人阅读。可组合筛选方向、领域及证据，搜索题名、作者、DOI，使用减号排除关键词，分享检索，下载 BibTeX、RIS 和 Markdown。主题、语言及收藏仅保存在浏览器。

## 从项目根目录运行

使用 Python 3.10 或更高版本及自带的 SQLite 和 venv。源目录直接运行，pyproject.toml 的运行依赖为空。无需模型、凭据、第三方包或 Node。以下命令在 PowerShell 下使用，其他平台换成相同环境的 bin 解释器。

```powershell
python -m venv --without-pip .venv
.\.venv\Scripts\python.exe -m paperfathom verify
.\.venv\Scripts\python.exe -m paperfathom update
.\.venv\Scripts\python.exe -m paperfathom publish
.\.venv\Scripts\python.exe -m paperfathom serve
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m paperfathom snapshot
```

已激活项目环境时，日常手动运行 `python -m paperfathom` 等价于 `python -m paperfathom collect`。运行 serve 后访问浏览器的本机回环地址 8765 端口，Ctrl+C 退出后再测试或备份。首次操作可先跑 verify，不消耗网络。collect 将下方公开检索词发给相应学术接口，读取订阅源，不发送其他项目材料。

- 默认截至 UTC 当日。可用 `collect --days 7 --pages 1` 缩小三路检索窗口和分页预算，或指定 `--end YYYY-MM-DD`，首尾日均包含。HF 与新闻使用规则中的独立天数。历史日期无法让 RSS 回放已经移出 feed 的内容。
- 在 [sources.yaml](rules/sources.yaml) 配置窗口、分页和超时。按运行模式启用 sources、daily_feeds 和 extensions 中的公开 HTTPS 来源。candidates 仅为待研究清单。手动 collect 默认每个主题每个学术搜索源最多两页，每页八条。update 采用重叠增量与错峰七日回查，每页 arXiv 和 Europe PMC 各 100 条、Crossref 120 条、PubMed 24 条。成功完整覆盖的旧窗口从待补队列移除。HF 在 update 每次每日期请求一页，每页五十条，待补游标另算。每个源独立串行，按最短间隔和失败退避执行。请勿同时运行多个采集任务。
- 在 [keywords.yaml](rules/keywords.yaml) 修改检索短语和本地中英文筛选词。[分类](rules/taxonomy.yaml)、[追踪](rules/watchlist.yaml)与[评价](rules/scoring.yaml)分开维护。规则采用 YAML 1.2 中的 JSON 写法，不支持注释或锚点。修改后跑 verify 和离线测试。校验检查字段与引用，不能判断来源权属或研究结论。
- 每次采集打印新的 `data/runs/<UTC批次>/`。打开 report.md 阅读中文报告。papers.json、news.json 为独立条目，status.json 包含每个主题的候选、保留、唯一数和代表项。observations 中的 audit 是该批次 audits 数组的零基下标。查看 calls 可还原请求与失败重试。limited 表示受分页预算限制。共享 HF 池只计一次全局返回，各方向为多标签。
- 正常完成退出码为 0，来源失败或部分成功保存可用结果并返回 2。配置、输入或存储错误为 1，参数语法错误由 argparse 返回 2。未知日期不以采集日代替。空源不能推断该日没有研究。若网络不通，保留原批次，修复后按同一截止日重新采集。
- `data/paperfathom.sqlite3` 记录标识、首次收录和最近一次观察。历次明细从各自的结果目录读取。snapshot 使用 SQLite 一致性备份，在 `data/snapshots/<UTC批次>/` 写独立快照和 SHA-256 清单，并在新目录演练恢复。verify 复查清单、数据库、记录引用、计数、规则、路径及敏感特征，`verify --staged` 另查 Git 暂存内容。恢复时先在全新检出目录复制已验证快照为 `data/paperfathom.sqlite3`，再执行 verify，历史报告需另行复制。不要覆盖运行中的库。同盘快照不能抵御整盘丢失。

历史批次复核包含在离线测试中。若本地缺少 V0.1.0 验收批次，六项回放将明确跳过。单独运行 `python -m unittest discover -s tests -p test_quality.py -v` 可检查批次校验和、来源证据、主题归属、证据分级、分页和新闻结构。历史条目不随源码分发。

## 公开检索依据与边界

| 来源 | 查询口径及限制 |
|---|---|
| [arXiv API](https://info.arxiv.org/help/api/user-manual.html) | 题名或摘要匹配短语及提交区间，串行间隔超过三秒，遵循[访问条款](https://info.arxiv.org/help/api/tou.html)，只保留题录和原站 PDF 链接 |
| [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/) | 标题相关性搜索和出版日期过滤，本地剔除非目标类型，公开池限速及 429 退避 |
| [PubMed](https://www.ncbi.nlm.nih.gov/books/NBK25497/) | [题名与摘要](https://pubmed.ncbi.nlm.nih.gov/help/)短语、出版日期，ESearch 后 EFetch，无密钥每秒不超过两次。摘要可能受版权限制 |
| [HF Daily Papers](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api#huggingface_hub.HfApi.list_daily_papers) | 按上榜日获取后本地匹配，[限流说明](https://huggingface.co/docs/hub/en/rate-limits)。上榜日不作首次发表日 |
| [Google DeepMind](https://deepmind.google/blog/rss.xml)、[Google Research](https://research.google/blog/rss/) 与 [NASA Earth](https://www.nasa.gov/earth/feed/) | 每日 update 的增补来源。仅使用公开 RSS，标题二次筛选，保留署名和原链，不复制文章或图片 |
| [GitHub 公开仓库信息](https://docs.github.com/en/rest/repos/repos#get-a-repository) | 每轮匿名复核至多十条链接，记录许可标识、归档和最近推送，限流后停止 |
| [Microsoft Research](https://www.microsoft.com/en-us/research/blog/) 与 [Hugging Face Blog](https://huggingface.co/blog) | 仅请求官网提供的 RSS，保留标题、原链、原时间和可得简介，不爬文章全文 |

手动运行 refresh.yml 时，关闭 collect 可只运行所选分析阶段。off_mode 只重建，materials 补核材料，titles 处理题名，details 处理获准摘要，news 处理新闻题名，history 处理一小批历史论文，backfill 最多八批并逐批提交。pilot 和 expand 分别用于最初两次质量检查，达到有效样本门槛后不再提交。daily 同时为新增和历史保留位置。定时目标为北京时间 06:17，实际可能排队。收录时间、研究首次公开及摘要补查日期各自独立。

原始 612 个研究 ID 按固定分支快照 `afa999d0cb9aea0ed775587b78481a3dd0e07786` 锁定，历史身份与日常新增分开统计。DataCite 匹配 arXiv 题名和版次，Crossref 与 Europe PMC 按 DOI 交叉补查。没有翻译许可的摘要只记录指纹和状态。模型标签只用于辅助核对，推荐依据以实际题名、方法和实验覆盖为准。摘要导读没有全文评价资格。优先阅读保留在方法、阅读理由和实验发现齐备且有主题支持的条目。关注方向只在本浏览器保存，按优先阅读排序时用于同档次排序。日报只引用当期已通过校验的导读，不重新提交论文。

工作库保留上次可用材料、增量检查点、最新观察、研究事件与日报修订。历次批次目录包含各自的完整来源审计。若输出文件最终改名时发生磁盘异常，数据库可能已记下首次收录，恢复后应先核对批次，再按原查询重跑。输出中的原文摘要、RSS 简介和资源链接不代表获准再分发或已核官方实现。发布前须复查许可、隐私与可见范围。题名关键词命中可能误判，来源返回是有界样本。严格标识合并可能留下跨版本近重复，冲突留在报告待核。E0/E1 保持 U，所有标签均为候选。公开站点只展示筛选后的元数据、获准译文和导读，不发布原始摘要、个人收藏、原始响应、私有数据库或原文。按题录与摘要词项提取阅读线索，不对作者结论背书。

## 开放正文试评与质量控制

`study` 是受控的单篇试验。只允许 [PMC13568120](https://europepmc.org/articles/PMC13568120) 的开放 JATS 文字，逐项核验 DOI、PMID、标题、章节和文内 CC BY 4.0。提交摘要、五章文字、表格文字、图注和数据可用性描述，不提交作者联系方式、文件、原图或补充材料。每个模型各自评阅，互相不看结论。每维依据必须能在对应原文段落内精确定位，公开记录只保留归纳、段号、字符偏移和指纹。两份评阅不足、总分差达 10 分、任一维差达 2 分、重大或边界评级未经确认时不发布正式分数。模型意见不等同同行评审。

`repair` 只处理被校验拦截的条目，按原始数字片段约束一次复核。仍然不通过时保留待复核状态。过期、超时和不确定计费不能通过重跑清零。单日 1.50 美元，滚动 32 天 50 美元，历史合计 10 美元，初次试验合计 0.50 美元，专项同时计入总额。读者访问不会消耗额度。仅项目聚合 Token 计量可以复算，实际账单以供应商为准。报价到期日为 2027-03-27。

## 论文证据与可选本地模型

`python -m paperfathom review` 检查题名线索，不发请求。站点显示原题、可用译名、命中文本、分组与待核问题。自备免费的本机兼容服务时，可显式指定 `review --model 模型名 --port 8080 --budget 2`。仅向回环接口的 Chat Completions 路由提交公开题名及候选词，最多 20 次。缓存只接受已有词项，拒绝自由生成的数字和结论。模型离线时规则导读继续工作。本地命令无需云端密钥。

## 日报与个人阅读

[日报合订本](https://lijy115.github.io/PaperFathom/daily/archive/)按北京时间日期检索。同一期有实质选材变化才增加修订号，RSS GUID 保持稳定。未生成期次的日期不补造空报。页面可跳转栏目、恢复阅读和下载 Markdown，旧修订保存在 public-data 的 issues.json 中。

收藏、关注专题、稍后阅读、已读和浏览进度只保存在本机。导出或换设备时使用收藏页上的 JSON 导入导出，分享前请核对是否含个人阅读记录。无邮件服务，不收集邮箱。

## 研究矩阵与趋势

[研究矩阵](https://lijy115.github.io/PaperFathom/papers/?mode=matrix)按研究 ID 统计，方向和领域均可多选，交叉格的数值不能直接相加。收录趋势可切换 7、30、90 天。方向、应用、专题、模型与数据集提及、机构署名均可点击查看明细。缺失日期和历史补录不作增长证据。

## 评价边界

学术评价需要 E2 或以上材料和至少两份独立评阅，按问题、创新、实证、泛化、透明度的权重 4、5、6、3、2 计算。题录与摘要级论文均为 U。仅在同一版本的两份独立全文评阅均有逐项依据、分歧及分数边界符合规则时展示模型评分。相关度、资源可得性、社区热度、迁移潜力单列。

新闻采用规划 8.9，按原始出处去重。新近性、独立链数、实质进展、原始材料分别占 40、30、20、10。无证据的进展不加分。历史首批 22 条新闻在 72 小时窗口均超期，在 30 天窗口可比较 22 条，未据此推断全网热度。旧 72 小时增补参数保留作对照，不混用分值。争议记录暂停排序，同名报道没有来源链证据时保持独立。

## 云端运行

首轮[手动云端检索](https://github.com/lijy115/PaperFathom/actions/runs/51963805084)从 415 条公开记录恢复，保存 435 条，首期日报从修订 1 变更为修订 2。此数字只表示单轮验收。

[更新与部署](https://github.com/lijy115/PaperFathom/actions/workflows/refresh.yml) 使用 GitHub 托管的 Linux 运行器。默认分支工作流每天 UTC 22:17（北京时间次日 06:17）计划启动一次，实际启动可能延迟。手动触发时可关闭 collect，从现有数据重新发布。若仅 RSS 异常，选择 news_only 会保留论文来源的实际检查时间，只重试新闻源。本地对应命令为 `python -m paperfathom news`，应在已有论文库上运行。推送网站、规则或程序版本触发构建，不重复采集。PR 只读检查。

1. 校验 [public-data](https://github.com/lijy115/PaperFathom/tree/public-data) 的 SHA-256 清单，恢复公开字段、日报历史和检查点。云端不接触本机工作库。
2. 定时与手动采集回查七日、按预算补查缺口。来源独立退避。所有来源不可用时停止发布，部分失败显示缺口。规则生成的筛选提示与日报无需模型。
3. 校验站点、旧 ID 和期次连续性后仅提交公开分片。只有 main 能触发部署，凭据由 Actions 运行时提供。失败时从最后有效数据或前一成功代码版本重建，禁止强推。
4. Pages 使用独立环境部署 site 目录，随后读取正式 URL 验证目录 SHA-256、主页与 RSS。状态见 [Actions](https://github.com/lijy115/PaperFathom/actions)。如果调度因长期无活动而关闭，可在该页重新启用。

若数据分支最新记录损坏，可在手动运行中把 restore_revision 设为 public-data 上已有的完整 40 位提交号。恢复模式核查祖先关系，跳过采集与数据写入，使用当前代码重建对应的历史公开内容。此操作不会重写数据分支，下轮自动更新仍从分支最新提交开始。源码变更引发的故障需通过修复提交解决。

从公开仓库克隆后可在没有本地工作数据库的目录运行以下命令。已有数据库请先单独备份。

```sh
git clone --depth 1 --branch public-data https://github.com/lijy115/PaperFathom.git data/public
python -m paperfathom restore
python -m paperfathom publish
python -m paperfathom serve
```

## 综合验收

历史基线 612 篇均有中文题名。保留了 65 条原始参考译名，新增研究单独统计。基线有 205 份自动摘要解读、1 份单列校订稿、404 条仅依据题名的导读及 2 条出版方通知。已复核的[全文试点](https://lijy115.github.io/PaperFathom/papers/paper-989d1bdaa0c7463e6cd8cb66/)包含正文、11 张表、10 幅图的图注。曾漏读独立图表区的评阅已撤回。未核对原始图片、补充材料和实验复现。[更正后的复评](https://github.com/lijy115/PaperFathom/actions/runs/52055973738)中，两份模型评阅的十个引文位置均已对照原文核验。

[云端完整流程](https://github.com/lijy115/PaperFathom/actions/runs/52053517221)于 2026-12-27 人工触发，完成恢复、五个论文源与六个新闻源检查、AI 增量处理、日报修订、归档和部署。新增 5 篇，复用 586 条分析结果。仍有 52 个 Crossref 和 2 个 arXiv 补查窗口。这是一次实际运行的记录，后续结果以[来源状态](https://lijy115.github.io/PaperFathom/thanks/)为准。

40 项场景的覆盖范围和限制见[统一规划](paper_fathom_plan.md)。连续多日调度、长周期队列变化、跨版本出版关系及撤回链仍待验证。当次交付覆盖七个主页面、四个辅助入口和新运行器恢复，邮件服务保持关闭。

[V0.9.0 完整检索](https://github.com/lijy115/PaperFathom/actions/runs/51966533777)在 451 条基础上新增 81 条。部分新闻源返回 gzip 时解析失败，已加入受限解压及独立新闻补查。保留历史新闻，来源状态显示每一路的实际检查时间。

[修复后完整运行](https://github.com/lijy115/PaperFathom/actions/runs/51965756755)读取 435 条旧记录与两份日报修订，生成 451 条记录和第三份修订。9 个信息源响应，1 条命中敏感特征的记录被隔离，GitHub 另查 8 个仓库。该轮有 61 个窗口待补查。独立临时克隆逐次核对分片哈希和历史 ID，确认旧记录均保留。未依据这组抽样估算总体召回率。

Chrome 实测七种视口，覆盖宽度 360 至 1920 像素。检查包括页面刷新、移动导航、组合检索、矩阵和列表计数、主题、语言、已读与收藏、导出和加载失败。运行器使用 [Python 3.10 兼容性检查](https://github.com/lijy115/PaperFathom/actions/runs/51966080921)。尚待连续多日观察自然计划触发和新期次，不宣称已完成全部验收场景。

## 备份与恢复演练

先执行 `python -m paperfathom snapshot`，取输出中的批次名，然后运行 `python -m paperfathom recover 批次名`。程序核对 SHA-256 与 SQLite 完整性，在 `data/recovery/` 下创建独立副本，拒绝覆盖已有结果。工作库与私有批次应另行离线备份。恢复公开分片时先在同卷临时库完成结构及内容核验，最后创建目标文件，已存在的库不被替换。

## 文件与数据

- `paperfathom/` 包含采集、目录、判定、修订与静态发布，`rules/` 保存五份 JSON 兼容的 YAML 规则、题名对照和本地模型配置。
- `web/` 为原生浏览器界面，`site/` 只存构建产物。测试位于 `tests/`，可选浏览器测试需要本机 Chrome 和 Playwright，执行 `node tests/browser.cjs`。
- `data/` 是本地工作目录。运行 `publish --archive` 将经过白名单筛选的公开分片及校验清单写到 `data/public/`。仅在全新目录使用 `restore` 重建公开工作库，完整恢复使用独立快照。

## 致谢

[AIHOT](https://github.com/KKKKhazix/AIHOT) 启发自动筛选，[AI4Health-Hub](https://github.com/ChunXiaostudy/AI4Health-Hub) 启发轻量发布，[AISafetyHot](https://github.com/wuyoscar/AISafetyHot) 启发论文与新闻的关联阅读。研海独立实现。来源内容权属归原权利人。
