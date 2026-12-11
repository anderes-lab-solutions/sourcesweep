"""Offline tests on synthetic sources: no network, no API key needed.

    python -m pytest -q
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from sourcesweep import pipeline, scanner, screen, track

ROOT = Path(__file__).resolve().parent.parent
CFG = {"name": "Test target", "slug": "test", "keywords": ["TGT1", "target one", "TGT1 inhibitor"],
       "context": "Reader follows TGT1 therapeutics.", "restrict": {}}


def trial(nct, title, status="RECRUITING", enrollment=40, **kw):
    return {"kind": "trial", "id": nct, "url": f"https://clinicaltrials.gov/study/{nct}", "title": title,
            "date": "2026-11-01", "venue": "Acme Bio", "abstract": "A study of a TGT1 inhibitor.", "status": status,
            "phases": ["PHASE1"], "enrollment": enrollment, "start": "2026-01", "primary_completion": "2027-06",
            "conditions": ["Solid tumor"], "interventions": ["DRUG: ACM-1"], "endpoints": ["DLTs"], **kw}


def items():
    return [
        trial("NCT00000001", "ACM-1, a TGT1 inhibitor, in solid tumors"),
        trial("NCT00000002", "Basket study in solid tumors"),
        {"kind": "paper", "id": "111", "url": "https://pubmed.ncbi.nlm.nih.gov/111/", "title": "Target one drives resistance",
         "date": "2026 Oct", "venue": "J Test", "abstract": "We show TGT1 ...", "authors": "Doe J et al."},
        {"kind": "news", "id": "n1", "url": "https://example.com/n1", "title": "Unrelated market news",
         "date": "2026-11-02", "venue": "Example", "abstract": ""},
    ]


def write_pack(out, its=None):
    its = its or items()
    for it in its:
        it["matched"] = scanner.matched(CFG, it)
    scanner.write(dict(CFG), its, {"trials": "ok (2)", "pubmed": "ok (1)", "news": "ok (1)"}, "2026-09-25", "2026-11-24", out)
    return json.loads((out / "sources.json").read_text())["items"]


def test_write_assigns_ids_and_files(tmp_path):
    its = write_pack(tmp_path)
    assert [i["sid"] for i in its] == ["S1", "S2", "S3", "S4"]
    for f in ("index.md", "sources.md", "sources.json"):
        assert (tmp_path / f).exists()
    assert "[S1]" in (tmp_path / "sources.md").read_text()


def test_keyword_screen_and_briefing_render(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    its = write_pack(tmp_path)
    scr = screen.screen(CFG, its, screen.Usage())
    assert scr["S1"]["rel"] == 2 and scr["S4"]["rel"] == 0 and scr["S1"]["by"] == "keyword"
    md = screen.briefing(CFG, its, scr, {"trials": "ok (2)"}, ["2026-09-25", "2026-11-24"])
    assert "No AI screening" in md and "| S1 | trial | 2 |" in md
    (tmp_path / "briefing.md").write_text(md)
    (tmp_path / "screening.json").write_text(json.dumps(scr))
    html = scanner.render(tmp_path).read_text()
    assert "sourcesweep" in html and "Test target" in html


def test_last_mention_filled_from_cited_sources(tmp_path):
    its = write_pack(tmp_path)
    md = ("# T\n\n## Key assets & companies\n| Asset | Company | Mechanism | Stage | What happened | Last mention |\n"
          "|---|---|---|---|---|---|\n| ACM-1 | Acme | TGT1 inhibitor | Phase 1 | Recruiting [S1, S3] | |\n")
    filled = scanner.fill_last_mention(md, its)
    assert "2026-11-01 [S1]" in filled


def test_no_abstracts_option(tmp_path):
    write_pack(tmp_path)
    assert "We show TGT1" in scanner.render(tmp_path).read_text()
    assert "We show TGT1" not in scanner.render(tmp_path, abstracts=False).read_text()


def test_unknown_citations_are_dropped():
    assert screen._strip_unknown_cites("Up [S1, S99] and [S98].", {"S1"}) == "Up [S1] and ."


def test_change_tracking(tmp_path):
    hist = tmp_path / "history"
    first = write_pack(tmp_path / "a")
    md, s = track.compare(first, hist, "2026-11-10")
    assert md == "" and s["first_run"]
    second = items()
    second[0]["status"] = "TERMINATED"
    second[1]["enrollment"] = 80
    second.append(trial("NCT00000003", "New TGT1 trial"))
    second = write_pack(tmp_path / "b", second)
    md, s = track.compare(second, hist, "2026-11-24")
    assert s["changed_trials"] == 2 and s["new_trials"] == 1 and s["new_sources"] == 1
    assert "## Changes since last scan (2026-11-10)" in md
    lines = [l for l in md.splitlines() if l.startswith("| [S")]
    assert "terminated" in lines[0].lower()  # stopped trials sort first, then new ones


def test_pipeline_run_offline(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def fake_scan(cfg, days, out, log=None):
        write_pack(Path(out))
        return {"out": str(out), "window": ["2026-09-25", "2026-11-24"], "status": {"trials": "ok (2)"}, "total": 4}

    monkeypatch.setattr(scanner, "scan", fake_scan)
    s = pipeline.run(dict(CFG), tmp_path / "out", days=60, history_dir=tmp_path / "hist", progress=lambda m: None)
    assert s["total"] == 4 and s["ai"] is None
    for f in ("report.html", "briefing.md", "screening.json", "run.json"):
        assert (tmp_path / "out" / f).exists()
    run = json.loads((tmp_path / "out" / "run.json").read_text())
    assert run["profile"]["keywords"] == CFG["keywords"] and run["profile"]["days"] == 60
    assert run["profile"]["ai_screening"] is False and run["master"] == {"added": 4, "total": 4}
    assert "| M1 |" in (tmp_path / "hist" / "sources_master.md").read_text()


def test_master_source_list_grows_across_runs(tmp_path):
    from sourcesweep import master
    first = write_pack(tmp_path / "r1")
    scr = {i["sid"]: {"rel": 2, "note": "n"} for i in first}
    assert master.update(tmp_path / "h", first, scr, "2026-11-01-baseline", "Test") == {"added": 4, "total": 4}
    later = items()[:2] + [{"kind": "paper", "id": "222", "url": "https://pubmed.ncbi.nlm.nih.gov/222/", "title": "New TGT1 paper",
                            "date": "2026 Nov", "venue": "J Test", "abstract": "TGT1."}]
    later = write_pack(tmp_path / "r2", later)
    assert master.update(tmp_path / "h", later, {i["sid"]: {"rel": 3} for i in later}, "2026-11-15", "Test") == {"added": 1, "total": 5}
    assert master.update(tmp_path / "h", later, {i["sid"]: {"rel": 3} for i in later}, "2026-11-15", "Test")["added"] == 0
    m = master.load(tmp_path / "h")
    assert m["runs"] == ["2026-11-01-baseline", "2026-11-15"]
    new = next(e for e in m["sources"].values() if e["title"] == "New TGT1 paper")
    assert new["mid"] == "M5" and new["first_seen"] == "2026-11-15" and len(new["runs"]) == 1
    md = (tmp_path / "h" / "sources_master.md").read_text()
    assert md.index("New TGT1 paper") < md.index("Unrelated market news")  # newest additions first
    # rebuilding from saved report folders gives the same list
    prof = tmp_path / "prof"
    for name, its, rel in (("2026-11-01-baseline", first, 2), ("2026-11-15", later, 3)):
        d = prof / "reports" / name
        d.mkdir(parents=True)
        (d / "sources.json").write_text(json.dumps({"items": its, "generated_at": name}))
        (d / "screening.json").write_text(json.dumps({i["sid"]: {"rel": rel} for i in its}))
    assert master.rebuild(prof) == {"added": 1, "total": 5}


def test_assets_ranked_by_stage_with_programs_apart():
    from sourcesweep import overview
    brief = """## Key assets & companies
