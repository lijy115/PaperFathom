# Version History

## V2.6.0 · 2027-01-02

- Preserve decimal comparisons and detection thresholds in eligible proceedings abstracts. Keep unrelated addresses, markup and mismatched author lists out of the reading queue.
- Let the main sweep read up to five Crossref pages per research query, two PubMed pages and three Hugging Face pages per day before saving unfinished ranges. Increase the preprint continuation allowance to 24 pages per server.
- Resume recent Crossref topic windows in 650-row pages and share spare scan capacity only when no other lane is due. Retain the global per-source cap, pacing, terminal proof and date scope.
- Redact publisher links split between the scheme and host after checking the original licensed abstract. Validate the same numeric evidence in both processing steps.
- Check every configured topic in Europe PMC during primary scans and recovery. Continue the arXiv vision category from the oldest missed day, revisiting provisional listings after one, four and seven days. Include an extra week in rotating arXiv topic checks during the primary run.
- Connect single-day page receipts across runs only when the query, offset and result count agree. Reject overlapping arXiv identifiers even when version suffixes differ.
- Pause intake and editing for publishers that require additional metadata permission. Retain earlier histories and report the pause separately from transport failures.
- Defer rejected future Daily Papers dates until both UTC rollover and the retry deadline. Keep earlier dates available and resume paged listings without repeating them in a concurrent delta.
- Support up to four consecutive recovery pages for PubMed and Hugging Face. Reject overlapping pages and reopen the date boundary if an indexed result set shifts.
- Reserve licensed reading capacity for admitted publications and keep general metadata checks independent of the review queue.
- Pace repository release feeds across independent clients. Share explicit GitHub quota pauses across runs, keep unconfirmed 403 responses separate and report HTTP 444 as an upstream response.
- Verify conference-specific PMLR agreements, publication details and attribution for authorized abstract readings across ten volumes, including CoRL 2026 in volume 324.
- Separate publisher connection faults and missing descriptions. Back off interrupted reads in stages, retain existing review limits and check structured article metadata against the original headline, date and link.
- Load My Library by tab. Skip all paper search files for tracked events and resolve only the required pages for saved papers, resources, topics and mixed reading queues. Refresh the selection after history navigation or import.
- Serialize restored articles and digests in UTF-8. Check escaped database fields after decoding, including keys, credentials and network paths. This preserves scientific notation next to Chinese punctuation.
- Keep the full audit trail in the catalog and recovery archive. Standalone readers embed only the review fields they display and omit empty navigation classes.
- Classify publisher policy and article failures separately. Enforce repeated robots headers before reading a body.
- Check incomplete Treasury descriptions against the same official release during historical reviews. Keep prior rejections when better evidence becomes available. Require an independent check of signed Treasury flows and the reporting month before admitting an editorial proposal.
- Apply bilingual news corrections only when the source, both previous summaries and the material fingerprint still match. Preserve earlier readings. Correct a reference to dealer software to distinguish development from deployment.
- Update only changed SQLite payloads when settling a reading batch. Preserve deleted fields as deletions and verify unchanged archives on replay.
- Remove duplicated bibliographic fields from monthly detail shards. Resolve large paper lists, digest selections and keyboard navigation against their matching index entries. Verify complete reconstruction in both interface languages.
- Revisit arXiv identifiers outside the submission window. Keep unresolved identifiers across runs and record first observations separately from confirmed revisions. Share source cooldowns with the main collection pass.
- Require an explicit matching edition for DataCite material on versioned arXiv records. Retry a failed batch search with serial exact identifiers after the provider cooldown. Resume interrupted checks by stable identity and reserve up to four daily slots for newly licensed revisions under review.
- Preserve the outcome of an editorial review when a later source check fails or returns no description. An unchanged excerpt skipped by the model stays out of the paid queue.
- Retry live deployment verification with a fresh cache key and log the failing resource group and exception type. A persistent mismatch still blocks successful verification.
- Keep digest revisions in checksummed 48 MiB volumes. Preserve the latest digest address and validate complete chronological recovery before restoring SQLite.
- Resume Crossref searches with date intervals, transient cursors and distinct-DOI checks. Persist retry reasons, parent intervals and completion evidence.
- Track preprint pagination separately and reconcile official conference directories by revision and identity, including the ICLR 2025 and 2026 programs, EMNLP 2026, NeurIPS 2025, IJCAI 2026 and additional PMLR volumes.
- Add official economic and financial releases from China, Hong Kong, the U.S. Treasury, the ECB, Eurostat, the UK and Canada. Recheck ungraded reports with versioned evidence and bounded retries. Carry publisher rate limits across runs and reject incomplete access policies.
- Verify revenue and net profit even when a report is filed under technology. Retain qualifications on projected financial amounts and distinguish explicitly labelled business revenue from personal income.
- Verify CVPR 2025, ICCV 2025 and WACV 2026 main-program receipts against the organizer’s table, IEEE edition, full title and ordered byline. Ignore stale evidence after identity changes.
- Recheck eligible licensed material for targeted paper reviews without moving the normal sampling cursor. Accept UTC expiry stamps consistently across supported Python versions.
- Recover eligible archival briefs from previously permitted feed samples. Limit each manual review to one revision, short-lived private evidence and the existing metered checks. Exclude this input from scheduled jobs.
- Resolve live groups and scoring evidence before attaching historical material. Keep Live Feed's first five stories tied to the same ranking.
- Persist actual poll receipts separately from site changes. Reconcile overdue work on the next runner and report different types of gaps separately.
- Restore matching press releases from daily Hong Kong government RSS snapshots. Allow one week to finish interrupted imports, only for identified releases up to 36 days old. Preserve earlier unsuccessful review fingerprints across changes in source material.
- Split busy months at complete JSON Lines records. Verify intermediate reading batches without rebuilding the site for each settlement. Keep large daily audit lists out of the initial overview.
- Revisit overdue evidence during full scheduled polls with separate live and historical inputs. Extend timeouts for preprint pages while retaining DOI lookup limits.
- Check monetary scales across news sections. Correct the English rendering of third-quarter fabless IC revenue against the primary release.
- Reconcile coverage of the Robbyant Series A and the Moore Threads MTT S6000 announcement across languages. Preserve earlier event links.
- Check AAAI serial registrations against the technical-track issues for each edition. Reconcile the 2025 and 2026 MICCAI directories with the registered book chapters.
- Validate translated Eurostat reference months and quarters along with currency, scale and direction. Require the original evidence and all review checks before admitting a proposed historical brief.
- Verify the publisher, track, edition, DOI, title and author order in the ACL Anthology XML before using an abstract. Use PMC front matter to confirm reuse permissions and keep an earlier license receipt when an independent provider times out. Require a fresh positive check before using new text. After an interrupted article check, resume with the next study of the same priority.
- Keep publication identity separate from abstract evidence. An accepted paper can have a verified venue while its abstract remains unavailable.
- Rebuild on Beijing day changes and when an earlier independent report leaves the scoring window. Keep failed polling attempts distinct from unchanged responses.
- Revisit declined statistical feed excerpts using independently verified, signed releases from the National Bureau of Statistics. Exclude flattened tables.
- Match paired inline formatting in bibliographic titles without discarding exponents. Bind abstract reuse permission to the matching material response.
- Separate statistical releases, government tenders and other recurring headlines by document or subject. Preserve prior event links.
- Distinguish after-hours trading, percentage changes, percentage points and basis points in both languages. Check proposed corrections against the exact original evidence before publishing a brief.
- Populate long institution lists when More filters opens in cached or translated views. Keep the full default selection in the standalone HTML.
- Compare timestamps from different UTC offsets by instant, including ISO 8601 timestamps ending in Z on Python 3.10. Apply the same rule to report ordering, retry times and archived release matching.
- Extend the date audit for specialist imaging, remote sensing and interdisciplinary journals. Reuse completed intervals and keep per-window receipts separate from admission decisions.
- Accept feed-linked metadata only on verified NASA Science visualization, Science X and GitHub Blog paths. Match the canonical link and exact publication time for the GitHub Blog migration and for NASA research descriptions. Check the page title and the publisher's robots directives before considering a brief.
- Bound the Windows read-back of staged output to four workers in small batches. Preserve the full privacy scan and deterministic failure order.
- Match the registered CVML, CVIC, DLCV and MMAsia volumes independently of ICCV and ACM Multimedia. Drop stale proceedings links and unverified track labels when a prefix collision is corrected.
- Validate the BMVC 2026 supplement against the official directory and individual records. Keep abstract fingerprints separate from permission to quote or translate text.
- Parse the numbered BMVC 2025 proceedings, verify complete author rows and retain only metadata and permitted evidence fingerprints. Recognize the 2025 ACM Web Conference publication title.
- Reconcile negative reviews by prompt and material fingerprint on recovery. Report screened, declined and outstanding briefs separately.
- Speed up full publication checks by indexing possible match positions before checking the original text, including values that cross block boundaries.
- Prioritize admitted papers in the licensed reading queue. Persist per-host request counts and retry times across runners, respect shared cooldowns and preserve higher evidence grades.
- Preserve superseded readings and add fixed-clock ranking, retrieval, source policy, recovery and workflow tests.

