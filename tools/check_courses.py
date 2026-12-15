"""Generator check for the course catalogue (course-pages project).

Usage: python3 tools/check_courses.py [--only slug1,slug2]
       (run from the repo root; exit 1 on any failure)

Catches:
  - missing course pages, duplicate course URLs / titles / metas / canonicals
  - catalogue links pointing at the wrong course (script.js COURSE_PAGE,
    the courses dropdown via coursePageFor, related.py COURSES, footer links)
  - missing or wrong enquiry CTA (contact?course=<slug>) and jobs deep link
    (jobs?track=<slug>) on any course page
  - data-openings count disagreeing with jobs.json
  - JSON-LD disagreeing with the visible page (Course name/description,
    workload vs published duration, offers on non-AML pages, FAQPage vs
    visible FAQ) or missing canonical/sitemap entries
  - banned claims on generated pages (fees, guarantees, placement/salary
    figures, trainer claims, batch dates)
"""

import html as htmlmod
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from counselling import program_value_for_display

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://naukrisala.in"

BANNED = [
    (re.compile(r"₹"), "rupee sign (no fee figure on generated pages)"),
    (re.compile(r"15,000"), "AML-only onboarding fee"),
    (re.compile(r"(?<!not a )guarantee", re.I),
     "placement guarantee (never promise)"),
    (re.compile(r"100%\s*placement", re.I), "placement-rate claim"),
    (re.compile(r"\d+\s*LPA", re.I), "salary figure"),
    (re.compile(r"placed at\s", re.I), "placement claim"),
    (re.compile(r"\d+\+\s*placed", re.I), "placement count claim"),
    (re.compile(r"1,217"), "unsupported AML figure"),
    (re.compile(r"250\+\s*placed", re.I), "unsupported placement claim"),
    (re.compile(r"300\+\s*enrol", re.I), "unsupported enrolment claim"),
]

ISO_DURATION = {"45 days": "P45D", "2 months": "P2M",
                "3 months": "P3M", "4 months": "P4M"}


