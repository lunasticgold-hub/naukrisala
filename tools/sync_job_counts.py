#!/usr/bin/env python3
"""One source of truth for live job counts on naukrisala.in.

Reads jobs.json and rewrites every static count fallback in the HTML/JS so
no page can show a different number from the board. It also writes the
tiny board-counts.json the live scripts fetch on every load (index.html,
courses.html, how-it-works.html, the 15 course pages, skill-gap.html), with
the same numbers as jobs.json without the 9.5 MB download, so the logo
strip is not starved of bandwidth on every page load. Only jobs.html,
the board itself, still fetches the full jobs.json. The fallbacks are
what crawlers and no-JS readers see, so they must match too.

Usage:
  python3 tools/sync_job_counts.py [--check] [--dry-run]
  --check   : exit 1 and list every mismatch (no files changed).
              This is what tools/check_counts.py runs.
  --dry-run : print the changes without writing files.

Run by daily_refresh.sh after retag_board.py, before the commit, so the
fallbacks refresh with every daily board refresh. Fails loudly (non-zero)
if any expected pattern is missing — a markup change must never silently
skip an update.
"""
import datetime
import html
import json
import os
import re
import sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry-run" in sys.argv


def _svg_dims(path):
    """Width/height of an SVG: root width/height attrs, else viewBox."""
    import re as _re
    import xml.etree.ElementTree as _ET

    def _num(v):
        if v is None:
            return None
        m = _re.match(r"^([0-9]*\.?[0-9]+)", str(v).strip())
        return float(m.group(1)) if m else None

    try:
        root = _ET.parse(path).getroot()
    except Exception:  # noqa: BLE001
        return None
    w, h = _num(root.get("width")), _num(root.get("height"))
    if w and h and not str(root.get("width", "")).strip().endswith("%"):
        return round(w), round(h)
    vb = root.get("viewBox")
    if vb:
        parts = vb.replace(",", " ").split()
        if len(parts) == 4:
            try:
                return round(float(parts[2])), round(float(parts[3]))
            except ValueError:
                return None
    return None


def logo_dims(fname):
    """Real pixel dimensions of an assets/logos file, or None.

    Used so the employer-strip and board-card <img> tags carry
    width/height (image SEO / layout stability). Raster via PIL,
    SVG via root attrs or viewBox. Returns None when the file cannot
    be measured; callers then omit the attributes.
    """
    path = os.path.join(ROOT, "assets", "logos", fname)
    if not os.path.exists(path):
        return None
    if os.path.splitext(path)[1].lower() == ".svg":
        return _svg_dims(path)
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:  # noqa: BLE001
        return None
CHECK = "--check" in sys.argv

FAILURES = []
CHANGES = []


def fail(msg):
    FAILURES.append(msg)


def fmt(n):
    """en-IN grouping, matching JS Number.toLocaleString('en-IN')."""
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.append(head[-2:])
        head = head[:-2]
    if head:
        parts.append(head)
    parts.reverse()
    return ",".join(parts + [tail])


def fmt_date(iso):
    """'2026-11-29' -> '29 November 2026'."""
    y, m, d = iso.split("-")
    months = ["January", "February", "March", "April", "May", "June",
              "July", "August", "September", "October", "November", "December"]
    return f"{int(d)} {months[int(m) - 1]} {y}"


