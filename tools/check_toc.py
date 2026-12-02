#!/usr/bin/env python3
"""Table-of-Contents regression gate (2026-12-02).

For every blog article (the live .html twins), verifies that Contents is
generated from the article body's actual sections:

- every H2/H3 in .post-body carries a unique, non-empty anchor id
- when the article has >= 1 heading, the desktop Contents nav AND the
  mobile <details> control both exist and list the SAME entries
- every Contents entry points to exactly one element with that id, and
  every body heading is listed (no orphan headings, no dead links)
- when the article has 0 headings, neither control exists; the article
  is recorded as a sectionless exception (sections are never invented)

Run from the repo root: python3 tools/check_toc.py
Exit 0 when every check passes.

Background (2026-12-02 TOC audit): the only cause of missing Contents
was the generator's old ">= 2 headings" threshold — 76 of 111 articles
are thin legacy posts with exactly one H2. No bold-paragraph section
titles, no headings with inner markup, and no duplicate heading texts
exist in posts.js. The threshold is now >= 1 (see
tools/generate_blog.py contents_html).
"""
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

out = subprocess.run(['node', '-e',
    "const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
    ".replace('const NS_POSTS','NS_POSTS');eval(src);"
    "console.log(JSON.stringify(NS_POSTS.map(p=>p.slug)))"],
    capture_output=True, text=True, check=True)
SLUGS = json.loads(out.stdout)


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []          # (tag, attrs dict)
        self.ids = []            # every id on the page, in order
        self.body_headings = []  # (level, id) for H2/H3 inside .post-body
        self.side_links = []     # hrefs in nav.post-contents-nav
        self.mob_links = []      # hrefs in details.post-contents-mobile

    def _in(self, tag, cls):
        return any(t == tag and cls in (a.get("class") or "").split()
                   for t, a in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.stack.append((tag, a))
        if "id" in a:
            self.ids.append(a["id"])
        if tag in ("h2", "h3") and self._in("div", "post-body"):
            self.body_headings.append((tag, a.get("id", "")))
        if tag == "a" and self._in("nav", "post-contents-nav"):
            self.side_links.append(a.get("href", ""))
        if tag == "a" and self._in("details", "post-contents-mobile"):
            self.mob_links.append(a.get("href", ""))

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
        elif tag in [t for t, _ in self.stack]:
            while self.stack and self.stack[-1][0] != tag:
                self.stack.pop()
            if self.stack:
                self.stack.pop()


results = []
exceptions = []


def check(tag, ok, why=""):
    results.append((tag, ok, why))


for slug in SLUGS:
    tag = "toc " + slug
    path = f"blog/{slug}.html"
    if not os.path.exists(path):
        check(tag + ": twin exists", False, "missing " + path)
        continue
    page = Page()
    page.feed(open(path, encoding="utf-8").read())
    heads = page.body_headings
    no_id = [lvl for lvl, hid in heads if not hid]
    check(tag + ": every body heading has an anchor id", not no_id,
          "headings without id: " + ", ".join(no_id[:3]))
    dupes = {i for i in page.ids if page.ids.count(i) > 1}
    check(tag + ": no duplicate ids", not dupes,
          "dupes: " + ", ".join(sorted(dupes)[:3]))
    head_ids = [hid for _, hid in heads]
    if not heads:
        check(tag + ": sectionless exception (no Contents expected)",
              not page.side_links and not page.mob_links,
              "controls present with no headings")
        exceptions.append(slug)
        continue
    side = [h[1:] for h in page.side_links if h.startswith("#")]
    mob = [h[1:] for h in page.mob_links if h.startswith("#")]
    check(tag + ": desktop Contents exists", bool(side),
          "no nav.post-contents-nav links")
    check(tag + ": mobile Contents exists", bool(mob),
          "no details.post-contents-mobile links")
    check(tag + ": desktop and mobile Contents agree", side == mob,
          f"side={len(side)} mobile={len(mob)}")
    check(tag + ": every heading is listed in Contents",
          sorted(side) == sorted(head_ids),
          f"contents={len(side)} headings={len(head_ids)}")
    missing = [h for h in side if page.ids.count(h) != 1]
    check(tag + ": every Contents entry resolves to exactly one element",
          not missing, "bad: " + ", ".join(missing[:3]))
    orphan = [h for h in head_ids if h not in side]
    check(tag + ": no orphan headings", not orphan,
          "unlisted: " + ", ".join(orphan[:3]))

passed = sum(1 for _, ok, _ in results if ok)
failed = [(t, w) for t, ok, w in results if not ok]
print(f"\n{passed} passed, {len(failed)} failed "
      f"({len(SLUGS)} articles checked)")
if exceptions:
    print(f"sectionless exceptions ({len(exceptions)}): "
          + ", ".join(exceptions))
for t, w in failed[:20]:
    print(f"FAIL {t}: {w}")
sys.exit(1 if failed else 0)
