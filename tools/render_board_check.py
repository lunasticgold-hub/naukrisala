#!/usr/bin/env python3
"""Render check for jobs-board defect M1 (frozen board cards, 30 Nov 2026).

Loads jobs.html from the worktree via file:// with route interception
(jobs.json + logo manifest fulfilled from local files — file:// fetch would
otherwise fail), then proves end to end:
  1. JS on: the #bcJobs board card shows the current fresh top-4 (same
     titles and "New" badges as the static fallback / Python selection),
     i.e. the second script actually runs now that jobsPromise is global.
  2. JS on: the main grid's first page starts with the newest jobs.
  3. JS off: the static fallback cards are the same current top-4.
  4. No page errors in either mode.
  5. Exactly one jobs.json request is issued (no duplicate payload fetch).

Screenshots go to files/blue-migration-shots/m1-fix/.

Usage (from the repo root):
  ~/workspace/pw-venv/bin/python tools/render_board_check.py
Exit 0 = all checks pass. Exit 1 = any failure.
"""
import json
import os
import re
import sys

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SITE, "tools"))
import sync_job_counts as sjc  # noqa: E402

SHOTS = os.path.expanduser(
    "~/workspace/goals/placement-academy-launch/files/"
    "blue-migration-shots/m1-fix")
FAILURES = []


def fail(msg):
    FAILURES.append(msg)
    print(f"FAIL {msg}")


def ok(name):
    print(f"ok   {name}")


def expected_order(jobs):
    """Newest-first by the canonical comparator (mirrors JS)."""
    return sorted(jobs, key=lambda j: (-sjc._posted_ts(j), -sjc._discovered_ts(j),
                                       str(j.get("id") or "")))


def main():
    from playwright.sync_api import sync_playwright

    d = json.load(open(os.path.join(SITE, "jobs.json"), encoding="utf-8"))
    man = json.load(open(os.path.join(SITE, "assets", "logos", "manifest.json"),
                         encoding="utf-8"))
    fresh = sjc.board_fresh_jobs(d["jobs"], man)
    want_titles = [(j.get("title") or "").strip() for j in fresh]
    want_new = [sjc.is_new_static(j.get("posted_at"),
                                   __import__("datetime").date.fromisoformat(d["fetched_at"][:10]))
                for j in fresh]
    want_grid = [(j.get("title") or "").strip() for j in expected_order(d["jobs"])[:5]]
    os.makedirs(SHOTS, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/opt/meta-chromium/chrome",
            args=["--no-sandbox", "--allow-file-access-from-files",
                  "--hatch-webgl-allowed-domains-file=/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt",
                  "--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6"])
        for width, height, js_on in ((1366, 768, True), (390, 844, True),
                                     (1366, 768, False), (390, 844, False)):
            tag = f"{width}-{'js' if js_on else 'nojs'}"
            ctx = browser.new_context(viewport={"width": width, "height": height},
                                      java_script_enabled=js_on)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            jobs_requests = []
            page.route("**/jobs.json*", lambda r: (
                jobs_requests.append(r.request.url),
                r.fulfill(path=os.path.join(SITE, "jobs.json"))))
            page.route("**/manifest.json*",
                       lambda r: r.fulfill(
                           path=os.path.join(SITE, "assets/logos/manifest.json")))
            for pat in ("**fonts.g**", "**googletagmanager**", "**razorpay**",
                        "**google.com/s2/favicons*", "**icons.duckduckgo.com*"):
                page.route(pat, lambda r: r.abort())
            page.goto("file://" + os.path.join(SITE, "jobs.html"))
            page.wait_for_timeout(4000)
            # scroll through so reveal/lazy content renders
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1200)
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(500)
            cards = page.evaluate("""() => Array.from(
                document.querySelectorAll('#bcJobs .bc-job')).map(a => ({
                    title: (a.querySelector('h3,h4') || {}).textContent || '',
                    isNew: !!a.querySelector('.bc-new')}))""")
            got_titles = [re.sub(r"New$", "", c["title"]).strip() for c in cards]
            got_new = [c["isNew"] for c in cards]
            mode = "JS on" if js_on else "JS off (static fallback)"
            if got_titles != want_titles:
                fail(f"{mode} {width}px: board titles {got_titles} != {want_titles}")
            else:
                ok(f"{mode} {width}px: board shows current fresh top-{len(want_titles)}")
            if got_new != want_new:
                fail(f"{mode} {width}px: 'New' badges {got_new} != {want_new}")
            else:
                ok(f"{mode} {width}px: 'New' badges correct {got_new}")
            if errors:
                fail(f"{mode} {width}px: page errors: {errors}")
            else:
                ok(f"{mode} {width}px: no page errors")
            if js_on:
                if len(jobs_requests) != 1:
                    fail(f"JS on {width}px: {len(jobs_requests)} jobs.json requests, want exactly 1")
                else:
                    ok(f"JS on {width}px: exactly one jobs.json request")
                grid = page.evaluate("""() => Array.from(
                    document.querySelectorAll('#grid .job-card h3')).slice(0, 5)
                    .map(h => h.textContent.trim())""")
                if grid != want_grid:
                    fail(f"JS on {width}px: grid top-5 {grid} != {want_grid}")
                else:
                    ok(f"JS on {width}px: main grid starts with the newest jobs")
            page.screenshot(path=os.path.join(SHOTS, f"m1-board-{tag}.png"),
                            full_page=False)
            ctx.close()
        browser.close()

    if FAILURES:
        print(f"\nFAILED ({len(FAILURES)} failures)")
        return 1
    print(f"\nOK — board renders current (screenshots in {SHOTS})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
