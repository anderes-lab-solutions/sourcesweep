"""Data for the web app's profile overview, read from a profile's saved report folders. No network, no AI.

Every number here comes from files a run already saves: run.json, sources.json, screening.json and briefing.md.
Special runs (a run.json with a "kind", such as a year in review) are listed with the others but are not used
as the "latest" or "previous" scan, so routine comparisons stay like for like.
"""
import json
import re
from pathlib import Path

from .scanner import norm_date

KIND_LABEL = {"trial": "US trial", "eu_trial": "EU trial", "paper": "Paper", "preprint": "Preprint",
              "abstract": "Conference abstract", "fda": "FDA device record", "sec": "SEC filing", "press": "Trade press", "news": "News"}
TAG = {"trial": "Trial", "eu_trial": "Trial", "paper": "Paper", "preprint": "Preprint", "abstract": "Abstract", "fda": "FDA", "sec": "Filing",
       "press": "Press", "news": "News"}


def _json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def runs(folder):
    """Saved report folders, newest first, with what each holds."""
    rdir = Path(folder) / "reports"
    if not rdir.exists():
        return []
    out = []
    for d in sorted((p for p in rdir.iterdir() if p.is_dir()), reverse=True):
        if not (d / "report.html").exists():
            continue
        run = _json(d / "run.json") or {}
        src = _json(d / "sources.json") or {}
        out.append({"path": d, "date": d.name[:10], "name": d.name, "kind": run.get("kind"), "run": run,
                    "window": run.get("window") or src.get("window"), "ran_at": run.get("ran_at") or src.get("generated_at")})
    return out


def routine(rs):
    """Runs that are ordinary scans of the profile (not a year in review or other one-off)."""
    return [r for r in rs if not r["kind"]]


def load(run):
    """sources, screening and briefing for one run (missing pieces come back empty)."""
    d = run["path"]
    src = _json(d / "sources.json") or {}
    scr = _json(d / "screening.json") or {}
    brief = (d / "briefing.md").read_text() if (d / "briefing.md").exists() else ""
    return src.get("items", []), scr, src.get("status", {}), brief


def _key(item):
    return f"{item['kind']}:{item.get('id') or item.get('url')}"


def status_line(status):
    """('verified', n, total, []) or ('missing', ok, total, [failed source keys])."""
    failed = [k for k, v in status.items() if not str(v).startswith(("ok", "skipped"))]
    return ("verified" if not failed else "missing", len(status) - len(failed), len(status), failed)


def link_counts(items):
    """Counts from the per-source link check, or None for scans made before links were checked."""
    if not any("link" in i for i in items):
        return None
    return {k: sum(1 for i in items if i.get("link") == k) for k in ("ok", "broken", "unchecked")}


def figures(items, scr):
    rel = lambda n: sum(1 for i in items if scr.get(i["sid"], {}).get("rel") == n)
    return {"total": len(items), "direct": rel(3), "context": rel(2)}


def new_since(cur_items, cur_scr, prev_items):
    """Relevant sources (2-3) in the current run that the previous run did not have, newest first."""
    seen = {_key(i) for i in prev_items}
    new = [i for i in cur_items if _key(i) not in seen]
    rel = [i for i in new if cur_scr.get(i["sid"], {}).get("rel", 0) >= 2]
    rel.sort(key=lambda i: norm_date(i.get("date", "")) or "", reverse=True)
    return new, rel


def trial_changes(cur_items, prev_items, fields=("status", "phases", "enrollment", "primary_completion")):
    """Registry fields that changed between two runs, for trials in both."""
    prev = {_key(i): i for i in prev_items if i["kind"] in ("trial", "eu_trial")}
    out = []
    for i in cur_items:
        old = prev.get(_key(i))
        if not old:
            continue
        for f in fields:
            a, b = old.get(f), i.get(f)
            if f in i and a != b and not (a in (None, "", []) and b in (None, "", [])):
                out.append({"item": i, "field": f.replace("_", " "), "before": _fmt(a), "now": _fmt(b)})
    return out


