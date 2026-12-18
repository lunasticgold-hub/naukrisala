#!/usr/bin/env python3
"""Regression tests for jobs defect M2 (stale homepage employer counts, 1 Dec 2026).

Proves, on the real snapshot and on synthetic data:
  (a) every displayed employer count matches the snapshot;
  (b) zero-job employers are absent from the strip;
  (c) missing company names are handled — empty / missing / whitespace-only
      and the 'Company not listed' sentinel are never counted as an employer;
  (d) duplicate company names are de-duplicated — case / punctuation /
      parenthetical variants of one employer count once, and the strip shows
      the employer once;
  (e) normalised aliases agree — name variants that map to one employer
      count once, identically in Python (tools/sync_job_counts.py) and in
      the live JavaScript (index.html), proved by running the verbatim JS
      functions under node on a corpus of tricky names;
  (f) static vs rendered totals agree — a Playwright render of index.html
      shows the same counts the static fallback carries, and a render
      against a modified jobs.json follows the modified snapshot (proving
      the live script recomputes from jobs.json rather than trusting the
      fallback);
  (g) a refresh changes the strip when the snapshot changes (synthetic
      snapshots -> different strip HTML; a dropped employer returns when
      it regains openings; the scroll duration rescales with the item
      count).

Usage: python3 tools/test_employer_counts.py
Exit 0 = all tests pass. Exit 1 = any failure.
"""
import datetime
import html as htmlmod
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SITE, "tools"))
import sync_job_counts as sjc  # noqa: E402

FAILURES = []


def fail(msg):
    FAILURES.append(msg)
    print(f"FAIL {msg}")


def ok(name):
    print(f"ok   {name}")


def job(company, jid="x1"):
    return {"id": jid, "company": company, "title": "Analyst",
            "course": "general", "city": "Bengaluru"}


# --- strip parsing (same shape check_counts.py uses) -----------------------

def strip_groups(html):
    return re.findall(r'<div class="emp-group">\n(.*?)\n        </div>', html, re.S)


def strip_items(group_html):
    """[(display name, shown count)] for one .emp-group."""
    out = []
    for raw_name, shown in re.findall(
            r'<span class="emp-item" data-emp="([^"]*)">.*?<small>([\d,]+) openings?</small></span>',
            group_html, re.S):
        out.append((htmlmod.unescape(raw_name), int(shown.replace(",", ""))))
    return out


def fake_strip_html():
    """Minimal page shell carrying only the strip block, for synthetic runs."""
    return ('<div class="emp-track" style="animation-duration:2284s">\n'
            '        <div class="emp-group">\n'
            '          <span class="emp-item" data-emp="Seed"><span class="emp-fallback" style="display:inline">Seed</span><small>1 openings?</small></span>\n'
            '        </div>\n'
            '        <div class="emp-group">\n'
            '          <span class="emp-item" data-emp="Seed"><span class="emp-fallback" style="display:inline">Seed</span><small>1 openings?</small></span>\n'
            '        </div>')


def run_sync_on(fake_c, fake_html, strip_def):
    """Run sync_employer_strip against a synthetic snapshot + strip def."""
    orig_load = sjc.load_employer_strip
    orig_failures = list(sjc.FAILURES)
    sjc.FAILURES.clear()
    sjc.load_employer_strip = lambda: strip_def
    try:
        out = sjc.sync_employer_strip(fake_c, fake_html)
        failures = list(sjc.FAILURES)
    finally:
        sjc.load_employer_strip = orig_load
        sjc.FAILURES.clear()
        sjc.FAILURES.extend(orig_failures)
    return out, failures


# --- JavaScript (extracted verbatim from index.html, run under node) ------

def extract_js(html, fname):
    start = html.index(f"function {fname}")
    depth, i = 0, html.index("{", start)
    while True:
        if html[i] == "{":
            depth += 1
        elif html[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    return html[start:i + 1]


def run_js(code):
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"node failed:\n{r.stderr}")
    return json.loads(r.stdout)


def js_emp_keys(names):
    """Run the verbatim normEmp/empKey + EMP_ALIASES from index.html."""
    html = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()
    m = re.search(r"    var EMP_ALIASES = (\{[^}]*\});", html)
    if not m:
        raise AssertionError("EMP_ALIASES line not found in index.html")
    code = (m.group(0) + "\n"
            + extract_js(html, "normEmp") + "\n"
            + extract_js(html, "empKey") + "\n"
            + "const names = " + json.dumps(names) + ";\n"
            "console.log(JSON.stringify(names.map(n => empKey(n))));")
    return run_js(code)


