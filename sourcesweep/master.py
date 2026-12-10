"""A profile's master source list: every source any of its runs has found, kept in history/.

Each run adds the sources it found for the first time and updates the ones it found again (latest relevance score,
note, date and link state). Nothing is removed, so the list grows from the baseline onwards. Every source keeps a
stable master ID (M1, M2, ...) and the run folders and run IDs (S#) it appeared under.

    history/sources_master.json   machine-readable
    history/sources_master.md     the same list as a table, newest additions first

The master asset table works the same way for the briefing's Key assets rows (one per asset per program):

    history/assets_master.json / .md   every program any run has reported, ranked by stage, citing M# IDs

A routine scan updates the programs it reports and adds new ones (marked as new in that run). A program it doesn't
mention keeps its last row, so facts from earlier runs (an approval, a final result) are carried forward with their
original sources. A row whose latest result only says there is nothing new keeps its earlier result.
"""
import json
import re
from pathlib import Path

from .track import _key

JSON_FILE, MD_FILE = "sources_master.json", "sources_master.md"
ASSETS_JSON, ASSETS_MD = "assets_master.json", "assets_master.md"
KIND = {"trial": "US trial", "eu_trial": "EU trial", "paper": "Paper", "preprint": "Preprint", "abstract": "Conference abstract", "fda": "FDA device record", "sec": "SEC filing",
        "press": "Trade press", "news": "News"}
REL = {3: "direct", 2: "context", 1: "tangential", 0: "off-topic"}


def load(history_dir):
    try:
        return json.loads((Path(history_dir) / JSON_FILE).read_text())
    except (OSError, ValueError):
        return {"name": "", "next": 1, "runs": [], "sources": {}}


def update(history_dir, items, scr, run_name, name=""):
    """Add one run's sources to the master list and rewrite both files. Returns {"added": n, "total": n}."""
    history_dir = Path(history_dir)
    m = load(history_dir)
    m["name"] = name or m.get("name", "")
    if run_name in m["runs"]:  # a run saved again under the same folder replaces its earlier entries
        for e in m["sources"].values():
            e["runs"] = [r for r in e["runs"] if r["run"] != run_name]
    else:
        m["runs"].append(run_name)
    added = 0
    for i in items:
        k, s = _key(i), scr.get(i["sid"], {})
        e = m["sources"].get(k)
        if e is None:
            e = m["sources"][k] = {"mid": f"M{m['next']}", "kind": i["kind"], "first_seen": run_name, "runs": []}
            m["next"] += 1
            added += 1
        e.update(title=i.get("title", ""), url=i.get("url", ""), venue=i.get("venue", ""), date=str(i.get("date", "")),
                 rel=s.get("rel"), note=s.get("note", ""), link=i.get("link", ""), last_seen=run_name)
        e["runs"].append({"run": run_name, "sid": i["sid"]})
    history_dir.mkdir(parents=True, exist_ok=True)
    (history_dir / JSON_FILE).write_text(json.dumps(m, indent=1))
    (history_dir / MD_FILE).write_text(markdown(m))
    return {"added": added, "total": len(m["sources"])}


def rebuild(profile_folder):
    """Start the master list again from every saved report of a profile, oldest first."""
    folder = Path(profile_folder)
    hist = folder / "history"
    for f in (JSON_FILE, MD_FILE, ASSETS_JSON, ASSETS_MD):
        (hist / f).unlink(missing_ok=True)
    name = ""
    try:
        name = json.loads((folder / "profile.json").read_text()).get("name", "")
    except (OSError, ValueError):
        pass
    runs = []
    for d in sorted(p for p in (folder / "reports").glob("*") if (p / "sources.json").exists()):
        run = {}
        try:
            run = json.loads((d / "run.json").read_text())
        except (OSError, ValueError):
            pass
        src = json.loads((d / "sources.json").read_text())
        runs.append((str(run.get("ran_at") or src.get("generated_at") or d.name), d, src))
    out = {"added": 0, "total": 0}
    for _, d, src in sorted(runs, key=lambda r: r[0]):
        try:
            scr = json.loads((d / "screening.json").read_text())
        except (OSError, ValueError):
            scr = {}
        out = update(hist, src.get("items", []), scr, d.name, name)
        if (d / "briefing.md").exists():
            update_assets(hist, (d / "briefing.md").read_text(), src.get("items", []), d.name)
    return out


