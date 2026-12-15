#!/usr/bin/env python3
"""Publication gate for the NaukriSala blog author system (brief Phase 13).

Fails (non-zero exit) when any of these holds, checked against ALL 111
articles — never a sample:
- an article has no author, or the author record does not exist
- the author page is missing, or absent from the sitemap
- the LinkedIn URL is malformed
- biography text differs from the canonical record (authors.json)
- an exact date is fabricated (differs from the frozen reference) or a
  future date is assigned
- dateModified / dateReviewed is earlier than datePublished
- an original publication date was overwritten (vs the frozen reference)
- visible dates and schema dates disagree
- independent-review wording appears in the byline / author card /
  review strip when author == reviewer
- an Article schema lacks its author entity (or the Person node)
- an author or LinkedIn link is broken
- a generator run silently replaced a year-only status with an exact date

Run after the full pipeline, from the repo root:
    python3 tools/generate_blog.py && python3 tools/sync_blog_twins.py \
      && python3 tools/apply_related.py && python3 jsonld_gen.py \
      && python3 sitemap_gen.py && python3 tools/check_authors.py
"""
import html as htmlmod
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from author_data import (AUTHOR_PAGE_DISCLOSURE, AUTHOR_PAGE_ID,
                         BANNED_REVIEW_WORDING, REVIEW_DISCLOSURE,
                         REVIEW_STRIP_TEMPLATE, format_date, load_authors,
                         load_posts, load_reference, today_ist,
                         validate_author_record, validate_post)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://naukrisala.in"
AUTHOR_URL = BASE + "/authors/abhigyan-rai"
LINKEDIN = "https://www.linkedin.com/in/abhigyan-r-60a98b441/"

START = "<!-- NS-JSONLD-START -->"
END = "<!-- NS-JSONLD-END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
SCRIPT_RE = re.compile(
    r'<script type="application/ld\+json">(.*?)</script>', re.S)
TIME_PUB_RE = re.compile(
    r'<time class="byline-published" datetime="([^"]+)">')
TIME_UPD_RE = re.compile(
    r'<time class="byline-updated" datetime="([^"]+)">')


def plain(html):
    """Visible text of an HTML fragment (tags stripped, entities decoded)."""
    return htmlmod.unescape(re.sub(r"<[^>]+>", "", html or "")).strip()


def region(html, start_marker, end_markers):
    """Slice of html from start_marker to the first end marker after it."""
    i = html.find(start_marker)
    if i == -1:
        return None
    ends = [html.find(m, i) for m in end_markers]
    ends = [e for e in ends if e != -1]
    j = min(ends) if ends else len(html)
    return html[i:j]


def check(results, name, ok, detail=""):
    results.append((name, ok, detail))