## V2.5.1 · 2026-12-30

- Give Live Feed a narrower timeline with separate story cards and expandable summaries. Keep site navigation and other sections in place.
- Place hourly activity, topic counts, the first five Top Stories, a local reading position and the latest dated digest in a responsive sidebar. Collapse it on narrow screens.
- Group known topic aliases by event and combine topic and hour filters with the current mode, section and search.
- Render public panels with the existing first view. Keep the cursor in browser storage and resolve event aliases before falling back to the nearest timestamp.
- Cover bilingual layouts, collection gaps, topic counts, ranking consistency and reading recovery in the renderer and browser tests.

## V2.5.0 · 2026-12-29

- Generate the complete main views with the same card and control renderers used in the browser. Keep public documents readable without JavaScript.
- Reuse navigation, title and search state across sections. Cancel superseded requests, preserve history and keep the discussion service on an isolated document.
- Cache content-addressed records, limit speculative requests and keep paper filters independent of the historical news index.
- Publish English engineering documentation, use English Conventional Commits for automation and rename the Windows entry point to start-admin.cmd.
- Test navigation, layout stability, old links and loading failures against the same data snapshot. Existing tags and the original release history remain available.

## V2.4.2 · 2026-12-29

- Open Latest from the Papers menu on desktop and mobile. Discover keeps its original address and full historical index.
- Keep all six bilingual tabs in place as the application loads. The selected tab follows the current page and browser history.
- Add static link checks and browser coverage for the two entry points, history navigation and layout stability.

## V2.4.1 · 2026-12-29

- Unified Top Stories around a rolling 24-hour window. Kept historical chart controls and event aliases.
- Reclassified the full news archive across seven sections. Added official financial releases, structured market briefs, and source-aware browser search with history and pagination.
- Rendered icons and bilingual navigation before hydration, restored preferences before paint, and preserved links and keyboard focus.
- Verified a restored V2.4.0 archive, 334 local regression tests, twelve responsive widths, and frame samples in Chrome and Edge. Live coverage depends on source availability and evidence quality. No commercial price feed is included.

## V2.4.0 · 2026-12-29

- Rebuild news collection and source health checks, deduplicating by publishing organization and saving actual collection times, conditional requests, and follow-up check status.
- Grade news from E0 to E3; title leads are for archiving only. Introduce bilingual briefs, semantic candidate verification, and traceable batch billing.
- Present trending stories as headlines and two-column cards. Real-time briefs support hourly lookbacks, update alerts, and event tracking. Retain old briefs and event links.

## V2.3.1 · 2026-12-28

