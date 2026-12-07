#!/usr/bin/env python3
"""Cross-page count-consistency tests for naukrisala.in (remediation, 30 Nov 2026).

Verifies, against jobs.json as the single source of truth:
  1. Every static count fallback matches jobs.json (via sync_job_counts.py --check).
  2. No stale snapshot figure survives in any HTML/JS file.
  3. Learner stories are LIVE from 3 Dec 2026 on the owner's order:
     strips visible on the homepage + all course pages, #stories visible
     on track-record; every record in placements.js still carries an
     evidence status, none marked verified (Q14 still open). The
     'not independently verified' label was removed on the owner's
     order the same day, so this check no longer requires it.
  4. The homepage bar sections reconcile with the board total
     (track bars + other tracks + General + Android == total;
      city bars + residual == total; source rows sum == total;
      donut legend AML + rest == total).
  5. The published companies figure matches the computed distinct count,
     and no banned relationship wording ("companies hiring",
     "Hiring partners", ...) survives in public copy.
  6. The homepage employer strip (M2 fix, 1 Dec 2026): every displayed
     per-employer count matches the snapshot under the shared
     normalisation; no zero-job employer is shown; no employer is
     counted twice; the two marquee groups are identical; the label
     carries the snapshot date; the scroll duration scales with the
     item count.

Usage: python3 tools/check_counts.py
Exit 0 = all pass. Exit 1 = list every failure. Run after any edit that
touches a count, and in the daily refresh before the commit.
"""
import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sync_job_counts as sjc  # noqa: E402
FAILURES = []


def fail(msg):
    FAILURES.append(msg)


def num(s):
    return int(s.replace(",", ""))