def main():
    results = []
    authors = load_authors(ROOT)
    reference = load_reference(ROOT)
    posts = load_posts(ROOT)
    today = today_ist()
    by_slug = {p["slug"]: p for p in posts}
    author = authors.get("abhigyan-rai")

    # ---- 1. canonical author record -------------------------------
    check(results, "author record exists", author is not None)
    if author is None:
        print("FAIL: no author 'abhigyan-rai' in tools/authors.json")
        return 1
    for e in validate_author_record(author):
        check(results, "author record valid", False, e)
    check(results, "author record valid",
          not validate_author_record(author))
    check(results, "LinkedIn URL well-formed",
          author["linkedinUrl"] == LINKEDIN,
          f"got {author['linkedinUrl']!r}")

    # ---- 2. every post's author/date fields -------------------------
    for p in posts:
        errs = validate_post(p, authors, reference, today)
        check(results, f"post {p['slug']}: author/dates",
              not errs, "; ".join(errs))

    # ---- 3. every article twin --------------------------------------
    for p in posts:
        slug = p["slug"]
        twin = os.path.join(ROOT, "blog", slug + ".html")
        tag = f"twin {slug}"
        if not os.path.exists(twin):
            check(results, tag, False, "twin missing")
            continue
        html = open(twin, encoding="utf-8").read()

        # byline: author name linked to the author page
        byline = region(html, 'class="post-byline-compact"',
                        ['</p>'])
        check(results, f"{tag}: byline present", byline is not None)
        if byline:
            check(results, f"{tag}: byline links author page",
                  'href="../authors/abhigyan-rai"' in byline
                  and "Abhigyan Rai" in plain(byline),
                  "byline must link 'Abhigyan Rai' to /authors/abhigyan-rai")
            check(results, f"{tag}: byline dates visible",
                  "Published" in plain(byline) or
                  "Originally published in 2026" in plain(byline),
                  "byline must show the publication date or the "
                  "year-only wording")
            check(results, f"{tag}: byline shows review date",
                  "Reviewed" in plain(byline),
                  "byline must show the review date")

        # author card: name, role, canonical short bio, profile + LinkedIn
        card = region(html, 'class="author-card"',
                      ['<div class="author-review-strip">'])
        check(results, f"{tag}: author card present", card is not None)
        if card:
            check(results, f"{tag}: card name/role",
                  "Abhigyan Rai" in plain(card)
                  and "Founder of NaukriSala" in plain(card))
            check(results, f"{tag}: card bio is canonical",
                  author["shortBio"] in plain(card),
                  "short bio must match authors.json verbatim")
            check(results, f"{tag}: card profile link",
                  'href="../authors/abhigyan-rai"' in card
                  and "View author profile" in plain(card))
            check(results, f"{tag}: card LinkedIn link",
                  f'href="{LINKEDIN}"' in card
                  and 'rel="noopener"' in card
                  and 'target="_blank"' in card,
                  "LinkedIn button must use the canonical URL with "
                  "rel=noopener target=_blank")
            check(results, f"{tag}: card topic link",
                  f'href="../blog?topic=' in card,
                  "card must link the article's track")

        # review strip: exact wording + disclosure
        strip = region(html, 'class="author-review-strip"',
                       ['</div>'])
        check(results, f"{tag}: review strip present", strip is not None)
        if strip:
            expected = REVIEW_STRIP_TEMPLATE.format(
                name="Abhigyan Rai",
                reviewed=format_date(p.get("dateReviewed")))
            check(results, f"{tag}: review strip wording",
                  expected in plain(strip),
                  "strip must use the brief's exact wording")
            check(results, f"{tag}: review disclosure",
                  REVIEW_DISCLOSURE in plain(strip),
                  "strip must carry the disclosure sentence")

        # one bio block per page: the old organisation byline must be gone
        check(results, f"{tag}: no organisation byline",
              'class="post-byline"' not in html
              and "byline-name" not in html
              and "byline-text" not in html,
              "old .post-byline organisation block still present")

        # banned wording in the review regions only (the body is topical
        # content; the disclosure itself says 'not independently
        # reviewed', so the approved sentences are excluded first)
        review_text = plain(byline or "") + "\n" + plain(card or "") \
            + "\n" + plain(strip or "")
        review_text = review_text.replace(REVIEW_DISCLOSURE, "")
        review_text = review_text.replace(
            REVIEW_STRIP_TEMPLATE.format(
                name="Abhigyan Rai",
                reviewed=format_date(p.get("dateReviewed"))), "")
        bad = [w for w in BANNED_REVIEW_WORDING
               if w in review_text.lower()]
        check(results, f"{tag}: no independent-review wording",
              not bad, f"found: {bad}")

        # visible dates vs schema dates
        vis_pub = TIME_PUB_RE.search(html)
        vis_upd = TIME_UPD_RE.search(html)
        vis_pub = vis_pub.group(1) if vis_pub else None
        vis_upd = vis_upd.group(1) if vis_upd else None
        m = BLOCK_RE.search(html)
        check(results, f"{tag}: JSON-LD block present", m is not None)
        if m:
            sm = SCRIPT_RE.search(m.group(0))
            try:
                graph = json.loads(sm.group(1))["@graph"]
            except Exception as exc:  # noqa: BLE001 - report, don't crash
                check(results, f"{tag}: JSON-LD parses", False, str(exc))
                graph = []
            articles = [n for n in graph
                        if n.get("@type") == "Article"]
            check(results, f"{tag}: exactly one Article node",
                  len(articles) == 1, f"found {len(articles)}")
            if articles:
                art = articles[0]
                check(results, f"{tag}: schema author is Person",
                      art.get("author") == {"@id": AUTHOR_PAGE_ID},
                      f"got {art.get('author')!r}")
                check(results, f"{tag}: visible/schema datePublished agree",
                      art.get("datePublished") == vis_pub,
                      f"schema {art.get('datePublished')!r} vs visible "
                      f"{vis_pub!r}")
                check(results, f"{tag}: visible/schema dateModified agree",
                      art.get("dateModified") == vis_upd,
                      f"schema {art.get('dateModified')!r} vs visible "
                      f"{vis_upd!r}")
                if p.get("publicationDateStatus") == "year_only_verified":
                    check(results, f"{tag}: year-only has no exact date",
                          "datePublished" not in art and vis_pub is None,
                          "year-only posts must not carry an exact date "
                          "in the page or the schema")
                check(results, f"{tag}: schema publisher is Organisation",
                      art.get("publisher") == {"@id": BASE + "/#organization"})
            persons = [n for n in graph if n.get("@type") == "Person"]
            check(results, f"{tag}: Person node present",
                  len(persons) == 1, f"found {len(persons)}")
            if persons:
                person = persons[0]
                check(results, f"{tag}: Person node fields",
                      person.get("@id") == AUTHOR_PAGE_ID
                      and person.get("name") == "Abhigyan Rai"
                      and person.get("url") == AUTHOR_URL
                      and person.get("sameAs") == [LINKEDIN]
                      and person.get("jobTitle") == "Founder"
                      and person.get("worksFor") == {"@id": BASE + "/#organization"}
                      and person.get("description") == author["fullBio"]
                      and "image" not in person,
                      "Person must carry name/url/sameAs/jobTitle/"
                      "worksFor/description and no image")

            # FAQPage: present exactly when the article visibly carries
            # an FAQ section, with the same Q&As (restored after the
            # 1 Dec cluster's FAQPage was found stripped by regeneration).
            faq_sec = re.search(
                r'<h2[^>]*>Frequently asked questions</h2>', html)
            vis_faq = []
            if faq_sec:
                sect = html[faq_sec.end():]
                nxt = re.search(r'<h2[^>]*>', sect)
                if nxt:
                    sect = sect[:nxt.start()]
                for q, a in re.findall(
                        r'<h3[^>]*>(.*?)</h3>\s*<p>(.*?)</p>', sect, re.S):
                    q, a = plain(q), plain(a)
                    if q and a:
                        vis_faq.append((q, a))
            faqs = [n for n in graph if n.get("@type") == "FAQPage"]
            check(results, f"{tag}: FAQPage matches visible FAQs",
                  (len(faqs) == 1) == bool(vis_faq),
                  f"{len(faqs)} FAQPage nodes for {len(vis_faq)} "
                  f"visible Q&As")
            if faqs and vis_faq:
                got = [(q["name"], q["acceptedAnswer"]["text"])
                       for q in faqs[0].get("mainEntity", [])]
                check(results, f"{tag}: FAQPage Q&As match visible text",
                      got == vis_faq,
                      "FAQPage questions/answers must equal the "
                      "visible FAQ section")

    # ---- 4. author page ----------------------------------------------
    apath = os.path.join(ROOT, "authors", "abhigyan-rai.html")
    check(results, "author page exists", os.path.exists(apath))
    check(results, "author page extensionless twin exists",
          os.path.exists(os.path.join(ROOT, "authors", "abhigyan-rai")))
    if os.path.exists(apath):
        html = open(apath, encoding="utf-8").read()
        check(results, "author page: no noindex",
              'content="noindex"' not in html)
        check(results, "author page: H1 is the name",
              '<h1 id="author-name">Abhigyan Rai</h1>' in html)
        check(results, "author page: role shown",
              "Founder of NaukriSala" in plain(html))
        check(results, "author page: full bio verbatim",
              author["fullBio"] in plain(html),
              "full bio must match authors.json verbatim")
        check(results, "author page: article count computed",
              f"<strong>{len(posts)} articles</strong>" in html,
              "count must be computed from posts.js, never hard-coded")
        check(results, "author page: LinkedIn button",
              f'href="{LINKEDIN}"' in html
              and 'rel="noopener"' in html
              and 'target="_blank"' in html
              and "Abhigyan Rai on LinkedIn" in html)
        check(results, "author page: disclosure",
              AUTHOR_PAGE_DISCLOSURE in plain(html))
        check(results, "author page: breadcrumb",
              "Home" in plain(html) and "Blog" in plain(html)
              and 'aria-current="page">Abhigyan Rai</span>' in html)
        # library: exactly one card per post, in the library section
        lib = region(html, 'aria-labelledby="author-library"',
                     ['<div class="post-cta">'])
        check(results, "author page: library section present",
              lib is not None)
        if lib is not None:
            cards = re.findall(r'class="blog-card author-lib-card"', lib)
            check(results, "author page: library has every article",
                  len(cards) == len(posts),
                  f"found {len(cards)} cards for {len(posts)} posts")
            hrefs = re.findall(r'href="\.\./blog/([a-z0-9\-]+)"', lib)
            # Each library card links its article 3 times (image, title,
            # "Read article"), so 3 hrefs per slug, 111 unique slugs.
            check(results, "author page: library links every slug once",
                  sorted(set(hrefs)) == sorted(by_slug)
                  and len(hrefs) == 3 * len(posts),
                  f"{len(set(hrefs))} unique slugs, {len(hrefs)} links "
                  f"in library")
            check(results, "author page: library dates shown",
                  lib.count("Published") + lib.count("Originally published")
                  == len(posts),
                  "every library card must show its publication date")
        feat = region(html, 'aria-labelledby="author-featured"',
                      ['aria-labelledby="author-library"'])
        check(results, "author page: 3 featured articles",
              feat is not None and
              len(re.findall(r'class="blog-card author-lib-card"',
                             feat)) == 3)
        filters = re.findall(r'class="blog-filter author-filter[^"]*"',
                             html)
        check(results, "author page: topic filters",
              len(filters) == 12,
              f"expected All + 11 tracks, found {len(filters)}")
        bad = [w for w in BANNED_REVIEW_WORDING
               if w in plain(html).lower()
               .replace(AUTHOR_PAGE_DISCLOSURE.lower(), "")]
        check(results, "author page: no independent-review wording",
              not bad, f"found: {bad}")
        m = BLOCK_RE.search(html)
        check(results, "author page: JSON-LD block present", m is not None)
        if m:
            sm = SCRIPT_RE.search(m.group(0))
            try:
                graph = json.loads(sm.group(1))["@graph"]
            except Exception as exc:  # noqa: BLE001
                check(results, "author page: JSON-LD parses", False,
                      str(exc))
                graph = []
            types = [n.get("@type") for n in graph]
            check(results, "author page: ProfilePage node",
                  "ProfilePage" in types, f"types: {types}")
            check(results, "author page: Person node",
                  "Person" in types, f"types: {types}")
            check(results, "author page: BreadcrumbList node",
                  "BreadcrumbList" in types, f"types: {types}")
            prof = [n for n in graph
                    if n.get("@type") == "ProfilePage"]
            if prof:
                check(results, "author page: ProfilePage mainEntity",
                      prof[0].get("mainEntity") == {"@id": AUTHOR_PAGE_ID})
            persons = [n for n in graph if n.get("@type") == "Person"]
            if persons:
                check(results, "author page: Person has no image",
                      "image" not in persons[0],
                      "no approved photograph exists; image must be "
                      "omitted, never faked")

    # ---- 5. sitemap ----------------------------------------------------
    smap = os.path.join(ROOT, "sitemap-pages.xml")
    check(results, "sitemap exists", os.path.exists(smap))
    if os.path.exists(smap):
        s = open(smap, encoding="utf-8").read()
        check(results, "sitemap: author page listed",
              f"<loc>{AUTHOR_URL}</loc>" in s)
        check(results, "sitemap: author page has lastmod",
              f"<loc>{AUTHOR_URL}</loc><lastmod>" in s)
        check(results, "sitemap: lastmod on every entry (git dates)",
              s.count("<lastmod>") == s.count("<url>"),
              f"found {s.count('<lastmod>')} lastmod entries")

    # ---- 6. blog index --------------------------------------------------
    bpath = os.path.join(ROOT, "blog.html")
    if os.path.exists(bpath):
        b = open(bpath, encoding="utf-8").read()
        n = len(re.findall(r'<article class="blog-card"', b))
        check(results, "blog index: 111 cards", n == len(posts),
              f"found {n}")

    failed = [r for r in results if not r[1]]
    print(f"check_authors: {len(results) - len(failed)}/{len(results)} "
          f"checks passed ({len(posts)} articles)")
    for name, ok, detail in failed:
        print(f"FAIL {name}" + (f" — {detail}" if detail else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
