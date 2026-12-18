#!/usr/bin/env python3
"""Fail if a "(do not use)" feed marker survives into published output.

Audit fix #1 (18 Dec 2026): Deutsche Bank Workday postings carried
"(do not use) Mumbai..." locations and "do-not-use-..." apply URLs
onto the live board. normalize_jobs.py now strips them before
counting/rendering and tools/validate_jobs.py gates the data; this
check is the last line of defence over the rendered artefacts
themselves: jobs.json, the jobs page (static board cards), the
homepage, and every generated static job/city page.

privacy.html is deliberately NOT scanned: "we do not use it for
advertising" is legitimate policy prose, not feed text.

Usage: python3 tools/check_no_do_not_use.py [site-root]
Exit 0 = clean. Exit 1 = list every file that still contains the marker.
"""
import glob
import os
import re
import sys

DO_NOT_USE_RE = re.compile(r"do[\s\-_]*not[\s\-_]*use", re.I)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    targets = [os.path.join(root, "jobs.json"),
               os.path.join(root, "jobs.html"),
               os.path.join(root, "index.html")]
    targets += sorted(glob.glob(os.path.join(root, "jobs", "*.html")))
    targets += sorted(glob.glob(os.path.join(root, "jobs", "aml-kyc", "*.html")))
    bad = []
    for path in targets:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        hits = len(DO_NOT_USE_RE.findall(text))
        if hits:
            bad.append((os.path.relpath(path, root), hits))
    if bad:
        print(f"FAILED: '(do not use)' marker in {len(bad)} published file(s):")
        for rel, hits in bad[:20]:
            print(f"  - {rel}: {hits} occurrence(s)")
        if len(bad) > 20:
            print(f"  ... and {len(bad) - 20} more")
        return 1
    print(f"OK — no '(do not use)' marker in {len(targets)} published files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
