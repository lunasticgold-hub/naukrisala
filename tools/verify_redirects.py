#!/usr/bin/env python3
"""Verify Phase 1 canonical redirects with curl.

For every HTML page in the repo, request the .html URL on the live site and
check it 301-redirects in one hop to the clean URL. Also checks http and www
variants of each clean URL unless --html-only is given. Prints one TSV line
per check (result, url, status, location, expected) and a summary.
Exit code 0 only if every check passes.
"""
import argparse
import glob
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def page_paths():
    files = (
        glob.glob(os.path.join(ROOT, "*.html"))
        + glob.glob(os.path.join(ROOT, "blog", "*.html"))
        + glob.glob(os.path.join(ROOT, "authors", "*.html"))
        + glob.glob(os.path.join(ROOT, "checkout", "*.html"))
        + glob.glob(os.path.join(ROOT, "jobs", "*.html"))
        + glob.glob(os.path.join(ROOT, "jobs", "aml-kyc", "*.html"))
        + glob.glob(os.path.join(ROOT, "tools-pages", "*.html"))
    )
    paths = []
    for f in sorted(files):
        rel = os.path.relpath(f, ROOT).replace(os.sep, "/")
        if rel == "404.html":
            continue
        paths.append("/" + rel)
    return paths


def clean(path):
    if path == "/index.html":
        return "/"
    if path.endswith("/index.html"):
        return path[: -len("index.html")]
    return path[: -len(".html")]


def head(url):
    try:
        out = subprocess.run(
            ["curl", "-sI", "--max-redirs", "0", "--connect-timeout", "10",
             "--max-time", "20", url],
            capture_output=True, text=True, timeout=30,
        ).stdout
    except Exception as exc:  # curl missing/timeout
        return "ERROR", str(exc)
    status, location = "ERROR", ""
    for line in out.splitlines():
        if line.startswith("HTTP/"):
            parts = line.split()
            if len(parts) > 1:
                status = parts[1]
        elif line.lower().startswith("location:"):
            location = line.split(":", 1)[1].strip()
    return status, location


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="naukrisala.in")
    ap.add_argument("--html-only", action="store_true",
                    help="only check https .html URLs, skip http/www variants")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    checks = []
    for path in page_paths():
        expected = f"https://{args.host}{clean(path)}"
        checks.append((f"https://{args.host}{path}", expected))
        if not args.html_only:
            checks.append((f"http://{args.host}{clean(path)}", expected))
            checks.append((f"https://www.{args.host}{clean(path)}", expected))
    if args.limit:
        checks = checks[: args.limit]

    passed = failed = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda c: head(c[0]), checks))
    for (url, expected), (status, location) in zip(checks, results):
        ok = status == "301" and location == expected
        if ok:
            passed += 1
        else:
            failed += 1
        print(f"{'PASS' if ok else 'FAIL'}\t{url}\t{status}\t{location or '-'}\t{expected}")
    print(f"# total={passed + failed} pass={passed} fail={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