| Asset | Company | Mechanism | Stage | Lead trial | Latest result | Last mention |
|---|---|---|---|---|---|---|
| ACM-1 | Acme | TGT1 inhibitor | Phase 1/2 | ACM-101 [S1] | ORR 30% (n=40) [S1] | 2026-11-01 · S1 |
| ACM-1 | Acme | TGT1 inhibitor | Phase 3 | ACM-301 [S2] | No results reported yet [S2] | |
| BX-9 | Bex | TGT1 degrader | Preclinical | Not stated | Tumour regression in mice [S3] | |
| Oldmab | Big Pharma | TGT1 antibody | Approved | Not stated | Label expanded [S4] | |
## Biology & biomarker signals
"""
    rows, n = overview.ranked_assets(brief, top=3)
    assert n == 4 and [(r["asset"], r["stage"]) for r in rows] == [("Oldmab", "Approved"), ("ACM-1", "Phase 3"), ("ACM-1", "Phase 1/2")]
    assert rows[1]["trial"] == "ACM-301" and rows[2]["result"] == "ORR 30% (n=40)" and rows[2]["last_sid"] == "S1"
    assert len(overview.ranked_assets(brief)[0]) == 4
    old = "## Key assets & companies\n| Asset | Company | Mechanism | Stage | What happened | Last mention |\n|---|---|---|---|---|---|\n| Z | Co | x | Phase 2 | Started [S1] | |\n"
    rows, _ = overview.ranked_assets(old)
    assert rows[0]["result"] == "Started" and rows[0]["trial"] == ""
    assert [overview.stage_rank(s) for s in ("Phase 1/2a", "Phase 2b", "sNDA accepted", "Phase III", "Not stated")] == [4, 3, 1, 2, 7]


def test_master_asset_table_carries_forward(tmp_path):
    from sourcesweep import master
    h = tmp_path / "h"
    first = write_pack(tmp_path / "r1")
    master.update(h, first, {i["sid"]: {"rel": 2} for i in first}, "base", "Test")
    b1 = """## Key assets & companies
| Asset | Company | Mechanism | Stage | Lead trial | Latest result | Last mention |
|---|---|---|---|---|---|---|
| ACM-1 | Acme | TGT1 inhibitor [S1] | Phase 1 [S1] | NCT00000001 [S1] | ORR 30% (n=40) [S3] | |
| Oldmab | Big Pharma | TGT1 antibody [S3] | Approved [S3] | Not stated | Label expanded [S3] | |
## Biology
"""
    assert master.update_assets(h, b1, first, "base") == {"added": 2, "updated": 0, "total": 2}
    later = items()[:2] + [{"kind": "paper", "id": "333", "url": "https://pubmed.ncbi.nlm.nih.gov/333/", "title": "BX-9 preclinical",
                            "date": "2026 Dec", "venue": "J Test", "abstract": "TGT1 degrader BX-9."}]
    later = write_pack(tmp_path / "r2", later)
    master.update(h, later, {i["sid"]: {"rel": 2} for i in later}, "scan2", "Test")
    b2 = """## Key assets & companies