def load_jobs():
    with open(os.path.join(ROOT, "jobs.json"), encoding="utf-8") as f:
        return json.load(f)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def main():
    d = load_jobs()
    jobs = d["jobs"]
    total = d.get("total") or len(jobs)
    by_course = {}
    for j in jobs:
        by_course[j.get("course") or "general"] = by_course.get(j.get("course") or "general", 0) + 1
    aml = by_course.get("aml-kyc", 0)

    # 1. static fallbacks match jobs.json
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "sync_job_counts.py"), "--check"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        fail("sync_job_counts.py --check failed:\n" + r.stdout.strip())

    # 2. no stale snapshot figure survives (formatted figures are unique to counts)
    banned = ["7,293", "7,381", "1,169", "1,217"]
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [x for x in dirnames if x not in ("blog", "tools", ".git", "node_modules")]
        for fn in filenames:
            if not (fn.endswith(".html") or fn.endswith(".js")):
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), ROOT)
            if rel in ("jobs.json",):
                continue
            text = read(rel)
            for b in banned:
                if b in text:
                    fail(f"{rel}: stale figure {b} still present")
            for pat in (r">697<", r">567<"):
                if re.search(pat, text):
                    fail(f"{rel}: stale figure {pat.strip('>')} still present as a count")

    # 3. learner stories LIVE from 3 Dec 2026 on the owner's order.
    #    Strips visible on homepage + course pages, #stories visible on
    #    track-record; every record carries a status, none verified
    #    (Q14 still open). The disclaimer label was removed on the
    #    owner's order the same day, so it is not asserted here.
    pl = read("placements.js")
    stories = len(re.findall(r'"name":', pl))
    statuses = re.findall(r'"status": "([^"]+)"', pl)
    if stories != 46:
        fail(f"placements.js: expected 46 learner records, found {stories}")
    if len(statuses) != stories:
        fail(f"placements.js: {stories} records but only {len(statuses)} carry a status")
    bad = sorted({s for s in statuses if s not in ("verified", "evidence pending", "unsupported")})
    if bad:
        fail(f"placements.js: unknown story status values: {bad}")
    n_verified = statuses.count("verified")
    n_pending = statuses.count("evidence pending")
    n_unsupported = statuses.count("unsupported")
    if n_verified:
        fail(f"placements.js: {n_verified} stories marked verified with Q14 still open — no verification evidence exists")
    for rel in ("index.html", "track-record.html"):
        text = read(rel)
        if "learner stories published" in text:
            fail(f"{rel}: 'learner stories published' stat still present — stories are live, not published-as-verified")
        if not re.search(r'<strong>15</strong><span>placement tracks</span>', text):
            fail(f"{rel}: '15 placement tracks' proof stat not found")
    if re.search(r'<b>\d+</b><span>learner stories</span>', read("index.html")):
        fail("index.html: edge-proof 'learner stories' stat still present")
    if not re.search(r'<b>15</b><span>placement tracks</span>', read("index.html")):
        fail("index.html: edge-proof '15 placement tracks' stat not found")
    if 'id="stories" hidden' in read("track-record.html"):
        fail('track-record.html: #stories section is still hidden')
    for rel in ("index.html",) + tuple(f"course-{s}.html" for s in (
            "aml-kyc", "data-analyst", "data-science-ai", "dbi", "dotnet",
            "full-stack-python", "ib-operations", "java-fullstack",
            "power-bi", "qa-testing", "sap-fico", "servicenow", "stom",
            "web-development", "workday")):
        text = read(rel)
        m = re.search(r'<section[^>]*pl-strip[^>]*>', text)
        if not m:
            fail(f"{rel}: placements strip section not found")
        elif "hidden" in m.group(0):
            fail(f"{rel}: placements strip section is still hidden")

    # 4. homepage bar sections reconcile with the total
    idx = read("index.html")
    # track bars (first .bars block) + note
    bars_blocks = re.findall(r'<div class="bars">\n(.*?)\n          </div>', idx, re.S)
    if len(bars_blocks) != 2:
        fail(f"index.html: expected 2 .bars blocks, found {len(bars_blocks)}")
    else:
        track_vals = [num(v) for v in re.findall(r'<span class="bar-val">([\d,]+)</span>', bars_blocks[0])]
        m = re.search(r'Plus 7 more tracks: [^<]+?, with ([\d,]+) openings between them\. '
                      r'A further ([\d,]+) openings aren\'t mapped to one track, and '
                      r'([\d,]+) are Android roles\.', idx)
        if not m:
            fail("index.html: track note (other tracks / General / Android) not found")
        else:
            s = sum(track_vals) + num(m.group(1)) + num(m.group(2)) + num(m.group(3))
            if s != total:
                fail(f"index.html: track bars {track_vals} + other {m.group(1)} + General "
                     f"{m.group(2)} + Android {m.group(3)} = {s} != total {total}")
            if sum(track_vals) != sum(v for k, v in by_course.items()
                                      if k not in ("general", "android")) - num(m.group(1)):
                fail("index.html: track bars do not match the top-8 per-track counts")
        city_vals = [num(v) for v in re.findall(r'<span class="bar-val">([\d,]+)</span>', bars_blocks[1])]
        m = re.search(r'([\d,]+) further openings are in other cities, are remote, or don\'t name a single city\.',
                      idx)
        if not m:
            fail("index.html: city residual note not found")
        elif sum(city_vals) + num(m.group(1)) != total:
            fail(f"index.html: city bars {sum(city_vals)} + residual {m.group(1)} != total {total}")
    # source rows (optional since the Dec 2026 homepage redesign moved the
    # detailed breakdown off the homepage; still reconciled when present)
    src_vals = [num(v) for v in re.findall(r'<span class="sval">([\d,]+)</span>', idx)]
    if src_vals and sum(src_vals) != total:
        fail(f"index.html: source rows sum {sum(src_vals)} != total {total}")
    # donut legend
    m = re.search(r'<b>([\d,]+) openings</b>: AML &amp; KYC Analyst roles</span></li>\s*'
                  r'<li><span class="sw" style="background:#011845"></span><span><b>([\d,]+) openings</b>: everything else on the board</span></li>\s*'
                  r'<li><span class="sw" style="background:#fff;border:1px solid var\(--line\)"></span><span><b>([\d,]+) total</b>',
                  idx)
    if not m:
        fail("index.html: donut legend not found")
    elif num(m.group(1)) != aml or num(m.group(1)) + num(m.group(2)) != total or num(m.group(3)) != total:
        fail(f"index.html: donut legend AML {m.group(1)} / rest {m.group(2)} / total {m.group(3)} "
             f"does not reconcile (AML {aml}, total {total})")

    # 5. published companies figure matches the computed distinct count,
    #    and no banned relationship wording survives in public copy
    companies = {(j.get("company") or "").strip() for j in jobs}
    companies.discard("")
    companies.discard("Company not listed")
    for rel, pat in (("index.html", r'<h3>([\d,]+) companies represented</h3>'),
                     ("naukrisala-vs-career-cracker.html",
                      r'([\d,]+) companies represented in current job listings')):
        m = re.search(pat, read(rel))
        if not m:
            fail(f"{rel}: companies figure not found")
        elif num(m.group(1)) != len(companies):
            fail(f"{rel}: published companies {m.group(1)} != computed {len(companies):,}")
    # Same figure in the bold shape used by the homepage edge stats and
    # edge-proof row (Dec 2026 redesign): every occurrence must match.
    for m in re.finditer(r'<b>([\d,]+)</b><span>companies represented', read("index.html")):
        if num(m.group(1)) != len(companies):
            fail(f"index.html: bold companies figure {m.group(1)} != computed {len(companies):,}")
    for rel in ("index.html", "track-record.html", "naukrisala-vs-career-cracker.html"):
        text = read(rel)
        for phrase in ("companies hiring", "Hiring partners",
                       "companies with live openings",
                       "Where NaukriSala graduates work",
                       "Our graduates work across",
                       "counted from the board this morning"):
            if phrase in text:
                fail(f"{rel}: banned relationship/stale wording still present: {phrase!r}")

    # 6. employer strip (M2 fix, 1 Dec 2026)
    counts = sjc.employer_counts(jobs)
    n_emp = 0
    groups = re.findall(r'<div class="emp-group">\n(.*?)\n        </div>', idx, re.S)
    if len(groups) != 2:
        fail(f"index.html: expected 2 emp-groups, found {len(groups)}")
    else:
        if groups[0] != groups[1]:
            fail("index.html: the two emp-groups differ")
        items = re.findall(
            r'<span class="emp-item" data-emp="([^"]*)">.*?<small>([\d,]+) openings</small></span>',
            groups[0], re.S)
        if not items:
            fail("index.html: no emp-items found in the employer strip")
        n_emp = len(items)
        seen_keys = set()
        strip_sum = 0
        for raw_name, shown in items:
            name = html.unescape(raw_name)
            if not name.strip() or name == "Company not listed":
                fail(f"index.html: employer strip shows invalid employer {name!r}")
                continue
            k = sjc.emp_key(name)
            if k in seen_keys:
                fail(f"index.html: employer strip counts {name!r} twice (key {k!r})")
            seen_keys.add(k)
            want = counts.get(k, 0)
            if want == 0:
                fail(f"index.html: employer strip shows zero-job employer {name!r} with {shown} openings")
            elif num(shown) != want:
                fail(f"index.html: employer strip {name!r} shows {shown}, snapshot says {want}")
            strip_sum += num(shown)
        strip_def = sjc.load_employer_strip()
        if sjc.FAILURES:
            for f in sjc.FAILURES:
                fail("sync_job_counts: " + f)
        else:
            want_keys = {sjc.emp_key(e["name"]) for e in strip_def
                         if counts.get(sjc.emp_key(e["name"]), 0) > 0}
            if seen_keys != want_keys:
                fail("index.html: employer strip employers "
                     f"{sorted(seen_keys ^ want_keys)} differ from the snapshot-kept set")
            if strip_sum != sum(counts[k] for k in want_keys):
                fail(f"index.html: employer strip total {strip_sum} != "
                     f"snapshot-kept total {sum(counts[k] for k in want_keys)}")
        m = re.search(r'<div class="emp-track" style="animation-duration:(\d+)s">', idx)
        want_dur = round(sjc.EMP_STRIP_SECONDS_PER_ITEM * n_emp)
        if not m:
            fail("index.html: emp-track duration not found")
        elif int(m.group(1)) != want_dur:
            fail(f"index.html: emp-track duration {m.group(1)}s != {want_dur}s for {n_emp} items")
        m = re.search(r'<p class="emp-label">.*?counted <span data-counted-date>([^<]*)</span>', idx)
        fetched = d.get("fetched_at", "")[:10]
        if not m:
            fail("index.html: emp-label carries no counted date")
        elif m.group(1) != sjc.fmt_date(fetched):
            fail(f"index.html: emp-label counted date {m.group(1)!r} != snapshot {sjc.fmt_date(fetched)!r}")

    if FAILURES:
        print(f"FAILED ({len(FAILURES)}):")
        for f in FAILURES:
            print("  -", f)
        sys.exit(1)
    print(f"OK — all count-consistency tests pass (board {total:,}, AML {aml:,}, "
          f"{stories} stories live from 3 Dec 2026 on owner's order "
          f"({n_verified} verified, {n_pending} evidence pending, {n_unsupported} unsupported), "
          f"{len(companies):,} companies, {len(banned)} stale figures absent, "
          f"{n_emp} employers in the strip)")


if __name__ == "__main__":
    main()
