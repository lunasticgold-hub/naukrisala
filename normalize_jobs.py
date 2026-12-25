#!/usr/bin/env python3
"""Normalize + sort jobs.json. Run after all fetchers in daily_refresh.sh.

- fetched: date the job was first pulled into the board (YYYY-MM-DD).
  Existing values are kept; new jobs are stamped with today's date.
- contract: normalized to Full-time / Part-time / Contract / Internship / ''.
- city: canonical city extracted from location ('' when not listed).
- Canonical posting dates (jobs-sort fix, 30 Nov 2026): every job gets
  machine-readable posted_at / discovered_at / refreshed_at timestamps
  (day precision, +05:30), a posted_date_source and a posted_at_valid
  flag. Derivation priority, highest first:
    1. `created` — employer/ATS posting date when the source is an
       employer-direct feed, else a source-provided posting date.
    2. `posted` when it parses as a YYYY-MM-DD date.
    3. `posted` relative age ("7 days ago", "yesterday") anchored to the
       discovery date — a recovery, never an invented date.
    4. Discovery-date fallback: posted_at := discovered_at, source
       "discovered_fallback", posted_at_valid False.
    5. Unknown: posted_at null, source "unknown", valid False (sorts last).
  A candidate date in the future is quarantined, never published as a
  posting date: the job falls back to (4) and the run reports how many
  future dates were quarantined. No posting date is ever invented.
- jobs sorted newest-first by (posted_at desc, discovered_at desc, id asc)
  — the same order the board renders — so the published file is already
  chronological and dedup keeps the newest copy of a duplicate.
- internships dropped: the site mentions placements only, never internships
  (founder's order 23 Nov 2026) — a job whose contract is Internship, or
  whose title carries an intern/internship word, never reaches the board.
"""
import html as htmlmod
import json
import os
import re
import datetime

SITE = os.path.dirname(os.path.abspath(__file__))
JP = os.path.join(SITE, "jobs.json")
FLAGS_JSON = os.path.join(SITE, "job_flags.json")


def load_flagged_ids():
    """Job ids hidden from the admin panel (ns_job_flags via export_job_flags.py).
    Missing or unreadable file means no flags — never aborts the refresh."""
    try:
        with open(FLAGS_JSON) as f:
            return set(json.load(f).get("job_ids") or [])
    except (FileNotFoundError, ValueError, KeyError, AttributeError):
        return set()


def norm_contract(c):
    c = (c or "").strip().lower().replace("\u2013", "-").replace("_", "-").replace(" ", "-")
    if c in ("full-time", "fulltime"):
        return "Full-time"
    if c in ("part-time", "parttime"):
        return "Part-time"
    if c in ("contract", "contractor", "temporary", "temp"):
        return "Contract"
    if c in ("internship", "intern"):
        return "Internship"
    return ""


