#!/usr/bin/env python3
"""Regression checks for the 1 Jan 2027 phone-view audit remediation.

Static checks only (no browser): each of the 18 audit issues that can be
verified from source is asserted here so a future edit cannot silently
reintroduce it. Run: python3 tools/check_mobile_remediation.py
Exit 1 with a list of failures, 0 when all pass.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def check(name, ok):
    if not ok:
        fails.append(name)


# 1. Batch 9 badge date is 14 Jan everywhere, never 10 Jan
for p in ["index.html", "script.js", "tools/courses.json", "courses.html"]:
    check(f"1 badge date {p}", "Begins 10 Jan" not in read(p))
check("1 badge 14 Jan index", "Begins 14 Jan" in read("index.html"))

# 2. Consent: pref fieldset inserted before wrapper, never inside it
cj = read("counselling.js")
check("2 consent selector", ".consent-field, .field-consent" in cj)
check("2 consent not inside", "consentField.parentNode.insertBefore(pref, consentField)" in cj)
check("2 course pages", len(glob.glob(os.path.join(ROOT, "course-*.html"))) == 15)

# 3/4. Header nowrap, wordmark hidden on phones, Contact+Fees in menu, aria
css = read("styles.css")
check("3 nav btn nowrap", ".nav-cta .btn{white-space:nowrap}" in css)
check("3 wordmark hidden", ".nav .brand-word{display:none}" in css)
for f in glob.glob(os.path.join(ROOT, "*.html")) + \
        glob.glob(os.path.join(ROOT, "blog/*.html")) + \
        glob.glob(os.path.join(ROOT, "authors/*.html")):
    s = open(f, encoding="utf-8").read()
    m = re.search(r'<nav class="nav-links" id="navLinks">(.*?)</nav>', s, re.S)
    if m:
        check(f"4 menu contact/fees {os.path.basename(f)}",
              ">Contact</a>" in m.group(1) and ">Fees</a>" in m.group(1))
        check(f"4 aria-expanded {os.path.basename(f)}",
              'aria-expanded="false" aria-controls="navLinks"' in s)

# 5. Demo popup context; auto-open generic
pj = read("popup-leads.js")
check("5 demo heading", "Book your free demo, 7" in pj and "Book my demo" in pj)
check("5 auto-open generic", pj.count("openPopup(null, 'generic')") == 3)
check("5 demo click mode", "openPopup(link, 'demo')" in pj)

# 6. Floating bar/chat reveal after first screen on phones
cf = read("contact-float.js")
check("6 scroll reveal", "ns-bar-show" in cf and "cf-scroll-hidden" in cf)
check("6 bar transform", ".sticky-cta.ns-bar-show{transform:none}" in css)

# 7. Guide sentences not above FAQ headings; heading spacing
for f in glob.glob(os.path.join(ROOT, "*.html")):
    s = open(f, encoding="utf-8").read()
    check(f"7 guide above faq {os.path.basename(f)}",
          not re.search(r'<div class="sec-head">\s*(?:<p>.*?</p>\s*)+<h2>', s, re.S))
check("7 heading spacing", "main p+h2,main ul+h2,main ol+h2{margin-top:40px}" in css)

# 8. Filename wrap + footer mark fit
check("8 filename wrap", "overflow-wrap:anywhere" in read("ai-tools.html"))
check("8 foot-mark fit", ".foot-mark{font-size:clamp(56px,13.5vw,210px)" in css)

# 9. Form fields 16px
check("9 counselling 16px", ".field input,.field select{font:500 16px" in read("counselling.css"))

# 10. Jobs: gate hard exclusions, tag size, dropdown shrink, ref snippets, counts
gate = read("fetch_ats.py")
for w in ["devops", "sales", "medical device", "trade compliance"]:
    check(f"10 gate excludes {w}", w in gate)
jobs = read("jobs.html")
check("10 job tag 12px", ".job-tag{align-self:flex-start;font:700 12px" in jobs)
check("10 dropdown shrink", ".ctl{flex:1 1 140px;min-width:0}" in jobs)
check("10 ref snippet hidden", "Reference-number-only" in jobs)
check("10 hero one source", "India-visible set the listing" in jobs)
data = json.load(open(os.path.join(ROOT, "jobs.json")))
aml_titles = [j["title"].lower() for j in data["jobs"] if j.get("course") == "aml-kyc"]
for bad in ["devops", "medical device", "trade compliance", "enterprise sales"]:
    check(f"10 no {bad} in AML", not any(bad in t for t in aml_titles))

# 11. Skill Gap button visible
check("11 skill-gap outline", 'btn btn-outline" href="courses">Course details' in read("skill-gap.html"))

# 12. Course CTA hierarchy; Pay only in AML fees section
for f in glob.glob(os.path.join(ROOT, "course-*.html")):
    s = open(f, encoding="utf-8").read()
    m = re.search(r'<div class="cta-row">(.*?)</div>', s, re.S)
    primaries = re.findall(r'btn btn-primary"[^>]*>([^<]+)', m.group(1)) if m else []
    check(f"12 one primary {os.path.basename(f)}",
          primaries == ["Book free demo "])
aml = read("course-aml-kyc.html")
check("12 pay in fees", aml.count("Pay ₹15,000") == 1 and
      aml.index("Pay ₹15,000") > aml.index("<h2>Fees.</h2>"))

# 13. Partner logos capped at 12 with See all
check("13 partner cap", ".partner-strip:not(.partner-expanded) span:nth-child(n+13){display:none}" in css)
check("13 see all", 'id="partnerMore"' in read("index.html"))

# 14. Course count + employer date
vs = read("naukrisala-vs-career-cracker.html")
check("14 fifteen courses", "15 course pages across 15 career tracks" in vs)
check("14 employer date", "counted 30 November" not in vs)

# 15. Step badges nowrap
check("15 step nowrap", ".step-n{display:inline-flex;align-items:center;white-space:nowrap" in read("apply.html"))

# 16. Author load more; jobs paginates
check("16 author load more", 'id="authorMore"' in read("authors/abhigyan-rai.html"))
check("16 jobs per page", "PER_PAGE = 50" in jobs)

# 17. Small text / tap areas
check("17 course badge 12px", ".course-status,.course-flag{font-size:12px" in css)
check("17 read article tap", ".blog-more{display:inline-flex;align-items:center;min-height:44px" in css)
check("17 bar close tap", ".sticky-cta-close{min-width:44px;min-height:44px" in css)

# 18. Brand link colour in main
check("18 brand links", "main p a,main li a{color:var(--brand-blue)}" in css)

if fails:
    print("FAIL mobile remediation checks:")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("OK — all mobile remediation checks pass")
