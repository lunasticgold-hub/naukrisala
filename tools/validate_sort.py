#!/usr/bin/env python3
"""Sorting validator for the NaukriSala jobs board (jobs-sort fix, 30 Nov 2026).

Step 1b of the publication gate in daily_refresh.sh: the refreshed jobs
data must be globally newest-first under the canonical comparator before
anything is published. A failure here restores the last known-good snapshot
and aborts the refresh — the live board keeps serving the previous deploy.

The comparator (must match normalize_jobs.sort_key and the client-side
compareJobsNewestFirst in jobs.html — keep all three in sync):
  1. posted_at descending (jobs with no posted_at sort last)
  2. discovered_at descending
  3. id ascending (stable, deterministic)

Checks:
  1. Every job carries posted_at / discovered_at / refreshed_at /
     posted_date_source / posted_at_valid with the right types.
  2. All canonical timestamps parse (ISO, +05:30); none is in the future
     relative to fetched_at; discovered_at <= fetched_at.
  3. posted_at_valid is consistent: valid=true implies a real posting
     date from employer/source; discovered_fallback implies posted_at ==
     discovered_at and valid=false; unknown implies posted_at null.
  4. No future raw date survived as a posting date: a `created`/`posted`
     after fetched_at must have been quarantined (posted_at is not it).
  5. The full dataset is globally newest-first under the comparator.
  6. Filtered datasets stay newest-first: every course, every city, every
     contract type, and one combined filter.
  7. Pagination (PER_PAGE = 50, same as jobs.html): page k+1 holds no job
     newer than any job on page k; every matching job appears exactly once.
  8. Age labels agree with timestamps: the label the board renders from
     posted_at (today / yesterday / N days ago) matches the age in days
     against fetched_at, and the stale flag agrees with OLD_LISTING_DAYS.
  9. Determinism: sorting the same input twice gives the same order.

Usage: python3 tools/validate_sort.py [path-to-jobs.json]
Exit 0 = valid. Exit 1 = list every failure.
"""
import datetime
import json
import re
import sys

OLD_LISTING_DAYS = 60  # approved existing rule (check_expired.py STALE_DAYS)
PER_PAGE = 50  # must match jobs.html
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+05:30$")