def markdown(m):
    rows = sorted(m["sources"].values(), key=lambda e: (m["runs"].index(e["first_seen"]) if e["first_seen"] in m["runs"] else -1,
                                                        -(e.get("rel") if e.get("rel") is not None else -1), e.get("date", "")),
                  reverse=False)
    rows.sort(key=lambda e: m["runs"].index(e["first_seen"]) if e["first_seen"] in m["runs"] else -1, reverse=True)
    counts = {n: sum(1 for e in m["sources"].values() if e.get("rel") == n) for n in (3, 2, 1, 0)}
    cell = lambda t: str(t or "").replace("|", "/").replace("\n", " ")
    lines = [f"# Master source list{': ' + m['name'] if m.get('name') else ''}",
             f"{len(m['sources'])} sources from {len(m['runs'])} run{'s' if len(m['runs']) != 1 else ''} "
             f"({counts[3]} direct, {counts[2]} context, {counts[1]} tangential, {counts[0]} off-topic, by each source's latest score). "
             "Newest additions first. M# IDs are stable across runs; each run's report uses its own S# IDs.", "",
             "Runs: " + ", ".join(m["runs"]), "",
             "| ID | Type | Date | Relevance | Title | Note | First seen | Last seen |", "|---|---|---|---|---|---|---|---|"]
    for e in rows:
        title = f"[{cell(e['title'])[:160]}]({e['url']})" if e.get("url") else cell(e["title"])[:160]
        lines.append(f"| {e['mid']} | {KIND.get(e['kind'], e['kind'])} | {cell(e.get('date'))} | {REL.get(e.get('rel'), '')} | "
                     f"{title}{' (link broken)' if e.get('link') == 'broken' else ''} | {cell(e.get('note'))} | {e['first_seen']} | {e['last_seen']} |")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ master asset table

_NOTHING_NEW = re.compile(r"^\s*no (new )?(results?|data)( reported)?( yet)?( in this (window|pack|scan))?\s*\.?\s*$", re.I)
_TRIAL_ID = re.compile(r"\bNCT\d{8}\b|\b[A-Z][A-Za-z]{2,}[A-Za-z0-9]*-\d{1,3}\b")
_CITE = re.compile(r"\s*\[(?:[SM]\d+\s*,?\s*)+\]")
FIELDS = ("asset", "company", "mechanism", "stage", "trial", "result")


def load_assets(history_dir):
    try:
        return json.loads((Path(history_dir) / ASSETS_JSON).read_text())
    except (OSError, ValueError):
        return {"next": 1, "runs": [], "rows": []}


def _plain(t):
    return _CITE.sub("", t or "").strip()


def _norm(name):
    return re.sub(r"[-\s]+", " ", _plain(name)).strip().lower()


def _base(asset):
    return _norm(re.sub(r"\s*\(.*?\)", "", _plain(asset)))


def _aliases(asset):
    """The other names in an asset's brackets: NavDx (TTMV-HPV DNA) -> {"ttmv hpv dna"}."""
    return {_norm(a) for x in re.findall(r"\((.*?)\)", _plain(asset)) for a in re.split(r"[;,]", x) if _norm(a)}


def same_asset(a, b):
    """One asset or test under either name: the same name, or one row's name given as the other's alias
    (NavDx (TTMV-HPV DNA) and TTMV-HPV DNA). Two rows that only share a bracketed alias, such as a company
    (Drug A (Acme) and Drug B (Acme)), are different assets."""
    ba, bb = _base(a), _base(b)
    return bool(ba) and (ba == bb or ba in _aliases(b) or bb in _aliases(a))


def _ids(trial):
    return set(_TRIAL_ID.findall(_plain(trial)))


def _match(rows, new, run_rows=()):
    """The master row for the same program: same asset and trial text, else same asset and a shared trial ID with
    the same stage, else same asset and stage when neither names a trial, else the asset's only row when the run
    also has only one row for it (the same program, reworded or moved to a later stage)."""
    from .overview import stage_rank
    same = [r for r in rows if same_asset(r["asset"], new["asset"])]
    for r in same:
        if _plain(r["trial"]).lower() == _plain(new["trial"]).lower() and _plain(new["trial"]):
            return r
    ids = _ids(new["trial"])
    for r in same:
        if ids and ids & _ids(r["trial"]) and stage_rank(_plain(r["stage"])) == stage_rank(_plain(new["stage"])):
            return r
    for r in same:
        if ids and ids & _ids(r["trial"]) and len([x for x in same if ids & _ids(x["trial"])]) == 1:
            return r
    for r in same:
        if not ids and not _ids(r["trial"]) and stage_rank(_plain(r["stage"])) == stage_rank(_plain(new["stage"])):
            return r
    rank = stage_rank(_plain(new["stage"]))
    same_rank = [r for r in same if stage_rank(_plain(r["stage"])) == rank]
    in_run = [x for x in run_rows if same_asset(x["asset"], new["asset"])]
    if len(same_rank) == 1 and len([x for x in in_run if stage_rank(_plain(x["stage"])) == rank]) == 1:
        return same_rank[0]
    if len(same) == 1 and len(in_run) == 1:
        return same[0]
    return None