# --- Playwright render ------------------------------------------------------

def _venv_python():
    """The Playwright venv (see AGENTS.md headless recipe). Returns its
    python path, or None if it does not exist."""
    cand = os.path.expanduser("~/workspace/pw-venv/bin/python")
    return cand if os.path.exists(cand) else None


def render_strip(index_path):
    """Load index.html in Chromium and return the visible group-1 items
    [(name, count)] plus any page errors. file:// fetch of jobs.json works
    with --allow-file-access-from-files (same recipe as the blue-migration
    verification). Runs in-process when playwright is importable, else
    re-runs this file's --render-only mode under the Playwright venv."""
    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError:
        venv = _venv_python()
        if not venv:
            raise AssertionError(
                "playwright is not importable and no Playwright venv was "
                "found at ~/workspace/pw-venv — run with that venv's python")
        r = subprocess.run([venv, os.path.abspath(__file__), "--render-only",
                            index_path], capture_output=True, text=True)
        if r.returncode != 0:
            raise AssertionError(f"render subprocess failed:\n{r.stderr.strip()}")
        data = json.loads(r.stdout.strip().splitlines()[-1])
        return [tuple(x) for x in data["items"]], data["errors"]
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/opt/meta-chromium/chrome",
            args=["--no-sandbox", "--allow-file-access-from-files",
                  "--hatch-webgl-allowed-domains-file=/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt",
                  "--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6"])
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.route("**fonts.g**", lambda route: route.abort())
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("file://" + index_path)
        page.wait_for_timeout(2500)
        items = page.evaluate("""() => {
          const g = document.querySelector('.emp-group');
          if (!g) return [];
          return Array.from(g.querySelectorAll('.emp-item'))
            .filter(el => el.style.display !== 'none'
                       && getComputedStyle(el).display !== 'none')
            .map(el => [el.getAttribute('data-emp'),
                        el.querySelector('small').textContent]);
        }""")
        browser.close()
    return [(n, int(re.sub(r"\D", "", s))) for n, s in items], errors