def load():
    with open(os.path.join(ROOT, "jobs.json"), encoding="utf-8") as f:
        d = json.load(f)
    jobs = d["jobs"]
    total = d.get("total") or len(jobs)
    if total != len(jobs):
        fail(f"jobs.json total field {total} != len(jobs) {len(jobs)}")
    fetched = d.get("fetched_at", "")[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", fetched):
        fail(f"jobs.json fetched_at is not a date: {fetched!r}")
    by_course = {}
    for j in jobs:
        by_course[j.get("course") or "general"] = by_course.get(j.get("course") or "general", 0) + 1
    cities = {}
    for j in jobs:
        c = (j.get("city") or "").strip()
        if c:
            cities[c] = cities.get(c, 0) + 1
    sources = {}
    for j in jobs:
        s = j.get("source") or ""
        sources[s] = sources.get(s, 0) + 1
    companies = { (j.get("company") or "").strip() for j in jobs }
    companies.discard("")
    companies.discard("Company not listed")
    return {
        "total": total,
        "fetched": fetched,
        "date": fmt_date(fetched),
        "aml": by_course.get("aml-kyc", 0),
        "by_course": by_course,
        "cities": cities,
        "sources": sources,
        "companies": len(companies),
        "general": by_course.get("general", 0),
        "android": by_course.get("android", 0),
        "jobs": jobs,
    }


def board_counts_payload(c):
    """The board-counts.json payload: every number the live scripts on
    content pages need, pre-computed so no page downloads the 9.5 MB
    jobs.json just to refresh a count (that download used to compete
    with the employer-strip logos for bandwidth on every load).
    by_emp is restricted to the employers in the homepage strip — the
    only data-emp elements on the site — and keyed by emp_key, exactly
    as the index.html lookup expects."""
    strip_keys = {emp_key(e["name"]) for e in load_employer_strip()}
    counts = employer_counts(c["jobs"])
    return {
        "fetched_at": c["fetched"],
        "date": c["date"],
        "total": c["total"],
        "aml": c["aml"],
        "by_course": {k: c["by_course"].get(k, 0)
                      for k in sorted(c["by_course"])},
        "by_emp": {k: counts[k] for k in sorted(counts) if k in strip_keys},
    }


def sync_board_counts(c):
    """Write board-counts.json from the validated snapshot; in --check
    mode, fail if the committed file differs instead of writing."""
    rel = "board-counts.json"
    want = json.dumps(board_counts_payload(c), indent=1,
                      sort_keys=True) + "\n"
    try:
        cur = read(rel)
    except FileNotFoundError:
        cur = None
    if CHECK:
        if cur != want:
            fail(f"{rel}: does not match jobs.json — rerun sync_job_counts.py")
        return
    if cur != want:
        write(rel, want)
        CHANGES.append(f"{rel}: regenerated from jobs.json "
                       f"({len(json.loads(want)['by_emp'])} strip employers)")


# --- source groups: the documented mapping (see index.html comment) ---
SOURCE_GROUPS = [
    ("Employer ATS boards", ["ats", "ats2", "enterprise"]),
    ("Jooble", ["jooble"]),
    ("JSearch", ["jsearch"]),
    ("Employer career pages", ["browser-boards", "aml-boards", "career-pages"]),
    ("Adzuna", ["adzuna"]),
    ("SerpApi · Google Jobs", ["serpapi"]),
    ("WhatJobs", ["whatjobs"]),
    ("RemoteOK", ["remoteok"]),
    ("Muse", ["muse"]),
]

TRACK_LABELS = {
    "aml-kyc": "AML &amp; KYC Analyst",
    "java-fullstack": "Full Stack Java",
    "data-science-ai": "Data Science &amp; AI",
    "qa-testing": "Software Testing (QA)",
    "python-fullstack": "Full Stack Python",
    "dbi": "Database &amp; BI",
    "data-analyst": "Data Analyst",
    "servicenow": "ServiceNow",
    "dotnet": ".NET",
    "web-dev": "Web Development",
    "workday": "Workday",
    "ib-operations": "IB Operations",
    "power-bi": "Power BI",
    "sap-fico": "SAP FICO",
    "stom": "STOM",
}

COURSE_OPENINGS_ORDER = [
    "aml-kyc", "servicenow", "data-science-ai", "stom", "power-bi",
    "data-analyst", "workday", "python-fullstack", "java-fullstack",
    "qa-testing", "ib-operations", "sap-fico", "web-dev", "dotnet", "dbi",
]


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def write(rel, text):
    if DRY or CHECK:
        return
    with open(os.path.join(ROOT, rel), "w", encoding="utf-8") as f:
        f.write(text)


def replace(rel, text, pattern, new, what, count=1):
    """Replace pattern in text; record the change; fail if not found."""
    new_text, n = re.subn(pattern, new, text, count=count)
    if n == 0:
        fail(f"{rel}: pattern not found for {what}: {str(pattern)[:100]}")
        return text
    if new_text != text:
        CHANGES.append(f"{rel}: {what}")
    return new_text


def set_span_text(text, rel, attr, value, what, required=True):
    """Set the inner text of every <tag attr>...</tag> to value."""
    pat = re.compile(
        r"(<(span|strong) " + re.escape(attr) + r">)([^<]*)(</\2>)")
    def _sub(m):
        return m.group(1) + value + m.group(4)
    new_text, n = pat.subn(_sub, text)
    if n == 0:
        if required:
            fail(f"{rel}: no <{attr}> span found for {what}")
    elif new_text != text:
        CHANGES.append(f"{rel}: {what} -> {value} ({n} spans)")
    return new_text


def set_data_openings(text, rel, by_course, required=True):
    """Refresh the <b> number inside every data-openings element.

    Covers both shapes on the site: the <span> track cards on index.html
    (inner is exactly "<b>N</b> live openings") and the <p class="lede-sm">
    count sentence on the 15 course pages (inner is "<b>N</b> live openings
    on the NaukriSala jobs board for this track."). Only the number inside
    <b> is replaced, so the surrounding sentence is never rewritten.
    An element with no <b> number fails loudly instead of being skipped.
    """
    pat = re.compile(
        r'(<(?:span|p)\b[^>]*data-openings="([^"]+)"[^>]*>)(.*?)(</(?:span|p)>)',
        re.S)
    bold_pat = re.compile(r'(<b>)([\d,]+)(</b>)')

    def _sub(m):
        slug = m.group(2)
        n = by_course.get(slug)
        if n is None:
            fail(f"{rel}: data-openings slug {slug!r} has no jobs.json count")
            return m.group(0)
        inner = m.group(3)
        new_inner, nb = bold_pat.subn(
            lambda b: b.group(1) + fmt(n) + b.group(3), inner, count=1)
        if nb == 0:
            fail(f"{rel}: data-openings {slug!r} has no <b> number to refresh")
            return m.group(0)
        return m.group(1) + new_inner + m.group(4)

    new_text, n = pat.subn(_sub, text)
    if n == 0:
        if required:
            fail(f"{rel}: no data-openings elements found")
    elif new_text != text:
        CHANGES.append(f"{rel}: data-openings fallbacks refreshed ({n} elements)")
    return new_text


def set_fact_row_openings(text, rel, by_course, required=True):
    """Refresh the <em> number in the "Live openings" fact-row.

    The 14 generated course pages carry the track count twice: the
    <p data-openings> lede sentence (handled by set_data_openings) and
    the facts-box row '<span>Live openings</span><strong><em>N</em>'.
    The fact-row was never synced, so the 4 repaired pages showed a
    stale facts-box number beside a current lede (e.g. Data Science
    512 vs 527 on 4 Dec 2026) while the 10 newer pages were stale in
    both places. The slug comes from the page's own data-openings
    attribute, so the row can never be matched to the wrong track.
    A page with no fact-row (course-aml-kyc.html, hand-edited) is a
    no-op. A fact-row with no <em> number, or no data-openings slug
    to key it to, fails loudly instead of being skipped.
    """
    row_pat = re.compile(
        r'(<span>Live openings</span><strong><em>)([\d,]+)(</em>)')
    if not row_pat.search(text):
        if required:
            fail(f"{rel}: no 'Live openings' fact-row found")
        return text
    slug_m = re.search(r'data-openings="([^"]+)"', text)
    if not slug_m:
        fail(f"{rel}: fact-row present but no data-openings slug to key it to")
        return text
    n = by_course.get(slug_m.group(1))
    if n is None:
        fail(f"{rel}: data-openings slug {slug_m.group(1)!r} has no jobs.json count")
        return text
    new_text, nb = row_pat.subn(
        lambda m: m.group(1) + fmt(n) + m.group(3), text, count=1)
    if nb == 0:
        fail(f"{rel}: 'Live openings' fact-row has no <em> number to refresh")
        return text
    if new_text != text:
        CHANGES.append(f"{rel}: fact-row openings -> {fmt(n)}")
    return new_text


def set_counted_date(text, rel, date, required=True):
    pat = re.compile(r'(<span data-counted-date>)([^<]*)(</span>)')

    def _sub(m):
        return m.group(1) + date + m.group(3)

    new_text, n = pat.subn(_sub, text)
    if n == 0:
        if required:
            fail(f"{rel}: no data-counted-date spans found")
    elif new_text != text:
        CHANGES.append(f"{rel}: counted-date -> {date} ({n} spans)")
    return new_text


def bar_row(name, value, pct, cls="bar-fill", href=None):
    """One bar row. With href (homepage track/city cards, Dec 2026) the
    whole row is a link to the board with that filter applied; without
    it the row stays a plain div (jobs.html snapshot bars)."""
    inner = (f'<span class="bar-name">{name}</span>'
             f'<span class="bar-track"><span class="{cls}" style="--w:{pct:.1f}%">'
             f'</span></span><span class="bar-val">{fmt(value)}</span>')
    if href:
        return f'<a class="bar-row" href="{href}">{inner}</a>'
    return f'<div class="bar-row">{inner}</div>'


def sync_index(c, text):
    rel = "index.html"
    total, aml, by_course = c["total"], c["aml"], c["by_course"]
    # 1. live-total / live-aml / openings fallbacks
    text = set_span_text(text, rel, "data-live-total", fmt(total), "data-live-total")
    text = set_span_text(text, rel, "data-live-aml", fmt(aml), "data-live-aml")
    text = set_data_openings(text, rel, by_course)
    text = set_counted_date(text, rel, c["date"])
    # 2. distinct-companies figure (persona + edge copy)
    pat = re.compile(r"[\d,]+(?= (?:companies|employers) represented)")
    new_text, n = pat.subn(fmt(c["companies"]), text)
    if n == 0:
        fail(f"{rel}: no companies figure found to refresh")
    elif new_text != text:
        CHANGES.append(f"{rel}: companies figure -> {fmt(c['companies'])} ({n} spots)")
        text = new_text
    # Same figure in the "<b>N</b><span>companies represented" shape used
    # by the edge stats and edge-proof row (the digits are not adjacent
    # to the phrase there, so the pattern above misses them).
    pat2 = re.compile(r'(<b>)([\d,]+)(</b><span>(?:companies|employers) represented)')
    new_text2, n2 = pat2.subn(
        lambda m: m.group(1) + fmt(c["companies"]) + m.group(3), text)
    if n2 and new_text2 != text:
        CHANGES.append(f"{rel}: companies figure (bold shape) -> "
                       f"{fmt(c['companies'])} ({n2} spots)")
        text = new_text2
    # 3. track bars (top 8 tracks by count, excluding general/android)
    tracks = [(s, n) for s, n in by_course.items()
              if s not in ("general", "android") and s in TRACK_LABELS]
    tracks.sort(key=lambda kv: -kv[1])
    top8, rest = tracks[:8], tracks[8:]
    rest_sum = sum(n for _, n in rest)
    rest_names = ", ".join(TRACK_LABELS[s] for s, _ in rest[:-1])
    rest_names += f" and {TRACK_LABELS[rest[-1][0]]}" if rest else ""
    top_max = top8[0][1]
    bars = "\n".join(bar_row(TRACK_LABELS[s], n, n / top_max * 100,
                             "bar-fill amber" if s == "aml-kyc" else "bar-fill",
                             href=f"jobs?track={s}")
                    for s, n in top8)
    pat = re.compile(r'(<div class="bars">\n).*?(\n          </div>)', re.S)

    def _track(m):
        return m.group(1) + bars + m.group(2)

    # the track card is the FIRST .bars block; the city card is the second
    new_text, n = pat.subn(_track, text, count=1)
    if n == 0:
        fail(f"{rel}: track bars block not found")
    elif new_text != text:
        CHANGES.append(f"{rel}: track bars rebuilt ({len(top8)} rows)")
        text = new_text
    # track note
    pat = re.compile(r'<p class="chart-note">Plus 7 more tracks[^<]*</p>')
    note = (f'<p class="chart-note">Plus 7 more tracks: {rest_names}, with '
            f'{fmt(rest_sum)} openings between them. A further '
            f'{fmt(c["general"])} openings aren\'t mapped to one track, and '
            f'{fmt(c["android"])} are Android roles.</p>')
    text = replace(rel, text, pat, lambda m: note, "track note")
    # 5. city bars (top 7 named cities)
    cities = sorted(c["cities"].items(), key=lambda kv: -kv[1])
    top7, rest_cities = cities[:7], cities[7:]
    residual = total - sum(n for _, n in top7)
    top_max = top7[0][1]
    bars = "\n".join(bar_row(name, n, n / top_max * 100,
                             href="jobs?city=" + quote(name))
                    for name, n in top7)
    # the city card is the SECOND .bars block
    matches = list(re.finditer(r'(<div class="bars">\n).*?(\n          </div>)', text, re.S))
    if len(matches) < 2:
        fail(f"{rel}: city bars block not found (only {len(matches)} .bars blocks)")
    else:
        m = matches[1]
        new_block = m.group(1) + bars + m.group(2)
        if new_block != m.group(0):
            text = text[:m.start()] + new_block + text[m.end():]
            CHANGES.append(f"{rel}: city bars rebuilt ({len(top7)} rows)")
    pat = re.compile(r'<p class="chart-note">[\d,]+ further openings are[^<]*</p>')
    note = (f'<p class="chart-note">{fmt(residual)} further openings are in other '
            f'cities, are remote, or don\'t name a single city. Training is 100% '
            f'online. The jobs go where you are.</p>')
    text = replace(rel, text, pat, lambda m: note, "city note")
    # 6. source rows (all groups, by count desc)
    # The homepage redesign (Dec 2026) moved the detailed source
    # breakdown off the homepage: when the .src-list block is
    # absent, skip this section instead of failing. The board
    # itself (jobs.html) still carries the breakdown.
    if '<div class="src-list">' in text:
        groups = []
        for label, slugs in SOURCE_GROUPS:
            n = sum(c["sources"].get(s, 0) for s in slugs)
            groups.append((label, n))
        if sum(n for _, n in groups) != total:
            fail(f"{rel}: source groups sum {sum(n for _, n in groups)} != total {total}; "
                 "the SOURCE_GROUPS mapping is missing a jobs.json source")
        groups.sort(key=lambda kv: -kv[1])
        top_max = groups[0][1]
        rows = "\n".join(
            f'<div class="src-row"><span class="sname">{label}</span>'
            f'<span class="sval">{fmt(n)}</span><span class="strack">'
            f'<span class="sfill" style="--w:{n / top_max * 100:.1f}%"></span></span></div>'
            for label, n in groups)
        pat = re.compile(r'(<div class="src-list">\n<!--[^>]*-->\n)(.*?)(\n          </div>)', re.S)
        text = replace(rel, text, pat,
                       lambda m: m.group(1) + rows + m.group(3),
                       "source rows")
        pat = re.compile(r'\w+ source groups, merged and cleaned daily\.')
        text = replace(rel, text, pat,
                       lambda m: f"{len(groups)} source groups, merged and cleaned daily.",
                       "source subhead")
        pat = re.compile(r'<!-- sources mapping \(live jobs\.json, \d{4}-\d{2}-\d{2}\):[^>]*-->')
        text = replace(rel, text, pat,
                       lambda m: (f"<!-- sources mapping (live jobs.json, {c['fetched']}): "
                                  "ATS boards = ats+ats2+enterprise; career pages = "
                                  "browser-boards+aml-boards+career-pages; API boards exact; "
                                  "RemoteOK and Muse are own groups -->"),
                       "source mapping comment")
    else:
        # No source block on this page: the intended redesigned state,
        # not a mismatch, so nothing is recorded in CHANGES.
        pass

    # 7. board lede: "today's board" -> dated. The lede starts a new
    # sentence after the em-dash removal ("training for. Every number
    # below..."), so match either case and keep the original capital.
    pat = re.compile(r"([Ee])very number below is counted from (today'?s board|the board on <span data-counted-date>[^<]*</span>)\.")
    text = replace(rel, text, pat,
                   lambda m: (f"{m.group(1)}very number below is counted from the board on "
                              f"<span data-counted-date>{c['date']}</span>."),
                   "board lede date")
    return text


# --- employer strip (M2 fix, 1 Dec 2026) ----------------------------------
# The homepage `.emp-marquee` shows one `.emp-item[data-emp]` per employer
# with a static "<small>N openings</small>" count. Until this fix those
# counts were hand-written leftovers from 21 Oct / 11 Nov that no tool ever
# regenerated: 314 of 1,202 disagreed with the 30 Nov snapshot and 100
# employers with zero jobs displayed "N openings" (crawlers / no-JS readers
# saw the wrong numbers; the live JS overwrote them only for JS browsers,
# and it used RAW company names, so it hid real employers such as Luxoft
# whose jobs are filed under "Luxoft (DXC Luxoft)").
# The strip is now generated from the validated snapshot with the SAME
# normalisation the live JS uses, so static and rendered counts cannot
# disagree. The canonical employer list lives in tools/employer_strip.json
# (extracted verbatim from the live HTML — the logo manifest cannot
# reproduce the strip's logo/fallback choices) so an employer that drops
# to zero is hidden this refresh and returns automatically if it regains
# openings.
EMP_STRIP_SECONDS_PER_ITEM = 3.8  # the strip was built at 2284s / 601 items

EMP_ALIASES = {
    # Amex is American Express's own short form; the strip carries both
    # names — they must count once (kept entry: American Express).
    "amex": "americanexpress",
    # EY is Ernst & Young's brand; the board carries both spellings.
    "ernstyoung": "ey",
    "ernstyoungllp": "ey",
    # Deloitte's India firms are Deloitte.
    "deloitteusi": "deloitte",
    "deloitteindia": "deloitte",
    # PwC service entities are PwC.
    "pricewaterhousecoopersservices": "pricewaterhousecoopers",
    "pricewaterhousecoopersservicedeliverycenter": "pricewaterhousecoopers",
    # 'NIT DATA' is a one-letter typo of NTT DATA in a board feed; no such
    # company exists.
    "nitdata": "nttdata",
    # Jones Lang LaSalle's building-operations arm is JLL.
    "joneslanglasallebuildingoperations": "jll",
}


def emp_key(name):
    """Canonical employer key: HTML-unescape, strip parentheticals,
    lowercase, alnum-only, then the alias map. Mirrors normEmp/empKey in
    index.html — keep the two in sync (tools/test_employer_counts.py
    proves they agree on a corpus of tricky names)."""
    s = html.unescape(str(name or "")).strip()
    s = re.sub(r"\([^)]*\)", "", s)
    key = re.sub(r"[^a-z0-9]", "", s.lower())
    return EMP_ALIASES.get(key, key)


def employer_counts(jobs):
    """Canonical employer key -> live opening count, from the validated
    snapshot. Empty / missing company names and the 'Company not listed'
    sentinel are never employers."""
    counts = {}
    for j in jobs:
        c = (j.get("company") or "").strip()
        if not c or c == "Company not listed":
            continue
        k = emp_key(c)
        counts[k] = counts.get(k, 0) + 1
    return counts


def load_employer_strip():
    """The canonical strip definition: [{"name": ..., "logo": ...|None}]
    in display order. Fails loudly on missing / malformed data — a broken
    definition must never publish a half-built strip."""
    path = os.path.join(ROOT, "tools", "employer_strip.json")
    try:
        with open(path, encoding="utf-8") as f:
            strip = json.load(f)
    except (OSError, ValueError) as e:
        fail(f"employer_strip.json: cannot load: {e}")
        return []
    if not isinstance(strip, list) or not strip:
        fail("employer_strip.json: expected a non-empty list of employers")
        return []
    seen = set()
    for e in strip:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) \
                or not e["name"].strip() \
                or ("logo" in e and e["logo"] is not None
                    and not isinstance(e["logo"], str)):
            fail(f"employer_strip.json: malformed entry: {e!r}")
            return []
        if e["name"] in seen:
            fail(f"employer_strip.json: duplicate employer {e['name']!r}")
            return []
        seen.add(e["name"])
    return strip