def update_assets(history_dir, brief, items, run_name):
    """Merge one run's Key assets table into the master asset table. Citations are rewritten from the run's S# to
    master M# (the run's sources must already be in the master source list). Returns {"added", "updated", "total"}."""
    from .overview import assets_table
    history_dir = Path(history_dir)
    head, raw = assets_table(brief, keep_cites=True)
    m = load_assets(history_dir)
    if not raw:
        return {"added": 0, "updated": 0, "total": len(m["rows"])}
    src = load(history_dir)["sources"]
    mid = {i["sid"]: (src.get(_key(i)) or {}).get("mid") for i in items}
    to_m = lambda t: re.sub(r"\[((?:S\d+\s*,?\s*)+)\]",
                            lambda g: "[" + ", ".join(x for x in (mid.get(s) for s in re.findall(r"S\d+", g.group(1))) if x) + "]"
                            if any(mid.get(s) for s in re.findall(r"S\d+", g.group(1))) else "", t)
    from .overview import pick_field
    col = {h.lower(): n for n, h in enumerate(head)}
    if run_name not in m["runs"]:
        m["runs"].append(run_name)
    from .overview import stage_rank
    added = updated = 0
    run_rows = [{f: to_m(pick_field(r, col, f)) for f in FIELDS} for r in raw]
    run_rows = [x for x in run_rows if _plain(x["asset"])]
    existing = list(m["rows"])
    for new in run_rows:
        old = _match(existing, new, run_rows)
        if old is None:
            m["rows"].append(dict(new, id=f"A{m['next']}", first_seen=run_name, last_updated=run_name, new_in=run_name))
            m["next"] += 1
            added += 1
            continue
        for f in FIELDS:
            v = new[f]
            if not _plain(v) or _plain(v).lower().startswith("not stated"):
                continue
            if f == "result" and _NOTHING_NEW.match(_plain(v)) and _plain(old.get("result")) and not _NOTHING_NEW.match(_plain(old["result"])):
                continue  # keep the earlier result, with its sources
            if f == "stage" and stage_rank(_plain(v)) > stage_rank(_plain(old.get("stage"))):
                continue  # a stage never moves backwards (e.g. an approved drug's newer phase 3 row)
            old[f] = v
        old["last_updated"] = run_name
        updated += 1
    history_dir.mkdir(parents=True, exist_ok=True)
    (history_dir / ASSETS_JSON).write_text(json.dumps(m, indent=1))
    (history_dir / ASSETS_MD).write_text(assets_markdown(m, src, _profile(history_dir)))
    return {"added": added, "updated": updated, "total": len(m["rows"])}


def _profile(history_dir):
    try:
        return json.loads((Path(history_dir).parent / "profile.json").read_text())
    except (OSError, ValueError):
        return {}


def ranked(m):
    from .overview import stage_rank
    return [r for _, r in sorted(enumerate(m["rows"]), key=lambda x: (stage_rank(_plain(x[1]["stage"])), x[0]))]


def new_assets(m, run_name):
    """IDs of rows to flag as new assets from a run: the asset itself first appears in that run (not a new program
    or new news for an asset already tracked) and is not already approved. Their sources are still tracked."""
    from .overview import stage_rank
    if len(m.get("runs", [])) < 2:
        return set()
    earlier = [r["asset"] for r in m["rows"] if r.get("new_in") != run_name]
    return {r["id"] for r in m["rows"] if r.get("new_in") == run_name and not any(same_asset(r["asset"], a) for a in earlier)
            and stage_rank(_plain(r["stage"])) > 0}


def cites(row):
    out = []
    for f in FIELDS:
        for x in re.findall(r"M\d+", row.get(f, "")):
            if x not in out:
                out.append(x)
    return out


def latest_source(row, sources_by_mid):
    """The newest source a row cites, as a master source entry (or None)."""
    from .scanner import norm_date
    got = [sources_by_mid[c] for c in cites(row) if c in sources_by_mid]
    return max(got, key=lambda e: norm_date(e.get("date", "")) or "") if got else None


def assets_markdown(m, src, cfg=None):
    from .overview import labels
    L = labels(cfg)
    by_mid = {e["mid"]: e for e in src.values()}
    cell = lambda t: str(t or "").replace("|", "/").replace("\n", " ")
    lines = [f"# Master {L['unit']} table",
             f"{len(m['rows'])} {L['rows']} from {len(m['runs'])} run{'s' if len(m['runs']) != 1 else ''}, {L['order']}. "
             "Citations are master source IDs (M#, see sources_master.md). Rows not reported by the latest scan keep their last entry.", "",
             f"| ID | {L['asset']} | {L['company']} | {L['mechanism']} | {L['stage']} | {L['trial']} | {L['result']} | Most recent source | First seen | Last updated |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in ranked(m):
        e = latest_source(r, by_mid)
        last = f"{e.get('date', '')} {e['mid']}" if e else ""
        lines.append("| " + " | ".join(cell(x) for x in (r["id"], r["asset"], r["company"], r["mechanism"], r["stage"], r["trial"],
                                                          r["result"], last, r["first_seen"], r["last_updated"])) + " |")
    return "\n".join(lines) + "\n"
