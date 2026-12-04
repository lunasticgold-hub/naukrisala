#!/usr/bin/env python3
"""Editorial guard: fail on any em dash in NaukriSala-authored public copy.

Scans the generated HTML pages (including the blog listing, the author
page and every blog twin), the placement data, the blog/course sources
and the shared scripts for the literal U+2014 character and its encoded
forms (&mdash;, &#8212;, &#x2014;, \\u2014), and fails if one is found.
HTML/JS comments are internal notes, not public copy, so they are masked
out before scanning. Generator scripts (.py) are not scanned: their
output is the generated HTML, which is scanned, and their own dashes are
comments, docstrings or load-bearing form values.

Three dashes are deliberately allowed (not punctuation):
  * the jobs-board avatar fallback and the checkout course placeholder
    (a dash shown while no value is picked yet);
  * the STOM counselling-form option VALUE, which must match the Google
    Form's accepted value exactly (its visible label uses a colon).

Usage: python3 tools/check_no_em_dash.py [--root DIR]
Exit 0 = clean, 1 = em dash found (lists file + context for each).
"""
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv \
    else Path(__file__).resolve().parent.parent

DASH_RE = re.compile(r"\u2014|&mdash;|&#8212;|&#x2014;|\\u2014")

# Never scanned: imported employer/board data, archives, the admin panel,
# internal docs and tooling, and the extensionless blog byproducts (the
# .html twins are the live pages; the extensionless files are not deployed).
SKIP_FILES = {
    "jobs.json", "browser_boards.json", "jobs_expired_archive.json",
    "enterprise_boards.json", "admin.js", "admin.html",
}
SKIP_PREFIXES = ("tools/counselling-apps-script/", "supabase/")
SKIP_DIRS = {".git", "__pycache__", "node_modules"}

# Deliberate non-copy dashes (see the module docstring).
ALLOWED = (
    "return '—'",                                # jobs.html avatar fallback
    '<span class="v" id="coCourseName">—</span>',  # checkout placeholder
    'value="STOM — Service Transition &amp; Ops"',  # counselling form value
    'value="STOM — Service Transition & Ops"',      # same, unescaped (&)
)


def comment_spans(text, kind):
    """Spans (start, end) of comments to never flag. Mirrors the fixer:
    HTML comments everywhere; inside <script> also /* */ and //
    (string-aware); <style> blocks masked whole. kind 'js' masks JS
    comments across the file; kind 'json' masks nothing."""
    spans = []
    n = len(text)
    if kind == "json":
        return spans
    if kind == "html":
        for m in re.finditer(r"<!--.*?-->", text, re.S):
            spans.append((m.start(), m.end()))
        for m in re.finditer(r"<style[^>]*>.*?</style>", text, re.S):
            spans.append((m.start(), m.end()))
    regions = [(0, n)] if kind == "js" else [
        (m.start(), m.end())
        for m in re.finditer(r"<script[^>]*>.*?</script>", text, re.S)]
    for r0, r1 in regions:
        i = r0
        in_str = None
        while i < r1:
            c = text[i]
            if in_str:
                if c == "\\":
                    i += 2
                    continue
                if c == in_str:
                    in_str = None
                i += 1
                continue
            if c in ("'", '"', "`"):
                in_str = c
                i += 1
                continue
            if text.startswith("//", i):
                j = text.find("\n", i, r1)
                spans.append((i, r1 if j == -1 else j))
                i = r1 if j == -1 else j
                continue
            if text.startswith("/*", i):
                j = text.find("*/", i + 2, r1)
                j = r1 if j == -1 else j + 2
                spans.append((i, j))
                i = j
                continue
            i += 1
    spans.sort()
    merged = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def in_spans(spans, pos):
    for s, e in spans:
        if s <= pos < e:
            return True
        if s > pos:
            return False
    return False


def main():
    problems = []
    checked = 0
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(ROOT))
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if rel in SKIP_FILES or rel.startswith(SKIP_PREFIXES):
            continue
        # Extensionless blog/author byproducts are not deployed.
        if (rel.startswith("blog/") and not rel.endswith(".html")) or \
                rel == "authors/abhigyan-rai":
            continue
        if p.suffix not in (".html", ".js", ".json"):
            continue
        kind = "json" if p.suffix == ".json" else (
            "js" if p.suffix == ".js" else "html")
        text = p.read_text(encoding="utf-8", errors="ignore")
        spans = comment_spans(text, kind)
        for m in DASH_RE.finditer(text):
            if in_spans(spans, m.start()):
                continue
            window = text[max(0, m.start() - 80):m.end() + 80]
            if any(a in window for a in ALLOWED):
                continue
            problems.append((rel, text[max(0, m.start() - 60):
                                       m.end() + 60].replace("\n", " ")))
        checked += 1
    if problems:
        print(f"FAILED: {len(problems)} em dash(es) in public copy "
              f"({checked} files checked)")
        for rel, ctx in problems[:40]:
            print(f"  {rel}: ...{ctx}...")
        return 1
    print(f"OK: no em dash in public copy ({checked} files checked)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