- Provide standalone admin commands, encrypted backups, restore drills, and audit history. D1 triggers ensure changes and operation records are written together.
- Tighten checks for verification time, sensitive content, request bodies, sources, and admin permissions; fix retries after verification script loading failures.
- Dedicated D1, free subdomain, and Managed Turnstile are configured. Isolated D1 passes concurrency-numbering and recovery checks. Production Worker deployment still requires account email verification; online submissions are not enabled.

## V2.3.0 · 2026-12-28

- Add preprints to academic papers. Discovery checks preprints, conferences, and journals against stable identities. Source selection collapses to fit container width; add version relationships and daily type filters.
- Verify 145 historical records and 13 other preprints. Add evidence for proceedings, journal names, ISSNs, and subject JIFs. Add bounded bioRxiv and medRxiv queries and DOI verification. Retain records with unconfirmed attribution or quartile as pending review.
- Feedback no longer syncs with GitHub Issues; provide a standalone Worker, D1 migration, administration, and browser integration. The changelog remains viewable offline. Production anonymous writes await Cloudflare authorization.
- Acceptance testing distinguishes local SQLite, simulated human verification, and actual public service. Preserve existing price protections, personal reading records, and permanent links.

## V2.2.0 · 2026-12-28

Added　Five academic entries: Discover, Latest, Conferences, Journals, and Explore. Track inclusion dates separately from paper publication, backfill, and version changes.

Improved　Unify paper cards, intensive reading, and PDF switching; support local drafts and proceedings feedback.

Fixed　Correct the historical issue number for IJAEOG; exclude MDPI records from proactive recommendations and new interpretations while retaining old URLs and bookmarks.

Collection　Use ACM DOI 10.1145/3799682.3841123 to supplement the CIKM 2026 main conference search for the restricted full proceedings title; retain independent searches for other years.

Data　Filter journals by JIF subject quartile. Rotate conference- and journal-specific searches daily; report directory size and search coverage separately.

## V2.1.0 · 2026-12-28

Added　The daily briefing curates technology reporting, community updates, academic papers, and open-source resources.

Improved　Center the seven navigation items and content together. Provide five entries for academic papers. Feedback supports long-form text, previews, and reviewed site responses.

Fixed　Correct navigation assignments for top conferences and journals, paper details, and historical daily briefings.

Daily article counts, independent event counts, seven-day new works, and first-discovered resources each link to their corresponding lists. Daily briefings retain historical IDs, revisions, RSS identifiers, and old links. Edit by material fingerprint only during controlled stages; unreviewed comments and drafts are not sent to models or public data branches. Final publication and replies must be confirmed on GitHub.

## V2.0.0 · 2026-12-28

Add individually verified paper, model, and code links to six technical announcements. Count citations separately from formal inclusions.

Event Brief supports filtering by source and report type within the selected window, distinguishing the latest reports, substantive developments, and a 30-day sampling trend. Fix bookmark button synchronization.

Fix the issue where the browser retained a separate detail document when refreshing a paper popup and then going back. Restore the original filters and scroll position.

Unify the event index and time windows; separate detail and list data; fix research graph label ordering and popup resource parsing; add minimized comment snapshots.

## V1.16.0 · 2026-12-28

Add on-site feedback categories, privacy notices, previews, public comment reading, and bilingual version history; users confirm final submissions on GitHub.

## V1.15.0 · 2026-12-28

Launch a three-column paper gallery and an independently scrolling reading popup, retaining the original text, permanent links, and back/forward navigation.

## V1.14.0 · 2026-12-28

Launch time-based news rankings, a Beijing-time live feed, independent event archives, and title-level AI summaries with sources.

## V1.13.0 · 2026-12-28

Review news history item by item; add cross-language events, report attribution, source chains, actual change milestones, and attention by time window.

## V1.12.0 · 2026-12-28

Expand to 29 subscription feeds; add Chinese and English technology filters, lightweight hourly collection, and two-hour rechecks.

## V1.11.0 · 2026-12-28

Generate research co-occurrence graphs, key highlights, and field trends by first public date.

## V1.10.0 · 2026-12-28

Isolate environment variables for deployment acknowledgment tests while retaining the safeguard that prioritizes the latest successful time in real operation.
Narrow the body and navigation; add overview, data timestamp, and persistent animation controls.

## V1.9.1 · 2026-12-28

Source health counts are verified item by item only for registered sources. Citation follow-up is shown as a separate job; missing data or rate limits do not count as success.
Provide reversible short indexes for long section numbers while preserving all text and original evidence locations. Processing still pauses if body, request, or cost limits are exceeded.
If a single-paper review fails evidence checks, retain the charge and continue to the next paper; service or billing errors still halt processing. Add Crossref citations and same-name leads; maintain bidirectional citations by DOI, using names and affiliations for discovery only.
Recheck the seven-dimensional evaluation and out-of-scope scenarios. RQ-2.1 retains the original weights and grade boundaries, distinguishing pending evaluation, insufficient evidence, disagreement, and boundary review for each paper. Add an independent title-retention set, supplementary searches of NLM open data, and streamlined screening navigation.

## V1.9.0 · 2026-12-28

Add independent reading depth and select review criteria by paper type; expand parsing of Europe PMC full text with explicit licenses; verify titles, authors, versions, and independent tables. Sort intensive-reading batches by Featured, Recommended, full text, and proceedings, reusing settled results.

## V1.8.1 · 2026-12-28

Add category search headroom controls, topic phrases, and model tracking; distinguish validation scenarios. Expand canonical identifier matching; retain the original identity of same-title records and flag them for review.

## V1.8.0 · 2026-12-28

Add specified-year directory listings for ICML, MIDL, CoRL, ACL, EMNLP, NAACL, and NeurIPS; record actual parsing volume and continuation points; verify electronic issue numbers. Show directory statistics separately from site coverage.

## V1.7.2 · 2026-12-28

Separate new works from the past seven days, first-time inclusions, historical backfills, and revisions in the research daily briefing. Curate quick reads using abstract-level introductions only; track bibliographic leads separately. Conservatively identify backfills using full-year or full-month end boundaries.

