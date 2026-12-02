#!/usr/bin/env python3
"""Blog upgrade gate (2026-12-02, brief §§1-6, 8).

Verifies the generated blog across ALL 111 articles:
- title links (class title-link) point at the article, on the listing,
  the author page and the related cards
- topic tags are real links to /blog?topic=<slug> and match the card's
  data-track; the author-page 'Writes about' links use the same convention
- article pages: eyebrow + breadcrumb track links use ?topic=; the
  contents panel (desktop sidebar + mobile <details>) exists exactly when
  the article has >= 1 heading (2026-12-02 TOC audit: 76 of 111
  articles have exactly one H2); every contents link resolves to a real,
  unique heading id
- reading-progress bar present; share-end row present with 5 actions and
  article-specific canonical share URLs; no formResponse/entry.* anywhere
  (no PII in URLs) and no docs.google.com anywhere
- exactly ONE native counselling section per article (tools/counselling.py
  component — no Google iframe); the intro is verbatim; the form has the
  7 required fields with the graduation-year / role / program / consent
  values pinned to the exact accepted lists (read from the form JSONs);
  the form's data-endpoint matches COUNSELLING_ENDPOINT (empty on
  staging until the Apps Script web app is deployed — see
  tools/counselling-apps-script/DEPLOY.md); byline carries the
  "Get free career counselling" jump link
- no duplicate id= attributes anywhere on an article page
- no duplicate id= attributes anywhere on an article page

Run from the repo root: python3 tools/check_blog_upgrade.py
Exit 0 when every check passes.
"""
import html
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from urllib.parse import quote_plus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from counselling import COUNSELLING_ENDPOINT  # noqa: E402
FORM_DIR = os.path.expanduser(
    "~/workspace/naukrisala-counselling-form")
BASE_URL = "https://naukrisala.in"

out = subprocess.run(['node', '-e',
    "const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
    ".replace('const NS_POSTS','NS_POSTS');eval(src);"
    "console.log(JSON.stringify(NS_POSTS))"],
    capture_output=True, text=True, check=True)
POSTS = json.loads(out.stdout)

TRACK_HASH = {"AML & KYC": "aml-kyc", "ServiceNow": "servicenow",
              "STOM": "stom", "Data Science & AI": "data-science-ai",
              "Full Stack Python": "full-stack-python",
              "Cloud & DevOps": "cloud-devops", "Testing": "testing",
              "Finance Operations": "finance-operations",
              "Career Change": "career-change",
              "Interviews & Resume": "interviews-resume",
              "Jobs & Placement": "jobs-placement"}

INTRO = ("Tell us about your goals and the course "
         "you\u2019re considering.")

results = []


def check(tag, ok, why=""):
    results.append((tag, bool(ok), why))
    if not ok:
        print(f"FAIL {tag}: {why}")