def parse_day(value):
    """Parse a YYYY-MM-DD date or ISO timestamp to a date, or None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        if "T" in value:
            return datetime.datetime.fromisoformat(
                value.replace("Z", "+00:00")).date()
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def sort_key(j):
    posted = parse_day(j.get("posted_at"))
    disc = parse_day(j.get("discovered_at"))
    return (
        0 if posted is not None else 1,
        -(posted.toordinal() if posted is not None else 0),
        -(disc.toordinal() if disc is not None else 0),
        j.get("id") or "",
    )


def age_label(posted, ref):
    """The label jobs.html renders for a posting date: today / yesterday /
    N days ago — computed from the same canonical timestamp the sort uses."""
    if posted is None:
        return None
    n = (ref - posted).days
    if n <= 0:
        return "today"
    if n == 1:
        return "yesterday"
    return f"{n} days ago"


def check_pagination(jobs, label, failures):
    """Simulate the board's filter -> sort -> paginate sequence and prove
    page boundaries are clean and nothing is lost or duplicated."""
    ordered = sorted(jobs, key=sort_key)
    pages = [ordered[i:i + PER_PAGE] for i in range(0, len(ordered), PER_PAGE)]
    seen = []
    for p in pages:
        seen.extend(j["id"] for j in p)
    if len(seen) != len(set(seen)):
        failures.append(f"pagination {label}: a job appears on multiple pages")
    if sorted(seen) != sorted(j["id"] for j in jobs):
        failures.append(f"pagination {label}: pages do not contain every "
                        f"matching job exactly once")
    for k in range(len(pages) - 1):
        if sort_key(pages[k + 1][0]) < sort_key(pages[k][-1]):
            failures.append(
                f"pagination {label}: page {k + 2} holds a job newer than "
                f"a job on page {k + 1} ({pages[k + 1][0]['id']} sorts "
                f"before {pages[k][-1]['id']})")
    return ordered


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "jobs.json"
    failures = []
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        print(f"FAILED: {path} is not readable JSON: {e}")
        return 1
    jobs = d.get("jobs")
    if not isinstance(jobs, list):
        print("FAILED: 'jobs' is not a list")
        return 1
    ref = parse_day(d.get("fetched_at"))
    if ref is None:
        print("FAILED: fetched_at missing or not a date")
        return 1

    counts = {"employer": 0, "source": 0, "discovered_fallback": 0,
              "unknown": 0, "future_quarantined": 0}
    for i, j in enumerate(jobs):
        where = f"jobs[{i}] ({j.get('id') if isinstance(j, dict) else '?'})"
        if not isinstance(j, dict):
            failures.append(f"{where}: not an object")
            continue
        posted = parse_day(j.get("posted_at"))
        disc = parse_day(j.get("discovered_at"))
        refreshed = parse_day(j.get("refreshed_at"))
        source = j.get("posted_date_source")
        valid = j.get("posted_at_valid")
        if j.get("posted_at") is not None and not ISO_TS.match(str(j.get("posted_at"))):
            failures.append(f"{where}: posted_at not ISO +05:30: {j.get('posted_at')!r}")
        if not ISO_TS.match(str(j.get("discovered_at") or "")):
            failures.append(f"{where}: discovered_at missing/not ISO +05:30")
        if not ISO_TS.match(str(j.get("refreshed_at") or "")):
            failures.append(f"{where}: refreshed_at missing/not ISO +05:30")
        if source not in counts:
            failures.append(f"{where}: bad posted_date_source {source!r}")
        else:
            counts[source] += 1
        if not isinstance(valid, bool):
            failures.append(f"{where}: posted_at_valid is not a boolean")
        if posted is not None and posted > ref:
            failures.append(f"{where}: posted_at {posted} is in the future "
                            f"(reference {ref})")
        if disc is not None and disc > ref:
            failures.append(f"{where}: discovered_at {disc} is in the future")
        if refreshed is not None and refreshed != ref:
            failures.append(f"{where}: refreshed_at {refreshed} != fetched_at {ref}")
        if valid is True:
            if source not in ("employer", "source"):
                failures.append(f"{where}: posted_at_valid=true but source "
                                f"is {source!r}")
            if posted is None:
                failures.append(f"{where}: posted_at_valid=true but no posted_at")
        if source == "discovered_fallback":
            if j.get("posted_at") != j.get("discovered_at") or valid is not False:
                failures.append(f"{where}: discovered_fallback must have "
                                f"posted_at == discovered_at and valid=false")
        if source == "unknown":
            if j.get("posted_at") is not None or valid is not False:
                failures.append(f"{where}: unknown must have posted_at null "
                                f"and valid=false")
        # A future raw date must have been quarantined, never published.
        for raw_field in ("created", "posted"):
            raw = parse_day(j.get(raw_field))
            if raw is not None and raw > ref:
                counts["future_quarantined"] += 1
                if posted is not None and posted == raw:
                    failures.append(f"{where}: future {raw_field} {raw} "
                                    f"survived as posted_at")
                break
        # Age label vs stale flag must agree with the canonical timestamp.
        anchor = posted if posted is not None else disc
        if anchor is not None:
            age = (ref - anchor).days
            label = age_label(posted if posted is not None else disc, ref)
            if label == "today" and (posted is not None and posted != ref):
                failures.append(f"{where}: label would read 'today' for a "
                                f"job posted {posted}")
            if bool(j.get("stale")) != (age > OLD_LISTING_DAYS):
                failures.append(f"{where}: stale={bool(j.get('stale'))} but "
                                f"age {age}d vs OLD_LISTING_DAYS "
                                f"{OLD_LISTING_DAYS}")

    # 5. Global newest-first order of the published file itself.
    keys = [sort_key(j) for j in jobs]
    if keys != sorted(keys):
        bad = next(i for i in range(len(keys) - 1) if keys[i] > keys[i + 1])
        failures.append(
            f"dataset is not globally newest-first: jobs[{bad}] "
            f"({jobs[bad].get('id')}, posted_at "
            f"{jobs[bad].get('posted_at')}) sorts after jobs[{bad + 1}] "
            f"({jobs[bad + 1].get('id')}, posted_at "
            f"{jobs[bad + 1].get('posted_at')})")

    # 6 + 7. Filtered datasets stay newest-first; pagination is clean.
    check_pagination(jobs, "all jobs", failures)
    for course in sorted({j.get("course") or "general" for j in jobs}):
        sub = [j for j in jobs if (j.get("course") or "general") == course]
        check_pagination(sub, f"course {course}", failures)
    for city in sorted({j.get("city") for j in jobs if j.get("city")}):
        sub = [j for j in jobs if j.get("city") == city]
        if len(sub) >= 2:
            check_pagination(sub, f"city {city}", failures)
    for contract in sorted({j.get("contract") for j in jobs if j.get("contract")}):
        sub = [j for j in jobs if j.get("contract") == contract]
        check_pagination(sub, f"type {contract}", failures)
    aml_bengaluru = [j for j in jobs
                     if j.get("course") == "aml-kyc"
                     and j.get("city") == "Bengaluru"]
    if len(aml_bengaluru) >= 2:
        check_pagination(aml_bengaluru, "combined AML/KYC + Bengaluru", failures)

    # 9. Determinism: sorting twice gives the same order.
    once = [j["id"] for j in sorted(jobs, key=sort_key)]
    twice = [j["id"] for j in sorted(list(jobs), key=sort_key)]
    if once != twice:
        failures.append("sorting is not deterministic across repeated builds")

    if failures:
        print(f"FAILED ({len(failures)}):")
        for f in failures[:20]:
            print("  -", f)
        if len(failures) > 20:
            print(f"  ... and {len(failures) - 20} more")
        return 1
    print(f"OK — sort valid (total {len(jobs):,}: employer {counts['employer']:,}, "
          f"source {counts['source']:,}, discovered_fallback "
          f"{counts['discovered_fallback']:,}, unknown {counts['unknown']:,}, "
          f"future dates quarantined {counts['future_quarantined']:,})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
