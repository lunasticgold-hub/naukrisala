#!/usr/bin/env python3
"""Inject JSON-LD structured data into every NaukriSala page.

What it adds (all values taken from each page's own title, meta description
and canonical — nothing invented):
- Organization + WebSite on every page (no sameAs: no verified social
  handles exist; no address/phone: none verified — the demo form's WhatsApp
  number is a placeholder and must never be published as contact info).
- WebPage on main pages, Article on blog posts (author is the Person
  Abhigyan Rai, linked to the author page by @id; datePublished and
  dateModified are read back from the page's own visible byline <time>
  elements, so schema and page cannot disagree — a year-only post has
  no <time> and gets no exact date in schema). ProfilePage + Person on
  authors/abhigyan-rai.html (Person from tools/authors.json, no image:
  no approved photograph exists).
- Course pages (course-*.html) are SKIPPED: their JSON-LD (Course +
  FAQPage) is owned by tools/generate_courses.py, which writes the full
  @graph. This tool must not overwrite it — a full run on 2026-12-02
  clobbered the 15 course pages' Course/FAQPage nodes and failed
  tools/check_courses.py. (The Course/BreadcrumbList/FAQPage builders
  below are dead code for course pages now; they are kept only so the
  --only= blog path and the faq.html FAQPage still work.)
  FAQPage on faq.html (all 15 Q&As parsed from the page — never
  hand-typed).

Idempotent: the block lives between NS-JSONLD-START/END markers and is
replaced on re-run. On domain day, re-run with the new base:
    python3 jsonld_gen.py https://naukrisala.in
which rewrites canonical-derived URLs (canonical tags themselves are flipped
separately — see the domain-day checklist).

Usage: python3 jsonld_gen.py [BASE]   (run from the repo root)
"""
import html as htmlmod
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ONLY = set()
for _a in sys.argv[1:]:
    if _a.startswith("--only="):
        ONLY = {s.strip() for s in _a[len("--only="):].split(",") if s.strip()}
BASE = next((a.rstrip("/") for a in sys.argv[1:]
             if not a.startswith("--only=")),
            "https://naukrisala.in")
# --only=slug1,slug2 restricts injection to those blog twins (batch mode).
# Without it, every page is (re)injected — idempotent, but wider than a
# batch deploy needs.

ORG_DESC = ("NaukriSala is a placement-first training academy, 100% online.")
# NOTE: no fee figure here. The ₹15,000 onboarding is confirmed for AML & KYC
# only; the org description is injected on every page, so stating a fee here
# would assert it site-wide. Per-programme fees live on the programme pages.
LOGO = BASE + "/assets/brand/ns-logo-blue.png"

# Canonical author record (tools/authors.json). The Person node below is
# built from it; the file must exist — a missing author record is a loud
# failure, not a silent fallback to the Organisation.
with open(os.path.join(ROOT, "tools", "authors.json"),
          encoding="utf-8") as _f:
    _AUTHORS = {a["id"]: a for a in json.load(_f)["authors"]}
_AUTHOR = _AUTHORS["abhigyan-rai"]
AUTHOR_PAGE_ID = "https://naukrisala.in/authors/abhigyan-rai#person"

# Visible-byline dates: the byline renders from posts.js, so reading the
# <time> elements back keeps schema and page in agreement by construction.
BYLINE_PUB_RE = re.compile(
    r'<time class="byline-published" datetime="([^"]+)">')
BYLINE_UPD_RE = re.compile(
    r'<time class="byline-updated" datetime="([^"]+)">')


def person_node():
    """The author as a schema.org Person. No image: no approved
    photograph exists, and a fake portrait is never generated."""
    return {"@type": "Person", "@id": AUTHOR_PAGE_ID,
            "name": _AUTHOR["name"],
            "url": BASE + "/authors/abhigyan-rai",
            "sameAs": _AUTHOR["sameAs"],
            "jobTitle": "Founder",
            "worksFor": {"@id": BASE + "/#organization"},
            "description": _AUTHOR["fullBio"]}

START = "<!-- NS-JSONLD-START -->"
END = "<!-- NS-JSONLD-END -->"

TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
DESC_RE = re.compile(r'<meta name="description" content="(.*?)">', re.S)
CANON_RE = re.compile(r'<link rel="canonical" href="(.*?)">', re.S)
OG_IMAGE_RE = re.compile(r'<meta property="og:image" content="([^"]+)">', re.S)
CRUMBS_RE = re.compile(r'<nav class="crumbs"[^>]*>(.*?)</nav>', re.S)
CRUMB_LINK_RE = re.compile(r'<a href="([^"]+)">([^<]+)</a>')
CRUMB_CUR_RE = re.compile(r'<span aria-current="page">([^<]+)</span>')


def _breadcrumb_list(canonical, html):
    """BreadcrumbList from the page's own breadcrumb nav. None when the
    page has no crumbs nav or fewer than 2 items — never invented."""
    m = CRUMBS_RE.search(html or "")
    if not m:
        return None
    inner = m.group(1)
    items = []
    for href, text in CRUMB_LINK_RE.findall(inner):
        if href.startswith("../"):
            url = BASE + "/" + href[3:]
        elif href.startswith("./"):
            url = BASE + "/" + href[2:]
        elif href.startswith("http"):
            url = href
        else:
            url = BASE + "/" + href.lstrip("/")
        items.append({"@type": "ListItem", "position": len(items) + 1,
                      "name": htmlmod.unescape(text.strip()), "item": url})
    cur = CRUMB_CUR_RE.search(inner)
    if cur:
        items.append({"@type": "ListItem", "position": len(items) + 1,
                      "name": htmlmod.unescape(cur.group(1).strip()),
                      "item": canonical})
    if len(items) < 2:
        return None
    return {"@type": "BreadcrumbList", "@id": canonical + "#breadcrumb",
            "itemListElement": items}


def page_url(rel):
    if rel == "index.html":
        return BASE + "/"
    if rel.endswith(".html"):
        rel = rel[:-5]
    return BASE + "/" + rel


COURSE_PAGES = {"course-aml-kyc.html", "course-servicenow.html",
                "course-data-science-ai.html", "course-stom.html",
                "course-full-stack-python.html"}

DUR_RE = re.compile(r"(\d+)\s*(day|days|month|months)")
FAQ_RE = re.compile(
    r'<div class="faq-item">\s*<button[^>]*>(.*?)<span class="plus">.*?</span>'
    r'</button>\s*<div class="faq-a">(.*?)</div>\s*</div>', re.S)
# Course-page accordion: same .faq-item structure, but the button carries
# aria-controls and the answer div carries an id (ID-linked panels), so
# the faq.html pattern above does not match it.
COURSE_FAQ_RE = re.compile(
    r'<div class="faq-item">\s*<button[^>]*aria-controls="[^"]*"[^>]*>'
    r'(.*?)<span class="plus">.*?</span></button>\s*'
    r'<div class="faq-a"[^>]*>(.*?)</div>\s*</div>', re.S)
TOPBAR_RE = re.compile(r'<div class="topbar">(.*?)</div>', re.S)
BATCH_RE = re.compile(
    r"(.+?)\s+Batch\s+\d+\s+begins\s+(\d{1,2})\s+"
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})", re.I)
_MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
           "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}


def _batch_start_date(html, course_name):
    """ISO start date from the page's topbar batch line, e.g.
    "AML & KYC Batch 9 begins 14 Jan 2027" -> "2027-01-14". Returns None
    unless the batch label names this same course: the topbar is
    site-wide (every course page shows the AML & KYC banner), so an
    unmatched label must never stamp another track with this date."""
    m = TOPBAR_RE.search(html or "")
    if not m:
        return None
    text = _text(m.group(1))
    b = BATCH_RE.search(text)
    if not b:
        return None
    label = htmlmod.unescape(b.group(1)).strip()
    if label not in (course_name or ""):
        return None
    month = _MONTHS[b.group(3).title()]
    return f"{int(b.group(4)):04d}-{month:02d}-{int(b.group(2)):02d}"