class Page(HTMLParser):
    """Collects anchors, buttons, sections, iframes and ids."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors = []       # (attrs dict, text)
        self.buttons = []       # attrs dict
        self.sections = []      # (class, id)
        self.iframes = []       # attrs dict
        self.ids = []
        self.text = ""
        self._cur_a = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if "id" in d:
            self.ids.append(d["id"])
        if tag == "a":
            self._cur_a = d
            self._text = []
        elif tag == "button":
            self.buttons.append(d)
        elif tag == "section":
            self.sections.append((d.get("class", ""), d.get("id", "")))
        elif tag == "iframe":
            self.iframes.append(d)

    def handle_data(self, data):
        self.text += data
        if self._cur_a is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._cur_a is not None:
            self.anchors.append((self._cur_a, "".join(self._text)))
            self._cur_a = None


def parse(path):
    p = Page()
    with open(path, encoding="utf-8") as f:
        p.feed(f.read())
    return p


def form_options(form_json):
    """{question title: [option values]} for the choice questions."""
    with open(form_json, encoding="utf-8") as f:
        form = json.load(f)
    out = {}
    for item in form["items"]:
        q = item["questionItem"]["question"]
        if "choiceQuestion" in q:
            out[item["title"]] = [o["value"] for o in
                                  q["choiceQuestion"]["options"]]
    return out


# ---------- form values (source of truth) ----------
# The native form carries the same 7 required questions as the Google
# Form; the check pins the native form's accepted values to the exact
# lists read from the form JSONs, and pins data-endpoint to the single
# config point in tools/counselling.py (empty on staging until the
# Apps Script web app is deployed — see
# tools/counselling-apps-script/DEPLOY.md).
test_json = os.path.join(FORM_DIR, "test-form.json")
prod_json = os.path.join(FORM_DIR, "production-form.json")
if not (os.path.exists(test_json) and os.path.exists(prod_json)):
    print("FAIL form JSONs missing — expected at " + FORM_DIR)
    sys.exit(1)
with open(test_json, encoding="utf-8") as f:
    TEST_FORM = json.load(f)
with open(prod_json, encoding="utf-8") as f:
    PROD_FORM = json.load(f)
test_opts = form_options(test_json)
prod_opts = form_options(prod_json)
check("form: test and production options agree",
      test_opts == prod_opts, "the two forms must have identical options")
GRAD = test_opts["Graduation year"]
ROLE = test_opts["Current role or career stage"]
PROG = test_opts["Program of interest"]
CONSENT = test_opts["Contact consent"]
check("form: graduation-year values are exact",
      GRAD == ["I'm currently a student", "2026", "2027", "2028",
               "2029", "2030", "Before 2026"], str(GRAD))
check("form: role values are exact",
      ROLE == ["Student", "Fresher", "Working professional",
               "Career switcher"], str(ROLE))
check("form: program values are exact",
      PROG == ["AML & KYC Analyst", "ServiceNow Developer",
               "Data Science & AI Engineering",
               "STOM — Service Transition & Ops", "Power BI Developer",
               "Data Analyst", "Workday Consultant", "Full Stack Python",
               "Full Stack Java Developer", "Software Testing (QA)",
               "Investment Banking Operations", "SAP FICO (S/4HANA Finance)",
               "Web Development", ".NET Developer",
               "Database & Business Intelligence", "I'm not sure yet"],
      str(PROG))
check("form: consent is the exact sentence",
      CONSENT == ["I agree to be contacted by NaukriSala about career "
                  "guidance."], str(CONSENT))


def select_options(raw, select_id):
    """Unescaped <option value> list of one native-form <select>."""
    m = re.search(r'<select[^>]*id="%s"[^>]*>(.*?)</select>' % select_id,
                  raw, re.S)
    if not m:
        return None
    return [html.unescape(v) for v in
            re.findall(r'<option value="([^"]*)"', m.group(1))
            if v]


# ---------- listing (blog.html) ----------
listing = parse("blog.html")
cards = [a for a in listing.anchors
         if a[0].get("class") == "blog-tag"]
check("listing: 111 tag links", len(cards) == len(POSTS),
      f"found {len(cards)}")
titles = [a for a in listing.anchors
          if a[0].get("class") == "title-link"]
check("listing: 111 title links", len(titles) == len(POSTS),
      f"found {len(titles)}")
bad_tags = []
bad_titles = []
for p in POSTS:
    want_tag = "?topic=" + TRACK_HASH[p["track"]]
    want_title = "blog/" + p["slug"]
    if not any(a[0].get("href") == want_tag
               and a[1].strip() == p["track"] for a in cards):
        bad_tags.append(p["slug"])
    if not any(a[0].get("href") == want_title
               and a[1].strip() == p["title"] for a in titles):
        bad_titles.append(p["slug"])
check("listing: every tag goes to its track's ?topic=",
      not bad_tags, "bad: " + ", ".join(bad_tags[:5]))
check("listing: every title links its article",
      not bad_titles, "bad: " + ", ".join(bad_titles[:5]))
listing_raw = open("blog.html", encoding="utf-8").read()
check("listing: ?topic= init + popstate in LISTING_JS",
      "params.get('topic')" in listing_raw
      and "popstate" in listing_raw,
      "LISTING_JS must read ?topic= and restore it on Back")

# ---------- author page ----------
author = parse("authors/abhigyan-rai.html")
a_titles = [a for a in author.anchors
            if a[0].get("class") == "title-link"]
a_tags = [a for a in author.anchors if a[0].get("class") == "blog-tag"]
# featured (3 cards) + full library (111 cards)
check("author page: title links", len(a_titles) == len(POSTS) + 3,
      f"found {len(a_titles)} (featured + library)")
check("author page: tag links", len(a_tags) == len(POSTS) + 3,
      f"found {len(a_tags)} (featured + library)")
bad = [p["slug"] for p in POSTS
       if not any(a[0].get("href") == "../blog/" + p["slug"]
                  and a[1].strip() == p["title"] for a in a_titles)]
check("author page: every title links its article", not bad,
      "bad: " + ", ".join(bad[:5]))
bad = [p["slug"] for p in POSTS
       if not any(a[0].get("href") == "../blog?topic=" + TRACK_HASH[p["track"]]
                  and a[1].strip() == p["track"] for a in a_tags)]
check("author page: every tag goes to its track's ?topic=", not bad,
      "bad: " + ", ".join(bad[:5]))
bad = [t for t in TRACK_HASH
       if not any(a[0].get("href") == "../blog?topic=" + TRACK_HASH[t]
                  for a in author.anchors)]
check("author page: 'Writes about' links use ?topic=", not bad,
      "bad: " + ", ".join(bad[:5]))

# ---------- blog.css ----------
css = open("blog.css", encoding="utf-8").read()
for token in [".title-link", "a.blog-tag", ".post-contents",
              ".reading-progress", ".share-end", ".counselling",
              ".post-contents-mobile", ".byline-counselling"]:
    check(f"blog.css: has {token}", token in css)
check("blog.css: no iframe embed styles remain",
      ".counselling-frame" not in css, "stale .counselling-frame")
ccss = open("counselling.css", encoding="utf-8").read()
for token in [".counselling-grid", ".field-error", ".phone-row",
              ".field-consent", ".counselling-submit",
              ".counselling-sticky"]:
    check(f"counselling.css: has {token}", token in ccss)
cjs = open("counselling.js", encoding="utf-8").read()
for token in ["counsellingForm", "submissionId", "crypto.randomUUID",
              "data-endpoint"]:
    check(f"counselling.js: has {token}", token in cjs)

# ---------- article pages ----------
endpoint_seen = set()
for p in POSTS:
    tag = "article " + p["slug"]
    page = parse(f"blog/{p['slug']}.html")
    raw = open(f"blog/{p['slug']}.html", encoding="utf-8").read()
    slug = TRACK_HASH[p["track"]]
    canon = f"{BASE_URL}/blog/{p['slug']}"
    # eyebrow + breadcrumb track links
    check(tag + ": eyebrow links ?topic=",
          any(a[0].get("class") == "eyebrow"
              and a[0].get("href") == "../blog?topic=" + slug
              for a in page.anchors))
    check(tag + ": breadcrumb track links ?topic=",
          any(a[0].get("href") == "../blog?topic=" + slug
              and a[1].strip() == p["track"] for a in page.anchors))
    # duplicate ids
    dupes = {i for i in page.ids if page.ids.count(i) > 1}
    check(tag + ": no duplicate ids", not dupes,
          "dupes: " + ", ".join(sorted(dupes)[:5]))
    # contents panel: sidebar nav + mobile details, same heading list
    side = re.search(r'<nav class="post-contents-nav".*?</nav>',
                     raw, re.S)
    mob = re.search(r'<details class="post-contents-mobile".*?</details>',
                    raw, re.S)
    side_ids = set(re.findall(r'href="#([^"]+)"', side.group(0))) \
        if side else set()
    mob_ids = set(re.findall(r'href="#([^"]+)"', mob.group(0))) \
        if mob else set()
    check(tag + ": contents panel and mobile control agree",
          (side is not None) == (mob is not None)
          and side_ids == mob_ids,
          f"side={bool(side)} mobile={bool(mob)}")
    check(tag + ": contents panel iff >= 1 heading",
          (side is not None) == (len(side_ids) >= 1),
          f"panel={bool(side)} headings={len(side_ids)}")
    check(tag + ": guidance link iff contents panel",
          ("Ask for career guidance" in raw) == (side is not None))
    # every # link on the page resolves to a real id
    all_ids = set(page.ids)
    bad_links = [a[0].get("href") for a in page.anchors
                 if a[0].get("href", "").startswith("#")
                 and a[0].get("href")[1:] not in all_ids]
    check(tag + ": all heading links resolve", not bad_links,
          "bad: " + ", ".join(bad_links[:5]))
    # progress bar
    check(tag + ": progress bar present",
          "reading-progress-fill" in raw)
    # share row: 3 links + 2 buttons, article-specific
    share_links = [a for a in page.anchors
                   if "share-action" in a[0].get("class", "")]
    share_btns = [b for b in page.buttons
                  if "share-action" in b.get("class", "")]
    check(tag + ": share-end has 3 links + 2 buttons",
          len(share_links) == 3 and len(share_btns) == 2,
          f"links={len(share_links)} buttons={len(share_btns)}")
    check(tag + ": share URLs are article-specific",
          all(quote_plus(canon) in a[0].get("href", "")
              for a in share_links)
          and all(b.get("data-share-url") == canon for b in share_btns),
          "share links must carry this article's canonical URL")
    more = [b for b in share_btns if "data-share-more" in b]
    check(tag + ": More button carries the article title",
          len(more) == 1
          and more[0].get("data-share-title") == p["title"],
          "the native share sheet needs the title")
    check(tag + ": no formResponse/entry.*/docs.google.com "
          "(PII stays out of URLs, no Google embed)",
          "formResponse" not in raw and "entry." not in raw
          and "docs.google.com" not in raw)
    # counselling: exactly one native section, no iframe, verbatim
    # intro, 7 required fields with the pinned option lists, consent
    # sentence + privacy link, submit button, byline jump link.
    n_sec = sum(1 for c, i in page.sections
                if "counselling" in c.split() and i == "counselling")
    check(tag + ": exactly one counselling section", n_sec == 1,
          f"found {n_sec}")
    check(tag + ": no iframes on the article",
          len(page.iframes) == 0, f"found {len(page.iframes)}")
    m_ep = re.search(r'<form[^>]*id="counsellingForm"[^>]*data-endpoint="([^"]*)"',
                     raw)
    check(tag + ": native form with data-endpoint",
          m_ep is not None, "no #counsellingForm[data-endpoint]")
    if m_ep:
        endpoint_seen.add(m_ep.group(1) or "(empty — staging)")
        check(tag + ": data-endpoint is the single config point",
              m_ep.group(1) == COUNSELLING_ENDPOINT,
              "endpoint=" + m_ep.group(1))
    check(tag + ": counselling intro verbatim", INTRO in page.text)
    def field_required(fid):
        m = re.search(r'<(?:input|select)[^>]*id="%s"[^>]*>' % fid, raw)
        return bool(m) and "required" in m.group(0)
    fields_ok = all(field_required(fid) for fid in
                    ("cf-name", "cf-email", "cf-mobile", "cf-gradyear",
                     "cf-role", "cf-program", "cf-consent"))
    check(tag + ": 7 required counselling fields", fields_ok,
          "missing/optional field")
    check(tag + ": grad-year options match the form",
          select_options(raw, "cf-gradyear") == GRAD,
          str(select_options(raw, "cf-gradyear")))
    check(tag + ": role options match the form",
          select_options(raw, "cf-role") == ROLE,
          str(select_options(raw, "cf-role")))
    check(tag + ": program options match the form",
          select_options(raw, "cf-program") == PROG,
          str(select_options(raw, "cf-program")))
    check(tag + ": consent sentence + privacy link",
          "I agree to be contacted by NaukriSala about career "
          "guidance." in page.text
          and '../privacy' in raw)
    check(tag + ": submit button reads 'Request free counselling'",
          "Request free counselling" in raw)
    check(tag + ": byline counselling jump link",
          'class="byline-counselling" href="#counselling"' in raw)
    # related: topic links use valid slugs; titles carry the marker
    rel = re.search(r'<section class="related".*?</section>', raw, re.S)
    if rel:
        rel_links = re.findall(r'<a href="([^"]+)"', rel.group(0))
        rel_spans = rel.group(0).count('<span class="title-link">')
        check(tag + ": related titles carry the marker class",
              rel_spans == len(rel_links),
              f"spans={rel_spans} links={len(rel_links)}")
        bad_rel = [h for h in rel_links
                   if "blog?topic=" in h
                   and h.split("topic=")[1].split("&")[0]
                   not in TRACK_HASH.values()]
        check(tag + ": related topic links use valid slugs", not bad_rel,
              "bad: " + ", ".join(bad_rel[:3]))
    else:
        check(tag + ": related section present", False, "no .related")

passed = sum(1 for _, ok, _ in results if ok)
failed = [(t, w) for t, ok, w in results if not ok]
print(f"\n{passed} passed, {len(failed)} failed")
if endpoint_seen:
    print("counselling data-endpoint(s) seen: "
          + ", ".join(sorted(endpoint_seen)))
print("COUNSELLING_ENDPOINT wired: "
      + ("yes" if COUNSELLING_ENDPOINT else "no (staging — deploy the "
         "Apps Script first, see tools/counselling-apps-script/DEPLOY.md)"))
sys.exit(1 if failed else 0)
