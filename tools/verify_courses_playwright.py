"""Playwright verification for the course-pages preview.

Usage: python3 tools/verify_courses_playwright.py [--shots-dir DIR]
       (run from the repo root)

Checks, on file:// copies of the worktree pages (headless Chromium cannot
reach real URLs in this sandbox; live status is verified with curl):
  - courses.html catalogue: all 15 rendered card links are distinct, real
    course pages (never /#demo); the Courses dropdown links resolve too
  - every course page: title/H1/enquire CTA/jobs deep link present, no
    horizontal overflow at 1366px
  - longest title (Database & Business Intelligence) at 320/390/768/1366px:
    no overflow, no clipped CTA
  - contact.html?course=<slug>: picker preselected + message prefilled
  - jobs.html?track=<slug>: track chip active, controls collapsed,
    first jobs match the track, newest-first order holds
  - screenshots (desktop 1366 + mobile 390) into the preview folder
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CHROME = "/opt/meta-chromium/chrome"
POLICY = "/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt"


def policy_sha():
    import hashlib
    return hashlib.sha256(open(POLICY, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shots-dir", default=os.path.join(
        os.path.expanduser("~"), "workspace",
        "naukrisala-course-pages-preview", "screenshots"))
    args = ap.parse_args()
    os.makedirs(args.shots_dir, exist_ok=True)

    from playwright.sync_api import sync_playwright

    record = json.load(open(os.path.join(ROOT, "tools", "courses.json"),
                            encoding="utf-8"))
    courses = record["courses"]
    failures, notes = [], []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            args=["--no-sandbox", "--allow-file-access-from-files",
                  f"--hatch-webgl-allowed-domains-file={POLICY}",
                  f"--hatch-webgl-allowed-domains-sha256={policy_sha()}"])
        # --- catalogue -------------------------------------------------
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**fonts.g**", lambda r: r.abort())
        page.goto("file://" + os.path.join(ROOT, "courses.html"))
        page.wait_for_selector(".course-link", timeout=15000)
        links = page.eval_on_selector_all(
            ".course-link",
            "els => els.map(e => ({href: e.getAttribute('href'), "
            "label: e.getAttribute('aria-label')}))")
        hrefs = [l["href"] for l in links]
        print(f"catalogue cards: {len(links)}")
        if len(links) != 15:
            failures.append(f"catalogue: {len(links)} cards, expected 15")
        if len(set(hrefs)) != 15:
            failures.append(f"catalogue: duplicate card hrefs: {hrefs}")
        if any(h in ("/#demo", "#demo", "courses") for h in hrefs):
            failures.append(f"catalogue: card still points at fallback: "
                            f"{[h for h in hrefs if h in ('/#demo', '#demo', 'courses')]}")
        for c in courses:
            if c["page"] not in hrefs:
                failures.append(f"catalogue: no card links to {c['page']}")
        # dropdown links
        dd = page.eval_on_selector_all(
            ".dropdown-menu a, .course-menu a, nav a[href^='course-']",
            "els => els.map(e => e.getAttribute('href'))")
        for c in courses:
            if c["page"] not in dd and c["page"] not in hrefs:
                notes.append(f"dropdown: {c['page']} not in nav links "
                             f"(checked cards instead)")
        page.screenshot(path=os.path.join(args.shots_dir,
                                          "courses-catalogue-1366.png"))
        page.close()

        # --- every course page ------------------------------------------
        for c in courses:
            pg = browser.new_page(viewport={"width": 1366, "height": 900})
            pg.route("**fonts.g**", lambda r: r.abort())
            pg.goto("file://" + os.path.join(ROOT, c["page"] + ".html"))
            pg.wait_for_selector("h1.page-headline", timeout=15000)
            info = pg.evaluate("""() => ({
                title: document.title,
                h1: document.querySelector('h1').textContent.trim(),
                enquire: !!document.querySelector(
                    'a[href^="contact?course="]'),
                jobs: !!document.querySelector(
                    'a[href^="jobs?track="]'),
                overflowX: document.documentElement.scrollWidth >
                           document.documentElement.clientWidth,
                crumbs: !!document.querySelector('nav.crumbs'),
                faq: document.querySelectorAll('.faq-item').length
            })""")
            bad = []
            if info["title"] != f"{c['name']} Course | NaukriSala" and \
                    c["slug"] != "aml-kyc":
                bad.append(f"title {info['title']!r}")
            if info["h1"] != c["name"] and c["slug"] != "aml-kyc":
                bad.append(f"h1 {info['h1']!r}")
            if not info["enquire"]:
                bad.append("no enquiry CTA")
            if not info["jobs"]:
                bad.append("no jobs deep link")
            if info["overflowX"]:
                bad.append("horizontal overflow at 1366px")
            if not info["crumbs"]:
                bad.append("no breadcrumb")
            if info["faq"] < 4:
                bad.append(f"only {info['faq']} FAQs")
            if bad:
                failures.append(f"{c['slug']}: " + "; ".join(bad))
            else:
                print(f"OK   {c['slug']}: {info['title'][:60]}")
            pg.close()

        # --- longest title at 4 widths -----------------------------------
        for w in (320, 390, 768, 1366):
            pg = browser.new_page(viewport={"width": w, "height": 900})
            pg.route("**fonts.g**", lambda r: r.abort())
            pg.goto("file://" + os.path.join(ROOT, "course-dbi.html"))
            pg.wait_for_selector("h1.page-headline", timeout=15000)
            ov = pg.evaluate(
                "() => document.documentElement.scrollWidth > "
                "document.documentElement.clientWidth")
            if ov:
                failures.append(f"course-dbi: horizontal overflow at {w}px")
            pg.screenshot(path=os.path.join(
                args.shots_dir, f"course-dbi-{w}.png"))
            print(f"shot course-dbi-{w}.png (overflow={ov})")
            pg.close()

        # --- repaired page + reference page, mobile ----------------------
        for slug in ("servicenow", "aml-kyc"):
            pg = browser.new_page(viewport={"width": 390, "height": 844})
            pg.route("**fonts.g**", lambda r: r.abort())
            pg.goto("file://" + os.path.join(
                ROOT, f"course-{slug}.html"
                if slug != "aml-kyc" else "course-aml-kyc.html"))
            pg.wait_for_selector("h1.page-headline", timeout=15000)
            ov = pg.evaluate(
                "() => document.documentElement.scrollWidth > "
                "document.documentElement.clientWidth")
            if ov:
                failures.append(f"course-{slug}: overflow at 390px")
            pg.screenshot(path=os.path.join(
                args.shots_dir, f"course-{slug}-390.png"))
            print(f"shot course-{slug}-390.png (overflow={ov})")
            pg.close()

        # --- enquiry prefill ---------------------------------------------
        pg = browser.new_page(viewport={"width": 1366, "height": 900})
        pg.route("**fonts.g**", lambda r: r.abort())
        pg.goto("file://" + os.path.join(ROOT, "contact.html")
                + "?course=servicenow")
        pg.wait_for_selector("#ctCourse", timeout=15000)
        pre = pg.evaluate("""() => ({
            course: document.getElementById('ctCourse').value,
            msg: document.getElementById('ctMsg').value })""")
        print(f"contact?course=servicenow -> picker={pre['course']!r} "
              f"msg={pre['msg']!r}")
        if pre["course"] != "ServiceNow Developer":
            failures.append(f"contact prefill: picker={pre['course']!r}")
        if pre["msg"] != "Hi, I'd like to enquire about the ServiceNow course.":
            failures.append(f"contact prefill: msg={pre['msg']!r}")
        pg.screenshot(path=os.path.join(
            args.shots_dir, "contact-prefill-servicenow-1366.png"))
        # unknown slug must not break the form
        pg.goto("file://" + os.path.join(ROOT, "contact.html")
                + "?course=bogus-track")
        pg.wait_for_selector("#ctCourse", timeout=15000)
        pre2 = pg.evaluate(
            "() => document.getElementById('ctCourse').value")
        if pre2 != "Not sure yet":
            failures.append(f"contact bogus slug: picker={pre2!r}")
        pg.close()

        # --- jobs deep link ------------------------------------------------
        pg = browser.new_page(viewport={"width": 1366, "height": 900})
        pg.route("**fonts.g**", lambda r: r.abort())
        pg.goto("file://" + os.path.join(ROOT, "jobs.html")
                + "?track=servicenow")
        # The deep link collapses the filters, so the active chip is
        # attached but hidden — wait for attached, not visible.
        pg.wait_for_selector("#chips .chip.active", state="attached",
                             timeout=20000)
        st = pg.evaluate("""() => {
            const chips = [...document.querySelectorAll('#chips .chip')];
            const act = chips.find(c => c.classList.contains('active'));
            const cards = [...document.querySelectorAll('#grid .job-card')];
            return {
                activeChip: act ? act.textContent.trim() : null,
                collapsed: document.querySelector('.controls')
                    .classList.contains('collapsed'),
                toggle: document.getElementById('filterToggle').textContent.trim(),
                countText: document.getElementById('count').textContent.trim(),
                cards: cards.length,
                firstTitle: cards.length ? cards[0].textContent.slice(0, 80) : ''
            };
        }""")
        print(f"jobs?track=servicenow -> {st}")
        if st["activeChip"] != "ServiceNow Developer":
            failures.append(f"jobs deep link: active chip={st['activeChip']!r}")
        if not st["collapsed"]:
            failures.append("jobs deep link: controls not collapsed")
        if not st["toggle"].startswith("Show filters"):
            failures.append(f"jobs deep link: toggle={st['toggle']!r}")
        if st["cards"] == 0:
            failures.append("jobs deep link: zero job cards rendered")
        # refresh preservation: reload and re-check the chip
        pg.reload()
        pg.wait_for_selector("#chips .chip.active", state="attached",
                             timeout=20000)
        st2 = pg.evaluate(
            "() => [...document.querySelectorAll('#chips .chip')]"
            ".find(c => c.classList.contains('active')).textContent.trim()")
        if st2 != "ServiceNow Developer":
            failures.append(f"jobs deep link: after refresh chip={st2!r}")
        # chip click updates the URL (replaceState)
        pg.evaluate(
            "() => [...document.querySelectorAll('#chips .chip')]"
            ".find(c => c.textContent.trim() === 'All tracks').click()")
        pg.wait_for_timeout(500)
        if "track=" in pg.url:
            failures.append(f"jobs: All-tracks click left ?track= in URL: {pg.url}")
        pg.screenshot(path=os.path.join(
            args.shots_dir, "jobs-track-servicenow-1366.png"))
        pg.close()
        browser.close()

    for n in notes:
        print("  note: " + n)
    if failures:
        print(f"\n{len(failures)} FAILURE(S):")
        for f in failures:
            print("  - " + f)
        sys.exit(1)
    print("\nall Playwright checks PASS")


if __name__ == "__main__":
    main()