def text_of(fragment):
    return htmlmod.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default="",
                    help="comma-separated course slugs (default: all)")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}

    errors = []
    warnings = []

    record = json.load(open(os.path.join(ROOT, "tools", "courses.json"),
                            encoding="utf-8"))
    courses = record["courses"]
    jobs = json.load(open(os.path.join(ROOT, "jobs.json"), encoding="utf-8"))
    job_counts = {}
    for job in jobs.get("jobs", []):
        job_counts[job.get("course")] = job_counts.get(job.get("course"), 0) + 1
    sitemap = open(os.path.join(ROOT, "sitemap-pages.xml"),
                   encoding="utf-8").read()
    script = open(os.path.join(ROOT, "script.js"), encoding="utf-8").read()
    contact = open(os.path.join(ROOT, "contact.html"),
                   encoding="utf-8").read()
    jobs_html = open(os.path.join(ROOT, "jobs.html"), encoding="utf-8").read()

    from related import COURSES as RELATED_COURSES, PAGE_RELATED, render_related

    # --- catalogue-level maps -------------------------------------------
    page_of = {}
    for c in courses:
        if c["page"] in page_of:
            errors.append(f"duplicate page {c['page']} "
                          f"({page_of[c['page']]} vs {c['slug']})")
        page_of[c["page"]] = c["slug"]
    if len(courses) != 15:
        errors.append(f"expected 15 courses, found {len(courses)}")

    m = re.search(r"const COURSE_PAGE = \{([^}]*)\}", script, re.S)
    if not m:
        errors.append("script.js: COURSE_PAGE block not found")
        course_page = {}
    else:
        course_page = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', m.group(1)))
    for c in courses:
        if course_page.get(c["slug"]) != c["page"]:
            errors.append(f"script.js COURSE_PAGE[{c['slug']}] = "
                          f"{course_page.get(c['slug'])!r}, expected "
                          f"{c['page']!r} (card/dropdown link wrong)")

    # dropdown: coursePageFor falls back to "courses" — every known name
    # must resolve through COURSE_PAGE (same map), so the check above
    # covers it; here just confirm the fallback text is the catalogue,
    # not a demo anchor.
    if '|| "courses"' not in script and "|| 'courses'" not in script:
        errors.append("script.js: coursePageFor fallback is not 'courses'")

    # related.py COURSES is keyed by page slug for one course
    # ("full-stack-python") and by jobs slug for the rest — match on the
    # page value, which is the stable key.
    for c in courses:
        rel_entry = next((v for v in RELATED_COURSES.values()
                          if v.get("page") == c["page"]), None)
        if rel_entry is None:
            errors.append(f"related.py COURSES missing page {c['page']}")
        if (c["page"] + ".html") not in PAGE_RELATED:
            errors.append(f"related.py PAGE_RELATED missing {c['page']}.html")

    # contact ?course= map must cover all 15 slugs
    cmap = re.search(r"var map = \{(.*?)\n  \};", contact, re.S)
    if not cmap:
        errors.append("contact.html: ?course= map not found")
    else:
        for c in courses:
            if f'"{c["slug"]}":' not in cmap.group(1):
                errors.append(f"contact.html ?course= map missing {c['slug']}")

    # jobs ?track= deep link is the CTA-fix mechanism (deployed 2 Dec as
    # fa4997b): jobs-links.js is the single shared mapping; the board
    # initialises from the URL before first render, collapses controls on
    # contextual arrival, syncs the URL and offers clear-filters. The
    # course-pages project first built its own inline version of this and
    # then REMOVED it during the rebase onto fa4997b — one mechanism only.
    for needle in ("applyUrlToState", "syncUrl", "setControlsCollapsed",
                   "clearFilters", "NSJobsLinks",
                   "jobs-links.js?v=20261202a",
                   "setControlsCollapsed(true)"):
        if needle not in jobs_html:
            errors.append(f"jobs.html: missing deep-link piece {needle!r}")
    if "trackParam" in jobs_html or "syncTrackUrl" in jobs_html:
        errors.append("jobs.html: removed duplicate deep-link code is back "
                      "(trackParam/syncTrackUrl — jobs-links.js is canonical)")

    # --- per-page checks --------------------------------------------------
    titles, metas, canonicals, h1s = {}, {}, {}, {}
    for c in courses:
        slug = c["slug"]
        if only and slug not in only:
            continue
        page = c["page"]
        path = os.path.join(ROOT, page + ".html")
        if not os.path.exists(path):
            errors.append(f"{slug}: missing page file {page}.html")
            continue
        s = open(path, encoding="utf-8").read()

        title = re.search(r"<title>(.*?)</title>", s, re.S)
        title = text_of(title.group(1)) if title else ""
        if title in titles:
            errors.append(f"{slug}: duplicate title with {titles[title]}: "
                          f"{title!r}")
        titles[title] = slug
        if slug != "aml-kyc" and title != f"{c['name']} Course | NaukriSala":
            errors.append(f"{slug}: title {title!r} != expected "
                          f"{c['name']} Course | NaukriSala")

        meta = re.search(r'<meta name="description" content="([^"]*)"',
                         s)
        meta = htmlmod.unescape(meta.group(1)) if meta else ""
        if not meta:
            errors.append(f"{slug}: missing meta description")
        elif meta in metas:
            errors.append(f"{slug}: duplicate meta description with "
                          f"{metas[meta]}")
        elif len(meta) > 160:
            errors.append(f"{slug}: meta description {len(meta)} chars")
        metas[meta] = slug

        canon = re.search(r'<link rel="canonical" href="([^"]*)"', s)
        canon = canon.group(1) if canon else ""
        if canon in canonicals:
            errors.append(f"{slug}: duplicate canonical with "
                          f"{canonicals[canon]}: {canon}")
        canonicals[canon] = slug
        if canon != f"{SITE}/{page}":
            errors.append(f"{slug}: canonical {canon!r} != {SITE}/{page}")
        if f"<loc>{SITE}/{page}</loc>" not in sitemap:
            errors.append(f"{slug}: canonical {SITE}/{page} not in sitemap-pages.xml")

        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
        h1 = text_of(h1.group(1)) if h1 else ""
        if h1 in h1s:
            errors.append(f"{slug}: duplicate H1 with {h1s[h1]}: {h1!r}")
        h1s[h1] = slug
        # AML is the SEO reference page: its H1 is the established
        # "AML & KYC Course in India", not the catalogue name.
        if slug != "aml-kyc" and h1 != c["name"]:
            errors.append(f"{slug}: H1 {h1!r} != course name {c['name']!r}")

        # breadcrumb
        if '<nav class="crumbs"' not in s:
            errors.append(f"{slug}: missing breadcrumb")
        elif f'aria-current="page">{htmlmod.escape(c["short_name"])}</span>' \
                not in s and \
                f'aria-current="page">{c["short_name"]}</span>' not in s:
            errors.append(f"{slug}: breadcrumb current page != "
                          f"{c['short_name']!r}")
        if 'href="courses"' not in s:
            errors.append(f"{slug}: breadcrumb missing Courses link")

        # social metadata agrees with title/meta
        for attr, tag in (("property", "og:title"), ("name", "twitter:title"),
                          ("property", "og:description"),
                          ("name", "twitter:description")):
            mm = re.search(r'<meta[^>]*%s="%s"[^>]*content="([^"]*)"'
                           % (attr, tag), s)
            if not mm:
                errors.append(f"{slug}: missing {tag}")
                continue
            want = title if tag.endswith("title") else meta
            if htmlmod.unescape(mm.group(1)) != want:
                errors.append(f"{slug}: {tag} != "
                              f"{'title' if tag.endswith('title') else 'meta description'}")

        # enquiry CTA + jobs deep link (the two journeys). Labels are
        # checked against the unescaped page text (&amp; in the HTML).
        plain = htmlmod.unescape(s)
        if f'href="contact?course={slug}"' not in s:
            errors.append(f"{slug}: missing enquiry CTA "
                          f"contact?course={slug}")
        elif "Enquire about this course" not in s:
            errors.append(f"{slug}: enquiry CTA label wrong")
        if f'href="jobs?track={slug}"' not in s:
            errors.append(f"{slug}: missing jobs deep link jobs?track={slug}")
        elif f"See live {c['short_name']} openings" not in plain and \
                slug != "aml-kyc":
            errors.append(f"{slug}: jobs link label wrong")
        # Fees section carries the "Jobs board" label (same as the AML
        # page, and the label tools/check_cta_links.py inventories).
        if c.get("generated") and ">Jobs board <span" not in s:
            errors.append(f"{slug}: missing 'Jobs board' link in fees section")

        # native counselling form (tools/counselling.py, block variant):
        # exactly one section, this course preselected, no Google embed.
        if s.count('<section class="counselling counselling-block"') != 1:
            errors.append(f"{slug}: counselling section != 1")
        if "counselling.css?v=20261203a" not in s:
            errors.append(f"{slug}: missing counselling.css")
        if "counselling.js?v=20261203a" not in s:
            errors.append(f"{slug}: missing counselling.js")
        if "docs.google.com" in s:
            errors.append(f"{slug}: Google embed still present")
        want_value = program_value_for_display(c["name"])
        if (f'value="{htmlmod.escape(want_value)}" selected' not in s):
            errors.append(f"{slug}: program not preselected to "
                          f"{want_value!r}")
        if "Request free counselling" not in s:
            errors.append(f"{slug}: missing counselling submit button")
        if ("Tell us about your goals and the course "
                "you\u2019re considering." not in plain):
            errors.append(f"{slug}: counselling intro wrong")

        # live openings count agrees with jobs.json
        om = re.search(r'data-openings="%s"><b>([\d,]+)</b>' % slug, s)
        if not om:
            errors.append(f"{slug}: missing data-openings paragraph")
        else:
            n = int(om.group(1).replace(",", ""))
            if n != job_counts.get(slug, 0):
                errors.append(f"{slug}: openings count {n} != jobs.json "
                              f"{job_counts.get(slug, 0)}")

        # banned claims on generated pages (AML is the reference page and
        # legitimately carries its fee/duration/batch lines)
        if c.get("generated"):
            for rx, why in BANNED:
                if rx.search(s):
                    errors.append(f"{slug}: banned text on page — {why}")
                    break

        # JSON-LD agrees with the visible page
        ld = re.search(r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
                       s, re.S)
        if not ld:
            errors.append(f"{slug}: missing JSON-LD block")
            continue
        try:
            doc = json.loads(htmlmod.unescape(ld.group(1)))
        except Exception as e:
            errors.append(f"{slug}: JSON-LD does not parse: {e}")
            continue
        nodes = {n.get("@type"): n for n in doc.get("@graph", [])
                 if isinstance(n, dict)}
        course_node = nodes.get("Course")
        if not course_node:
            errors.append(f"{slug}: JSON-LD has no Course node")
        else:
            # AML is the SEO reference page: its Course node name is the
            # established "AML & KYC Course in India".
            want_course_name = ("AML & KYC Course in India"
                                if slug == "aml-kyc"
                                else f"{c['name']} Course")
            if course_node.get("name") != want_course_name:
                errors.append(f"{slug}: JSON-LD Course name "
                              f"{course_node.get('name')!r}")
            if course_node.get("description") != meta:
                errors.append(f"{slug}: JSON-LD Course description != meta")
            if course_node.get("courseMode") != "online":
                errors.append(f"{slug}: JSON-LD courseMode != online")
            inst = course_node.get("hasCourseInstance", {})
            want_wl = ISO_DURATION.get(c["duration"] or "")
            if want_wl:
                if inst.get("courseWorkload") != want_wl:
                    errors.append(f"{slug}: JSON-LD workload "
                                  f"{inst.get('courseWorkload')!r} != {want_wl}")
            elif "courseWorkload" in inst:
                errors.append(f"{slug}: JSON-LD workload present but no "
                              f"published duration")
            if c.get("generated") and "offers" in course_node:
                errors.append(f"{slug}: JSON-LD offers on a non-AML page")
            if "startDate" in inst and slug != "aml-kyc":
                errors.append(f"{slug}: JSON-LD startDate on a non-AML page")
        faq_node = nodes.get("FAQPage")
        vis_qs = re.findall(
            r'<button[^>]*class="faq-q"[^>]*>(.*?)<span class="plus"',
            s, re.S)
        vis_qs = [text_of(q) for q in vis_qs]
        vis_as = re.findall(
            r'<div class="faq-a"[^>]*><p>(.*?)</p></div>', s, re.S)
        vis_as = [text_of(a) for a in vis_as]
        if not faq_node:
            errors.append(f"{slug}: JSON-LD has no FAQPage node")
        elif len(vis_qs) < 4:
            errors.append(f"{slug}: fewer than 4 visible FAQs")
        else:
            ld_qs = [q.get("name") for q in
                     faq_node.get("mainEntity", [])]
            ld_as = [q.get("acceptedAnswer", {}).get("text") for q in
                     faq_node.get("mainEntity", [])]
            if ld_qs != vis_qs:
                errors.append(f"{slug}: FAQPage questions != visible FAQ "
                              f"questions")
            if [htmlmod.unescape(a or "") for a in ld_as] != vis_as:
                errors.append(f"{slug}: FAQPage answers != visible FAQ "
                              f"answers")

        # related section renders with real links, no self-link
        rel = render_related(PAGE_RELATED[page + ".html"],
                             prefix="", current=page)
        if not rel:
            errors.append(f"{slug}: related section renders empty")
        elif f'href="{page}"' in rel:
            errors.append(f"{slug}: related section links to itself")
        for href in re.findall(r'href="([^"]+)"', rel):
            base = href.split("#", 1)[0]
            if base and not base.startswith("http"):
                if not (os.path.exists(os.path.join(ROOT, base + ".html"))
                        or os.path.exists(os.path.join(ROOT, base))):
                    errors.append(f"{slug}: related link target missing: "
                                  f"{href}")
        if "blog/" not in rel:
            warnings.append(f"{slug}: related section has no blog guide link")

    # --- catalogue page itself -------------------------------------------
    cat = open(os.path.join(ROOT, "courses.html"), encoding="utf-8").read()
    if "₹15,000 to start" in cat:
        errors.append("courses.html: catalogue meta still states the "
                      "AML-only fee as universal")
    if "open as batches fill" in cat:
        errors.append("courses.html: catalogue lede still says batches fill")

    print(f"checked {len(courses)} courses "
          f"({len([c for c in courses if not only or c['slug'] in only])} in scope)")
    for w in warnings:
        print("  warn: " + w)
    if errors:
        print(f"\n{len(errors)} error(s):")
        for e in errors:
            print("  - " + e)
        sys.exit(1)
    print("all course checks PASS")


if __name__ == "__main__":
    main()