## V1.7.1 · 2026-12-28

Unify arXiv serial throttling, request consolidation, and backoff. Record source publication time, selection time, and observation results separately; include MIT in news rotation and add the official PyTorch RSS feed.

## V1.7.0 · 2026-12-28

Publish the research daily briefing on Beijing time, with public itemized evidence, topic filtering, traceable AI-selected excerpts, and historical retrospectives. Confirm zero new items only when core sources are complete. When the model is unavailable or the ledger has an unsettled reservation, retain basic collection and prohibit new paid calls. Replay new links by the time resources first appeared publicly; verify duplicate observations across sources using stable IDs. Before publication, run homepage, daily briefing, four detailed breakdowns, and cross-day status checks against actual public shards. Filter the Crossref IGARSS 2026 special search by the verified full proceedings title; use the same condition on every page without changing general subject queries or local inclusion thresholds.

## V1.6.4 · 2026-12-28

Record first formal inclusion, abstract translation and reading, and full-text evidence times from verifiable public snapshot differences. Save stable IDs for each daily briefing item; leave unknown historical dates blank, and do not show unsupported zero values during partial collection.

## V1.6.3 · 2026-12-28

Keep the main search at 06:17 Beijing time. Check for additions at 10:17, and handle gaps and changes for the day at 15:17 and 21:17. Record observation evidence separately for eight task types; the frontend independently flags delays two hours after the main search. Record only the last deployment that has been verified.

## V1.6.2 · 2026-12-28

Unify the Beijing-time clock for budget tests, covering year transitions, leap-month boundaries, and price expiration. Manual and scheduled daily updates share settlement and full-text processing. When prices expire, block paid requests and show a notice while retaining basic collection.

## V1.6.1 · 2026-12-27

- Verified the full sequence of pages for 68 pending search windows. Kept all original identifiers and the daily archive.
- Added version-bound evidence for the 323 historical title-only records. Separate abstract terms, index terms, translation permissions, full-text availability and academic reviews.
- The manual backfill processes pending reading prompts in metered waves using verified terms and titles only. No raw text is added to the public archive. The existing daily limits and automatic schedules are unchanged.
- Regression coverage includes stale versions, untrusted fields, quote safety and separate accounting for prompts. PubMed Central full-text links require an identifier, matched DOI and readable sections. The availability check does not assign a grade.

## V1.6.0 · 2026-12-27

- Unify the public brand and English project description. Six top-level entries; under the research daily briefing, retain the full paper library, eight second-level entries, historical URLs, and local reading records.
- Add five technology and industry news feeds. Public community monitoring integrates GitHub, Hugging Face, and Hacker News, with seven time windows, platform filtering, independent details, source counts, and cross-period comparisons. Show no increase when no history exists; X and Reddit await authorization.
- Poll the community hourly and check news every two hours. Retain the paper, budget-task, and daily-report workflows scheduled for 06:17 Beijing time. Use a shared concurrency lock and independent verification files; support manual sampling on its own.
- Add accessible model, dataset, task, field, venue, and resource nodes to the relationship graph, with links from nodes to the corresponding real records. Select up to 20 adjacent papers by default.
- Expand regression coverage for branding, growth, event deduplication, source anomalies, favorites, and mobile. The independent verification workflow restores historical test credentials from two published, fixed revisions.

## V1.5.0 · 2026-12-27

Fix the conflict between MICCAI conference years and volume years while maintaining compatibility with legacy year pages. Give the relationship graph an independent height and verify its visible area. Paginate Crossref ISSN cursors by record creation time while continuing to filter by publication time, avoiding incompatible sort conditions.

The paper library provides trends, matrices, and local relationship graphs. Trends compare first-publication, formal-publication, or site-ingestion dates; show only counts when there is insufficient data. Relationship graphs are generated using rules such as model, dataset, task, author-name collision, and field; edges do not represent citations. Migration plans require independent verification. Browser acceptance testing covers a width of 430 pixels, topics, graphs, and comparisons of result counts.

## V1.4.0 · 2026-12-27

Create venue, year, and research-topic pages using stable IDs. Generate a contents page only when formally indexed records exist; distinguish volumes and issues, online dates, and indexing dates. PaperFathom site counts do not represent the total number of conference acceptances. Users can continue filtering in the paper library, retaining existing favorites and reading status.

## V1.3.0 · 2026-12-27

Prioritize screening the original 61 L4 papers. Within the existing ledger, pilot deep on at most twelve groups of versioned arXiv HTML explicitly marked CC BY 4.0; scheduled workflows process at most one group. Preserve seven-dimensional reviews, section-block offsets, and fingerprints; do not publish restricted full text. Handle missing tables, truncation, hard-to-verify measurements, and review disagreements conservatively. Images and appendices have not been visually verified.

## V1.2.5 · 2026-12-27

RQ-2 uses a fixed weight denominator, and first-publication time is included in timeliness assessment. P is displayed in reading order; C reflects consistency between materials and opinions. L4 is not a formal academic rating. Present the five entry points separately for collections such as preprints and academic picks. Retain the original 173 reference annotations; add 132 title-level, AI-assisted scope assessments, conducted independently. cal is for calibration; blind is reserved for evaluation. No expert review has been conducted, so results cannot be extrapolated to the entire library.

## V1.2.4 · 2026-12-27

Conduct additional checks by formal status and material level; verify DOI and JATS licenses item by item through Europe PMC. Maintain checks for seventeen scientific terms and units, reusing valid legacy translations. Both manual daily runs and the daily workflow review scope. When authorization cannot be confirmed, retain only the title lead; abstracts that are missing remain queued.

## V1.2.3 · 2026-12-27

Match 60 journals and 95 ISSNs individually through Crossref. Each row in journal_registry records, in order, the publisher, print ISSN, and electronic ISSN. Distinguish online dates from volume and issue dates, and separate recent-month, historical, and PubMed journal windows. Do not reuse short-term cursors across runners; persistent checkpoints use dates and offsets.

## V1.2.2 · 2026-12-27