| Asset | Company | Mechanism | Stage | Lead trial | Latest result | Last mention |
|---|---|---|---|---|---|---|
| ACM-1 | Acme | TGT1 inhibitor [S1] | Phase 1 [S1] | NCT00000001 [S1] | No new results in this window [S1] | |
| BX-9 | Bex | TGT1 degrader [S3] | Preclinical [S3] | Not stated | Tumour regression in mice [S3] | |
## Biology
"""
    assert master.update_assets(h, b2, later, "scan2") == {"added": 1, "updated": 1, "total": 3}
    m = master.load_assets(h)
    rows = {r["asset"]: r for r in m["rows"]}
    assert rows["ACM-1"]["result"].startswith("ORR 30% (n=40)") and rows["ACM-1"]["last_updated"] == "scan2"  # carried forward
    assert rows["Oldmab"]["last_updated"] == "base" and rows["BX-9"]["new_in"] == "scan2"
    assert "[M" in rows["BX-9"]["result"] and "[S" not in rows["BX-9"]["result"]
    assert [r["asset"] for r in master.ranked(m)] == ["Oldmab", "ACM-1", "BX-9"]
    assert "| A3 | BX-9 |" in (h / "assets_master.md").read_text()


def test_skill_has_congress_figures_step():
    text = (ROOT / "skill" / "sourcesweep" / "SKILL.md").read_text()
    assert "Fetch congress and poster figures" in text and "Latest result" in text


def test_due_profiles(tmp_path):
    from datetime import date
    p = tmp_path / "a"; (p / "reports" / "2026-11-01").mkdir(parents=True)
    (p / "profile.json").write_text(json.dumps({"name": "A", "keywords": ["x"], "cadence_days": 14}))
    q = tmp_path / "b"; q.mkdir()
    (q / "profile.json").write_text(json.dumps({"name": "B", "keywords": ["y"]}))  # no cadence: never scheduled
    assert pipeline.due(tmp_path, date(2026, 11, 10)) == []
    assert pipeline.due(tmp_path, date(2026, 11, 15)) == [p]


def test_example_profile_loads():
    cfg, folder = pipeline.load_profile(ROOT / "profiles" / "claudin-18-2")
    assert cfg["keywords"] and cfg["slug"] == "claudin-18-2"


def test_skill_is_built_from_current_scanner():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_skill.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_webapp_summaries(tmp_path):
    pytest.importorskip("streamlit")
    from sourcesweep import webapp
    run = tmp_path / "p" / "reports" / "2026-11-24"; run.mkdir(parents=True)
    (run / "report.html").write_text("<html></html>")
    (run / "run.json").write_text(json.dumps({"total": 5, "direct": 2, "context": 1, "ran_at": "2026-11-24T10:00:00+00:00"}))
    (tmp_path / "p" / "profile.json").write_text(json.dumps({"name": "P", "keywords": ["x"]}))
    profiles = webapp.load_profiles(tmp_path)
    assert profiles[0]["slug"] == "p"
    s = webapp.runs_for(profiles[0]["folder"])[0]
    assert (s["total"], s["direct"], s["context"]) == (5, 2, 1)


def test_report_has_watermark(tmp_path):
    write_pack(tmp_path)
    html = scanner.render(tmp_path).read_text()
    assert "Made with <b>SourceSweep" in html and scanner.REPO_URL in html and "__REPO__" not in html


def test_screening_cache_and_quiet_run(tmp_path, monkeypatch):
    """Second run reuses AI scores for unchanged sources and skips the briefing when nothing new is relevant."""
    calls = {"screened": [], "briefings": 0}

    def fake_scan(cfg, days, out, log=None):
        write_pack(Path(out))
        return {"out": str(out), "window": ["2026-09-25", "2026-11-24"], "status": {"trials": "ok (2)"}, "total": 4}

    def fake_screen(cfg, its, usage, progress=None, use_ai=True):
        calls["screened"].append(len(its))
        return {i["sid"]: {"rel": 3 if "TGT1" in i["title"] or "Target one" in i["title"] else 0,
                           "note": "n", "by": "ai"} for i in its}

    def fake_narrative(*a, **k):
        calls["briefings"] += 1
        return "## State of the field\nText [S1]."

    monkeypatch.setattr(scanner, "scan", fake_scan)
    monkeypatch.setattr(screen, "available", lambda: True)
    monkeypatch.setattr(screen, "screen", fake_screen)
    monkeypatch.setattr(screen, "narrative", fake_narrative)
    run = lambda n, cfg=CFG: pipeline.run(dict(cfg), tmp_path / n, history_dir=tmp_path / "hist", progress=lambda m: None)

    first = run("r1")
    assert calls["screened"] == [4] and calls["briefings"] == 1 and first["screening_reused"] == 0
    second = run("r2")
    assert calls["screened"][-1] == 0 and second["screening_reused"] == 4
    assert second["briefing_skipped"] and calls["briefings"] == 1
    assert "No material changes" in (tmp_path / "r2" / "briefing.md").read_text()
    changed = run("r3", {**CFG, "context": "A different scope."})  # new scope: everything screened again
    assert calls["screened"][-1] == 4 and changed["screening_reused"] == 0


def test_overview_from_saved_runs(tmp_path):
    from sourcesweep import overview
    prof = tmp_path / "prof"
    old_dir, new_dir = prof / "reports" / "2026-11-10", prof / "reports" / "2026-11-24"
    old_items = items()[:2]
    write_pack(old_dir, old_items)
    cur = items()
    cur[0]["status"] = "ACTIVE_NOT_RECRUITING"
    write_pack(new_dir, cur)
    scr = {"S1": {"rel": 3, "note": "n"}, "S2": {"rel": 2, "note": ""}, "S3": {"rel": 3, "note": "n"}, "S4": {"rel": 0, "note": ""}}
    for d in (old_dir, new_dir):
        (d / "screening.json").write_text(json.dumps(scr))
        (d / "briefing.md").write_text("## Key assets & companies\n| Asset | Company | Stage | Last mention |\n|---|---|---|---|\n"
                                       "| ACM-1 | Acme Bio | Phase 1 [S1] | 2026-11-01 [S1] |\n\n## Biology\n- x\n")
        (d / "report.html").write_text("<html></html>")
    special = prof / "reports" / "2026-11-25-year-review"
    write_pack(special); (special / "report.html").write_text("x"); (special / "run.json").write_text('{"kind": "year in review"}')

    rs = overview.runs(prof)
    assert [r["name"] for r in rs][0] == "2026-11-25-year-review" and len(overview.routine(rs)) == 2
    latest, prev = overview.routine(rs)
    li, ls, st_, brief = overview.load(latest)
    pi, _, _, _ = overview.load(prev)
    new, rel = overview.new_since(li, ls, pi)
    assert len(new) == 2 and [i["title"] for i in rel] == ["Target one drives resistance"]
    ch = overview.trial_changes(li, pi)
    assert ch and ch[0]["field"] == "status" and ch[0]["now"] == "active not recruiting"
    head, body = overview.assets_table(brief)
    assert head[0] == "Asset" and body == [["ACM-1", "Acme Bio", "Phase 1", "2026-11-01"]]
    assert overview.status_line({"a": "ok (2)", "b": "FAILED (x)"}) == ("missing", 1, 2, ["b"])
    assert overview.figures(li, ls) == {"total": 4, "direct": 2, "context": 1}
    assert [m["kind"] for m in overview.mix(li, ls)] == ["trial", "paper", "news"]


def test_link_check(tmp_path, monkeypatch):
    import urllib.error
    def fake_open(req, timeout=None):
        if "gone" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        if "blocked" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, n=-1): return b"x"
        return R()
    monkeypatch.setattr(scanner.urllib.request, "urlopen", fake_open)
    monkeypatch.setattr(scanner, "LINK_RETRY_PAUSE", 0)
    its = [{"url": "https://a.org/ok"}, {"url": "https://a.org/gone"}, {"url": "https://a.org/blocked"}, {"url": "http://insecure"}]
    assert scanner.verify_links(its, {}) == {"ok": 1, "broken": 1, "unchecked": 2}
    pack = items()
    pack[0]["link"], pack[1]["link"] = "ok", "broken"
    for i in pack[2:]:
        i["link"] = "ok"
    write_pack(tmp_path, pack)
    html = scanner.render(tmp_path).read_text()
    assert '"l": "broken"' in html and "source links verified" in html
    from sourcesweep import overview
    assert overview.link_counts(json.loads((tmp_path / "sources.json").read_text())["items"]) == {"ok": 3, "broken": 1, "unchecked": 0}


def test_excerpt_keeps_keyword_sentences_and_conclusions():
    abstract = ("BACKGROUND: Outcomes in solid tumours vary. " + "Filler sentence about methods. " * 60 +
                "\nRESULTS: Marker A was prognostic. TGT1 amplifications, seen in 20% of patients, were linked to treatment response."
                "\nCONCLUSION: Marker A and marker B are independent biomarkers.")
    ex = screen.excerpt(abstract, ["TGT1"], chars=600)
    assert "TGT1 amplifications" in ex and "CONCLUSION" in ex and "Filler" not in ex


def test_intervention_trials_kept_only_for_baskets_or_scope():
    kw = ["SNV4818", "PIK3CA"]
    assert scanner.basket_or_in_scope(["Advanced Solid Tumors"], "breast cancer", kw)
    assert scanner.basket_or_in_scope(["Locally Advanced or Metastatic Solid Tumors With PIK3CA-mutated"], "breast cancer", kw)
    assert scanner.basket_or_in_scope(["HR+ Breast Cancer", "Solid tumor"], "breast cancer", kw)
    assert not scanner.basket_or_in_scope(["Metastatic Castration-resistant Prostate Cancer"], "breast cancer", kw)
    assert not scanner.basket_or_in_scope(["PIK3CA-Related Overgrowth Spectrum (PROS)"], "breast cancer", kw)
    assert not scanner.basket_or_in_scope(["Healthy Participants"], "breast cancer", kw)


def test_drug_code_spellings():
    assert scanner.variants("SNV-4818") == ["SNV-4818", "SNV4818"]
    assert scanner.variants("SNV4818") == ["SNV4818", "SNV-4818"]
    assert scanner.variants("PIK3CA mutation") == ["PIK3CA mutation"]
    assert scanner.search_terms(["GDC-0077", "gdc0077", "KRAS"]) == ["GDC-0077", "GDC0077", "KRAS"]
    cfg = dict(CFG, keywords=["SNV4818", "TGT1"])
    it = {"kind": "sec", "title": "Update on SNV-4818", "abstract": "", "url": "u"}
    assert scanner.matched(cfg, it) == ["SNV4818"]
    assert not scanner.matched(dict(CFG, keywords=["SNV4818"]), {"kind": "news", "title": "SNV48180 note", "url": "u"})


def test_commentary_linked_to_primary(tmp_path):
    pack = items()
    pack.append({"kind": "paper", "id": "222", "url": "https://pubmed.ncbi.nlm.nih.gov/222/", "title": "An unexpected role for TGT1",
                 "date": "2026 Oct", "venue": "J Test", "abstract": "In this issue of J Test, Doe et al. show TGT1 does X.",
                 "authors": "Roe R", "types": ["Comment"]})
    its = write_pack(tmp_path, pack)
    c = next(i for i in its if i["id"] == "222")
    primary = next(i for i in its if i["id"] == "111")
    assert c["commentary"] and c["comments_on"] == primary["sid"]
    assert f"Commentary or editorial on [{primary['sid']}]" in (tmp_path / "sources.md").read_text()



def test_citation_check_and_low_score_recheck(tmp_path, monkeypatch):
    its = write_pack(tmp_path)
    scr = {i["sid"]: {"rel": 3, "note": "n", "type": "observational", "limits": "n=12", "by": "ai"} for i in its}
    monkeypatch.setattr(screen, "call", lambda prompt, usage, max_tokens=0, system=None:
                        "## State of the field\nFixed text [S1].\n=== CHANGES ===\n- [S1] added the sample size")
    text, changes = screen.check_briefing("## State of the field\nDraft [S1].", its, scr, screen.Usage())
    assert text.startswith("## State of the field\nFixed") and changes == ["[S1] added the sample size"]
    monkeypatch.setattr(screen, "call", lambda *a, **k: "no usable output")
    text, changes = screen.check_briefing("## State of the field\nDraft [S1].", its, scr, screen.Usage())
    assert "Draft" in text and "draft kept" in changes[0]
    # first pass calls everything off-topic; the full-abstract recheck finds the keyword in S3's text
    seen = []
    def fake(prompt, usage, max_tokens=0, system=None):
        seen.append("whole abstract" in prompt)
        ids = re.findall(r"^\[(S\d+)\]", prompt, re.M)
        return json.dumps([{"id": s, "rel": (2 if seen[-1] else 0), "note": "x", "type": "review", "limits": ""} for s in ids])
    monkeypatch.setattr(screen, "call", fake)
    monkeypatch.setattr(screen, "available", lambda: True)
    out = screen.screen(dict(CFG), its, screen.Usage())
    assert seen == [False, True] and out["S3"]["rel"] == 2 and out["S4"]["rel"] == 0



def test_link_check_doi_and_sec(monkeypatch):
    import urllib.error
    seen = {}

    class Opener:
        def open(self, req, timeout=None):
            code = 302 if "real" in req.full_url else 404
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)

    monkeypatch.setattr(scanner.urllib.request, "build_opener", lambda *a: Opener())

    def fake_open(req, timeout=None):
        seen["ua"] = req.get_header("User-agent")
        if " " not in seen["ua"] or "(" in seen["ua"]:
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, n=-1): return b"x"
        return R()
    monkeypatch.setattr(scanner.urllib.request, "urlopen", fake_open)
    assert scanner.check_link("https://doi.org/10.1/real", "ua") == "ok"
    assert scanner.check_link("https://doi.org/10.1/missing", "ua") == "broken"
    assert scanner.check_link("https://www.sec.gov/Archives/x.htm", "sourcesweep/1 (repo; a@b.c)", contact_ua="sourcesweep a@b.c") == "ok"
    assert seen["ua"] == "sourcesweep a@b.c"



def test_reports_do_not_list_uncited_sources(tmp_path):
    its = write_pack(tmp_path)
    scr = {i["sid"]: {"rel": 3, "note": "n", "by": "ai"} for i in its}
    md = screen.briefing(dict(CFG), its, scr, {"trials": "ok (2)"}, ["2026-09-25", "2026-11-24"], "## State of the field\nText [S1].")
    (tmp_path / "briefing.md").write_text(md)
    (tmp_path / "screening.json").write_text(json.dumps(scr))
    assert "not cited above" not in md and "not cited above" not in scanner.render(tmp_path).read_text()


def test_whats_new_section_and_by_asset():
    from sourcesweep import overview, screen
    brief = "# X\n## What's new since the last scan\n- **A approved** [S1]\n- B [S2]\n\n## State of the field\nText [S1]\n"
    assert overview.section(brief, screen.NEW_HEAD).splitlines() == ["- **A approved** [S1]", "- B [S2]"]
    assert overview.section(brief, "Missing") == ""
    assert screen._from_first_section("junk\n" + brief[4:]).startswith("## What's new")
    rows = [{"asset": "Tgt (ABC-1)", "company": "Co", "mechanism": "Not stated in sources", "stage": "Phase 3", "trial": "T3", "result": "r3"},
            {"asset": "Tgt", "company": "Co", "mechanism": "Kinase inhibitor [M2]", "stage": "Phase 1", "trial": "T1", "result": "r1"},
            {"asset": "Other", "company": "Co2", "mechanism": "", "stage": "Phase 2", "trial": "", "result": ""}]
    g = overview.by_asset(rows)
    assert [x["asset"] for x in g] == ["Tgt", "Other"]
    assert g[0]["aliases"] == "ABC-1" and g[0]["mechanism"] == "Kinase inhibitor [M2]" and len(g[0]["programs"]) == 2


def test_new_assets_skips_known_and_approved():
    from sourcesweep import master
    m = {"runs": ["r1", "r2"], "rows": [
        {"id": "A1", "asset": "Old drug", "stage": "Phase 3", "new_in": "r1"},
        {"id": "A2", "asset": "Old drug", "stage": "Phase 1", "new_in": "r2"},       # new program, known asset
        {"id": "A3", "asset": "Fresh (FR-1)", "stage": "Phase 1 [M3]", "new_in": "r2"},  # new asset
        {"id": "A4", "asset": "Marketed", "stage": "Approved [M4]", "new_in": "r2"}]}    # approved: tracked, not flagged
    assert master.new_assets(m, "r2") == {"A3"}
    assert master.new_assets({"runs": ["r1"], "rows": m["rows"]}, "r1") == set()


def test_variant_matching_catches_spellings_not_neighbours():
    import re
    from sourcesweep.scanner import kw_pattern, variant_pattern, match_text
    v = variant_pattern("TGT1 inhibitor")
    for hit in ["TGT1i", "TGT1/4/6 inhibitor", "TGT4/TGT1 inhibitors", "TGT1-selective inhibitor", "inhibitor of TGT1", "TGT1 inhibition"]:
        assert re.search(v, hit, re.I), hit
    for miss in ["TGT10 inhibitor", "TGT12 inhibitor", "TGT1 protein", "TGT4/6 inhibitor", "anti-TGT1"]:
        assert not re.search(v, miss, re.I) and not re.search(kw_pattern("TGT1 inhibitor"), miss, re.I), miss
    assert re.search(kw_pattern("TGT1 inhibitor"), "two TGT1 inhibitors", re.I)
    assert re.search(kw_pattern("fault injection"), "laser fault-injection", re.I)
    assert not re.search(kw_pattern("cyclin E"), "cyclin Es", re.I) and variant_pattern("cyclin E1") is None
    found, via = match_text({"keywords": ["TGT1 inhibitor", "cyclin E1"]}, "a TGT1i with cyclin E1")
    assert found == ["TGT1 inhibitor", "cyclin E1"] and via == ["TGT1 inhibitor"]


def test_conference_source_reads_sessions_and_keeps_matches():
    from pathlib import Path
    from sourcesweep import scanner as s
    page = (Path(__file__).parent / "fixtures" / "conference_session.html").read_text()
    m = {"name": "TESTCON 2026", "public": "2026-11-20", "start": "2026-12-08", "end": "2026-12-11", "adapter": "sabcs", "path": "/x/"}
    pages = {"https://example.org/x/poster-9/": page}
    allabs = s.sabcs_abstracts(m, pages=pages)
    assert [a["number"] for a in allabs] == ["P9-1-01", "P9-1-02", "P9-1-03"] and allabs[0]["date"] == "2026-12-09"
    assert allabs[0]["venue"] == "TESTCON 2026 · Poster Session 9" and allabs[0]["kind"] == "abstract"
    cfg = {"keywords": ["TGT1 inhibitor"]}
    got = s.conferences(cfg, "2026-10-10", "2026-12-08", meetings=[m], pages=pages)
    assert [a["number"] for a in got] == ["P9-1-01", "P9-1-03"]  # TGT10/TGT12 page is not a match
    narrowed = s.conferences(dict(cfg, restrict={"text": "phase 3"}), "2026-10-10", "2026-12-08", meetings=[m], pages=pages)
    assert [a["number"] for a in narrowed] == ["P9-1-03"]  # the profile's restrict text applies to abstracts too
    assert s.conferences(cfg, "2026-01-01", "2026-03-01", meetings=[m], pages=pages) == []  # scan long after the meeting
    assert s.conferences(cfg, "2026-09-01", "2026-11-01", meetings=[m], pages=pages) == []  # abstracts not public yet
    assert s.live(m, "2026-12-25") and not s.live(m, "2026-12-26")  # 14 days of grace after the meeting ends
    assert not s.live(dict(m, grace_days=0), "2026-12-12")
    paper = {"kind": "paper", "title": "A TGT1/4/6 inhibitor phase 3", "matched": []}
    kept = s.drop_published_abstracts(got + [paper])
    assert [i["kind"] for i in kept] == ["abstract", "paper"]


def test_overview_export_is_self_contained(tmp_path):
    import json, shutil
    from pathlib import Path
    import pytest
    pytest.importorskip("streamlit")  # the web app is an optional extra; CI installs the engine only
    from sourcesweep import webapp
    src = Path(__file__).resolve().parents[1] / "profiles" / "kras-g12c"
    folder = tmp_path / "kras-g12c"; shutil.copytree(src, folder)
    cfg = json.loads((folder / "profile.json").read_text())
    page = webapp.export_html({"cfg": cfg, "folder": folder, "slug": "kras-g12c"})
    assert page.startswith("<!DOCTYPE html>") and cfg["name"] in page
    assert "Key assets &amp; companies" in page and "By asset (" in page and "<script" not in page
    assert "https://" in page  # source chips link out


def test_pubmed_pages_past_the_first_results_and_flags_a_cap(monkeypatch):
    monkeypatch.setattr(scanner.time, "sleep", lambda s: None)
    calls = []
    def fake(params, total=2500):
        calls.append(params)
        start, n = params["retstart"], params["retmax"]
        return {"esearchresult": {"count": str(total), "idlist": [str(i) for i in range(start, min(total, start + n))]}}
    notes = []
    ids = scanner.pubmed_ids("b", "term", 1460, "e", notes=notes, fetch=fake)
    assert len(ids) == 2500 and len(set(ids)) == 2500 and len(calls) == 3 and notes == []
    notes = []
    ids = scanner.pubmed_ids("b", "term", 1460, "e", notes=notes, limit=1200, fetch=lambda p: fake(p, total=5000))
    assert len(ids) == 1200 and notes and "1,200 of 5,000" in notes[0]


def test_link_check_paces_each_site_and_retries(monkeypatch):
    import threading, time as _t
    monkeypatch.setattr(scanner, "LINK_RETRY_PAUSE", 0)
    busy, peak, lock, tries = {}, {}, threading.Lock(), {}
    def check(u):
        h = u.split("/")[2]
        with lock:
            busy[h] = busy.get(h, 0) + 1; peak[h] = max(peak.get(h, 0), busy[h]); tries[u] = tries.get(u, 0) + 1
        _t.sleep(0.01)
        with lock:
            busy[h] -= 1
        return "unchecked" if (u.endswith("/flaky") and tries[u] == 1) else "ok"
    its = [{"url": f"https://pubmed.ncbi.nlm.nih.gov/{n}/"} for n in range(12)] + [{"url": "https://x.org/flaky"}]
    assert scanner.verify_links(its, {}, check=check) == {"ok": 13, "broken": 0, "unchecked": 0}
    assert peak["pubmed.ncbi.nlm.nih.gov"] <= 2 and tries["https://x.org/flaky"] == 2


def test_report_lists_links_that_could_not_be_checked(tmp_path):
    pack = items()
    for i in pack:
        i["link"] = "ok"
    pack[1]["link"] = "unchecked"
    write_pack(tmp_path, pack)
    html = scanner.render(tmp_path).read_text()
    assert 'id="unchk-btn"' in html and "open each link to confirm it yourself" in html


def test_download_names_sort_by_profile_type_and_time():
    pytest.importorskip("streamlit")
    from sourcesweep import webapp
    assert webapp._ts("2026-12-08T22:51:07+00:00") == "2026-12-08_2251"
    assert webapp._ts("2026-12-08T14:51:07-08:00") == "2026-12-08_2251"
    assert webapp._ts(None, "2026-12-08-baseline") == "2026-12-08-baseline"
    assert webapp._stem({"name": "p16 / HPV testing in OPSCC"}) == "p16-hpv-testing-in-opscc"


# ------------------------------------------------------------------ 1.6.0: eligibility, FDA devices, diagnostics

def test_trials_search_eligibility_criteria_and_quote_matching_lines(monkeypatch):
    seen = []
    study = {"protocolSection": {
        "identificationModule": {"nctId": "NCT09999999", "briefTitle": "A drug in head and neck cancer"},
        "statusModule": {"overallStatus": "RECRUITING", "lastUpdatePostDateStruct": {"date": "2026-11-20"}},
        "eligibilityModule": {"eligibilityCriteria": "Inclusion Criteria:\n\n* Age 18 or older\n* Documented TGT1-negative disease\n"}}}
    def fake_get(url, params=None, **kw):
        seen.append(params)
        return json.dumps({"studies": [study] if "AREA[EligibilityCriteria]" in params["query.term"] else []}).encode()
    monkeypatch.setattr(scanner, "get", fake_get)
    out = scanner.trials(CFG, "2026-10-01")
    assert any(p["query.term"].startswith("AREA[EligibilityCriteria](") for p in seen)
    assert [t["id"] for t in out] == ["NCT09999999"] and "TGT1-negative" in out[0]["eligibility"]
    it = dict(out[0])
    scanner.matched(CFG, it)
    assert it["eligibility_hits"] == ["Documented TGT1-negative disease"]
    assert scanner.eligibility_lines(CFG, "x\n- " + "TGT1 " * 200, width=50)[0].endswith("…")


CDX = """<table><tr><th>Device</th></tr>
<tr><td>TGT1 Dx Kit</td><td>Solid tumors</td><td>ACM-1</td><td>Acme Dx</td><td>TGT1 expression</td><td>P260001 (11/02/2026)</td></tr>
<tr><td>Other Kit</td><td>Lung</td><td>Drug X</td><td>Other</td><td>EGFR</td><td>P200001 (01/02/2020)</td></tr>
</table>"""


def fda_fake(params):
    if "device_name" in params["search"]:
        return {"meta": {"results": {"total": 2}}, "results": [
            {"k_number": "DEN260001", "decision_code": "DENG", "decision_date": "2026-11-03", "device_name": "TGT1 assay",
             "applicant": "Acme Dx", "product_code": "QQQ", "openfda": {"device_class": "2"}},
            {"k_number": "K260002", "decision_code": "SESE", "decision_date": "2026-11-04", "device_name": "TGT1 test",
             "applicant": "Beta"}]}
    return {"meta": {"results": {"total": 3}}, "results": [
        {"pma_number": "P260003", "supplement_number": "", "supplement_type": "", "decision_date": "2026-11-05",
         "trade_name": "TGT1 PMA test", "applicant": "Gamma", "decision_code": "APPR"},
        {"pma_number": "P260003", "supplement_number": "S001", "supplement_type": "Real-Time Process",
         "supplement_reason": "Change Design/Components/Specifications/Material", "decision_date": "2026-11-06"},
        {"pma_number": "P260003", "supplement_number": "S002", "supplement_type": "180-Day",
         "supplement_reason": "Labeling Change - Indications/instructions for use", "decision_date": "2026-11-07",
         "trade_name": "TGT1 PMA test"}]}


def test_fda_devices_keep_clearances_approvals_indication_supplements_and_cdx():
    out = scanner.fda_devices(CFG, "2026-10-01", "2026-12-01", fetch=fda_fake, cdx_html=CDX)
    by = {i["id"]: i for i in out}
    assert set(by) == {"DEN260001", "K260002", "P260003", "P260003S002", "P260001"}
    assert by["DEN260001"]["venue"] == "FDA De Novo" and "denovo.cfm?ID=DEN260001" in by["DEN260001"]["url"]
    assert by["K260002"]["venue"] == "FDA 510(k)" and by["P260003S002"]["venue"] == "FDA PMA supplement"
    assert by["P260001"]["venue"] == "FDA companion diagnostic list" and by["P260001"]["date"] == "2026-11-02"
    assert all(i["kind"] == "fda" for i in out)
    with pytest.raises(RuntimeError):
        scanner.fda_devices(CFG, "2026-10-01", "2026-12-01", fetch=fda_fake, cdx_html="<p>moved</p>")


def test_fda_keywords_replace_profile_keywords_for_fda_only():
    asked = []
    fake = lambda p: (asked.append(p["search"]), {"results": []})[1]
    cfg = dict(CFG, fda=True, fda_keywords=["target one protein"])
    scanner.fda_devices(cfg, "2026-10-01", "2026-12-01", fetch=fake, cdx_html=CDX)
    assert asked and all("target one protein" in s and "TGT1" not in s for s in asked)


def test_fda_is_opt_in_per_profile():
    webapp = pytest.importorskip("sourcesweep.webapp")
    assert "fda" not in webapp._picked({}) and "fda" in webapp._picked({"fda": True})
    cfg = webapp._sources_cfg({"name": "x"}, [k for k in webapp.SOURCE_KEYS if k != "news"] )
    assert cfg["fda"] is True and cfg["skip_sources"] == ["news"]
    assert "fda" not in webapp._sources_cfg({"fda": True}, ["trials"]) or not webapp._sources_cfg({"fda": True}, ["trials"])["fda"]
    assert {"fda", "fda_keywords", "type"} <= set(pipeline.PROFILE_FIELDS)


def test_diagnostics_profiles_label_the_table_for_tests():
    from sourcesweep import overview
    L = overview.labels({"type": "diagnostics"})
    assert (L["asset"], L["stage"], L["title"]) == ("Test", "Regulatory status", "Key tests & companies")
    assert overview.labels({})["asset"] == "Asset"
    head = ["Test", "Manufacturer", "Method", "Regulatory status", "Intended use / specimen", "Latest evidence"]
    col = {h.lower(): n for n, h in enumerate(head)}
    row = ["Kit A", "Acme", "HPV DNA PCR", "FDA cleared (510(k))", "Oropharyngeal FFPE", "Sens 95%"]
    assert {f: overview.pick_field(row, col, f) for f in ("asset", "stage", "trial", "result")} == {
        "asset": "Kit A", "stage": "FDA cleared (510(k))", "trial": "Oropharyngeal FFPE", "result": "Sens 95%"}
    ranks = [overview.stage_rank(s) for s in ("FDA cleared", "CE-IVD", "PMA submitted", "Lab-developed test", "Research use only")]
    assert ranks == sorted(ranks) and ranks[0] == 0
    assert scanner._is_assets(head + ["Last mention"]) and screen.asset_table_prompt({"type": "diagnostics"})[0] == "Key tests & companies"


def test_session_key_stays_out_of_environ(monkeypatch):
    """A key pasted in the web app is per session: it must not reach os.environ or other threads."""
    import os, threading
    from sourcesweep import screen
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    seen = {}

    def visitor():
        screen.use_key("sk-ant-visitor")
        seen["own"] = screen.api_key()

    t = threading.Thread(target=visitor); t.start(); t.join()
    assert seen["own"] == "sk-ant-visitor"
    assert "ANTHROPIC_API_KEY" not in os.environ
    assert screen.api_key() == "" and not screen.available()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-owner")
    assert screen.api_key() == "sk-ant-owner"


def test_demo_mode_is_read_only_and_capped(monkeypatch, tmp_path):
    pytest.importorskip("streamlit")
    from sourcesweep import webapp
    monkeypatch.delenv("SOURCESWEEP_DEMO", raising=False)
    assert not webapp._demo() and webapp._writable(tmp_path) and webapp._max_days(120) == 120
    monkeypatch.setenv("SOURCESWEEP_DEMO", "1")
    assert webapp._demo() and not webapp._writable(tmp_path)
    assert webapp._max_runs() == webapp.DEMO_RUNS_PER_SESSION and webapp._max_days(400) == webapp.DEMO_MAX_DAYS
    monkeypatch.setattr(webapp, "_demo_runs", [])
    assert all(webapp._demo_slot(now=1000 + i, per_hour=3) for i in range(3))
    assert not webapp._demo_slot(now=1010, per_hour=3)          # shared hourly cap reached
    assert webapp._demo_slot(now=1000 + 3601, per_hour=3)       # an hour later a slot frees up


def test_new_profiles_are_kept_and_listed(tmp_path):
    pytest.importorskip("streamlit")
    from sourcesweep import webapp
    root, sess = tmp_path / "profiles", tmp_path / "session"
    cfg = {"name": "KRAS G12D / pan-KRAS", "keywords": ["KRAS G12D"], "days": 60}
    assert webapp.make_slug(cfg["name"]) == "kras-g12d-pan-kras"
    assert webapp.create_profile(cfg, root) == "kras-g12d-pan-kras"
    assert webapp.create_profile(cfg, root) == "kras-g12d-pan-kras-2"     # never overwrites an existing profile
    assert json.loads((root / "kras-g12d-pan-kras" / "profile.json").read_text()) == cfg
    # Where the app can't save, the profile is kept in the session's folder and listed after the saved ones,
    # with a slug that can't clash with a saved profile's.
    taken = {p["slug"] for p in webapp.load_profiles(root)}
    assert webapp.create_profile(cfg, sess, taken) == "kras-g12d-pan-kras-3"
    listed = webapp.all_profiles(root, sess)
    assert [p["slug"] for p in listed] == ["kras-g12d-pan-kras", "kras-g12d-pan-kras-2", "kras-g12d-pan-kras-3"]
    assert [bool(p.get("session")) for p in listed] == [False, False, True]
    assert len(webapp.all_profiles(root)) == 2


def test_scan_progress_bar(tmp_path):
    pytest.importorskip("streamlit")
    from sourcesweep import webapp
    msgs = []
    pipeline.run(dict(CFG, skip_sources=list(webapp.SOURCE_KEYS)), tmp_path / "out", days=30, use_ai=False, progress=msgs.append)
    bar = webapp.ScanProgress(CFG, ai=False)
    fracs = [bar.update(m)[0] for m in msgs]
    assert fracs == sorted(fracs) and 0 < fracs[-1] <= 0.99                # moves forward only; 100% only when done
    assert bar.n == len(webapp.SOURCE_KEYS) - 1 and bar.label == "Links checked"
    assert webapp.ScanProgress(dict(CFG, skip_sources=["sec", "news"]), ai=False).n == len(webapp.SOURCE_KEYS) - 3
    ai = webapp.ScanProgress(dict(CFG, fda=True), ai=True)
    assert ai.n == len(webapp.SOURCE_KEYS)
    steps = ["Searching sources for 3 keywords over 60 days"] + [f"{k}: ok (5)" for k in webapp.SOURCE_KEYS] + [
        "conferences: no meeting live on the scan day", "Checking every source's link", "links: 40 ok, 0 broken, 0 could not be checked",
        "Screening relevance (1/2)", "Screening relevance (2/2)", "Re-checking low scores with full abstracts (1/1)", "Writing the briefing"]
    out = [ai.update(m) for m in steps]
    assert [f for f, _ in out] == sorted(f for f, _ in out) and out[-1] == (0.92, "Writing the briefing")
    assert out[len(webapp.SOURCE_KEYS)][1] == f"Searched {ai.n} of {ai.n} databases"
    assert out[-4][1] == "AI screening, batch 1 of 2"


def test_eligibility_quotes_lines_naming_a_keywords_core_term():
    cfg = {"keywords": ["TGT7 immunohistochemistry", "VRX-negative melanoma", "ABC inhibitor", "XYZ1"]}
    assert scanner.core_terms(cfg["keywords"]) == ["TGT7", "VRX", "ABC"]
    crit = ("Inclusion Criteria:\n* TGT7-positive by local testing\n* TGT70 level above 5\n* Prior ABC inhibitor allowed\n"
            "* VRX16 status known\n* Measurable disease\n* VRXs excluded")
    hits = scanner.eligibility_lines(cfg, crit)
    # the keyword line comes first in the pick but the quote keeps the criteria's order; never TGT70
    assert hits == ["TGT7-positive by local testing", "Prior ABC inhibitor allowed", "VRX16 status known"]
    assert scanner.eligibility_lines(cfg, crit, limit=1) == ["Prior ABC inhibitor allowed"]
    it = {"kind": "trial", "title": "A trial", "eligibility": "* TGT7-positive tumour"}
    assert scanner.matched(cfg, it) == [] and it["eligibility_hits"] == ["TGT7-positive tumour"]  # quoted, not matched
    assert scanner.core_terms(["PD-L1 inhibitor", "HPV DNA", "E6/E7 mRNA"]) == ["PD-L1", "HPV", "E6", "E7"]
    assert re.search(scanner.core_pattern("PD-L1"), "PDL1 high") and not re.search(scanner.core_pattern("p16"), "p160")


def test_fda_zero_results_suggest_fdas_own_device_names():
    asked = []

    def fake(p):
        asked.append(p["search"])
        if "decision_date" in p["search"]:
            return {"results": []}
        if "generic_name" in p["search"]:
            return {"meta": {"results": {"total": 2}}, "results": [
                {"generic_name": "KIT, DNA DETECTION, TARGET ONE"}, {"generic_name": "KIT, DNA DETECTION, TARGET ONE"}]}
        return {"meta": {"results": {"total": 1}}, "results": [{"openfda": {"device_name": "Target one assay"}}]}
    cfg = dict(CFG, keywords=["TGT1 DNA test"])
    notes = []
    assert scanner.fda_devices(cfg, "2026-10-01", "2026-12-01", fetch=fake, cdx_html=CDX.replace("11/02/2026", "11/02/2020"), notes=notes) == []
    assert notes == ["no FDA records name these keywords in the window; FDA's device names that come close, to try in "
                     "fda_keywords: Kit, Dna Detection, Target One; Target one assay"]
    hint = [s for s in asked if "decision_date" not in s]
    assert hint and all("TGT1" in s and "DNA" in s and "test:" not in s.lower() for s in hint)
    assert cfg["keywords"] == ["TGT1 DNA test"] and "fda_keywords" not in cfg  # suggest only, never add
    notes = []
    scanner.fda_devices(cfg, "2026-10-01", "2026-12-01", fetch=lambda p: {"results": []}, cdx_html=CDX.replace("11/02/2026", "11/02/2020"), notes=notes)
    assert notes == ["no FDA records name these keywords in the window; FDA has no device names close to them at any date"]
    notes = []
    scanner.fda_devices(CFG, "2026-10-01", "2026-12-01", fetch=fda_fake, cdx_html=CDX, notes=notes)
    assert notes == []


def test_same_test_under_another_name_is_one_row(tmp_path):
    from sourcesweep import master, overview
    assert master.same_asset("NavDx (TTMV-HPV DNA)", "TTMV-HPV DNA")
    assert master.same_asset("TTMV HPV DNA (NavDx)", "NavDx (TTMV-HPV DNA)")
    assert not master.same_asset("Drug A (Acme)", "Drug B (Acme)")
    rows = [{"asset": "NavDx (TTMV-HPV DNA)", "company": "Naveris", "mechanism": "", "stage": "LDT", "trial": "Plasma", "result": "r1"},
            {"asset": "TTMV-HPV DNA", "company": "", "mechanism": "ctDNA", "stage": "LDT", "trial": "Saliva", "result": "r2"}]
    g = overview.by_asset(rows)
    assert len(g) == 1 and g[0]["asset"] == "NavDx" and g[0]["aliases"] == "TTMV-HPV DNA" and len(g[0]["programs"]) == 2
    m = {"runs": ["r1", "r2"], "rows": [dict(rows[0], id="A1", new_in="r1", first_seen="r1", last_updated="r1"), dict(rows[1], id="A2", new_in="r2", first_seen="r2", last_updated="r2")]}
    assert master.new_assets(m, "r2") == set()
    md = master.assets_markdown(m, {}, {"type": "diagnostics"})
    assert md.startswith("# Master test table\n2 tests from 2 runs, most established status first.")
    assert "2 programs from 2 runs, most advanced stage first" in master.assets_markdown(m, {}, {})


def test_only_profiles_made_here_can_be_deleted(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from sourcesweep import webapp
    root, sess = tmp_path / "profiles", tmp_path / "session"
    ex = webapp.create_profile({"name": "Example", "keywords": ["A"]}, root)
    mine = webapp.create_profile({"name": "Mine", "keywords": ["B"]}, root)
    temp = webapp.create_profile({"name": "Temp", "keywords": ["C"]}, sess)
    (root / mine / "reports").mkdir()
    state = {"made": {mine}}
    monkeypatch.setattr(webapp.st, "session_state", state)
    by = {p["slug"]: p for p in webapp.all_profiles(root, sess)}
    assert [webapp._deletable(by[s]) for s in (ex, mine, temp)] == [False, True, True]
    with pytest.raises(ValueError):
        webapp.delete_profile(tmp_path, [root, sess])                 # never anything but a profile folder in a root
    with pytest.raises(ValueError):
        webapp.delete_profile(root / ex / "reports", [root, sess])
    webapp.delete_profile(root / mine, [str(root), None])
    webapp.delete_profile(sess / temp, [root, sess])
    assert [p["slug"] for p in webapp.all_profiles(root, sess)] == [ex]


def test_app_opens_with_no_profiles(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    for root in (tmp_path / "empty", tmp_path / "missing"):
        if root.name == "empty":
            root.mkdir()
        app = tmp_path / f"app_{root.name}.py"
        app.write_text(f"from sourcesweep.webapp import main\nmain(profiles_dir={str(root)!r})\n")
        at = AppTest.from_file(str(app), default_timeout=60).run()
        assert not at.exception, [x.value for x in at.exception]
        assert any("No profiles yet" in i.value for i in at.info)
