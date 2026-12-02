"""A profile's master source list: every source any of its runs has found, kept in history/.

Each run adds the sources it found for the first time and updates the ones it found again (latest relevance score,
note, date and link state). Nothing is removed, so the list grows from the baseline onwards. Every source keeps a
stable master ID (M1, M2, ...) and the run folders and run IDs (S#) it appeared under.

    history/sources_master.json   machine-readable
    history/sources_master.md     the same list as a table, newest additions first
"""
import json
from pathlib import Path

from .track import _key

JSON_FILE, MD_FILE = "sources_master.json", "sources_master.md"
KIND = {"trial": "US trial", "eu_trial": "EU trial", "paper": "Paper", "preprint": "Preprint", "sec": "SEC filing",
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
    for f in (JSON_FILE, MD_FILE):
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