In manual mode, directories checks PMLR, ECVA, ACL, and IJCAI using original titles, stable identifiers, and research vocabularies. Add at most three records per source per batch, and rotate one directory in routine runs. Retain metadata and source links only. Verify directory availability, abstract status, and publication track separately; do not infer an entire conference's acceptance rate.

## V1.2.1 · 2026-12-27

Recheck MICCAI main-conference records by title, first author, DOI, and LNCS volume number. Distinguish abstract locating, rights pending verification, analyzable materials, and interpreted materials. Limit targeted follow-up checks while continuing checks of four older windows. An access-verification page does not replace an abstract; do not generate a translation when licensing is unclear.

## V1.2.0 · 2026-12-27

Separate research scope, academic evaluation, and reading recommendations. Remove the default generic classification; distinguish field, venue status, and track. Add targeted follow-up checks, a semantic-filtering ledger, and per-paper review records. Preserve legacy links, reviews, and daily-report revisions; generate default lists, statistics, and sitemaps according to admission status. Fix the historical baseline at 617 papers and verify newly ingested papers separately.

Retain all historical candidates: 452 entered the formal library, 52 await review, 111 are not currently recommended, and 2 are notices. Count the 21 papers added by targeted follow-up checks separately. Display the legacy five-dimensional scores separately from seven-dimensional reviews. Generate evaluation lists by final classification to avoid altering legacy fields during rebuilds. Record total-source failures separately from partial-request failures.

## V1.1.0 · 2026-12-27

Implement static-page pre-generation, standard directory URLs, legacy-link conversion, permanent paper and daily-report entry points, SEO metadata, sitemaps, and RSS identity compatibility. Preserve existing data, favorites, and cost controls.

Generate 850 HTML files and 726 indexable URLs from real local copies of 617 papers, 30 news items, 16 resources, and 2 daily reports. All 126 local regressions and nine viewport sizes in Chrome and Edge pass. No specialized model processing was triggered. Natural updates and actual search-engine indexing require further observation.

## V1.0.0 · 2026-12-27

Fix the audit set at 612 historical papers and 65 original reference translations. Of 206 abstracts approved for translation, 205 were translated and read via API, and 1 was an independently labeled Codex-assisted revision. Enable evidence-tiered reading recommendations, title-level news briefs, daily reports with citation caching, RSS, and local reading preferences. Complete manual cloud incremental collection, quota verification, public archive restoration, and two-browser regression testing. Scheduled triggers may be delayed; the new AI workflow still requires observation under natural scheduling. The validation snapshot contains 617 papers, 30 news items, and 16 open-source leads. The full-text pilot checked 11 tables, 10 figure captions, and 10 citation locations across two independent reviews. An early review that omitted a separate figure-and-table section has been withdrawn. Current reviews cover text; original images, supplementary materials, and reproducibility have not been verified. 54 source windows still need follow-up; search results do not represent complete indexing. 117 local regressions pass.

## V0.9.9 · 2026-12-27

Full-text reviews use traceable locations in the original text, divided into blocks; unmatched citations are not counted toward the review. A Codex-assisted revision of one approved bibliometrics abstract translation is listed separately, with checks on materials and attribution to prevent it from being conflated with automated results.

Explicitly verify open full text, availability information, 11 tables in a separate figure-and-table section, 1,093 data cells, and 10 figure captions. Preserve table row and column boundaries in review inputs; stop when anything is missing. Original images and supplementary materials are not included in the review scope.

Correct the full-text pilot for PMC13568120. The first extraction covered the body text but missed the separate figure-and-table section. Withdraw the 59.5 score and review display based on the old materials; retain the old version in data history. Reassess only after complete extraction and independent re-review have passed.

After launch, add same-source, same-version correction notices, material-status indicators for title briefs, and resource entry points on paper cards. Calibrate boundaries for speaker verification, cognitive science, and gesture tasks. Open abstracts that fail validation support independent review; do not republish completed results.

After launch, fix abstract number checking and handling of temporarily unavailable licensing sources. Add only missing independent reviews, preserving existing evidence and price caps.

Distinguish the basis for reading recommendations by title and approved abstract; keep topic preferences in the browser only. Translate news by title, distinguishing direct identifiers from shared-model leads during aggregation. Save daily-report briefs by source, including research questions, methods, and evidence gaps; label cross-disciplinary proposals separately. Of 42 papers in the expanded trial, 40 passed; all 30 news items passed title-level verification; sample rechecks of 55 papers included 27 renewed abstract-fingerprint checks. Add one-time numeric verification and a separate open-full-text trial-review channel; keep insufficient, disputed, and boundary results as U. 106 local regressions.

## V0.9.8 · 2026-12-27

Fix the historical set at 612 identities. The trusted workflow reserves shared quota in batches, verifies titles, versions, licenses, and numbers, and outputs Chinese titles, briefs, and structured interpretations separately by material level. The first trial blocked 5 records due to an anomalous classification code; after switching to an enum, all 15 retests passed, yielding 16 abstract interpretations and 2 title briefs in total. Preserve original reference translations, tracking historical completion and daily increments separately. Tiered reading, browser preferences, and citation caching for daily reports were also added during the same period; validation is ongoing.

## V0.9.7 · 2026-12-27

Improved seven pages, compact lists, citation copying, topic and resource filters, trend details, daily brief, and merged bookmarks. Separated the homepage summary, content-addressed index, and monthly details; release validation now includes first-screen and sharded summaries. Expanded reference translations to 65 entries and added precise DOI warnings for publisher correction notices. Ran 77 local regressions and checked seven viewport sizes in two browsers.

## V0.9.6 · 2026-12-27

Present five relevance signals and unknown scope. Added a domain-verification checklist and thresholds for editions and dual review. Aggregate news by action, version, and source chain, retaining the four-window rationale. The daily brief saves selected headlines, deduplicates, distinguishes old articles from updates, and provides a digest command and RSS.

## V0.9.5 · 2026-12-27

