#!/usr/bin/env python3
"""Negative test for the publication gate (remediation, 30 Nov 2026).

Proves that an inconsistent generated static page CANNOT be published:
it copies the gate's inputs to a temp dir and runs tools/check_counts.py
there (the checker itself runs tools/sync_job_counts.py --check).

  1. Control: the clean copy must PASS.
  2. Stale hard-coded count: a 7,293 fallback injected into the temp
     index.html must FAIL, and the failure must name the stale figure.
  3. Tampered companies figure: 1,918 -> 1,900 in the temp index.html
     must FAIL via the companies assertion.
  4. Tampered employer-strip count (M2 fix, 1 Dec 2026): one strip
     "<small>N openings</small>" changed in both marquee groups must FAIL
     via the strip assertion, naming the employer.

Exit 0 = the gate behaves as specified. Exit 1 = the gate is broken.
Nothing is written to the repo; all work happens in a temp dir.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [
    "jobs.json", "board-counts.json", "index.html", "track-record.html", "placements.js",
    "jobs.html", "courses.html", "how-it-works.html", "course-aml-kyc.html",
    "course-data-science-ai.html", "course-full-stack-python.html",
    "course-servicenow.html", "course-stom.html",
    "course-data-analyst.html", "course-dbi.html", "course-dotnet.html",
    "course-ib-operations.html", "course-java-fullstack.html",
    "course-power-bi.html", "course-qa-testing.html", "course-sap-fico.html",
    "course-web-development.html", "course-workday.html",
    "skill-gap.html", "naukrisala-vs-career-cracker.html", "script.js",
    "assets/logos/manifest.json",  # board-card generator input (M1 fix)
]
TOOLS = ["tools/check_counts.py", "tools/sync_job_counts.py",
         "tools/employer_strip.json"]  # strip definition (M2 fix)


def build_copy(tmp):
    for rel in FILES:
        dest = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(os.path.join(ROOT, rel), dest)
    os.makedirs(os.path.join(tmp, "tools"), exist_ok=True)
    for rel in TOOLS:
        shutil.copy(os.path.join(ROOT, rel), os.path.join(tmp, rel))
    # sync_job_counts reads real logo pixel dimensions for the employer
    # strip <img> width/height; without the files the rebuilt strip
    # differs from index.html and the control copy false-fails.
    shutil.copytree(os.path.join(ROOT, "assets", "logos"),
                    os.path.join(tmp, "assets", "logos"), dirs_exist_ok=True)


def run_gate(tmp):
    r = subprocess.run([sys.executable, "tools/check_counts.py"],
                       cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="ns-gate-test-") as tmp:
        # 1. control: clean copy passes
        build_copy(tmp)
        rc, out = run_gate(tmp)
        if rc != 0:
            failures.append(f"control copy FAILED the gate (expected pass):\n{out}")
        else:
            print("control: clean copy passes the gate")

        # 2. stale hard-coded count must fail. The current total is read
        #    from the page itself (it moves every morning: 7,816 on 29 Nov,
        #    7,839 on 30 Nov), then replaced with the stale 7,293 figure.
        build_copy(tmp)
        p = os.path.join(tmp, "index.html")
        text = open(p, encoding="utf-8").read()
        m = re.search(r"<span data-live-total>([\d,]+)</span>", text)
        assert m, "no data-live-total span in index.html"
        open(p, "w", encoding="utf-8").write(
            text.replace(m.group(0),
                         "<span data-live-total>7,293</span>", 1))
        rc, out = run_gate(tmp)
        if rc == 0:
            failures.append("STALE COUNT NOT CAUGHT: gate passed with a 7,293 fallback")
        elif "7,293" not in out:
            failures.append(f"stale-count failure does not name the figure:\n{out}")
        else:
            print("stale count: gate fails and names 7,293")

        # 3. tampered companies figure must fail (same treatment: read the
        #    live figure first — 1,918 on 29 Nov, 1,920 on 30 Nov).
        build_copy(tmp)
        p = os.path.join(tmp, "index.html")
        text = open(p, encoding="utf-8").read()
        m = re.search(r"<h3>([\d,]+) companies represented</h3>", text)
        assert m, "no companies figure in index.html"
        tampered = int(m.group(1).replace(",", "")) - 18
        open(p, "w", encoding="utf-8").write(
            text.replace(m.group(0),
                         f"<h3>{tampered:,} companies represented</h3>", 1))
        rc, out = run_gate(tmp)
        if rc == 0:
            failures.append("TAMPERED COMPANIES FIGURE NOT CAUGHT: gate passed "
                            f"with {tampered:,}")
        elif f"{tampered:,}" not in out and m.group(1) not in out:
            failures.append(f"companies failure does not name the figure:\n{out}")
        else:
            print(f"companies figure: gate fails on a tampered {tampered:,}")

        # 4. tampered employer-strip count must fail (M2). Tamper Genpact's
        #    count in BOTH marquee groups, the way a stale sync would leave
        #    it; the gate must name the employer.
        build_copy(tmp)
        p = os.path.join(tmp, "index.html")
        text = open(p, encoding="utf-8").read()
        m = re.search(r'data-emp="Genpact".*?<small>([\d,]+) openings</small>',
                      text, re.S)
        assert m, "no Genpact strip item in index.html"
        tampered_n = int(m.group(1).replace(",", "")) - 1
        open(p, "w", encoding="utf-8").write(
            text.replace(f"<small>{m.group(1)} openings</small>",
                         f"<small>{tampered_n} openings</small>"))
        rc, out = run_gate(tmp)
        if rc == 0:
            failures.append("TAMPERED STRIP COUNT NOT CAUGHT: gate passed "
                            f"with Genpact at {tampered_n}")
        elif "Genpact" not in out:
            failures.append(f"strip failure does not name the employer:\n{out}")
        else:
            print(f"strip count: gate fails on a tampered Genpact {tampered_n}")

    if failures:
        print("FAILED:")
        for f in failures:
            print(" -", f)
        return 1
    print("OK — publication gate blocks stale/tampered counts (negative test passed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