# Company-name canonicalisation: the same employer arrives under many
# spellings ("MUFG", "Mufg", "MUFG Bank, Ltd.", ...). Merging them keeps the
# Full-time filter, the companies marquee and the per-company counts honest.
# Junk aggregator names are blanked (cards then show the location only).
COMPANY_MAP = {
    "mufg": "MUFG",
    "mufg bank, ltd.": "MUFG",
    "mufg global service private limited": "MUFG",
    "mufg global service": "MUFG",
    "jpmorganchase": "J.P. Morgan",
    "jpmorgan chase & co.": "J.P. Morgan",
    "jp morgan chase & co.": "J.P. Morgan",
    "jpmorgan chase": "J.P. Morgan",
    "jp morgan services india private limited": "J.P. Morgan",
    "jpmc candidate experience page": "J.P. Morgan",
    "citi": "Citigroup (Citi)",
    "dbs bank": "DBS",
    "dbs bank ltd": "DBS",
    "infosys ltd": "Infosys",
    "infosys limited": "Infosys",
    "deloitte": "Deloitte",
    "epam systems": "EPAM Systems",
    "wells fargo bank": "Wells Fargo",
    "accenture india private limited": "Accenture",
    "alphasense india": "AlphaSense",
    "aml rightsource india private limited": "AML RightSource",
    "birlasoft limited": "Birlasoft",
    "birlasoft": "Birlasoft",
    "genpact india pvt. ltd.": "Genpact",
    "kyndryl inc": "Kyndryl",
    "mphasis limited": "Mphasis",
    "workday india private limited": "Workday",
    "willware technologies private limited": "Willware Technologies",
    "willware technologies": "Willware Technologies",
    "remotepromsp": "",
    "remote quest jobs": "",
    "vmysmartpros": "",
    # --- companies-wall cleanup (audit fix #2, 18 Dec 2026) ---
    # Merge employer variants so the wall and the employers count
    # name each employer once; blank recruiters/job sites so they
    # never appear as employers (jobs stay on the board, unnamed).
    "state street corporation": "State Street",
    "ntt": "NTT DATA",
    "ntt data": "NTT DATA",
    "ntt data services": "NTT DATA",
    "ntt data business solutions": "NTT DATA",
    "ntt data global delivery services": "NTT DATA",
    "ntt data north america": "NTT DATA",
    "ntt america": "NTT DATA",
    "ntt ltd group services united kingdom": "NTT DATA",
    "kpmg india": "KPMG",
    "kpmg india services llp": "KPMG",
    "kpmg global services": "KPMG",
    "kpmg delivery network india 1": "KPMG",
    "mufg pension & market services": "MUFG",
    "mitsubishi ufj financial group": "MUFG",
    "pwc": "PwC",
    "pwc india": "PwC",
    "pwc acceleration center india": "PwC",
    "pricewaterhousecoopers": "PwC",
    "pricewaterhousecoopers services": "PwC",
    "pricewaterhousecoopers services llp": "PwC",
    "pricewaterhousecoopers professional services llp": "PwC",
    "dws india": "DWS",
    "genpact india": "Genpact",
    "adci": "Amazon",
    "adci - karnataka": "Amazon",
    "deutsche india": "Deutsche Bank",
    "northern operating srvs": "Northern Trust",
    "micron tech. op india llp": "Micron",
    "airbus india": "Airbus",
    "paypal india": "PayPal",
    "dtcc candidate experience site": "DTCC",
    "chase- candidate experience page": "J.P. Morgan",
    "candidate experience site": "",
    "candidate experience site - lateral": "",
    # Recruiters and job sites are not employers.
    "foundit": "",
    "catchrecruit": "",
    "converse placement services india": "",
    "advance career solutions": "",
    "career guidance technologies": "",
    "crescendo global": "",
    "crescendo global leadership hiring india": "",
    "crescendo global leadership hiring": "",
    "ejobs": "",
    "2coms": "",
    "covaicareers.com": "",
    "erm placement services": "",
    "hashone careers": "",
    "hey recruiting agency": "",
    "job junction": "",
    "witbloom training & placement": "",
    "witbloom training placement": "",
    "cephas consultancy services": "",
    "be consultancy group bv": "",
    "markit india services": "IHS Markit",
    "varian medical systems international (india)": "Varian Medical Systems",
}

# Feed artefacts stripped before lookup (audit fix #2, 18 Dec 2026):
# leading site codes ("1401 Genpact India", "E902 DWS ..."), branch
# suffixes (", Maharashtra Branch"), "Careers @ X" prefixes, and
# candidate-experience page suffixes.
_LEADING_CODE = re.compile(r"^(?:[A-Z]?\d{3,}|\d+[a-z])\s+(?=[A-Z])")
_BRANCH_SUFFIX = re.compile(r",?\s+[^,]*\bBranch$", re.I)
_CAREERS_PREFIX = re.compile(r"^careers\s*@\s*", re.I)
_CANDIDATE_SUFFIX = re.compile(
    r"[\s\-–—]*candidate experience (page|site).*$", re.I)

LEGAL_SUFFIX = re.compile(
    r",?\s+(private\s+limited|pvt\.?\s*ltd\.?|limited|ltd\.?|inc\.?|llc\.?)$",
    re.I)