35 reference translations with original-title fingerprints. Extract controlled signals from research objectives in titles and available abstracts, retaining unknowns. The local interface adds a daily limit, prompt version, and edition cache; inference is disabled by default online.

## V0.9.4 · 2026-12-27

Added Europe PMC medical queries, MIT News AI RSS, and Hugging Face tag citation tracking. Verified ISSNs for nine journals and distinguished conference tracks from resource identities. Retain resource changes and anomalous statuses; do not claim reproducibility.

## V0.9.3 · 2026-12-27

Daily overlapping incremental fetches, seven-day per-topic lookbacks, and rotating per-source backfills. Deduplicate by the union of dates while retaining single-day offsets; record queue entries and exits and failure reasons. Run terminology additions and paper-role classification after initial screening, retaining replays of the original ten search groups.

## V0.9.2 · 2026-12-27

Daily Papers are isolated by date, with failed days retained; arXiv rate limiting, jittered backoff, and per-source budgets are in place. Show per-source successes, failures, pagination, deduplicated additions, and substantive changes. Older runs retain summaries only, so the HTTP causes of old arXiv failures cannot be recovered.

## V0.9.1 · 2026-12-26

Fixed parsing failures when official RSS intermittently returns gzip; limit raw and decompressed sizes and reject malformed responses. Support news-only retries and retain paper-source check timestamps.

## V0.9.0 · 2026-12-26

Completed two successful independent cloud searches, formal-domain and browser acceptance checks, and version-by-version public-data validation. Expanded the daily pagination budget and reduced duplicate backfills. After release, validate online directory bytes and support read-only restoration from a specified historical data commit. Natural scheduled triggering and multi-day observation remain pending.

## V0.7.0 · 2026-12-26

Added validation of public fields and historical-issue citations, temporary same-volume rebuilds, an independent snapshot restoration command, and overwrite-rejection tests. Added browser checks for download and data-loading failures.

## V0.6.0 · 2026-12-26

Implemented date-based daily-brief selection, a table of contents, close-reading questions, browser reading progress, and a reading list. Data branches use fixed LF line endings. Isolate individual unsafe metadata before ingestion; runtime errors print only logical locations.

## V0.5.0 · 2026-12-26

Added distributions of directions, fields, topics, models, datasets, and institutions over 7-, 30-, and 90-day ranges. Trace cross-tabulations and leaderboard details by ID; retain notices when data is insufficient.

## V0.4.0 · 2026-12-26

Separate five-axis paper ratings from event attention, using the window decay, independent source chains, and progress threshold from plan 8.9. D27 replay scored 70; the public daily brief cites facts only.

## V0.3.0 · 2026-12-26

Generate Chinese reading cues and field-specific verification questions from title evidence. The optional local model may select only from candidate terms and has budget limits, caching, and error fallback; it does not generate unverified abstract translations or experimental conclusions.

## V0.2.3 · 2026-12-26

Completed the first real cloud search and cross-runner recovery; added three RSS feeds for daily-brief candidates and anonymous repository checks. Calculate news attention from evidence chains and four time windows; keep bibliographic records and abstracts as U.

## V0.2.2 · 2026-12-26

Published the reviewed, independent source-code history and canonical bibliographic-record branch, configured the GitHub Pages workflow, separated deployment permissions, and added online validation. Deployment results are determined by the corresponding run record.

## V0.2.1 · 2026-12-26

Generated the original YanHai webpage, bibliographic filters, bookmarks, matrix, basic daily brief, and RSS. Passed local Chrome checks at seven viewport sizes; fixed the Windows SVG type and narrow-screen layout.

## V0.2.0 · 2026-12-26

Added SQLite transactional migrations, source-location auditing, edition and resource discovery timestamps, topic-split windows and paginated continuation, and PubMed zero-result fallback. For seven-day increments, each group gets at most one additional window per round; historical omissions remain unknown.

## V0.1.1 Engineering Calibration · 2026-12-26

Revised original plan 01; verified its length, line count, hash, and structure. Retained 15 chapters, 4 appendices, and 40 acceptance scenarios; consolidated engineering records and added independent search seeds and a candidate checklist. See [Engineering Supplementary Plan](paper_fathom_plan.md) for verification results, unresolved conflicts, and next-phase recommendations. This revision explicitly adds the existing six-hour new-source observation period to scoring rule 1.1, with compatibility for 1.0. Added checks for duplicate tag names, abbreviated citations, empty terms, dual reviews, weight keys, time windows, and numeric boundaries. Search and classification strategies are unchanged. Paper counts under old tags are interim statistics and do not indicate recommendations or verified publications.

### Historical Batch Review

Read-only inspection of `data/runs/20261226T132902372154Z/`. Compared against the original SHA-256 manifest; used matched_topics in papers.json to count search attribution and reran the rules on titles and abstracts. “Needs abstract” in the table is the number no longer matching that topic when abstracts are removed; this does not establish false inclusion. The final column gives boundary examples spot-checked against bibliographic records and available abstracts, citing arXiv, DOI, or item name. No full texts were reviewed, and no independent human annotation was performed.