def emp_item_html(name, logo, n):
    """One static .emp-item, in the exact shape the strip has carried
    (logo img + hidden text fallback, or text fallback only)."""
    en = html.escape(str(name), quote=True)
    if logo:
        dims = logo_dims(logo)
        dim_attr = (f' width="{dims[0]}" height="{dims[1]}"'
                    if dims else "")
        inner = (f'<img loading="lazy" class="emp-logo" src="assets/logos/{logo}"{dim_attr} '
                 f'alt="{en} logo" decoding="async" '
                 f'onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'inline\'">'
                 f'<span class="emp-fallback" style="display:none">{en}</span>')
    else:
        inner = f'<span class="emp-fallback" style="display:inline">{en}</span>'
    return (f'<span class="emp-item" data-emp="{en}">{inner}'
            f'<small>{fmt(n)} opening{"s" if n != 1 else ""}</small></span>')


def sync_employer_strip(c, text):
    """Rebuild the homepage employer strip from the validated snapshot:
    every kept employer shows its snapshot count; zero-job employers are
    dropped (never "N openings" for zero jobs); duplicate names for one
    employer are merged into the first entry; the two marquee groups stay
    identical and the scroll duration scales with the item count so the
    scroll speed stays constant."""
    rel = "index.html"
    strip = load_employer_strip()
    if not strip:
        return text
    counts = employer_counts(c["jobs"])
    kept, seen_keys = [], set()
    dropped_zero, dropped_dup = [], []
    for e in strip:
        k = emp_key(e["name"])
        n = counts.get(k, 0)
        if n == 0:
            dropped_zero.append(e["name"])
            continue
        if k in seen_keys:
            dropped_dup.append(e["name"])
            continue
        seen_keys.add(k)
        kept.append((e["name"], e.get("logo"), n))
    if not kept:
        fail(f"{rel}: employer strip is empty after filtering — refusing "
             "to publish an empty strip")
        return text
    group = "\n".join("          " + emp_item_html(name, logo, n)
                       for name, logo, n in kept)
    duration = round(EMP_STRIP_SECONDS_PER_ITEM * len(kept))
    pat = re.compile(
        r'(<div class="emp-track" style="animation-duration:)\d+'
        r'(s">\n        <div class="emp-group">\n)(.*?)'
        r'(\n        </div>\n        <div class="emp-group">\n)(.*?)'
        r'(\n        </div>)', re.S)
    m = pat.search(text)
    if not m:
        fail(f"{rel}: employer strip (.emp-track/.emp-group) not found")
        return text
    if m.group(3) != m.group(5):
        fail(f"{rel}: the two emp-groups differ — hand-edited drift; "
             "refusing to regenerate")
        return text
    new = (m.group(1) + str(duration) + m.group(2) + group + m.group(4)
           + group + m.group(6))
    new_text = text[:m.start()] + new + text[m.end():]
    if new_text != text:
        CHANGES.append(
            f"{rel}: employer strip rebuilt from snapshot ({len(kept)} "
            f"employers, {len(dropped_zero)} zero-job dropped, "
            f"{len(dropped_dup)} duplicates merged)")
    return new_text


