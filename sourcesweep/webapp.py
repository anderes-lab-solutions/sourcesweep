"""SourceSweep web app (Streamlit): saved profiles, their reports and history, and ad-hoc scans.

Run it from a folder that has a profiles/ directory:

    streamlit run app.py                         # this repo (example profile)
    # or, in your own repo, a one-line streamlit_app.py:
    from sourcesweep.webapp import main
    main(profiles_dir="profiles", title="Client scans")

Secrets / environment (all optional):
    ANTHROPIC_API_KEY      AI screening and the written briefing; visitors can paste their own key
    APP_PASSWORD           simple password gate for a hosted copy
    SOURCESWEEP_EMAIL      contact address NCBI and SEC ask API users to send
    SOURCESWEEP_DEMO       "1" for a public demo: profiles are read-only, nothing is saved, visitors must
                           bring their own API key (the host's key is ignored), scans look back at most
                           DEMO_MAX_DAYS days, and runs are capped per session and per hour across visitors
    SOURCESWEEP_DEMO_RUNS_PER_HOUR   the hourly cap for all visitors together (default 20)

Copyright (C) 2026 Tegan Anderes / Anderes Lab Solutions. AGPL-3.0-only; see LICENSE and NOTICE.
Under AGPL section 13, a hosted copy must offer its users the source: keep the sidebar link.
"""
import base64
import csv
import hmac
import html
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import streamlit as st

from . import __version__, master, overview, pipeline, screen
from .scanner import REPO_URL

MAX_RUNS_PER_SESSION = 10
MAX_SESSION_PROFILES = 10   # profiles a session can keep when the app can't save files (demo, read-only host)
DEMO_RUNS_PER_SESSION = 3
DEMO_MAX_DAYS = 365  # demo visitors can try a full year; runs stay capped per session and per hour
ADHOC_MAX_DAYS = 365  # one-off scans; saved profiles allow up to 400 (a baseline can use more from the command line)
_demo_runs, _demo_lock = [], threading.Lock()   # start times of demo runs in this process, all visitors
EX = {  # grey example text in the profile forms; never saved into a profile
    "name": "e.g. KRAS G12D landscape",
    "keywords": "e.g. KRAS G12D, G12D inhibitor, pan-KRAS inhibitor, KRAS degrader",
    "context": "e.g. BD analyst at an oncology biotech tracking KRAS G12D: inhibitors and degraders, their trials and "
               "readouts, deals and company moves, and patient selection. Out of scope: other KRAS alleles unless compared.",
    "text": "e.g. pancreatic",
    "condition": "e.g. pancreatic cancer",
}
REPORT_FILES = ("report.html", "briefing.md", "sources.md", "sources.json", "screening.json")

LOGO = ('<svg aria-hidden="true" width="34" height="34" viewBox="0 0 26 26" fill="none" stroke="#1F4FD8" stroke-width="2" '
        'stroke-linecap="round"><path d="M11 11 L11 3.5 A7.5 7.5 0 0 1 17.5 7.25 Z" fill="#1F4FD8" fill-opacity=".25" stroke="none"></path>'
        '<circle cx="11" cy="11" r="7.5"></circle><path d="M11 11 L11 4.5"></path><circle cx="11" cy="11" r="1.2" fill="#1F4FD8" stroke="none">'
        '</circle><path d="M16.6 16.6 L23 23" stroke-width="2.6"></path></svg>')

