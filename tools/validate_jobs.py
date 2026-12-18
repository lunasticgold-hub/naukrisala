#!/usr/bin/env python3
"""Validate jobs.json before publication (remediation, 30 Nov 2026).

Step 1 of the publication gate: the refreshed jobs data must be
structurally sound and internally consistent before any static fallback
is generated from it. A failure here means the daily refresh restores the
last known-good snapshot and aborts — the live board keeps serving the
previous deploy.

Checks:
  1. Top level is a dict with fetched_at (YYYY-MM-DD), total and jobs.
  2. total == len(jobs).
  3. Every job is a dict with a non-empty unique id, a title and a
     snippet (both strings); company is a string (may be empty).
  4. Every job's course slug is one of the 17 known slugs (15 tracks +
     general + android); a missing course is treated as general.
  5. No snippet contains a raw HTML entity (&...;) — the repair pipeline
     decodes them before storage.
  6. Sanity: 0 < AML/KYC count < total.
  7. No job field contains a "(do not use)" / "do-not-use" feed marker
     (audit fix #1, 18 Dec 2026; normalize_jobs.py strips them, this
     gate proves none survived).

Usage: python3 tools/validate_jobs.py [path-to-jobs.json]
Exit 0 = valid. Exit 1 = list every failure.
"""
import json
import re
import sys

DO_NOT_USE_RE = re.compile(r"do[\s\-_]*not[\s\-_]*use", re.I)

KNOWN_SLUGS = {
    "general", "android",
    "aml-kyc", "java-fullstack", "data-science-ai", "qa-testing",
    "python-fullstack", "dbi", "data-analyst", "dotnet", "web-dev",
    "workday", "servicenow", "ib-operations", "power-bi", "sap-fico",
    "stom",
}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "jobs.json"
    failures = []
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        print(f"FAILED: {path} is not readable JSON: {e}")
        return 1
    if not isinstance(d, dict):
        print("FAILED: top level is not an object")
        return 1
    fetched_at = d.get("fetched_at")
    if not isinstance(fetched_at, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fetched_at):
        failures.append(f"fetched_at missing or not YYYY-MM-DD: {fetched_at!r}")
    total = d.get("total")
    jobs = d.get("jobs")
    if not isinstance(jobs, list):
        print("FAILED: 'jobs' is not a list")
        return 1
    if total != len(jobs):
        failures.append(f"total {total} != len(jobs) {len(jobs)}")
    seen_ids = set()
    aml = 0
    for i, j in enumerate(jobs):
        where = f"jobs[{i}]"
        if not isinstance(j, dict):
            failures.append(f"{where}: not an object")
            continue
        jid = j.get("id")
        if not isinstance(jid, str) or not jid:
            failures.append(f"{where}: missing/empty id")
        elif jid in seen_ids:
            failures.append(f"{where}: duplicate id {jid!r}")
        else:
            seen_ids.add(jid)
        if not isinstance(j.get("title"), str) or not j.get("title"):
            failures.append(f"{where} ({jid}): missing/empty title")
        snippet = j.get("snippet")
        if not isinstance(snippet, str):
            failures.append(f"{where} ({jid}): snippet is not a string")
        elif re.search(r"&[a-zA-Z]+;|&#\d+;", snippet):
            failures.append(f"{where} ({jid}): snippet still contains a raw HTML entity")
        if not isinstance(j.get("company"), str):
            failures.append(f"{where} ({jid}): company is not a string")
        for field in ("title", "company", "location", "city",
                      "url", "direct_url", "snippet"):
            v = j.get(field)
            if isinstance(v, str) and DO_NOT_USE_RE.search(v):
                failures.append(
                    f"{where} ({jid}): {field} contains '(do not use)' "
                    f"feed marker")
        course = j.get("course") or "general"
        if course not in KNOWN_SLUGS:
            failures.append(f"{where} ({jid}): unknown course slug {course!r}")
        if course == "aml-kyc":
            aml += 1
    if not (0 < aml < len(jobs)):
        failures.append(f"AML/KYC count {aml} is not between 0 and total {len(jobs)}")
    if failures:
        print(f"FAILED ({len(failures)}):")
        for f in failures[:20]:
            print("  -", f)
        if len(failures) > 20:
            print(f"  ... and {len(failures) - 20} more")
        return 1
    print(f"OK — jobs.json valid (total {len(jobs):,}, AML {aml:,}, fetched_at {fetched_at})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
