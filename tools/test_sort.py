#!/usr/bin/env python3
"""Regression tests for jobs-board sorting (jobs-sort fix, 30 Nov 2026).

Covers the brief's mandatory cases on synthetic data (reference date
2026-11-30, the board's fetched_at on the day of the fix):
  Job A 4 days old, B 64, C 84, D 119, E 140, F 165 — expected order
  A, B, C, D, E, F — plus today, yesterday, equal posting dates,
  missing posting date, invalid date, future date, discovery-date
  fallback, duplicate jobs, track filters, combined filters and page
  boundaries.

Raw jobs are built the way the fetchers produce them (created / posted /
fetched as the sources give them) and run through the real derivation
(normalize_jobs.canonical_dates), so the test exercises the production
path, not hand-made canonical fields.

Both implementations of the comparator are exercised:
  * Python — normalize_jobs.sort_key (the pipeline)
  * JavaScript — compareJobsNewestFirst extracted verbatim from jobs.html
    and run under node (the board)

Negative test: the same file with the 4-day-old job deliberately placed
after the 165-day-old job must FAIL validation; restoring the correct
order must PASS. A file with a future posting date must also FAIL.

Usage: python3 tools/test_sort.py
Exit 0 = all tests pass. Exit 1 = any failure.
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SITE)
sys.path.insert(0, os.path.join(SITE, "tools"))
import normalize_jobs  # noqa: E402
import validate_sort  # noqa: E402

REF = datetime.date(2026, 11, 30)
PER_PAGE_TEST = 2


def ts(d):
    return f"{d.isoformat()}T00:00:00+05:30"


def raw_job(jid, created_days_ago=None, posted=None, course="general",
            city="Bengaluru", discovered_days_ago=None, company="Acme",
            source="jooble"):
    """A job as a fetcher would deliver it: raw created/posted/fetched."""
    disc = REF - datetime.timedelta(
        days=0 if discovered_days_ago is None else discovered_days_ago)
    created = None if created_days_ago is None else (
        REF - datetime.timedelta(days=created_days_ago)).isoformat()
    return {
        "id": jid, "course": course, "course_label": course,
        "title": f"Test {jid}", "company": company, "location": city,
        "city": city, "contract": "Full-time", "snippet": "test",
        "url": f"https://example.com/{jid}",
        "direct_url": f"https://example.com/{jid}",
        "source": source, "fetched": disc.isoformat(),
        "created": created, "posted": posted,
    }


def canonical(raw):
    """Run a raw job through the production derivation, as normalize does."""
    j = dict(raw)
    (j["posted_at"], j["discovered_at"], j["refreshed_at"],
     j["posted_date_source"], j["posted_at_valid"],
     j["_quarantined"]) = normalize_jobs.canonical_dates(j, REF)
    anchor = normalize_jobs.parse_day(j["posted_at"]) or \
        normalize_jobs.parse_day(j["discovered_at"])
    j["stale"] = bool(anchor is not None
                      and (REF - anchor).days > normalize_jobs.STALE_DAYS)
    j.pop("_quarantined")
    return j


def extract_js_comparator():
    """Pull the sort helpers verbatim out of jobs.html (brace-matching)."""
    html = open(os.path.join(SITE, "jobs.html"), encoding="utf-8").read()
    start = html.index("function getValidPostedTimestamp")
    begin = html.index("function compareJobsNewestFirst")
    depth, i = 0, html.index("{", begin)
    while True:
        if html[i] == "{":
            depth += 1
        elif html[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    return html[start:i + 1]


def run_js(jobs, expression):
    code = extract_js_comparator() + "\n" + \
        "const jobs = " + json.dumps(jobs) + ";\n" + expression
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"node failed:\n{r.stderr}")
    return json.loads(r.stdout)


def check(name, got, want):
    if got != want:
        print(f"FAIL {name}: got {got}, want {want}")
        return False
    print(f"ok   {name}")
    return True


def main():
    ok = True
    # --- mandatory A-F jobs + edge cases (raw, then canonicalised) -----
    raws = [
        raw_job("job-a", 4, course="aml-kyc"),
        raw_job("job-b", 64, course="aml-kyc"),
        raw_job("job-c", 84),
        raw_job("job-d", 119),
        raw_job("job-e", 140),
        raw_job("job-f", 165),
        raw_job("job-g", 0),                        # today
        raw_job("job-h", 1),                        # yesterday
        raw_job("job-i", 10, discovered_days_ago=9),    # equal posted, newer discovered
        raw_job("job-j", 10, discovered_days_ago=10),
        raw_job("job-k", 10, discovered_days_ago=10),   # equal posted+discovered -> id asc
        raw_job("job-l", None, posted="", discovered_days_ago=0),  # missing date -> fallback
        raw_job("job-m", None, posted="Full-time", discovered_days_ago=0),  # invalid -> fallback
        raw_job("job-n", -5, discovered_days_ago=0),    # future date -> quarantined -> fallback
        raw_job("job-o", None, posted="7 days ago, Full-time",
                discovered_days_ago=12, source="serpapi"),  # relative-age recovery
    ]
    jobs = [canonical(r) for r in raws]
    by_id = {j["id"]: j for j in jobs}
    ok &= check("future date quarantined to discovery fallback",
                (by_id["job-n"]["posted_date_source"],
                 by_id["job-n"]["posted_at_valid"],
                 by_id["job-n"]["posted_at"]),
                ("discovered_fallback", False, ts(REF)))
    ok &= check("relative age recovered from discovery date",
                (by_id["job-o"]["posted_at"], by_id["job-o"]["posted_date_source"]),
                (ts(REF - datetime.timedelta(days=19)), "source"))
    ok &= check("missing date falls back to discovery",
                by_id["job-l"]["posted_date_source"], "discovered_fallback")
    ok &= check("invalid date falls back to discovery",
                by_id["job-m"]["posted_date_source"], "discovered_fallback")

    # posted: g 0d, h 1d, a 4d, n 0d(fallback=discovered today), l/m 0d
    # (fallback=discovered today), o 19d, i/j/k 10d, b 64d, c 84d, d 119d,
    # e 140d, f 165d. Within the same posted day, discovered desc, then id.
    want_py = ["job-g", "job-l", "job-m", "job-n", "job-h", "job-a",
               "job-i", "job-j", "job-k", "job-o", "job-b", "job-c",
               "job-d", "job-e", "job-f"]
    got_py = [j["id"] for j in sorted(jobs, key=normalize_jobs.sort_key)]
    ok &= check("python A-F + edges order", got_py, want_py)
    # A before F specifically, and A ahead of every older posting:
    ok &= check("4-day job A ahead of 165-day job F",
                got_py.index("job-a") < got_py.index("job-f"), True)

    got_js = run_js(
        jobs,
        "console.log(JSON.stringify([...jobs].sort(compareJobsNewestFirst).map(j => j.id)))")
    ok &= check("javascript A-F + edges order", got_js, want_py)

    # --- filters: complete filtered set sorted, never per-track merged --
    aml = [j for j in jobs if j["course"] == "aml-kyc"]
    got_aml = [j["id"] for j in sorted(aml, key=normalize_jobs.sort_key)]
    ok &= check("AML/KYC filter stays newest-first", got_aml, ["job-a", "job-b"])
    combined = [j for j in jobs if j["course"] == "aml-kyc" and j["city"] == "Bengaluru"]
    got_comb = [j["id"] for j in sorted(combined, key=normalize_jobs.sort_key)]
    ok &= check("combined filter (track + city)", got_comb, ["job-a", "job-b"])

    # --- page boundaries (page size 2): no newer job on a later page ---
    ordered = sorted(jobs, key=normalize_jobs.sort_key)
    pages = [ordered[i:i + PER_PAGE_TEST]
             for i in range(0, len(ordered), PER_PAGE_TEST)]
    boundary_ok = all(
        normalize_jobs.sort_key(pages[k + 1][0]) >= normalize_jobs.sort_key(pages[k][-1])
        for k in range(len(pages) - 1))
    flat = [j["id"] for p in pages for j in p]
    ok &= check("page boundaries clean", boundary_ok, True)
    ok &= check("pagination covers every job once", sorted(flat), sorted(j["id"] for j in jobs))

    # --- duplicates: dedup keeps the newest copy -----------------------
    dup_old = canonical(raw_job("job-a", 4))
    dup_new = canonical(raw_job("job-a", 1))
    deduped, dropped = normalize_jobs.dedup(
        sorted([dup_old, dup_new], key=normalize_jobs.sort_key))
    ok &= check("dedup keeps newest copy", (len(deduped), dropped), (1, 1))
    ok &= check("dedup kept the newer posting",
                deduped[0]["posted_at"], ts(REF - datetime.timedelta(days=1)))

    # --- validator: correct file passes ---------------------------------
    data = {"fetched_at": REF.isoformat(), "source": "test",
            "total": len(jobs), "jobs": sorted(jobs, key=normalize_jobs.sort_key)}
    with tempfile.TemporaryDirectory() as td:
        good = os.path.join(td, "good.json")
        json.dump(data, open(good, "w"))
        r = subprocess.run([sys.executable, os.path.join(SITE, "tools", "validate_sort.py"), good],
                           capture_output=True, text=True)
        ok &= check("validator passes correct order", r.returncode, 0)
        if r.returncode != 0:
            print(r.stdout)

        # --- NEGATIVE TEST 1: 4-day job deliberately after 165-day job --
        misordered = list(data["jobs"])
        a = next(j for j in misordered if j["id"] == "job-a")
        f = next(j for j in misordered if j["id"] == "job-f")
        misordered.remove(a)
        misordered.insert(misordered.index(f) + 1, a)
        bad_path = os.path.join(td, "misordered.json")
        json.dump({**data, "jobs": misordered}, open(bad_path, "w"))
        r = subprocess.run([sys.executable, os.path.join(SITE, "tools", "validate_sort.py"), bad_path],
                           capture_output=True, text=True)
        ok &= check("NEGATIVE: A-after-F file fails validation", r.returncode, 1)
        ok &= check("NEGATIVE: failure names the misordered job",
                    ("job-a" in r.stdout and "newest-first" in r.stdout), True)
        if r.returncode != 1:
            print(r.stdout)

        # --- NEGATIVE TEST 2: future posting date must fail -------------
        future = dict(by_id["job-g"])
        future["id"] = "job-future"
        future["posted_at"] = ts(REF + datetime.timedelta(days=5))
        future["posted_date_source"] = "source"
        future["posted_at_valid"] = True
        fut_data = {**data,
                    "jobs": sorted(jobs + [future], key=normalize_jobs.sort_key),
                    "total": len(jobs) + 1}
        fut_path = os.path.join(td, "future.json")
        json.dump(fut_data, open(fut_path, "w"))
        r = subprocess.run([sys.executable, os.path.join(SITE, "tools", "validate_sort.py"), fut_path],
                           capture_output=True, text=True)
        ok &= check("NEGATIVE: future posted_at fails validation", r.returncode, 1)

    # --- jobs.html really does filter -> sort -> paginate ---------------
    html = open(os.path.join(SITE, "jobs.html"), encoding="utf-8").read()
    ok &= check("jobs.html uses compareJobsNewestFirst",
                "compareJobsNewestFirst" in html, True)
    ok &= check("jobs.html sorts the filtered list before slicing",
                ("currentList()" in html and ".slice(start, start + PER_PAGE)" in html), True)
    ok &= check("jobs.html has Company A-Z sort option",
                'value="company"' in html, True)
    ok &= check("jobs.html announces sort to screen readers",
                'aria-live="polite"' in html, True)

    print("ALL SORT TESTS PASSED" if ok else "SORT TESTS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