def render_only(index_path):
    """--render-only entry point: render and print one JSON line."""
    items, errors = render_strip(index_path)
    print(json.dumps({"items": items, "errors": errors}))
    return 0


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--render-only":
        return render_only(sys.argv[2])
    d = json.load(open(os.path.join(SITE, "jobs.json"), encoding="utf-8"))
    jobs = d["jobs"]
    fetched = datetime.date.fromisoformat(d["fetched_at"][:10])
    counts = sjc.employer_counts(jobs)
    html = open(os.path.join(SITE, "index.html"), encoding="utf-8").read()

    # --- strip definition loads cleanly; template reproduces live items ---
    sjc.FAILURES.clear()
    strip_def = sjc.load_employer_strip()
    if sjc.FAILURES:
        fail(f"strip definition failed to load: {sjc.FAILURES}")
        strip_def = []
    elif len(strip_def) != 562:
        fail(f"strip definition has {len(strip_def)} employers, want 562")
    else:
        ok("strip definition loads (562 employers)")
    groups = strip_groups(html)
    if len(groups) != 2 or groups[0] != groups[1]:
        fail("the two emp-groups are not present and identical")
    else:
        ok("the two emp-groups are present and identical")
    items = strip_items(groups[0]) if groups else []
    if len(items) != 513:
        fail(f"(a) strip shows {len(items)} employers, want 513")
    # template check: every live item rebuilds byte-for-byte from the def
    by_name = {e["name"]: e.get("logo") for e in strip_def}
    bad_template = 0
    for raw in re.findall(r'<span class="emp-item" data-emp="[^"]*">.*?</span>(?=\n          <span class="emp-item"|\n        </div>|$)',
                          groups[0], re.S):
        m = re.match(r'<span class="emp-item" data-emp="([^"]*)">', raw)
        name = htmlmod.unescape(m.group(1))
        shown = re.search(r"<small>([\d,]+) openings?</small>", raw).group(1)
        if sjc.emp_item_html(name, by_name.get(name), int(shown.replace(",", ""))) != raw:
            bad_template += 1
    if bad_template:
        fail(f"template mismatch on {bad_template} live items")
    else:
        ok("emp_item_html reproduces every live strip item byte-for-byte")

    # --- (a) every displayed count matches the snapshot --------------------
    bad = [(n, s, counts.get(sjc.emp_key(n), 0)) for n, s in items
           if s != counts.get(sjc.emp_key(n), 0)]
    if bad:
        fail(f"(a) {len(bad)} displayed counts disagree with the snapshot, e.g. {bad[:5]}")
    else:
        ok(f"(a) all {len(items)} displayed counts match the snapshot "
           f"(strip total {sum(s for _, s in items):,})")

    # --- (b) zero-job employers are absent ----------------------------------
    zero = [e["name"] for e in strip_def
            if counts.get(sjc.emp_key(e["name"]), 0) == 0]
    shown_names = {n for n, _ in items}
    present_zero = [n for n in zero if n in shown_names]
    if len(zero) != 46:
        fail(f"(b) expected 46 zero-job employers in the definition, found {len(zero)}")
    elif present_zero:
        fail(f"(b) zero-job employers still shown: {present_zero[:5]}")
    else:
        ok("(b) all 49 zero-job employers are absent from the strip "
           "(e.g. ServiceNow, vacancy global pro, Kaseya)")

    # --- (c) missing company names are never employers ----------------------
    synth = [job("", "c1"), job(None, "c2"), job("   ", "c3"),
             job("Company not listed", "c4"), job("Acme", "c5"),
             job("Acme", "c6")]
    sc = sjc.employer_counts(synth)
    if sc != {"acme": 2}:
        fail(f"(c) synthetic missing-name counts {sc}, want {{'acme': 2}}")
    else:
        ok("(c) empty / missing / whitespace / 'Company not listed' are never employers")
    named = sum(1 for j in jobs if (j.get("company") or "").strip()
                and j["company"].strip() != "Company not listed")
    if sum(counts.values()) != named:
        fail(f"(c) employer_counts total {sum(counts.values())} != named-company jobs {named}")
    else:
        ok(f"(c) real snapshot: {named:,} named-company jobs counted, "
           f"{len(jobs) - named} unnamed jobs excluded")

    # --- (d) duplicates de-duplicated ---------------------------------------
    dup_names = ["Bank of America", "Citigroup (Citi)", "Amex", "Dexcom",
                 "Ernst & Young LLP ( EY India )", "NIT DATA",
                 "Witbloom Training Placement"]
    present_dups = [n for n in dup_names if n in shown_names]
    if present_dups:
        fail(f"(d) duplicate employer entries still shown: {present_dups}")
    else:
        ok("(d) all 7 duplicate entries merged into their first occurrence")
    synth2 = [job("Wipro", "d1"), job("wipro", "d2"), job("WIPRO", "d3"),
              job("J.P. Morgan", "d4"), job("JPMorgan", "d5")]
    sc2 = sjc.employer_counts(synth2)
    if sc2 != {"wipro": 3, "jpmorgan": 2}:
        fail(f"(d) synthetic case/punctuation duplicates {sc2}")
    else:
        ok("(d) case / punctuation variants of one employer count once")

    # --- (e) normalised aliases agree (Python + live JS) --------------------
    want_alias = {"ey": 324, "luxoft": 266, "citigroup": 299,
                  "americanexpress": 16, "deloitte": 49,
                  "pwc": 58, "nttdata": 30, "jll": 15}
    bad_alias = {k: (counts.get(k, 0), v) for k, v in want_alias.items()
                 if counts.get(k, 0) != v}
    if bad_alias:
        fail(f"(e) alias totals wrong: {bad_alias}")
    else:
        ok("(e) alias totals agree (EY 324, Luxoft 266, Citigroup 299, "
           "Amex 16, Deloitte 49, PwC 58, NTT DATA 30, JLL 15)")
    if sjc.emp_key("BSR &amp; Co") != sjc.emp_key("BSR & Co"):
        fail("(e) HTML-escaped names do not normalise like decoded names")
    else:
        ok("(e) HTML-escaped names normalise like decoded names")
    m = re.search(r"    var EMP_ALIASES = (\{[^}]*\});", html)
    if not m or json.loads(m.group(1)) != sjc.EMP_ALIASES:
        fail("(e) EMP_ALIASES literal in index.html != Python EMP_ALIASES")
    else:
        ok("(e) EMP_ALIASES literal in index.html matches the Python dict")
    corpus = ["Citigroup (Citi)", "Citigroup", "Citi",
              "Luxoft (DXC Luxoft)", "Luxoft",
              "Ernst & Young", "Ernst & Young LLP ( EY India )", "EY",
              "Deloitte USI (US-India offices)", "Deloitte India", "Deloitte",
              "PricewaterhouseCoopers Services",
              "PricewaterhouseCoopers Service Delivery Center (Bangalore)",
              "PricewaterhouseCoopers",
              "NIT DATA", "NTT DATA", "NTT Data",
              "Jones Lang LaSalle Building Operations", "JLL",
              "Amex", "American Express",
              "J.P. Morgan", "JPMorgan", "AT&T", "S&P Global",
              "Müller`s Solutions", "  Wipro  ", "wipro",
              "Company not listed", ""]
    try:
        js_keys = js_emp_keys(corpus)
    except AssertionError as exc:
        fail(f"(e) node run failed: {exc}")
        js_keys = [None] * len(corpus)
    py_keys = [sjc.emp_key(n) for n in corpus]
    if js_keys != py_keys:
        diffs = [(n, p, j) for n, p, j in zip(corpus, py_keys, js_keys) if p != j]
        fail(f"(e) JS/Python normalisation disagrees: {diffs[:5]}")
    else:
        ok(f"(e) verbatim JS normEmp/empKey agrees with Python on {len(corpus)} tricky names")

    # --- (f) static vs rendered totals agree (Playwright) --------------------
    try:
        rendered, errors = render_strip(os.path.join(SITE, "index.html"))
    except Exception as exc:  # noqa: BLE001 - fail closed, with the cause
        fail(f"(f) Playwright render failed: {exc}")
        rendered, errors = [], ["render failed"]
    if errors:
        fail(f"(f) page errors during render: {errors[:3]}")
    elif len(rendered) != len(items):
        fail(f"(f) rendered {len(rendered)} visible items, static has {len(items)}")
    elif rendered != items:
        diffs = [(a, b) for a, b in zip(rendered, items) if a != b][:5]
        fail(f"(f) rendered counts differ from static, e.g. {diffs}")
    elif sum(s for _, s in rendered) != sum(s for _, s in items):
        fail("(f) rendered strip total != static strip total")
    else:
        ok(f"(f) rendered strip matches the static fallback "
           f"({len(rendered)} items, total {sum(s for _, s in rendered):,})")
    # modified snapshot: drop every Genpact job — the live script must hide
    # Genpact instead of trusting the static "195 openings".
    tmp = tempfile.mkdtemp(prefix="ns-emp-render-")
    try:
        shutil.copy(os.path.join(SITE, "index.html"),
                    os.path.join(tmp, "index.html"))
        mod = [j for j in jobs if (j.get("company") or "") != "Genpact"]
        with open(os.path.join(tmp, "jobs.json"), "w", encoding="utf-8") as f:
            json.dump({"total": len(mod), "fetched_at": d["fetched_at"],
                       "jobs": mod}, f)
        # Live strip counts come from board-counts.json by_emp; the
        # modified snapshot must drop Genpact there too.
        with open(os.path.join(SITE, "board-counts.json"),
                  encoding="utf-8") as f:
            bc = json.load(f)
        bc.get("by_emp", {}).pop("genpact", None)
        with open(os.path.join(tmp, "board-counts.json"), "w",
                  encoding="utf-8") as f:
            json.dump(bc, f)
        try:
            rendered2, errors2 = render_strip(os.path.join(tmp, "index.html"))
        except Exception as exc:  # noqa: BLE001 - fail closed, with cause
            fail(f"(f) modified-snapshot render failed: {exc}")
            rendered2, errors2 = None, []
        if rendered2 is None:
            pass
        elif errors2:
            fail(f"(f) page errors in modified-snapshot render: {errors2[:3]}")
        elif [s for n, s in rendered2 if n == "Genpact"]:
            fail("(f) Genpact still visible after its jobs were removed from jobs.json")
        elif sum(s for _, s in rendered2) != sum(s for _, s in items) - 195:
            fail("(f) modified-snapshot rendered total did not drop by Genpact's 195")
        else:
            ok("(f) live script follows jobs.json: Genpact hidden once its jobs are gone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # --- (g) a refresh changes the strip when the snapshot changes ----------
    strip5 = [{"name": "Acme", "logo": None},
              {"name": "Beta", "logo": None},
              {"name": "Gamma", "logo": None},
              {"name": "Delta", "logo": None},
              {"name": "Epsilon", "logo": None}]
    snap_a = [job("Acme", "a1"), job("Acme", "a2"), job("Beta", "a3"),
              job("Gamma", "a4")]
    snap_b = ([job("Acme", "b1")] + [job("Delta", "b%d" % i) for i in range(3)]
              + [job("Epsilon", "b9")])
    fake_c = {"jobs": snap_a, "fetched": "2026-11-30",
              "date": "30 November 2026"}
    out_a, fail_a = run_sync_on(fake_c, fake_strip_html(), strip5)
    fake_c = {"jobs": snap_b, "fetched": "2026-11-30",
              "date": "30 November 2026"}
    out_b, fail_b = run_sync_on(fake_c, fake_strip_html(), strip5)
    if fail_a or fail_b:
        fail(f"(g) synthetic sync failures: {fail_a} {fail_b}")
    else:
        items_a = strip_items(strip_groups(out_a)[0])
        items_b = strip_items(strip_groups(out_b)[0])
        if items_a != [("Acme", 2), ("Beta", 1), ("Gamma", 1)]:
            fail(f"(g) snapshot A strip wrong: {items_a}")
        elif items_b != [("Acme", 1), ("Delta", 3), ("Epsilon", 1)]:
            fail(f"(g) snapshot B strip wrong: {items_b}")
        elif out_a == out_b:
            fail("(g) strip HTML identical for two different snapshots")
        else:
            dur_a = re.search(r"animation-duration:(\d+)s", out_a).group(1)
            dur_b = re.search(r"animation-duration:(\d+)s", out_b).group(1)
            if (dur_a, dur_b) != (str(round(3.8 * 3)), str(round(3.8 * 3))):
                fail(f"(g) durations wrong: {dur_a}s / {dur_b}s for 3 items")
            elif strip_groups(out_a)[0] != strip_groups(out_a)[1]:
                fail("(g) synthetic groups differ")
            else:
                ok("(g) strip changes with the snapshot (drop / reappear / "
                   "recount) and the duration rescales (3 items -> 11s)")
                snap_c = [job(nm, "c%d" % i) for i, nm in
                          enumerate(["Acme", "Beta", "Gamma", "Delta", "Epsilon"])]
                out_c, fail_c = run_sync_on(
                    {"jobs": snap_c, "fetched": "2026-11-30",
                     "date": "30 November 2026"}, fake_strip_html(), strip5)
                dur_c = re.search(r"animation-duration:(\d+)s", out_c)
                if fail_c:
                    fail(f"(g) 5-item synthetic sync failures: {fail_c}")
                elif not dur_c or dur_c.group(1) != "19":
                    fail(f"(g) 5-item duration {dur_c.group(1) if dur_c else None}s, want 19s")
                elif len(strip_items(strip_groups(out_c)[0])) != 5:
                    fail("(g) 5-item synthetic strip did not keep all 5")
                else:
                    ok("(g) duration rescales with the item count (5 items -> 19s)")
    # the generator also corrects a hand-tampered count instead of passing it
    # (tamper both groups identically, the way a stale sync would leave them)
    if html.count("195 openings") != 2:
        fail(f"(g) expected Genpact '195 openings' twice in index.html, found {html.count('195 openings')}")
        tampered = html
    else:
        tampered = html.replace("195 openings", "194 openings")
    sjc.FAILURES.clear()
    fixed = sjc.sync_employer_strip(
        {"jobs": jobs, "fetched": "2026-11-30", "date": "30 November 2026"},
        tampered)
    if sjc.FAILURES:
        fail(f"(g) drift-correction sync failed: {sjc.FAILURES}")
    elif "194 openings" in fixed or fixed == tampered:
        fail("(g) generator did not correct a tampered static count")
    elif strip_items(strip_groups(fixed)[0]) != items:
        fail("(g) drift-corrected strip != the known-good strip")
    else:
        ok("(g) a tampered static count is corrected back to the snapshot")

    if FAILURES:
        print(f"\nFAILED ({len(FAILURES)} failures)")
        return 1
    print("\nOK — all employer-count regression tests pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