def norm_company(c):
    c = re.sub(r"\s+", " ", (c or "")).strip()
    if not c:
        return ""
    # Strip feed artefacts first so the lookup sees the real name:
    # "E902 DWS India Private Limited, Maharashtra Branch" -> "DWS".
    c = _LEADING_CODE.sub("", c)
    c = _CAREERS_PREFIX.sub("", c)
    c = _BRANCH_SUFFIX.sub("", c).strip(" ,")
    low = c.lower()
    if low in COMPANY_MAP:
        return COMPANY_MAP[low]
    # "X - Candidate Experience page" names employer X; a bare
    # "Candidate Experience site ..." names no employer at all.
    cand = _CANDIDATE_SUFFIX.sub("", c).strip(" -")
    if cand != c:
        if not cand:
            return ""
        if cand.lower() in COMPANY_MAP:
            return COMPANY_MAP[cand.lower()]
        c = cand
        low = c.lower()
    # PwC service-entity spellings too long/varied to enumerate.
    if low.startswith(("pricewaterhousecoopers", "pricewater house coopers")):
        return "PwC"
    if low.startswith("adci"):
        return "Amazon"
    # Generic: strip a trailing legal suffix ("X Private Limited" -> "X").
    stripped = LEGAL_SUFFIX.sub("", c).strip(" ,")
    if stripped and stripped.lower() in COMPANY_MAP:
        return COMPANY_MAP[stripped.lower()]
    return stripped or c


def ensure_unique_ids(jobs):
    """Duplicate ids break apply.html deep-links (find() returns the first
    match). Re-derive colliding ids from the job URL, which is unique."""
    import hashlib

    seen, fixed = set(), 0
    for j in jobs:
        i = j.get("id") or ""
        if i and i not in seen:
            seen.add(i)
            continue
        prefix = (i.split("_", 1)[0] if "_" in i else "job") or "job"
        cu = canon_url(j.get("direct_url") or j.get("url"))
        j["id"] = prefix + "_" + hashlib.sha1(cu.encode()).hexdigest()[:12]
        seen.add(j["id"])
        fixed += 1
    return fixed


CITIES = [
    "Mumbai", "Delhi", "Bengaluru", "Bangalore", "Hyderabad", "Chennai", "Pune",
    "Kolkata", "Gurugram", "Gurgaon", "Noida", "Ahmedabad", "Jaipur", "Kochi",
    "Coimbatore", "Indore", "Nagpur", "Lucknow", "Chandigarh", "Bhopal",
    "Surat", "Vadodara", "Mysuru", "Mysore", "Thiruvananthapuram", "Trivandrum",
    "Visakhapatnam", "Bhubaneswar", "Guwahati", "Patna", "Ranchi", "Raipur",
    "Dehradun", "Amritsar", "Ludhiana", "Faridabad", "Ghaziabad", "Nashik",
    "Rajkot", "Vijayawada", "Madurai", "Kozhikode", "Ernakulam", "Mangaluru",
    "Mangalore", "Mysuru", "Kanpur", "Varanasi", "Agra", "Jodhpur", "Udaipur",
    "Panaji", "Puducherry", "Pondicherry", "Siliguri", "Cuttack", "Jamshedpur",
    "Dhanbad", "Ujjain", "Gwalior", "Jabalpur", "Ajmer", "Bikaner", "Mathura",
    "Bareilly", "Gorakhpur", "Haridwar", "Ambala", "Panipat", "Mohali",
]
ALIASES = {
    "Bangalore": "Bengaluru", "Gurgaon": "Gurugram", "Mysore": "Mysuru",
    "Mangalore": "Mangaluru", "Trivandrum": "Thiruvananthapuram",
    "Pondicherry": "Puducherry",
}


def city_of(loc):
    low = (loc or "").lower()
    for c in CITIES:
        if re.search(r"\b" + re.escape(c.lower()) + r"\b", low):
            return ALIASES.get(c, c)
    return ""


TRACK_PARAMS = re.compile(
    r"^(utm_[^=]*|utm|source|medium|campaign|term|content|ref|fbclid|gclid|mc_cid|mc_eid|igshid)$",
    re.I)


def canon_url(u):
    u = (u or "").strip()
    if not u:
        return ""
    u = u.split("#", 1)[0]
    if "?" in u:
        base, qs = u.split("?", 1)
        kept = sorted(
            p for p in qs.split("&")
            if p and not TRACK_PARAMS.match(p.split("=", 1)[0])
        )
        u = base + ("?" + "&".join(kept) if kept else "")
    return u.lower().rstrip("/")


def dedup_key(j):
    cu = canon_url(j.get("direct_url") or j.get("url"))
    if cu:
        return ("u", cu)
    t = re.sub(r"\s+", " ", (j.get("title") or "").lower().strip())
    c = re.sub(r"\s+", " ", (j.get("company") or "").lower().strip())
    l = (j.get("city") or "").lower() or re.sub(
        r"\s+", " ", (j.get("location") or "").lower().strip())
    return ("t", t, c, l)


