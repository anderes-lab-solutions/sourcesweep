# Changelog

## 1.6.4 (unreleased)

Phones. The report and the web app were built for a laptop screen; these changes make them readable on a phone without changing the desktop layout.

HTML report:
- **The asset and test table fits a phone.** Below 600px wide it already turned into one card per row, but kept its 980px desktop width, so labels overlapped values and text ran off the screen. It now fits the screen.
- **Phones show 25 sources at a time** with a *Show more* button, instead of every source at once (a 300-source report was about 80,000px tall on a phone). Filters, search and sorting still cover every source, and a citation link still jumps to its source, loading it if it isn't shown yet. Laptops and printing still show the full list.
- **A jump bar on narrow screens.** Below 1000px wide, where the side menu was hidden, the page menu becomes a row of section links that stays at the top while you scroll.
- **Citation links are easier to tap** on touch screens: each [S#] link has a larger tap area, with no change to how it looks.
- The example reports in `docs/` are re-rendered with the new template (same sources).

Web app:
- **The app opens with no profiles.** Starting the app on an empty or missing profiles folder crashed with `st.session_state has no attribute "profile"`, and so did deleting the last profile. It now opens on *New profile* with a note on where profiles go, and the folder is created when it can be.
- **The sidebar closes after you pick a page** on a phone, instead of staying open over the page.
- **Profile, Run now and Save page sit in one row** on a phone instead of three full-width buttons.
- **Tables turn into labelled cards on a phone:** the key assets table, the by-asset table and the source list no longer scroll sideways, and the source list shows the whole title.
- **Run history keeps its labels on a phone.** Each run is a card with Type, Sources, Directly relevant and Context labelled, instead of a column of unlabelled numbers under the stacked headings.
- **Save page** files have narrower margins on a phone.
- Streamlit's *Deploy* button is hidden (`toolbarMode = "minimal"` in `.streamlit/config.toml`).

## 1.6.3 (2026-12-11)

Fixes from the first diagnostics scan on 1.6.0.

Trials:
- **Eligibility quotes catch more criteria.** A criteria line was quoted only when it named a whole keyword, so "p16-positive" or "p16 immunohistochemical staining" wasn't quoted for a profile searching "p16 IHC". Lines that name a keyword are still quoted first; up to the limit of three, the pack and report now also quote lines that name a keyword's core term: the gene, marker or code inside a multi-word keyword (p16 in "p16 IHC", HER2 in "HER2-low breast cancer", CDK2 in "CDK2 inhibitor"). Method words such as IHC, PCR and DNA never count as core terms, and "p16" never matches "p160". Quotes only: which sources a scan keeps and how they are matched are unchanged.

FDA device records:
- **A hint when FDA finds nothing.** When no FDA record in the window names the profile's keywords (or `fda_keywords`), the FDA source status says so and lists FDA's own device names that come close: the names on 510(k), De Novo and PMA records, at any date, that contain every word of a keyword (for example "Kit, Dna Detection, Human Papillomavirus" for "HPV DNA"). They are suggestions for `fda_keywords`; nothing is added to the profile.

Master asset and test tables:
- **One test or asset under two names is one row.** A row is matched to the master table when one name is given as the other's alias, so "NavDx (TTMV-HPV DNA)" and "TTMV-HPV DNA" no longer make two rows, a renamed test isn't flagged as new, and the by-asset table groups them, listing the other names under the first. Hyphens and spaces in names count as the same. Two rows that only share a bracketed name, such as a company, stay apart. The briefing prompt also asks for a listed test or asset to keep its listed name when a source uses another.
- **Diagnostics profiles say "tests", not "programs":** the master table file ("Master test table: 12 tests from 3 runs, most established status first"), the app's notes under the tables and the Save page.

Web app:
- **One-off scans can look back a year** (365 days, up from 120). The default is still 60 days.
- **Profiles are listed under Profiles in the sidebar.** The Profiles button that did nothing and the separate Watchlist heading are gone: One-off scan and Run history sit at the top, then every profile under one Profiles heading, then New profile.
- **Delete a profile you made.** Profiles created in the app (saved, or kept for the session where the app can't save files) get a *Delete profile* button under *Profile*, which asks before removing the profile and its saved runs. Profiles the app started with are locked: on the public demo the examples show a lock icon and can be run but not changed or deleted.
- **Public demo scans can look back a year too** (365 days, up from 60), so someone trying the tool can see a full year of sources. Runs are still capped at 3 per visit and 20 an hour across all visitors.

## 1.6.2 (2026-12-10)

Web app:
- **New profiles show in the sidebar.** Creating a profile now opens it and lists it under Watchlist straight away, so it can be picked up and re-run without retyping it. A name that's already taken gets a `-2` suffix instead of the profile silently not being saved. Where the app can't write files (demo mode or a read-only host), the profile is kept for that browser session, marked with a clock icon, with its `profile.json` one click away under *Profile* (up to 10 per session).
- **Save as profile** on the one-off scan page keeps that scan's name, keywords, scope, restrict terms and lookback as a profile.
- **Progress bar for scans.** One-off scans and *Run now* show a progress bar with the current step: databases searched (for example "Searched 4 of 8 databases"), link checks, AI screening batches and the briefing. The step log is still under the status line, which now says how long the scan took.

## 1.6.1 (2026-12-09)

Web app:
- **A pasted API key stays in its own browser session.** The key a visitor typed in the sidebar was written to the process environment, so on a hosted copy every later visitor's scans ran on it. It is now held for that session only and never written to the environment. The command line and `ANTHROPIC_API_KEY` work as before.
- **Public demo mode.** Setting `SOURCESWEEP_DEMO = "1"` turns a hosted copy into a public demo: profiles are read-only and nothing is saved, the host's `ANTHROPIC_API_KEY` is ignored so visitors bring their own key (keyword scores without one), scans look back at most 60 days, and each session gets 3 runs. All visitors together are capped at 20 runs an hour (`SOURCESWEEP_DEMO_RUNS_PER_HOUR`), which also keeps the public APIs' rate limits safe. A banner tells visitors what the demo does and links to the source.
- **Open in GitHub Codespaces** button in the README: anyone can start their own copy of the app without installing anything.

## 1.6.0 (2026-12-09)

Built for diagnostics and patient-selection work, where the evidence often sits in trial eligibility criteria and FDA device records rather than in papers.

Trials:
- **Eligibility criteria are searched.** The registry's term search skips eligibility criteria, which is where trials say how patients are selected (for example "documented HPV-negative disease"). Each scan now also searches that field for the profile's keywords. When a trial's criteria name a keyword, the source pack and report quote those lines (up to three) under "Eligibility (lines naming a keyword)".

New source, FDA device records (opt in):
- **`"fda": true` in a profile** adds FDA device decisions in the scan window: 510(k) clearances and De Novo grants, PMA approvals, PMA supplements that change the indication or labeling (manufacturing and process notices are left out), and entries on FDA's list of cleared or approved companion diagnostics. They appear as the new source type "FDA device record", with links to each FDA database entry.
- FDA names devices in its own words ("Human Papillomavirus DNA", not "HPV DNA"), so a profile can set **`"fda_keywords"`** to search FDA with different terms. Without it the profile's keywords are used. The restrict text is not applied to FDA records, which rarely name a disease site.
- In the web app, FDA device records is a checkbox under the profile's databases, off by default.
- If the companion diagnostic list page changes layout and no rows can be read, the FDA source reports a failure instead of returning nothing silently.

Diagnostics profiles:
- **`"type": "diagnostics"`** switches the key table to tests: Test, Manufacturer, Method, Regulatory status, Intended use / specimen, Latest evidence. The briefing prompt, report, master table, app overview, Save page and CSV downloads use these columns and the title "Key tests & companies". Drug profiles are unchanged.
- Regulatory statuses sort with the most established first: approved, cleared or De Novo granted; CE-IVD; submitted; lab-developed or CLIA tests; and research use only or in development last.

## 1.5.2 (2026-12-09)

Data fixes:
- **PubMed no longer drops older papers on long lookbacks.** Each search kept only its newest 300 records, so a 4-year baseline whose search found 314 lost its 14 oldest papers without any warning. Searches are now paged through every result. E-utilities stops at 9,999 records per search; if a search reaches that, the PubMed status says so (for example "ok (9999); capped at the newest 9,999 of 12,410 records for one search").
- **Link checks no longer fail on PubMed.** Links were checked 16 at a time, and PubMed answered the burst with errors, so valid papers showed as "couldn't be checked". Checks now run at most 4 at a time per site (2 for PubMed), and any link that couldn't be checked gets one slower second try before it is reported.
- **Conference abstracts follow the profile's restrict text**, as papers and preprints already did. An abstract has to contain it to be kept.

Reports and web app:
- **Links that couldn't be checked are listed.** In the report, the "N couldn't be checked automatically" message opens a list of those sources with their IDs and links, so you can open each one yourself. The app overview and Save page have the same list.
- **Download names sort by profile, type and version:** `<profile>_report_<timestamp>.html`, `<profile>_overview_<timestamp>.html`, and the same pattern for the source pack, briefing and zip. The timestamp is the run's own time (UTC, `YYYY-MM-DD_HHMM`), so the same run always downloads under the same name and a new run is obvious from the name. Downloads from the Recent runs list no longer use the profile's folder name.

## 1.5.1 (2026-12-08)

Web app:
- **Save page**: a button next to Profile and Run now downloads the profile's overview as one self-contained HTML file (tiles, source mix, recent runs, what changed with the AI briefing, key assets and the by-asset table). It opens in any browser without the app, every source ID links to the original, and it prints cleanly. Use it to show a client the latest scan and the master asset table.
- Downloaded files are named after the profile's display name, not its folder.

Conference abstracts:
- A meeting is now searched only while it is live: when the scan runs between the day its abstracts go public and 14 days after the meeting ends (`grace_days` per meeting). The grace period lets a scan every two weeks catch a meeting once. Meeting abstracts are often not indexed in PubMed later, so this is the main chance to pick them up.

## 1.5.0 (2026-12-08)

Conference abstracts:
- New source, `conferences`: abstracts from meeting websites, searched when a meeting's abstracts are public during the scan window. Starts with SABCS 2026 (its public session pages); meetings are listed in `MEETINGS` in scanner.py and added one at a time. Matched abstracts become sources of the new type "Conference abstract", with the meeting, session, presentation number and date, and go through screening and the briefing like any other source.
- When an abstract's journal record (same title) is in the pack, only the journal record is kept.
- Skip it per profile with `"skip_sources": ["conferences"]`.

Keyword matching:
- "Target + drug class" keywords (CDK2 inhibitor, PKMYT1 inhibitor, CDK2 degrader) also match the standard ways papers write them: CDK2i, CDK2/4/6 inhibitor, CDK4/CDK2 degrader, CDK2-selective inhibitor, inhibitor of CDK2, CDK2 inhibition. The target must match exactly (CDK2 never matches CDK20 or CDK12). Variants are used only to match fetched text, never to widen database queries; such matches are labelled "(variant)".
- Keywords match regardless of hyphens or spacing between words (fault injection = fault-injection) and match plurals (CDK2 inhibitors).
- On the existing CCNE1, PI3K, KRAS and Claudin packs, 48 of 53 newly matched sources were scored directly relevant or context. On SABCS 2026, the CCNE1 profile now matches 18 abstracts instead of 13, including the CULMINATE-2 Phase 3 (a CDK2/4/6 inhibitor) and ORION-1.

## 1.4.2 (2026-12-02)

Profile homepage:
- A "What's new since the last scan" AI briefing leads the page: 3-6 cited bullets, most important first (approvals, filings and pivotal readouts; then new competitors, trials and data; then deals and conferences). Sources that are new to the scan but older are labelled as such. The list of new sources and trial changes sits in a dropdown below it.
- Source mix and Recent runs sit above What changed. Recent runs labels Claude-session runs correctly.
- Key assets uses the report's columns (Asset, Company, Mechanism, Stage, Lead trial, Latest result, Last mention), with citations as chips that open the source.
- New by-asset table below it, laid out for slides: one row per asset with its company, code names and most advanced stage, mechanism, every trial and every reported result, each labelled by stage. Copy table pastes a formatted table into PowerPoint, Word, Google Slides or Docs (cells into Excel or Sheets); CSV and Markdown downloads.
- The New tag marks only assets that are new to the table and not already approved. New programs or news for tracked assets, and newly listed approved drugs, are still recorded and cited but not tagged.

Reports:
- The key assets table has fixed column widths with the most room for the latest result, a dark header and row shading, and a Full width button that hides the side menu.
- Briefings open with "What's new since the last scan" when changes are tracked, ahead of the detailed changes table.

Claude skill: the briefing step writes the What's new section when changes are tracked.

## 1.4.1 (2026-12-02)

- With a trial condition set, trials found only by naming a keyword as their intervention are kept when their conditions are a basket (advanced solid tumours, PIK3CA-mutated cancers) or include the profile's condition, and dropped when they name another disease (prostate cancer, vascular malformations, healthy volunteers).

- Profile overview lists every asset in the briefing, not just the top 10, still most advanced stage first. Each row shows its latest result and its most recent source as a source ID (S#) that opens the source; hover shows the title and master list ID.
- Key assets table downloads as CSV with each row's most recent source title, link and master list ID.
- Briefings include a row for every asset the relevant sources name in scope (up to 40, previously 20).

Master asset table:
- Each profile keeps one asset table across runs in `history/assets_master.md` (and `.json`): one row per asset per stage, ranked from the most to the least advanced, with stable A# IDs that cite the master source list (M#).
- Each run adds its new programs and updates the ones it reports on. A row keeps its latest result and source from earlier runs when a routine scan has nothing new on it, and a stage never moves backwards because a run didn't mention it.
- The overview shows the master table with a "New assets from this scan" note and a New tag on rows first seen in the latest run. Most recent source shows as date and M# chip.
- The briefing step is given the current master table, so it reuses the same asset and trial names.
- `sourcesweep master <profile>` rebuilds both master lists from saved reports.

Web app:
- The master source list moved off the overview into its own Source list tab, with type, relevance and text filters and a download.

## 1.4.0 (2026-12-02)

For following a target area over time:
- Key assets: one row per asset per development stage, so an asset with a phase 1/2 and a phase 3 trial is tracked as two programs, each with its lead trial and latest reported result (with n, endpoint, cohort and data cutoff). The profile overview shows the top 10 ranked from the most to the least advanced stage. Briefings made before 1.4 still show, with their "What happened" column as the latest update.
- Master source list: every run adds its sources to `history/sources_master.md` (and `.json`), building one list from the baseline onwards. Each source keeps a stable M# ID, when it was first and last seen, and its latest score. `sourcesweep master <profile>` rebuilds it from saved reports; the overview has a download button.
- Each run saves the profile and run settings it used (keywords, scope, lookback, databases, AI screening, engine version) in run.json.

Web app:
- Profile opens a form to edit the profile (name, keywords, scope, lookback, schedule, restrictions, databases) and save it.
- Run now opens the settings for one run (lookback, databases, AI screening); they don't change the profile and are saved with the run.
- Source mix and Recent runs sit above Key assets, which now spans the page.

Search:
- Drug codes match with or without a hyphen (SNV-4818 and SNV4818), and the databases are queried with both spellings.
- With a trial condition set (e.g. "breast cancer"), trials that name one of your keywords as their intervention are kept whatever condition they list. Early programs often register as solid-tumour basket trials and were dropped before.

Claude skill:
- New step: for directly relevant congress headlines, fetch the press release or poster and record the figures with cohort, dose, cutoff and link.
- Asset table follows the new per-program layout.

## 1.3.1 (2026-11-25)

- Link check: DOI links (most preprints) are checked at doi.org without following the redirect, since preprint and publisher sites often block automated visits; SEC links use the "name email" User-Agent the SEC asks for. On the KLA year review this verified all 94 links that 1.3.0 could not check.
- Reports no longer list "Relevant sources not cited above"; every relevant source is still in the source list. The skill now checks its uncited relevant sources itself before publishing.
- Reports: wide tables fit without sideways scrolling (citation chips wrap; wider main column); the page menu has arrows, bold labels and drops trailing date ranges in parentheses.
- Web app: Run history lists each run with its date, time and time zone, its type (scheduled, Claude session, baseline or year in review) and an Open button on the same row. The profile overview compares the latest scan with the run saved just before it, including a baseline report.

## 1.3.0 (2026-11-25)

Accuracy and coverage, from a line-by-line review of a client briefing against its sources:
- Screening reads the parts of each abstract that matter (sentences naming a keyword, plus results and conclusions) instead of the first 600 characters. Anything scored tangential or off-topic whose text names a keyword is screened again with the whole abstract.
- Screening records each relevant source's evidence type and the limits it states (subgroup-only results, non-significant endpoints, sample size, definitions, model system). The briefing is written from these, and reports show them under each source.
- New writing rules: keep stated qualifiers, label non-clinical evidence, cite every supporting source for a general claim or narrow it, surface contradicting evidence where it bears, don't merge different drugs or definitions, cite a commentary's primary paper.
- Citation check: before a briefing is saved, a second pass reads the full text of every cited source and corrects unsupported claims, dropped qualifiers and overgeneralizations. Its changes are logged in run.json.
- Commentaries and editorials are detected and linked to the paper they discuss.
- Every report lists relevant sources the briefing doesn't cite, so nothing screened as relevant goes unseen.
- The Claude skill follows the same screening and writing rules, including never scoring on a title alone.

App and reports:

- Web app: a profile overview page for each profile, laid out like the report: keywords and schedule, figure cards (sources screened, directly relevant, new since the last run, sources verified), what changed since the last routine scan, the key assets table, source mix and recent runs.
- Web app: dark sidebar with the SourceSweep mark, navigation, a watchlist of profiles, AI screening settings and links to the source code, docs, changelog and issues.
- Profile forms show grey example text in every field; examples are never saved into a profile.
- Every source found is now checked: each link is opened once during the scan and recorded as ok, broken (404/410) or couldn't be checked. Reports say "All 7 databases searched · N of M source links verified" and flag broken links in red; the app's "Sources verified" card counts them. Skip with `scan --no-link-check`.
- The app's subtitle sits under the name in the sidebar instead of at the top of the page.
- New `sourcesweep.overview` module: the overview's numbers, read only from saved run files. One-off runs such as a year in review are listed but not used for routine comparisons.

## 1.2.0 (2026-11-25)

- New report design: navy header with the SourceSweep mark, profile keywords, window and schedule, and a source status line ("All 7 sources verified", or which source wasn't reached with a link to check it directly). A page menu on the left, figure cards, source mix, then the briefing and source list.
- "Ask Claude about these sources": downloads the report's source pack, opens a new Claude chat with a starter prompt (also copied to the clipboard).
- Table export buttons sit beside the table's heading ("Download table (CSV)", "Copy table"); Print / PDF button.
- Web app and report pages use the SourceSweep logo as their browser-tab icon.
- Web app: matching palette, logo and type; the title no longer sits under Streamlit's top bar.
- `render --heading` sets the page heading for special runs (e.g. a year in review); the header shows the scan's real window length.

## 1.1.0 (2026-11-24)

- Screening cache for tracked profiles: sources are always fetched fresh, but AI relevance scores are reused for sources whose text hasn't changed, under unchanged keywords and scope (`history/screening_cache.json`). Only new or changed sources go to the API.
- Quiet runs: when nothing new is relevant and no tracked trial changed, the briefing call is skipped and the report says "No material changes since the last scan".
- `run.json` records `screening_reused` and `briefing_skipped`.
- Update briefings lead with "Changes since last scan", above the state of the field.
- Briefings report and attribute what sources say, with no added interpretation, predictions or recommendations.
- Report tables: only date and ID columns stay on one line; the last column (e.g. "What happened") now wraps.
- CI tests on Python 3.14.

## 1.0.1 (2026-11-25)

- Reports carry a "Made with SourceSweep™" badge linking to this repository, a credit line on printed/PDF pages, and a generator tag.
- New web app: a profiles page (cards with keywords, scope, latest report, run now), report viewer, one-off scans and run history. The app now lives in the package (`sourcesweep.webapp`), so your own repo can host it with a one-line `streamlit_app.py`.
- PyPI publishing through GitHub trusted publishing.

## 1.0.0 (2026-11-24)

First public release of SourceSweep™, under AGPL-3.0-only.

- Seven sources in one scan: ClinicalTrials.gov, EU CTIS, PubMed, Europe PMC preprints, SEC EDGAR full-text search with excerpts, trade press and news.
- Profiles are only the user's keywords, plus an optional scope note, lookback and restrictions.
- One scanner for every way of running it: Claude skill, web app, command line and scheduled GitHub runs.
- Report: briefing with a key assets & companies table (CSV export, automatic "Last mention" column), relevance-filtered source list, run time and window length.
- Relevance screening and briefing through the Anthropic API for unattended runs, with a keyword fallback.
- Trial change tracking between scheduled runs.
- `--no-abstracts` for reports that will be posted publicly.

Development history before this release, under the working name Landscape Watch, is in the author's private repository (started November 2026).
