#!/usr/bin/env python3
"""Regression tests for jobs-board defect M1 (frozen board cards, 30 Nov 2026).

Proves, on the real snapshot and on synthetic data:
  (a) the four static cards are not frozen — the #bcJobs fallback in
      jobs.html equals the current fresh selection, and the JS comparator
      (extracted verbatim from jobs.html, run under node) orders the same
      four jobs identically;
  (b) a refresh changes the rendered fallback when the validated snapshot
      changes (two synthetic snapshots -> different fallback HTML);
  (c) a 10- or 15-day-old job cannot receive a "New" badge;
  (d) a two-day-old job MAY receive it;
  (e) a three-day-old job may NOT;
  (f) invalid dates cannot receive it (missing / empty / unparseable /
      future-dated);
  (g) the scoping fix itself: jobsPromise is a single top-level promise,
      declared before loadJobs, not inside it; exactly one jobs.json fetch
      in jobs.html; stale, non-AML and no-logo jobs never enter the
      selection; at most one job per company logo.

Both "New" implementations are exercised:
  * Python — is_new_static in tools/sync_job_counts.py (static fallback,
    reference = the snapshot's fetched_at date)
  * JavaScript — isNewPosting extracted verbatim from jobs.html, run under
    node (live board, reference = the reader's now)

Usage: python3 tools/test_board_cards.py
Exit 0 = all tests pass. Exit 1 = any failure.
"""
import datetime
import json
import os
import re
import subprocess
import sys

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SITE, "tools"))
import sync_job_counts as sjc  # noqa: E402

REF = datetime.date(2026, 11, 30)
FAILURES = []


def fail(msg):
    FAILURES.append(msg)
    print(f"FAIL {msg}")


def ok(name):
    print(f"ok   {name}")


def ts(d):
    return f"{d.isoformat()}T00:00:00+05:30"


def job(jid, posted_days_ago, course="aml-kyc", title="AML Analyst",
        company="Acme", stale=False, discovered_days_ago=None):
    """A synthetic canonical job, posted N days before REF."""
    posted = None if posted_days_ago is None else ts(REF - datetime.timedelta(days=posted_days_ago))
    disc = REF - datetime.timedelta(
        days=posted_days_ago if discovered_days_ago is None else discovered_days_ago)
    return {
        "id": jid, "course": course, "course_label": course,
        "title": title, "company": company, "city": "Bengaluru",
        "location": "Bengaluru", "contract": "Full-time",
        "posted_at": posted, "discovered_at": ts(disc),
        "stale": stale, "url": f"https://example.com/{jid}",
    }


def extract_js(html, fname):
    """Pull one top-level function verbatim out of jobs.html (brace-matching)."""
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


def js_is_new(cases):
    """Run the verbatim isNewPosting from jobs.html under node, with a fixed
    'now' of REF noon IST so the boundary cases are deterministic."""
    html = open(os.path.join(SITE, "jobs.html"), encoding="utf-8").read()
    fn = extract_js(html, "isNewPosting")
    fixed_now = int(datetime.datetime(2026, 11, 30, 12, 0, 0,
                                      tzinfo=datetime.timezone.utc).timestamp() * 1000)
    code = (fn + "\n"
            f"Date.now = () => {fixed_now};\n"
            "const cases = " + json.dumps(cases) + ";\n"
            "console.log(JSON.stringify(cases.map(c => isNewPosting(c))));")
    return run_js(code)