def dedup(jobs):
    seen, out, dropped = set(), [], 0
    for j in jobs:  # jobs pre-sorted newest-first: first occurrence wins
        k = dedup_key(j)
        if k in seen:
            dropped += 1
            continue
        seen.add(k)
        out.append(j)
    return out, dropped


INTERN_RE = re.compile(r"\bintern(ship|ships|s)?\b", re.I)


# --- Canonical posting dates (jobs-sort fix, 30 Nov 2026) -----------------
# Employer-direct feeds publish the employer's own posting date; aggregators
# republish a source-provided one. The distinction is recorded in
# posted_date_source only — the sort itself is by timestamp either way.
EMPLOYER_SOURCES = {"ats", "ats2", "enterprise", "career-pages",
                    "aml-boards", "browser-boards"}
# Approved existing rule, mirrored from check_expired.py STALE_DAYS: a job
# older than this many days (by canonical posting date) is an OLD LISTING.
STALE_DAYS = 60
REL_AGE_RE = re.compile(
    r"^\s*(?:(\d+)\s+days?\s+ago|(yesterday)|(today))\b", re.I)
ISO_TS = "+05:30"


def parse_day(value):
    """Parse a YYYY-MM-DD or ISO-datetime string to a date, or None.

    Accepts Jooble-style datetimes with 7-digit fractions (fromisoformat
    handles them on Python 3.11+) and a trailing Z. Anything else —
    "Full-time", "7 days ago", None — is not a date and returns None."""
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    try:
        if "T" in s:
            return datetime.datetime.fromisoformat(
                s.replace("Z", "+00:00")).date()
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def day_ts(d):
    """A day-precision date as an ISO timestamp in IST, e.g.
    2026-11-26T00:00:00+05:30 — the canonical form used for posted_at,
    discovered_at and refreshed_at."""
    return f"{d.isoformat()}T00:00:00{ISO_TS}"


def canonical_dates(j, run_date):
    """Derive the canonical date fields for one job.

    Returns (posted_at, discovered_at, refreshed_at, source, valid,
    quarantined_future) — posted_at is an ISO timestamp or None, source is
    one of employer / source / discovered_fallback / unknown. No date is
    invented: the fallback is the discovery date, labelled as such."""
    fetched = parse_day(j.get("fetched"))
    discovered = fetched or run_date
    discovered_at = day_ts(discovered)
    refreshed_at = day_ts(run_date)
    src = j.get("source") or ""
    kind = "employer" if src in EMPLOYER_SOURCES else "source"

    candidates = []
    created = parse_day(j.get("created"))
    if created is not None:
        candidates.append(created)
    posted_day = parse_day(j.get("posted"))
    if posted_day is not None:
        candidates.append(posted_day)
    quarantined = 0
    for cand in candidates:
        if cand > run_date:
            # Future posting date: a data error, never published as fact.
            quarantined += 1
            continue
        return day_ts(cand), discovered_at, refreshed_at, kind, True, quarantined
    # Relative-age recovery, anchored to the discovery date: the feed text
    # ("7 days ago") was captured when the job was first seen, so the
    # anchor is the fetched date, not today.
    posted = j.get("posted")
    if isinstance(posted, str):
        m = REL_AGE_RE.match(posted)
        if m:
            if m.group(1) is not None:
                rel = discovered - datetime.timedelta(days=int(m.group(1)))
            elif m.group(2) is not None:
                rel = discovered - datetime.timedelta(days=1)
            else:
                rel = discovered
            if rel <= run_date:
                return day_ts(rel), discovered_at, refreshed_at, "source", True, quarantined
            quarantined += 1
    # No usable posting date: fall back to the discovery date, labelled.
    return discovered_at, discovered_at, refreshed_at, "discovered_fallback", False, quarantined


def sort_key(j):
    """Newest-first order: posted_at desc, discovered_at desc, id asc.
    Jobs with no posted_at at all sort after every dated job. Mirrors the
    board's client-side comparator in jobs.html — keep the two in sync."""
    posted = parse_day(j.get("posted_at"))
    disc = parse_day(j.get("discovered_at"))
    return (
        0 if posted is not None else 1,
        -(posted.toordinal() if posted is not None else 0),
        -(disc.toordinal() if disc is not None else 0),
        j.get("id") or "",
    )


