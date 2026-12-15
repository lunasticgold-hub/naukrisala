#!/usr/bin/env python3
"""Regenerate split sitemaps from files on disk (SEO Phase 6).

Writes sitemap-index.xml (also mirrored to sitemap.xml so the existing
Search Console submission keeps working), sitemap-pages.xml,
sitemap-blog.xml and sitemap-jobs.xml. sitemap-images.xml is generated
separately and referenced from the index. Clean URLs only.
lastmod comes from real modified dates: git history for pages/blog,
job posting dates for job/city pages. Never build time.

Usage: python3 sitemap_gen.py   (run from the repo root)
"""
import json
import os
import subprocess
from datetime import date
from xml.sax.saxutils import escape

BASE = "https://naukrisala.in"
ROOT = os.path.dirname(os.path.abspath(__file__))
EXCLUDE = {"admin.html", "404.html", "checkout.html"}


def git_lastmod():
    """Newest commit date per tracked path, one git pass."""
    out = subprocess.run(
        ["git", "log", "--format=%cs", "--name-only", "--diff-filter=AM"],
        cwd=ROOT, capture_output=True, text=True).stdout
    dates, current = {}, None
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        if len(line) == 10 and line[4] == "-" and line[7] == "-":
            current = line
        elif current and line not in dates:
            dates[line] = current
    return dates


GIT_DATES = git_lastmod()


def lastmod_for(relpath):
    if relpath in GIT_DATES:
        return GIT_DATES[relpath]
    full = os.path.join(ROOT, relpath)
    if os.path.exists(full):
        return date.fromtimestamp(os.path.getmtime(full)).isoformat()
    return None


def urlset(entries):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url, lm in entries:
        if lm:
            lines.append(f"  <url><loc>{escape(url)}</loc>"
                         f"<lastmod>{lm}</lastmod></url>")
        else:
            lines.append(f"  <url><loc>{escape(url)}</loc></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def write(name, content):
    with open(os.path.join(ROOT, name), "w", encoding="utf-8") as fh:
        fh.write(content)


def main():
    pages = [(BASE + "/", lastmod_for("index.html"))]
    for name in sorted(os.listdir(ROOT)):
        if (name.endswith(".html") and name != "index.html"
                and name not in EXCLUDE
                and os.path.isfile(os.path.join(ROOT, name))):
            pages.append((f"{BASE}/{name[:-5]}", lastmod_for(name)))
    authors = os.path.join(ROOT, "authors")
    if os.path.isdir(authors):
        for name in sorted(os.listdir(authors)):
            if name.endswith(".html"):
                pages.append((f"{BASE}/authors/{name[:-5]}",
                              lastmod_for(f"authors/{name}")))

    blog = []
    blog_dir = os.path.join(ROOT, "blog")
    for name in sorted(os.listdir(blog_dir)):
        if name.endswith(".html"):
            blog.append((f"{BASE}/blog/{name[:-5]}",
                         lastmod_for(f"blog/{name}")))

    jobs = []
    manifest = os.path.join(ROOT, "jobs", "manifest.json")
    if os.path.exists(manifest):
        for entry in json.load(open(manifest, encoding="utf-8"))["pages"]:
            jobs.append((BASE + entry["url"], entry.get("lastmod")))

    write("sitemap-pages.xml", urlset(pages))
    write("sitemap-blog.xml", urlset(blog))
    write("sitemap-jobs.xml", urlset(jobs))

    def newest(entries):
        vals = [lm for _, lm in entries if lm]
        return max(vals) if vals else None

    index_entries = [
        ("sitemap-pages.xml", newest(pages)),
        ("sitemap-blog.xml", newest(blog)),
        ("sitemap-jobs.xml", newest(jobs)),
        ("sitemap-images.xml", lastmod_for("sitemap-images.xml")),
    ]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for name, lm in index_entries:
        if lm:
            lines.append(f"  <sitemap><loc>{BASE}/{name}</loc>"
                         f"<lastmod>{lm}</lastmod></sitemap>")
        else:
            lines.append(f"  <sitemap><loc>{BASE}/{name}</loc></sitemap>")
    lines.append("</sitemapindex>")
    index = "\n".join(lines) + "\n"
    write("sitemap-index.xml", index)
    write("sitemap.xml", index)  # mirror: existing GSC submission stays valid

    for name, entries in [("pages", pages), ("blog", blog), ("jobs", jobs)]:
        bad = [u for u, _ in entries if u.endswith(".html")]
        assert not bad, f".html URLs in sitemap-{name}: {bad[:3]}"
    print(f"sitemaps written: pages={len(pages)} blog={len(blog)} "
          f"jobs={len(jobs)} index=4")


if __name__ == "__main__":
    main()