def js_top4(jobs, manifest):
    """Run the verbatim compareJobsNewestFirst under node on the given jobs
    (already filtered the way the board script filters, logo rule included)
    and return top-4 ids. Jobs go through a temp file: 7,839 jobs do not
    fit on a command line."""
    import tempfile
    html = open(os.path.join(SITE, "jobs.html"), encoding="utf-8").read()
    start = html.index("function getValidPostedTimestamp")
    begin = html.index("function compareJobsNewestFirst")
    depth, i = 0, html.index("{", begin)
    while True:
        if html[i] == "{":
            depth += 1
        elif html[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(jobs, f)
        path = f.name
    try:
        code = (html[start:i + 1] + "\n"
                "const jobs = JSON.parse(require('fs').readFileSync("
                + json.dumps(path) + ", 'utf-8'));\n"
                "const LOGO_LOCAL = " + json.dumps(manifest) + ";\n"
                "function logoKey(n) { return String(n || '').replace(/\\([^)]*\\)/g, '').toLowerCase().replace(/[^a-z0-9]/g, ''); }\n"
                "const kw = /(aml|kyc|sanction|transaction monitoring|financial crime|compliance|due diligence)/i;\n"
                "const seen = {};\n"
                "const fresh = jobs.filter(j => j.course === 'aml-kyc' && !j.stale && kw.test(j.title || '') && LOGO_LOCAL[logoKey(j.company || '')]).sort(compareJobsNewestFirst).filter(j => { const f = LOGO_LOCAL[logoKey(j.company || '')]; if (seen[f]) return false; seen[f] = true; return true; }).slice(0, 4);\n"
                "console.log(JSON.stringify(fresh.map(j => j.id)));")
        return run_js(code)
    finally:
        os.unlink(path)


def static_cards(html):
    """The (href, title, has-new-badge) triples of the #bcJobs fallback."""
    m = re.search(r'<div class="bc-jobs" id="bcJobs">\n(.*?)\n        </div>',
                  html, re.S)
    if not m:
        return []
    out = []
    for cm in re.finditer(
            r'<a class="bc-job" href="([^"]+)"[^>]*>'
            r'(?:<span class="bc-logo">.*?</span>)?'
            r'<span class="bc-job-text">(?:<span class="bc-new">New</span>)?<h3>(.*?)</h3>', m.group(1), re.S):
        # The "New" badge lives inside the <h3>: strip that span before
        # stripping tags, or every badged title gains a trailing "New".
        title = re.sub(r"<[^>]+>", "",
                       cm.group(2).replace('<span class="bc-new">New</span>', ""))
        out.append((cm.group(1), title, '<span class="bc-new">New</span>' in cm.group(0)))
    return out


def main():
    # --- (g) the scoping fix, as written in jobs.html -------------------
    html = open(os.path.join(SITE, "jobs.html"), encoding="utf-8").read()
    if html.count("const jobsPromise") != 1:
        fail(f"(g) jobsPromise declared {html.count('const jobsPromise')} times, want 1")
    elif html.index("const jobsPromise") > html.index("function loadJobs"):
        fail("(g) jobsPromise is declared after loadJobs (still function-scoped)")
    else:
        ok("(g) jobsPromise is a single top-level promise before loadJobs")
    body = html[html.index("function loadJobs()"):]
    if "const jobsPromise" in body or "const boardReady" in body:
        fail("(g) a loading promise is still declared inside loadJobs")
    else:
        ok("(g) no loading promise inside loadJobs")
    if html.count("fetch('jobs.json") != 1:
        fail(f"(g) jobs.json is fetched {html.count(chr(39) + 'jobs.json')} times in jobs.html, want exactly 1")
    else:
        ok("(g) exactly one jobs.json fetch in jobs.html")
    if "isNewPosting(j.posted_at)" not in html:
        fail("(g) board-card script does not use isNewPosting")
    else:
        ok("(g) board-card script uses the shared isNewPosting helper")

    # --- (a) static fallback == current fresh selection ------------------
    d = json.load(open(os.path.join(SITE, "jobs.json"), encoding="utf-8"))
    man = json.load(open(os.path.join(SITE, "assets", "logos", "manifest.json"),
                         encoding="utf-8"))
    fetched = datetime.date.fromisoformat(d["fetched_at"][:10])
    fresh = sjc.board_fresh_jobs(d["jobs"], man)
    want = [(j.get("url") or "jobs", j.get("title") or "") for j in fresh]
    got = [(u, t) for (u, t, _n) in static_cards(html)]
    if got != want:
        fail(f"(a) static fallback cards != fresh selection:\n  got  {got}\n  want {want}")
    else:
        ok(f"(a) static fallback shows the current fresh top-{len(fresh)}")
    js_ids = js_top4(d["jobs"], man)
    py_ids = [j["id"] for j in fresh]
    if js_ids != py_ids:
        fail(f"(a) JS comparator top-4 {js_ids} != Python selection {py_ids}")
    else:
        ok("(a) JS comparator and Python selection agree on the top-4")
    # Badges must match the posting dates: a card carries "New" exactly
    # when its job was posted within 2 calendar days of the snapshot's
    # fetched_at. (The old check assumed the 30 Nov snapshot's freshest
    # jobs were 3+ days old, so any badge failed; the 7 Dec snapshot's
    # freshest jobs are 0-1 days old, so badges are correct here.)
    badge_ok = all(
        n == sjc.is_new_static(j.get("posted_at"), fetched)
        for (_u, _t, n), j in zip(static_cards(html), fresh))
    if not badge_ok:
        fail("(a) static fallback 'New' badges do not match the posting dates")
    else:
        ok("(a) static fallback 'New' badges match the posting dates")
    old_titles = {"Sr Manager, Financial Crime (FCSO) Control Testing",
                  "Global Financial Crimes, AVP - Internal Audit"}
    if old_titles & {t for (_u, t, _n) in static_cards(html)}:
        fail("(a) the frozen 11 Nov cards are still in the fallback")
    else:
        ok("(a) the frozen 11 Nov cards are gone")

    # --- (b) a refresh changes the fallback when the snapshot changes ----
    snap_a = [job("a1", 1, title="AML Analyst"), job("a2", 2, title="KYC Associate"),
              job("a3", 3, title="Compliance Officer"), job("a4", 4, title="Sanctions Analyst"),
              job("a5", 5, title="AML Analyst")]
    snap_b = [job("b1", 0, title="Transaction Monitoring Analyst")] + snap_a
    html_a = "\n".join("          " + sjc.board_card_html(j, {}, REF) for j in sjc.board_fresh_jobs(snap_a))
    html_b = "\n".join("          " + sjc.board_card_html(j, {}, REF) for j in sjc.board_fresh_jobs(snap_b))
    if html_a == html_b:
        fail("(b) fallback HTML is identical for two different snapshots")
    elif "Transaction Monitoring Analyst" not in html_b or "Transaction Monitoring Analyst" in html_a:
        fail("(b) refreshed fallback does not show the new freshest job first")
    else:
        ok("(b) fallback changes when the validated snapshot changes")

    # --- (c)-(f) "New" badge boundaries, both implementations ------------
    # Static rule (calendar days vs the snapshot's fetched_at) and JS rule
    # (wall-clock <= 48h vs the reader's now) are tested with matching
    # inputs for each rule — they agree for today/yesterday and differ only
    # on the 2-day boundary, by design.
    static_cases = [
        ("10 days old", ts(REF - datetime.timedelta(days=10)), False),
        ("15 days old", ts(REF - datetime.timedelta(days=15)), False),
        ("2 days old", ts(REF - datetime.timedelta(days=2)), True),
        ("3 days old", ts(REF - datetime.timedelta(days=3)), False),
        ("today", ts(REF), True),
        ("yesterday", ts(REF - datetime.timedelta(days=1)), True),
        ("empty", "", False),
        ("missing", None, False),
        ("unparseable", "not-a-date", False),
        ("bad month", "2026-13-01", False),
        ("future (+5d)", ts(REF + datetime.timedelta(days=5)), False),
    ]
    for label, posted, want in static_cases:
        got = sjc.is_new_static(posted, REF)
        if got != want:
            fail(f"(c-f) static is_new {label}: got {got}, want {want}")
    if not FAILURES:
        ok("(c-f) static is_new: 10/15/3-day, invalid, future get no badge; "
           "today/yesterday/2-day may get one")
    fixed_now = datetime.datetime(2026, 11, 30, 12, 0, 0,
                                  tzinfo=datetime.timezone.utc)
    js_cases = [
        ("10 days old", fixed_now - datetime.timedelta(days=10), False),
        ("15 days old", fixed_now - datetime.timedelta(days=15), False),
        ("2 days old", fixed_now - datetime.timedelta(days=2), True),
        ("3 days old", fixed_now - datetime.timedelta(days=3), False),
        ("just over 2 days", fixed_now - datetime.timedelta(days=2, seconds=1), False),
        ("today", fixed_now, True),
        ("yesterday", fixed_now - datetime.timedelta(days=1), True),
        ("empty", "", False),
        ("missing", None, False),
        ("unparseable", "not-a-date", False),
        ("bad month", "2026-13-01", False),
        ("future (+5d)", fixed_now + datetime.timedelta(days=5), False),
    ]
    js_inputs = [c[1].isoformat() if isinstance(c[1], datetime.datetime) else c[1]
                 for c in js_cases]
    try:
        js_got = js_is_new(js_inputs)
    except AssertionError as e:
        fail(f"(c-f) node run failed: {e}")
        js_got = [None] * len(js_inputs)
    for (label, _v, want), got in zip(js_cases, js_got):
        if got != want:
            fail(f"(c-f) JS isNewPosting {label}: got {got}, want {want}")
    if not any("JS isNewPosting" in f for f in FAILURES):
        ok("(c) 10- and 15-day-old jobs get no 'New' badge (JS)")
        ok("(d) a two-day-old job MAY get a 'New' badge (JS)")
        ok("(e) a three-day-old job gets no 'New' badge (JS)")
        ok("(f) invalid / missing / future dates get no 'New' badge (JS)")

    # --- selection guards: stale, non-AML, non-keyword, no logo --------
    mixed = [
        job("s1", 0, title="AML Analyst", stale=True),          # stale: out
        job("s2", 0, title="AML Analyst", course="general"),    # not AML: out
        job("s3", 0, title="Delivery Executive"),               # no keyword: out
        job("s4", 0, title="KYC Associate"),                    # in
        job("s5", 0, title="AML Analyst", company="No Such Bank"),  # no logo: out
        job("s6", 0, title="AML Analyst", company=""),         # no company: out
    ]
    sel = [j["id"] for j in sjc.board_fresh_jobs(mixed, {"acme": "acme.png"})]
    if sel != ["s4"]:
        fail(f"(g) selection guards: got {sel}, want ['s4']")
    else:
        ok("(g) stale / non-AML / non-keyword / no-logo jobs never enter the selection")

    # --- logo rule on its own: newest job without a logo is skipped ------
    # The freshest job has no logo; the pick must fall through to the next
    # logo'd job instead of showing the no-logo one.
    logo_mix = [job("n1", 0, title="AML Analyst", company="No Such Bank"),
                job("n2", 1, title="KYC Associate", company="Acme")]
    sel = [j["id"] for j in sjc.board_fresh_jobs(logo_mix, {"acme": "acme.png"})]
    if sel != ["n2"]:
        fail(f"(g) logo rule: got {sel}, want ['n2']")
    else:
        ok("(g) the freshest no-logo job is skipped for the next logo'd job")

    # --- one job per logo: two fresh jobs from one company -> one card ---
    dupe = [job("d1", 0, title="AML Analyst", company="Acme"),
            job("d2", 1, title="KYC Associate", company="Acme"),
            job("d3", 2, title="Compliance Officer", company="Beta"),
            job("d4", 3, title="Sanctions Analyst", company="Gamma"),
            job("d5", 4, title="AML Analyst", company="Delta")]
    sel = [j["id"] for j in sjc.board_fresh_jobs(
        dupe, {"acme": "acme.png", "beta": "beta.png",
               "gamma": "gamma.png", "delta": "delta.png"})]
    if sel != ["d1", "d3", "d4", "d5"]:
        fail(f"(g) one-per-logo: got {sel}, want ['d1', 'd3', 'd4', 'd5']")
    else:
        ok("(g) one job per company logo: the four cards show four companies")

    # --- logo span: present with a manifest hit, absent without ----------
    man = {"kotakmahindrabank": "kotakmahindrabank.ico"}
    h_with = sjc.board_card_html(job("l1", 0, company="Kotak Mahindra Bank"), man, REF)
    h_without = sjc.board_card_html(job("l2", 0, company="No Such Bank"), man, REF)
    if "assets/logos/kotakmahindrabank.ico" not in h_with:
        fail("(g) logo span missing for a company present in the manifest")
    elif "bc-logo" in h_without:
        fail("(g) logo span present for a company with no manifest entry")
    else:
        ok("(g) logo span follows the manifest (present / absent)")

    if FAILURES:
        print(f"\nFAILED ({len(FAILURES)} failures)")
        return 1
    print("\nOK — all board-card regression tests pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
