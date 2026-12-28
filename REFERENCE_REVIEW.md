# 三个参考项目的公开证据与 PaperFathom 取舍

## 2026-12-28 交互复测

在隔离浏览器实测 [总览](https://aisafetyhot.com/zh)、[榜单](https://aisafetyhot.com/zh/hot)、[新闻](https://aisafetyhot.com/zh/featured)、[事件](https://aisafetyhot.com/zh/story/baf6c0fa-d3a6-44b1-8e44-6264a4059d59)、[论文](https://aisafetyhot.com/zh/papers) 与 [反馈](https://aisafetyhot.com/zh/board)。1440 宽的典型栏目侧栏 180、主体 1140、正文 14/21，事件段落 15/27.75。390 宽隐藏侧栏并保留 16 内边距。观察排名层次、头像组、动画暂停、新闻解读、事件分栏、论文对话框与更新日志。本站采用独立配色、共现图、证据面板及稳定链接，不引入其接口、代码或内容。

调研日 2026-12-26。检查了公开源码、运行说明、测试文本和线上页面。没有运行外部程序、注册或提交表单。以下链接指向活动分支，复核时可用标注的树版本。可见页面只支持产品观察，不能证明服务端算法或运行可靠性。

## AIHOT · 行业热点框架

[线上站](https://aihot.news/)能看到精选、全量、主题、收藏、热点变化、未读及模型等扩展栏目。[开源仓库](https://github.com/KKKKhazix/AIHOT/tree/189641649de12c39bf2813eb0a1f633f25a77d62)给出可替换行业的框架与示范源。线上信源、运营数据和特定工具不能当作默认安装内容。

- [工程架构](https://github.com/KKKKhazix/AIHOT/blob/main/docs/architecture.md)和[包入口](https://github.com/KKKKhazix/AIHOT/blob/main/package.json)将 API、任务进程、服务端网页分开，业务共用后端和契约。RSS、列表、JSON 与外部推送进入统一采集，判重后补材料。公开视图统一控制撤回和可发布范围。读者请求不应触发模型计费。
- [评分策略](https://github.com/KKKKhazix/AIHOT/blob/main/industry/selection.ts)区分来源门槛，[评分提示](https://github.com/KKKKhazix/AIHOT/blob/main/industry/prompts/selection-score.md)区分事件类型与材料不足。[校准脚本](https://github.com/KKKKhazix/AIHOT/blob/main/scripts/eval-selection.ts)用标注样本检验预筛、双评及阈值。独立票和退选缓冲减少波动，不能据此推定论文实验可靠。
- [事件处理](https://github.com/KKKKhazix/AIHOT/blob/main/packages/backend/src/events/group.ts)先判事实矛盾和事件身份，对边界候选引入模型裁决，故障时部分候选等待复核。[热榜](https://github.com/KKKKhazix/AIHOT/blob/main/packages/backend/src/events/hot.ts)按参与来源、48 小时窗口及 24 小时半衰期生成可比较快照。[测试](https://github.com/KKKKhazix/AIHOT/blob/main/tests/hot.test.ts)覆盖同机构多渠道、撤回和小时快照重算。论文是其内容之一，无充分依据把事件归并直接用于论文版次。
- [调度](https://github.com/KKKKhazix/AIHOT/blob/main/packages/backend/src/jobs/scheduler.ts)管理出刊等作业，[请求回执](https://github.com/KKKKhazix/AIHOT/blob/main/packages/backend/src/providers/receipts.ts)区分预算、执行中和结果未知。日报聚合、周月报复用已选内容。[工作流](https://github.com/KKKKhazix/AIHOT/blob/main/.github/workflows/check.yml)分开检查前后端、空库冒烟和容器。研海保留费用上限、修订后复核、事件与进展分层。初期不引入其多进程、数据库服务、容器和模型依赖。

## AI4Health-Hub · 医疗 AI 每日动态

[站点](https://chunxiaostudy.github.io/AI4Health-Hub/)按方向和材料形式筛选，趋势与必读在列表上方，卡片可展开查看理由。[代码基线](https://github.com/ChunXiaostudy/AI4Health-Hub/tree/2589c8413a0093e0f0dcb758d4e452d7184ba0b9)有可检查的抓取、生成、测试和部署实现。

- [配置](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/config.py)定义来源与形式。[主要流程](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/hub.py)结合学术 API、RSS 和社区源，先用关键词、摘要可用性及互动做廉价预筛，在来源之间轮询选取。标题字符序列与二元片段辅助找相似项，同一事件保留多个出处。后续补摘要再解读。静态卡片、详情、逐日归档、RSS 和状态页来自同一批数据。
- [会议处理](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/conf.py)通过 Semantic Scholar、PMLR 和对应元数据补会议条目。[评分约束](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/prompts/score_rubric.md)考虑证据不足和外部验证，展示排序叠加时效、来源与热度。[评测](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/evalset.py)支持分层抽样与秩相关，[测试](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/tests/test_hub.py)覆盖日期缺失、接口退避、摘要补全与页面输出。
- [更新工作流](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/.github/workflows/update.yml)先测试，运行后检查连续空源、提交数据和部署 Pages。[周报工作流](https://github.com/ChunXiaostudy/AI4Health-Hub/blob/main/.github/workflows/weekly.yml)复用构建流程。研海采纳轻量离线构建和失败可见性，独立保存数据库，不向源码历史提交大批数据。标题相似只作候选，热门程度不计入学术分。

## AISafetyHot · 关联阅读和归档

[公开库](https://github.com/wuyoscar/AISafetyHot)提供论文目录与日报归档。[接口说明](https://github.com/wuyoscar/AISafetyHot/blob/main/docs/agent.md)已告知公共数据接口停止，不能将早期描述视为当前可用性。[文本许可](https://github.com/wuyoscar/AISafetyHot/blob/main/LICENSE)注明 CC BY-NC 4.0。本项目不摄取这些归档。未从公开材料核实线上后端的采集实现、聚合算法、评分提示、部署作业或测试。

- [总览](https://aisafetyhot.com/zh)把动态与搜索关联，支持语言和主题选择。[热点](https://aisafetyhot.com/zh/hot)区分来源数、报道和讨论，突出近期变化。研海用独立来源、实质进展和历史快照解释趋势，重点保留首发证据。
- [论文](https://aisafetyhot.com/zh/papers)提供发现、最新、会议及作者入口，时间与会刊可叠加。[日报](https://aisafetyhot.com/zh/daily)按日期定位往期并切换周、月。研海将论文身份和事件身份分开，公开 ID 可核验时才建立强关联。以北京时间的自然日管理期次。
- [订阅](https://aisafetyhot.com/zh/newsletter)呈现同意和确认步骤，[关于](https://aisafetyhot.com/zh/about)解释来源，[反馈](https://aisafetyhot.com/zh/board)区分纠错与来源推荐。研海不仿制观测台、动画或排版。真实服务未接入时明示用途和不可用状态。

## 独立落地与验收

首轮保持一个 Python 包，规则和来源相互校验，保留检索条件、来源标识、版本日期与零结果。具体顺序是题录与原始报道、保守归并、按证据分类、分主题核对数量、形成可复查批次。后续 SQLite 维护权威记录，前端只接收经过权属与敏感信息检查的静态分片。每次更正沿依赖关系重算事件和日报引用。验证优先覆盖同名异文、不同版本、来源失效和重复运行。只参考工程思想，未导入三方代码、文案、样式、提示或数据集。
