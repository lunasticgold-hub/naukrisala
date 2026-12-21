#!/usr/bin/env python3
"""SEO hygiene: stop Search Console "errors" before they happen.

Built 21 Dec 2026 on the owner's order after GSC showed 3x 404 (expired
job pages), 14 alternate-canonical and 1 duplicate-canonical pages.

What it does:
1. Expired job pages become "This job has closed" stubs instead of
   404s: HTTP 200, noindex, canonical to the jobs board, links to live
   openings and the AML & KYC course. No JobPosting schema. Google
   drops them quietly, visitors land somewhere useful. Stubs are
   deleted after STUB_DAYS (90) so the repo does not grow forever.
2. --check audits the three error classes so they cannot come back:
   - every sitemap URL is in canonical form (no .html) and its file
     exists on disk (no sitemap URL can 404);
   - no internal href points at a .html variant (alternate canonical);
   - every removed job URL inside the stub window has a stub, stubs
     are noindex and absent from sitemaps (duplicate canonical);
   - no two live pages declare the same canonical.

Usage:
  python3 tools/seo_hygiene.py            # backfill/refresh stubs, prune old
  python3 tools/seo_hygiene.py --check    # audit only, exit 1 on defects
Run daily from daily_refresh.sh after sitemap generation.
"""
import glob
import html
import json
import os
import re
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://naukrisala.in"
STUB_DAYS = 90
STUB_MARKER = "<!-- NS-EXPIRED-JOB-STUB -->"


def stub_title(url):
    slug = url.rstrip("/").split("/")[-1]
    slug = re.sub(r"-(jb|js)-[a-z0-9]+$", "", slug)
    words = slug.replace("-", " ").strip()
    return words[:1].upper() + words[1:] if words else "Job"


