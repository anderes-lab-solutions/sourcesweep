# Data sources: coverage and terms

Every source is public and keyless, and is queried politely: one request at a time, with retries
and backoff, and with a contact address where the provider asks for one (`SOURCESWEEP_EMAIL`).
Coverage is best-effort. Providers change their APIs and limits without notice. A failing source
is reported in the report header and the rest of the scan continues.

| Source | Endpoint | What is searched | Notes |
|---|---|---|---|
| ClinicalTrials.gov | API v2 `/studies` | All fields, plus condition when `restrict.condition` is set; eligibility criteria searched separately with `AREA[EligibilityCriteria]` | Keeps active trials and any updated in the window. Criteria lines that name a keyword are quoted in the pack (up to three), then lines that name a keyword's core term: p16 in "p16 IHC", HPV in "HPV-negative oropharyngeal". Method words such as IHC, PCR and DNA are never core terms |
| EU CTIS | Public search API on euclinicaltrials.eu | Full-text contains | Date is the last update, so older records appear. Endpoint is undocumented and may change |
| PubMed | NCBI E-utilities `esearch` + `efetch` | Title/abstract, by entry date | NCBI asks for a tool name and email, and limits keyless use to 3 requests a second. An asterisk in a keyword (`HLA-A*02:01`) is read as a wildcard. Results are paged, so long lookbacks keep their oldest papers; E-utilities stops at 9,999 records per search, and the source status says so if a search reaches that |
| Europe PMC | REST search, `SRC:PPR` | Title and abstract of preprints | bioRxiv, medRxiv, Research Square, Preprints.org and others |
| SEC EDGAR | Full-text search (`efts.sec.gov`) | Filing text, per keyword | The SEC requires a User-Agent with contact details and allows up to 10 requests a second. Amendments of the same filing are collapsed |
| Trade press | Google News RSS, `site:` restricted | Article text as indexed by Google News | Default sites: fiercebiotech.com, endpts.com, biospace.com, statnews.com, biopharmadive.com, globenewswire.com, businesswire.com, prnewswire.com. Headlines only, no article text |
| News | Google News RSS | Keyword must appear in the headline | Stories already found as trade press are dropped |
| Conference abstracts | The meeting's own public session pages | Abstract title and text | Only meetings in the engine's meeting list (`MEETINGS` in scanner.py; SABCS 2026 so far) that are live on the scan day: from the day their abstracts go public to 14 days after the meeting ends. About 80 pages are read for SABCS, one at a time. An abstract is dropped when its journal record (same title) is in the pack |

| FDA device records (opt in: `"fda": true`) | openFDA `device/510k` and `device/pma`; FDA's companion diagnostic list page | Device name, summary and approval-order text, by decision date; every column of the CDx list | 510(k) includes De Novo grants. PMA supplements are kept only when they change the indication or labeling. `fda_keywords` replaces the keywords for this source; the restrict text isn't applied. When no record in the window names the keywords, the source status says so and lists FDA's own device names for records that name every word of a keyword at any date (for example "Kit, Dna Detection, Human Papillomavirus"), as suggestions for `fda_keywords`. Nothing is added to the profile. openFDA allows 240 requests a minute without a key |

## Not covered

- **Patents.** No keyless official API. Scraping Google Patents is not allowed.
- **Conference abstracts from other meetings.** Each meeting publishes abstracts differently, so meetings are added one at a time (see `MEETINGS`). For a meeting not on the list, run a targeted web search around its dates.
- **WHO ICTRP.** No public API.
- **Full news articles.** Only headlines and links.

## Content ownership

Abstracts, filings and articles belong to their publishers. The source pack keeps their text so
you can work with it internally. Reports link to the originals. Don't republish source packs. The
`--no-abstracts` option and the public-repo workflow leave abstracts out of anything that is posted
publicly.

## Keyword matching

Keywords match regardless of hyphens or spacing between words (fault injection = fault-injection), drug codes match
with or without their hyphen (SNV-4818 = SNV4818), and a keyword ending in a word also matches its plural. A keyword
shaped "target + drug class" (CDK2 inhibitor, CDK2 degrader) also matches the standard ways papers write it: CDK2i,
CDK2/4/6 inhibitor, CDK2-selective inhibitor, inhibitor of CDK2, CDK2 inhibition. The target must match exactly, so
CDK2 never matches CDK20 or CDK12. These variants are used only to match text already fetched, never to widen a
database query, and sources matched this way are labelled "(variant)".
