# <img src="web/mark.svg" width="38" alt=""> PaperFathom

**Explore the depths of research.** · [Live website](https://lijy115.github.io/PaperFathom/) · [RSS](https://lijy115.github.io/PaperFathom/rss.xml) · [Releases](https://github.com/lijy115/PaperFathom/releases)

## Overview

Search six collections in [Papers](https://lijy115.github.io/PaperFathom/papers/). Discover is the union of Preprints, Conferences and Journals, counted once per eligible study. Latest groups admissions by Beijing date and distinguishes backfills, promotions, revisions and newly observed resources. Explore connects studies by topic. Open the reader for version history, evidence-based analysis, citations and on-demand PDF access.

Journal filters use subject-specific [JIF quartiles for 2025 from the 2026 JCR release](https://uefiscdi.gov.ro/scientometrie-reviste). We preserve mixed classifications. Quartiles do not contribute to paper scores. The active journal directory requires a verified Q1 or Q2 category. MDPI records remain accessible through historical links and personal libraries but are excluded from discovery and new recommendations. A DOI prefix alone triggers review. The [previous venue directory](https://lijy115.github.io/PaperFathom/venues/) remains available.

PaperFathom brings together technology reporting, academic discovery and open projects in a single daily edition. Explore the source trail behind each event, open a paper without leaving the digest and return to the same reading position.

[Papers](https://lijy115.github.io/PaperFathom/papers/) · [News feed](https://lijy115.github.io/PaperFathom/trending/?mode=live) · [Event archive](https://lijy115.github.io/PaperFathom/events/) · [Feedback](https://lijy115.github.io/PaperFathom/feedback/)

PaperFathom tracks research, technology news and open projects for computer vision, multimodal AI, world models, medical imaging and remote sensing. The bilingual site publishes static HTML with permanent links. The interface works in English and Chinese. Source titles remain in their original language and available reading notes are in Chinese.

PaperFathom distinguishes reading priorities, evidence depth and academic judgments. The library now has separate filters for readable text, full-text reviews and independent appraisals. Score weights remain unchanged. The release adds a held-out title sample and a verified copy check for eligible NLM open data.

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
| [Live Feed](https://lijy115.github.io/PaperFathom/trending/) | Filter observations by time, topic and platform. |
| [Papers](https://lijy115.github.io/PaperFathom/papers/) | Browse the full index, [daily admissions](https://lijy115.github.io/PaperFathom/papers/latest/), [preprints](https://lijy115.github.io/PaperFathom/papers/preprints/), [conferences](https://lijy115.github.io/PaperFathom/papers/conferences/), [journals](https://lijy115.github.io/PaperFathom/papers/journals/) and [research maps](https://lijy115.github.io/PaperFathom/papers/explore/). |
| [Open Source](https://lijy115.github.io/PaperFathom/code/) | Find research code, model cards, datasets and tools. Check the license at the source. |
| [My Library](https://lijy115.github.io/PaperFathom/saved/) | Keep bookmarks, reading history and queues in this browser. Export or import a local copy. |

Click the logo to return to the [overview](https://lijy115.github.io/PaperFathom/). Paper results support combined filters, shareable queries, BibTeX and RIS. Historical hash links still resolve. Daily issues have stable dates and identifiers across revisions. Email delivery is unavailable.

## Screenshots

| Overview | Community observations |
| --- | --- |
| ![Desktop dashboard](web/previews/home.png) | ![Trending by platform](web/previews/trending.png) |
| ![Paper discovery](web/previews/papers.png) | ![Daily Digest](web/previews/daily.png) |
| ![Preprint filters](web/previews/preprints.png) | ![Community board and availability](web/previews/board.png) |

## Research coverage

The [matrix](https://lijy115.github.io/PaperFathom/papers/?mode=matrix) spans ten technical directions and three application areas. [Trends](https://lijy115.github.io/PaperFathom/papers/?mode=trends) separate first disclosure, publication and indexing. [Connections](https://lijy115.github.io/PaperFathom/papers/?mode=graph) show shared metadata. A shared author name or topic alone does not establish a citation or a research lineage.

## Data sources

- Scholarly metadata comes from arXiv, Crossref, PubMed, Europe PMC, bioRxiv, medRxiv and Hugging Face Daily Papers. Selected proceedings include PMLR, ECVA, ACL Anthology and IJCAI. MICCAI records use official evidence when available. The 2026 IGARSS search also filters by its confirmed Crossref proceedings title. Coverage is sampled and subject to access, pagination and rate limits.
- Public feeds include Microsoft Research, Google Research, Google DeepMind, MIT News, NASA Earth, Hugging Face, OpenAI, NVIDIA, GitHub Blog, AWS Machine Learning and IEEE Spectrum. Headlines link to the original publisher. A vendor announcement is a first-party claim.
- Trending samples [GitHub](https://docs.github.com/en/rest/search/search), [Hugging Face](https://huggingface.co/docs/hub/api) and [Hacker News](https://github.com/HackerNews/API). X and Reddit remain disabled pending authorization. No private browser sessions are used.
- GitHub stars, model likes and discussion points use separate scales. Popular results rotate between platforms. The window refers to observation time. A growth figure requires a comparable observation within three hours of the target interval. Missing measurements stay unknown. Rankings are independent of all platform charts.

The source counter uses the same registry for both totals. Reference checks are shown separately on the credits page. A bounded Crossref expansion checks up to four metadata requests per daily run. Deposited reference DOIs establish citation direction. Author and affiliation matches are discovery hints only. The scheduled collection, manual connections check, news refresh and budgeted reviews keep separate checkpoints.

## Paper screening and evaluation

Stable identifiers connect versions. Conflicting evidence stays open for review. The default index shows screened records at L2 and above. Historical candidates remain accessible by ID. L3 and L4 indicate reading priority. Preprints need separate evidence of acceptance or publication. Corrections and withdrawals take precedence over recommendations.

Bibliography (E0) and abstract (E1) alone cannot support a full academic grade. Full-text reviews use section and table references, two model passes and validation across seven dimensions. Incomplete or conflicting assessments remain ungraded (U). Earlier five-dimension assessments are identified separately. News attention and project popularity do not affect academic grades.

The evaluation files contain disjoint study IDs. The new holdout includes 60 records selected by a deterministic hash and 24 additional boundary cases. These are model-assisted title judgments. Unclear cases are reported separately. This sample measures screening inside the collected pool. It cannot estimate global research recall.

## AI-assisted analysis

For eligible articles, the [NLM open data service](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) can supply a second copy after an unavailable Europe PMC response. Only a single published version with matching metadata, licence, checksum, authorship, sections and tables qualifies. Source text is processed transiently. When repeated section identifiers exceed the request size limit, the review uses short block keys that map back to the exact section, offset and text. The text, request and cost limits still apply. Figures, supplements and independent reproduction remain outside a text review.

An optional trusted workflow prepares Chinese titles, evidence-limited guides and paired reviews. It reuses compatible receipts and requires eligible material. Title-only notes cannot establish methods or results. Where translation rights are unconfirmed, the site can show verified abstract terms and reading questions. It distinguishes term matches from translated abstracts. Verified arXiv, ACL, PMLR and PubMed Central text links are separate from paired academic reviews. Public documents are untrusted inputs. The site remains usable without model credentials.

The existing project limits are USD 1.50 per day, USD 50 over 32 days, USD 10 for historical work and USD 0.50 for the pilot. The ledger tracks estimated cost and reservations. Verify pricing before extending the current review window. Do not publish API keys, model inputs, restricted text or private databases.

## Community feedback

The [board](https://lijy115.github.io/PaperFathom/feedback/) has separate message and [issue](https://lijy115.github.io/PaperFathom/feedback/?type=issue) forms. GitHub Issues are independent. Current hosted status **offline pending Cloudflare authorization**. Drafts stay in memory. The [release timeline](https://lijy115.github.io/PaperFathom/feedback/?tab=updates) works offline from the feedback service.

The optional [Worker](backend/worker.mjs) provides anonymous submissions, threaded replies, votes, moderation and issue status changes. It uses D1, a Turnstile challenge and a ten-minute pseudonymous throttle. The API only returns public entries. Feedback never enters paper processing or the public-data branch.

1. Use a project-authorized Cloudflare account. From `backend/`, run `npx wrangler login`, then `npx wrangler d1 create paperfathom-board`. Substitute the returned database ID in a private copy of [wrangler.toml](backend/wrangler.toml). Keep the origin restricted to the hosting origin.
2. Apply [schema.sql](backend/schema.sql) using `npx wrangler d1 execute paperfathom-board --remote --file=schema.sql` with the configured binding. Register a Turnstile widget restricted to the Pages hostname. Set `TURNSTILE_SECRET`, `ADMIN_SECRET` and `RATE_SECRET` separately via `npx wrangler secret put`. Use independent high-entropy values of at least 32 characters for the latter two.
3. Deploy using `npx wrangler deploy` with that configuration. Set repository **variables** `PF_BOARD_API` (the deployed HTTPS workers.dev origin with no trailing slash) and `PF_BOARD_SITEKEY` (the public widget key). Rebuild with collection and analysis off. The feedback page alone permits the configured endpoints.
4. Manage entries from a trusted non-browser client. Authenticate with a bearer secret at `/admin`. GET accepts `view=review` or `view=log` and `page`. POST JSON includes `id` and an `action`. Use `reply` with `content`, `visibility` with a `value` of public, hidden or review, `status` with pending, progress, resolved or closed, or `delete` for confirmed spam. Export D1 to protected storage with `wrangler d1 export` before migration. Keep exports out of Git. Test restoration into a separate database.
5. Run `node tests/board.mjs` with Node 24 to exercise the Worker against in-memory SQLite and a simulated challenge verifier. This test does not send user messages.

## Architecture

Python 3.10+ and SQLite handle collection, screening, version tracking and publication. There are no third-party Python runtime dependencies. The static generator builds HTML, JSON shards, structured metadata, RSS and a sitemap. Native JavaScript adds search and local reading controls. Generated pages live in the ignored `site/` directory.

## Getting started

From a fresh source checkout with Python and Git available, restore the public catalog in an empty workspace.

```sh
git clone --depth 1 --branch public-data https://github.com/lijy115/PaperFathom.git data/public
python -m paperfathom restore
python -m paperfathom publish
python -m paperfathom serve
```

Open [the local preview](http://127.0.0.1:8765/). Stop preview with Ctrl+C. Restoration refuses to overwrite an existing database. Run `python -m paperfathom snapshot` before changes. Use `python -m paperfathom recover BATCH` with the returned batch name to verify a separate recovery copy.

## Configuration

The JSON-compatible YAML files in [rules](rules/) define sources, query terms, taxonomy, watchlists and scoring. Run `python -m paperfathom verify` to validate the checkout. The optional network commands below contact public sources. They do not require a model token.

```sh
python -m paperfathom update
python -m paperfathom news
python -m paperfathom.pulse
python -m paperfathom publish
```

## Automated updates

[Refresh and publish](https://github.com/lijy115/PaperFathom/actions/workflows/refresh.yml) schedules the main paper run for 06:17 Beijing time, a recovery pass at 10:17, bounded checks at 15:17 and 21:17, community observations at minute 41 each hour with alternating light and comprehensive news checks. Repository and Hub samples rotate on three- or six-hour intervals. GitHub may delay or skip scheduled runs. The sample timestamp and per-source status are visible on the website.

The daily run also checks preprint server windows and rotates outstanding DOI lookups. Use the optional `editions` input for an isolated metadata pass. Each build verifies disjoint ID sets and their union before deployment. Exact DOI evidence and confirmed proceedings take precedence over title similarity. The editor runs in the protected paper-processing slots. Its cache key covers the date, model, workflow revision and selected evidence. The optional `compose` input requests only a digest edit when used with collection and other analysis off. Hourly feeds never receive model credentials. For manual rebuilds choose `collect=false` and `analysis=off_mode`. Use `trending_only` for an isolated community run, `news_only` for feeds or `papers_only` for paper retrieval. Metered modes are reserved for trusted maintainers. The concurrency group serializes updates and the remote data revision is checked before persistence.

## Deployment

GitHub Pages uses the Actions build source. A fresh runner restores [public-data](https://github.com/lijy115/PaperFathom/tree/public-data), validates checksums and identities, stages a complete site, then uploads only the validated publication tree. A manual `restore_revision` takes a full ancestor commit ID for a read-only recovery deployment. It preserves branch history. The hosted workflow is restricted to the official repository. Forks should review all repository, base URL, permission and budget settings before deploying.

## Data and privacy

The overview links topic co-occurrences to the underlying studies. Open a paper from the gallery to switch between reading notes and a supported PDF. Use the arrow keys to move within the filtered results and Escape to return. A direct permanent link still opens an independent static article.

Event scores measure attention across seven windows. Publisher identity, syndication and shared primary references are tracked separately. A headline summary can only describe what the headlines claim. Published reporting remains with its source.

Library data stays in local storage under `pf1`. Back it up before clearing browser storage. Public records contain approved metadata and selected derived fields. Private databases, raw responses and local snapshots stay outside Git. Keep personal details out of public feedback.

## Contributing

Run `python -m unittest discover -s tests`, `python -m paperfathom verify` and `node --check web/app.js`. Historical tests require matching immutable samples. The optional [browser suite](tests/browser.cjs) uses Playwright and an installed Chrome or Edge browser. Include a source link with corrections. Avoid committing generated content or credentials.

## Acknowledgements

[AIHOT](https://github.com/KKKKhazix/AIHOT), [AI4Health-Hub](https://github.com/ChunXiaostudy/AI4Health-Hub) and [AISafetyHot-Hub](https://github.com/wuyoscar/AISafetyHot-Hub) inspired the discovery workflow. PaperFathom independently implements its interface and pipeline. Thanks to the authors, publishers and data providers.

## License

Version **V2.3.0** · [Change history](CHANGELOG.md) · Original software is distributed under the [MIT License](LICENSE). Papers, news, repositories, model cards and third-party materials retain their respective rights and terms.
