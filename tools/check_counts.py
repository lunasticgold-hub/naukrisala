#!/usr/bin/env python3
"""Cross-page count-consistency tests for naukrisala.in (remediation, 30 Nov 2026).

Verifies, against jobs.json as the single source of truth:
  1. Every static count fallback matches jobs.json (via sync_job_counts.py --check).
  2. No stale snapshot figure survives in any HTML/JS file.
  3. The published "46 learner stories" count matches placements.js.
  4. The homepage bar sections reconcile with the board total
     (track bars + other tracks + General + Android == total;
      city bars + residual == total; source rows sum == total;
      donut legend AML + rest == total).

Usage: python3 tools/check_counts.py
Exit 0 = all pass. Exit 1 = list every failure. Run after any edit that
touches a count, and in the daily refresh before the commit.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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

    # 3. published learner-stories count matches placements.js
    pl = read("placements.js")
    stories = len(re.findall(r'"name":', pl))
    for rel in ("index.html", "track-record.html"):
        text = read(rel)
        m = re.search(r'<strong>(\d+)</strong><span>learner stories published</span>', text)
        if not m:
            fail(f"{rel}: 'learner stories published' pstat not found")
        elif int(m.group(1)) != stories:
            fail(f"{rel}: published stories {m.group(1)} != placements.js {stories}")
    # edge-proof row uses the shorter label
    m = re.search(r'<b>(\d+)</b><span>learner stories</span>', read("index.html"))
    if m and int(m.group(1)) != stories:
        fail(f"index.html: edge-proof stories {m.group(1)} != placements.js {stories}")

    # 4. homepage bar sections reconcile with the total
    idx = read("index.html")
    # track bars (first .bars block) + note
    bars_blocks = re.findall(r'<div class="bars">\n(.*?)\n          </div>', idx, re.S)
    if len(bars_blocks) != 2:
        fail(f"index.html: expected 2 .bars blocks, found {len(bars_blocks)}")
    else:
        track_vals = [num(v) for v in re.findall(r'<span class="bar-val">([\d,]+)</span>', bars_blocks[0])]
        m = re.search(r'Plus 7 more tracks — [^—]+ — with ([\d,]+) openings between them\. '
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
    # source rows
    src_vals = [num(v) for v in re.findall(r'<span class="sval">([\d,]+)</span>', idx)]
    if src_vals and sum(src_vals) != total:
        fail(f"index.html: source rows sum {sum(src_vals)} != total {total}")
    if not src_vals:
        fail("index.html: no source rows found")
    # donut legend
    m = re.search(r'<b>([\d,]+) openings</b> — AML &amp; KYC Analyst roles</span></li>\s*'
                  r'<li><span class="sw" style="background:#011845"></span><span><b>([\d,]+) openings</b> — everything else on the board</span></li>\s*'
                  r'<li><span class="sw" style="background:#fff;border:1px solid var\(--line\)"></span><span><b>([\d,]+) total</b>',
                  idx)
    if not m:
        fail("index.html: donut legend not found")
    elif num(m.group(1)) != aml or num(m.group(1)) + num(m.group(2)) != total or num(m.group(3)) != total:
        fail(f"index.html: donut legend AML {m.group(1)} / rest {m.group(2)} / total {m.group(3)} "
             f"does not reconcile (AML {aml}, total {total})")

    if FAILURES:
        print(f"FAILED ({len(FAILURES)}):")
        for f in FAILURES:
            print("  -", f)
        sys.exit(1)
    print(f"OK — all count-consistency tests pass (board {total:,}, AML {aml:,}, "
          f"{stories} stories, {len(banned)} stale figures absent)")


if __name__ == "__main__":
    main()
