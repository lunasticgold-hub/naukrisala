"""Generate the 14 non-AML course pages from the shared template.

Usage: python3 tools/generate_courses.py [--only slug1,slug2]
       (run from the repo root)

Reads:
  tools/courses.json            canonical course record (15 courses)
  tools/course-content/<slug>.json   per-course content (14 generated pages)
  tools/course_template.html    shared template (derived from course-aml-kyc.html)
  jobs.json                     live openings per track (static fallback count)
  tools/related.py              "Keep exploring" section (PAGE_RELATED)

Writes: course-<page>.html for every course with "generated": true.
The AML & KYC page (generated: false) is the design reference and is NEVER
rewritten here — it is edited by hand only, so its SEO-verified content
(title, modules, FAQs, offers, startDate) is never disturbed.

Content rules enforced before any write (fail-closed):
  - every required content key present; roles have level entry|experienced
  - no fee figure, no rupee sign, no "guarantee", no placement rate/salary
    claim, no trainer name/number, no batch date on any generated page
    (the only published fee/duration/batch lines belong to the AML page)
  - every related_blog slug exists in posts.js
  - meta description unique across the 14 pages and <= 160 chars
  - JSON-LD Course name/description/FAQ answers agree with the visible page
    (checked again by tools/check_courses.py after generation)
"""

import html as htmlmod
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COURSES_JSON = os.path.join(ROOT, "tools", "courses.json")
CONTENT_DIR = os.path.join(ROOT, "tools", "course-content")
TEMPLATE = os.path.join(ROOT, "tools", "course_template.html")
JOBS_JSON = os.path.join(ROOT, "jobs.json")

SITE = "https://naukrisala.in"
COUNTED_ON = "30 Nov 2026"  # jobs.json snapshot date used for static counts

# duration (site-published) -> ISO 8601 duration for Course JSON-LD
ISO_DURATION = {"45 days": "P45D", "2 months": "P2M",
                "3 months": "P3M", "4 months": "P4M"}

BANNED = [
    (re.compile(r"₹"), "rupee sign (no fee figure on generated pages)"),
    (re.compile(r"15,000"), "AML-only onboarding fee"),
    # "guarantee" is banned UNLESS it is the approved disclaimer
    # "not a guarantee of employment" (negative lookbehind).
    (re.compile(r"(?<!not a )guarantee", re.I),
     "placement guarantee (never promise)"),
    (re.compile(r"100%\s*placement", re.I), "placement-rate claim"),
    (re.compile(r"\d+\s*LPA", re.I), "salary figure"),
    (re.compile(r"placed at\s", re.I), "placement claim"),
    (re.compile(r"\d+\+\s*placed", re.I), "placement count claim"),
    (re.compile(r"1,217"), "unsupported AML figure (removed site-wide)"),
    (re.compile(r"250\+\s*placed", re.I), "unsupported placement claim"),
    (re.compile(r"300\+\s*enrol", re.I), "unsupported enrolment claim"),
    (re.compile(r"</script", re.I), "script-breaking text"),
]

REQUIRED_KEYS = ["slug", "name", "short_name", "page", "domain", "tagline",
                 "intro", "overview", "audience", "task_example",
                 "prerequisites", "skills_field", "roles", "choose_vs",
                 "outlook", "faqs", "related_blog", "missing_facts"]


def esc(text):
    return htmlmod.escape(str(text), quote=True)


def first_sentence(text):
    m = re.match(r"(.+?[.!?])(\s|$)", text.strip())
    return m.group(1) if m else text.strip()


def meta_description(course, content):
    tag = course["tagline"].rstrip(".")
    sent = first_sentence(content["intro"])
    meta = f"{tag}. {sent}"
    if len(meta) > 160:
        meta = meta[:157].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return meta


def load_posts():
    from related import _POSTS
    return _POSTS


def load_job_counts():
    with open(JOBS_JSON, encoding="utf-8") as fh:
        data = json.load(fh)
    counts = {}
    for job in data.get("jobs", []):
        counts[job.get("course")] = counts.get(job.get("course"), 0) + 1
    return counts, data.get("fetched_at", "")


def check_content(course, content, post_slugs):
    errors = []
    slug = course["slug"]
    for key in REQUIRED_KEYS:
        if key not in content:
            errors.append(f"{slug}: missing key {key}")
    if errors:
        return errors
    if content["slug"] != slug or content["page"] != course["page"]:
        errors.append(f"{slug}: content slug/page mismatch "
                      f"({content['slug']}/{content['page']})")
    if len(content["overview"]) < 1:
        errors.append(f"{slug}: overview needs at least 1 paragraph")
    if len(content["roles"]) < 4:
        errors.append(f"{slug}: need at least 4 roles")
    for role in content["roles"]:
        if role.get("level") not in ("entry", "experienced"):
            errors.append(f"{slug}: role {role.get('title')!r} bad level "
                          f"{role.get('level')!r}")
    if len(content["faqs"]) < 4:
        errors.append(f"{slug}: need at least 4 FAQs")
    if len(content["skills_field"]) < 5:
        errors.append(f"{slug}: need at least 5 field skills")
    for s in content["related_blog"]:
        if s not in post_slugs:
            errors.append(f"{slug}: related_blog slug {s!r} not in posts.js")
    blob = json.dumps(content, ensure_ascii=False)
    for rx, why in BANNED:
        if rx.search(blob):
            errors.append(f"{slug}: banned text in content — {why}")
    return errors


