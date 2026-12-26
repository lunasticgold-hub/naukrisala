#!/usr/bin/env python3
"""Generate static AML & KYC job pages (SEO Phase 4) and city pages (Phase 5).

Reads jobs.json, writes:
  jobs/<slug>-<id>.html      one page per eligible AML & KYC job
  jobs/aml-kyc/<city>.html   city landing pages (>=10 live AML & KYC jobs)
  jobs/manifest.json         generated pages with dates (sitemap input)
  jobs/removed-urls.json     URLs generated previously but no longer eligible
  jobs/skip-log.json         skipped AML & KYC jobs with reasons
and refreshes the static first page of results inside jobs.html.

Eligible: title, company, city, apply URL, snippet >= 80 chars (or extracted
skills), and validThrough (posted_at + 30 days) still in the future.
Summaries are written from structured fields only; employer text is never
copied. Skills are extracted only when explicitly present in title/snippet.
Idempotent: unchanged pages are not rewritten; stale pages are removed.
"""
import html
import json
import os
import re
import sys
from urllib.parse import quote
from collections import Counter, defaultdict
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://naukrisala.in"
VALID_DAYS = 30
MIN_SNIPPET = 80
CITY_MIN_LIVE = 10

SKILL_LEXICON = [
    "KYC", "AML", "CDD", "EDD", "customer due diligence",
    "enhanced due diligence", "sanctions screening", "PEP screening",
    "name screening", "watchlist screening", "transaction monitoring",
    "SAR", "STR", "adverse media", "source of funds", "source of wealth",
    "risk rating", "customer onboarding", "periodic review",
    "financial crime", "fraud prevention", "compliance", "audit",
    "Actimize", "Mantas", "Fircosoft", "Dow Jones", "World-Check",
    "LexisNexis", "CAMS", "CFCS", "Excel", "SQL", "Python",
]
EMPLOYMENT = {"Full-time": "FULL_TIME", "Part-time": "PART_TIME",
              "Contract": "CONTRACTOR", "Internship": "INTERN",
              "Temporary": "TEMPORARY"}


def slugify(text, limit=70):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:limit].strip("-") or "job"


def esc(x):
    return html.escape(str(x or ""), quote=True)


def extract_skills(job):
    hay = f"{job.get('title','')} {job.get('snippet','')}"
    found = []
    for skill in SKILL_LEXICON:
        if re.search(r"(?<![A-Za-z])" + re.escape(skill) + r"(?![A-Za-z])",
                     hay, re.I):
            found.append(skill)
    return found[:10]


def posted_date(job):
    raw = (job.get("posted_at") or "")[:10]
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def eligibility(job, today):
    for field in ("title", "company", "city"):
        if not str(job.get(field) or "").strip():
            return f"missing {field}"
    url = job.get("direct_url") or job.get("url") or ""
    if not re.match(r"https?://", url):
        return "missing apply URL"
    pd = posted_date(job)
    if not pd:
        return "missing posted date"
    if pd + timedelta(days=VALID_DAYS) <= today:
        return "validThrough already past"
    snippet = (job.get("snippet") or "").strip()
    if len(snippet) < MIN_SNIPPET and not extract_skills(job):
        return "thin: no usable snippet or skills"
    return None


def page_path(job):
    slug = "-".join(x for x in [slugify(job["title"], 45), slugify(job["company"], 22), slugify(job["city"], 18)] if x)
    jid = slugify(str(job["id"]), 60)
    return f"jobs/{slug}-{jid}.html", f"/jobs/{slug}-{jid}"