# --- "(do not use)" feed-marker sanitiser (audit fix #1, 18 Dec 2026) ---
# Some employer feeds (Deutsche Bank Workday) publish internal
# "(do not use)" locations whose apply URLs carry "do-not-use-...".
# The marker must never reach a card, a count or an apply link, so it
# is stripped here, where the feed is normalised, before anything is
# counted (sync_job_counts) or rendered (jobs page, static job pages).
DO_NOT_USE_RE = re.compile(r"do[\s\-_]*not[\s\-_]*use", re.I)


def _has_marker(value):
    return bool(value) and bool(DO_NOT_USE_RE.search(str(value)))


def sanitise_do_not_use(jobs):
    """Drop or clean jobs carrying a "(do not use)" feed marker.

    - Marker in title, company, url or direct_url: drop the job. The
      apply link itself is tainted and cannot be rewritten without
      breaking it, and a tainted title/company cannot be shown.
    - Marker only in location: keep the job only if a usable city
      remains once the marker text is removed, and show that city
      alone; otherwise drop it.
    - Marker in snippet: strip the phrase and keep the job.
    Returns (jobs, removed, cleaned).
    """
    kept, removed, cleaned = [], 0, 0
    for j in jobs:
        if any(_has_marker(j.get(f))
               for f in ("title", "company", "url", "direct_url")):
            removed += 1
            continue
        if _has_marker(j.get("location")):
            loc = DO_NOT_USE_RE.sub(" ", str(j.get("location") or ""))
            loc = re.sub(r"[()\[\],]+", " ", loc)
            loc = re.sub(r"\s+", " ", loc).strip(" -")
            city = city_of(loc)
            if not city and not _has_marker(j.get("city")):
                city = j.get("city") or ""
            if not city:
                removed += 1
                continue
            j["location"] = city
            j["city"] = city
            cleaned += 1
        if _has_marker(j.get("snippet")):
            j["snippet"] = re.sub(
                r"\s+", " ", DO_NOT_USE_RE.sub(" ", j["snippet"])).strip()
            cleaned += 1
        kept.append(j)
    return kept, removed, cleaned


def is_internship(j):
    """Internship listing: contract Internship, or an intern/internship
    word in the title. Dropped by main() — placements only, per the
    founder's 23 Nov 2026 order."""
    return j.get("contract") == "Internship" or bool(
        INTERN_RE.search(j.get("title") or ""))


def clean_snippet(s):
    # Unescape until stable: some feeds double-encode (&amp;nbsp; -> &nbsp;),
    # and a single unescape leaves a visible entity in the snippet.
    s = s or ""
    for _ in range(3):
        u = htmlmod.unescape(s)
        if u == s:
            break
        s = u
    s = re.sub(r"<[^>]+>", " ", s)
    # Unterminated tag fragment at the end (a feed description cut mid-tag
    # inside the 280-char window, e.g. "...shipping AI agents<" or a
    # truncated "<a href=..."): the tag-strip above cannot match it because
    # there is no closing ">". Cut it — it is feed markup, not job text.
    # The pattern requires a tag-like start (< + letter or /), so a literal
    # "<" followed by a space (e.g. "< Back") is left alone.
    s = re.sub(r"<[a-zA-Z/][^>]*$", "", s)
    s = re.sub(r"<$", "", s)
    # Leading "< Back" is feed UI chrome (a back-button label), not job text
    # and not a tag — drop it so no snippet starts with a stray "<".
    s = re.sub(r"^<\s*Back\s+", "", s)
    # Unknown entity-like text unescape cannot decode (e.g. feed text
    # "O&M; assets" — not an entity at all): drop the stray semicolon so
    # the raw-entity validation gate does not reject the whole board.
    s = re.sub(r"&([a-zA-Z][a-zA-Z0-9]*);", r"&\1", s)
    s = re.sub(r"&#\d+;", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:280]


CUR_SYM = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "AED": "AED "}
PER_SFX = {"YEAR": "/yr", "MONTH": "/mo", "HOUR": "/hr", "WEEK": "/wk", "DAY": "/day"}