def _text(s):
    return htmlmod.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def _iso_duration(text):
    m = DUR_RE.search(text or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return f"P{n}D" if unit.startswith("day") else f"P{n}M"


def build_course(rel, canonical, desc, html):
    """Course node from the page's own H1, meta line and fees line."""
    # Strip any previous JSON-LD block first: its own Offer text contains
    # "₹15,000 to start", so without this a stale Offer re-creates itself
    # on every re-run even after the visible fee line is removed.
    html = re.sub(re.escape(START) + r".*?" + re.escape(END), "", html,
                  flags=re.S)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    if not h1:
        return None
    meta = re.search(r'<p class="course-hero-meta">(.*?)</p>', html, re.S)
    course = {"@type": "Course", "@id": canonical + "#course",
              "name": _text(h1.group(1)), "description": desc,
              "provider": {"@id": BASE + "/#organization"},
              "courseMode": "online"}
    dur = _iso_duration(meta.group(1) if meta else "")
    if dur:
        instance = {"@type": "CourseInstance",
                    "courseMode": "online",
                    "courseWorkload": dur}
        start = _batch_start_date(html, _text(h1.group(1)))
        if start:
            instance["startDate"] = start
        course["hasCourseInstance"] = instance
    if "₹15,000 to start" in html:
        course["offers"] = {
            "@type": "Offer", "price": "15000", "priceCurrency": "INR",
            "description": ("₹15,000 to start. The rest is paid only after "
                            "you're placed, in installments from your salary.")}
    return course


def build_faq(canonical, html):
    """FAQPage node from the page's own Q&A items — the faq.html
    accordion (FAQ_RE) or a course-page accordion (COURSE_FAQ_RE).
    Questions/answers are parsed from the visible markup, never
    hand-typed, so schema and page cannot drift apart."""
    items = []
    seen = set()
    for pattern in (FAQ_RE, COURSE_FAQ_RE):
        for q, a in pattern.findall(html):
            q, a = _text(q), _text(a)
            if q and a and q not in seen:
                seen.add(q)
                items.append({"@type": "Question", "name": q,
                              "acceptedAnswer": {"@type": "Answer",
                                                 "text": a}})
    if not items:
        return None
    return {"@type": "FAQPage", "@id": canonical + "#faq",
            "mainEntity": items}


def build_article_faq(canonical, html):
    """FAQPage node for a blog article, parsed from the article's own
    visible FAQ section: an <h2>Frequently asked questions</h2> followed
    by <h3>Question</h3><p>Answer</p> pairs (the 16 AML/KYC cluster
    articles carry these in their posts.js bodies). Schema and page
    cannot drift apart: the questions/answers are the visible text.
    Returns None when the article has no FAQ section — most articles
    have none, and no FAQPage is invented for them."""
    if not html:
        return None
    m = re.search(r'<h2[^>]*>Frequently asked questions</h2>', html)
    if not m:
        return None
    section = html[m.end():]
    nxt = re.search(r'<h2[^>]*>', section)
    if nxt:
        section = section[:nxt.start()]
    items = []
    seen = set()
    for q, a in re.findall(r'<h3[^>]*>(.*?)</h3>\s*<p>(.*?)</p>',
                           section, re.S):
        q, a = _text(q), _text(a)
        if q and a and q not in seen:
            seen.add(q)
            items.append({"@type": "Question", "name": q,
                          "acceptedAnswer": {"@type": "Answer",
                                             "text": a}})
    if not items:
        return None
    return {"@type": "FAQPage", "@id": canonical + "#faq",
            "mainEntity": items}


def build_graph(rel, title, desc, canonical, html=""):
    headline = re.sub(r"\s*\|\s*NaukriSala\s*$", "", title).strip() or title
    org = {"@type": "Organization", "@id": BASE + "/#organization",
           "name": "NaukriSala", "url": BASE + "/", "description": ORG_DESC,
           "logo": LOGO}
    site = {"@type": "WebSite", "@id": BASE + "/#website",
            "url": BASE + "/", "name": "NaukriSala",
            "publisher": {"@id": BASE + "/#organization"}}
    if rel.startswith("blog/"):
        page = {"@type": "Article", "headline": headline, "description": desc,
                "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
                "author": {"@id": AUTHOR_PAGE_ID},
                "publisher": {"@id": BASE + "/#organization"}}
    else:
        page = {"@type": "WebPage", "@id": canonical + "#webpage",
                "url": canonical, "name": headline, "description": desc,
                "isPartOf": {"@id": BASE + "/#website"},
                "about": {"@id": BASE + "/#organization"}}
    graph = [org, site, page]
    if rel == "authors/abhigyan-rai.html":
        # The author page gets ProfilePage + Person, not a generic
        # WebPage: the Person is the page's main entity.
        page = {"@type": "ProfilePage", "@id": canonical + "#profilepage",
                "url": canonical, "name": headline, "description": desc,
                "isPartOf": {"@id": BASE + "/#website"},
                "mainEntity": {"@id": AUTHOR_PAGE_ID}}
        graph = [org, site, page, person_node()]
        crumbs = _breadcrumb_list(canonical, html)
        if crumbs:
            graph.append(crumbs)
        return {"@context": "https://schema.org", "@graph": graph}
    if rel.startswith("blog/"):
        og = OG_IMAGE_RE.search(html or "")
        if og:
            page["image"] = og.group(1)
        crumbs = _breadcrumb_list(canonical, html)
        if crumbs:
            graph.append(crumbs)
        # Dates are read back from the page's own visible byline, never
        # typed twice: the byline renders from posts.js, so schema and
        # page agree by construction. A year-only post has no
        # byline-published <time> and gets no datePublished here.
        pub = BYLINE_PUB_RE.search(html or "")
        if pub:
            page["datePublished"] = pub.group(1)
        upd = BYLINE_UPD_RE.search(html or "")
        if upd:
            page["dateModified"] = upd.group(1)
        graph.append(person_node())
        # Blog FAQ sections (visible H2 + H3 Q&A pairs, cluster articles):
        # schema only when the Q&As are visibly present, from the same text.
        afaq = build_article_faq(canonical, html)
        if afaq:
            graph.append(afaq)
    if rel in COURSE_PAGES:
        course = build_course(rel, canonical, desc, html)
        if course:
            graph.append(course)
        crumbs = _breadcrumb_list(canonical, html)
        if crumbs:
            graph.append(crumbs)
    if rel in ("index.html", "faq.html", "course-aml-kyc.html"):
        faq = build_faq(canonical, html)
        if faq:
            graph.append(faq)
    return {"@context": "https://schema.org", "@graph": graph}


def main():
    files = ["index.html"]
    files += sorted(f for f in os.listdir(ROOT)
                    if f.endswith(".html") and f != "index.html"
                    and f != "admin.html"  # app shell, not a content page
                    and f != "checkout.html"  # redirect stub, not a content page
                    and not f.startswith("course-")  # course pages: their
                    # JSON-LD (Course + FAQPage) is owned by
                    # tools/generate_courses.py — this tool must not
                    # overwrite it (2026-12-02: a full run clobbered the
                    # 15 course pages' Course/FAQPage nodes, failing
                    # tools/check_courses.py)
                    and os.path.isfile(os.path.join(ROOT, f)))
    files += sorted("blog/" + f for f in os.listdir(os.path.join(ROOT, "blog"))
                    if f.endswith(".html"))
    authors_dir = os.path.join(ROOT, "authors")
    if os.path.isdir(authors_dir):
        files += sorted("authors/" + f
                        for f in os.listdir(authors_dir)
                        if f.endswith(".html"))
    if ONLY:
        files = [f for f in files
                 if f.startswith("blog/") and f[5:-5] in ONLY]
        assert files, f"--only slug(s) not found among blog twins: {ONLY}"
    changed, skipped = 0, []
    for rel in files:
        path = os.path.join(ROOT, rel)
        html = open(path).read()
        if "</head>" not in html:
            skipped.append(rel)
            continue
        title = TITLE_RE.search(html)
        desc = DESC_RE.search(html)
        canon = CANON_RE.search(html)
        if not (title and desc):
            skipped.append(rel)
            continue
        url = canon.group(1) if canon else page_url(rel)
        graph = build_graph(rel, title.group(1).strip(),
                            desc.group(1), url, html)
        payload = json.dumps(graph, ensure_ascii=False, indent=2)
        payload = payload.replace("</", "<\\/")
        block = (f"{START}\n"
                 f'<script type="application/ld+json">\n{payload}\n</script>\n'
                 f"{END}")
        # strip any previous injection, then insert before </head>
        html = re.sub(re.escape(START) + r".*?" + re.escape(END),
                      "", html, flags=re.S)
        # the strip leaves the blank lines that framed the old block;
        # collapse them so re-runs don't grow the head by 2 lines each time
        html = re.sub(r"\n{3,}", "\n\n", html)
        html = html.replace("</head>", block + "\n</head>", 1)
        open(path, "w").write(html)
        changed += 1
    print(f"injected: {changed} files; skipped (no </head> or no title/meta): {skipped}")
    assert not skipped, skipped


if __name__ == "__main__":
    main()