def _fmt(v):
    if v in (None, "", []):
        return "—"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    s = str(v)
    return s.replace("_", " ").lower() if s.isupper() else s


def assets_table(brief, keep_cites=False):
    """The Key assets & companies table from a briefing: (header, rows), citations stripped unless keep_cites."""
    lines = brief.splitlines()
    try:
        start = next(n for n, l in enumerate(lines) if re.match(r"^#{2,3}\s+key (assets|tests)", l.strip(), re.I))
    except StopIteration:
        return [], []
    rows = []
    for l in lines[start + 1:]:
        t = l.strip()
        if t.startswith("#"):
            break
        if t.startswith("|"):
            cells = [c.strip() for c in t.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                rows.append(cells)
    if not rows:
        return [], []
    clean = (lambda c: c.strip()) if keep_cites else (lambda c: re.sub(r"\s*\[(?:S\d+\s*,?\s*)+\]", "", c).strip())
    return [clean(c) for c in rows[0]], [[clean(c) for c in r] for r in rows[1:]]


def section(brief, title):
    """The body of one '## title' section of a briefing ('' if absent)."""
    m = re.search(r"^##\s+" + re.escape(title) + r"\s*$(.*?)(?=^##\s|\Z)", brief or "", re.M | re.S | re.I)
    return m.group(1).strip() if m else ""


def by_asset(rows):
    """Group per-program rows (master asset rows, ranked) into one entry per asset for a slide-style table:
    name and aliases, company, mechanism, and every program's stage, trial and result, most advanced first.
    Rows for one asset or test under another name (NavDx and TTMV-HPV DNA (NavDx)) share an entry."""
    import re as _re
    from .master import same_asset
    groups = []
    for r in rows:
        g = next((x for x in groups if any(same_asset(r["asset"], p["asset"]) for p in x["programs"])), None)
        if g is None:
            g = {"asset": "", "aliases": "", "company": "", "mechanism": "", "programs": [], "_names": []}
            groups.append(g)
        name = _re.sub(r"\s*\(.*?\)", "", r["asset"]).strip()
        g["asset"] = g["asset"] or name
        for n in [name] + [a.strip() for x in _re.findall(r"\((.*?)\)", r["asset"]) for a in _re.split(r"[;,]", x)]:
            if n and n.lower() != g["asset"].lower() and n.lower() not in {x.lower() for x in g["_names"]}:
                g["_names"].append(n)
        g["aliases"] = "; ".join(g["_names"])
        g["company"] = g["company"] or r.get("company", "")
        mech = r.get("mechanism", "")
        if not g["mechanism"] and mech and not _re.match(r"not stated", _re.sub(r"\[.*?\]", "", mech).strip(), _re.I):
            g["mechanism"] = mech
        g["programs"].append(r)
    for g in groups:
        g.pop("_names")
    return groups


def mix(items, scr):
    """Per source type: total and counts by relevance, in a fixed order."""
    out = []
    for k, label in KIND_LABEL.items():
        rs = [i for i in items if i["kind"] == k]
        if rs:
            by = {n: sum(1 for i in rs if scr.get(i["sid"], {}).get("rel", 0) == n) for n in (3, 2, 1, 0)}
            out.append({"kind": k, "label": label, "total": len(rs), "by": by})
    return out


_STAGES = [  # (rank, pattern), checked in order; lower rank = more advanced
    (0, r"approv|marketed|launched|commerciali[sz]ed|\bcleared\b|authori[sz]ed|de novo (granted|authori)"),
    (0.5, r"\bce[- ]?(ivd|mark|marked)\b|\bivdr\b"),
    (1, r"\bfiled\b|\bfiling\b|\bs?nda\b|\bs?bla\b|\bmaa\b|submitted|under review|priority review"),
    (2.5, r"(phase|ph\.?)\s*(2\s*/\s*3|ii\s*/\s*iii)\b"),
    (2, r"(phase|ph\.?)\s*(3|iii)\b|pivotal|registrational"),
    (4, r"(phase|ph\.?)\s*(1[ab]?\s*/\s*2[ab]?|i\s*/\s*ii)\b"),
    (3, r"(phase|ph\.?)\s*(2[ab]?|ii)\b"),
    (5, r"(phase|ph\.?)\s*(1[ab]?|i)\b|first[- ]in[- ]human"),
    (6, r"preclinical|ind[- ]enabling|discovery"),
    # Diagnostics (regulatory status column): a lab-developed or CLIA test is in clinical use without FDA review;
    # research-use and in-development tests rank with preclinical programs.
    (1.5, r"\bldts?\b|lab(oratory)?[- ]developed|\bclia\b"),
    (6, r"research use|\bruo\b|in development|in validation|investigational"),
]


# Asset table columns. Drug profiles use the first names; "type": "diagnostics" profiles track tests, whose table uses
# the second set. Both map to the same fields, so the master table, matching and ranking work the same way.
FIELD_NAMES = {
    "asset": ("asset", "test"),
    "company": ("company", "manufacturer"),
    "mechanism": ("mechanism", "method"),
    "stage": ("stage", "regulatory status"),
    "trial": ("lead trial", "trial", "intended use / specimen", "intended use"),
    "result": ("latest result", "what happened", "latest evidence"),
}
LABELS = {
    "drug": {"asset": "Asset", "company": "Company", "mechanism": "Mechanism", "stage": "Stage", "trial": "Lead trial",
             "result": "Latest result", "title": "Key assets & companies", "agent": "Agent", "trials": "Trials",
             "results": "Key results", "none": "No results reported yet", "unit": "asset", "rows": "programs",
             "order": "most advanced stage first"},
    "diagnostics": {"asset": "Test", "company": "Manufacturer", "mechanism": "Method", "stage": "Regulatory status",
                    "trial": "Intended use / specimen", "result": "Latest evidence", "title": "Key tests & companies",
                    "agent": "Test", "trials": "Intended use", "results": "Key evidence", "none": "No performance data reported yet",
                    "unit": "test", "rows": "tests", "order": "most established status first"},
}


def labels(cfg):
    """Asset table column names for a profile ("type": "diagnostics" for tests; anything else is a drug profile)."""
    return LABELS["diagnostics" if (cfg or {}).get("type") == "diagnostics" else "drug"]


def pick_field(row, col, field):
    """A row's cell for one field, whichever column name the table used."""
    return next((row[col[n]] for n in FIELD_NAMES[field] if n in col and col[n] < len(row) and row[col[n]].strip()), "")


def stage_rank(stage):
    """Where a stage text sits from most advanced (0, approved) to least (7, not stated)."""
    s = (stage or "").lower()
    for rank, pat in _STAGES:
        if re.search(pat, s):
            return rank
    return 7


def ranked_assets(brief, top=None):
    """Key assets rows as dicts, most advanced stage first (ties keep the briefing's order), and the total count.

    Works with both table layouts: Lead trial / Latest result (1.4+) and the older What happened column.
    "last_sid" is the source ID in the Last mention cell: the newest source the row cites.
    """
    head, body = assets_table(brief)
    if not body:
        return [], 0
    _, raw = assets_table(brief, keep_cites=True)
    lm = next((n for n, h in enumerate(head) if h.lower() == "last mention"), None)
    sids = [(re.findall(r"S\d+", r[lm]) or [""])[0] if lm is not None and lm < len(r) else "" for r in raw]
    col = {h.lower(): n for n, h in enumerate(head)}
    get = lambda r, *names: next((r[col[n]] for n in names if n in col and col[n] < len(r) and r[col[n]]), "")
    rows = [dict({f: pick_field(r, col, f) for f in FIELD_NAMES}, last=get(r, "last mention"), last_sid=sid)
            for r, sid in zip(body, sids)]
    rows = [r for r in rows if r["asset"]]
    ordered = sorted(enumerate(rows), key=lambda x: (stage_rank(x[1]["stage"]), x[0]))
    rows = [r for _, r in ordered]
    return (rows[:top] if top else rows), len(rows)