def sync_emp_js(c, text):
    """Keep the live JS alias map identical to EMP_ALIASES (single source
    of truth). The inline script in index.html must carry a line
    `var EMP_ALIASES = {...};` — the sync rewrites it from this dict."""
    rel = "index.html"
    aliases = json.dumps(EMP_ALIASES, sort_keys=True, separators=(",", ":"))
    want = f"    var EMP_ALIASES = {aliases};"
    pat = re.compile(r"    var EMP_ALIASES = \{[^}]*\};")
    new_text, n = pat.subn(lambda m: want, text, count=1)
    if n == 0:
        fail(f"{rel}: EMP_ALIASES line not found in the inline script")
        return text
    if new_text != text:
        CHANGES.append(f"{rel}: EMP_ALIASES regenerated "
                       f"({len(EMP_ALIASES)} aliases)")
    return new_text


# --- board card (M1 fix, 30 Nov 2026) -------------------------------------
# The four static .bc-job cards in jobs.html (#bcJobs) are the no-JS
# fallback AND the first paint before the live fetch replaces them. Until
# this fix they were hand-written leftovers from 11 Nov that no tool ever
# regenerated, while the live script that should have replaced them never
# ran (jobsPromise was scoped inside loadJobs()). The generator below
# rebuilds them from the validated snapshot with the SAME selection the
# live script makes, so the fallback and the live board can never disagree
# about which jobs are freshest.
BOARD_CARD_KEYWORD = re.compile(
    r"(aml|kyc|sanction|transaction monitoring|financial crime|compliance|due diligence)",
    re.I)
