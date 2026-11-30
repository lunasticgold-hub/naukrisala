#!/usr/bin/env python3
"""Copy the generator's fresh blog output over the .html twins.

The generator (tools/generate_blog.py) writes the extensionless blog/<slug>
files only. The live pages are the .html twins, which also carry a JSON-LD
block injected by jsonld_gen.py (the generator does not emit JSON-LD). This
script copies each extensionless file over its twin, PRESERVING the twin's
existing NS-JSONLD block (re-inserted before </head>). Run after
generate_blog.py, before apply_related.py and jsonld_gen.py — jsonld_gen.py
refreshes the block afterwards anyway, so a missing block is not fatal,
but preserving it keeps a partial pipeline run from stripping schema.

The old surgical version of this script asserted the previous template's
markup (e.g. a <h3> holding the body's H2 text) and would fail on any
template change. It is replaced by this plain copy.

Usage: python3 tools/sync_blog_twins.py [--only slug1,slug2]   (from the repo root)
"""
import argparse
import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = "<!-- NS-JSONLD-START -->"
END = "<!-- NS-JSONLD-END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)


def load_slugs():
    out = subprocess.run(
        ["node", "-e",
         "const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
         ".replace('const NS_POSTS','NS_POSTS');eval(src);"
         "console.log(JSON.stringify(NS_POSTS.map(p=>p.slug)))"],
        capture_output=True, text=True, check=True, cwd=ROOT)
    return json.loads(out.stdout)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default="",
                    help="comma-separated slugs to sync (default: all)")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    slugs = load_slugs()
    if only:
        missing = only - set(slugs)
        assert not missing, f"--only slug(s) not in posts.js: {missing}"
        slugs = [s for s in slugs if s in only]
    changed = 0
    for slug in sorted(slugs):
        gen = os.path.join(ROOT, "blog", slug)
        twin = gen + ".html"
        assert os.path.exists(gen), f"generated file missing: blog/{slug}"
        assert os.path.exists(twin), f"twin missing: blog/{slug}.html"
        g = open(gen, encoding="utf-8").read()
        t = open(twin, encoding="utf-8").read()
        m = BLOCK_RE.search(t)
        if m:
            assert "</head>" in g, f"no </head> in generated blog/{slug}"
            g = g.replace("</head>", m.group(0) + "\n</head>", 1)
        if g != t:
            open(twin, "w", encoding="utf-8").write(g)
            changed += 1
    print(f"twins synced: {changed} changed, {len(slugs) - changed} already in sync")


if __name__ == "__main__":
    main()