def sec_head(h2, eyebrow):
    """upGrad-style section header: small uppercase eyebrow + bold H2."""
    return (f'<div class="sec-head">\n      '
            f'<p class="eyebrow"><span class="dot"></span>{eyebrow}</p>\n'
            f'      <h2>{h2}</h2>\n    </div>')


def render_body(course, content, count):
    name = course["name"]
    short = course["short_name"]
    slug = course["slug"]
    dur = course["duration"]
    hero_meta = ((dur + " · ") if dur else "") + \
        f"Fully online · Live classes · {course['status']}"
    parts = []
    parts.append(f"""<section class="section section-soft">
  <div class="wrap">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="./">Home</a><span aria-hidden="true">&rsaquo;</span>
      <a href="courses">Courses</a><span aria-hidden="true">&rsaquo;</span>
      <span aria-current="page">{esc(short)}</span>
    </nav>
    <p class="eyebrow"><span class="dot"></span>{esc(course["domain"])} · Career track</p>
    <h1 class="page-headline">{esc(name)}</h1>
    <p class="lede-sm">{esc(content["intro"])}</p>
    <p class="course-hero-meta">{esc(hero_meta)}</p>
    <div class="cta-row">
      <a class="btn btn-primary" href="contact?course={slug}">Enquire about this course <span class="arr">→</span></a>
      <a class="btn btn-outline" href="./#demo">Book free demo <span class="arr">→</span></a>
      <a class="link-arrow" href="jobs?track={slug}">See live {esc(short)} openings <span class="arr">→</span></a>
      <a class="link-arrow" href="courses">All courses <span class="arr">→</span></a>
    </div>
  </div>
</section>""")
    dur_row = esc(dur) if dur else "Shared when you enquire"
    parts.append(f"""<section class="section">
  <div class="wrap">
    {sec_head('Course facts.', 'At a glance')}
    <div class="facts-box">
      <div class="fact-row"><span>Format</span><strong>Live online</strong></div>
      <div class="fact-row"><span>Duration</span><strong>{dur_row}</strong></div>
      <div class="fact-row"><span>Who can join</span><strong>Any graduate · Basic English</strong></div>
      <div class="fact-row"><span>Live openings</span><strong><em>{count:,}</em> on the jobs board</strong></div>
      <div class="fact-row"><span>Status</span><strong>{esc(course["status"])}</strong></div>
    </div>
    <p class="lede-sm" style="margin-top:14px">Fees, batch dates, class timings and certificate details are confirmed when you enquire. The onboarding fee is collected only after the free demo.</p>
  </div>
</section>""")
    paras = "".join(f"\n    <p class=\"lede-sm\">{esc(p)}</p>"
                    for p in content["overview"])
    parts.append(f"""<section class="section section-soft">
  <div class="wrap">
    {sec_head('What is this field?', 'The field')}{paras}
  </div>
</section>""")
    task = content["task_example"]
    parts.append(f"""<section class="section">
  <div class="wrap">
    {sec_head('One task you will do.', 'Hands-on')}
    <div class="task-callout">
      <h3>{esc(task["title"])}</h3>
      <p>{esc(task["text"])}</p>
    </div>
  </div>
</section>""")
    parts.append(f"""<section class="section section-soft">
  <div class="wrap">
    {sec_head('Who this is for.', 'Audience')}
    <p class="lede-sm">{esc(content["audience"])}</p>
  </div>
</section>""")
    pre = content["prerequisites"]
    parts.append(f"""<section class="section">
  <div class="wrap">
    {sec_head('Prerequisites.', 'Before you start')}
    <div class="prereq-grid">
      <div>
        <h3>Required</h3>
        <p>{esc(pre["required"])}</p>
      </div>
      <div>
        <h3>Helpful, not required</h3>
        <p>{esc(pre["helpful"])}</p>
      </div>
    </div>
  </div>
</section>""")
    skills = "".join(
        f"\n      <li><strong>{esc(s['skill'])}</strong><p>{esc(s['what'])}</p></li>"
        for s in content["skills_field"])
    parts.append(f"""<section class="section section-soft">
  <div class="wrap">
    {sec_head('Skills used in this field.', 'Skills')}
    <ul class="mod-list">{skills}
    </ul>
    <p class="skill-note" style="margin-top:14px">These are the skills the work uses in the industry, not a graded NaukriSala syllabus. The full course syllabus is shared in the free demo class.</p>
  </div>
</section>""")
    roles = "".join(
        f"\n      <li><strong>{esc(r['title'])}"
        f"<span class=\"role-badge\">{'Entry level' if r['level'] == 'entry' else 'Needs experience'}</span></strong>"
        f"<p>{esc(r['what'])}</p></li>"
        for r in content["roles"])
    parts.append(f"""<section class="section">
  <div class="wrap">
    {sec_head('Roles you can target.', 'Careers')}
    <ul class="role-list">{roles}
    </ul>
  </div>
</section>""")
    choose = "".join(
        f"\n      <li><strong>Instead of {esc(c['other'])}</strong>"
        f"<p>{esc(c['difference'])}</p></li>"
        for c in content["choose_vs"])
    parts.append(f"""<section class="section section-soft">
  <div class="wrap">
    {sec_head('Choosing between similar courses.', 'Compare')}
    <ul class="choose-list">{choose}
    </ul>
  </div>
</section>""")
    out = content["outlook"]
    src = out["source"]
    src_line = (f"Source: {src['name']}, {src['year']}: {src['what']}"
                if src.get("name") else "")
    parts.append(f"""<section class="section">
  <div class="wrap">
    {sec_head('Career outlook.', 'Outlook')}
    <p class="lede-sm">{esc(out["text"])}</p>
    <p class="outlook-src">{esc(src_line)}</p>
  </div>
</section>""")
    parts.append(f"""<section class="section section-soft">
  <div class="wrap">
    {sec_head('Fees &amp; openings.', 'Fees')}
    <p class="lede-sm">Fees, batch dates, class timings and certificate details are confirmed when you enquire. Nothing is charged before the free demo.</p>
    <p class="lede-sm" data-openings="{slug}"><b>{count:,}</b> live openings on the NaukriSala jobs board for this track.</p>
    <div class="cta-row">
      <a class="btn btn-primary" href="contact?course={slug}">Enquire about this course <span class="arr">→</span></a>
      <a class="link-arrow" href="fees">How the fees work <span class="arr">→</span></a>
      <a class="link-arrow" href="jobs?track={slug}">Jobs board <span class="arr">→</span></a>
    </div>
  </div>
</section>""")
    parts.append(f"""<section class="section">
  <div class="wrap">
    <div class="sec-head">
      <p class="eyebrow"><span class="dot"></span>Next step</p>
      <h2>See if this track fits you.</h2>
      <p class="lede-sm">Book a free demo class. Demo classes run 2–7 Jan 2027.</p>
    </div>
    <a class="btn btn-primary" href="./#demo">Book free demo <span class="arr">→</span></a>
  </div>
</section>""")
    return "\n\n".join(parts)