def salary_text(j):
    raw = (j.get("salary_text") or "").strip()
    if raw:
        return re.sub(r"\s+", " ", htmlmod.unescape(raw))[:80]
    mn, mx = j.get("salary_min"), j.get("salary_max")
    if mn is None and mx is None:
        return ""
    cur = (j.get("salary_currency") or "INR").upper()
    per = (j.get("salary_period") or "").upper()
    sfx = PER_SFX.get(per, "")

    def fmt(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return ""
        if cur == "INR" and v >= 100000 and per in ("YEAR", ""):
            return f"₹{v / 100000:g} L"
        return f"{CUR_SYM.get(cur, cur + ' ')}{v:,.0f}"

    if mn and mx:
        try:
            if float(mn) == float(mx):
                return (fmt(mx) + sfx).strip()
        except (TypeError, ValueError):
            pass
        if cur == "INR" and per in ("YEAR", ""):
            try:
                a, b = float(mn) / 100000, float(mx) / 100000
                if a >= 1:
                    return f"₹{a:g}–{b:g} LPA"
            except (TypeError, ValueError):
                pass
        return f"{fmt(mn)}–{fmt(mx)}{sfx}".strip()
    return (fmt(mn or mx) + sfx).strip()


def main():
    d = json.load(open(JP))
    jobs = d["jobs"]
    today = datetime.date.today().isoformat()
    run_date = datetime.date.fromisoformat(today)
    counts = {"employer": 0, "source": 0, "discovered_fallback": 0,
              "unknown": 0, "future_quarantined": 0}
    for j in jobs:
        j["fetched"] = j.get("fetched") or today
        j["contract"] = norm_contract(j.get("contract")) or "Full-time"
        j["company"] = norm_company(j.get("company"))
        j["city"] = city_of(j.get("location"))
        j["snippet"] = clean_snippet(j.get("snippet"))
        j["salary_text"] = salary_text(j)
        (j["posted_at"], j["discovered_at"], j["refreshed_at"],
         j["posted_date_source"], j["posted_at_valid"],
         quarantined) = canonical_dates(j, run_date)
        counts[j["posted_date_source"]] += 1
        counts["future_quarantined"] += quarantined
        # OLD LISTING badge: older than STALE_DAYS by the canonical posting
        # date (discovery date for fallbacks). Same approved 60-day rule as
        # the weekly sweep (check_expired.py STALE_DAYS) — maintained here
        # daily so jobs added between sweeps are badged correctly too.
        anchor = parse_day(j["posted_at"]) or parse_day(j["discovered_at"])
        j["stale"] = bool(anchor is not None
                          and (run_date - anchor).days > STALE_DAYS)
    jobs, dnu_removed, dnu_cleaned = sanitise_do_not_use(jobs)
    if dnu_removed or dnu_cleaned:
        print(f"'(do not use)' sanitiser: removed {dnu_removed} jobs, "
              f"cleaned {dnu_cleaned}")
    before = len(jobs)
    jobs = [j for j in jobs if not is_internship(j)]
    if before != len(jobs):
        print(f"removed {before - len(jobs)} internship listings (placements only)")
    jobs.sort(key=sort_key)
    jobs, dropped = dedup(jobs)
    flagged = load_flagged_ids()
    if flagged:
        before = len(jobs)
        jobs = [j for j in jobs if j.get("id") not in flagged]
        print(f"removed {before - len(jobs)} admin-flagged jobs")
    fixed = ensure_unique_ids(jobs)
    # Ids were rewritten just above (duplicate ids get a hash suffix), and
    # id is the final tie-break of sort_key — so re-sort: without this, a
    # rewritten id can land out of order against a neighbour tied on the
    # same posted/discovered date, and validate_sort check 5 fails the run
    # (1 Dec 2026: two 28 Nov jobs, refresh aborted, 453 new jobs lost).
    jobs.sort(key=sort_key)
    d["jobs"] = jobs
    d["total"] = len(jobs)
    d["fetched_at"] = today
    json.dump(d, open(JP, "w"), ensure_ascii=False)
    print(f"normalized {len(jobs)} jobs (sorted newest-first, {dropped} duplicates removed, {fixed} ids fixed)")
    print(f"posted_at: employer {counts['employer']}, source {counts['source']}, "
          f"discovered_fallback {counts['discovered_fallback']}, unknown {counts['unknown']}, "
          f"future dates quarantined {counts['future_quarantined']}")


if __name__ == "__main__":
    main()