def summary(job, skills):
    pd = posted_date(job)
    parts = [f"{job['title']} at {job['company']} in {job['city']}."]
    contract = (job.get("contract") or "").strip()
    if contract:
        parts.append(f"This is a {contract.lower()} AML and KYC opening"
                     f" posted on {pd.strftime('%d %B %Y')}.")
    else:
        parts.append(f"This AML and KYC opening was posted on"
                     f" {pd.strftime('%d %B %Y')}.")
    if skills:
        parts.append("The listing mentions " + ", ".join(skills) + ".")
    if (job.get("salary_text") or "").strip():
        parts.append(f"Listed pay: {job['salary_text'].strip()}.")
    parts.append("NaukriSala summarises this opening from the listing data. "
                 "Read the full description and apply on the employer site; "
                 "NaukriSala never collects applications.")
    return " ".join(parts)


def chrome_head(title, desc, canonical, jsonld_blocks):
    blocks = "\n".join(
        '<script type="application/ld+json">\n'
        + json.dumps(b, ensure_ascii=False, indent=1) + "\n</script>"
        for b in jsonld_blocks)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{SITE}/assets/brand/ns-logo-blue.png">
<meta property="og:site_name" content="NaukriSala">
<meta name="twitter:card" content="summary">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/styles.css?v=20261206a">
<link rel="icon" type="image/png" href="/assets/brand/ns-logo-blue.png">
{blocks}
<style>
.job-page{{max-width:860px;margin:0 auto;padding:48px 20px 64px}}
.job-page h1{{font-family:var(--font-d);font-size:clamp(30px,4.5vw,44px);line-height:1.12;color:var(--navy);margin:14px 0}}
.job-facts{{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0}}
.job-facts span{{background:rgba(50,82,164,.1);border:1px solid rgba(50,82,164,.3);border-radius:999px;padding:7px 14px;font-size:13.5px;font-weight:600}}
.job-skills li{{margin:4px 0}}
.job-cta{{display:inline-block;background:var(--brand-blue);color:#fff;font-weight:700;padding:13px 24px;border-radius:9px;text-decoration:none;margin:18px 0}}
.crumbs{{font-size:13.5px;color:var(--muted)}}
.city-jobs li{{margin:10px 0}}
.job-alerts-form{{max-width:560px;margin:28px auto;padding:24px;border:1px solid var(--line-soft);border-radius:14px;background:#fff;display:flex;flex-direction:column;gap:12px}}
.job-alerts-form label{{display:flex;flex-direction:column;gap:6px;font-weight:600;font-size:14px}}
.job-alerts-form input,.job-alerts-form select{{padding:11px 13px;border:1px solid var(--line);border-radius:8px;font:inherit}}
.job-alerts-consent{{display:block!important;font-weight:500!important;font-size:13.5px;line-height:1.5}}
.job-alerts-consent input{{margin-right:8px}}

</style>
</head>
<body>
<header class="nav" id="nav"><div class="wrap nav-inner">
<a class="brand" href="/"><img class="brand-mark-img" src="/assets/brand/ns-logo-blue.png" width="112" height="112" alt="NaukriSala logo"><span class="brand-word">naukrisala<span class="brand-dot">.</span></span></a>
<nav class="nav-links"><a href="/courses">Courses</a><a href="/how-it-works">How it works</a><a href="/fees">Fees</a><a href="/jobs">Jobs</a><a href="/ai-tools">AI Tools</a><a href="/faq">FAQ</a><a href="/blog">Blog</a></nav>
</div></header>
<main id="main">
"""


FOOTER = """
</main>
<footer class="footer"><div class="wrap">
<p>NaukriSala is a placement-first training academy. Applying always happens on the employer site.</p>
<p><a href="/course-aml-kyc">AML and KYC course</a> · <a href="/jobs">Jobs board</a> · <a href="/fees">Fees</a> · <a href="/contact">Contact</a></p>
</div></footer>
<script src="/job-alerts-config.js?v=20261216a"></script>
<script src="/job-alerts.js?v=20261216a"></script>
</body>
</html>
"""


def organization():
    return {"@context": "https://schema.org", "@type": "Organization",
            "name": "NaukriSala", "url": SITE + "/",
            "logo": SITE + "/assets/brand/ns-logo-blue.png"}


def breadcrumb(items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": name,
                 "item": SITE + path} for i, (name, path) in enumerate(items)]}


def job_page(job, skills, canonical_path):
    pd = posted_date(job)
    valid = pd + timedelta(days=VALID_DAYS)
    text = summary(job, skills)
    title = f"{job['title']} at {job['company']} in {job['city']} | NaukriSala Jobs"
    desc = text[:155].rsplit(" ", 1)[0] if len(text) > 155 else text
    apply_url = job.get("direct_url") or job["url"]
    ld = {
        "@context": "https://schema.org", "@type": "JobPosting",
        "title": job["title"], "description": text,
        "datePosted": pd.isoformat(), "validThrough": valid.isoformat(),
        "hiringOrganization": {"@type": "Organization", "name": job["company"]},
        "jobLocation": {"@type": "Place", "address": {
            "@type": "PostalAddress", "addressLocality": job["city"],
            "addressCountry": "IN"}},
        "identifier": {"@type": "PropertyValue", "name": "NaukriSala job id",
                       "value": str(job["id"])},
        "directApply": False,
        "url": SITE + canonical_path,
    }
    emp = EMPLOYMENT.get((job.get("contract") or "").strip())
    if emp:
        ld["employmentType"] = emp
    if skills:
        ld["skills"] = ", ".join(skills)
    facts = [job["company"], job["city"],
             (job.get("contract") or "").strip(),
             f"Posted {pd.strftime('%d %b %Y')}",
             f"Listing valid through {valid.strftime('%d %b %Y')}"]
    if (job.get("salary_text") or "").strip():
        facts.append(job["salary_text"].strip())
    skills_html = ""
    if skills:
        skills_html = ("<h2>Skills mentioned in the listing</h2><ul class=\"job-skills\">"
                       + "".join(f"<li>{esc(s)}</li>" for s in skills) + "</ul>")
    body = f"""
<article class="job-page">
<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> › <a href="/jobs">Jobs</a> › <a href="/jobs/aml-kyc/{slugify(job['city'])}">AML and KYC jobs in {esc(job['city'])}</a></nav>
<h1>{esc(job['title'])}</h1>
<div class="job-facts">{''.join(f'<span>{esc(f)}</span>' for f in facts if f)}</div>
<p>{esc(text)}</p>
{skills_html}
<p><a class="job-cta" href="/apply?job={quote(str(job['id']), safe='')}" rel="nofollow">Apply</a></p>
<p>Apply opens our free resume tool with this job loaded. Prefer to skip it? <a href="{esc(apply_url)}" target="_blank" rel="noopener nofollow">Go straight to the employer site</a>.</p>
<div data-job-alerts data-track="aml-kyc"></div>
<p>Preparing for roles like this? See the <a href="/course-aml-kyc">AML and KYC course in India</a> or browse more openings on the <a href="/jobs">jobs board</a>.</p>
</article>
"""
    crumbs = breadcrumb([("Home", "/"), ("Jobs", "/jobs"),
                         (f"AML and KYC jobs in {job['city']}",
                          f"/jobs/aml-kyc/{slugify(job['city'])}"),
                         (job["title"], canonical_path)])
    return chrome_head(title, desc, SITE + canonical_path, [ld, crumbs, organization()]) + body + FOOTER


def city_page(city, live_jobs, eligible_paths):
    slug = slugify(city)
    canonical_path = f"/jobs/aml-kyc/{slug}"
    title = f"AML and KYC Jobs in {city} | NaukriSala Jobs"
    desc = (f"{len(live_jobs)} live AML and KYC openings in {city} on the "
            f"NaukriSala jobs board, newest first. Apply on the employer site.")
    items = []
    for job in live_jobs:
        pd = posted_date(job)
        date_txt = pd.strftime("%d %b %Y") if pd else ""
        if job["id"] in eligible_paths:
            link = f'<a href="{eligible_paths[job["id"]]}">{esc(job["title"])}</a>'
        else:
            link = (f'<a href="{esc(job.get("direct_url") or job["url"])}" '
                    f'target="_blank" rel="noopener nofollow">{esc(job["title"])}</a>')
        items.append(f"<li>{link} at {esc(job.get('company') or 'company not listed')}"
                     f"{' · ' + date_txt if date_txt else ''}</li>")
    body = f"""
<article class="job-page">
<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> › <a href="/jobs">Jobs</a> › AML and KYC jobs in {esc(city)}</nav>
<h1>AML and KYC jobs in {esc(city)}</h1>
<p>{len(live_jobs)} live AML and KYC openings in {esc(city)} are listed on the NaukriSala jobs board, newest first. {len(eligible_paths)} of them have a detailed page here; the rest link straight to the employer listing. Applying always happens on the employer site.</p>
<ul class="city-jobs">{''.join(items)}</ul>
<div data-job-alerts data-track="aml-kyc"></div>
<p>Training for these roles: the <a href="/course-aml-kyc">AML and KYC course in India</a> runs 45 days online, with the remaining fee only after placement. Browse every opening on the <a href="/jobs">jobs board</a>.</p>
</article>
"""
    crumbs = breadcrumb([("Home", "/"), ("Jobs", "/jobs"),
                         (f"AML and KYC jobs in {city}", canonical_path)])
    return chrome_head(title, desc, SITE + canonical_path, [crumbs, organization()]) + body + FOOTER


def write_if_changed(path, content):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    if os.path.exists(full) and open(full, encoding="utf-8").read() == content:
        return False
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return True


def static_first_page(all_jobs, eligible_paths):
    cards = []
    for job in all_jobs[:50]:
        pd = posted_date(job)
        detail = ""
        if job["id"] in eligible_paths:
            detail = (f'<a class="job-tailor" href="{eligible_paths[job["id"]][1:]}">'
                      f"View job details</a>")
        cards.append(f"""<article class="job-card">
<span class="job-tag">{esc(job.get('course_label') or '')}</span>
<h3>{esc(job.get('title') or '')}</h3>
<p class="job-co">{esc(' · '.join(x for x in [(job.get('company') or '').strip(), job.get('location') or ''] if x))}</p>
{detail}
<div class="job-foot"><span class="job-date">{pd.strftime('%d %b %Y') if pd else ''}{' · ' + esc(job['contract']) if job.get('contract') else ''}</span>
<a class="job-apply" href="apply?job={quote(str(job['id']), safe='')}" rel="nofollow">Apply →</a></div>
</article>""")
    return ("<!-- NS-STATIC-FIRST-PAGE-START -->\n" + "\n".join(cards)
            + "\n<!-- NS-STATIC-FIRST-PAGE-END -->")


def main():
    today = date.today()
    data = json.load(open(os.path.join(ROOT, "jobs.json"), encoding="utf-8"))
    all_jobs = data["jobs"]
    aml = [j for j in all_jobs if j.get("course") == "aml-kyc"]

    manifest_path = os.path.join(ROOT, "jobs", "manifest.json")
    previous = {}
    if os.path.exists(manifest_path):
        previous = {e["url"]: e for e in
                    json.load(open(manifest_path, encoding="utf-8"))["pages"]}

    eligible, skipped = [], []
    for job in aml:
        reason = eligibility(job, today)
        if reason:
            skipped.append({"id": job["id"], "title": job.get("title"),
                            "reason": reason})
        else:
            eligible.append(job)

    pages, eligible_paths = [], {}
    written = 0
    for job in eligible:
        path, canonical = page_path(job)
        eligible_paths[job["id"]] = canonical
        content = job_page(job, extract_skills(job), canonical)
        written += write_if_changed(path, content)
        pd = posted_date(job)
        pages.append({"url": canonical, "file": path, "type": "job",
                      "job_id": job["id"], "city": job["city"],
                      "datePosted": pd.isoformat(),
                      "validThrough": (pd + timedelta(days=VALID_DAYS)).isoformat(),
                      "lastmod": pd.isoformat()})

    # City pages: threshold on live AML jobs, list all of them.
    by_city = defaultdict(list)
    for job in aml:
        if (job.get("city") or "").strip():
            by_city[job["city"].strip()].append(job)
    city_count = 0
    for city, jobs in sorted(by_city.items()):
        if len(jobs) < CITY_MIN_LIVE:
            continue
        jobs_sorted = sorted(jobs, key=lambda j: j.get("posted_at") or "",
                             reverse=True)
        city_eligible = {j["id"]: eligible_paths[j["id"]]
                         for j in jobs if j["id"] in eligible_paths}
        path = f"jobs/aml-kyc/{slugify(city)}.html"
        written += write_if_changed(
            path, city_page(city, jobs_sorted, city_eligible))
        lastmod = max((j.get("posted_at") or "")[:10] for j in jobs)
        pages.append({"url": f"/jobs/aml-kyc/{slugify(city)}", "file": path,
                      "type": "city", "city": city, "live_jobs": len(jobs),
                      "detailed_pages": len(city_eligible),
                      "lastmod": lastmod})
        city_count += 1

    # Stale generated pages become expired-job stubs (noindex, canonical
    # to /jobs) instead of 404s; see tools/seo_hygiene.py. Record removed
    # URLs so stubs can be pruned after 90 days.
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import seo_hygiene
    current_urls = {p["url"] for p in pages}
    removed = []
    for url, entry in previous.items():
        if url not in current_urls:
            removed.append({"url": url, "file": entry.get("file"),
                            "removed_on": today.isoformat()})
            full = os.path.join(ROOT, entry.get("file") or "")
            if entry.get("file"):
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as fh:
                    fh.write(seo_hygiene.expired_stub_html(url))
    removed_path = os.path.join(ROOT, "jobs", "removed-urls.json")
    old_removed = []
    if os.path.exists(removed_path):
        old_removed = json.load(open(removed_path, encoding="utf-8"))["removed"]
    seen = {r["url"] for r in old_removed}
    old_removed += [r for r in removed if r["url"] not in seen
                    and r["url"] not in current_urls]
    old_removed = [r for r in old_removed if r["url"] not in current_urls]

    write_if_changed("jobs/manifest.json", json.dumps(
        {"generated_from": "jobs.json", "fetched_at": data.get("fetched_at"),
         "pages": sorted(pages, key=lambda p: p["url"])},
        ensure_ascii=False, indent=1) + "\n")
    write_if_changed("jobs/removed-urls.json", json.dumps(
        {"removed": old_removed}, ensure_ascii=False, indent=1) + "\n")
    write_if_changed("jobs/skip-log.json", json.dumps(
        {"aml_total": len(aml), "eligible": len(eligible),
         "skipped": skipped}, ensure_ascii=False, indent=1) + "\n")

    # Static first page inside jobs.html (JS replaces it on load).
    board_path = os.path.join(ROOT, "jobs.html")
    board = open(board_path, encoding="utf-8").read()
    block = static_first_page(all_jobs, eligible_paths)
    if "NS-STATIC-FIRST-PAGE-START" in board:
        board = re.sub(r"<!-- NS-STATIC-FIRST-PAGE-START -->.*?"
                       r"<!-- NS-STATIC-FIRST-PAGE-END -->", block, board,
                       flags=re.S)
    else:
        board = board.replace(
            '<div class="job-grid" id="grid"><p class="loading">Loading jobs…</p></div>',
            f'<div class="job-grid" id="grid">{block}</div>')
    with open(board_path, "w", encoding="utf-8") as fh:
        fh.write(board)

    reasons = Counter(s["reason"] for s in skipped)
    print(f"AML total {len(aml)} eligible {len(eligible)} "
          f"city pages {city_count} files written {written} "
          f"removed {len(removed)}")
    print("skip reasons:", dict(reasons))
    return 0


if __name__ == "__main__":
    sys.exit(main())