def expired_stub_html(url):
    title = html.escape(stub_title(url))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>This job has closed | NaukriSala</title>
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{SITE}/jobs">
{STUB_MARKER}
<style>
body{{font-family:Inter,system-ui,sans-serif;background:#F5EFE4;color:#100D0A;
margin:0;padding:48px 20px;text-align:center}}
.card{{max-width:560px;margin:0 auto;background:#fff;border-radius:16px;
padding:36px 28px;box-shadow:0 8px 30px rgba(16,13,10,.08)}}
h1{{font-size:26px;margin:0 0 12px}}p{{color:#444;line-height:1.6}}
a.btn{{display:inline-block;background:#3252A4;color:#fff;text-decoration:none;
padding:12px 22px;border-radius:10px;font-weight:700;margin:8px 4px 0}}
a.plain{{color:#3252A4;font-weight:700}}
</style>
</head>
<body>
<div class="card">
<h1>This job has closed.</h1>
<p>The opening you were looking for ({title}) is no longer listed.
New AML &amp; KYC and compliance openings are added to the NaukriSala
jobs board every day.</p>
<a class="btn" href="/jobs">See live openings</a>
<p>Training for these roles? <a class="plain" href="/course-aml-kyc">
See the AML &amp; KYC course</a> or <a class="plain" href="/">go to
the homepage</a>.</p>
</div>
</body>
</html>
"""


def load_removed():
    path = os.path.join(ROOT, "jobs", "removed-urls.json")
    if not os.path.exists(path):
        return []
    return json.load(open(path, encoding="utf-8"))["removed"]


def apply_stubs(today=None):
    """Write stubs for removed job URLs inside the window, prune older."""
    today = today or date.today()
    cutoff = today - timedelta(days=STUB_DAYS)
    written = pruned = 0
    for entry in load_removed():
        rel = entry.get("file") or ""
        if not rel:
            continue
        full = os.path.join(ROOT, rel)
        removed_on = date.fromisoformat(entry["removed_on"])
        if removed_on < cutoff:
            if os.path.exists(full) and STUB_MARKER in open(
                    full, encoding="utf-8", errors="ignore").read():
                os.remove(full)
                pruned += 1
            continue
        content = expired_stub_html(entry["url"])
        if os.path.exists(full) and open(
                full, encoding="utf-8", errors="ignore").read() == content:
            continue
        # Never overwrite a live page: stubs only replace missing files
        # or older stubs.
        if os.path.exists(full) and STUB_MARKER not in open(
                full, encoding="utf-8", errors="ignore").read():
            continue
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content)
        written += 1
    return written, pruned


def sitemap_urls():
    urls = []
    for path in glob.glob(os.path.join(ROOT, "sitemap*.xml")):
        if path.endswith("sitemap-images.xml"):
            continue
        urls += re.findall(r"<loc>([^<]+)</loc>",
                           open(path, encoding="utf-8").read())
    return urls


def url_to_file(url):
    path = url[len(SITE):].strip("/")
    if not path:
        return os.path.join(ROOT, "index.html")
    for cand in (path + ".html", path, os.path.join(path, "index.html")):
        full = os.path.join(ROOT, cand)
        if os.path.isfile(full):
            return full
    return None


def check():
    defects = []
    urls = sitemap_urls()
    url_set = set(urls)
    for url in urls:
        if url.endswith(".html"):
            defects.append(f"sitemap URL not canonical form: {url}")
        if url_to_file(url) is None:
            defects.append(f"sitemap URL would 404: {url}")
    # Internal links must use canonical (extensionless) form.
    for path in glob.glob(os.path.join(ROOT, "*.html")) + \
            glob.glob(os.path.join(ROOT, "blog", "*.html")):
        text = open(path, encoding="utf-8", errors="ignore").read()
        for href in re.findall(r'href="([^"#]+)"', text):
            if href.endswith(".html") and not href.startswith("http"):
                defects.append(
                    f"{os.path.relpath(path, ROOT)} links to .html "
                    f"variant: {href}")
    # Removed job URLs: stub inside window, never in sitemap.
    today = date.today()
    cutoff = today - timedelta(days=STUB_DAYS)
    for entry in load_removed():
        if SITE + entry["url"] in url_set:
            defects.append(f"removed job still in sitemap: {entry['url']}")
        if date.fromisoformat(entry["removed_on"]) < cutoff:
            continue
        full = os.path.join(ROOT, entry.get("file") or "")
        if not os.path.exists(full):
            defects.append(f"removed job has no stub (would 404): "
                           f"{entry['url']}")
        else:
            text = open(full, encoding="utf-8", errors="ignore").read()
            if STUB_MARKER in text and "noindex" not in text:
                defects.append(f"stub missing noindex: {entry['url']}")
    # Duplicate canonicals among live root/blog pages.
    seen = {}
    for path in glob.glob(os.path.join(ROOT, "*.html")) + \
            glob.glob(os.path.join(ROOT, "blog", "*.html")):
        text = open(path, encoding="utf-8", errors="ignore").read()
        m = re.search(r'<link rel="canonical" href="([^"]+)"', text)
        if not m:
            continue
        rel = os.path.relpath(path, ROOT)
        if m.group(1) in seen:
            defects.append(f"duplicate canonical {m.group(1)}: "
                           f"{seen[m.group(1)]} and {rel}")
        seen[m.group(1)] = rel
    return defects


def main():
    if "--check" in sys.argv:
        defects = check()
        if defects:
            print(f"SEO HYGIENE DEFECTS: {len(defects)}")
            for d in defects[:50]:
                print(" -", d)
            return 1
        print("SEO hygiene OK: sitemaps canonical + resolvable, no .html "
              "internal links, removed jobs stubbed, no duplicate "
              "canonicals.")
        return 0
    written, pruned = apply_stubs()
    print(f"expired-job stubs written {written}, pruned {pruned}")
    return main_check_after()


def main_check_after():
    defects = check()
    if defects:
        print(f"SEO HYGIENE DEFECTS: {len(defects)}")
        for d in defects[:50]:
            print(" -", d)
        return 1
    print("SEO hygiene OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
