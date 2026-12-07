#!/usr/bin/env python3
"""Playwright render check for the redesigned homepage (file://).

Usage: ~/workspace/pw-venv/bin/python tools/verify_homepage.py [--widths 320,390,768,1366,1920]
Writes screenshots + a JSON report to
~/workspace/goals/placement-academy-launch/hidden_files/homepage-redesign/
"""
import json
import os
import sys

PAGE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "index.html"))
OUT = os.path.expanduser(
    "~/workspace/goals/placement-academy-launch/hidden_files/homepage-redesign")
URL = "file://" + PAGE

WIDTHS = [int(w) for w in (sys.argv[1].split("=")[1].split(",")
                            if len(sys.argv) > 1 and sys.argv[1].startswith("--widths=")
                            else [320, 390, 768, 1366, 1920])]


def main():
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    report = {"page": URL, "widths": {}}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="/opt/meta-chromium/chrome",
            args=["--no-sandbox", "--allow-file-access-from-files",
                  "--hatch-webgl-allowed-domains-file=/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt",
                  "--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6"])
        for w in WIDTHS:
            ctx = browser.new_context(viewport={"width": w, "height": 900},
                                      device_scale_factor=1)
            page = ctx.new_page()
            # Abort font downloads so file:// pages settle fast.
            page.route("**fonts.g**", lambda route: route.abort())
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(URL, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(1200)
            info = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              const qa = s => Array.from(document.querySelectorAll(s));
              return {
                scrollW: document.documentElement.scrollWidth,
                innerW: window.innerWidth,
                h1: (q('h1') || {}).innerText || null,
                h1Count: qa('h1').length,
                countdown: (q('#batchCountdown') || {}).innerText || null,
                countdownNumHidden: (q('#batchCountdownNum') || {}).hidden,
                heroForm: !!q('#heroDemoForm'),
                closingForm: !!q('#closingDemoForm'),
                offerHidden: (q('#offer-letters') || {}).hidden,
                navLinks: qa('#navLinks a').map(a => a.textContent.trim()),
                roleCards: qa('.role-card').length,
                flagshipCards: qa('#courses-home .course').length,
                faqItems: qa('#faq .faq-item').length,
                toolCards: qa('#ai-tools .ait-card').length,
                barRowLinks: qa('a.bar-row').length,
                srcList: !!q('.src-list'),
                liveTotal: (q('[data-live-total]') || {}).textContent,
                liveAml: (q('[data-live-aml]') || {}).textContent,
                countedDate: (q('[data-counted-date]') || {}).textContent,
              };
            }""")
            info["consoleErrors"] = errors
            info["overflow"] = info["scrollW"] > info["innerW"]
            shot = os.path.join(OUT, f"homepage-{w}.png")
            page.screenshot(path=shot, full_page=False)
            report["widths"][w] = info
            print(f"{w}px: overflow={info['overflow']} scrollW={info['scrollW']} "
                  f"h1={info['h1Count']} countdown={info['countdown']!r} "
                  f"errors={len(errors)}")
            ctx.close()
        browser.close()
    with open(os.path.join(OUT, "playwright-report.json"), "w") as f:
        json.dump(report, f, indent=2)
    print("report:", os.path.join(OUT, "playwright-report.json"))


if __name__ == "__main__":
    main()