| Search topic | Papers | E1 | E0 | Needs abstract | Truncated groups | Examples and assessment |
|---|---:|---:|---:|---:|---:|---|
| Computer vision | 30 | 30 | 0 | 20 | 3 | 2612.38976: The main task is choice prediction; the vision benchmark is background from prior validation, so it may be off-topic |
| Vision foundation models | 46 | 34 | 12 | 21 | 3 | 10.5753/se4as.2026.32449 discusses agile management; “vision” means outlook, and its co-occurrence with “foundation model” caused a false inclusion |
| Multimodal large language models | 48 | 37 | 11 | 24 | 3 | 10.1016/j.biortech.2026.135678 concerns anaerobic digestion prediction and genuinely uses multimodal methods; its relevance to vision needs verification |
| World models | 45 | 37 | 8 | 10 | 3 | 10.7554/elife.109757 discusses prefrontal planning; its role should be reviewed. T09’s sole match is a general handbook, mentioning medicine and world modeling in separate sections |
| 3D medical vision-language | 20 | 15 | 5 | 4 | 1 | 2612.03972 includes both a text-only baseline and CT analysis; it should not be excluded solely because the title says “text-only” |
| Medical segmentation | 38 | 32 | 6 | 5 | 3 | 10.1016/j.neunet.2026.109877 uses segmentation for downstream validation; the main subject is noisy-label loss |
| Remote sensing foundation models | 29 | 18 | 11 | 8 | 2 | 2607.29192 studies few-shot remote-sensing classification and relies on a foundation model; it should not automatically be labeled as proposing a new base model |
| Hyperspectral classification | 39 | 34 | 5 | 4 | 3 | 2611.13612 is an Earth embedding study; hyperspectral classification is one of several experiments |
| Visual token compression | 25 | 16 | 9 | 6 | 2 | 2612.27335 is a comprehensive compression survey; token compression is only a subtopic |
| Self-supervised visual learning | 36 | 26 | 10 | 17 | 2 | 2611.32672 studies few-shot adaptation and uses self-supervised representations; that does not mean it proposes a self-supervised training method |

350 papers belong to one search topic, and 3 papers each belong to two, for a total of 356 assignments. Replaying the final merged text across the full corpus yields 147 additional phrase-match relationships, which must not be added to source search counts. T01–T12 return 44, 44, 60, 50, 15, 34, 12, 21, 1, 32, 41, and 1 papers, respectively. A03 has 50 papers; the World Models query has 45. CollaSpace focuses on medical segmentation, with remote sensing used only for transfer testing. In LADS, “clip” means a video segment and triggers a false identification of the CLIP name. We recommend retaining the candidates, adding labels for primary focus, downstream experiments, and background mentions, and then making recommendations.

**Evidence grading.** All 276 papers with non-empty abstracts are E1. All 77 papers without abstracts are E0: 76 are from Crossref only, and 1 is from PubMed only. All 353 papers are U, and all have a blank publication status. The 163 arXiv identifiers do not prove formal publication; 3 also have DOIs and still require verification version by version. The historical data and this round’s classification replay agree, but this does not allow us to infer accuracy.

### Merge and Coverage Audit

There are 9 more retained items than papers: 362 minus 353. Item-by-item review found only 361 retained observations, with paired evidence for 8 groups. Historical statistics should distinguish the following four categories.

| Relationship | Count | Verification basis |
|---|---:|---|
| Same arXiv record across queries | 2 | 2612.31022v1 and 2612.40796v1 each appear in two queries |
| arXiv and HF | 4 | Same after removing version suffixes: 2612.41332, 2612.41084, 2612.41052, 2612.39464 |
| Crossref and PubMed | 2 | Same DOIs: 10.1038/s41594-026-01943-z, 10.1109/tnnls.2026.3655587 |
| Query localization only | 1 | Zero-based audits[17]; the two Crossref hyperspectral-classification pages returned 16 items in total, excluded 7 by type, and retained 9, with 8 retained observations. Identical observations are collapsed; without page row numbers, duplicate counts, or original responses, it is impossible to determine the ninth item’s DOI or whether the pages overlapped |

All 25 truncated groups are academic searches with explicit total counts. arXiv has 9 groups fetching 144 items, with a combined source count of 8,926. Crossref has 10 groups fetching 160 items, with a combined count of 1,977,413. PubMed has 6 groups fetching 96 items, with a combined count of 3,354. The per-group limit is 16 items; source-specific ranking and topic overlap affect the sample. Source totals include irrelevant and duplicate items and are not used to calculate recall. The shared HF candidate pool of 84 items is not counted repeatedly by topic, and RSS does not guarantee a complete history.

**PubMed zero results.** All three historical searches returned HTTP 200, with a source total of 0. To investigate why, 6 additional ESearch count requests were made on 2026-12-26, with retmax set to 0 and the same publication date range, 2025-12-27 to 2026-12-26. No papers were fetched or added to the database. The original phrases combined with Title/Abstract all returned quotedphrasesnotfound. The following comparisons still restrict each group to Title/Abstract, use quotation marks, and join groups with AND.

| Original phrase | Original count | Split comparison | Comparison count |
|---|---:|---|---:|
| 3D medical vision language | 0 | 3D + medical + vision language | 28 |
| remote sensing foundation model | 0 | remote sensing + foundation model | 14 |
| visual token compression | 0 | visual + token + compression | 9 |

The comparison supports the conclusion that the original search is overly sensitive to phrase wording; it does not imply that all results would be relevant under relaxed conditions. The historical responses also did not preserve the phrase warnings from that time. We recommend deciding whether to add a labeled fallback query only after manual sampling.

### Research News Review

22 distinct URLs and 22 distinct normalized titles. HF Blog accounts for 19 items (86.4%), all with titles only. The 3 Microsoft Research items all have summaries. These are two distribution channels, not 22 independent sources. Four items have topic labels, all involving vision, including Molmo 3, Diffusers.js, Granite Docling V2, and LTX-2.5. The remaining 18 have no topic labels and include robotics control and conference news warranting further review, as well as peripheral content such as speech and table models; they should not all be deemed false positives. Phonon’s multilingual support and small-model release should be distinguished from developments in the same series and reposts. Granite Switch and Docling share a brand but are different products. There is no event-level ground truth, so the number of independent events was not calculated.

This round added four rule tests and six historical-batch regression tests. The original directory and a migrated copy in a newly created isolated environment both passed 34 tests. When baseline files are absent, historical tests are explicitly skipped; this does not mean they passed. The database and existing snapshots were read-only and contain 356 papers and 22 news items, respectively. Each of the final batch’s 375 stored objects matches the corresponding record in the two databases. The SHA-256 hashes of the main database, snapshots, and two batch manifests remained unchanged before and after review.