BOARD_CARD_COUNT = 4
NEW_DAYS = 2


def _parse_ts(value):
    """Parse an ISO timestamp to an aware datetime, or None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _posted_ts(job):
    dt = _parse_ts(job.get("posted_at"))
    return dt.timestamp() if dt is not None else float("-inf")


def _discovered_ts(job):
    dt = _parse_ts(job.get("discovered_at"))
    return dt.timestamp() if dt is not None else float("-inf")


AGGREGATOR_SOURCES = {"jooble", "adzuna", "jsearch", "serpapi",
                      "whatjobs", "remoteok", "muse"}
AGGREGATOR_HOSTS = ("jooble.org", "adzuna.", "foundit.", "naukri.com",
                    "indeed.", "linkedin.com/jobs")


def _employer_direct(job):
    """Featured board cards link to the employer's own career page
    (audit fix #5, 18 Dec 2026): aggregator-sourced jobs (Jooble,
    Adzuna, ...) never feature, whatever their freshness."""
    if (job.get("source") or "") in AGGREGATOR_SOURCES:
        return False
    url = (job.get("direct_url") or job.get("url") or "").lower()
    return not any(h in url for h in AGGREGATOR_HOSTS)


def board_fresh_jobs(jobs, manifest=None):
    """The jobs the board card shows: AML & KYC, not stale, keyword-matching
    title, newest-first by the canonical comparator (posted_at desc,
    discovered_at desc, id asc). Mirrors compareJobsNewestFirst in
    jobs.html; keep the two in sync. When a logo manifest is given, only
    jobs whose company has a local logo in it are shown (owner rule,
    8 Dec 2026: a company with no logo never appears in the board card),
    and at most ONE job per logo file (owner rule, 8 Dec 2026: the four
    cards must show four different companies, so the walk below takes
    each logo's freshest job and skips the rest). manifest=None keeps the
    old no-filter behaviour for the synthetic snapshots in the regression
    tests."""
    fresh = [j for j in jobs
             if j.get("course") == "aml-kyc" and not j.get("stale")
             and BOARD_CARD_KEYWORD.search(j.get("title") or "")
             and _employer_direct(j)
             and (manifest is None
                  or _logo_key(j.get("company") or "") in manifest)]
    fresh.sort(key=lambda j: (-_posted_ts(j), -_discovered_ts(j),
                              str(j.get("id") or "")))
    if manifest is None:
        return fresh[:BOARD_CARD_COUNT]
    seen = set()
    out = []
    for j in fresh:
        fname = manifest.get(_logo_key(j.get("company") or ""))
        if fname in seen:
            continue
        seen.add(fname)
        out.append(j)
        if len(out) == BOARD_CARD_COUNT:
            break
    return out


def is_new_static(posted_at, fetched_date):
    """Static-fallback 'New': posted within NEW_DAYS calendar days of the
    snapshot's fetched_at date, never in the future, never without a
    parseable date. Calendar days (not wall-clock) so generation and
    --check agree no matter when in the day they run; the live script
    (isNewPosting in jobs.html) uses wall-clock <= 48h from the reader's
    now, which agrees with this rule for every job posted today or
    yesterday and can only differ on the 2-day boundary."""
    posted = _parse_ts(posted_at)
    if posted is None:
        return False
    days = (fetched_date - posted.date()).days
    return 0 <= days <= NEW_DAYS


def _logo_key(name):
    """Mirror jobs.html logoKey(): strip parentheticals, lowercase, alnum."""
    return re.sub(r"[^a-z0-9]", "",
                  re.sub(r"\([^)]*\)", "", str(name or "")).lower())


def board_card_html(job, manifest, fetched_date):
    """One static .bc-job card, in the exact shape jobs.html has carried
    (logo span when a local logo exists, h3 title, company · city)."""
    title = html.escape(str(job.get("title") or ""), quote=True)
    company = html.escape(str(job.get("company") or "").strip(), quote=True)
    city = html.escape(str(job.get("city") or "").strip(), quote=True)
    url = html.escape(str(job.get("url") or "jobs"), quote=True)
    new = ('<span class="bc-new">New</span>'
           if is_new_static(job.get("posted_at"), fetched_date) else "")
    logo = ""
    fname = manifest.get(_logo_key(job.get("company") or ""))
    if fname:
        # Board logos render in a fixed 40x40 box (.bc-logo img),
        # so the attributes match the rendered box, not the file.
        # width/height sit right after src, as in the live markup.
        logo = (f'<span class="bc-logo"><img src="assets/logos/'
                f'{html.escape(fname, quote=True)}" width="40" height="40" alt="{company}" loading="lazy" '
                f'decoding="async"></span>')
    meta = f"<b>{company}</b>" + (f" · {city}" if city else "")
    return (f'<a class="bc-job" href="{url}" target="_blank" rel="noopener">'
            f'{logo}<span class="bc-job-text">{new}<h3>{title}</h3>'
            f'<p>{meta}</p></span></a>')


def sync_board_cards(c, text):
    """Rebuild the static #bcJobs cards in jobs.html from the snapshot."""
    rel = "jobs.html"
    manifest = {}
    man_path = os.path.join(ROOT, "assets", "logos", "manifest.json")
    if os.path.exists(man_path):
        try:
            with open(man_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except (ValueError, OSError):
            manifest = {}
    fetched = datetime.date.fromisoformat(c["fetched"])
    fresh = board_fresh_jobs(c["jobs"], manifest)
    if not fresh:
        fail(f"{rel}: no fresh AML & KYC jobs to build the board card from")
        return text
    cards = "\n".join("          " + board_card_html(j, manifest, fetched)
                       for j in fresh)
    pat = re.compile(r'(<div class="bc-jobs" id="bcJobs">\n)(.*?)(\n        </div>)', re.S)
    new_text, n = pat.subn(lambda m: m.group(1) + "\n" + cards + m.group(3),
                           text, count=1)
    if n == 0:
        fail(f"{rel}: #bcJobs block not found")
        return text
    if new_text != text:
        CHANGES.append(f"{rel}: board cards rebuilt from snapshot ({len(fresh)} jobs)")
    return new_text


def sync_jobs(c, text):
    rel = "jobs.html"
    text = set_span_text(text, rel, "data-hero-total", fmt(c["total"]), "data-hero-total")
    text = set_span_text(text, rel, "data-hero-aml", fmt(c["aml"]), "data-hero-aml")
    text = set_span_text(text, rel, "data-live-total", fmt(c["total"]), "data-live-total")
    text = set_span_text(text, rel, "data-live-aml", fmt(c["aml"]), "data-live-aml")
    text = set_counted_date(text, rel, c["date"])
    # snapshot bars: rebuild from jobs.json, sorted by count desc, so the
    # static order matches the live JS order (width = n / AML * 100, as in JS)
    pat = re.compile(r'(<div class="snap-bars">\n)(.*?)(\n          </div>)', re.S)
    row_pat = re.compile(
        r'<div class="snap-row" data-snap="([^"]+)"><span class="sn">(.*?)</span>'
        r'<span class="st"><span class="sf( amber)?" style="width:[\d.]+%"></span></span>'
        r'<span class="sv">[\d,]+</span></div>')

    def _bars(m):
        rows = []
        for rm in row_pat.finditer(m.group(2)):
            slug, label, amber = rm.group(1), rm.group(2), rm.group(3)
            n = c["by_course"].get(slug)
            if n is None:
                fail(f"{rel}: data-snap slug {slug!r} has no jobs.json count")
                return m.group(0)
            rows.append((slug, label, amber, n))
        if not rows:
            fail(f"{rel}: no data-snap rows found")
            return m.group(0)
        rows.sort(key=lambda r: -r[3])
        out = []
        for slug, label, amber, n in rows:
            w = round(n / c["aml"] * 100) if c["aml"] else 0
            out.append(
                f'            <div class="snap-row" data-snap="{slug}"><span class="sn">{label}</span>'
                f'<span class="st"><span class="sf{amber or ""}" style="width:{w}%"></span></span>'
                f'<span class="sv">{fmt(n)}</span></div>')
        return m.group(1) + "\n".join(out) + m.group(3)

    new_text, n = pat.subn(_bars, text, count=1)
    if n == 0:
        fail(f"{rel}: snap-bars block not found")
    elif new_text != text:
        CHANGES.append(f"{rel}: snapshot bars rebuilt + sorted ({len(row_pat.findall(text))} rows)")
        text = new_text
    text = sync_board_cards(c, text)
    return text


def sync_simple(c, rel):
    text = read(rel)
    text = set_span_text(text, rel, "data-live-total", fmt(c["total"]), "data-live-total", required=False)
    text = set_span_text(text, rel, "data-live-aml", fmt(c["aml"]), "data-live-aml", required=False)
    text = set_data_openings(text, rel, c["by_course"], required=False)
    text = set_fact_row_openings(text, rel, c["by_course"], required=False)
    text = set_counted_date(text, rel, c["date"], required=False)
    return text


def sync_js_map(c, rel, var):
    text = read(rel)
    lines = [f'"{s}": {c["by_course"].get(s, 0)}' for s in COURSE_OPENINGS_ORDER]
    if var == "COURSE_OPENINGS":
        # keep the file's 4-line layout (4, 4, 3, 4 entries)
        new = ("{\n  " + ", ".join(lines[:4]) + ",\n  " + ", ".join(lines[4:8])
               + ",\n  " + ", ".join(lines[8:11]) + ",\n  " + ", ".join(lines[11:])
               + "\n}")
        pat = re.compile(r'const COURSE_OPENINGS = \{[^}]*\};', re.S)
        text = replace(rel, text, pat,
                       lambda m: "const COURSE_OPENINGS = " + new + ";",
                       "COURSE_OPENINGS map")
        pat = re.compile(r"counted from jobs\.json on \d{4}-\d{2}-\d{2}")
        text = replace(rel, text, pat,
                       lambda m: f"counted from jobs.json on {c['fetched']}",
                       "COURSE_OPENINGS date comment")
    else:
        pat = re.compile(r"(const OPENINGS = \{ )[^}]*(\};)")
        new = "{ " + ", ".join(
            f"'{s}': {c['by_course'].get(s, 0)}" for s in COURSE_OPENINGS_ORDER) + " }"
        text = replace(rel, text, pat,
                       lambda m: m.group(1) + new[2:-2] + " " + m.group(2),
                       "skill-gap OPENINGS map")
    return text


def main():
    c = load()
    print(f"jobs.json: total {fmt(c['total'])}, AML {fmt(c['aml'])}, "
          f"companies {fmt(c['companies'])}, counted {c['date']}")
    sync_board_counts(c)
    files = {}
    files["index.html"] = sync_index(c, read("index.html"))
    files["index.html"] = sync_employer_strip(c, files["index.html"])
    files["index.html"] = sync_emp_js(c, files["index.html"])
    files["jobs.html"] = sync_jobs(c, read("jobs.html"))
    # courses + how-it-works + all 15 course pages (their <p data-openings>
    # count sentences are covered by set_data_openings since 30 Nov 2026,
    # and their "Live openings" fact-rows by set_fact_row_openings since
    # 4 Dec 2026 — before that the tool only matched <span>, so the
    # course-page ledes silently kept the previous day's number, and the
    # fact-rows were never synced at all, so the 4 repaired pages showed
    # a stale facts-box number beside a current lede)
    for rel in ("courses.html", "how-it-works.html", "course-aml-kyc.html",
                "course-data-science-ai.html", "course-full-stack-python.html",
                "course-servicenow.html", "course-stom.html",
                "course-power-bi.html", "course-data-analyst.html",
                "course-workday.html", "course-java-fullstack.html",
                "course-qa-testing.html", "course-ib-operations.html",
                "course-sap-fico.html", "course-web-development.html",
                "course-dotnet.html", "course-dbi.html"):
        try:
            files[rel] = sync_simple(c, rel)
        except FileNotFoundError:
            fail(f"{rel}: file not found")
    files["script.js"] = sync_js_map(c, "script.js", "COURSE_OPENINGS")
    files["skill-gap.html"] = sync_js_map(c, "skill-gap.html", "OPENINGS")
    # comparison page: the companies figure in the hiring-network row
    text = read("naukrisala-vs-career-cracker.html")
    pat = re.compile(r"[\d,]+(?= (?:companies|employers) represented)")
    new_text, n = pat.subn(fmt(c["companies"]), text)
    if n == 0:
        fail("naukrisala-vs-career-cracker.html: no companies figure found")
    elif new_text != text:
        CHANGES.append(f"naukrisala-vs-career-cracker.html: companies figure -> {fmt(c['companies'])}")
        text = new_text
    files["naukrisala-vs-career-cracker.html"] = text

    if FAILURES:
        print("FAILED — no files written:")
        for f in FAILURES:
            print("  -", f)
        sys.exit(1)
    if CHECK:
        if CHANGES:
            print("MISMATCH — files differ from jobs.json:")
            for ch in CHANGES:
                print("  -", ch)
            sys.exit(1)
        print("OK — all static counts match jobs.json")
        sys.exit(0)
    for rel, text in files.items():
        old = read(rel)
        if old != text:
            write(rel, text)
            print("updated", rel)
    if DRY:
        print("dry run — nothing written; changes that would be made:")
        for ch in CHANGES:
            print("  -", ch)
    else:
        print(f"done ({len(CHANGES)} change groups)")


if __name__ == "__main__":
    main()