LOGO_DARK = LOGO.replace("#1F4FD8", "#7DD3FC").replace('width="34" height="34"', 'width="28" height="28"')

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600&display=swap');
.block-container{padding-top:4rem;max-width:1360px}
.ss-head{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px}
.ss-head h1{font-family:'Space Grotesk',sans-serif;font-size:2rem;line-height:1.3;font-weight:600;margin:0;padding:0;color:#0F172A}
.ss-sub{color:#4B5563;font-size:.9rem;margin:0 0 4px}
.ss-crumb{color:#4B5563;font-size:.85rem;margin:0}
.ss-sid{display:inline-block;padding:1px 7px;border-radius:9px;background:#E0E7FF;color:#1E3A8A!important;text-decoration:none!important;font-weight:600;font-size:.8rem}
.ss-h1{font-family:'Space Grotesk',sans-serif!important;font-size:1.9rem!important;line-height:1.3!important;font-weight:600!important;letter-spacing:-.01em;margin:2px 0 4px!important;padding:0!important;color:#111827}
.ss-h3{font-family:'Space Grotesk',sans-serif!important;font-size:1.05rem!important;font-weight:600!important;margin:0 0 6px!important;padding:0!important}
.ss-label{text-transform:uppercase;letter-spacing:.08em;font-size:.72rem;color:#4B5563;margin:0 0 4px}
.ss-chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 10px;align-items:center}
.ss-chips span{background:#EEF2FF;color:#3730A3;border-radius:999px;padding:2px 10px;font-size:.8rem}
.ss-chips em{font-style:normal;color:#4B5563;font-size:.8rem;margin-left:4px}
.ss-muted{color:#4B5563;font-size:.85rem;margin:4px 0 0}
.ss-ctx{color:#374151;font-size:.88rem;margin:4px 0 6px}
.ss-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:6px 0 16px}
@media(max-width:900px){.ss-tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.ss-tile{background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:14px 18px}
.ss-tl{font-size:.78rem;color:#4B5563}.ss-tv{font-family:'Space Grotesk',sans-serif;font-size:1.9rem;font-weight:600;line-height:1.3}
.ss-tf{font-size:.78rem}.ss-tf a{color:#B91C1C}
.ss-pill{display:inline-block;font-size:.75rem;font-weight:600;border-radius:999px;padding:2px 9px;white-space:nowrap}
.ss-feed .ss-row{display:grid;grid-template-columns:110px minmax(0,1fr) 130px;gap:12px;padding:9px 0;border-top:1px solid #F1F5F9;font-size:.9rem;align-items:start}
.ss-feed a{color:#111827;text-decoration:none}.ss-feed a:hover{color:#1F4FD8;text-decoration:underline}
.ss-note{color:#4B5563;font-size:.8rem;margin-top:2px}.ss-when{color:#4B5563;font-size:.8rem;text-align:right}
.ss-scroll{overflow-x:auto}
.ss-deck thead th{background:#1E3A4C;color:#fff;padding:8px 10px}.ss-deck td{padding:10px}.ss-deck tbody tr:nth-child(even){background:#F8FAFC}.ss-ul{margin:0;padding-left:16px}.ss-ul li{margin:0 0 3px}.ss-alias{font-style:italic;color:#4B5563;font-size:.82rem}.ss-new{margin:4px 0 8px;padding-left:20px}.ss-new li{margin:0 0 6px;line-height:1.45}
.ss-table{width:100%;border-collapse:collapse;font-size:.88rem;min-width:520px}
.ss-table th{text-align:left;color:#4B5563;font-weight:500;font-size:.75rem;padding:6px 8px 6px 0;border-bottom:1px solid #E5E7EB}
.ss-table td{padding:9px 8px 9px 0;border-top:1px solid #F1F5F9;vertical-align:top}.ss-nw{white-space:nowrap;color:#4B5563}
.ss-mix{display:grid;grid-template-columns:92px minmax(0,1fr) 34px;gap:8px;align-items:center;font-size:.82rem;margin:6px 0}
.ss-bar{display:flex;height:8px;border-radius:4px;overflow:hidden;background:#F1F5F9}.ss-bar i{display:block;height:100%}
.ss-num{text-align:right;color:#4B5563}
.ss-key{font-size:.75rem;color:#4B5563;margin:8px 0 0}.ss-key i{display:inline-block;width:9px;height:9px;border-radius:2px;margin:0 4px 0 8px}
[data-testid="stMetric"]{border:1px solid #E5E7EB;border-radius:10px;padding:10px 14px;background:#fff}
.ss-table,.ss-table th,.ss-table td{border-left:0!important;border-right:0!important;background:transparent}
.ss-table{border:0!important}.ss-table th{white-space:nowrap;border-top:0!important}
p.ss-muted{font-size:.82rem!important;color:#4B5563!important}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.2rem}
section[data-testid="stSidebar"] [data-baseweb="input"] button{background:#1E293B!important}
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p{color:#CBD5E1!important}
[class*="st-key-rr_"] button > div{justify-content:flex-start}
[class*="st-key-rr_"] button p{text-align:left}
p.ss-key{font-size:.75rem!important}
section[data-testid="stSidebar"] [data-testid="stTextInputRootElement"], section[data-testid="stSidebar"] [data-testid="stTextInputRootElement"] *{background:#1E293B!important}
.ss-th{font-size:.75rem!important;color:#4B5563!important;margin:0!important;text-transform:uppercase;letter-spacing:.05em}
[class*="st-key-hist_row_"]{border-top:1px solid #E5E7EB;padding-top:6px}
/* dark sidebar */
section[data-testid="stSidebar"]{background:#0F172A}
section[data-testid="stSidebar"] *{color:#CBD5E1}
section[data-testid="stSidebar"] button{justify-content:flex-start;border-radius:8px;padding:6px 12px;min-height:38px}
section[data-testid="stSidebar"] button > div{justify-content:flex-start}
section[data-testid="stSidebar"] button:hover{background:#1E293B}
section[data-testid="stSidebar"] button:hover p{color:#fff}
section[data-testid="stSidebar"] [data-baseweb="input"],section[data-testid="stSidebar"] [data-baseweb="base-input"],section[data-testid="stSidebar"] input{background:#1E293B!important;border-color:#334155!important;color:#fff!important}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] *{color:#94A3B8}
[data-testid="stSidebarCollapseButton"] *, [data-testid="stSidebarHeader"] *{color:#CBD5E1!important}
.ss-brand{display:flex;align-items:center;gap:10px;margin:-8px 0 18px}
.ss-brand small{display:block;font-size:.78rem;color:#94A3B8!important;margin-top:2px;line-height:1.3}
.ss-brand span{font-family:'Space Grotesk',sans-serif;font-weight:600;font-size:1.35rem;color:#fff!important;letter-spacing:-.01em}
.ss-side-label{font-size:.68rem!important;line-height:1.4!important;letter-spacing:.08em;text-transform:uppercase;color:#94A3B8!important;margin:20px 0 8px 12px!important}
.ss-side-foot{margin-top:26px;border-top:1px solid #1E293B;padding-top:14px;display:flex;flex-direction:column;gap:6px;font-size:.82rem}
.ss-side-foot a{color:#7DD3FC!important;text-decoration:none}.ss-side-foot a:hover{text-decoration:underline}
.ss-side-foot p{color:#94A3B8!important;font-size:.75rem;margin:8px 0 0}
.ss-ml{display:none}
/* phones: Streamlit stacks every column; keep the profile actions in one row, turn tables into labelled cards */
@media(max-width:640px){
.block-container{padding-left:1rem;padding-right:1rem;padding-top:3.5rem}
.st-key-ss_actions [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important;gap:6px}
.st-key-ss_actions [data-testid="stColumn"]{min-width:0!important;width:auto!important;flex:1 1 0!important}
.st-key-ss_actions button{padding-left:6px;padding-right:6px}
.ss-scroll{overflow-x:visible}
.ss-table{min-width:0}
.ss-stack thead{display:none}.ss-stack tr{display:block;padding:10px 0;border-top:1px solid #E5E7EB}
.ss-stack td{display:block;border:0!important;padding:2px 0 2px 7.5em!important;position:relative}
.ss-stack td::before{content:attr(data-l);position:absolute;left:0;width:7em;color:#4B5563;font-size:.75rem;line-height:1.9}
.ss-stack td:first-child{padding-left:0!important;font-size:1rem}.ss-stack td:first-child::before{content:none}
.ss-srcs thead{display:none}.ss-srcs tr{display:flex;flex-wrap:wrap;gap:0 10px;padding:10px 0;border-top:1px solid #E5E7EB}
.ss-srcs td{border:0!important;padding:0!important;font-size:.8rem;color:#4B5563}
.ss-srcs td.ss-title{flex:1 1 100%;order:-1;font-size:.92rem;color:#111827;padding-bottom:2px!important}
.ss-srcs td[data-l]::before{content:attr(data-l) " ";}
.st-key-hist_head{display:none}
[class*="st-key-hist_row_"] [data-testid="stHorizontalBlock"]{flex-flow:row wrap!important;gap:6px 12px!important}
[class*="st-key-hist_row_"] [data-testid="stColumn"]{min-width:0!important;width:auto!important;flex:1 1 calc(50% - 12px)!important}
[class*="st-key-hist_row_"] [data-testid="stColumn"]:nth-child(-n+2),[class*="st-key-hist_row_"] [data-testid="stColumn"]:last-child{flex-basis:100%!important}
.ss-ml{display:block;font-size:.72rem;color:#4B5563;text-transform:uppercase;letter-spacing:.05em}
.ss-feed .ss-row{grid-template-columns:minmax(0,1fr)}.ss-when{text-align:left}
}
</style>
"""


# ------------------------------------------------------------------ helpers

def _secret(name, default=""):
    try:
        return st.secrets.get(name, default) or os.environ.get(name, default)
    except Exception:
        return os.environ.get(name, default)


def _chips(words, tail=""):
    return ("<div class='ss-chips'>" + "".join(f"<span>{html.escape(str(w))}</span>" for w in words)
            + (f"<em>{html.escape(tail)}</em>" if tail else "") + "</div>")


def _when(iso):
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().strftime("%b %-d, %Y %-I:%M %p")
    except ValueError:
        return str(iso)


def _demo():
    return str(_secret("SOURCESWEEP_DEMO")).strip().lower() in ("1", "true", "yes", "on")


def _max_runs():
    return DEMO_RUNS_PER_SESSION if _demo() else MAX_RUNS_PER_SESSION


def _max_days(limit):
    return min(limit, DEMO_MAX_DAYS) if _demo() else limit


def _demo_slot(now=None, per_hour=None):
    """Claim one run from the demo's hourly allowance shared by all visitors; False when it is used up."""
    now = time.time() if now is None else now
    per_hour = per_hour or int(_secret("SOURCESWEEP_DEMO_RUNS_PER_HOUR") or 20)
    with _demo_lock:
        _demo_runs[:] = [t for t in _demo_runs if now - t < 3600]
        if len(_demo_runs) >= per_hour:
            return False
        _demo_runs.append(now)
        return True


def _writable(path):
    if _demo():
        return False
    try:
        path.mkdir(parents=True, exist_ok=True)
        return os.access(path, os.W_OK)
    except OSError:
        return False


def load_profiles(root):
    out = []
    for f in sorted(Path(root).glob("*/profile.json")):
        try:
            cfg = json.loads(f.read_text())
        except ValueError:
            continue
        cfg.setdefault("name", f.parent.name)
        out.append({"slug": f.parent.name, "cfg": cfg, "folder": f.parent})
    return out


def run_summary(run_dir):
    """Counts for a saved report folder, from run.json or, for skill-made reports, the other files."""
    run_dir = Path(run_dir)
    s = {"date": run_dir.name[:10], "path": run_dir, "total": None, "direct": None, "context": None, "ran_at": None}
    try:
        if (run_dir / "run.json").exists():
            r = json.loads((run_dir / "run.json").read_text())
            s.update(total=r.get("total"), direct=r.get("direct"), context=r.get("context"), ran_at=r.get("ran_at"))
        if (run_dir / "sources.json").exists():
            d = json.loads((run_dir / "sources.json").read_text())
            s["total"] = s["total"] or len(d.get("items", []))
            s["ran_at"] = s["ran_at"] or d.get("generated_at")
        if s["direct"] is None and (run_dir / "screening.json").exists():
            scr = json.loads((run_dir / "screening.json").read_text())
            s["direct"] = sum(1 for v in scr.values() if v.get("rel") == 3)
            s["context"] = sum(1 for v in scr.values() if v.get("rel") == 2)
    except (ValueError, OSError):
        pass
    return s


def runs_for(folder):
    rdir = Path(folder) / "reports"
    if not rdir.exists():
        return []
    return [run_summary(d) for d in sorted(rdir.iterdir(), reverse=True) if (d / "report.html").exists()]


def files_of(folder):
    folder = Path(folder)
    return {n: (folder / n).read_bytes() for n in REPORT_FILES if (folder / n).exists()}


def downloads(files, stem, key, ts=None):
    """File names read <profile>_<kind>_<timestamp>, so saved files sort by profile, then type, then version."""
    ts = ts or _now_ts()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(f"{stem}_{ts}/{name}", data)
    items = [("Report (HTML)", files["report.html"], f"{stem}_report_{ts}.html", "text/html", "Opens in any browser. Print to PDF from there.")]
    if "sources.md" in files:
        items.append(("Source pack", files["sources.md"], f"{stem}_sources_{ts}.md", "text/markdown",
                      "Every source with its ID and link, to ask an AI assistant follow-up questions."))
    if "briefing.md" in files:
        items.append(("Briefing (.md)", files["briefing.md"], f"{stem}_briefing_{ts}.md", "text/markdown", None))
    items.append(("Everything (.zip)", buf.getvalue(), f"{stem}_all_{ts}.zip", "application/zip", None))
    cols = st.columns(4)
    for i, (label, data, fname, mime, tip) in enumerate(items):
        cols[i].download_button(label, data, fname, mime, key=f"dl{key}{i}", width="stretch", help=tip)


def show_report(html_bytes, height=1400):
    """A data: URL gives the report its own opaque origin, apart from the app."""
    st.iframe("data:text/html;base64," + base64.b64encode(html_bytes).decode(), height=height)


def split(text):
    return [x.strip() for x in text.replace("\n", ",").split(",") if x.strip()]


def make_slug(name, taken=()):
    """A folder name from a profile name, made unique against `taken` with -2, -3, ..."""
    base = "-".join("".join(ch if ch.isalnum() else " " for ch in str(name).lower()).split())[:60] or "profile"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def create_profile(cfg, folder_root, taken=()):
    """Write a new profile to folder_root/<slug>/profile.json and return its slug. Never overwrites a profile."""
    slug = make_slug(cfg.get("name"), set(taken) | {d.name for d in Path(folder_root).glob("*")})
    folder = Path(folder_root) / slug
    folder.mkdir(parents=True)
    (folder / "profile.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    return slug


def _session_root():
    """This browser session's own folder for profiles the app can't save to disk. It goes when the app restarts."""
    if "session_profiles_dir" not in st.session_state:
        st.session_state.session_profiles_dir = tempfile.mkdtemp(prefix="sourcesweep_profiles_")
    return Path(st.session_state.session_profiles_dir)


def all_profiles(root, session_dir=None):
    """Saved profiles, then the ones kept for this session only (marked session=True)."""
    return load_profiles(root) + ([dict(p, session=True) for p in load_profiles(session_dir)] if session_dir else [])


def delete_profile(folder, roots):
    """Remove a profile's folder (profile.json and its saved runs), only when it sits directly in one of roots."""
    folder = Path(folder).resolve()
    if not any(folder.parent == Path(r).resolve() for r in roots if r) or not (folder / "profile.json").is_file():
        raise ValueError(f"not a profile folder: {folder}")
    shutil.rmtree(folder)


def _deletable(p):
    """Profiles made in this browser session can be deleted; the ones the app was started with (the examples on the
    public demo, a team's saved profiles) are locked."""
    return bool(p.get("session")) or p["slug"] in st.session_state.get("made", set())


def _add_profile(cfg, root, can_save, profiles):
    """Create a profile, open it and list it in the sidebar. Where the app can't write files it is kept for this
    browser session, so it can still be picked again and re-run without retyping it."""
    session = not can_save
    if session and sum(1 for p in profiles if p.get("session")) >= MAX_SESSION_PROFILES:
        st.error(f"This session already has {MAX_SESSION_PROFILES} profiles.")
        return
    slug = create_profile(cfg, _session_root() if session else root, {p["slug"] for p in profiles})
    if not session:
        st.session_state.setdefault("made", set()).add(slug)
    st.session_state.page, st.session_state.profile, st.session_state.view = "profile", slug, None
    st.session_state.flash = (
        "Profile created for this session only: this app can't save files. Open **Profile** to download "
        "profile.json and keep it." if session else
        f"Profile saved to `{Path(root).name}/{slug}/profile.json`. On a hosted app, saved files are temporary: "
        "commit the file to your repo to keep it.")
    st.rerun()


class ScanProgress:
    """Turns the pipeline's progress messages into a share done and a short label for a progress bar.
    The weights are rough shares of a typical run's time; the bar never moves backwards."""
    W = {"search": .50, "links": .15, "screen": .22, "recheck": .05, "brief": .08}

    def __init__(self, cfg, ai):
        skip = set(cfg.get("skip_sources") or [])   # each database searched logs once when it finishes
        self.n = max(1, sum(1 for k in SOURCE_KEYS if k not in skip and (k not in OPT_IN or cfg.get(k))))
        self.ai, self.done, self.frac, self.label = ai, 0, 0.0, "Starting the scan"
        self.total = 1.0 if ai else self.W["search"] + self.W["links"]

    def update(self, msg):
        W, frac = self.W, None
        m = re.match(r"(\w+): (ok \(|FAILED|skipped)", msg)
        b = re.search(r"\((\d+)/(\d+)\)", msg)
        if msg.startswith("Searching sources"):
            frac, self.label = 0.01, "Searching databases"
        elif m and m.group(1) in SOURCE_KEYS:
            self.done = min(self.done + 1, self.n)
            frac, self.label = W["search"] * self.done / self.n, f"Searched {self.done} of {self.n} databases"
        elif msg.startswith("Checking every source"):
            frac, self.label = W["search"], "Checking every source's link"
        elif msg.startswith("links:"):
            frac, self.label = W["search"] + W["links"], "Links checked"
        elif msg.startswith("Screening relevance") and b:
            k, n = int(b.group(1)), int(b.group(2))
            frac, self.label = W["search"] + W["links"] + W["screen"] * (k - 1) / n, f"AI screening, batch {k} of {n}"
        elif msg.startswith("Re-checking") and b:
            k, n = int(b.group(1)), int(b.group(2))
            frac = W["search"] + W["links"] + W["screen"] + W["recheck"] * (k - 1) / n
            self.label = "Re-checking low scores with full abstracts"
        elif msg.startswith(("Writing the briefing", "No new relevant sources")):
            frac, self.label = 1 - W["brief"], "Writing the briefing"
        if frac is not None:
            self.frac = max(self.frac, min(frac / self.total, 0.99))
        return self.frac, self.label


def _elapsed(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s" if m else f"{s}s"


def _run(cfg, out, days, use_ai, history_dir=None):
    if st.session_state.runs >= _max_runs():
        st.error(f"This session has used its {_max_runs()} runs.")
        st.stop()
    if _demo():
        if not _demo_slot():
            st.error("The demo has reached its hourly limit across all visitors. Try again later, or install "
                     f"SourceSweep and run it yourself: {REPO_URL}")
            st.stop()
        days = min(int(days), DEMO_MAX_DAYS)
        cfg = dict(cfg, days=days)
    st.session_state.runs += 1
    tracker, start = ScanProgress(cfg, use_ai and screen.available()), time.time()
    bar = st.progress(0.0, text=f"{tracker.label} · 0%")
    with st.status(f"Scanning {cfg.get('name')}…", expanded=False) as status:
        def progress(msg):
            status.write(msg)
            frac, label = tracker.update(msg)
            bar.progress(frac, text=f"{label} · {frac:.0%}")
        summary = pipeline.run(cfg, out, days=days, use_ai=use_ai, history_dir=history_dir, progress=progress)
        status.update(label=f"Done in {_elapsed(time.time() - start)}", state="complete", expanded=False)
    bar.empty()
    return summary


# ------------------------------------------------------------------ sections

def _report_view():
    view = st.session_state.get("view")
    if not view:
        return False
    head, back = st.columns([5, 1])
    head.markdown(f"<p class='ss-label'>Report</p><h3 style='margin:0'>{html.escape(view['title'])}</h3>", unsafe_allow_html=True)
    if back.button("← Back", width="stretch"):
        st.session_state.view = None
        st.rerun()
    files = files_of(view["path"])
    if "report.html" not in files:
        st.error("This report folder has no report.html.")
        return True
    downloads(files, view["stem"], "view", view.get("ts"))
    show_report(files["report.html"])
    return True


PILL = {"green": ("#DCFCE7", "#166534"), "blue": ("#E0F2FE", "#075985"), "grey": ("#F3F4F6", "#374151")}
TAGC = {"Trial update": ("#FEF3C7", "#92400E"), "Trial": ("#E0E7FF", "#3730A3"), "Paper": ("#DBEAFE", "#1E40AF"),
        "Preprint": ("#DBEAFE", "#1E40AF"), "Filing": ("#F3E8FF", "#6B21A8"), "Press": ("#DCFCE7", "#166534"),
        "News": ("#F3F4F6", "#374151")}
SRC_HOME = {"trials": ("US trials", "https://clinicaltrials.gov/"), "eu_trials": ("EU trials (CTIS)", "https://euclinicaltrials.eu/"),
            "pubmed": ("PubMed", "https://pubmed.ncbi.nlm.nih.gov/"), "preprints": ("Preprints", "https://europepmc.org/"),
            "conferences": ("Conference abstracts", "https://sabcs.org/"),
            "fda": ("FDA device databases", "https://www.accessdata.fda.gov/scripts/cdrh/devicesatfda/index.cfm"),
            "sec": ("SEC filings", "https://www.sec.gov/edgar/search/"), "press": ("Trade press", "https://news.google.com/"),
            "news": ("News", "https://news.google.com/")}
e = html.escape


def _pill(text, colors):
    bg, fg = colors
    return f"<span class='ss-pill' style='background:{bg};color:{fg}'>{e(text)}</span>"


def _stage_colors(stage):
    s = stage.lower()
    if any(w in s for w in ("phase 3", "phase iii", "approved", "marketed", "priority", "registr", "bla", "nda")):
        return PILL["green"]
    if any(w in s for w in ("phase 2", "phase ii", "1/2", "1b/2")):
        return PILL["blue"]
    return PILL["grey"]


_CITE_RE = __import__("re").compile(r"\[((?:[SM]\d+\s*,?\s*)+)\]")


def _cited(text, lookup):
    """Escape text and turn [S#] / [M#] citations into chips linking to the source (title on hover)."""
    out, pos = "", 0
    for m in _CITE_RE.finditer(text or ""):
        out += e(text[pos:m.start()]).rstrip()
        for c in __import__("re").findall(r"[SM]\d+", m.group(1)):
            x = lookup.get(c)
            out += (f" <a class='ss-sid' href='{e(x.get('url', ''))}' target='_blank' title='{e(x.get('title', ''))}'>{c}</a>" if x
                    else f" <span class='ss-sid'>{c}</span>")
        pos = m.end()
    return out + e((text or "")[pos:])


def _md_bullets(md, lookup):
    """A briefing's bullet list as HTML with citation chips (bold **x** kept)."""
    items = [l.strip()[2:] for l in (md or "").splitlines() if l.strip().startswith(("- ", "* "))]
    bold = lambda h: __import__("re").sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", h)
    if not items:
        return f"<p>{bold(_cited(md, lookup))}</p>" if md else ""
    return "<ol class='ss-new'>" + "".join(f"<li>{bold(_cited(i, lookup))}</li>" for i in items) + "</ol>"


def _open(run, cfg, slug):
    st.session_state.view = {"path": run["path"], "title": f"{cfg['name']} · {run['name']}", "stem": _stem(cfg), "ts": _ts(run.get("ran_at"), run.get("name"))}
    st.rerun()


def _tile(label, value, foot, foot_color="#4B5563", value_color="#111827"):
    return (f"<div class='ss-tile'><div class='ss-tl'>{e(label)}</div><div class='ss-tv' style='color:{value_color}'>{e(str(value))}</div>"
            f"<div class='ss-tf' style='color:{foot_color}'>{foot}</div></div>")


def _verified_tile(links, n, state, ok, total, failed_html):
    """Every source found is opened once during the scan; every searched database must have answered too."""
    if links is None:
        return _tile("Databases searched", f"{ok} / {total}", "Source links not checked in this run" if state == "verified"
                     else f"Not reached: {failed_html}", foot_color="#4B5563" if state == "verified" else "#B91C1C")
    if state != "verified":
        foot, color = f"Not reached: {failed_html}", "#B91C1C"
    elif links["broken"]:
        foot, color = f"{links['broken']} broken link{'s' if links['broken'] != 1 else ''}: see the full report", "#B91C1C"
    else:
        foot = f"All {total} databases searched" + (f" · {links['unchecked']} not checkable" if links["unchecked"] else "")
        color = "#047857"
    return _tile("Sources verified", f"{links['ok']} / {n}", foot, foot_color=color)


def _overview(p, can_save, use_ai):
    cfg, slug = p["cfg"], p["slug"]
    rs = overview.runs(p["folder"])
    rout = overview.routine(rs)
    latest = rout[0] if rout else (rs[0] if rs else None)
    # Compare with the run saved just before it, a baseline (e.g. a year in review) included.
    after = [r for r in rs if latest and r["path"] != latest["path"] and str(r["ran_at"] or r["date"]) <= str(latest["ran_at"] or latest["date"])]
    prev = after[0] if after else None

    left, right = st.columns([2.4, 2], vertical_alignment="bottom")
    with left:
        st.markdown(f"<p class='ss-crumb'>Profiles / {e(cfg['name'])}</p><h1 class='ss-h1'>{e(cfg['name'])}</h1>", unsafe_allow_html=True)
        facts = [f"{cfg.get('days', 60)}-day window"]
        if cfg.get("cadence_days"):
            facts.append(f"runs every {cfg['cadence_days']} days")
        st.markdown(_chips(cfg.get("keywords", []), tail=" · ".join(facts)), unsafe_allow_html=True)
    with right, st.container(key="ss_actions"):
        b1, b2, b3 = st.columns(3)
        with b1.popover("Profile", width="stretch", icon=":material/tune:"):
            _profile_form(p, can_save)
        with b2.popover("Run now", width="stretch", icon=":material/play_arrow:"):
            run = _run_form(p, can_save, use_ai)
        if latest:
            b3.download_button("Save page", export_html(p, rs), f"{_stem(cfg)}_overview_{_ts(latest.get('ran_at'), latest.get('name') or latest.get('date'))}.html", "text/html",
                               key=f"save_{slug}", width="stretch", icon=":material/download:",
                               help="This overview as one HTML file to share: opens in any browser, links go to the original sources.")
    if run:
        folder = p["folder"]
        out = folder / "reports" / date.today().isoformat() if can_save else Path(tempfile.mkdtemp(prefix="scan_"))
        _run(run["cfg"], out, run["days"], run["ai"], history_dir=folder / "history" if can_save else None)
        st.session_state.view = {"path": out, "title": f"{cfg['name']} · {date.today().isoformat()}", "stem": _stem(cfg), "ts": _now_ts()}
        st.rerun()

    t1, t2 = st.tabs(["Overview", "Source list"])
    with t2:
        _source_list(p)
    with t1:
        _overview_main(p, cfg, slug, rs, latest, prev)


def _ts(ran_at=None, fallback=None):
    """Timestamp for file names, sortable and unique per run: YYYY-MM-DD_HHMM (UTC, as runs record it). Runs that
    recorded no time fall back to their folder name (e.g. 2026-12-08-baseline), which still sorts by date."""
    try:
        t = datetime.fromisoformat(str(ran_at).replace("Z", "+00:00"))
        if t.tzinfo:
            t = t.astimezone(timezone.utc)
        return t.strftime("%Y-%m-%d_%H%M")
    except (TypeError, ValueError):
        return str(fallback or date.today().isoformat())


def _now_ts():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M")


def _stem(cfg):
    """File names come from the profile's display name, not its folder (folders can be internal or client names)."""
    return re.sub(r"[^a-z0-9]+", "-", cfg.get("name", "profile").lower()).strip("-") or "profile"


def _fmt_day(d):
    return datetime.fromisoformat(d).strftime("%b %-d") if d else ""


def _overview_parts(p, rs, latest, prev):
    """Everything the overview shows, as data and HTML, so the page and its HTML export stay identical."""
    items, scr, status, brief = overview.load(latest)
    fig = overview.figures(items, scr)
    new_all, new_rel, changes = [], [], []
    if prev:
        pitems, _, _, _ = overview.load(prev)
        new_all, new_rel = overview.new_since(items, scr, pitems)
        changes = overview.trial_changes(items, pitems)
    state, ok, total, failed = overview.status_line(status)
    w = latest["window"] or ["", ""]
    fmt = _fmt_day
    failed_html = "; ".join(f"<a href='{SRC_HOME.get(k, (k, ''))[1]}' target='_blank'>{e(SRC_HOME.get(k, (k, ''))[0])} ↗</a>" for k in failed)
    tiles = [
        _tile("Sources screened", fig["total"], f"{e(fmt(w[0]))} – {e(fmt(w[1]))}"),
        _tile("Directly relevant", fig["direct"], f"{fig['context']} more as context"),
        _tile("New since last run", len(new_rel) if prev else "–",
              (f"{len(changes)} trial change{'s' if len(changes) != 1 else ''}" if prev else "First scan"), value_color="#1F4FD8"),
        _verified_tile(overview.link_counts(items), fig["total"], state, ok, total, failed_html),
    ]
    m = overview.mix(items, scr)
    top = max([x["total"] for x in m] or [1])
    bars = ""
    for x in m:
        segs = "".join(f"<i style='flex-grow:{x['by'][n]};background:{c}'></i>" for n, c in ((3, "#1F4FD8"), (2, "#93C5FD"), (1, "#CBD5E1"), (0, "#E5E7EB")) if x["by"][n])
        bars += (f"<div class='ss-mix'><span>{e(x['label'])}</span><div class='ss-bar' style='width:{x['total'] / top * 100:.0f}%'>{segs}</div>"
                 f"<span class='ss-num'>{x['total']}</span></div>")
    mix_html = bars + ("<p class='ss-key'><i style='background:#1F4FD8'></i>Direct <i style='background:#93C5FD'></i>Context "
                       "<i style='background:#CBD5E1'></i>Tangential</p>")
    run_labels = []
    for r in rs[:5]:
        used = (r["run"] or {}).get("profile") or {}
        eng = str((r["run"] or {}).get("engine", ""))
        how = r["kind"] or ("Claude session" if (not r["run"] or "Claude session" in eng) else "scheduled")
        run_labels.append(f"{fmt(r['date'])} · {how.split(',')[0]}" + (f" · {used['days']} days" if used.get("days") else ""))
    lookup = {i["sid"]: i for i in items}
    whats_new = overview.section(brief, screen.NEW_HEAD)
    new_html = ("<p class='ss-muted' style='margin:0 0 4px'>AI briefing, most important first</p>" + _md_bullets(whats_new, lookup)) if whats_new else ""
    rows = []
    for c in changes[:4]:
        i = c["item"]
        rows.append((_pill("Trial update", TAGC["Trial update"]),
                     f"<a href='{e(i['url'])}' target='_blank'>{e(i['title'][:110])}</a>: {e(c['field'])} {e(c['before'])} → {e(c['now'])}",
                     f"{e(i['sid'])} · registry"))
    for i in new_rel[: 10 - len(rows)]:
        tag = overview.TAG.get(i["kind"], "Source")
        note = scr.get(i["sid"], {}).get("note") or ""
        rows.append((_pill(tag, TAGC.get(tag, PILL["grey"])),
                     f"<a href='{e(i['url'])}' target='_blank'>{e(i['title'][:110])}</a>" + (f"<div class='ss-note'>{e(note)}</div>" if note else ""),
                     f"{e(i['sid'])} · {e(str(i.get('date', '')))}"))
    if not prev:
        feed_html = "<p class='ss-muted'>This is the first routine scan for this profile. Changes show here after the next one.</p>"
    elif rows:
        more = len(new_rel) + len(changes) - len(rows)
        feed_html = ("<div class='ss-feed'>" + "".join(f"<div class='ss-row'><div>{x}</div><div>{y}</div><div class='ss-when'>{z}</div></div>" for x, y, z in rows)
                     + "</div>" + f"<p class='ss-muted'>{len(new_all)} new sources in all{f'; {more} more relevant changes in the full report' if more > 0 else ''}.</p>")
    else:
        feed_html = f"<p class='ss-muted'>No new relevant sources or trial changes since {e(fmt(prev['date']))}.</p>"
    unchecked = [i for i in items if i.get("link") == "unchecked"]
    unchk_html = ("<p class='ss-muted' style='margin:0 0 6px'>These sites limit automated visits, so the check could not finish. "
                  "That says nothing about the sources: open each link to confirm it yourself.</p><ol class='ss-unchk'>"
                  + "".join(f"<li><b>{e(i['sid'])}</b> <a href='{e(i['url'])}' target='_blank'>{e(i['title'][:140])} ↗</a></li>" for i in unchecked)
                  + "</ol>") if unchecked else ""
    return {"items": items, "scr": scr, "brief": brief, "tiles": "<div class='ss-tiles'>" + "".join(tiles) + "</div>", "mix": mix_html,
            "n_unchecked": len(unchecked), "unchecked": unchk_html,
            "runs": run_labels, "new_html": new_html, "feed": feed_html, "n_feed": len(new_rel) + len(changes),
            "changed_title": f"What changed{' since ' + e(fmt(prev['date'])) if prev else ''}"}


def _overview_main(p, cfg, slug, rs, latest, prev):
    if not latest:
        st.info("Not scanned yet. Press Run now, or let the scheduled GitHub run make the first report.")
        return
    o = _overview_parts(p, rs, latest, prev)
    st.markdown(o["tiles"], unsafe_allow_html=True)
    if o["n_unchecked"]:
        with st.expander(f"{o['n_unchecked']} source link{'s' if o['n_unchecked'] != 1 else ''} couldn't be checked automatically: open them yourself"):
            st.markdown(o["unchecked"], unsafe_allow_html=True)
    a, b = st.columns([1, 1], gap="medium")
    with a, st.container(border=True):
        st.markdown("<h3 class='ss-h3'>Source mix</h3>" + o["mix"], unsafe_allow_html=True)
    with b, st.container(border=True):
        st.markdown("<h3 class='ss-h3'>Recent runs</h3>", unsafe_allow_html=True)
        for n, (r, label) in enumerate(zip(rs[:5], o["runs"])):
            if st.button(label, key=f"rr_{slug}_{n}", type="tertiary", width="stretch", icon=":material/description:"):
                _open(r, cfg, slug)

    with st.container(border=True):
        h, link = st.columns([4, 1], vertical_alignment="center")
        h.markdown(f"<h3 class='ss-h3'>{o['changed_title']}</h3>", unsafe_allow_html=True)
        if link.button("Open full report →", key=f"full_{slug}", type="tertiary", width="stretch"):
            _open(latest, cfg, slug)
        if o["new_html"]:
            st.markdown(o["new_html"], unsafe_allow_html=True)
        if not prev:
            st.markdown(o["feed"], unsafe_allow_html=True)
        else:
            with st.expander(f"New sources and trial changes ({o['n_feed']})", expanded=not o["new_html"]):
                st.markdown(o["feed"], unsafe_allow_html=True)

    with st.container(border=True):
        _assets_card(p, slug, latest, o["items"], o["brief"])


def _asset_rows(p, latest, items, brief):
    """Key-asset rows: the profile's master asset table (every program any run reported, ranked by stage) with
    programs new in the latest scan tagged; profiles without one use the latest briefing's table."""
    hist = p["folder"] / "history"
    am = master.load_assets(hist)
    by_mid = {x["mid"]: x for x in master.load(hist)["sources"].values()}
    if am["rows"]:
        fresh = master.new_assets(am, latest["name"])
        return [dict(r, src=master.latest_source(r, by_mid), new=r["id"] in fresh) for r in master.ranked(am)], by_mid
    lookup = {i["sid"]: i for i in items}
    head, raw = overview.assets_table(brief, keep_cites=True)
    col = {h.lower(): n for n, h in enumerate(head)}
    rows = [dict({f: overview.pick_field(r, col, f) for f in overview.FIELD_NAMES}, id="", src=None, new=False, last_updated="")
            for r in raw]
    rows.sort(key=lambda r: overview.stage_rank(master._plain(r["stage"])))
    return rows, lookup


_NEW = ("#DBEAFE", "#1E40AF")
ASSET_TITLE = ("<h3 class='ss-h3'>{title}{n} <span class='ss-muted' style='font-size:.8rem;font-weight:400'>"
               "every {what} reported so far, {order}</span></h3>")
DECK_TITLE = ("<h3 class='ss-h3' style='margin-top:18px'>By {unit} ({n}) <span class='ss-muted' style='font-size:.8rem;font-weight:400'>"
              "one row per {unit} with all its {many}, for slides</span></h3>")


def _titles(cfg, n_rows=None, n_groups=None):
    """Card headings for a profile's type (drug programs or diagnostic tests)."""
    L = overview.labels(cfg)
    dx = L["asset"] == "Test"
    head = ASSET_TITLE.format(title=e(L["title"]), n=f" ({n_rows})" if n_rows else "", what="test and use" if dx else "program",
                              order=L["order"])
    deck = DECK_TITLE.format(unit="test" if dx else "asset", n=n_groups or 0, many="uses" if dx else "trials")
    return head, deck


def _assets_table_html(rows, lookup, L=None):
    L = L or overview.LABELS["drug"]
    plain = master._plain

    def last_cell(r):
        x = r["src"]
        if not x:
            return ""
        return (f"<span class='ss-nw'>{e(str(x.get('date', '')))}</span><br><a href='{e(x.get('url', ''))}' target='_blank' "
                f"title='{e(x.get('title', ''))}' class='ss-sid'>{e(x.get('mid', ''))}</a>")
    heads = [L[k] for k in ("asset", "company", "mechanism", "stage", "trial", "result")] + ["Last mention"]
    trs = ""
    for r in rows:
        badge = "<br>" + _pill("New", _NEW) if r["new"] else ""
        cells = [f"<b>{e(plain(r['asset']))}</b>{badge}", e(plain(r["company"])), _cited(r["mechanism"], lookup), _cited(r["stage"], lookup),
                 _cited(r["trial"], lookup), _cited(r["result"], lookup), last_cell(r)]
        trs += "<tr>" + "".join(f"<td data-l='{e(h)}'>{c}</td>" for h, c in zip(heads, cells)) + "</tr>"
    ths = "".join(f"<th>{e(h)}</th>" for h in heads)
    return f"<div class='ss-scroll'><table class='ss-table ss-assets ss-stack'><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>"


def _deck_parts(rows, lookup, L=None):
    """The by-asset table as HTML, plus the same rows flat (for copy and CSV) and as Markdown."""
    L = L or overview.LABELS["drug"]
    plain = master._plain
    groups = overview.by_asset(rows)
    short = lambda stg: plain(stg).replace("Phase ", "Ph ")
    cols = [L["agent"], L["company"], L["stage"], L["mechanism"], L["trials"], L["results"]]
    trs, md = "", ["| " + " | ".join(cols) + " |", "|---|---|---|---|---|---|"]
    flat = [cols]
    for g in groups:
        ps = g["programs"]
        top = ps[0]
        new = " " + _pill("New", _NEW) if any(r["new"] for r in ps) else ""
        agent = (f"<b>{e(g['asset'])}</b>{new}" + (f"<div class='ss-alias'>{e(g['aliases'])}</div>" if g["aliases"] else "")
                 + f"<div class='ss-note'>{e(plain(g['company']))}</div>"
                 + f"<div style='margin-top:4px'>{_pill(plain(top['stage']), _stage_colors(plain(top['stage'])))}</div>")
        trials = "".join(f"<li><b>{e(short(r['stage']))}</b>: {_cited(r['trial'], lookup)}</li>" for r in ps if plain(r["trial"]))
        found = [r for r in ps if plain(r["result"]) and not plain(r["result"]).lower().startswith(("no results", "no new results"))]
        res = "".join(f"<li><b>{e(short(r['stage']))}</b>: {_cited(r['result'], lookup)}</li>" for r in found) or f"<li class='ss-muted'>{e(L['none'])}</li>"
        trs += (f"<tr><td>{agent}</td><td data-l='{e(L['mechanism'])}'>{_cited(g['mechanism'], lookup) or '<span class=ss-muted>Not stated</span>'}</td>"
                f"<td data-l='{e(L['trials'])}'><ul class='ss-ul'>{trials}</ul></td><td data-l='{e(L['results'])}'><ul class='ss-ul'>{res}</ul></td></tr>")
        cells = [g["asset"] + (f" ({g['aliases']})" if g["aliases"] else ""), plain(g["company"]), plain(top["stage"]),
                 plain(g["mechanism"]) or "Not stated",
                 "\n".join(f"{short(r['stage'])}: {plain(r['trial'])}" for r in ps if plain(r["trial"])),
                 "\n".join(f"{short(r['stage'])}: {plain(r['result'])}" for r in found) or L["none"]]
        flat.append(cells)
        md.append("| " + " | ".join(c.replace("|", "/").replace("\n", "<br>") for c in cells) + " |")
    ths = "".join(f"<th>{e(h)}</th>" for h in (L["agent"], L["mechanism"], L["trials"], L["results"]))
    table = f"<div class='ss-scroll'><table class='ss-table ss-deck ss-stack'><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>"
    return table, flat, md, len(groups)


def _assets_card(p, slug, latest, items, brief):
    """Key assets in the report's columns, then the same programs grouped one row per asset for slides."""
    rows, lookup = _asset_rows(p, latest, items, brief)
    plain = master._plain
    L = overview.labels(p["cfg"])
    head, _ = _titles(p["cfg"], len(rows))
    st.markdown(head, unsafe_allow_html=True)
    if not rows:
        st.markdown(f"<p class='ss-muted'>No {e(L['title'].lower())} table yet (it needs AI screening or a skill run).</p>", unsafe_allow_html=True)
        return
    st.markdown(_assets_table_html(rows, lookup, L), unsafe_allow_html=True)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([L[k] for k in ("asset", "company", "mechanism", "stage", "trial", "result")] + ["Last mention",
                "Source ID", "Source title", "Source link", "Last updated"])
    for r in rows:
        x = r["src"] or {}
        w.writerow([plain(r["asset"]), plain(r["company"]), plain(r["mechanism"]), plain(r["stage"]), plain(r["trial"]),
                    plain(r["result"]), x.get("date", ""), x.get("mid", ""), x.get("title", ""), x.get("url", ""), r.get("last_updated", "")])
    st.download_button("Download table (CSV)", buf.getvalue(), f"{_stem(p['cfg'])}_key_assets.csv", "text/csv", key=f"acsv_{slug}",
                       icon=":material/download:", help="Every row with its most recent source's title, link and ID.")
    st.caption(f"{L['rows'].capitalize()} a scan doesn't mention keep their last entry and sources. Hover a source ID for its title; "
               "click it to open the source. All sources are in the Source list tab.")
    table, flat, md, n = _deck_parts(rows, lookup, L)
    st.markdown(_titles(p["cfg"], len(rows), n)[1] + table, unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1.1, 1, 1.2], gap="small")
    with c1:
        _copy_button(flat, key=f"acopy_{slug}")
    buf = io.StringIO()
    csv.writer(buf).writerows(flat)
    c2.download_button("Download (CSV)", buf.getvalue(), f"{_stem(p['cfg'])}_assets_by_asset.csv", "text/csv", key=f"abcsv_{slug}",
                       icon=":material/download:", width="stretch")
    c3.download_button("Download (Markdown)", "\n".join(md) + "\n", f"{_stem(p['cfg'])}_assets_by_asset.md", "text/markdown",
                       key=f"amd_{slug}", icon=":material/download:", width="stretch")
    st.caption("Copy table pastes as a formatted table into PowerPoint, Word, Google Slides or Docs, and as cells into Excel or Sheets.")


def export_html(p, rs=None):
    """The profile's overview as one self-contained HTML page: header, tiles, what changed, source mix, recent runs,
    key assets and the by-asset table, with every source chip linking to the original. No app needed to open it."""
    cfg = p["cfg"]
    rs = overview.runs(p["folder"]) if rs is None else rs
    rout = overview.routine(rs)
    latest = rout[0] if rout else (rs[0] if rs else None)
    if not latest:
        return ""
    after = [r for r in rs if r["path"] != latest["path"] and str(r["ran_at"] or r["date"]) <= str(latest["ran_at"] or latest["date"])]
    prev = after[0] if after else None
    o = _overview_parts(p, rs, latest, prev)
    rows, lookup = _asset_rows(p, latest, o["items"], o["brief"])
    L = overview.labels(cfg)
    deck, _, _, n = _deck_parts(rows, lookup, L) if rows else ("", None, None, 0)
    a_head, d_head = _titles(cfg, len(rows), n)
    facts = [f"{cfg.get('days', 60)}-day window"] + ([f"runs every {cfg['cadence_days']} days"] if cfg.get("cadence_days") else [])
    css = CSS.replace("<style>", "").replace("</style>", "")
    card = "<section class='ss-card'>{}</section>"
    runs = "".join(f"<li>{e(x)}</li>" for x in o["runs"])
    feed = (f"<details{' open' if not o['new_html'] else ''}><summary>New sources and trial changes ({o['n_feed']})</summary>{o['feed']}</details>"
            if prev else o["feed"])
    body = (f"<p class='ss-crumb'>SourceSweep · profile snapshot, {e(date.today().strftime('%b %-d, %Y'))}</p>"
            f"<h1 class='ss-h1'>{e(cfg['name'])}</h1>" + _chips(cfg.get("keywords", []), tail=" · ".join(facts)) + o["tiles"]
            + (f"<details class='ss-card ss-unchk-box'><summary>{o['n_unchecked']} source link{'s' if o['n_unchecked'] != 1 else ''} "
               f"couldn't be checked automatically: open them yourself</summary>{o['unchecked']}</details>" if o["n_unchecked"] else "")
            + "<div class='ss-two'>" + card.format("<h3 class='ss-h3'>Source mix</h3>" + o["mix"])
            + card.format(f"<h3 class='ss-h3'>Recent runs</h3><ul class='ss-runs'>{runs}</ul>") + "</div>"
            + card.format(f"<h3 class='ss-h3'>{o['changed_title']}</h3>{o['new_html']}{feed}")
            + card.format(a_head
                          + (_assets_table_html(rows, lookup, L) + d_head + deck if rows else f"<p class='ss-muted'>No {e(L['title'].lower())} table yet.</p>")
                          + f"<p class='ss-muted'>{L['rows'].capitalize()} a scan doesn't mention keep their last entry and sources. Source IDs open the original source.</p>"))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(cfg['name'])} · SourceSweep snapshot {date.today().isoformat()}</title>
<style>{css}
body{{margin:0;background:#F8FAFC;color:#111827;font-family:'Source Sans 3','Source Sans Pro',-apple-system,'Segoe UI',Roboto,Arial,sans-serif}}
main{{max-width:1360px;margin:0 auto;padding:36px 28px 48px}}@media(max-width:640px){{main{{padding:20px 16px 32px}}}}
.ss-card{{background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:18px 20px;margin:0 0 16px}}
.ss-two{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}}@media(max-width:900px){{.ss-two{{grid-template-columns:1fr}}}}
.ss-runs{{list-style:none;margin:0;padding:0;font-size:.9rem}}.ss-runs li{{padding:6px 0;border-top:1px solid #F1F5F9}}
details summary{{cursor:pointer;color:#374151;font-size:.9rem;margin:8px 0}}
footer{{color:#6B7280;font-size:.8rem;margin-top:8px}}footer a{{color:#1F4FD8}}
@media print{{body{{background:#fff}}.ss-card{{break-inside:avoid}}details{{display:block}}}}
</style></head><body><main>{body}
<footer>Made with <a href="{REPO_URL}">SourceSweep</a>. Every claim cites a numbered source; check the cited sources before relying on a finding.</footer>
</main></body></html>"""


def _copy_button(rows, key):
    """A button that copies a table to the clipboard as HTML (keeps the table when pasted into slides or docs) and
    as tab-separated text (cells in a spreadsheet)."""
    import streamlit.components.v1 as components
    cell = lambda c: html.escape(str(c)).replace("\n", "<br>")
    table = ("<table border='1' style='border-collapse:collapse;font-family:Arial;font-size:11pt'><thead><tr>"
             + "".join(f"<th style='background:#1E3A4C;color:#fff;text-align:left;padding:4px'>{cell(h)}</th>" for h in rows[0])
             + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td style='vertical-align:top;padding:4px'>{cell(c)}</td>" for c in r) + "</tr>"
                                                for r in rows[1:]) + "</tbody></table>")
    tsv = "\n".join("\t".join('"' + str(c).replace('"', '""') + '"' if ("\n" in str(c) or "\t" in str(c)) else str(c) for c in r) for r in rows)
    components.html(f"""<button id="b" style="font:500 14px 'Source Sans Pro',sans-serif;width:100%;min-height:40px;border:1px solid #D1D5DB;
border-radius:8px;background:#fff;color:#111827;cursor:pointer">⧉ Copy table</button>
<script>
const H = {json.dumps(table)}, T = {json.dumps(tsv)}, b = document.getElementById("b");
b.onclick = async () => {{
  try {{ await navigator.clipboard.write([new ClipboardItem({{"text/html": new Blob([H], {{type: "text/html"}}),
                                                          "text/plain": new Blob([T], {{type: "text/plain"}})}})]); b.textContent = "✓ Copied"; }}
  catch (e) {{ try {{ await navigator.clipboard.writeText(T); b.textContent = "✓ Copied as text"; }} catch (e2) {{ b.textContent = "Copy blocked: use Download"; }} }}
  setTimeout(() => b.textContent = "⧉ Copy table", 2500);
}};
</script>""", height=44)


def _source_list(p):
    """The profile's master source list: every source any run found, with stable M# IDs."""
    m = master.load(p["folder"] / "history")
    srcs = sorted(m["sources"].values(), key=lambda x: int(x["mid"][1:]), reverse=True)
    if not srcs:
        st.info("No master source list yet. It builds from the first saved run.")
        return
    c1, c2, c3 = st.columns([2, 2, 3])
    kinds = sorted({x["kind"] for x in srcs})
    pick = c1.multiselect("Type", kinds, kinds, format_func=lambda k: master.KIND.get(k, k), key=f"sl_k_{p['slug']}")
    rel = c2.selectbox("Relevance", ["Direct and context", "Direct only", "All"], key=f"sl_r_{p['slug']}")
    q = c3.text_input("Search titles and notes", key=f"sl_q_{p['slug']}")
    keep = {"Direct and context": (2, 3), "Direct only": (3,), "All": (0, 1, 2, 3, None)}[rel]
    rows = [x for x in srcs if x["kind"] in pick and x.get("rel") in keep
            and (not q or q.lower() in (x.get("title", "") + " " + (x.get("note") or "")).lower())]
    st.markdown(f"<p class='ss-muted'>{len(rows)} of {len(srcs)} sources from {len(m['runs'])} run{'s' if len(m['runs']) != 1 else ''}. "
                "M# IDs stay the same across runs; the Key assets table cites them.</p>", unsafe_allow_html=True)
    trs = "".join(
        f"<tr id='{e(x['mid'])}' class='ss-src'><td class='ss-nw ss-meta'><b>{e(x['mid'])}</b></td><td class='ss-meta'>{e(master.KIND.get(x['kind'], x['kind']))}</td>"
        f"<td class='ss-nw ss-meta'>{e(str(x.get('date', '')))}</td><td class='ss-meta'>{e(master.REL.get(x.get('rel'), ''))}</td>"
        f"<td class='ss-title'><a href='{e(x.get('url', ''))}' target='_blank'>{e(x.get('title', '')[:160])}</a>"
        + (f"<div class='ss-note'>{e(x['note'])}</div>" if x.get("note") else "")
        + f"</td><td class='ss-nw' data-l='First seen'>{e(x.get('first_seen', ''))}</td></tr>" for x in rows[:500])
    st.markdown("<div class='ss-scroll'><table class='ss-table ss-srcs'><thead><tr><th>ID</th><th>Type</th><th>Date</th><th>Relevance</th>"
                f"<th>Source</th><th>First seen</th></tr></thead><tbody>{trs}</tbody></table></div>", unsafe_allow_html=True)
    if len(rows) > 500:
        st.caption(f"Showing the newest 500; narrow the filters or download the full list.")
    f = p["folder"] / "history" / master.MD_FILE
    if f.exists():
        st.download_button("Download source list (.md)", f.read_bytes(), f"{p['slug']}_sources_master.md", "text/markdown",
                           key=f"sl_dl_{p['slug']}", icon=":material/download:")


SOURCE_KEYS = ("trials", "eu_trials", "pubmed", "preprints", "conferences", "fda", "sec", "press", "news")


def _profile_form(p, can_save):
    """Edit the profile's settings in place; saved to profile.json (and offered as a download)."""
    cfg, slug = p["cfg"], p["slug"]
    with st.form(f"prof_{slug}", border=False):
        name = st.text_input("Name", cfg.get("name", ""))
        kws = st.text_area("Search keywords (one per line)", "\n".join(cfg.get("keywords", [])), height=160,
                           help="Only your own keywords. Gene symbols, protein names, mechanisms, drug code names.")
        context = st.text_area("Reader and scope", cfg.get("context", ""), height=110, placeholder=EX["context"])
        c1, c2 = st.columns(2)
        days = c1.number_input("Lookback (days)", 7, 400, int(cfg.get("days") or 60))
        cadence = c2.number_input("Schedule every (days, 0 = off)", 0, 120, int(cfg.get("cadence_days") or 0))
        c3, c4 = st.columns(2)
        rtext = c3.text_input("Papers must mention", cfg.get("restrict", {}).get("text", ""), placeholder=EX["text"])
        rcond = c4.text_input("Trials limited to", cfg.get("restrict", {}).get("condition", ""), placeholder=EX["condition"],
                              help="Trials that name one of your keywords as their intervention are kept whatever their condition.")
        srcs = st.multiselect("Databases", SOURCE_KEYS, _picked(cfg), format_func=lambda k: SRC_HOME[k][0],
                              help="FDA device databases are off unless chosen: they matter to diagnostics and device profiles.")
        saved = st.form_submit_button("Save profile", type="primary", width="stretch", disabled=not can_save)
    new = dict(cfg, name=name.strip() or cfg.get("name", slug), keywords=split(kws), context=context.strip(), days=int(days),
               restrict={k: v.strip() for k, v in (("text", rtext), ("condition", rcond)) if v.strip()})
    new.pop("cadence_days", None)
    if cadence:
        new["cadence_days"] = int(cadence)
    new = _sources_cfg(new, srcs)
    new.pop("slug", None)
    text = json.dumps(new, indent=2, ensure_ascii=False)
    if saved:
        if not new["keywords"]:
            st.error("Add at least one keyword.")
        else:
            (p["folder"] / "profile.json").write_text(text + "\n")
            st.success("Saved. On a hosted app this copy is temporary: download profile.json and commit it to keep it.")
            st.rerun()
    if not can_save:
        st.caption("This app can't save files. Download the edited profile and commit it to your repo.")
    st.download_button("Download profile.json", text, f"{slug}.json", "application/json", width="stretch", key=f"pdl_{slug}")
    if _deletable(p):
        if st.button("Delete profile", key=f"pdel_{slug}", width="stretch", icon=":material/delete:"):
            _confirm_delete(p)
    else:
        st.caption(":material/lock: This profile is locked: only profiles you create here can be deleted.")


@st.dialog("Delete this profile?")
def _confirm_delete(p):
    name = p["cfg"].get("name", p["slug"])
    st.markdown(f"**{e(name)}** and its saved runs will be removed. This can't be undone."
                + ("" if p.get("session") else " Download profile.json first if you might want it again."))
    c1, c2 = st.columns(2)
    if c1.button("Delete", type="primary", width="stretch", key=f"pdel_yes_{p['slug']}"):
        delete_profile(p["folder"], [st.session_state.get("_root"), st.session_state.get("session_profiles_dir")])
        st.session_state.get("made", set()).discard(p["slug"])
        st.session_state.pop("profile", None)
        st.session_state.page, st.session_state.view = "profile", None
        st.session_state.flash = f"Deleted the profile {name}."
        st.rerun()
    if c2.button("Cancel", width="stretch", key=f"pdel_no_{p['slug']}"):
        st.rerun()


OPT_IN = ("fda",)  # databases a profile turns on ("fda": true), not off


def _picked(cfg):
    """Databases a profile searches: every default one it doesn't skip, plus the opt-in ones it turns on."""
    skip = set(cfg.get("skip_sources") or [])
    return [k for k in SOURCE_KEYS if k not in skip and (k not in OPT_IN or cfg.get(k))]


def _sources_cfg(cfg, srcs):
    """The profile keys for a database selection: skip_sources for defaults left out, true/false for opt-ins."""
    out = {k: v for k, v in cfg.items() if k not in ("skip_sources",) + OPT_IN}
    skip = [k for k in SOURCE_KEYS if k not in srcs and k not in OPT_IN]
    if skip:
        out["skip_sources"] = skip
    for k in OPT_IN:
        if k in srcs:
            out[k] = True
    return out


def _run_form(p, can_save, use_ai):
    """Settings for one run; they don't change the profile. Each run saves the settings it used in run.json."""
    cfg, slug = p["cfg"], p["slug"]
    with st.form(f"run_{slug}", border=False):
        days = st.number_input("Lookback (days)", 7, _max_days(400), min(int(cfg.get("days") or 60), _max_days(400)), key=f"rd_{slug}")
        srcs = st.multiselect("Databases", SOURCE_KEYS, _picked(cfg), format_func=lambda k: SRC_HOME[k][0], key=f"rs_{slug}")
        ai = st.toggle("AI screening and briefing", value=use_ai, disabled=not use_ai, key=f"ra_{slug}",
                       help=None if use_ai else "Add an Anthropic API key in the sidebar to turn this on.")
        go = st.form_submit_button("Run scan", type="primary", width="stretch",
                                   disabled=st.session_state.runs >= _max_runs() or not srcs)
    st.caption("These settings apply to this run only and are saved with its report."
               + ("" if can_save else " The result is shown here but not saved."))
    if not go:
        return None
    run_cfg = dict(_sources_cfg(cfg, srcs), slug=slug, days=int(days))
    return {"cfg": run_cfg, "days": int(days), "ai": ai}


def _new_profile(root, can_save, profiles):
    st.caption("A profile is just your search keywords, plus an optional scope note. Nothing is added for you. "
               "The grey text in each field is only an example. Once created, it is listed in the sidebar"
               + (", for this session only: this app can't save files, so download profile.json to keep it." if not can_save else "."))
    with st.form("newprofile", border=False):
        name = st.text_input("Name", placeholder=EX["name"])
        kws = st.text_area("Search keywords (comma or line separated)", height=100, placeholder=EX["keywords"],
                           help="Gene symbols, protein names, mechanisms, drug code names. Avoid single common words.")
        context = st.text_area("Reader and scope", height=100, placeholder=EX["context"])
        c1, c2, c3, c4 = st.columns(4)
        days = c1.number_input("Lookback (days)", 7, 120, 60)
        cadence = c2.number_input("Schedule every (days, 0 = off)", 0, 120, 14)
        rtext = c3.text_input("Papers must mention", placeholder=EX["text"], help="Optional. Every paper and preprint must contain this word.")
        rcond = c4.text_input("Trials limited to", placeholder=EX["condition"], help="Optional. Trials must list this condition.")
        submitted = st.form_submit_button("Create profile", type="primary")
    if submitted:
        keywords = split(kws)
        if not (name and keywords):
            st.error("Add a name and at least one keyword.")
            return
        cfg = {"name": name.strip(), "keywords": keywords, "days": int(days), "context": context.strip(),
               "restrict": {k: v.strip() for k, v in (("text", rtext), ("condition", rcond)) if v.strip()}}
        if cadence:
            cfg["cadence_days"] = int(cadence)
        _add_profile(cfg, root, can_save, profiles)


def _adhoc_tab(use_ai, root, can_save, profiles):
    left, right = st.columns([1, 2], gap="large")
    with left:
        name = st.text_input("Name", placeholder=EX["name"], key="adhoc_name")
        kws = st.text_area("Search keywords", height=110, placeholder=EX["keywords"], key="adhoc_kws")
        context = st.text_area("Reader and scope (steers relevance screening)", height=110, placeholder=EX["context"], key="adhoc_ctx")
        c1, c2 = st.columns(2)
        rtext = c1.text_input("Papers must mention", placeholder=EX["text"], key="adhoc_rt")
        rcond = c2.text_input("Trials limited to", placeholder=EX["condition"], key="adhoc_rc")
        days = st.slider("Look back (days)", 7, _max_days(ADHOC_MAX_DAYS), min(60, _max_days(ADHOC_MAX_DAYS)), key="adhoc_days",
                         help="Up to a year. Longer lookbacks find more sources, so screening takes longer and costs more.")
        go = st.button("Run scan", type="primary", width="stretch",
                       disabled=not split(kws) or st.session_state.runs >= _max_runs())
        if st.button("Save as profile", width="stretch", icon=":material/bookmark_add:", disabled=not (name.strip() and split(kws)),
                     help="Keep these settings as a profile in the sidebar, to re-run later and track changes between runs."):
            _add_profile({"name": name.strip(), "keywords": split(kws), "days": int(days), "context": context.strip(),
                          "restrict": {k: v.strip() for k, v in (("text", rtext), ("condition", rcond)) if v.strip()}},
                         root, can_save, profiles)
        st.caption("Sources are public APIs and feeds, searched on a best-effort basis. Check cited sources before relying on a finding.")
    with right:
        if go:
            cfg = {"name": name or "Custom scan", "keywords": split(kws), "context": context,
                   "restrict": {k: v for k, v in (("text", rtext), ("condition", rcond)) if v}}
            out = Path(tempfile.mkdtemp(prefix="scan_"))
            summary = _run(cfg, out, days, use_ai)
            st.session_state.adhoc = {"files": files_of(out), "summary": summary, "stem": "scan", "ts": _now_ts()}
        res = st.session_state.get("adhoc")
        if res:
            s = res["summary"]
            failed = {k: v for k, v in s["status"].items() if not str(v).startswith(("ok", "skipped"))}
            if failed:
                st.warning("Some sources failed: " + "; ".join(f"{k} ({v})" for k, v in failed.items()))
            m = st.columns(3)
            m[0].metric("Sources", s["total"])
            m[1].metric("Directly relevant", s["direct"])
            m[2].metric("Context", s["context"])
            downloads(res["files"], res["stem"], "adhoc", res.get("ts"))
            show_report(res["files"]["report.html"])
        else:
            st.info("Enter keywords and run a one-off scan. To keep a scan and re-run it, add a profile instead.")


def _run_kind(r):
    run = {}
    try:
        run = json.loads((Path(r["path"]) / "run.json").read_text())
    except (OSError, ValueError):
        return "Claude session"
    kind = run.get("kind")
    return kind.split(",")[0].capitalize() if kind else "Scheduled"


def _when_tz(iso):
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().strftime("%b %-d, %Y · %-I:%M %p %Z")
    except ValueError:
        return str(iso)


def _history_tab(profiles):
    rows = [(p, r) for p in profiles for r in runs_for(p["folder"])]
    if not rows:
        st.info("No saved reports yet. Scheduled GitHub runs (or `sourcesweep run profiles/<name>`) save them here.")
        return
    rows.sort(key=lambda x: str(x[1]["ran_at"] or x[1]["date"]), reverse=True)
    widths = [1.4, 2.2, 1.4, 0.8, 1, 0.8, 1]
    head = st.container(key="hist_head").columns(widths, vertical_alignment="center")
    for c, t in zip(head, ("Profile", "Run", "Type", "Sources", "Directly relevant", "Context", "")):
        c.markdown(f"<p class='ss-th'>{t}</p>", unsafe_allow_html=True)
    for n, (p, r) in enumerate(rows):
        with st.container(key=f"hist_row_{n}"):
            c = st.columns(widths, vertical_alignment="center")
            c[0].markdown(f"**{html.escape(p['cfg']['name'])}**")
            c[1].markdown(html.escape(_when_tz(r["ran_at"]) if r["ran_at"] else f"{r['date']} (time not recorded)"))
            c[2].markdown(f"<span class='ss-ml'>Type</span>{html.escape(_run_kind(r))}", unsafe_allow_html=True)
            for i, k, lab in ((3, "total", "Sources"), (4, "direct", "Directly relevant"), (5, "context", "Context")):
                c[i].markdown(f"<span class='ss-ml'>{lab}</span>" + ("–" if r[k] is None else str(r[k])), unsafe_allow_html=True)
            if c[6].button("Open", key=f"hist_open_{n}", type="primary", width="stretch"):
                st.session_state.view = {"path": r["path"], "title": f"{p['cfg']['name']} · {r['path'].name}", "stem": _stem(p["cfg"]), "ts": _ts(r.get("ran_at"), r["path"].name)}
                st.rerun()


# ------------------------------------------------------------------ app

def _close_sidebar_on_phone():
    """On a phone the sidebar covers the page, and Streamlit leaves it open after you pick a page. Close it."""
    import streamlit.components.v1 as components
    components.html("""<script>
const w = window.parent, b = w.document.querySelector('[data-testid="stSidebarCollapseButton"] button');
if (b && w.matchMedia("(max-width: 768px)").matches) b.click();
</script>""", height=0)


def _sidebar(profiles, title, subtitle=""):
    page = st.session_state.page
    active = page if page != "profile" else f"p_{st.session_state.get('profile', '')}"
    st.markdown(f"<style>.st-key-nav_{active} button{{background:#1E293B!important}}.st-key-nav_{active} button p{{color:#fff!important;font-weight:600}}</style>",
                unsafe_allow_html=True)
    with st.sidebar:
        st.markdown(f"<div class='ss-brand'>{LOGO_DARK}<div><span>{html.escape(title.replace('™', ''))}</span>"
                    + (f"<small>{html.escape(subtitle)}</small>" if subtitle else "") + "</div></div>", unsafe_allow_html=True)
        for key, label, icon in (("adhoc", "One-off scan", ":material/search:"), ("history", "Run history", ":material/history:")):
            if st.button(label, key=f"nav_{key}", type="tertiary", width="stretch", icon=icon):
                st.session_state.page, st.session_state.view = key, None
                st.session_state._close_nav = True
                st.rerun()
        st.markdown("<p class='ss-side-label'>Profiles</p>", unsafe_allow_html=True)
        for p in profiles:
            locked = _demo() and not _deletable(p)
            if st.button(p["cfg"]["name"], key=f"nav_p_{p['slug']}", type="tertiary", width="stretch",
                         icon=":material/schedule:" if p.get("session") else (":material/lock:" if locked else None),
                         help="Kept for this session only. Open Profile to download profile.json and keep it." if p.get("session")
                         else ("Example profile: you can run it, not change or delete it." if locked else None)):
                st.session_state.page, st.session_state.profile, st.session_state.view = "profile", p["slug"], None
                st.session_state._close_nav = True
                st.rerun()
        if st.button("New profile", key="nav_new", type="tertiary", width="stretch", icon=":material/add:"):
            st.session_state.page, st.session_state.view = "new", None
            st.session_state._close_nav = True
            st.rerun()
        st.markdown("<p class='ss-side-label'>AI screening</p>", unsafe_allow_html=True)
        if _demo() or not _secret("ANTHROPIC_API_KEY"):
            key_in = st.text_input("Anthropic API key", type="password", key="user_api_key",
                                   help="Used only in this session to screen sources and write the briefing. Not stored.")
            # Per session, never os.environ: on a hosted copy that would hand this key to every visitor.
            screen.use_key(key_in)
        use_ai = st.toggle("Screen and write briefings with AI", value=screen.available(), disabled=not screen.available())
        st.caption("Without a key, sources get keyword scores and no written briefing." if not screen.available()
                   else f"Model: {screen.model()} · runs this session: {st.session_state.runs} of {_max_runs()}")
        st.markdown(
            f"<div class='ss-side-foot'><a href='{REPO_URL}' target='_blank'>Source code on GitHub ↗</a>"
            f"<a href='{REPO_URL}/tree/main/docs' target='_blank'>Docs ↗</a>"
            f"<a href='{REPO_URL}/blob/main/CHANGELOG.md' target='_blank'>What's new ↗</a>"
            f"<a href='{REPO_URL}/issues' target='_blank'>Report an issue ↗</a>"
            f"<p>SourceSweep™ v{__version__} · open source (AGPL-3.0): the full source of this app is at the link above. "
            f"Built by Tegan Anderes / Anderes Lab Solutions.</p></div>", unsafe_allow_html=True)
    return use_ai


def main(profiles_dir=None, title="SourceSweep™", subtitle="Cited competitive landscape scans for biotech"):
    st.set_page_config(page_title=title.replace("™", ""), page_icon=str(Path(__file__).with_name("logo.png")), layout="wide")
    for key in ("ANTHROPIC_API_KEY", "SOURCESWEEP_EMAIL", "SOURCESWEEP_MODEL"):
        if _secret(key) and not os.environ.get(key):
            os.environ[key] = _secret(key)
    if _demo():   # a public demo never spends the host's key: visitors bring their own
        os.environ.pop("ANTHROPIC_API_KEY", None)
    password = _secret("APP_PASSWORD")
    if password and not st.session_state.get("authed"):
        st.markdown(CSS, unsafe_allow_html=True)
        st.markdown(f"<div class='ss-head'>{LOGO}<h1>{html.escape(title)}</h1></div>", unsafe_allow_html=True)
        entered = st.text_input("Password", type="password")
        if entered and hmac.compare_digest(entered, password):
            st.session_state.authed = True
            st.rerun()
        elif entered:
            st.error("Incorrect password.")
        st.stop()
    st.session_state.setdefault("runs", 0)
    st.session_state.setdefault("page", "profile")
    root = Path(profiles_dir or os.environ.get("SOURCESWEEP_PROFILES") or "profiles").resolve()
    st.session_state._root = str(root)
    profiles = all_profiles(root, st.session_state.get("session_profiles_dir"))
    if not profiles and st.session_state.page == "profile":
        st.session_state.page = "new"   # an empty (or missing) profiles folder, or the last profile just deleted
    if "profile" not in st.session_state and profiles:
        latest = sorted(profiles, key=lambda p: max((str(r["ran_at"] or r["date"]) for r in runs_for(p["folder"])), default=""), reverse=True)
        st.session_state.profile = latest[0]["slug"]

    st.markdown(CSS, unsafe_allow_html=True)
    use_ai = _sidebar(profiles, title, subtitle)
    if st.session_state.pop("_close_nav", False):
        _close_sidebar_on_phone()
    if _demo():
        st.info(f"Public demo. Nothing is saved (profiles you create last for this visit only), scans look back at most {DEMO_MAX_DAYS} days and each visit gets "
                f"{DEMO_RUNS_PER_SESSION} runs. Paste your own Anthropic API key in the sidebar for AI screening and "
                f"the written briefing; without one, sources get keyword scores. To run your own profiles, install "
                f"SourceSweep from {REPO_URL}.", icon=":material/info:")
    if _report_view():
        return
    flash = st.session_state.pop("flash", None)
    if flash:
        st.success(flash, icon=":material/check_circle:")
    page = st.session_state.page
    if page == "adhoc":
        st.markdown("<h1 class='ss-h1'>One-off scan</h1>", unsafe_allow_html=True)
        _adhoc_tab(use_ai, root, _writable(root), profiles)
    elif page == "history":
        st.markdown("<h1 class='ss-h1'>Run history</h1>", unsafe_allow_html=True)
        _history_tab(profiles)
    elif page == "new" or not profiles:
        st.markdown("<h1 class='ss-h1'>New profile</h1>", unsafe_allow_html=True)
        if not profiles:
            st.info(f"No profiles yet. Add a folder with a profile.json to `{root}`, or create one here.")
        _new_profile(root, _writable(root), profiles)
    else:
        p = next((x for x in profiles if x["slug"] == st.session_state.get("profile")), profiles[0])
        _overview(p, bool(p.get("session")) or _writable(root), use_ai)