The engineering supplement draft’s original 8,670 bytes are preserved at the beginning of the file. Verified 22 engineering statuses, 13 roadmap milestones, 7 main navigation items, and 4 footer entries; 14 local document links are valid. The planned chapters, appendices, and acceptance scenarios await verification against the originals.

## V0.1.0 · 2026-12-26

Completed an independent Python CLI and two types of output. Added four real paper sources, two official RSS feeds, pagination and rate limiting, initial filtering, multiple labels, stable IDs, first-seen recording in SQLite, source auditing, a checksum manifest, and a snapshot-restore drill. Fixed the issue where arXiv full-field searches could match only subject classifications, then recollected with searches limited to titles or abstracts. No third-party runtime dependencies.

### Local Acceptance Results

Interim evidence describes only this environment and sampling date. Quality thresholds and human annotations from the original plan were not provided, so full-corpus recall or model judgment accuracy cannot be inferred.

| Layer | Check | Result |
|---|---|---|
| Static | Read five rule files; validate cross-references, time windows, source types, rate limits, evaluation thresholds, and evidence thresholds | Passed |
| Offline | Parsing, pagination, backoff, missing fields, same-name different works, cross-source identifiers, time zones, conflicts, World Models disambiguation, repeated execution, output failure, corrupted manifests | 24 passed |
| Online | As of 2026-12-26: three search sources over 365 days, HF trending over 3 days, and two blog RSS feeds over 30 days. Each search topic has a pagination limit | See table below |
| End-to-end | Six-source collection → local candidate filtering → conservative identifier merging → SQLite → batch JSON, Markdown, and SHA-256 | Passed |
| Portability | Recreated an environment with no third-party dependencies at a new path containing Chinese characters and spaces, checked the database and files, and reran the offline suite | Passed |
| Not run | Website, scheduled tasks, models, cloud services, formal paper scoring, user subscriptions | Future version or separate authorization required |

### Live Sampling Record

Final batch: `data/runs/20261226T132902372154Z/`. Query window: 2025-12-27 to 2026-12-26; HF covers the last three days, and RSS the last thirty days. The 33 search groups and subscription reads made 74 HTTP requests in total, all returning 200. 25 groups reached the pagination budget and were truncated. PubMed returned zero for the three exact phrases on 3D medical vision-language, remote-sensing foundation models, and visual token compression. The results describe only this round of searches.

| Source | Records actually returned or within the window | Rules retained |
|---|---:|---:|
| arXiv | 156 | 156 |
| Crossref | 160 | 104 |
| PubMed | 102 | 89 |
| HF Daily Papers | 84 | 13 |
| Microsoft Research | 3 | 3 |
| HF Blog | 31 | 19 |

Of 502 bibliographic records, 362 passed initial screening; 9 were merged by identifier and 0 were quarantined, for a total of 353 papers. Six papers had multiple sources: 4 overlapped between arXiv and HF, and 2 between Crossref and PubMed. The 193 DOIs, 163 arXiv IDs, and 89 PMIDs were each unique. There were 77 E0 papers and 276 E1 papers; all were U. There were 206 general candidates, 75 medical, and 73 remote sensing; field tags may overlap. Of 34 news items within the window, 22 were retained, with 0 merged by link. Content categories were research advances 16, conference news 1, special-topic updates 2, and open source and releases 3. Event aggregation has not yet been performed.

| Topic | Returned (including shared pool) | Initial screening | Unique within topic |
|---|---:|---:|---:|
| Computer Vision | 132 | 30 | 30 |
| Vision Foundation Models | 132 | 46 | 46 |
| Multimodal Large Language Models | 132 | 50 | 48 |
| World Models | 132 | 47 | 45 |
| 3D Medical Vision-Language Models | 112 | 20 | 20 |
| Medical Image Segmentation | 132 | 39 | 38 |
| Remote Sensing Foundation Models | 116 | 29 | 29 |
| Hyperspectral Image Classification | 132 | 41 | 39 |
| Visual Token Compression | 116 | 25 | 25 |
| Self-Supervised Visual Learning | 122 | 36 | 36 |

The HF candidate pool was screened independently for each topic, and topic results overlap. Original request conditions, representative items, and empty results for each topic were retained in the local batch. The first full-field query returned 338 papers; the rerun and first batch shared 335 papers and 22 news items, with IDs and first-added times matching across all 357 items. The two runs totaled 356 papers and 22 news items. Practiced recovery of 378 items using the SQLite backup interface, verifying SHA-256, integrity, foreign keys, and counts. The batch, database, snapshot, and environment were not committed. No off-disk disaster recovery was performed.

**Boundaries and next steps**　Delivery covers metadata collection and basic classification only. The missing appendix from the original plan has not been checked; terminology can be used for initial screening but cannot establish actual relevance, peer-review status, or research quality. Next, V0.2.0 will extend version relationships, persistent source indexing, backfilling, status tracking, a news event model, and recovery across interruptions.

## V0.0.2 · 2026-12-26

Established five rules, field and versioning contracts, ten-topic matching, independent scoring, and event design. Fixed real-world modeling being incorrectly included under World Models. All 5 offline tests passed, covering cross-domain cases, keywords, abbreviations, invalid references, and evidence thresholds. The initial vocabulary came from the startup instructions and independent additions; it has not yet undergone human quality evaluation. Next, validate public data collection.

## V0.0.1 · 2026-12-26

Checked three sites and public repositories, recording source code, tests, workflows, and online feature boundaries. Catalogued seven main entry points, four auxiliary entry points, news, daily reports, the research matrix, lightweight architecture, and licensing boundaries. Checked citations, differences from the plan and baseline, paths, and sensitive-feature patterns. Did not run third-party code or submit content outside the site. The original plan remains to be supplemented; next, establish verifiable rules.

## V0.0.0 · 2026-12-26

Set up an independent main, local governance conventions, ignore rules, and a rollback point. Checked directories, empty files, the staging list, paths, and credential patterns. The initial two files were both zero bytes; retained the empty planning file. The original plan and Appendix remain to be added; there is no program yet. Next, inspect the three sites and log this round of additions.