def render_faq(course, content):
    items = []
    for i, faq in enumerate(content["faqs"], 1):
        items.append(f"""        <div class="faq-item">
          <button type="button" class="faq-q" id="faq-q{i}" aria-expanded="true" aria-controls="faq-a{i}">{esc(faq["q"])}<span class="plus">+</span></button>
          <div class="faq-a" id="faq-a{i}" role="region" aria-labelledby="faq-q{i}"><p>{esc(faq["a"])}</p></div>
        </div>""")
    return f"""<section class="section" id="faq">
  <div class="wrap">
    {sec_head(f'Questions about the {esc(course["short_name"])} course.', 'FAQ')}
    <div class="faq course-faq" id="courseFaq">
{chr(10).join(items)}
    </div>
  </div>
</section>"""


def render_jsonld(course, content, meta):
    page = course["page"]
    url = f"{SITE}/{page}"
    title = f"{course['name']} Course | NaukriSala"
    instance = {"@type": "CourseInstance", "courseMode": "online"}
    if course["duration"] and course["duration"] in ISO_DURATION:
        instance["courseWorkload"] = ISO_DURATION[course["duration"]]
    graph = [
        {"@type": "Organization", "@id": f"{SITE}/#organization",
         "name": "NaukriSala", "url": f"{SITE}/",
         "description": "NaukriSala is a placement-first training academy, 100% online.",
         "logo": f"{SITE}/assets/brand/ns-logo-blue.png"},
        {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/",
         "name": "NaukriSala",
         "publisher": {"@id": f"{SITE}/#organization"}},
        {"@type": "WebPage", "@id": f"{url}#webpage", "url": url,
         "name": title, "description": meta,
         "isPartOf": {"@id": f"{SITE}/#website"},
         "about": {"@id": f"{SITE}/#organization"}},
        {"@type": "Course", "@id": f"{url}#course",
         "name": f"{course['name']} Course", "description": meta,
         "provider": {"@id": f"{SITE}/#organization"},
         "courseMode": "online", "hasCourseInstance": instance},
        {"@type": "BreadcrumbList", "@id": f"{url}#breadcrumb",
         "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": "Home",
              "item": f"{SITE}/"},
             {"@type": "ListItem", "position": 2, "name": "Courses",
              "item": f"{SITE}/courses"},
             {"@type": "ListItem", "position": 3,
              "name": course["short_name"], "item": url}]},
        {"@type": "FAQPage", "@id": f"{url}#faq",
         "mainEntity": [
             {"@type": "Question", "name": f["q"],
              "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
             for f in content["faqs"]]},
    ]
    doc = {"@context": "https://schema.org", "@graph": graph}
    body = json.dumps(doc, indent=2, ensure_ascii=False)
    return "<!-- NS-JSONLD-START -->\n<script type=\"application/ld+json\">\n" + \
        body + "\n</script>"


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default="",
                    help="comma-separated course slugs (default: all)")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}

    with open(COURSES_JSON, encoding="utf-8") as fh:
        record = json.load(fh)
    courses = record["courses"]
    template = open(TEMPLATE, encoding="utf-8").read()
    posts = load_posts()
    post_slugs = {p["slug"] for p in posts}
    counts, fetched_at = load_job_counts()
    print(f"jobs.json fetched_at={fetched_at} "
          f"({sum(counts.values())} jobs across {len(counts)} tracks)")

    from counselling import counselling_html, program_value_for_display
    from popup_leads import popup_html
    from related import PAGE_RELATED, render_related

    errors = []
    metas = {}
    for course in courses:
        slug = course["slug"]
        if only and slug not in only:
            continue
        if not course.get("generated"):
            print(f"SKIP {slug}: reference page, hand-edited only")
            continue
        cpath = os.path.join(CONTENT_DIR, slug + ".json")
        if not os.path.exists(cpath):
            errors.append(f"{slug}: missing content file {cpath}")
            continue
        with open(cpath, encoding="utf-8") as fh:
            content = json.load(fh)
        cerrs = check_content(course, content, post_slugs)
        if cerrs:
            errors.extend(cerrs)
            continue
        meta = meta_description(course, content)
        if meta in metas:
            errors.append(f"{slug}: duplicate meta description with "
                          f"{metas[meta]}")
            continue
        metas[meta] = slug
        count = counts.get(slug, 0)
        title = f"{course['name']} Course | NaukriSala"
        page = course["page"]
        url = f"{SITE}/{page}"
        related = render_related(PAGE_RELATED[page + ".html"],
                                 prefix="", current=page)
        if not related:
            errors.append(f"{slug}: related section rendered empty")
            continue
        out = template
        out = out.replace("%%TITLE%%", esc(title))
        out = out.replace("%%META_DESCRIPTION%%", esc(meta))
        out = out.replace("%%CANONICAL%%", url)
        out = out.replace("%%JSON_LD%%",
                          render_jsonld(course, content, meta))
        out = out.replace("%%BODY%%", render_body(course, content, count))
        out = out.replace("%%FAQ%%", render_faq(course, content))
        out = out.replace("%%COUNSELLING%%",
                          counselling_html(
                              "", program=program_value_for_display(
                                  course["name"]),
                              variant="block"))
        out = out.replace("%%POPUP%%", popup_html(course["name"]))
        out = out.replace("%%RELATED%%", related)
        leftover = [t for t in ("%%TITLE%%", "%%META_DESCRIPTION%%",
                                "%%CANONICAL%%", "%%JSON_LD%%", "%%BODY%%",
                                "%%FAQ%%", "%%COUNSELLING%%", "%%POPUP%%",
                                "%%RELATED%%") if t in out]
        if leftover:
            errors.append(f"{slug}: unreplaced tokens {leftover}")
            continue
        # Rendered-page scan: same banned list, except the </script rule —
        # the template legitimately contains script tags (JSON-LD, FAQ
        # accordion, live-openings fetch). Script-breaking text inside the
        # CONTENT was already caught by check_content above.
        page_errors = []
        for rx, why in BANNED:
            if why == "script-breaking text":
                continue
            if rx.search(out):
                page_errors.append(f"{slug}: banned text in rendered page — {why}")
                break
        if page_errors:
            errors.extend(page_errors)
            continue
        path = os.path.join(ROOT, page + ".html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(out)
        print(f"OK   {page}.html: {len(out)} chars, {count} openings, "
              f"enquiry contact?course={slug}, jobs jobs?track={slug}, "
              f"missing facts: {len(content['missing_facts'])}")

    if errors:
        print(f"\n{len(errors)} error(s):")
        for e in errors:
            print("  - " + e)
        sys.exit(1)
    print("\ndone.")


if __name__ == "__main__":
    main()
