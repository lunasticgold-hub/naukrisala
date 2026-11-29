#!/usr/bin/env python3
"""Normalize + sort jobs.json. Run after all fetchers in daily_refresh.sh.

- fetched: date the job was first pulled into the board (YYYY-MM-DD).
  Existing values are kept; new jobs are stamped with today's date.
- contract: normalized to Full-time / Part-time / Contract / Internship / ''.
- city: canonical city extracted from location ('' when not listed).
- jobs sorted newest-first by (fetched, created) so fresh pulls sit on top.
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
}

LEGAL_SUFFIX = re.compile(
    r",?\s+(private\s+limited|pvt\.?\s*ltd\.?|limited|ltd\.?|inc\.?|llc\.?)$",
    re.I)


def norm_company(c):
    c = (c or "").strip()
    if not c:
        return ""
    low = c.lower()
    if low in COMPANY_MAP:
        return COMPANY_MAP[low]
    # Generic: strip a trailing legal suffix ("X Private Limited" -> "X").
    stripped = LEGAL_SUFFIX.sub("", c).strip()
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
    for j in jobs:
        j["fetched"] = j.get("fetched") or today
        j["contract"] = norm_contract(j.get("contract")) or "Full-time"
        j["company"] = norm_company(j.get("company"))
        j["city"] = city_of(j.get("location"))
        j["snippet"] = clean_snippet(j.get("snippet"))
        j["salary_text"] = salary_text(j)
    before = len(jobs)
    jobs = [j for j in jobs if not is_internship(j)]
    if before != len(jobs):
        print(f"removed {before - len(jobs)} internship listings (placements only)")
    jobs.sort(key=lambda j: (j["fetched"], j.get("created") or ""), reverse=True)
    jobs, dropped = dedup(jobs)
    flagged = load_flagged_ids()
    if flagged:
        before = len(jobs)
        jobs = [j for j in jobs if j.get("id") not in flagged]
        print(f"removed {before - len(jobs)} admin-flagged jobs")
    fixed = ensure_unique_ids(jobs)
    d["jobs"] = jobs
    d["total"] = len(jobs)
    d["fetched_at"] = today
    json.dump(d, open(JP, "w"), ensure_ascii=False)
    print(f"normalized {len(jobs)} jobs (sorted newest-first, {dropped} duplicates removed, {fixed} ids fixed)")


if __name__ == "__main__":
    main()
