# <img src="web/mark.svg" width="38" alt=""> PaperFathom

**Explore the depths of research.** · [Live website](https://lijy115.github.io/PaperFathom/) · [RSS](https://lijy115.github.io/PaperFathom/rss.xml) · [Releases](https://github.com/lijy115/PaperFathom/releases)

## Overview

The Papers menu opens [Latest](https://lijy115.github.io/PaperFathom/papers/latest/) on desktop and mobile. Pick a Beijing date to see that day's admissions, backfills, promotions, revisions and newly observed resources. [Discover](https://lijy115.github.io/PaperFathom/papers/) keeps the full index at its original address, counting each eligible study once across Preprints, Conferences and Journals. Explore connects studies through the research matrix, trends and topic maps. Open the reader for version history, evidence-based analysis, citations and on-demand PDF access.

Journal filters use subject-specific [JIF quartiles for 2025 from the 2026 JCR release](https://uefiscdi.gov.ro/scientometrie-reviste). We preserve mixed classifications. Quartiles do not contribute to paper scores. The active journal directory requires a verified Q1 or Q2 category. MDPI records remain accessible through historical links and personal libraries but are excluded from discovery and new recommendations. A DOI prefix alone triggers review. The [previous venue directory](https://lijy115.github.io/PaperFathom/venues/) remains available.

PaperFathom brings together technology reporting, academic discovery and open projects in a single daily edition. Explore the source trail behind each event, open a paper without leaving the digest and return to the same reading position.

[Latest papers](https://lijy115.github.io/PaperFathom/papers/latest/) · [Discover](https://lijy115.github.io/PaperFathom/papers/) · [News feed](https://lijy115.github.io/PaperFathom/trending/) · [Event archive](https://lijy115.github.io/PaperFathom/events/) · [Feedback](https://lijy115.github.io/PaperFathom/feedback/)

PaperFathom tracks research, technology news and open projects for computer vision, multimodal AI, world models, medical imaging and remote sensing. The bilingual site publishes static HTML with permanent links. The interface works in English and Chinese. Source titles remain in their original language and available reading notes are in Chinese.

PaperFathom distinguishes reading priorities, evidence depth and academic judgments. The library now has separate filters for readable text, full-text reviews and independent appraisals. Score weights remain unchanged. The release adds a held-out title sample and a verified copy check for eligible NLM open data.

## News aggregation

[Top Stories](https://lijy115.github.io/PaperFathom/news/) ranks up to ten eligible events in the trailing 24 hours. An event can return when a source documents new progress. Syndication and late imports do not reset the clock. At most three purely financial or financial-business stories occupy the chart. The history tab retains its own time ranges.

[Live Feed](https://lijy115.github.io/PaperFathom/trending/) has four reading modes and seven overlapping sections. Search the full readable archive by source, organization, model, sector or symbol. Use Enter to apply terms together. Clear the query without losing the selected mode and section. The desktop timeline puts each summary, source trail and reading controls in one card. On smaller screens, expand the panel below the filters.

- **Activity** groups events into 24 rolling hourly intervals ending at the snapshot time. A dashed mark indicates a collection gap. Select a bar to focus on an hour and select it again to clear it.
- **Trending Topics** counts distinct events within the selected feed and time window. Known aliases share a count. Select a topic to narrow the timeline, or clear it to restore the previous search.
- **Top Stories** opens previews for the first five entries of the same 24-hour ranking used on the news page.
- **Continue Reading** restores the last story you opened or paused on while scrolling. It follows event aliases and adjusts the page when new stories move older items.
- **Daily Digest** links to the latest published issue and shows its actual date and number.

The build renders the public panels from existing news and issue records. Reading these panels makes no inference requests. Back and Forward restore the view.

[Markets](https://lijy115.github.io/PaperFathom/trending/?desk=%E8%B4%A2%E7%BB%8F%E5%B8%82%E5%9C%BA) includes financial news from technology publishers and selected official releases from the [Federal Reserve Board](https://www.federalreserve.gov/feeds/feeds.htm), [SEC](https://www.sec.gov/about/rss-feeds), and the [Hong Kong SAR Government Information Services Department via DATA.GOV.HK](https://data.gov.hk/en-data/dataset/hk-isd-gnmis-gnmis). Access is subject to each publisher's terms, including [Hong Kong open data terms](https://data.gov.hk/en/terms-and-conditions). A configured endpoint may have no usable stories. This is an attributed news service, without a live price feed, trading signals or investment advice.

Additional market sources cover the [National Bureau of Statistics of China](https://www.stats.gov.cn/sj/zxfb/), Hong Kong's [Financial Secretary and Secretary for Financial Services and the Treasury](https://data.gov.hk/en-data/dataset/hk-dpo-datagovhk1-pressrelease-search), the [European Central Bank](https://www.ecb.europa.eu/home/html/rss.en.html), the [Bank of Canada](https://www.bankofcanada.ca/press/press-releases/) and [HM Treasury](https://www.gov.uk/government/organisations/hm-treasury). The statistics and Hong Kong adapters verify release times against official announcements. UK news uses the GOV.UK Content API's original publication timestamp and includes public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). This selection does not cover every issuer or exchange.

Each article retains its own ID. The event index compares canonical references, organizations, named entities, versions, actions and timing. A constrained semantic review checks ambiguous pairs. Reposts share an evidence chain. A later report only advances the timeline when it documents a change. The ranking separates coverage, velocity, source type, progress, community attention, research relevance and platform diversity. It decays with time. Missing samples remain gaps.

## AI analysis

Title-only material (E0) stays in the archive. A verified feed excerpt or publisher description can support a bilingual flash (E1). Substantial first-party evidence or corroboration supports context (E2). Deeper analysis (E3) requires extensive material and multiple independent sources. Every result identifies the source records. The editor checks structured outputs, rejects unsupported numbers and stores only derived text and evidence receipts. Content fingerprints, pre-reserved costs, checked batches and a date-limited price table protect repeat runs.

For a bounded repair of missing bilingual briefs, dispatch Refresh and publish on main with `collect=false`, `analysis=news` and `briefs_only=true`. Leave the other options off. The repair uses the existing evidence checks, cache, pricing window, failure cutoff and budget ledger. It skips pair matching and long-form synthesis.

## Evaluation and limitations

The event benchmark in [tests/event_pairs.tsv](tests/event_pairs.tsv) contains 159 labelled pairs of actual reports, including syndication, different versions and cross-language coverage. The labels are never input to the collector. Some source relationships were reviewed after the first evaluation, so the regression score includes editorial corrections. Themes with little overlap across languages may remain separate. A feed with no article text can still contribute an original link to the archive.

## Evidence and updates

Separates reading depth from ranking, expands licensed full-text checks to versioned Europe PMC articles with detached tables, and prioritizes eligible studies for independent reviews. Prior verified readings remain available. No score is inferred from text availability.

Adds a capacity-aware vision category sweep, guarded topic and model recall, and new identifier checks. Title collisions stay separate for review. A recall match never confers recommendation.

Official proceedings now include additional PMLR and ACL Anthology volumes and track-specific NeurIPS entries. Directory activity is separate from the number of indexed papers.

Daily Digest separates recent publications, admissions, historical additions and versions. Briefings select abstract-based evidence only. Shortcuts and date filters keep older links working.

Source diagnostics distinguish feed publication, selected stories and collection activity. The arXiv client serializes requests, reuses identical queries and defers throttled windows.

Historical editions retain their original presentation and RSS identities. New issues cite their sources and mark partial coverage. Community signals describe observed interest only.

Daily counts link to the exact record IDs captured at publication. First discovery and first verified admission are separate. Incomplete coverage is labelled explicitly. Resource discovery follows the first public observation of a link, even on an older paper. Before deployment, `node tests/render.cjs` checks the generated homepage, dated issues, metric links and Beijing date changes against the built data.

Task receipts isolate paper, news, community, reading, evidence, assessment, issue and verified deployment times. The browser checks freshness against the Beijing clock even if builds stop.

Budget tests use a fixed Beijing clock. When the approved price window expires, paid work pauses while collection and static builds continue.

## Live website and features

| Section | What you can do |
| --- | --- |
| [Overview](https://lijy115.github.io/PaperFathom/) | Inspect the research map and today's highlights. |
| [Daily Digest](https://lijy115.github.io/PaperFathom/daily/) | Read today's cross-source briefing, follow citations and browse the [archive](https://lijy115.github.io/PaperFathom/daily/archive/). |
| [Top Stories](https://lijy115.github.io/PaperFathom/news/) | Compare ranked events and their reporting timelines. |
| [Live Feed](https://lijy115.github.io/PaperFathom/trending/) | Search all readable updates, choose a section or drill into an hour. |
| [Papers](https://lijy115.github.io/PaperFathom/papers/latest/) | Start with Latest or open [Discover](https://lijy115.github.io/PaperFathom/papers/), [Preprints](https://lijy115.github.io/PaperFathom/papers/preprints/), [Conferences](https://lijy115.github.io/PaperFathom/papers/conferences/), [Journals](https://lijy115.github.io/PaperFathom/papers/journals/) or [Explore](https://lijy115.github.io/PaperFathom/papers/explore/). |
| [Open Source](https://lijy115.github.io/PaperFathom/code/) | Find research code, model cards, datasets and tools. Check the license at the source. |
| [My Library](https://lijy115.github.io/PaperFathom/saved/) | Keep bookmarks, reading history and queues in this browser. Export or import a local copy. |

Click the logo to return to the [overview](https://lijy115.github.io/PaperFathom/). Paper results support combined filters, shareable queries, BibTeX and RIS. Historical hash links still resolve. Daily issues have stable dates and identifiers across revisions. Email delivery is unavailable.

## Screenshots

Captured with real browsers. Overview, research, news and reader screenshots use the same public archive for comparison. Collection times and the live ranking change with each update.

| Overview | Live Feed |
| --- | --- |
| ![Desktop dashboard](web/previews/home.png) | ![Live Feed with a reading timeline, hourly activity, topics and ranked stories](web/previews/trending.png) |
| ![Top Stories](web/previews/news.png) | ![Mobile overview](web/previews/mobile-home.png) |
| ![Latest papers by date](web/previews/papers.png) | ![Daily Digest](web/previews/daily.png) |
| ![Preprint filters](web/previews/preprints.png) | ![Community board and availability](web/previews/board.png) |
| ![Conference papers](web/previews/conferences.png) | ![Journal papers](web/previews/journals.png) |
| ![Paper reader](web/previews/reader.png) | ![Community issues form](web/previews/issues.png) |

## Research coverage

The [matrix](https://lijy115.github.io/PaperFathom/papers/?mode=matrix) spans ten technical directions and three application areas. [Trends](https://lijy115.github.io/PaperFathom/papers/?mode=trends) separate first disclosure, publication and indexing. [Connections](https://lijy115.github.io/PaperFathom/papers/?mode=graph) show shared metadata. A shared author name or topic alone does not establish a citation or a research lineage.

## Data sources

- Scholarly metadata comes from arXiv, Crossref, PubMed, Europe PMC, bioRxiv, medRxiv and Hugging Face Daily Papers. Selected proceedings include PMLR, ECVA, ACL Anthology and IJCAI. MICCAI records use official evidence when available. The 2026 IGARSS search also filters by its confirmed Crossref proceedings title. Coverage is sampled and subject to access, pagination and rate limits.
- Public feeds include Microsoft Research, Google Research, Google DeepMind, MIT News, NASA Earth, Hugging Face, OpenAI, NVIDIA, GitHub Blog, AWS Machine Learning and IEEE Spectrum. Headlines link to the original publisher. A vendor announcement is a first-party claim.
- Trending samples [GitHub](https://docs.github.com/en/rest/search/search), [Hugging Face](https://huggingface.co/docs/hub/api) and [Hacker News](https://github.com/HackerNews/API). X and Reddit remain disabled pending authorization. No private browser sessions are used.
- GitHub stars, model likes and discussion points use separate scales. Popular results rotate between platforms. The window refers to observation time. A growth figure requires a comparable observation within three hours of the target interval. Missing measurements stay unknown. Rankings are independent of all platform charts.

### Reading collection evidence

[Source health](https://lijy115.github.io/PaperFathom/thanks/) distinguishes paper search intervals, preprint pages, unfinished proceedings, failed feeds, missing briefs and unsampled hours. Journal intervals form part of core searches. Financial channels also count toward all news endpoints. These totals overlap.

- Crossref receipts record query fingerprints, dates, pages and distinct DOI counts. Within a run the collector follows short-lived cursors. On interruption it replays the saved interval and reconciles identifiers. Stalled pages and changing totals require a fresh check.
- A directory report distinguishes listed items, in-scope candidates, matched identities, exclusions, duplicates, failures and indexed papers. Completion applies to one listing revision and scope. Changed lists are reconciled by stable ID.
- A successful poll can find zero new stories. A feed slice cannot establish exhaustive historical coverage. Historical imports can extend the archive. A repaired brief alone cannot earn live attention. Corrected and withdrawn stories remain subject to review.

The source counter uses the same registry for both totals. Reference checks are shown separately on the credits page. A bounded Crossref expansion checks up to four metadata requests per daily run. Deposited reference DOIs establish citation direction. Author and affiliation matches are discovery hints only. The scheduled collection, manual connections check, news refresh and budgeted reviews keep separate checkpoints.

## Paper screening and evaluation

Stable identifiers connect versions. Conflicting evidence stays open for review. The default index shows screened records at L2 and above. Historical candidates remain accessible by ID. L3 and L4 indicate reading priority. Preprints need separate evidence of acceptance or publication. Corrections and withdrawals take precedence over recommendations.

Bibliography (E0) and abstract (E1) alone cannot support a full academic grade. Full-text reviews use section and table references, two model passes and validation across seven dimensions. Incomplete or conflicting assessments remain ungraded (U). Earlier five-dimension assessments are identified separately. News attention and project popularity do not affect academic grades.

The evaluation files contain disjoint study IDs. The new holdout includes 60 records selected by a deterministic hash and 24 additional boundary cases. These are model-assisted title judgments. Unclear cases are reported separately. This sample measures screening inside the collected pool. It cannot estimate global research recall.

## AI-assisted analysis

For eligible articles, the [NLM open data service](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) can supply a second copy after an unavailable Europe PMC response. Only a single published version with matching metadata, licence, checksum, authorship, sections and tables qualifies. Source text is processed transiently. When repeated section identifiers exceed the request size limit, the review uses short block keys that map back to the exact section, offset and text. The text, request and cost limits still apply. Figures, supplements and independent reproduction remain outside a text review.

An optional trusted workflow prepares Chinese titles, evidence-limited guides and paired reviews. It reuses compatible receipts and requires eligible material. Title-only notes cannot establish methods or results. Where translation rights are unconfirmed, the site can show verified abstract terms and reading questions. It distinguishes term matches from translated abstracts. Verified arXiv, ACL, PMLR and PubMed Central text links are separate from paired academic reviews. Public documents are untrusted inputs. The site remains usable without model credentials.

A manual refresh with collection disabled and analysis set to `library` fills gaps in Chinese title guides for admitted papers. Each group reserves historical quota before reading and settles against a verified public snapshot. Valid analyses, exclusions, notices and unresolved quality reviews are skipped. Title guides never count as abstract or full-text reviews. Use the separate licensed-material pass to build richer readings when permission is verified.

The existing project limits are USD 1.50 per day, USD 50 over 32 days, USD 10 for historical work and USD 0.50 for the pilot. The ledger tracks estimated cost and reservations. Verify pricing before extending the current review window. Do not publish API keys, model inputs, restricted text or private databases.

## Community feedback

The [message board](https://lijy115.github.io/PaperFathom/feedback/) and [community issues](https://lijy115.github.io/PaperFathom/feedback/?type=issue) use a dedicated Cloudflare Worker and D1 database. Check the [live service status](https://paperfathom-board.paperfathom.workers.dev/health). The board is independent of GitHub Issues. See the [release timeline](https://lijy115.github.io/PaperFathom/feedback/?tab=updates) for project updates.

### Anonymous messages, community issues and reactions

Write a message (up to 1,000 characters) or describe an issue (up to 2,000 characters). Only the body is required. Leave the nickname blank to post as **Guest**. No account or email is needed. Open the information icon below the editor for privacy and editing rules. Replies, likes and unlikes use the same Turnstile check as new posts. Drafts stay in the current page session. A brief confirmation indicates the result of each action. Content with links can enter moderation.

Filter by All, Messages, Issues or [Mine](https://lijy115.github.io/PaperFathom/feedback/?filter=mine) and sort by publication, latest reply or interactions. Each issue keeps its own number, status, history and official replies. Feedback stays out of the research database, AI inputs, public data branch and Pages artifacts.

### Anonymous content ownership

The browser creates a random credential for this site and stores it separately from library preferences. Posts and replies keep their stable avatars without displaying visitor numbers. Issue numbers remain visible. **Me** marks your contributions. **Mine** shows discussions you started or replied to, including your own posts awaiting review.

The inbox shows replies and issue status changes. You can mark an item read or unread, or mark all items read. The board refreshes notifications when you return. The sidebar shares the last confirmed unread count across tabs without polling the service on other pages. Both badges disappear at zero and show **99+** above 99. There are no email or push alerts.

Keep your browser profile private. Anyone using that profile can manage its contributions. Clearing site data, switching browsers or losing the credential removes access to those controls. The credential is excluded from library exports. Older entries without verified ownership remain readable under the original moderation rules.

### One-time editing

Open the three-dot menu on your own message, issue or reply. Choose **Edit** to change the body once, with no time limit. Only an applied edit uses the allowance. Cancelled, unchanged, rejected and pending edits leave it available. The board displays the edit time while preserving the original publication date, votes, discussion and issue history.

### Author-controlled deletion and reply preservation

Choose **Delete** and confirm the target. Removing a reply affects just that reply. Deleting a thread with replies erases the original body, name, ownership link, likes and pending proposal. A placeholder keeps the remaining discussion accessible separately from active totals. Issue numbers are never recycled. Authors cannot undo deletion. Existing protected archives can still contain earlier snapshots.

### Privacy and moderation

The Worker verifies a private, high-entropy browser credential against a server-side digest. Nicknames, avatar patterns and IP addresses grant no ownership. Writes require server-side Turnstile checks and rate limits. Edits can enter a separate review queue while the public text stays unchanged. A moderator may approve or reject the submitted wording. Only official replies can be edited through the operator interface, once per reply. The audit log contains action metadata and excludes message bodies.

### Deployment and privacy

1. Verify the Cloudflare account email and choose a free workers.dev subdomain. From `backend/`, use `npx wrangler login --scopes account:read user:read workers_scripts:write d1:write challenge-widgets.write`. Check the account and existing resources before creating a dedicated D1 database.
2. Keep the actual binding in an ignored copy named `wrangler.private.toml` of [the template](backend/wrangler.toml). Back up existing data before applying [the migration](backend/schema.sql) with `npx wrangler d1 execute paperfathom-board --remote --config wrangler.private.toml --file schema.sql`.
3. Restrict the managed Turnstile widget to the Pages hostname. The Worker checks the origin, verification result, hostname, time and feedback action. Provide the private widget secret, an independent admin secret and a separate rate limit secret as Worker secrets. Only publish the configured endpoint after checking its health and its access controls. The throttle uses ten-minute pseudonymous buckets. Raw addresses are never stored.
4. Set repository variables `PF_BOARD_API` to the HTTPS Worker origin without a trailing slash and `PF_BOARD_SITEKEY` to the public site key. Rebuild with collection and analysis off. Only the feedback page permits these endpoints.

## Local Administration

### Running the local admin dashboard

On the provisioned Windows operator account, double-click the [Windows launcher](start-admin.cmd) in the project directory or run the following command.

```sh
python -m paperfathom board serve
```

The launcher prefers the project's virtual environment. Python 3.10 or later is sufficient. After checking the Worker and operator identity, the command opens [the local dashboard](http://127.0.0.1:8766/) with a single-use sign-in link. Use **Refresh data** within the dashboard. A full browser reload clears the session. Restart the command to reconnect. Use `--port 8767` for an occupied port or `--no-browser` for manual access with a two-minute code displayed in an interactive terminal. Exit from the sidebar or press Ctrl+C. The public board continues operating while the dashboard is closed.

### Community moderation

The dashboard manages the live Cloudflare database. Review content before making it public. Select up to 50 entries for approval or hiding. A hidden parent also suppresses its replies on the public site. Restore the parent before restoring individual replies. The audit view shows recorded changes and local backup activity. Prior values are shown only when available.

### Message and issue management

Search all loaded pages by nickname, content, `ID 21` for a database record or `#3` for a community issue number. The dashboard reads all pages at the same revision. Open a thread to inspect replies and status changes. Official replies target the parent post. Updates from a stale dashboard are rejected, so refresh and review any new activity. Permanent deletion requires explicit confirmation and a verified encrypted backup. Deleting a parent removes its replies and likes. Deleting one reply preserves the rest of the discussion.

### Security and privacy

Only the local Python process reads the user-protected Windows credential. The browser keeps a short-lived session in memory. The server listens exclusively on IPv4 loopback, validates the host and request origin, and expires after 30 minutes of inactivity. Access is limited to the current operator. Never share the sign-in link or code. Dashboard assets live outside the public site. Credentials, visitors' messages, private moderation records and archives stay out of Git and Pages.

Use `python -m paperfathom board --help` on a trusted Windows operator machine with a provisioned user-protected credential. The client never puts an admin key in the browser. Review queued entries, moderate visibility and reply as the operator. Issue status changes are recorded without copying message bodies into the audit log.

### Backup and recovery

Before rolling out the ownership migration, verify a protected archive, apply the additive schema to a separate test database, then migrate D1 before updating the Worker and Pages. The current archive includes private ownership verifiers, pending edits and deletion markers. The recovery checker also reads earlier archives. Keep every archive private.

Use the dashboard's backup view or `python -m paperfathom board backup` to save a protected archive. Use `python -m paperfathom board verify-backup NAME` to rebuild it in a separate in-memory SQLite database. Verification checks the rows, foreign keys and issue counter. The export checks for changes between pages and excludes short-lived throttle data. Live recovery is a separate operator procedure. Review [D1 Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/) before any live recovery.

Run `node tests/board.mjs` with Node 24 to exercise the Worker against SQLite with a simulated challenge verifier. The optional Windows browser test `python tests/admin_fixture.py chrome` (or `msedge`) uses Playwright, an isolated Worker database and disposable encrypted archives.

## Architecture

Python 3.10+ and SQLite handle collection, screening, version tracking and publication. There are no third-party Python runtime dependencies. The static generator builds HTML, JSON shards, structured metadata, RSS and a sitemap. Native JavaScript adds search and local reading controls. A build-only Node.js process uses built-in modules to render the same publication cards, navigation controls and news summaries as the browser. No JavaScript framework, package installation or production application server is required. Generated pages live in the ignored `site/` directory.

## Performance

Sixteen entry points include complete initial views in the HTML. At startup the browser binds controls and resolves saved preferences using a section-specific payload. Publication tabs carry the visible records and a compact result order. Filtering loads publication indexes and a separate venue and issue directory. Global search still covers the entire catalog. Opening a reading dialog loads its identified paper shard or event evidence.

Internal links retain normal hrefs. The browser keeps the navigation and search controls mounted on supported transitions, merges duplicate requests and drops late responses. A bounded in-memory cache holds up to 16 documents and 24 parsed records or shards. Stable data filenames include their content hash. Revalidation and version checks keep public caches separate from browser-owned data. Feedback retains its own document and security policy. Ordinary links work when navigation enhancement fails.

## Installation and local development

From a fresh source checkout with Python 3.10+, Git and Node.js 22+ available, restore the public catalog in an empty workspace.

```sh
git clone --depth 1 --branch public-data https://github.com/lijy115/PaperFathom.git data/public
python -m paperfathom restore
python -m paperfathom publish
python -m paperfathom serve
```

Open [the local preview](http://127.0.0.1:8765/). Stop preview with Ctrl+C. Restoration refuses to overwrite an existing database. Run `python -m paperfathom snapshot` before changes. Use `python -m paperfathom recover BATCH` with the returned batch name to verify a separate recovery copy.

For a browser regression against the generated site, use a development environment with Playwright and an installed Chrome or Edge browser. Run `node tests/performance.cjs site chrome` and `node tests/navigation.cjs site msedge`. The tests use isolated browser sessions and make no live board writes.

## Configuration

The JSON-compatible YAML files in [rules](rules/) define sources, query terms, taxonomy, watchlists and scoring. Run `python -m paperfathom verify` to validate the checkout. The optional network commands below contact public sources. They do not require a model token.

```sh
python -m paperfathom update
python -m paperfathom news
python -m paperfathom.pulse
python -m paperfathom publish
```

## Automated updates

[Refresh and publish](https://github.com/lijy115/PaperFathom/actions/workflows/refresh.yml) schedules the main paper run for 06:17 Beijing time, a recovery pass at 10:17, bounded checks at 15:17 and 21:17, priority feeds at minute 11, and all due news feeds and community observations at minute 41. Repository and Hub samples rotate independently. GitHub may delay or skip scheduled runs. The sample timestamp and per-source status are visible on the website.

The daily run also checks preprint server windows and rotates outstanding DOI lookups. Use the optional `editions` input for an isolated metadata pass. Each build verifies disjoint ID sets and their union before deployment. Exact DOI evidence and confirmed proceedings take precedence over title similarity. The editor runs in the protected paper-processing slots. Its cache key covers the date, model, workflow revision and selected evidence. The optional `compose` input requests only a digest edit when used with collection and other analysis off. Collection runs without model credentials. A separate trusted step edits changed material after a full feed check. Use the manual news analysis option for bounded archive recovery. For manual rebuilds choose `collect=false` and `analysis=off_mode`. Use `trending_only` for an isolated community run, `news_only` for feeds or `papers_only` for paper retrieval. Metered modes are reserved for trusted maintainers. The concurrency group serializes updates and the remote data revision is checked before persistence.

### Recovering missed work

Scheduled jobs inspect the actual checkpoints and last successful observations across day boundaries. A serialized queue and remote head checks guard publication. A small checksummed polling record survives unchanged runs. Skipping a priority deployment requires a verified previous deployment and a check for expired stories.

For archival ingestion set `collect=false`, `news_only=true` and `historical_news=true`. Choose `analysis=off_mode` for metadata only. For a bounded repair of missing briefs combine `analysis=news` with `briefs_only=true` on trusted main. Provider limits, metered quotas and editorial checks still apply. Only previously public readings enter the separate, checksummed revision history in the data branch. Raw extracts stay private.

## Deployment

GitHub Pages uses the Actions build source. A fresh runner restores [public-data](https://github.com/lijy115/PaperFathom/tree/public-data), validates checksums and identities, stages a complete site, then uploads only the validated publication tree. A manual `restore_revision` takes a full ancestor commit ID for a read-only recovery deployment. It preserves branch history. The hosted workflow is restricted to the official repository. Forks should review all repository, base URL, permission and budget settings before deploying.

## Data and privacy

The overview links topic co-occurrences to the underlying studies. Open a paper from the gallery to switch between reading notes and a supported PDF. Use the arrow keys to move within the filtered results and Escape to return. A direct permanent link still opens an independent static article.

Event scores measure attention across seven windows. Publisher identity, syndication and shared primary references are tracked separately. A headline summary can only describe what the headlines claim. Published reporting remains with its source.

Library data and the last Live Feed position stay in local storage under `pf1`. The position includes the event ID, display titles, timestamps, page and feed filters, including any active search. These fields are included in your local export. Keep that file private. Back it up before clearing browser storage. Public records contain approved metadata and selected derived fields. Private databases, raw responses and local snapshots stay outside Git. Keep personal details out of public feedback.

## Contributing

Run `python -m unittest discover -s tests`, `python -m paperfathom verify` and `node --check web/app.js`. Historical tests require matching immutable samples. The optional [browser suite](tests/browser.cjs) uses Playwright and an installed Chrome or Edge browser. Include a source link with corrections. Avoid committing generated content or credentials.

## Acknowledgements

[AIHOT](https://github.com/KKKKhazix/AIHOT), [AI4Health-Hub](https://github.com/ChunXiaostudy/AI4Health-Hub) and [AISafetyHot-Hub](https://github.com/wuyoscar/AISafetyHot-Hub) inspired the discovery workflow. The [AISafetyHot news view](https://aisafetyhot.com/zh/featured) informed our approach to reading width and the grouping of related information. PaperFathom independently implements its interface and pipeline. Thanks to the authors, publishers and data providers.

## Release notes

V2.6.0 records verified collection progress, resumes incomplete paper searches, expands financial coverage and protects the trailing 24-hour ranking during historical recovery.

V2.5.1 adds a compact timeline and five contextual panels to [Live Feed](https://lijy115.github.io/PaperFathom/trending/). Its responsive layout is confined to that view.

V2.5.0 ships complete first views, fast internal navigation and scoped data loading. Every new public engineering document, filename, release note and Conventional Commit uses English. Bilingual interface labels and original source languages are retained. See [the project guidelines](AGENTS.md) and the [version history](CHANGELOG.md).

[V2.4.0](https://github.com/lijy115/PaperFathom/releases/tag/V2.4.0) adds a bilingual news feed, ranked event cards, hourly filters and local event tracking. Old URLs and per-report source links remain available. A new feed snapshot offers a refresh without interrupting reading.

## License

Version **V2.6.0** · [Change history](CHANGELOG.md) · Original software is distributed under the [MIT License](LICENSE). Papers, news, repositories, model cards and third-party materials retain their respective rights and terms.
