#!/usr/bin/env python3
"""Guard for homepage number strips: every number must render the SAME size.

Regression guard for the 8 Dec 2026 proof-strip bug: the two live counts
(9,366 / 1,549) rendered at 13px label size while the three static stats
rendered at the big clamp size. Root cause was a DESCENDANT selector
(`.proof .pstat span` in styles.css) that also matched the nested
`<span data-live-...>` inside each `<strong>`. The same pattern also shrank
the live numbers in the edge-stats strip (`.edge-stats span`) and the
edge-proof strip (`.edge-proof span`), so this guard covers all three.

Checks:
  Static:
    1. index.html proof-grid has exactly 5 .pstat blocks; each has exactly
       one <strong> number and one direct-child label span; the two live
       numbers sit in spans with data-live-total / data-live-aml inside
       their <strong>.
    2. No descendant label rule (`.proof .pstat span`, `.edge-stats span`,
       `.edge-proof span`) survives in styles.css / home.css -- labels are
       styled with child selectors only (`.pstat>span`, `.edge-stats>div>span`,
       `.edge-proof>div>span`).
    3. The number font-size is defined in exactly one place per strip, and
       a belt-and-braces inherit rule protects the nested number span.
    4. Every .pstat label in every HTML file is a direct child of .pstat
       (so the child selector covers track-record.html too).
  Rendered (Playwright, file://):
    5. Computed font-size AND color of all five `.pstat strong` elements
       are equal, and the two inner number spans match their <strong>,
       at 1366px and at 390px. Same equality for `.edge-stats b` /
       inner span and `.edge-proof b` / inner spans. Proof labels stay 13px.
    6. No horizontal overflow at either width.

Usage: ~/workspace/pw-venv/bin/python tools/check_proof_stats.py
Exit 0 = all pass. Exit 1 = list every failure.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILURES = []

OUT = os.path.expanduser(
    "~/workspace/goals/placement-academy-launch/hidden_files/homepage-redesign")


def fail(msg):
    FAILURES.append(msg)
    print("FAIL:", msg)


def css_text(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def rule_decls(css, selector):
    """Declarations of the rule whose selector list contains exactly `selector`."""
    found = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        selectors = [s.strip() for s in m.group(1).split(",")]
        if selector in selectors:
            found.append(m.group(2))
    return found


def check_static():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
        html = f.read()
    styles = css_text("styles.css")
    home = css_text("home.css")

    # 1. Proof-grid structure in index.html.
    pst = re.findall(r'<div class="pstat">(.*?)</div>', html, flags=re.S)
    if len(pst) != 5:
        fail(f"index.html proof-grid: expected 5 .pstat blocks, found {len(pst)}")
    for i, block in enumerate(pst):
        strongs = re.findall(r"<strong>(.*?)</strong>", block, flags=re.S)
        labels = re.findall(r"</strong>\s*<span>(.*?)</span>", block, flags=re.S)
        if len(strongs) != 1:
            fail(f"pstat {i}: expected exactly 1 <strong>, found {len(strongs)}")
        if len(labels) != 1:
            fail(f"pstat {i}: expected exactly 1 direct-child label span, "
                 f"found {len(labels)}")
    if '<strong><span data-live-total>' not in html:
        fail("live total is not <strong><span data-live-total> in index.html")
    if '<strong><span data-live-aml>' not in html:
        fail("live AML is not <strong><span data-live-aml> in index.html")

    # 2. No descendant label rule may survive (child selector only).
    for fname, css in (("styles.css", styles), ("home.css", home)):
        for bad in (r"\.proof\s+\.pstat\s+span",
                    r"\.edge-stats\s+span",
                    r"\.edge-proof\s+span"):
            if re.search(bad, css):
                fail(f"{fname}: descendant label rule '{bad}' still present -- "
                     f"use a child selector so nested number spans are not shrunk")

    # 3. Number size defined in exactly one place per strip + inherit guard.
    # (The size lives in styles.css for .proof but the guard rule lives in
    # home.css, which loads after it -- so guards are checked against the
    # combined stylesheets.)
    all_css = styles + "\n" + home
    for fname, css, num_sel, guard_sel in (
            ("styles.css", styles, ".proof .pstat strong",
             ".proof .pstat strong span"),
            ("home.css", home, ".edge-stats b", ".edge-stats b span"),
            ("home.css", home, ".edge-proof b", ".edge-proof b span")):
        sized = [d for d in rule_decls(css, num_sel) if "font-size" in d]
        if len(sized) != 1:
            fail(f"{fname}: number size for '{num_sel}' defined in "
                 f"{len(sized)} places, expected exactly 1")
        guards = [d for d in rule_decls(all_css, guard_sel)
                  if "font-size:inherit" in d.replace(" ", "")]
        if not guards:
            fail(f"missing belt-and-braces rule '{guard_sel} "
                 f"{{font-size:inherit;...}}'")
    label_rules = rule_decls(styles, ".proof .pstat>span")
    if not any("font-size:13px" in d.replace(" ", "") for d in label_rules):
        fail("styles.css: proof label rule '.proof .pstat>span' must keep "
             "font-size:13px")

    # 4. Every .pstat label site-wide is a direct child of .pstat.
    for fname in ("index.html", "track-record.html"):
        with open(os.path.join(ROOT, fname), encoding="utf-8") as f:
            page = f.read()
        for block in re.findall(r'<div class="pstat">(.*?)</div>', page, flags=re.S):
            if not re.search(r"</strong>\s*<span>", block):
                fail(f"{fname}: a .pstat label is not a direct child of .pstat")


def check_rendered():
    from playwright.sync_api import sync_playwright

    os.makedirs(OUT, exist_ok=True)
    url = "file://" + os.path.join(ROOT, "index.html")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path="/opt/meta-chromium/chrome",
            args=["--no-sandbox", "--allow-file-access-from-files",
                  "--hatch-webgl-allowed-domains-file=/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt",
                  "--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6"])
        for w in (1366, 390):
            ctx = browser.new_context(viewport={"width": w, "height": 900})
            page = ctx.new_page()
            page.route("**fonts.g**", lambda route: route.abort())
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(800)
            info = page.evaluate("""() => {
              const cs = el => { const s = getComputedStyle(el);
                return [s.fontSize, s.color]; };
              const q = s => Array.from(document.querySelectorAll(s));
              return {
                scrollW: document.documentElement.scrollWidth,
                innerW: window.innerWidth,
                proofStrong: q('.proof .pstat strong').map(cs),
                proofInner: q('.proof .pstat strong span').map(cs),
                proofLabel: q('.proof .pstat>span').map(cs),
                edgeStatsB: q('.edge-stats b').map(cs),
                edgeStatsInner: q('.edge-stats b span').map(cs),
                edgeProofB: q('.edge-proof b').map(cs),
                edgeProofInner: q('.edge-proof b span').map(cs),
              };}""")
            page.screenshot(path=os.path.join(OUT, f"proof-stats-{w}.png"))
            if errors:
                fail(f"{w}px: page errors: {errors}")
            if info["scrollW"] > info["innerW"]:
                fail(f"{w}px: horizontal overflow "
                     f"(scrollWidth {info['scrollW']} > {info['innerW']})")
            groups = [
                ("proof .pstat strong", info["proofStrong"]),
                ("proof .pstat strong span", info["proofInner"]),
                ("edge-stats b", info["edgeStatsB"]),
                ("edge-stats b span", info["edgeStatsInner"]),
                ("edge-proof b", info["edgeProofB"]),
                ("edge-proof b span", info["edgeProofInner"]),
            ]
            for name, vals in groups:
                if not vals:
                    fail(f"{w}px: no elements matched '{name}'")
                    continue
                if len(set(map(tuple, vals))) != 1:
                    fail(f"{w}px: '{name}' not all equal size/color: {vals}")
            # Number spans must match their parent number element exactly.
            for parent, child in (
                    (info["proofStrong"], info["proofInner"]),
                    (info["edgeStatsB"], info["edgeStatsInner"]),
                    (info["edgeProofB"], info["edgeProofInner"])):
                if parent and child and set(map(tuple, parent)) != set(map(tuple, child)):
                    fail(f"{w}px: nested number span differs from its parent: "
                         f"parent={parent} child={child}")
            # Proof labels stay 13px.
            if any(v[0] != "13px" for v in info["proofLabel"]):
                fail(f"{w}px: proof labels not all 13px: {info['proofLabel']}")
            ctx.close()
        browser.close()


def main():
    check_static()
    check_rendered()
    if FAILURES:
        print(f"\ncheck_proof_stats: {len(FAILURES)} failure(s)")
        sys.exit(1)
    print("check_proof_stats: PASS -- all five proof numbers equal size "
          "(strong + nested live spans), edge-stats and edge-proof numbers "
          "equal too, labels unchanged at 13px, no overflow (1366px + 390px)")


if __name__ == "__main__":
    main()
