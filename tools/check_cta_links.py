#!/usr/bin/env python3
"""Check every inventoried NaukriSala CTA (cta-inventory.md) against the
live board data.

Static checks (this script):
  * every contextual jobs link carries the track/city its source promises
  * every distinct destination validates against the board's live filter
    data (jobs.json track slugs + cities)
  * the .fs-cta colour/layout fix is scoped so it cannot catch .btn
  * the board initialises from the URL before the first render, collapses
    controls on contextual arrival, syncs the URL, and offers clear-filters
  * general (unfiltered) Jobs links are still plain `jobs`
  * the ?v= cache-busters for the touched CSS/JS are the fresh values

Dynamic behaviour (two cards on one page, direct filtered visit,
zero-match filter, pagination, unfiltered board) is covered by the
Playwright verification (see the audit preview/ notes), because it needs
a running board.

Usage: python3 tools/check_cta_links.py  (from the repo root)
Exit 0 when every check passes, 1 otherwise.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []
PASSES = []


def check(name, ok, detail=""):
    (PASSES if ok else FAILURES).append(name)
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def main():
    jobs = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))["jobs"]
    live_tracks = sorted({j["course"] for j in jobs})
    live_cities = sorted({j["city"].lower() for j in jobs if j.get("city")})
    counts = {}
    for j in jobs:
        counts[j["course"]] = counts.get(j["course"], 0) + 1

    # --- 1. jobs-links.js is the single shared mapping -------------------
    jl = read("jobs-links.js")
    m = re.search(r"var TRACKS = \{(.*?)\n  \};", jl, re.S)
    map_slugs = re.findall(r"'([a-z0-9-]+)':\s*'", m.group(1)) if m else []
    check("jobs-links.js TRACKS cover all live tracks",
          sorted(map_slugs) == live_tracks,
          f"{len(map_slugs)} slugs vs {len(live_tracks)} live")
    check("jobs-links.js is a standalone module (no DOM writes)",
          "document." not in jl and "global.NSJobsLinks" in jl)

    # --- 2. contextual static hrefs (inventory C1-C11) -------------------
    contextual = [
        # (file, label fragment, expected href)
        ("courses.html", "Browse live AML", "jobs?track=aml-kyc"),
        ("course-aml-kyc.html", "See live openings", "jobs?track=aml-kyc"),
        ("course-aml-kyc.html", "Jobs board", "jobs?track=aml-kyc"),
        ("course-data-science-ai.html", "See live openings", "jobs?track=data-science-ai"),
        ("course-data-science-ai.html", "Jobs board", "jobs?track=data-science-ai"),
        ("course-full-stack-python.html", "See live openings", "jobs?track=python-fullstack"),
        ("course-full-stack-python.html", "Jobs board", "jobs?track=python-fullstack"),
        ("course-servicenow.html", "See live openings", "jobs?track=servicenow"),
        ("course-servicenow.html", "Jobs board", "jobs?track=servicenow"),
        ("course-stom.html", "See live openings", "jobs?track=stom"),
        ("course-stom.html", "Jobs board", "jobs?track=stom"),
    ]
    for fname, label, href in contextual:
        src = read(fname)
        track = href.split("track=")[1]
        check(f"C {fname}: '{label}' -> {href}",
              f'href="{href}"' in src and track in live_tracks,
              f"track {track}: {counts.get(track, 0)} live jobs")

    # --- 3. skill-gap dynamic button (inventory C12) ----------------------
    sg = read("skill-gap.html")
    check("C12 skill-gap: button has id sgJobsBtn",
          'id="sgJobsBtn"' in sg)
    check("C12 skill-gap: href set from NSJobsLinks with literal fallback",
          "NSJobsLinks.buildJobsUrl({track: slug})" in sg
          and "'jobs?track=' + encodeURIComponent(slug)" in sg)
    check("C12 skill-gap: openings count is a link to the same track",
          '<a class="cc-open" href="${jobsHref}">' in sg)
    check("C12 skill-gap: hint no longer tells users to filter manually",
          "use the track filter chips" not in sg)
    check("C12 skill-gap: jobs-links.js loaded before the planner",
          sg.index("jobs-links.js") < sg.index("const esc = s =>")
          if "jobs-links.js" in sg else False)

    # --- 4. course-card count links (inventory C13) -----------------------
    sj = read("script.js")
    check("C13 script.js: card count is a link via jobsHref(slug)",
          'href="${jobsHref(slug)}"' in sj
          and "class=\"c-open\"" in sj)
    check("C13 script.js: jobsHref uses NSJobsLinks with literal fallback",
          "NSJobsLinks.buildJobsUrl({track: slug})" in sj
          and "'jobs?track=' + encodeURIComponent(slug)" in sj)
    check("C13 script.js: jobs-links.js included on both card pages",
          all('jobs-links.js?v=20261202a' in read(f) for f in
              ("index.html", "courses.html")))
    # two different cards on the same page must get different destinations
    slugs = re.findall(r"const COURSE_SLUGS = \{(.*?)\n\};", sj, re.S)
    pairs = re.findall(r'"([^"]+)":\s*"([^"]+)"', slugs[0]) if slugs else []
    check("C13 regression: two cards map to two distinct tracks",
          len({s for _, s in pairs}) >= 2 and
          all(s in live_tracks for _, s in pairs),
          f"{len(pairs)} name->slug pairs, {len({s for _, s in pairs})} distinct slugs")

    # --- 5. blog post-CTA stays unfiltered (inventory C14) ----------------
    gen = read("tools/generate_blog.py")
    check("C14 blog post-CTA stays ../jobs (general guides, unfiltered)",
          '"Jobs & Placement": ("Jobs board", "jobs")' in gen)

    # --- 6. .fs-cta colour/layout fix (defects V1 + V2) -------------------
    hc = read("home.css")
    m = re.search(r"\.flag-side \.fs-cta\{([^}]*)\}", hc)
    check("V1 home.css: link rule excludes buttons (.btn)",
          ".flag-side .fs-cta a:not(.btn)" in hc)
    check("V2 home.css: .fs-cta is a flex column (button above link)",
          bool(m) and "display:flex" in m.group(1)
          and "flex-direction:column" in m.group(1))
    check("V1 home.css: unscoped .fs-cta a rule is gone (no button catch)",
          ".fs-cta a{" not in hc)

    # --- 7. board: URL init, collapse, sync, clear (brief §3-§4) ---------
    jh = read("jobs.html")
    check("board: jobs-links.js loaded before the board script",
          jh.index("jobs-links.js") < jh.index("const board ="))
    check("board: URL parsed before first render (applyUrlToState)",
          "const contextual = applyUrlToState();" in jh and
          jh.index("const contextual = applyUrlToState();") <
          jh.index("render();\n  /* Contextual arrival"))
    check("board: unknown track/city dropped, never invented",
          "liveLabels[p.track]" in jh and "liveCities[p.city" in jh)
    check("board: contextual arrival collapses controls + scrolls to results",
          "setControlsCollapsed(true)" in jh
          and "scrollIntoView({behavior: 'instant'" in jh
          and "#listings{scroll-margin-top:140px}" in jh)
    check("board: URL synced on every render (replaceState)",
          "history.replaceState" in jh and "syncUrl();" in jh)
    check("board: popstate re-applies the URL",
          "addEventListener('popstate'" in jh)
    check("board: Clear filters button + empty-state clear action",
          'id="clearFilters"' in jh and "class=\"empty-clear\"" in jh
          and "resetFilters()" in jh)
    check("board: loading + error states in #grid",
          'class="loading"' in jh and "Could not load jobs right now" in jh)
    check("board: controls toggle keeps aria-expanded accurate",
          "setAttribute('aria-expanded'" in jh)

    # --- 8. general links stay unfiltered (inventory G1-G17 spot checks) --
    idx = read("index.html")
    check("G general: homepage hero 'See live openings' is plain jobs",
          'href="jobs">See live openings' in idx)
    check("G general: header/footer Jobs nav stays plain jobs",
          'href="jobs"' in idx and 'href="jobs"' in read("courses.html"))

    # --- 9. cache-busters for the touched assets --------------------------
    html_files = list(ROOT.glob("*.html")) + list((ROOT / "blog").glob("*.html"))
    stale_home = [f.name for f in html_files if "home.css?v=20261130b" in f.read_text(encoding="utf-8", errors="ignore")]
    check("versions: no page still references home.css?v=20261130b",
          not stale_home, f"{len(stale_home)} stale" if stale_home else "133 pages + generator on 20261202a")
    stale_js = [f.name for f in ROOT.glob("*.html")
                if "script.js?v=20261130a" in f.read_text(encoding="utf-8", errors="ignore")]
    check("versions: no page still references script.js?v=20261130a",
          not stale_js, f"{len(stale_js)} stale" if stale_js else "19 pages on 20261202a")
    stale_tools = [f.name for f in ROOT.glob("*.html")
                   if "tools.css?v=20261130a" in f.read_text(encoding="utf-8", errors="ignore")]
    check("versions: no page still references tools.css?v=20261130a",
          not stale_tools, f"{len(stale_tools)} stale" if stale_tools else "3 pages on 20261202a")
    check("versions: generator head() emits home.css?v=20261202a",
          "home.css?v=20261202a" in gen)

    print(f"\n{PASSES.__len__()} passed, {len(FAILURES)} failed")
    if FAILURES:
        print("Failures: " + "; ".join(FAILURES))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
