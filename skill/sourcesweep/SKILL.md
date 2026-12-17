---
name: "sourcesweep"
description: "Run a SourceSweep competitive landscape scan (also called a landscape scan or Landscape Watch scan) for keyword profiles or ad-hoc keywords: pulls recent US/EU clinical trials, PubMed papers, preprints, SEC filings, trade press and news, screens them for relevance, and publishes a cited HTML report plus a source pack."
---

# SourceSweep™: competitive landscape scan

<!-- Built from https://github.com/anderes-lab-solutions/sourcesweep (v1.6.4). Copyright 2026 Tegan Anderes / Anderes Lab Solutions. GNU AGPL-3.0-only; keep this attribution (see NOTICE). Edit skill/SKILL.template.md and sourcesweep/scanner.py, then run tools/build_skill.py. -->

Targeted pre-scrape for any set of search keywords. A bundled script searches eight public sources
over a lookback window (default 60 days). You then screen every source for relevance, write a
briefing that cites sources as [S#], and publish an HTML report the user can browse and open links from.

Sources:
- **trials**: ClinicalTrials.gov (API v2), active trials plus anything updated in the window
- **eu_trials**: EU Clinical Trials Information System (CTIS) public search; catches EU-only records. Date = last update, so older records appear too
- **pubmed**: NCBI E-utilities, with abstracts
- **preprints**: Europe PMC (bioRxiv, medRxiv, etc.)
- **sec**: SEC EDGAR full-text search (8-K decks and press releases, 10-Q, S-1, S-4, 424B). Pipeline changes, program cuts, IND timing and deal disclosures. The script pulls short excerpts around each keyword mention
- **press**: trade press and wires (Fierce Biotech, Endpoints, BioSpace, STAT, BioPharma Dive, GlobeNewswire, Business Wire, PR Newswire) through a site-restricted Google News search that matches article text, not just titles
- **news**: general Google News, title-matched; items already found by **press** are dropped
- **conferences**: abstracts from meeting websites the script knows (SABCS 2026 so far), only while the meeting is live (abstracts public, up to 14 days after it ends); kept when they match a keyword

Not covered: patents (no keyless official API; Google Patents scraping is off-limits) and meetings the script
cannot read. For those, suggest a targeted web search around meeting dates.

Matching: "target + class" keywords (CDK2 inhibitor) also match CDK2i, CDK2/4/6 inhibitor, CDK2-selective inhibitor
and similar; those sources are labelled "(variant)" in the index. Hyphens and plurals don't matter.

## Keywords come from the user

A scan is driven only by the user's search keywords. **Use the keywords exactly as given. Never add
drugs, assets, synonyms or other terms on your own initiative.** If you think a term is missing, you may
mention it in one line at the end; the user decides.

Optional: the user may keep profiles on their own Landscape Watch page (an artifact with a `profiles`
collection: `{name, keywords: [...], days, context, restrictText, restrictCondition}` and a `scans`
collection). Use it only if the user gives you its link or slug and you can read it.

## Step 1: Get the keywords

- **The request lists keywords** (for example a "Run in Claude" request: "Run a landscape watch scan for the
  <name> profile using exactly these keywords: ..."): use exactly those keywords, plus any lookback, paper
  word, trial condition and scope it states.
- **The user names a profile without keywords**: if they gave a Landscape Watch page link, read the profile
  there with `db_list` (collection `profiles`); otherwise ask for the keywords.

Lookback: the request's value, else the profile's `days`, else 60 (allowed 7–120).

Build the run config (the `email` is the contact NCBI and the SEC require: use the user's email if you know it, otherwise ask once):
```json
{"name": "<profile name>", "slug": "<profile id or a slug of the keywords>",
 "keywords": ["<exactly the user's keywords>"],
 "context": "<profile context, or a one-line scope inferred from the request if none>",
 "restrict": {"text": "<restrictText or omit>", "condition": "<restrictCondition or omit>"},
 "email": "<the user's email>"}
```
Optional keys: `skip_sources` (e.g. `["sec", "press"]`), `press_sites` (replaces the default trade-press domain list).

Show the user the keywords in one short line and proceed.

## Step 2: Set up the script

The script is embedded at the end of this file. Extract it to disk; don't retype it:

```bash
SKILL_MD=$(find / -path '*sourcesweep*' -name SKILL.md 2>/dev/null | head -1)
python3 - "$SKILL_MD" <<'PY'
import re, sys
text = open(sys.argv[1]).read()
code = re.search(r"```python sourcesweep\.py\n(.*?)\n```", text, re.S).group(1)
open("/tmp/sourcesweep.py", "w").write(code)
print("script ready:", len(code.splitlines()), "lines")
PY
```

If `find` returns nothing, write the code block under "Bundled script" to `/tmp/sourcesweep.py` with your file tool, copied exactly.

## Step 3: Check network access

```bash
python3 /tmp/sourcesweep.py check
```

If any source shows BLOCKED, stop and tell the user how to allow it:
- **Pro / Max:** Settings → Capabilities → Create and edit files → turn on **Use the internet while making files**, then **Allowed websites → Manage** and add: `clinicaltrials.gov`, `euclinicaltrials.eu`, `eutils.ncbi.nlm.nih.gov`, `www.ebi.ac.uk`, `news.google.com`, `efts.sec.gov`, `www.sec.gov`. Choosing all sites also works. Then start a new chat.
- **Team / Enterprise:** an admin sets this in Organization settings → Capabilities.
- **Free:** only package managers can be allowed, so the scan can't run.

If only some sources are blocked, offer to run with the ones that work and say clearly which are missing.

## Step 4: Run the scan

Write the config to `/tmp/lw_cfg.json`, then run:
```bash
OUT=/mnt/user-data/outputs; [ -d "$OUT" ] || OUT=$PWD
OUT="$OUT/landscape_<slug>_$(date +%F)"
python3 /tmp/sourcesweep.py scan --config /tmp/lw_cfg.json --days <days> --out "$OUT"
```
It takes 2–5 minutes. The script writes:
- `index.md`: one row per source (ID, type, date, matched keywords, title, sponsor or venue). Types: trial, eu_trial, paper, preprint, sec, press, news
- `sources.md`: the full source pack with abstracts, trial details, filing excerpts and links
- `sources.json`: the same data, machine-readable

If a source shows FAILED in the summary, continue with the rest and mention it in your reply.

## Step 5: Screen for relevance

Read `index.md` first. Then read the abstracts in batches. **Never score a paper, preprint or filing on its title
alone**: a finding about a keyword is often only in the results or conclusions.
```bash
python3 /tmp/sourcesweep.py show --out "$OUT" S3 S7 S12
```
With more than about 80 sources, don't read `sources.md` in one go. Use `show` in batches of about 15.

Score every source against the profile's `context` (or the user's evident scope):
- **3, directly relevant:** about the keywords' subject, its assets or competitors in scope
- **2, relevant context:** mechanism, biomarker, indication, or an adjacent competitor
- **1, tangential:** mentions a keyword in passing
- **0, off-topic**

Judge by the findings and conclusions: a source whose results or conclusions report something about a keyword is at
least 2, even if its main topic is something else. Before writing the scores, re-read in full every source you scored
0 or 1 whose text names a keyword (`grep -il` on `sources.md` helps find them).
Sources marked "Commentary or editorial on [S#]" are not independent evidence: score them, but cite the primary paper.

Type-specific notes:
- **sec**: read the excerpts. 8-K decks and 10-Qs often hold the most decision-relevant facts (dropped trials, IND timing, competitor lists). Boilerplate risk-factor mentions are 1
- **eu_trial**: CTIS status is a numeric code; rely on the last-updated date and title. Flag EU-only trials and ones that differ from the US record
- **press** items marked "(in article text)" have no abstract; judge them by title and company, and don't state facts that aren't in the title

Give each source scored 2 or 3:
- **note**: one sentence on what it adds;
- **type**: clinical trial, observational, preclinical, review, commentary, company statement, registry record or news;
- **limits**: up to 30 words of qualifiers the source itself states that limit its main finding (significant only in a
  subgroup, a non-significant endpoint, small n, the definition or cutoff used, model system, interim data), or "".
Use only facts in the source. Write every score to `$OUT/screening.json`, covering all sources:
```json
{"S1": {"rel": 3, "note": "ASPENOVA confirmatory trial", "type": "registry record", "limits": ""}, "S2": {"rel": 1, "note": ""}}
```

### Step 5b: Fetch congress and poster figures
News and trade-press items have titles only, so congress results (ASCO, ESMO, SABCS and others) arrive as headlines.
For each such item scored 3, and for SEC exhibits whose excerpt cuts off a data slide, look up the figures if you have
web search or fetch:
- Read the company's press release or poster PDF first (company sites, newswire copies), then the meeting abstract.
- Record only the figures the page states, with the data cutoff, cohort, dose and n, in that source's `note` and
  `limits`, and add the page's URL to the note (`... (figures: <url>)`).
- When two sources give different figures for the same drug, check whether the cohort, dose or cutoff differs before
  calling it a conflict, and say which is which.
- Never fill in a number the page doesn't give, and don't copy abstract text. If the page won't load, leave the item
  title-only and say so in the briefing.

## Step 6: Write the briefing

Report what the sources say and attribute it ("the registry lists...", "the company reported..."). Don't add your own
scientific interpretation, predictions, rankings of assets or strategic recommendations: the reader draws the conclusions.

Rules for every claim:
- Keep the qualifiers from **limits**: a subgroup-only result, a non-significant endpoint, the sample size, the
  definition or cutoff. Leave a finding out rather than state it without the qualifier that changes it.
- Say what kind of evidence it is when it isn't a clinical result (preclinical, observational, review, company statement).
- A general claim ("companies", "studies") cites every source in the pack that supports it, or is narrowed to what it cites.
- When sources complicate or contradict a statement, say so in the same place; when findings point in opposite
  directions, give the condition that separates them if a source states it, otherwise say they disagree.
- Cite a commentary's primary paper, not the commentary, for findings.
- Don't merge different drugs, mechanisms, combinations or definitions into one claim. A source may be cited in more than one section.

**Check before publishing.** Re-read the full text (`show`) of every source the briefing cites and correct any claim
that is unsupported, drops a stated qualifier, rests a general claim on one source, or merges different things.
Then list the sources you scored 2 or 3 but did not cite, and add any that belong in the briefing.

Create `briefing.md` in `$OUT`:

```
# <profile name>: Landscape briefing
Window: <start> to <end> · <N> sources screened (<n3> directly relevant, <n2> context)
Source status: <any failures>

## What's new since the last scan
(Only when changes are tracked.) 3–6 bullets, most important first: approvals, filings and pivotal readouts; then
new competitors, trials and data; then deals, financings and conferences. One or two sentences each, cited [S#].
If a source is new to the scan but older (e.g. a trial registered earlier), say so.
## State of the field
2–3 short paragraphs, max 250 words, every claim cited [S#].
## Key assets & companies
| Asset | Company | Mechanism | Stage | Lead trial | Latest result | Last mention |
|---|---|---|---|---|---|---|
| <asset> | <company> | <mechanism> [S#] | <stage> [S#] | <trial name / registry ID> [S#] | <latest result with n, endpoint, cutoff> [S#] | |
## Biology & biomarker signals
3–5 bullets [S#]

## Screened sources
| ID | Type | Rel. | Matched | Title | Note |
(all 3s, then 2s; then one line: "<k> tangential/off-topic sources: S.., S..")
```

Key assets & companies is a table with a row for every asset the relevant sources name in scope (at most 40 rows), with every source for that row cited in it:
- One row per asset per development stage: an asset with a phase 1/2 trial and a phase 3 trial gets two rows, each with its own stage and trial. Order rows from the most to the least advanced stage.
- **Stage**, as the sources state it: Approved, Filed, Phase 3, Phase 2/3, Phase 2, Phase 1/2, Phase 1, Preclinical or Not stated.
- **Lead trial**: the trial's name and/or registry ID for that stage, or "Not stated".
- **Latest result**: the most recent reported result for that trial, with its qualifiers (n, endpoint, cohort, data cutoff, interim or final). If none is reported, the latest development for the program (start, approval, filing, deal) and "no results reported yet".
- Leave **Last mention** empty: `render` fills it with the date and ID of the newest source the row cites. Write "Not stated" where the sources don't give a mechanism or stage. Don't add a follow-up questions section.

For a diagnostics profile (`"type": "diagnostics"`), title the section `## Key tests & companies` and use these columns instead:
`| Test | Manufacturer | Method | Regulatory status | Intended use / specimen | Latest evidence | Last mention |`
- One row per test per intended use, most established status first.
- **Regulatory status**, as the sources state it and for which use: FDA approved (PMA), FDA cleared (510(k)), De Novo granted, Submitted, CE-IVD, Lab-developed test (LDT), Research use only, In development or Not stated.
- **Latest evidence**: the most recent performance result (sensitivity, specificity, concordance, n, reference standard, cohort) or regulatory step.

Cite as `[S1]` or `[S1, S36]`; ranges like `[S40–S48]` also work. Rules: cite only sources in the pack.
Never add results, numbers or drug facts that aren't in them. If the evidence on a point is thin, say so.

## Step 7: Publish the report and record the scan

1. Render the HTML report (run timestamp and window length in days, briefing with clickable citations and the assets table with Download CSV / Copy CSV, relevance chart, filterable source list, links open in new tabs). Rendering also fills the assets table's Last mention column in `briefing.md`:
   ```bash
   python3 /tmp/sourcesweep.py render --out "$OUT" --title "<Profile name> scan <YYYY-MM-DD>"   # add --hub <their Landscape Watch page URL> if they have one
   ```
2. Publish `$OUT/report.html` as a new artifact (title `<Profile name> scan <YYYY-MM-DD>`, icon `report`) if this session can publish artifacts, and give it the `downloads` capability so Download CSV works; otherwise send `report.html` as a file (it opens in any browser). If a report for the same profile and date was already published in this conversation, republish that artifact instead.
3. Only if the user has their own Landscape Watch page and can edit it: record the scan there with `db_write` (`set` on `scans/<profile-id>-<YYYY-MM-DD>` with `profile`, `profileName`, `date`, `ranAt` = `generated_at` from `sources.json`, `days`, `window`, `total`, `direct` (count of 3s), `context` (count of 2s), `url`, `artifactSlug`).
4. Share `briefing.md` and `sources.md` as files too. In chat give:
   - the counts per source type, and any source that failed
   - 3–5 headline findings with [S#] citations
   - a note that `sources.md` can be added to a Claude Project as project knowledge for ongoing questions

Summarize abstracts in your own words; don't paste them in full into chat. They belong to their publishers.

## Follow-up questions

Answer from the scan. Find the right sources by `grep -i "<term>" "$OUT/index.md"`, then read them with `show`. Cite [S#].
- If the pack doesn't cover something, say so and offer to rerun with added keywords (only the ones the user approves) or a different window.
- To narrow to one indication, rerun with `restrict` rather than filtering by eye.
- New keywords mean a new scan. Keep the earlier output folder, because its [S#] IDs only apply to that run.

## Bundled script
```python sourcesweep.py
#!/usr/bin/env python3
"""SourceSweep: US + EU trials, PubMed, preprints, conference abstracts, SEC filings, trade press and news
for a set of search keywords. Standard library only, so the same file runs inside a Claude skill.

Copyright (C) 2026 Tegan Anderes / Anderes Lab Solutions.
Licensed under the GNU Affero General Public License v3.0 only (AGPL-3.0-only); see LICENSE and NOTICE.
https://github.com/anderes-lab-solutions/sourcesweep

  python3 sourcesweep.py check
  python3 sourcesweep.py scan --config cfg.json --days 60 --out DIR
  python3 sourcesweep.py show --out DIR S3 S12
  python3 sourcesweep.py render --out DIR [--hub https://claude.ai/...]   # writes DIR/report.html
"""
import argparse, html, json, re, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import os
from pathlib import Path

__version__ = "1.6.4"
UA_NAME = "sourcesweep"
REPO_URL = "https://github.com/anderes-lab-solutions/sourcesweep"


def contact(cfg):
    """Contact address sent to NCBI and SEC, which ask API users to identify themselves."""
    return cfg.get("email") or os.environ.get("SOURCESWEEP_EMAIL") or "contact@example.com"

HOSTS = {"trials": "https://clinicaltrials.gov/api/v2/studies?pageSize=1",
         "pubmed": "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi?retmode=json",
         "preprints": "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=test&format=json&pageSize=1",
         "news": "https://news.google.com/rss/search?q=test",
         "eu_trials": "https://euclinicaltrials.eu/ctis-public-api/search",
         "sec": "https://efts.sec.gov/LATEST/search-index?q=%22CDK2%22",
         "conferences": "https://sabcs.org/robots.txt",
         "fda": "https://api.fda.gov/device/510k.json?limit=1"}
PRESS_SITES = ["fiercebiotech.com", "endpts.com", "biospace.com", "statnews.com", "biopharmadive.com",
               "globenewswire.com", "businesswire.com", "prnewswire.com"]
ACTIVE = {"RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ENROLLING_BY_INVITATION"}
TAG = re.compile(r"<[^>]+>")


def get(url, params=None, data=None, timeout=60, json_body=None, ua=f"{UA_NAME}/{__version__}"):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    headers = {"User-Agent": ua}
    if json_body is not None:
        body = json.dumps(json_body).encode(); headers["Content-Type"] = "application/json"
    else:
        body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            code = getattr(e, "code", None)
            if attempt == 2 or (code and code < 500 and code != 429):
                raise
            time.sleep(3 * (attempt + 1))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def check_link(url, ua, timeout=12, contact_ua=""):
    """'ok' if the source's link opens, 'broken' if the site says it is gone (404/410), else 'unchecked'
    (the site blocked the check, timed out or needs a sign-in: that says nothing about the source).
    DOI links are checked at doi.org without following the redirect, because publisher and preprint sites
    often block automated visits: a registered DOI answers with a redirect, an unknown one with 404.
    SEC links are sent with the "name email" User-Agent the SEC asks automated clients to use."""
    if not str(url).startswith("https://"):
        return "unchecked"
    host = urllib.parse.urlparse(url).netloc.lower()
    if host in ("doi.org", "dx.doi.org"):
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": ua})
        try:
            urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout)
            return "ok"
        except urllib.error.HTTPError as e:
            return "ok" if e.code in (301, 302, 303, 307, 308) else "broken" if e.code in (404, 410) else "unchecked"
        except Exception:
            return "unchecked"
    if host.endswith("sec.gov") and contact_ua:
        ua = contact_ua
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": ua, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if method == "GET":
                    r.read(1)
                return "ok"
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return "broken"
            if method == "GET" or e.code not in (403, 405, 400, 429, 501):
                return "unchecked"
        except Exception:
            return "unchecked"
    return "unchecked"


HOST_LIMIT = 4                                   # parallel link checks per site
HOST_LIMITS = {"pubmed.ncbi.nlm.nih.gov": 2}     # sites that throttle bursts of automated visits
LINK_RETRY_PAUSE = 3.0                           # seconds before the second, slower try


def verify_links(items, cfg=None, log=None, workers=16, check=None, retry_pause=None):
    """Open every source's link once and record the result on the item as item["link"]. Returns the counts.
    Checks run in parallel but at most a few at a time per site, because some sites (PubMed) answer a burst
    of visits with errors; links that could not be checked get one slower second try before being reported."""
    from concurrent.futures import ThreadPoolExecutor
    import threading
    ua = f"{UA_NAME}/{__version__} ({REPO_URL}; {contact(cfg or {})})"
    contact_ua = f"{UA_NAME} {contact(cfg or {})}"
    check = check or (lambda u: check_link(u, ua, contact_ua=contact_ua))
    urls = sorted({i["url"] for i in items if i.get("url")})
    host = lambda u: urllib.parse.urlparse(u).netloc.lower()
    gates = {h: threading.Semaphore(HOST_LIMITS.get(h, HOST_LIMIT)) for h in {host(u) for u in urls}}

    def gated(u):
        with gates[host(u)]:
            return check(u)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = dict(zip(urls, ex.map(gated, urls)))
    again = [u for u in urls if res[u] == "unchecked"]
    if again:
        time.sleep(LINK_RETRY_PAUSE if retry_pause is None else retry_pause)
        with ThreadPoolExecutor(max_workers=2) as ex:
            res.update(zip(again, ex.map(check, again)))
    for i in items:
        i["link"] = res.get(i.get("url"), "unchecked")
    counts = {k: sum(1 for i in items if i["link"] == k) for k in ("ok", "broken", "unchecked")}
    if log:
        log(f"links: {counts['ok']} ok, {counts['broken']} broken, {counts['unchecked']} could not be checked"
            + (f" ({len(again)} retried)" if again else ""))
    return counts


def normalize_keywords(cfg):
    """A profile is a flat keyword list. Older profiles with targets/drugs/mechanisms are merged into it."""
    out = []
    for k in (cfg.get("keywords") or []) + (cfg.get("targets") or []) + (cfg.get("drugs") or []) + (cfg.get("mechanisms") or []):
        k = str(k).strip()
        if k and k.lower() not in {x.lower() for x in out}:
            out.append(k)
    return out


_CODE = re.compile(r"^([A-Za-z]{1,8})-?(\d{2,6}[A-Za-z]?)$")


def variants(term):
    """Drug-code spellings with and without the hyphen: SNV-4818 <-> SNV4818. Other terms are left alone."""
    m = _CODE.match(term.strip())
    if not m:
        return [term]
    a, b = m.groups()
    return [term] + [v for v in (f"{a}-{b}", f"{a}{b}") if v.lower() != term.strip().lower()]


def search_terms(keywords):
    """The profile's keywords plus the other spelling of any drug code, for the database queries."""
    out = []
    for k in keywords:
        for v in variants(k):
            if v.lower() not in {x.lower() for x in out}:
                out.append(v)
    return out


def _words(term):
    """A multi-word keyword with any hyphen or spacing between its words: fault injection = fault-injection."""
    return r"[-\s]+".join(re.escape(w) for w in re.split(r"[-\s]+", term.strip()) if w)


def kw_pattern(term):
    """Regex for a keyword that ignores a hyphen or space between a code's letters and digits (SNV-4818 = SNV4818)
    and between words (fault injection = fault-injection), and accepts a plural on the last word."""
    m = _CODE.match(term.strip())
    body = re.escape(m.group(1)) + r"[-\s]?" + re.escape(m.group(2)) if m else _words(term)
    if not m and re.search(r"[a-z]$", term.strip()) and not term.strip().endswith("s"):
        body += "s?"
    return r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"


# "<target> <drug class>" keywords, e.g. CDK2 inhibitor, PKMYT1 inhibitor, CDK2 degrader.
_TARGET_CLASS = re.compile(r"^([A-Z][A-Za-z0-9]*\d[A-Za-z0-9]*|[A-Z]{2,}[A-Z0-9]*)\s+(inhibitor|degrader|antagonist|agonist)s?$")


def variant_pattern(term):
    """Other standard spellings of a "<target> <class>" keyword, or None for any other keyword. The target must
    match exactly (CDK2 never matches CDK20 or CDK12). Accepted: CDK2i (inhibitors only), CDK2/4/6 inhibitor,
    CDK4/CDK2 degrader, CDK2-selective inhibitor, CDK2-targeted degrader, inhibitor of CDK2, CDK2 inhibition.
    Used only to match text already fetched, never to widen a database query."""
    m = _TARGET_CLASS.match(term.strip())
    if not m:
        return None
    tgt, cls = re.escape(m.group(1)), m.group(2)
    tok = r"[A-Za-z]*\d+[A-Za-z]?"  # other members of a slash list: 4, 6, CDK4, CDK6
    alts = [rf"(?:{tok}/)+{tgt}(?:/{tok})*[-\s]+{cls}s?", rf"{tgt}(?:/{tok})+[-\s]+{cls}s?",
            rf"{tgt}[-\s](?:selective|specific|targeted|targeting|directed)[-\s]+{cls}s?",
            rf"{cls}s?\s+of\s+{tgt}"]
    if cls == "inhibitor":
        alts += [rf"{tgt}is?", rf"{tgt}[-\s]inhibition"]
    if cls == "degrader":
        alts += [rf"{tgt}[-\s]degradation"]
    return r"(?<![A-Za-z0-9/])(?:" + "|".join(alts) + r")(?![A-Za-z0-9/])"


_GENERIC = re.compile(r"\b(advanced|metastatic|locally|recurrent|refractory|relapsed|unresectable|solid|tumou?rs?|cancers?|neoplasms?|"
                      r"neoplasias?|malignan\w*|carcinomas?|adult|participants?|patients?|with|or|and|in|other|selected|unspecified|"
                      r"mutated|mutant|mutations?|altered|alterations?|positive|harbou?ring|genetic|changes?|precision|medicine)\b", re.I)


def basket_or_in_scope(conditions, cond, keywords):
    """For a trial found by its intervention alone: keep it if a condition names the profile's condition (its first
    word, e.g. "breast") or every condition is generic (advanced solid tumours, PIK3CA-mutated cancers), not another
    disease such as prostate cancer or vascular malformations."""
    first = (cond or "").split()[0].lower() if cond else ""
    if first and any(first in c.lower() for c in conditions):
        return True
    if not conditions:
        return False
    for c in conditions:
        rest = _GENERIC.sub(" ", c)
        for k in keywords:
            rest = re.sub(kw_pattern(k), " ", rest, flags=re.I)
        if re.sub(r"[\W_]+", "", rest):
            return False
    return True


def q(t):
    return f'"{t}"' if re.search(r"[\s\-/+]", t) else t


def txt(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def clean(s):
    return re.sub(r"\s+", " ", TAG.sub(" ", s or "")).strip()


# ------------------------------------------------------------------ sources

def trials(cfg, start):
    cond = cfg.get("restrict", {}).get("condition")
    kw = cfg["keywords"]
    queries = [{"query.term": " OR ".join(q(x) for x in kw[i:i + 5]), **({"query.cond": cond} if cond else {})}
               for i in range(0, len(kw), 5)]
    # The registry's term search skips eligibility criteria, where trials say how patients are selected (e.g. "documented
    # HPV-negative disease"), so search that field on its own too.
    queries += [{"query.term": "AREA[EligibilityCriteria](" + " OR ".join(q(x) for x in kw[i:i + 5]) + ")",
                 **({"query.cond": cond} if cond else {})} for i in range(0, len(kw), 5)]
    if cond:
        # A trial that names a keyword as its intervention is kept whatever its condition field says: early programs
        # often register as solid-tumour basket trials, and the condition filter would drop them.
        queries += [{"query.intr": " OR ".join(q(x) for x in kw[i:i + 5]), "_intr": True} for i in range(0, len(kw), 5)]
    out = {}
    for params in queries:
        intr_only = params.pop("_intr", False)
        token = None
        while True:
            p = {**params, "pageSize": 100, "format": "json", **({"pageToken": token} if token else {})}
            data = json.loads(get("https://clinicaltrials.gov/api/v2/studies", p))
            for s in data.get("studies", []):
                ps = s.get("protocolSection", {})
                st, ident, des = ps.get("statusModule", {}), ps.get("identificationModule", {}), ps.get("designModule", {})
                nct, updated = ident.get("nctId"), st.get("lastUpdatePostDateStruct", {}).get("date", "")
                if not nct or not (st.get("overallStatus") in ACTIVE or updated >= start):
                    continue
                names = [i.get("name", "") for i in ps.get("armsInterventionsModule", {}).get("interventions", []) or []]
                conds = ps.get("conditionsModule", {}).get("conditions", []) or []
                if intr_only and (nct in out or not any(re.search(kw_pattern(k), n, re.I) for k in kw for n in names)
                                  or not basket_or_in_scope(conds, cond, kw)):
                    continue
                out[nct] = {
                    "kind": "trial", "id": nct, "url": f"https://clinicaltrials.gov/study/{nct}",
                    "title": ident.get("briefTitle", nct), "date": updated,
                    "venue": ps.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", ""),
                    "abstract": (ps.get("descriptionModule", {}).get("briefSummary") or "").strip(),
                    "status": st.get("overallStatus", ""), "phases": des.get("phases", []) or [],
                    "enrollment": des.get("enrollmentInfo", {}).get("count"),
                    "start": st.get("startDateStruct", {}).get("date", ""),
                    "primary_completion": st.get("primaryCompletionDateStruct", {}).get("date", ""),
                    "conditions": ps.get("conditionsModule", {}).get("conditions", []) or [],
                    "interventions": [f"{i.get('type', '')}: {i.get('name', '')}" for i in
                                      ps.get("armsInterventionsModule", {}).get("interventions", []) or []],
                    "endpoints": [o.get("measure", "") for o in ps.get("outcomesModule", {}).get("primaryOutcomes", []) or []],
                    "eligibility": (ps.get("eligibilityModule", {}).get("eligibilityCriteria") or "").strip()[:6000],
                }
            token = data.get("nextPageToken")
            if not token:
                break
    return list(out.values())


PUBMED_PAGE = 1000
PUBMED_MAX = 9999  # E-utilities esearch returns at most the first 9,999 records of a search


def pubmed_ids(base, term, days, email, notes=None, page=PUBMED_PAGE, limit=PUBMED_MAX, fetch=None):
    """Every PMID for one search, paged so a long lookback keeps its oldest papers. If the search has more records
    than E-utilities will page through, keep the newest `limit` and add a line to `notes` so the report says so."""
    fetch = fetch or (lambda params: json.loads(get(f"{base}/esearch.fcgi", params)))
    ids, start, count = [], 0, None
    while True:
        r = fetch({"db": "pubmed", "term": term, "reldate": days, "datetype": "edat", "retstart": start,
                   "retmax": min(page, limit - start), "retmode": "json", "tool": UA_NAME, "email": email})["esearchresult"]
        count = int(r.get("count", 0)) if count is None else count
        got = r.get("idlist", [])
        ids += got
        start += len(got)
        time.sleep(0.4)
        if not got or start >= min(count, limit):
            break
    if count > limit and notes is not None:
        notes.append(f"capped at the newest {limit:,} of {count:,} records for one search")
    return ids


def pubmed(cfg, days, notes=None):
    base, email = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils", contact(cfg)
    text = cfg.get("restrict", {}).get("text")
    kw = cfg["keywords"]
    queries = ["(" + " OR ".join(f"{q(x)}[tiab]" for x in kw[i:i + 8]) + ")" + (f" AND {q(text)}[tiab]" if text else "")
               for i in range(0, len(kw), 8)]
    ids, seen = [], set()
    for term in queries:
        for pmid in pubmed_ids(base, term, days, email, notes=notes):
            if pmid not in seen:
                seen.add(pmid); ids.append(pmid)
    papers = []
    for i in range(0, len(ids), 100):
        root = ET.fromstring(get(f"{base}/efetch.fcgi", data={"db": "pubmed", "id": ",".join(ids[i:i + 100]),
                                                              "retmode": "xml", "tool": UA_NAME, "email": email}))
        for art in root.iter("PubmedArticle"):
            mc = art.find("MedlineCitation"); a = mc.find("Article"); pmid = txt(mc.find("PMID"))
            abstract = "\n".join((f"{ab.get('Label')}: " if ab.get("Label") else "") + txt(ab) for ab in a.findall("Abstract/AbstractText"))
            au = a.findall("AuthorList/Author")
            first = (txt(au[0].find("LastName")) + " " + txt(au[0].find("Initials"))).strip() if au else ""
            pd = a.find("Journal/JournalIssue/PubDate")
            doi = next((txt(x) for x in art.findall("PubmedData/ArticleIdList/ArticleId") if x.get("IdType") == "doi"), "")
            papers.append({"kind": "paper", "id": pmid, "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                           "title": txt(a.find("ArticleTitle")).rstrip("."), "abstract": abstract,
                           "authors": first + (" et al." if len(au) > 1 else ""), "doi": doi,
                           "venue": txt(a.find("Journal/ISOAbbreviation")) or txt(a.find("Journal/Title")),
                           "date": " ".join(x for x in (txt(pd.find("Year")), txt(pd.find("Month"))) if x) if pd is not None else "",
                           "types": [txt(x) for x in a.findall("PublicationTypeList/PublicationType") if txt(x) != "Journal Article"]})
        time.sleep(0.4)
    return papers


def preprints(cfg, start, end):
    terms = cfg["keywords"]
    query = "(" + " OR ".join(f'TITLE:"{x}" OR ABSTRACT:"{x}"' for x in terms) + ")"
    if cfg.get("restrict", {}).get("text"):
        t = cfg["restrict"]["text"]; query += f' AND (TITLE:"{t}" OR ABSTRACT:"{t}")'
    query += f" AND SRC:PPR AND FIRST_PDATE:[{start} TO {end}]"
    out, cursor = [], "*"
    while len(out) < 300:
        d = json.loads(get("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                           {"query": query, "format": "json", "resultType": "core", "pageSize": 100, "cursorMark": cursor}))
        res = d.get("resultList", {}).get("result", [])
        for r in res:
            doi, names = r.get("doi", ""), [n for n in r.get("authorString", "").rstrip(".").split(", ") if n]
            out.append({"kind": "preprint", "id": r.get("id", ""), "title": clean(r.get("title", "")).rstrip("."),
                        "abstract": clean(r.get("abstractText", "")), "doi": doi, "date": r.get("firstPublicationDate", ""),
                        "venue": (r.get("bookOrReportDetails") or {}).get("publisher", "Preprint"),
                        "authors": (names[0] + (" et al." if len(names) > 1 else "")) if names else "",
                        "url": f"https://doi.org/{doi}" if doi else f"https://europepmc.org/article/PPR/{r.get('id', '')}"})
        nxt = d.get("nextCursorMark")
        if not res or not nxt or nxt == cursor:
            break
        cursor = nxt
    return out


def news(cfg, days):
    terms = cfg["keywords"]
    kws = [k.lower() for k in terms]
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    items, seen = [], set()
    for i in range(0, len(terms), 5):
        qs = " OR ".join(f'"{x}"' for x in terms[i:i + 5])
        if cfg.get("restrict", {}).get("text"):
            qs = f'({qs}) {cfg["restrict"]["text"]}'
        root = ET.fromstring(get("https://news.google.com/rss/search", {"q": qs, "hl": "en-US", "gl": "US", "ceid": "US:en"}))
        for it in root.iter("item"):
            title = clean(txt(it.find("title")))
            if kws and not any(k in title.lower() for k in kws):
                continue
            try:
                when = parsedate_to_datetime(txt(it.find("pubDate")))
            except (TypeError, ValueError):
                when = None
            if when and when < cutoff:
                continue
            key = news_key(title)
            if key in seen:
                continue
            seen.add(key)
            items.append({"kind": "news", "id": txt(it.find("link")), "url": txt(it.find("link")), "title": title,
                          "venue": txt(it.find("source")), "date": when.strftime("%Y-%m-%d") if when else "", "abstract": ""})
    return items


def eu_trials(cfg, start):
    """EU Clinical Trials Information System (CTIS) public search. Returns every hit; date = last update."""
    terms = cfg["keywords"]
    out, page = [], 1
    while page <= 5:
        d = json.loads(get("https://euclinicaltrials.eu/ctis-public-api/search", json_body={
            "pagination": {"page": page, "size": 100}, "sort": {"property": "decisionDate", "direction": "DESC"},
            "searchCriteria": {"containAny": ", ".join(terms)}}))
        for t in d.get("data", []):
            dmy = lambda s: "-".join(reversed(s.split("/"))) if s and s.count("/") == 2 else (s or "")
            ct = t.get("ctNumber", "")
            out.append({"kind": "eu_trial", "id": ct, "title": clean(t.get("ctTitle", ct)),
                        "url": f"https://euclinicaltrials.eu/search-for-clinical-trials/?lang=en&EUCT={ct}",
                        "date": dmy(t.get("lastUpdated")), "venue": t.get("sponsor", ""),
                        "abstract": clean(t.get("endPoint") or t.get("primaryEndPoint") or ""),
                        "phase": t.get("trialPhase", ""), "decision": dmy(t.get("decisionDateOverall")),
                        "start": dmy(t.get("startDateEU")), "countries": t.get("trialCountries", []) or [],
                        "conditions": [clean(t.get("conditions", ""))], "interventions": [clean(t.get("product") or "")],
                        "status_code": t.get("ctStatus")})
        if not d.get("pagination", {}).get("nextPage"):
            break
        page += 1
    return out


def sec_filings(cfg, start, end):
    """SEC EDGAR full-text search: 8-K, 10-Q, 10-K, S-1 etc. that mention any profile term in the window."""
    ua = f"{UA_NAME} {contact(cfg)}"
    hits = {}
    for term in cfg["keywords"]:
        frm = 0
        while frm < 300:
            d = json.loads(get("https://efts.sec.gov/LATEST/search-index", {
                "q": f'"{term}"', "dateRange": "custom", "startdt": start, "enddt": end, "from": frm}, ua=ua))
            batch = d.get("hits", {}).get("hits", [])
            for h in batch:
                src = h["_source"]; adsh, _, fname = h["_id"].partition(":")
                cik = (src.get("ciks") or ["0"])[0]
                company = re.sub(r"\s+\(CIK.*$", "", (src.get("display_names") or ["?"])[0]).strip()
                company = re.sub(r"\s+", " ", company)
                it = hits.setdefault(h["_id"], {
                    "kind": "sec", "id": h["_id"], "date": src.get("file_date", ""), "venue": company,
                    "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/{fname}",
                    "title": f"{company}: {src.get('form', '')} {src.get('file_description') or src.get('file_type') or ''}".strip(),
                    "form": src.get("form", ""), "terms": []})
                if term not in it["terms"]:
                    it["terms"].append(term)
            frm += len(batch)
            if len(batch) < 100 or frm >= d.get("hits", {}).get("total", {}).get("value", 0):
                break
            time.sleep(0.2)
        time.sleep(0.2)
    latest = {}  # collapse repeat amendments/exhibits of the same company + form, keeping the newest
    for it in sorted(hits.values(), key=lambda x: x["date"], reverse=True):
        desc = re.sub(r"\bNO\.?\s*\d+\b", "", it["title"].split(":", 1)[-1], flags=re.I).split()
        k = (it["venue"], it["form"].replace("/A", ""), desc[-1].upper() if desc else "")
        if k in latest:
            latest[k]["terms"] = sorted(set(latest[k]["terms"]) | set(it["terms"]))
            latest[k].setdefault("also", []).append(it["date"])
        else:
            latest[k] = it
    for it in latest.values():
        terms = it.pop("terms")
        it["abstract"] = "Filing text mentions: " + ", ".join(terms)
        try:  # pull short excerpts around the first mentions so the filing can be screened without opening it
            body = clean(re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", get(it["url"], ua=ua, timeout=90).decode("utf-8", "replace")))
            body = body.replace("&#160;", " ").replace("&nbsp;", " ").replace("&amp;", "&").replace("&#8217;", "'")
            snips, spans = [], []
            for t in terms:
                for m in re.finditer(re.escape(t), body, re.I):
                    if len(snips) >= 4 or any(abs(m.start() - x) < 500 for x in spans):
                        continue
                    spans.append(m.start()); snips.append("..." + body[max(0, m.start() - 250): m.end() + 350].strip() + "...")
                    break
            if snips:
                it["abstract"] += "\n" + "\n".join(snips)
        except Exception as e:
            it["abstract"] += f" (excerpt unavailable: {type(e).__name__})"
        time.sleep(0.2)
        if it.get("also"):
            it["abstract"] += f" · {len(it['also'])} earlier similar filing(s) in window: " + ", ".join(sorted(it.pop("also")))
    return list(latest.values())


def trade_press(cfg, days):
    """Trade press and press-release wires via a site-restricted Google News search (article text, not just titles)."""
    terms = cfg["keywords"]
    sites = " OR ".join(f"site:{s}" for s in cfg.get("press_sites") or PRESS_SITES)
    items, seen = [], set()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    for i in range(0, len(terms), 6):
        qs = "(" + " OR ".join(f'"{x}"' for x in terms[i:i + 6]) + f") ({sites}) when:{days}d"
        if cfg.get("restrict", {}).get("text"):
            qs += f' {cfg["restrict"]["text"]}'
        root = ET.fromstring(get("https://news.google.com/rss/search", {"q": qs, "hl": "en-US", "gl": "US", "ceid": "US:en"}))
        for it in root.iter("item"):
            title = clean(txt(it.find("title")))
            key = news_key(title)
            if key in seen:
                continue
            seen.add(key)
            try:
                dt = parsedate_to_datetime(txt(it.find("pubDate")))
            except (TypeError, ValueError):
                dt = None
            if dt is None or dt < cutoff:  # Google ignores when: alongside site: filters, so enforce the window here
                continue
            when = dt.strftime("%Y-%m-%d")
            items.append({"kind": "press", "id": txt(it.find("link")), "url": txt(it.find("link")), "title": title,
                          "venue": txt(it.find("source")), "date": when, "abstract": ""})
        time.sleep(0.5)
    return items


# ------------------------------------------------------------------ conference abstracts

# Meetings whose abstracts are public on their own website before the journal supplement exists. A meeting is
# searched only while it is live: the scan runs between the day its abstracts go public and `grace_days` after the
# meeting ends (default 14, so a scan every two weeks still catches it once). Meeting abstracts are often not
# indexed in PubMed afterwards, so this window is the main chance to pick them up. Add a meeting by giving its
# dates and an adapter that can read its site.
MEETINGS = [
    {"name": "SABCS 2026", "public": "2026-11-23", "start": "2026-12-08", "end": "2026-12-11", "adapter": "sabcs",
     "sitemap": "https://sabcs.org/event-sitemap.xml", "path": "/events/2026/"},
]


def _html_text(h):
    import html as _h
    return _h.unescape(re.sub(r"\s+", " ", TAG.sub(" ", h or ""))).strip()


def sabcs_abstracts(meeting, pages=None, log=None):
    """Every abstract on a SABCS year's session pages (one WordPress page per session, each abstract under a
    presentation number). `pages` maps URL -> HTML, for tests; otherwise the pages are fetched (about 80)."""
    if pages is None:
        smap = get(meeting["sitemap"], ua="Mozilla/5.0 (compatible; " + UA_NAME + ")").decode("utf-8", "ignore")
        urls = sorted(set(u for u in re.findall(r"https://[^\s<\]]+", smap) if meeting["path"] in u))
        pages = {}
        for u in urls:
            try:
                pages[u] = get(u, ua="Mozilla/5.0 (compatible; " + UA_NAME + ")").decode("utf-8", "ignore")
            except Exception as e:
                (log or (lambda m: None))(f"conferences: could not read {u}: {e}")
            time.sleep(0.3)
    out = []
    for url, h in pages.items():
        t = re.search(r"<title>(.*?)</title>", h, re.S)
        session = _html_text(t.group(1)).split(" - ")[0] if t else ""
        d = re.search(r"dates=(\d{4})(\d{2})(\d{2})T", h)
        day = f"{d.group(1)}-{d.group(2)}-{d.group(3)}" if d else meeting["start"]
        for blk in re.split(r'<p class="presentation-number">', h)[1:]:
            num = _html_text(blk.split("</p>", 1)[0]).replace("Presentation number", "").strip()
            ti = re.search(r'<h3 class="session-title">(.*?)</h3>', blk, re.S)
            pres = re.search(r"</h3>\s*<p>(.*?)</p>", blk, re.S)
            body = blk.split('class="accordion-block-panel', 1)[-1] if "accordion-block-panel" in blk else ""
            text = _html_text(re.sub(r"^[^>]*>", "", body))
            out.append({"kind": "abstract", "id": f"{meeting['name']} {num}", "url": url, "title": _html_text(ti.group(1)) if ti else num,
                        "venue": f"{meeting['name']} · {session}", "date": day, "number": num, "meeting": meeting["name"],
                        "authors": _html_text(pres.group(1)) if pres else "", "abstract": text[:6000]})
    return out


ADAPTERS = {"sabcs": sabcs_abstracts}


def live(meeting, scan_day):
    """True when a scan run on `scan_day` falls while the meeting is live: from the day its abstracts go public to
    `grace_days` (default 14) after it ends."""
    last = (date.fromisoformat(meeting["end"]) + timedelta(days=meeting.get("grace_days", 14))).isoformat()
    return meeting["public"] <= scan_day <= last


def conferences(cfg, start, end, log=None, meetings=None, pages=None):
    """Abstracts from meetings in MEETINGS that are live on the scan day (the window's end), kept only when they
    match the profile's keywords (or a spelling variant) and, if the profile has restrict text, contain it. Results carry the meeting name, session and number."""
    out, used = [], []
    need = (cfg.get("restrict") or {}).get("text")
    for m in meetings if meetings is not None else MEETINGS:
        if not live(m, end):
            continue
        used.append(m["name"])
        for a in ADAPTERS[m["adapter"]](m, pages=pages, log=log):
            text = a["title"] + " " + a["abstract"]
            if need and not re.search(kw_pattern(need), text, re.I):
                continue  # same rule as papers and preprints: the restrict word must appear
            found, _ = match_text(cfg, text)
            if found:
                out.append(a)
    if log:
        log(f"conferences: {', '.join(used) or 'no meeting live on the scan day'}")
    return out


FDA_API = "https://api.fda.gov/device"
FDA_CDX = "https://www.fda.gov/medical-devices/in-vitro-diagnostics/list-cleared-or-approved-companion-diagnostic-devices-in-vitro-and-imaging-tools"
FDA_PAGE = "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs"
# PMA supplements are mostly manufacturing notices; keep originals and the ones that change what the device is for.
PMA_KEEP_TYPES = {"", "Panel Track"}
PMA_KEEP_REASON = re.compile(r"^Labeling Change - Indications", re.I)


def _fda_search(endpoint, search, fetch=None, page=100, limit=1000):
    """Every record openFDA returns for one search (404 means no matches)."""
    fetch = fetch or (lambda params: json.loads(get(f"{FDA_API}/{endpoint}.json", params)))
    out, skip = [], 0
    while skip < limit:
        try:
            d = fetch({"search": search, "limit": page, "skip": skip})
        except urllib.error.HTTPError as e:
            if e.code == 404:
                break
            raise
        got = d.get("results", [])
        out += got
        skip += len(got)
        if not got or skip >= int(d.get("meta", {}).get("results", {}).get("total", 0)):
            break
        time.sleep(0.3)
    return out


def _fda_terms(kw, fields):
    return "(" + " OR ".join(f'{f}:"{x.replace(chr(34), "")}"' for x in kw for f in fields) + ")"


def fda_cdx_rows(html_text):
    """Rows of FDA's companion diagnostic list: device, indication, drug, biomarker, details, number and date."""
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html_text, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(cells) < 6:
            continue
        txt_ = [clean(html.unescape(c)) for c in cells]
        link = re.search(r'href="([^"]+)"', cells[-1])
        dates = re.findall(r"\((\d{2})/(\d{2})/(\d{4})\)", cells[-1])
        when = max((f"{y}-{m}-{d}" for m, d, y in dates), default="")
        rows.append({"device": txt_[0], "indication": txt_[1], "drug": txt_[2], "biomarker": txt_[3], "details": txt_[4],
                     "number": re.sub(r"\s*\(\d{2}/\d{2}/\d{4}\)", "", txt_[-1]).strip(), "date": when,
                     "url": link.group(1) if link else FDA_CDX})
    return rows


_FDA_STOP = {"a", "an", "and", "of", "in", "on", "for", "the", "to", "with", "or", "by", "test", "testing", "assay", "kit",
             "positive", "negative", "low", "high", "status", "companion", "diagnostic", "diagnostics"}


def fda_names_near(kw, fetch=None, limit=6, per_keyword=100):
    """FDA's own device names for records that name every word of a keyword, at any date: the classification names on
    510(k) and De Novo records and the generic names on PMA records, most frequent first. A hint for "fda_keywords"
    when the profile's keywords find nothing; nothing is added to the profile."""
    count, shown = {}, {}
    for k in kw[:12]:
        words = [w for w in re.split(r"[^A-Za-z0-9]+", k) if w and w.lower() not in _FDA_STOP]
        if not words:
            continue
        for endpoint, fields in (("510k", ("device_name", "openfda.device_name")),
                                 ("pma", ("trade_name", "generic_name", "openfda.device_name"))):
            search = " AND ".join("(" + " OR ".join(f"{f}:{w}" for f in fields) + ")" for w in words)
            for r in _fda_search(endpoint, search, fetch=fetch, limit=per_keyword):
                n = clean((r.get("openfda") or {}).get("device_name") or r.get("generic_name") or "")
                if n:
                    key = n.lower()
                    count[key] = count.get(key, 0) + 1
                    shown.setdefault(key, n.title() if n.isupper() else n)
    return [shown[k] for k, _ in sorted(count.items(), key=lambda x: (-x[1], x[0]))[:limit]]


def fda_devices(cfg, start, end, log=None, fetch=None, cdx_html=None, notes=None):
    """FDA device records that name a keyword, decided in the window: 510(k) clearances and De Novo grants, PMA
    approvals (originals and supplements that change the indication; manufacturing notices are left out), and
    entries on FDA's companion diagnostic list. Opt in per profile with "fda": true. FDA names devices in its own
    words ("Human Papillomavirus DNA", not "HPV DNA"), so a profile can give "fda_keywords" to search FDA with
    instead of its keywords. The restrict text is not applied: device records rarely name a disease site."""
    kw = normalize_keywords({"keywords": cfg.get("fda_keywords")}) if cfg.get("fda_keywords") else cfg["keywords"]
    when = f"decision_date:[{start} TO {end}]"
    out = []
    for i in range(0, len(kw), 5):
        chunk = kw[i:i + 5]
        for r in _fda_search("510k", f"{_fda_terms(chunk, ('device_name', 'openfda.device_name', 'statement_or_summary'))} AND {when}", fetch=fetch):
            k = r.get("k_number", "")
            denovo = k.startswith("DEN")
            od = r.get("openfda") or {}
            out.append({"kind": "fda", "id": k, "date": r.get("decision_date", ""),
                        "title": f"{r.get('device_name', k)} ({r.get('applicant', '')})".replace(" ()", ""),
                        "venue": "FDA De Novo" if denovo else "FDA 510(k)",
                        "url": f"{FDA_PAGE}/cfpmn/{'denovo' if denovo else 'pmn'}.cfm?ID={k}",
                        "abstract": clean(f"{'De Novo request granted' if r.get('decision_code') == 'DENG' else 'Decision: ' + str(r.get('decision_description') or r.get('decision_code', ''))} "
                                          f"on {r.get('decision_date', '')}. Device type: {od.get('device_name', '')} (product code {r.get('product_code', '')}, "
                                          f"class {od.get('device_class', '?')}, regulation {od.get('regulation_number', '?')}). {r.get('statement_or_summary', '')}")})
        for r in _fda_search("pma", f"{_fda_terms(chunk, ('trade_name', 'generic_name', 'ao_statement'))} AND {when}", fetch=fetch):
            sup = r.get("supplement_number", "")
            if r.get("supplement_type", "") not in PMA_KEEP_TYPES and not PMA_KEEP_REASON.match(r.get("supplement_reason", "")):
                continue
            num = r.get("pma_number", "") + sup
            out.append({"kind": "fda", "id": num, "date": r.get("decision_date", ""),
                        "title": f"{r.get('trade_name', num)} ({r.get('applicant', '')})",
                        "venue": "FDA PMA supplement" if sup else "FDA PMA approval",
                        "url": f"{FDA_PAGE}/cfpma/pma.cfm?id={num}",
                        "abstract": clean(f"{r.get('generic_name', '')}. {('Supplement ' + sup + ': ' + r.get('supplement_reason', '') + '. ') if sup else 'Original approval. '}"
                                          f"Decision {r.get('decision_code', '')} on {r.get('decision_date', '')}. {r.get('ao_statement', '')}")})
    page = cdx_html if cdx_html is not None else get(FDA_CDX).decode("utf-8", "replace")
    rows = fda_cdx_rows(page)
    if not rows:
        raise RuntimeError("FDA companion diagnostic list: no table rows found (the page layout may have changed)")
    for r in rows:
        text = " ".join(r[k] for k in ("device", "indication", "drug", "biomarker", "details"))
        if r["date"] and start <= r["date"] <= end and match_text(dict(cfg, keywords=kw), text)[0]:
            out.append({"kind": "fda", "id": r["number"], "date": r["date"], "venue": "FDA companion diagnostic list",
                        "title": f"{r['device']}: {r['biomarker']} for {r['drug'][:120]}", "url": r["url"],
                        "abstract": f"Companion diagnostic. Indication: {r['indication']}. Therapy: {r['drug']}. "
                                    f"Biomarker: {r['biomarker']}. {r['details']} Approval or clearance {r['number']} ({r['date']})."})
    seen, uniq = set(), []
    for it in out:
        if it["id"] not in seen:
            seen.add(it["id"]); uniq.append(it)
    if log:
        log(f"fda: {len(uniq)} device records ({len(rows)} companion diagnostic list rows read)")
    if not uniq and notes is not None:  # say why nothing came back, and what FDA calls these devices
        head = "no FDA records name these keywords in the window"
        try:
            near = fda_names_near(kw, fetch=fetch)
            notes.append(head + "; " + (f"FDA's device names that come close, to try in fda_keywords: {'; '.join(near)}" if near
                                        else "FDA has no device names close to them at any date"))
        except Exception as e:
            notes.append(f"{head} (FDA's device names couldn't be looked up: {type(e).__name__})")
    return uniq


def drop_published_abstracts(items):
    """When a conference abstract's journal record (paper or preprint with the same title) is also in the pack,
    keep the journal record only."""
    norm = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()
    pub = {norm(i["title"]) for i in items if i["kind"] in ("paper", "preprint")}
    return [i for i in items if not (i["kind"] == "abstract" and norm(i["title"]) in pub)]


def news_key(title):
    return re.sub(r"\W+", " ", re.sub(r"\s+-\s+[^-]+$", "", title).lower()).strip()


# ------------------------------------------------------------------ matching & output

def match_text(cfg, text):
    """(keywords found, keywords found only through a spelling variant) in a piece of text."""
    found, via = [], []
    for t in cfg["keywords"]:
        if re.search(kw_pattern(t), text, re.I):
            found.append(t)
        else:
            v = variant_pattern(t)
            if v and re.search(v, text, re.I):
                found.append(t); via.append(t)
    return found, via


# Words in a multi-word keyword that say how something is measured, not what: never a core term on their own.
_METHOD_WORDS = {"ihc", "pcr", "qpcr", "ddpcr", "dna", "rna", "mrna", "ish", "fish", "ngs", "cdx", "ctdna", "cfdna", "elisa",
                 "rt", "lc", "ms", "ivd", "ldt", "clia", "ffpe", "adc", "car", "bite", "tki", "mab", "nda", "bla", "pma"}


def core_terms(keywords):
    """The distinctive term inside each multi-word keyword (p16 in "p16 immunohistochemistry", HER2 in "HER2-low
    breast cancer", CDK2 in "CDK2 inhibitor"): a gene, marker or code with a digit, or an acronym of 3+ capitals.
    Method words (IHC, PCR, DNA...) don't count. Used only to pick eligibility lines to quote, never to match a source."""
    out = []
    for k in keywords:
        toks = re.split(r"[\s/]+", k.strip())
        if len(toks) < 2 and "-" not in k:
            continue
        for t in toks:
            t = "-".join(x for x in t.split("-") if x and not re.fullmatch(r"[a-z]+", x)).strip("()[],;:.")
            if not t or t.lower() == k.strip().lower() or t.lower() in _METHOD_WORDS:
                continue
            if (re.search(r"\d", t) and re.search(r"[A-Za-z]", t)) or re.fullmatch(r"[A-Z]{3,}(?:-[A-Z]+)*", t):
                if t.lower() not in {x.lower() for x in out}:
                    out.append(t)
    return out


def core_pattern(term):
    """A core term with or without a hyphen or space inside it (PD-L1 = PDL1), followed by anything but a letter
    (HPV16, HER2-low, a plural s) or, for a term ending in a digit, anything but a digit (p16-positive, never p160)."""
    tail = r"(?!\d)" if term[-1].isdigit() else r"s?(?![A-Za-z])"
    return r"(?<![A-Za-z0-9])" + r"[-\s]?".join(re.escape(w) for w in re.split(r"[-\s]+", term) if w) + tail


def eligibility_lines(cfg, criteria, limit=3, width=400):
    """The eligibility criteria lines that name a profile keyword (or a spelling variant), then, up to the limit,
    lines that name a keyword's core term ("p16-positive" for "p16 IHC"), trimmed and in their original order."""
    lines = [re.sub(r"^[\s*•\-\d.)]+", "", x).strip() for x in re.split(r"\n+", criteria or "")]
    lines = [x for x in lines if x]
    pick = [n for n, x in enumerate(lines) if match_text(cfg, x)[0]][:limit]
    cores = [core_pattern(t) for t in core_terms(cfg["keywords"])]
    if cores and len(pick) < limit:
        pick += [n for n, x in enumerate(lines) if n not in pick and any(re.search(c, x, re.I) for c in cores)][:limit - len(pick)]
    return [x if len(x) <= width else x[:width - 1].rstrip() + "…" for x in (lines[n] for n in sorted(pick))]


def matched(cfg, item):
    text = " ".join([item["title"], item.get("abstract", "")] + item.get("conditions", []) + item.get("interventions", [])
                    + [item.get("eligibility", "")])
    if item.get("eligibility"):
        hits = eligibility_lines(cfg, item["eligibility"])
        if hits:
            item["eligibility_hits"] = hits
        else:
            item.pop("eligibility_hits", None)
    found, via = match_text(cfg, text)
    if via:
        item["matched_variant"] = via
    else:
        item.pop("matched_variant", None)
    return found


def label(item):
    fallback = {"trial": "(registry fields)", "eu_trial": "(registry fields)", "press": "(in article text)",
                "fda": "(FDA search terms)"}
    via = set(item.get("matched_variant") or [])
    return ", ".join(f"{k} (variant)" if k in via else k for k in item["matched"]) or fallback.get(item["kind"], "(none in text)")


COMMENT_TYPES = {"Comment", "Editorial", "News", "Letter"}


def link_commentaries(items):
    """Mark commentaries and editorials, and link each to the paper it discusses when that paper is in the pack,
    so a commentary is never counted as independent support for its own primary paper."""
    papers = [i for i in items if i["kind"] in ("paper", "preprint")]
    for c in papers:
        types = set(c.get("types") or [])
        text = c.get("abstract", "")
        if not (types & COMMENT_TYPES or re.match(r"\s*(In this issue|In this edition|Commentary on)", text, re.I)):
            continue
        c["commentary"] = True
        for m in re.finditer(r"\b([A-Z][A-Za-z'\-]+) et al\.?", text):
            name = m.group(1).lower()
            hit = next((p for p in papers if p is not c and not p.get("commentary")
                        and (p.get("authors") or "").lower().startswith(name)
                        and (not c.get("venue") or p.get("venue") == c.get("venue"))), None)
            if hit:
                c["comments_on"] = hit["sid"]
                break


def write(cfg, items, status, start, end, out):
    out.mkdir(parents=True, exist_ok=True)
    kind_order = {"trial": 0, "eu_trial": 1, "paper": 2, "preprint": 3, "abstract": 4, "fda": 5, "sec": 6, "press": 7, "news": 8}
    items.sort(key=lambda i: (kind_order[i["kind"]], -len(i["matched"]), i["title"]))
    for n, it in enumerate(items, 1):
        it["sid"] = f"S{n}"
    link_commentaries(items)
    head = f"{cfg['name']} · {start} to {end}"
    idx = [f"# Index: {head}", f"Source status: {status}", "",
           "| ID | Type | Date | Matched terms | Title | Sponsor/venue |", "|---|---|---|---|---|---|"]
    for i in items:
        extra = (f" [{', '.join(i['phases'])} · {i['status']}]" if i["kind"] == "trial"
                 else f" [{i['phase']}]" if i["kind"] == "eu_trial" else "")
        idx.append(f"| {i['sid']} | {i['kind']} | {i['date']} | {label(i)} | {i['title'].replace('|', '/')}{extra} | {i.get('venue', '')} |")
    (out / "index.md").write_text("\n".join(idx) + "\n")
    L = [f"# Source pack: {cfg['name']}", f"Window: {start} to {end} · generated {date.today()} with SourceSweep ({REPO_URL})", "",
         "## How to use this file",
         "Pre-screened US/EU clinical trials, papers, preprints, conference abstracts, SEC filings, trade press and news with abstracts and links. Answer only from these "
         "sources and cite IDs like [S12]. Abstracts belong to their publishers; follow links for full text.", "",
         "## Scope", cfg.get("context", ""), "", f"## Sources ({len(items)})"]
    for i in items:
        L += ["", f"### [{i['sid']}] {i['title']}",
              f"- Type: {i['kind']}" + "".join(f" · {x}" for x in (i.get("venue"), i.get("date"), i.get("authors")) if x),
              f"- Link: {i['url']}" + (f" · DOI: {i['doi']}" if i.get("doi") else ""), f"- Matched terms: {label(i)}"]
        if i.get("commentary"):
            L.append(f"- Commentary or editorial" + (f" on [{i['comments_on']}]: cite that paper for its findings" if i.get("comments_on") else ""))
        if i["kind"] == "trial":
            L += [f"- Trial: {i['id']} · {', '.join(i['phases']) or 'phase n/a'} · {i['status']} · n={i['enrollment'] or '?'} · "
                  f"start {i['start'] or '?'} · primary completion {i['primary_completion'] or '?'}",
                  f"- Conditions: {'; '.join(i['conditions'])}", f"- Interventions: {'; '.join(i['interventions'])}",
                  f"- Primary endpoints: {'; '.join(i['endpoints'])}"]
            if i.get("eligibility_hits"):
                L += ["- Eligibility (lines naming a keyword or its core term): " + " | ".join(i["eligibility_hits"])]
        if i["kind"] == "eu_trial":
            L += [f"- EU trial: {i['id']} · {i['phase'] or 'phase n/a'} · CTIS status code {i['status_code']} · "
                  f"decision {i['decision'] or '?'} · EU start {i['start'] or '?'} · last updated {i['date'] or '?'}",
                  f"- Countries: {', '.join(i['countries'])}", f"- Conditions: {'; '.join(i['conditions'])}",
                  f"- Product: {'; '.join(i['interventions'])}"]
        if i.get("abstract"):
            L += ["", "> " + i["abstract"].strip().replace("\n", "\n> ")]
    (out / "sources.md").write_text("\n".join(L) + "\n")
    (out / "sources.json").write_text(json.dumps({"config": cfg, "window": [start, end], "status": status,
                                                  "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "items": items}, indent=1))


# ------------------------------------------------------------------ HTML report

def md_inline(s):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    def cite(m):
        ids = re.findall(r"S\d+(?:\s*[–-]\s*S?\d+)?", m.group(1))
        out = []
        for x in ids:
            r = re.match(r"S(\d+)\s*[–-]\s*S?(\d+)", x)
            out += [f"S{n}" for n in range(int(r.group(1)), int(r.group(2)) + 1)] if r else [x]
        return '<span class="cites">' + "".join(f'<a class="cite" href="#{x}" data-s="{x}">{x}</a>' for x in out) + "</span>"
    return re.sub(r"\[(S\d+(?:\s*[–-]\s*S?\d+)?(?:,\s*S\d+(?:\s*[–-]\s*S?\d+)?)*)\]", cite, s)


def table_csv_rows(head, body, urls):
    """Plain rows for CSV export: citations moved to a Sources column, Last mention split into date / source / link."""
    strip = lambda c: re.sub(r"\s*\[(S\d+[^\]]*)\]", "", c).replace("**", "").strip()
    lm = next((n for n, h in enumerate(head) if h.strip().lower() == "last mention"), None)
    cols = [h for n, h in enumerate(head) if n != lm] + ["Sources", "Source links"]
    if lm is not None:
        cols += ["Last mention date", "Last mention source", "Last mention link"]
    out = [cols]
    for r in body:
        r = r + [""] * (len(head) - len(r))
        ids = list(dict.fromkeys(cited_ids(" ".join(c for n, c in enumerate(r) if n != lm))))
        row = [strip(c) for n, c in enumerate(r) if n != lm] + ["; ".join(ids), " ".join(urls.get(i, "") for i in ids).strip()]
        if lm is not None:
            m = re.match(r"\s*(\S+)\s*\[(S\d+)\]", r[lm])
            row += [m.group(1), m.group(2), urls.get(m.group(2), "")] if m else ["", "", ""]
        out.append(row)
    return out


_NOWRAP = {"last mention", "date", "dates", "id"}


def _nw(head, n):
    """Keep short date/ID columns on one line; every other column wraps."""
    return ' class="nw"' if n < len(head) and head[n].strip().lower() in _NOWRAP else ""


_ASSET_W = {"asset": 11, "company": 10, "mechanism": 13, "stage": 10, "lead trial": 18, "latest result": 29,
            "what happened": 29, "last mention": 9, "test": 11, "manufacturer": 10, "method": 13,
            "regulatory status": 11, "intended use / specimen": 17, "intended use": 17, "latest evidence": 29}


def _is_assets(head):
    h = [x.strip().lower() for x in head]
    return bool(h) and ((h[0] == "asset" and "stage" in h) or (h[0] == "test" and "regulatory status" in h))


def _ASSET_COLS(head):
    """Fixed column widths for the key assets table, so the result column gets the room and nothing is squeezed."""
    return "<colgroup>" + "".join(f'<col style="width:{_ASSET_W.get(h.strip().lower(), 10)}%">' for h in head) + "</colgroup>"


def md_to_html(md, urls=None, tables=None):
    """Small Markdown subset for briefings: headings, paragraphs, bullet and numbered lists, bold, [S#] citations.
    Stops at '## Screened sources', which the report shows as its interactive source list instead."""
    html, para, lst, tbl = [], [], None, []
    def flush_table():
        nonlocal tbl
        rows = [r for r in tbl if not all(re.fullmatch(r":?-{2,}:?", c) for c in r if c)]
        if rows:
            head, body = rows[0], rows[1:]
            if tables is not None:
                tables.append(table_csv_rows(head, body, urls or {}))
                n = len(tables) - 1
                html.append(f'<div class="tbar"><button type="button" class="tbtn" data-csv="{n}">Download table (CSV)</button>'
                            f'<button type="button" class="tbtn" data-copycsv="{n}">Copy table</button>'
                            + ('<button type="button" class="tbtn" data-wide aria-pressed="false">Full width</button>' if _is_assets(head) else "")
                            + '</div>')
            cls, cols = ("stack assets", _ASSET_COLS(head)) if _is_assets(head) else ("stack", "")
            html.append(f'<div class="scroll"><table class="{cls}">{cols}<thead><tr>' + "".join(f"<th>{md_inline(h)}</th>" for h in head) +
                        "</tr></thead><tbody>" + "".join("<tr>" + "".join(
                            f'<td data-l="{md_inline(head[n]) if n < len(head) else ""}"{_nw(head, n)}>{md_inline(c)}</td>' for n, c in enumerate(r)) + "</tr>" for r in body) +
                        "</tbody></table></div>")
        tbl = []
    def flush():
        nonlocal para, lst
        if tbl:
            flush_table()
        if para:
            html.append("<p>" + md_inline(" ".join(para)) + "</p>"); para = []
        if lst:
            html.append(f"</{lst}>"); lst = None
    for line in md.splitlines():
        t = line.strip()
        if re.match(r"^#{1,3}\s+screened sources", t, re.I):
            break
        if not t:
            flush(); continue
        h = re.match(r"^(#{1,3})\s+(.*)", t)
        if h:
            flush()
            if len(h.group(1)) > 1:
                html.append(f"<h{len(h.group(1)) + 1}>{md_inline(h.group(2))}</h{len(h.group(1)) + 1}>")
            continue
        b = re.match(r"^([-*]|\d+\.)\s+(.*)", t)
        if b:
            kind = "ol" if b.group(1)[0].isdigit() else "ul"
            if para:
                html.append("<p>" + md_inline(" ".join(para)) + "</p>"); para = []
            if lst != kind:
                if lst:
                    html.append(f"</{lst}>")
                html.append(f"<{kind}>"); lst = kind
            html.append("<li>" + md_inline(b.group(2)) + "</li>"); continue
        if t.startswith("|"):
            if lst or para:
                flush()
            tbl.append([c.strip() for c in t.strip("|").split("|")]); continue
        if tbl:
            flush_table()
        if re.match(r"^(window|source status):", t, re.I):
            continue
        if lst:
            html.append(f"</{lst}>"); lst = None
        para.append(t)
    flush()
    return "\n".join(html)


def screening_from_briefing(md):
    """Fallback when screening.json is missing: read ID / Rel. / Note from the briefing's screened-sources table."""
    scr, cols = {}, None
    for line in md.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cols is None and "ID" in cells:
            cols = {c.lower().rstrip("."): n for n, c in enumerate(cells)}; continue
        if cols and re.match(r"^S\d+$", cells[0]):
            rel = cells[cols["rel"]] if "rel" in cols and cols["rel"] < len(cells) else ""
            note = cells[cols["note"]] if "note" in cols and cols["note"] < len(cells) else ""
            scr[cells[0]] = {"rel": int(rel) if rel.isdigit() else None, "note": note}
    return scr


def norm_date(d):
    """'2026-11-20' stays; '2026 Nov' becomes '2026-11'; '2026' stays. Sorts as text."""
    d = (d or "").strip()
    m = re.match(r"^(\d{4})\s+([A-Za-z]{3})", d)
    if m:
        mon = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
        return f"{m.group(1)}-{mon.index(m.group(2).lower()) + 1:02d}" if m.group(2).lower() in mon else m.group(1)
    return d[:10]


def cited_ids(text):
    out = []
    for grp in re.findall(r"\[(S\d+(?:\s*[–-]\s*S?\d+)?(?:,\s*S\d+(?:\s*[–-]\s*S?\d+)?)*)\]", text):
        for x in re.findall(r"S\d+(?:\s*[–-]\s*S?\d+)?", grp):
            r = re.match(r"S(\d+)\s*[–-]\s*S?(\d+)", x)
            out += [f"S{n}" for n in range(int(r.group(1)), int(r.group(2)) + 1)] if r else [x]
    return out


def fill_last_mention(md, items):
    """In any briefing table with a 'Last mention' column, write the date and ID of the newest source the row cites."""
    dates = {i["sid"]: norm_date(i.get("date", "")) for i in items}
    lines, col = md.splitlines(), None
    for n, line in enumerate(lines):
        t = line.strip()
        if not t.startswith("|"):
            col = None; continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if col is None:
            low = [c.lower() for c in cells]
            col = low.index("last mention") if "last mention" in low else -1
            continue
        if col < 0 or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        ids = [x for x in cited_ids(" ".join(c for k, c in enumerate(cells) if k != col)) if dates.get(x)]
        if ids:
            best = max(ids, key=lambda x: (dates[x], -int(x[1:])))
            while len(cells) <= col:
                cells.append("")
            cells[col] = f"{dates[best]} [{best}]"
            lines[n] = "| " + " | ".join(cells) + " |"
    return "\n".join(lines) + ("\n" if md.endswith("\n") else "")


def add_not_cited(brief, items, scr):
    """Make sure the report lists relevant sources the briefing does not cite, whichever way the briefing was written."""
    if not brief or not scr or "Relevant sources not cited" in brief or "No material changes since the last scan" in brief:
        return brief
    cut = brief.find("## Screened sources")
    story = brief if cut < 0 else brief[:cut]
    cited = set(re.findall(r"S\d+", story))
    missed = [i for i in items if (scr.get(i["sid"]) or {}).get("rel", 0) >= 2 and i["sid"] not in cited]
    if not missed:
        return brief
    missed.sort(key=lambda i: (-scr[i["sid"]]["rel"], int(i["sid"][1:])))
    sec = ["## Relevant sources not cited above",
           f"{len(missed)} sources were screened as relevant but the briefing does not cite them. They are in the source list "
           "below; check them before relying on the briefing alone.", ""]
    sec += [f"- [{i['sid']}] {i['title'][:110]}" + (f": {scr[i['sid']]['note']}" if scr[i["sid"]].get("note") else "") for i in missed[:40]]
    if len(missed) > 40:
        sec += ["", f"{len(missed) - 40} more: " + ", ".join(i["sid"] for i in missed[40:])]
    block = "\n".join(sec) + "\n\n"
    return story.rstrip() + "\n\n" + block + (brief[cut:] if cut >= 0 else "")


def render(out, hub="", title="", abstracts=True, heading=""):
    """Write out/report.html. abstracts=False leaves publisher abstracts out, e.g. for a page posted publicly.
    heading replaces the profile name as the page heading, e.g. for a one-off year in review."""
    data = json.loads((out / "sources.json").read_text())
    cfg, items = data["config"], data["items"]
    cfg["keywords"] = normalize_keywords(cfg)
    for i in items:  # scans made before profiles became flat keyword lists stored matches by group
        if isinstance(i.get("matched"), dict):
            i["matched"] = [t for g in ("targets", "drugs", "mechanisms") for t in i["matched"].get(g, [])]
    if not any("commentary" in i for i in items):
        link_commentaries(items)
    brief = (out / "briefing.md").read_text() if (out / "briefing.md").exists() else ""
    if brief:
        filled = fill_last_mention(brief, items)
        if filled != brief:
            (out / "briefing.md").write_text(filled); brief = filled
    scr = json.loads((out / "screening.json").read_text()) if (out / "screening.json").exists() else screening_from_briefing(brief)
    rows = []
    for i in items:
        sc = scr.get(i["sid"], {})
        rel = sc.get("rel")
        meta = ""
        if i["kind"] == "trial":
            meta = f"{i['id']} · {', '.join(i['phases']) or 'phase n/a'} · {i['status'].replace('_', ' ').lower()} · n={i['enrollment'] or '?'}"
        elif i["kind"] == "eu_trial":
            meta = f"{i['id']} · {i['phase']}"
        elif i.get("authors"):
            meta = i["authors"]
        rows.append({"s": i["sid"], "k": i["kind"], "d": i.get("date", ""), "t": i["title"], "u": i["url"],
                     "v": i.get("venue", ""), "m": label(i), "r": rel if rel is not None else (0 if scr else None),
                     "n": sc.get("note", ""), "a": (i.get("abstract", "")[:6000] if abstracts else "") + (
                         "\n\nEligibility (lines naming a keyword or its core term): " + " | ".join(i["eligibility_hits"]) if i.get("eligibility_hits") else ""), "x": meta,
                     "l": i.get("link"), "c": (i.get("comments_on") or "yes") if i.get("commentary") else "",
                     "y": sc.get("type", ""), "lim": sc.get("limits", "")})
    payload = {"name": cfg.get("name", "Landscape scan"), "window": data["window"], "status": data["status"],
               "keywords": cfg["keywords"], "hub": hub if hub.startswith("https://") else "", "rows": rows,
               "screened": bool(scr), "generated": date.today().isoformat(), "repo": REPO_URL,
               "ran_at": data.get("generated_at") or datetime.fromtimestamp((out / "sources.json").stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
               "days": (date.fromisoformat(data["window"][1]) - date.fromisoformat(data["window"][0])).days,
               "lookback": cfg.get("days"), "cadence": cfg.get("cadence_days")}
    page = REPORT_HTML.replace("<title>__TITLE__ report</title>", "<title>" + md_inline(title or cfg.get("name", "Landscape scan") + " report") + "</title>")
    page = page.replace("__TITLE__", md_inline(heading or cfg.get("name", "Landscape scan")))
    page = page.replace("__REPO__", REPO_URL).replace("__VERSION__", __version__)
    tables = []
    brief_html = md_to_html(brief, {i["sid"]: i["url"] for i in items}, tables) if brief else "<p class=quiet>No briefing was written for this scan.</p>"
    payload["tables"] = tables
    payload["slug"] = cfg.get("slug") or re.sub(r"[^a-z0-9]+", "-", cfg.get("name", "scan").lower()).strip("-")
    page = page.replace("__BRIEF__", brief_html)
    page = page.replace("__DATA__", json.dumps(payload).replace("<", "\\u003c"))
    (out / "report.html").write_text(page)
    return out / "report.html"


REPORT_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="generator" content="SourceSweep __VERSION__ (__REPO__)">
<title>__TITLE__ report</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20width%3D%22256%22%20height%3D%22256%22%20viewBox%3D%220%200%2026%2026%22%20fill%3D%22none%22%20stroke%3D%22%231F4FD8%22%20stroke-width%3D%222.2%22%20stroke-linecap%3D%22round%22%3E%3Cpath%20d%3D%22M11%2011%20L11%203.5%20A7.5%207.5%200%200%201%2017.5%207.25%20Z%22%20fill%3D%22%231F4FD8%22%20fill-opacity%3D%22.3%22%20stroke%3D%22none%22/%3E%3Ccircle%20cx%3D%2211%22%20cy%3D%2211%22%20r%3D%227.5%22/%3E%3Cpath%20d%3D%22M11%2011%20L11%204.5%22/%3E%3Ccircle%20cx%3D%2211%22%20cy%3D%2211%22%20r%3D%221.3%22%20fill%3D%22%231F4FD8%22%20stroke%3D%22none%22/%3E%3Cpath%20d%3D%22M16.6%2016.6%20L23%2023%22%20stroke-width%3D%222.8%22/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;600&display=swap" rel="stylesheet">
<style>
/* Clean intelligence report: navy header band, white page, one blue accent.
   Header: brand, actions, title, window, profile keywords, source status.
   Body: page menu on the left, then figures, source mix, briefing and the filterable source list. */
:root{color-scheme:light;--bg:#fff;--soft:#F6F7F9;--ink:#111827;--mute:#4B5563;--line:#E5E7EB;--faint:#F1F5F9;--accent:#1F4FD8;--navy:#0F172A;--sky:#7DD3FC}
*{box-sizing:border-box;min-width:0}
html,body{margin:0;background:var(--bg);color:var(--ink)}
body{font:16px/1.6 Inter,system-ui,sans-serif;overflow-x:clip}
a{color:var(--accent)}
.disp{font-family:"Space Grotesk",Inter,sans-serif}
.wrap{max-width:1360px;margin:0 auto;padding:0 28px}
.top{background:var(--navy);color:#E2E8F0;padding:24px 0 28px}
.bar1{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px}
.brand{display:inline-flex;align-items:center;gap:10px;color:#fff;text-decoration:none;font:600 24px/1 "Space Grotesk",Inter,sans-serif;letter-spacing:-.01em}
.brand:hover,.brand:focus-visible{color:var(--sky);outline:none}
.hbtns{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.hbtn{font:500 14px Inter,sans-serif;min-height:40px;padding:0 14px;border-radius:8px;cursor:pointer;display:inline-flex;align-items:center;gap:8px}
.hbtn:focus-visible{outline:2px solid var(--sky);outline-offset:2px}
.ask{border:1px solid var(--sky);background:#0B2540;color:#E0F2FE}
.ask:hover{background:#12355C}
.pr{border:0;background:#fff;color:var(--navy);font-weight:600}
.askwrap{position:relative}
.tip{position:absolute;right:0;top:48px;width:300px;background:#fff;color:var(--ink);border-radius:10px;padding:12px 14px;font-size:13px;line-height:1.5;box-shadow:0 8px 24px rgba(15,23,42,.25);z-index:4;opacity:0;visibility:hidden;transition:opacity .15s}
.askwrap:hover .tip,.askwrap:focus-within .tip{opacity:1;visibility:visible}
h1{font:600 clamp(30px,4vw,40px)/1.1 "Space Grotesk",Inter,sans-serif;letter-spacing:-.01em;margin:0 0 10px;color:#fff;text-wrap:balance}
.sub{color:#CBD5E1;margin:0;font-size:14px}
.kwrow{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:14px 0 0}
.lbl{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#94A3B8;margin-right:4px}
.kw{display:contents;list-style:none}
.kw li{font-size:12px;background:#1E293B;color:#E0F2FE;border:1px solid #334155;border-radius:999px;padding:3px 10px}
.status{margin:12px 0 0;font-size:14px;color:#86EFAC}
.status.bad{color:#FCA5A5;font-weight:500}
.status.bad a{color:#FCA5A5}.status .cite{background:#7F1D1D;color:#FEE2E2}
.status .unchk-btn{font:inherit;color:inherit;background:none;border:0;padding:0;text-decoration:underline;text-underline-offset:2px;cursor:pointer}
.status .unchk-btn:focus-visible{outline:2px solid #86EFAC;outline-offset:2px}
.unchk{margin:10px 0 0;padding:12px 14px;background:rgba(255,255,255,.08);border-radius:8px;font-size:14px;color:#E5E7EB;max-height:320px;overflow:auto}
.unchk p{margin:0 0 8px;color:#CBD5E1}.unchk ol{margin:0;padding-left:20px}.unchk li{margin:4px 0;overflow-wrap:anywhere}
.unchk a{color:#BFDBFE}.unchk .cite{background:#1E3A8A;color:#DBEAFE;margin:0 6px 0 0}
.layout{display:flex;flex-wrap:wrap;gap:32px;align-items:flex-start;padding-top:28px;padding-bottom:56px}
.toc{flex:0 0 160px;max-width:160px;margin-left:-10px;position:sticky;top:16px;display:flex;flex-direction:column;gap:2px;font-size:14px}
.toc .lbl{color:var(--mute);padding:0 10px 8px}
.toc a{padding:7px 10px;border-radius:6px;color:#111827;text-decoration:none;font-weight:600;display:flex;gap:8px;align-items:baseline;line-height:1.35}
.toc a::before{content:"→";color:var(--accent);font-weight:600;flex:none}
.toc a:hover,.toc a:focus-visible{background:#EFF6FF;color:var(--accent);outline:none}
.main{flex:999 1 640px;display:flex;flex-direction:column;gap:36px}
h2,h3{font:600 22px/1.25 "Space Grotesk",Inter,sans-serif;margin:0 0 12px;scroll-margin-top:16px}
h4{font:600 17px/1.3 Inter,sans-serif;margin:20px 0 6px}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(10em,1fr));gap:12px}
.fig{border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.fig span{font-size:12px;color:var(--mute)}
.fig b{display:block;font:600 28px/1.2 "Space Grotesk",Inter,sans-serif}
.card{border:1px solid var(--line);border-radius:10px;padding:18px 20px}
.tape{display:grid;gap:8px}
.tr{display:grid;grid-template-columns:7.5em minmax(0,1fr) 3em;gap:12px;align-items:center;font-size:14px}
.tr button{all:unset;cursor:pointer;color:#374151;border-radius:4px}
.tr button:hover,.tr button:focus-visible{color:var(--accent);outline:2px solid #BFDBFE;outline-offset:2px}
.bar{display:flex;height:12px;border-radius:4px;overflow:hidden;background:var(--faint)}
.bar i{display:block;height:100%}
.r3{background:var(--accent)}.r2{background:#93C5FD}.r1{background:#CBD5E1}.r0{background:#E5E7EB}
.tr .c{text-align:right;font-variant-numeric:tabular-nums;color:var(--mute)}
.key{display:flex;flex-wrap:wrap;gap:14px;margin-top:12px;font-size:13px;color:var(--mute)}
.key i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.brief{display:flex;flex-direction:column}
.brief h3{margin-top:28px}.brief h3:first-child{margin-top:0}
.brief p,.brief li{max-width:72ch}
.brief table{width:100%;border-collapse:collapse;font-size:14px}
.brief th{text-align:left;font-weight:500;color:var(--mute);font-size:12px;background:#F9FAFB;padding:10px 12px;vertical-align:bottom}
.brief td{border-top:1px solid var(--faint);padding:11px 10px;vertical-align:top}
.brief td:first-child{font-weight:600}
.brief td.nw{white-space:nowrap;color:var(--mute)}
.brief table.assets{table-layout:fixed;min-width:980px;font-size:13.5px;line-height:1.45}
.brief table.assets th{background:#1E3A4C;color:#fff;font-size:12.5px;font-weight:600;padding:10px}
.brief table.assets td{padding:10px;overflow-wrap:anywhere}
.brief table.assets tbody tr:nth-child(even){background:#F8FAFC}
.brief table.assets tbody tr:hover{background:#EFF6FF}
.brief table.assets td:nth-child(2),.brief table.assets td:nth-child(3){color:#374151}
body.wide .toc{display:none}body.wide .wrap{max-width:none}body.wide .brief p,body.wide .brief li{max-width:72ch}
.brief td.nw .cites{display:block;margin-top:2px}.brief td.nw .cite{margin-left:0}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:10px;margin:4px 0 10px}
.hrow{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin:28px 0 12px}
.hrow h3{margin:0!important}
.tbar{display:flex;flex-wrap:wrap;gap:8px}
.tbtn{font:500 14px Inter,sans-serif;color:var(--ink);background:#fff;border:1px solid #D1D5DB;border-radius:8px;min-height:40px;padding:0 14px;cursor:pointer}
.tbtn:hover{border-color:var(--mute)}
.tbtn:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--navy);color:#fff;padding:10px 16px;border-radius:8px;font:500 15px Inter,sans-serif;opacity:0;pointer-events:none;transition:opacity .2s;max-width:calc(100% - 32px);z-index:5}
.toast.on{opacity:1}
.brief li{margin:6px 0}
.cites{white-space:nowrap}
.brief td .cites{white-space:normal}.brief td .cite{margin-top:3px}
.cite{display:inline-block;font-size:12px;font-weight:600;text-decoration:none;color:#1E40AF;background:#DBEAFE;border-radius:4px;padding:0 5px;margin-left:3px;line-height:18px}
.cite:hover,.cite:focus-visible{background:var(--accent);color:#fff;outline:none}
.tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 12px}
.tools input{flex:1 1 240px;font:15px Inter,sans-serif;color:var(--ink);background:#fff;border:1px solid #D1D5DB;border-radius:8px;padding:10px 12px;min-height:44px}
.tools input:focus-visible,.chip:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{font:500 13px Inter,sans-serif;color:#374151;background:#fff;border:1px solid #D1D5DB;border-radius:999px;padding:8px 14px;min-height:40px;cursor:pointer}
.chip[aria-pressed=true]{background:var(--navy);color:#fff;border-color:var(--navy)}
select{font:15px Inter,sans-serif;color:var(--ink);background:#fff;border:1px solid #D1D5DB;border-radius:8px;padding:9px 10px;min-height:44px}
.count{color:var(--mute);font-size:14px;margin:12px 0 10px}
#list{border:1px solid var(--line);border-radius:10px}
.src{padding:14px 16px;display:grid;grid-template-columns:7em minmax(0,1fr);gap:4px 14px;scroll-margin-top:20px;border-top:1px solid var(--faint)}
.src:first-child{border-top:0}
.src:target{background:#EFF6FF}
.sid{font:600 14px Inter,sans-serif;color:var(--accent)}
.sid em{display:block;font-style:normal;font-weight:600;font-size:12px;margin-top:4px;padding:2px 8px;border-radius:6px;width:max-content}
.gb{background:#FEE2E2;color:#B91C1C}.g3{background:#DCFCE7;color:#166534}.g2{background:#DBEAFE;color:#1E40AF}.g1,.g0{background:#F3F4F6;color:#374151}
.t{font-weight:500;font-size:16px;text-decoration:none;color:var(--ink);line-height:1.4}
.t:hover,.t:focus-visible{color:var(--accent);text-decoration:underline}
.t::after{content:" ↗";color:var(--mute);font-weight:400}
.meta{color:var(--mute);font-size:13px;margin-top:3px}
.note{margin-top:6px;font-size:15px}
.mt{font-size:13px;color:var(--mute);margin-top:4px}
details{margin-top:6px}
summary{cursor:pointer;color:var(--mute);font-size:14px;min-height:28px}
details p{white-space:pre-wrap;font-size:14px;color:#374151;margin:6px 0 0;overflow-wrap:anywhere}
.quiet{color:var(--mute);padding:14px 16px;margin:0}
footer{color:var(--mute);font-size:13px;border-top:1px solid var(--line);padding-top:14px}
.made{display:inline-flex;align-items:center;gap:6px;margin:0 0 10px;padding:3px 10px;border:1px solid var(--line);border-radius:999px;font-size:12.5px;color:var(--mute);text-decoration:none}
.made b{font-weight:600;color:var(--ink)}
.made:hover,.made:focus-visible{color:var(--ink);border-color:var(--mute)}
.printmark{display:none}
@media print{.made,.hbtns,.toc,.tbar,.tools,.chips{display:none}.top{background:#fff;color:#111}.top h1,.brand{color:#111}.layout{display:block}.printmark{display:block;position:fixed;bottom:0;left:0;right:0;text-align:center;font-size:10px;color:#777;background:#fff;padding:4px 0}}
@media(max-width:1000px){.layout{gap:20px}.toc{flex:1 1 100%;max-width:none;margin:0;position:sticky;top:0;z-index:3;flex-direction:row;gap:4px;overflow-x:auto;scrollbar-width:none;background:rgba(255,255,255,.96);border-bottom:1px solid var(--line);padding:8px 0}.toc::-webkit-scrollbar{display:none}.toc .lbl{display:none}.toc a{flex:none;white-space:nowrap;border:1px solid var(--line);border-radius:999px;padding:6px 12px;font-weight:500;min-height:36px;align-items:center}.toc a::before{display:none}h2,h3,.src{scroll-margin-top:64px}}
@media(pointer:coarse){.cite{position:relative}.cite::after{content:"";position:absolute;inset:-10px -4px}}
.more{display:block;width:100%;font:500 15px Inter,sans-serif;color:var(--accent);background:#fff;border:0;border-top:1px solid var(--faint);border-radius:0 0 10px 10px;min-height:48px;cursor:pointer}
.more:hover,.more:focus-visible{background:#EFF6FF;outline:none}
@media(max-width:600px){.wrap{padding:0 16px}.brief table.assets{min-width:0;table-layout:auto}.stack colgroup{display:none}.brief table.stack tr{padding-inline:12px}.brief table.stack td{padding:3px 0 3px 7.5em;border:0}.hbtn{min-height:44px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px;border-bottom:1px solid var(--line)}.stack td{display:block;position:relative;border:0;padding:2px 0 2px 7.5em;white-space:normal!important}.stack td::before{content:attr(data-l);position:absolute;left:0;width:7em;color:var(--mute);font-weight:500}.tr{grid-template-columns:6em minmax(0,1fr) 2.5em}.src{grid-template-columns:minmax(0,1fr)}.sid{display:flex;gap:8px;align-items:center}.sid em{margin:0}.tip{right:auto;left:0;width:min(300px,80vw)}}
@media(prefers-reduced-motion:no-preference){.bar i{transition:flex-grow .4s}}
</style></head><body>
<header class="top"><div class="wrap">
<div class="bar1">
<a class="brand" href="__REPO__" target="_blank" rel="noopener" aria-label="SourceSweep (opens the source code)"><svg aria-hidden="true" width="30" height="30" viewBox="0 0 26 26" fill="none" stroke="#7DD3FC" stroke-width="2" stroke-linecap="round"><path d="M11 11 L11 3.5 A7.5 7.5 0 0 1 17.5 7.25 Z" fill="#7DD3FC" fill-opacity=".35" stroke="none"></path><circle cx="11" cy="11" r="7.5"></circle><path d="M11 11 L11 4.5"></path><circle cx="11" cy="11" r="1.2" fill="#7DD3FC" stroke="none"></circle><path d="M16.6 16.6 L23 23" stroke-width="2.6"></path></svg>SourceSweep</a>
<div class="hbtns">
<div class="askwrap"><button type="button" class="hbtn ask" id="ask" aria-describedby="asktip"><svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z"></path></svg>Ask Claude about these sources</button>
<div class="tip" id="asktip" role="tooltip">Downloads this report's source pack and opens a new Claude chat with a starter prompt (also copied to your clipboard). Drop the file in, and answers will cite the same S# IDs as this report. Nothing is shared until you send.</div></div>
<button type="button" class="hbtn pr" id="print">Print / PDF</button>
</div></div>
<h1 id="title">__TITLE__</h1>
<p class="sub" id="window"></p>
<div class="kwrow"><span class="lbl">Profile keywords</span><ul class="kw" id="kw" aria-label="Profile keywords"></ul><span class="lbl" id="cadence" style="text-transform:none;letter-spacing:0"></span></div>
<p class="status" id="srcstatus"></p>
</div></header>
<div class="wrap layout">
<nav class="toc" id="toc" aria-label="On this page"></nav>
<main class="main">
<div class="figs" id="figs" aria-label="At a glance"></div>
<section class="card" id="mix" aria-labelledby="mixh"><h2 id="mixh" style="font-size:16px;font-family:Inter,sans-serif">Source mix</h2>
<div class="tape" id="tape" aria-label="Sources by type and relevance"></div>
<div class="key" id="key"></div></section>
<section class="brief" id="briefing">
__BRIEF__
</section>
<section id="sources" aria-labelledby="srch">
<h2 id="srch">Sources</h2>
<div class="tools">
<input id="q" type="search" placeholder="Search titles, companies, notes, IDs" aria-label="Search sources">
<select id="rel" aria-label="Relevance"><option value="2">Relevant (2–3)</option><option value="3">Directly relevant (3)</option><option value="0">All sources</option></select>
<select id="sort" aria-label="Sort"><option value="id">By source ID</option><option value="date">Newest first</option><option value="rel">Most relevant first</option></select>
</div>
<div class="chips" id="types" role="group" aria-label="Source types"></div>
<p class="count" id="count"></p>
<div id="list"></div>
</section>
<footer><a class="made" href="__REPO__" target="_blank" rel="noopener">Made with <b>SourceSweep™</b> ↗</a><div id="foot"></div></footer>
</main></div>
<div class="toast" id="toast" role="status"></div>
<div class="printmark">Created with SourceSweep™ · __REPO__</div>
<script id="data" type="application/json">__DATA__</script>
<script>
{
const D = JSON.parse(document.getElementById("data").textContent);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safe = u => /^https:\/\//.test(u || "") ? u : "";
const KIND = {trial:"US trial", eu_trial:"EU trial", paper:"Paper", preprint:"Preprint", abstract:"Conference abstract", fda:"FDA device record", sec:"SEC filing", press:"Trade press", news:"News"};
const REL = {3:"Directly relevant", 2:"Context", 1:"Tangential", 0:"Off-topic"};
const TAG = {3:"Direct", 2:"Context", 1:"Tangential", 0:"Off-topic"};
const SRC = {trials:["US trials (ClinicalTrials.gov)","https://clinicaltrials.gov/"], eu_trials:["EU trials (CTIS)","https://euclinicaltrials.eu/"],
  pubmed:["PubMed","https://pubmed.ncbi.nlm.nih.gov/"], preprints:["Preprints (Europe PMC)","https://europepmc.org/"], fda:["FDA device databases","https://www.accessdata.fda.gov/scripts/cdrh/devicesatfda/index.cfm"],
  sec:["SEC filings (EDGAR)","https://www.sec.gov/edgar/search/"], press:["Trade press","https://news.google.com/"], news:["News","https://news.google.com/"]};
const kinds = Object.keys(KIND).filter(k => D.rows.some(r => r.k === k));
const rows = D.rows;
const st = {types:new Set(kinds), q:"", rel:D.screened ? 2 : 0, sort:"id"};
try { const saved = JSON.parse(localStorage.getItem("lw-filter") || "null"); if (saved) { st.rel = saved.rel ?? st.rel; st.sort = saved.sort || st.sort; } } catch (e) {}
document.getElementById("rel").value = String(st.rel);
document.getElementById("sort").value = st.sort;
if (!D.screened) document.getElementById("rel").disabled = true;

const when = iso => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleString("en-US", {month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short"}); };
document.getElementById("window").textContent = `${D.window[0]} to ${D.window[1]} (${D.days} days) · ${rows.length} sources` + (when(D.ran_at) ? ` · run ${when(D.ran_at)}` : "");
document.getElementById("kw").innerHTML = D.keywords.map(k => `<li>${esc(k)}</li>`).join("");
document.getElementById("cadence").textContent = `${D.days}-day window` + (D.cadence ? ` · runs every ${D.cadence} days` : "");
const n3 = rows.filter(r => r.r === 3).length, n2 = rows.filter(r => r.r === 2).length;
const statusOk = v => /^ok|^skipped/.test(String(v));
const failed = Object.entries(D.status).filter(([, v]) => !statusOk(v)).map(([k]) => k);
const total = Object.keys(D.status).length, sEl = document.getElementById("srcstatus");
const checked = rows.filter(r => r.l), lok = checked.filter(r => r.l === "ok").length;
const broken = checked.filter(r => r.l === "broken"), lun = checked.filter(r => r.l === "unchecked").length;
const parts = [];
parts.push(failed.length ? `${total - failed.length} of ${total} databases searched · ` + failed.map(k => { const [name, url] = SRC[k] || [k, ""];
    return `${esc(name)} not reached, so it is missing from this report` + (url ? `: <a href="${esc(url)}" target="_blank" rel="noopener">check it directly ↗</a>` : ""); }).join("; ")
  : `All ${total} databases searched`);
if (checked.length) {
  parts.push(`${lok} of ${rows.length} source links verified`);
  if (broken.length) parts.push(`${broken.length} broken: ` + broken.map(r => `<a class="cite" href="#${esc(r.s)}" data-s="${esc(r.s)}">${esc(r.s)}</a>`).join(""));
  if (lun) parts.push(`<button type="button" class="unchk-btn" id="unchk-btn" aria-expanded="false" aria-controls="unchk">${lun} couldn't be checked automatically (the site blocked the check): show links</button>`);
} else parts.push("source links not checked in this scan");
sEl.innerHTML = parts.join(" · ");
if (lun) {
  const un = checked.filter(r => r.l === "unchecked");
  const box = document.createElement("div");
  box.id = "unchk"; box.className = "unchk"; box.hidden = true;
  box.innerHTML = `<p>These sites limit automated visits, so the check could not finish. That says nothing about the sources: open each link to confirm it yourself.</p><ol>` +
    un.map(r => `<li><a class="cite" href="#${esc(r.s)}" data-s="${esc(r.s)}">${esc(r.s)}</a><a href="${esc(r.u)}" target="_blank" rel="noopener">${esc(r.t)} ↗</a></li>`).join("") + `</ol>`;
  sEl.after(box);
  const btn = document.getElementById("unchk-btn");
  btn.addEventListener("click", () => {
    box.hidden = !box.hidden;
    btn.setAttribute("aria-expanded", String(!box.hidden));
    btn.textContent = `${lun} couldn't be checked automatically (the site blocked the check): ${box.hidden ? "show" : "hide"} links`;
  });
}
if (failed.length || broken.length) sEl.classList.add("bad");
const nTrials = rows.filter(r => r.k.includes("trial")).length, nPapers = rows.filter(r => r.k === "paper" || r.k === "preprint").length;
const figs = D.screened ? [[n3, "Directly relevant"], [n2, "Context"], [nTrials, "Trials"], [nPapers, "Papers & preprints"]]
  : [[rows.length, "Sources found"], [nTrials, "Trials"], [nPapers, "Papers & preprints"], [kinds.length, "Source types"]];
document.getElementById("figs").innerHTML = figs.map(([v, l]) => `<div class="fig"><span>${esc(l)}</span><b>${esc(v)}</b></div>`).join("");

const max = Math.max(1, ...kinds.map(k => rows.filter(r => r.k === k).length));
document.getElementById("tape").innerHTML = kinds.map(k => {
  const rs = rows.filter(r => r.k === k);
  const seg = [3, 2, 1, 0].map(v => [v, rs.filter(r => (r.r ?? 0) === v).length]).filter(([, c]) => c);
  return `<div class="tr"><button type="button" data-only="${k}" title="Show only ${KIND[k]}">${KIND[k]}</button>
    <div class="bar" style="width:${(rs.length / max * 100).toFixed(1)}%">${seg.map(([v, c]) => `<i class="r${v}" style="flex-grow:${c}" title="${c} ${REL[v].toLowerCase()}"></i>`).join("")}</div>
    <span class="c">${rs.length}</span></div>`;
}).join("");
document.getElementById("key").innerHTML = D.screened ? [3, 2, 1].map(v => `<span><i class="r${v}"></i>${REL[v]}</span>`).join("") + `<span><i class="r0"></i>Off-topic</span>` : `<span>Not yet screened for relevance</span>`;

// Table buttons sit beside the heading of the table they export.
for (const bar of document.querySelectorAll(".brief .tbar")) {
  const h = bar.previousElementSibling;
  if (h && h.tagName === "H3") { const row = document.createElement("div"); row.className = "hrow"; h.replaceWith(row); row.append(h, bar); }
}
// Page menu from the briefing's headings.
const slugify = s => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const toc = [`<span class="lbl">On this page</span>`];
for (const h of document.querySelectorAll(".brief h3")) { h.id = h.id || "b-" + slugify(h.textContent); toc.push(`<a href="#${h.id}">${esc(h.textContent.replace(/\s*\([^)]*\)\s*$/, ""))}</a>`); }
toc.push(`<a href="#sources">Sources (${rows.filter(r => !D.screened || (r.r ?? 0) >= 2).length})</a>`);
document.getElementById("toc").innerHTML = toc.join("");

const tchips = document.getElementById("types");
tchips.innerHTML = kinds.map(k => `<button type="button" class="chip" data-k="${k}" aria-pressed="true">${KIND[k]}</button>`).join("");

function card(r) {
  const u = safe(r.u), relTag = r.r != null && D.screened ? `<em class="g${r.r}">${TAG[r.r]}</em>` : "";
  const title = u ? `<a class="t" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(r.t)}</a>` : `<span class="t">${esc(r.t)}</span>`;
  const meta = [KIND[r.k], r.v, r.d, r.x].filter(Boolean).map(esc).join(" · ");
  const lt = (r.l === "broken" ? `<em class="gb">Link broken</em>` : "") + (r.c ? `<em class="g1">${r.c === "yes" ? "Commentary" : "Comment on " + esc(r.c)}</em>` : "");
  return `<article class="src" id="${esc(r.s)}"><div class="sid">${esc(r.s)}${relTag}${lt}</div><div>${title}
    <div class="meta">${meta}${r.y ? " · " + esc(r.y) : ""}</div>${r.n ? `<div class="note">${esc(r.n)}</div>` : ""}${r.lim ? `<div class="mt">Limits: ${esc(r.lim)}</div>` : ""}
    <div class="mt">Matched: ${esc(r.m)}</div>${r.a ? `<details><summary>${r.k === "sec" ? "Filing excerpts" : r.k.includes("trial") ? "Summary" : "Abstract"}</summary><p>${esc(r.a)}</p></details>` : ""}</div></article>`;
}

const PAGE = 25, phone = window.matchMedia("(max-width:600px)");
st.limit = PAGE;
function draw(keep) {
  if (!keep) st.limit = PAGE;
  const q = st.q.toLowerCase();
  let list = rows.filter(r => st.types.has(r.k) && (st.rel === 0 || (r.r ?? 0) >= st.rel) &&
    (!q || [r.t, r.v, r.n, r.a, r.m, r.s].join(" ").toLowerCase().includes(q)));
  const num = s => +s.slice(1);
  if (st.sort === "date") list = list.slice().sort((a, b) => (b.d || "").localeCompare(a.d || "") || num(a.s) - num(b.s));
  if (st.sort === "rel") list = list.slice().sort((a, b) => (b.r ?? 0) - (a.r ?? 0) || num(a.s) - num(b.s));
  // Phones get the first PAGE cards and a "Show more" button; the full list makes the page tens of thousands of pixels tall.
  const shown = phone.matches ? list.slice(0, st.limit) : list;
  document.getElementById("count").textContent = `Showing ${list.length} of ${rows.length} sources`;
  document.getElementById("list").innerHTML = list.length ? shown.map(card).join("") +
    (shown.length < list.length ? `<button type="button" class="more" id="more">Show ${Math.min(PAGE, list.length - shown.length)} more (${list.length - shown.length} hidden)</button>` : "")
    : `<p class="quiet">No sources match these filters.</p>`;
  for (const b of tchips.querySelectorAll(".chip")) b.setAttribute("aria-pressed", String(st.types.has(b.dataset.k)));
  try { localStorage.setItem("lw-filter", JSON.stringify({rel: st.rel, sort: st.sort})); } catch (e) {}
}

function reveal(id) {
  const r = rows.find(x => x.s === id);
  if (!r) return;
  if (!document.getElementById(id)) {
    const hidden = st.types.has(r.k) && (st.rel === 0 || (r.r ?? 0) >= st.rel) && !st.q;  // filtered in, but past the phone page
    if (!hidden) { st.types.add(r.k); st.rel = 0; st.q = ""; document.getElementById("q").value = ""; document.getElementById("rel").value = "0"; }
    st.limit = Infinity; draw(true);
  }
  const el = document.getElementById(id);
  if (el) { el.scrollIntoView({block:"start"}); const d = el.querySelector("details"); if (d) d.open = true; }
}

tchips.addEventListener("click", e => { const b = e.target.closest(".chip"); if (!b) return;
  st.types.has(b.dataset.k) && st.types.size > 1 ? st.types.delete(b.dataset.k) : st.types.add(b.dataset.k); draw(); });
document.getElementById("tape").addEventListener("click", e => { const b = e.target.closest("[data-only]"); if (!b) return;
  st.types = new Set([b.dataset.only]); draw(); document.getElementById("sources").scrollIntoView({block:"start"}); });
document.getElementById("list").addEventListener("click", e => { if (!e.target.closest("#more")) return; st.limit += PAGE; draw(true); });
phone.addEventListener?.("change", () => draw(true));
document.getElementById("q").addEventListener("input", e => { st.q = e.target.value; draw(); });
document.getElementById("rel").addEventListener("change", e => { st.rel = +e.target.value; draw(); });
document.getElementById("sort").addEventListener("change", e => { st.sort = e.target.value; draw(); });
document.addEventListener("click", e => { const a = e.target.closest("a.cite"); if (!a) return; e.preventDefault(); reveal(a.dataset.s); try { history.replaceState(null, "", "#" + a.dataset.s); } catch (err) {} });
window.addEventListener("hashchange", () => { if (/^#S\d+$/.test(location.hash)) reveal(location.hash.slice(1)); });

document.getElementById("foot").innerHTML = `Scan run ${esc(when(D.ran_at) || D.generated)} by <a href="${esc(D.repo)}">SourceSweep™</a>, built by Tegan Anderes / Anderes Lab Solutions. Every statement in the briefing cites a numbered source. Source status: ${Object.entries(D.status).map(([k, v]) => esc(k + " " + v)).join(" · ")}.` +
  (safe(D.hub) ? ` <a href="${esc(D.hub)}">Edit profiles and see past scans</a>.` : "");
const toCSV = t => t.map(r => r.map(c => /[",\n]/.test(String(c)) ? `"${String(c).replace(/"/g, '""')}"` : String(c)).join(",")).join("\r\n") + "\r\n";
const toast = m => { const t = document.getElementById("toast"); t.textContent = m; t.classList.add("on"); clearTimeout(toast.h); toast.h = setTimeout(() => t.classList.remove("on"), 3200); };
let dl = null;
(async () => { try { dl = await window.claude?.use?.("downloads"); } catch (e) { dl = null; } })();
async function save(name, text, type) {
  if (dl) { try { await dl.save({filename: name, data: text}); return true; } catch (err) { return err?.code === "declined" ? null : false; } }
  try {
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text], {type})); a.download = name;
    document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000); return true;
  } catch (err) { return false; }
}
document.addEventListener("click", e => {
  const w = e.target.closest("[data-wide]"); if (!w) return;
  const on = document.body.classList.toggle("wide");
  document.querySelectorAll("[data-wide]").forEach(x => { x.setAttribute("aria-pressed", on); x.textContent = on ? "Standard width" : "Full width"; });
  w.scrollIntoView({block: "start"});
});
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-csv],[data-copycsv]"); if (!b) return;
  const n = +(b.dataset.csv ?? b.dataset.copycsv), csv = toCSV(D.tables[n] || []);
  if (b.dataset.copycsv !== undefined) {
    try { await navigator.clipboard.writeText(csv); toast("Table copied. Paste it into Excel or Google Sheets"); } catch (err) { toast("Copying isn't allowed here. Use Download table"); }
    return;
  }
  const ok = await save(`${D.slug || "landscape"}_assets_${D.window[1]}.csv`, "﻿" + csv, "text/csv");
  if (ok) toast("Table saved as CSV"); else if (ok === false) toast("Download isn't available here. Use Copy table");
});

// Ask Claude: the source pack as markdown, plus a starter prompt.
function pack() {
  const L = [`# Source pack: ${D.name}`, `Window: ${D.window[0]} to ${D.window[1]} · generated by SourceSweep`, "",
    "Answer only from these sources and cite their IDs like [S12]. Follow the links for full text.", "",
    `Profile keywords: ${D.keywords.join(", ")}`, "", `## Sources (${rows.length})`];
  for (const r of rows) {
    L.push("", `### [${r.s}] ${r.t}`, `- Type: ${[KIND[r.k], r.v, r.d, r.x].filter(Boolean).join(" · ")}`, `- Link: ${r.u}`);
    if (r.r != null && D.screened) L.push(`- Relevance: ${REL[r.r]}` + (r.n ? ` · ${r.n}` : ""));
    if (r.a) L.push("", "> " + r.a.trim().replace(/\n/g, "\n> "));
  }
  return L.join("\n") + "\n";
}
document.getElementById("ask").addEventListener("click", async () => {
  const name = `${D.slug || "landscape"}_sources_${D.window[1]}.md`;
  const prompt = `I'm attaching a SourceSweep source pack for "${D.name}" (${D.window[0]} to ${D.window[1]}, ${rows.length} sources). Answer only from these sources and cite their IDs like [S12]. If the pack doesn't cover something, say so. My first question: `;
  const ok = await save(name, pack(), "text/markdown");
  try { await navigator.clipboard.writeText(prompt); } catch (err) {}
  window.open("https://claude.ai/new?q=" + encodeURIComponent(prompt), "_blank", "noopener");
  toast(ok ? `Saved ${name}. Drop it into the new Claude chat` : "Couldn't save the source pack here. Download it from the app instead");
});
document.getElementById("print").addEventListener("click", () => window.print());
draw();
if (/^#S\d+$/.test(location.hash)) reveal(location.hash.slice(1));
}
</script></body></html>
"""



def scan(cfg, days, out, log=None):
    """Search every source for cfg["keywords"] over the last `days` days and write index.md,
    sources.md and sources.json to `out`. Returns a summary dict. A failing source is recorded, not raised."""
    log = log or (lambda m: print(m, file=sys.stderr))
    cfg = dict(cfg); cfg["keywords"] = normalize_keywords(cfg)
    if not cfg["keywords"]:
        raise ValueError("config has no keywords")
    end = date.today().isoformat(); start = (date.today() - timedelta(days=days)).isoformat()
    items, status, notes = [], {}, {}
    qcfg = dict(cfg, keywords=search_terms(cfg["keywords"]))  # queries also try the other spelling of drug codes
    sources = {"trials": lambda: trials(qcfg, start), "eu_trials": lambda: eu_trials(qcfg, start),
               "pubmed": lambda: pubmed(qcfg, days, notes=notes.setdefault("pubmed", [])), "preprints": lambda: preprints(qcfg, start, end),
               "sec": lambda: sec_filings(qcfg, start, end), "press": lambda: trade_press(qcfg, days),
               "news": lambda: news(qcfg, days), "conferences": lambda: conferences(cfg, start, end, log)}
    if cfg.get("fda"):  # opt-in: device records only matter to diagnostics and device profiles
        sources["fda"] = lambda: fda_devices(cfg, start, end, log, notes=notes.setdefault("fda", []))
    skip = set(cfg.get("skip_sources") or [])
    for name, fn in sources.items():
        if name in skip:
            status[name] = "skipped"; continue
        try:
            got = fn(); items += got; status[name] = f"ok ({len(got)})"
            if notes.get(name):
                status[name] += "; " + "; ".join(notes[name])
        except Exception as e:
            status[name] = f"FAILED: {type(e).__name__}: {str(e)[:120]}"
        log(f"{name}: {status[name]}")
    press_keys = {news_key(i["title"]) for i in items if i["kind"] == "press"}
    items = [i for i in items if not (i["kind"] == "news" and news_key(i["title"]) in press_keys)]
    items = drop_published_abstracts(items)
    for it in items:
        it["matched"] = matched(cfg, it)
    if cfg.get("verify_links", True):
        log("Checking every source's link")
        verify_links(items, cfg, log)
    write(cfg, items, status, start, end, Path(out))
    return {"out": str(out), "window": [start, end], "status": status, "total": len(items),
            "with_keyword_in_text": sum(1 for i in items if i["matched"])}

def main(argv=None):
    ap = argparse.ArgumentParser(prog="sourcesweep")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    s = sub.add_parser("scan"); s.add_argument("--config", required=True); s.add_argument("--days", type=int, default=60)
    s.add_argument("--out", required=True)
    s.add_argument("--no-link-check", action="store_true", help="skip opening every source's link")
    sh = sub.add_parser("show"); sh.add_argument("--out", required=True); sh.add_argument("ids", nargs="+")
    rd = sub.add_parser("render"); rd.add_argument("--out", required=True); rd.add_argument("--hub", default=""); rd.add_argument("--title", default="")
    rd.add_argument("--heading", default="", help="page heading in place of the profile name")
    rd.add_argument("--no-abstracts", action="store_true", help="leave publisher abstracts out of the page")
    a = ap.parse_args(argv)

    if a.cmd == "check":
        res = {}
        for name, url in HOSTS.items():
            try:
                if name == "eu_trials":
                    get(url, timeout=20, json_body={"pagination": {"page": 1, "size": 1}, "searchCriteria": {"containAll": "cancer"}})
                else:
                    get(url, timeout=20, ua=f"{UA_NAME} check@example.com")
                res[name] = "ok"
            except Exception as e:
                res[name] = f"BLOCKED ({type(e).__name__}: {str(e)[:80]})"
        print(json.dumps(res, indent=1))
        sys.exit(0 if all(v == "ok" for v in res.values()) else 1)

    if a.cmd == "show":
        want = {x.strip(",").upper() for x in a.ids}
        text = (Path(a.out) / "sources.md").read_text()
        for block in text.split("\n### ")[1:]:
            if block.split("]")[0].lstrip("[") in want:
                print("### " + block.strip() + "\n")
        return

    if a.cmd == "render":
        print(render(Path(a.out), a.hub, a.title, abstracts=not a.no_abstracts, heading=a.heading)); return

    cfg = json.loads(Path(a.config).read_text())
    if a.no_link_check:
        cfg["verify_links"] = False
    print(json.dumps(scan(cfg, a.days, Path(a.out)), indent=1))


if __name__ == "__main__":
    main()
```
