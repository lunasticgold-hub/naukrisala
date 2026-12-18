"""Shared lead-capture popup (2026-12-04, v4 redesign 2026-12-05).

ONE component used by the course generator (tools/generate_courses.py),
so the popup cannot drift between course pages. It shows a SINGLE
white-panel modal and posts to an Apps Script web app that creates
exactly one Google Form response.

2026-12-18 (audit fix #5): the closing homepage demo form was
removed, leaving this popup as the only demo-booking route, so the
form was cut from 7 required fields to 3 (full name, mobile number,
course of interest as a select with AML & KYC first) plus optional
email and a required consent checkbox. The removed questions (job
title, graduation year, total work experience, current profile) are
sent empty; the Apps Script handler and the Google Form treat them
(and email) as optional. Triggers (popup-leads.js): explicit
"Book free demo" clicks always open it; auto-open is once per
session on desktop exit intent or 60% scroll on mobile, never on a
timer, and never again after dismissal in the same session.

v4 (2026-12-05, user-approved): the left blue panel is GONE entirely
(no dark-navy/blue panel, no Folded N logo, no pill, no subtext).
The modal is one white card (~520px) with the main heading
"Find the Right Course for You", the subheading "Talk to Our
Advisor", then the form. The Company field was REMOVED 2026-12-05
(form + Apps Script updated to match); do not re-add it.

2026-12-08: graduation year changed from a dropdown to a short
answer (the user types the year); "Total work experience" and
"Current profile" added as required short-answer fields, in that
order after graduation year. Field order and titles must match the
Google Form's questions EXACTLY - the Apps Script endpoint
(tools/popup-leads-apps-script/Code.gs) submits them verbatim by
title. Source of truth: the form "NaukriSala - Course Popup Leads"
(formId 1dvB5-XeH_i7d3k-VXIb0G0WxGwCtvHrErYBSbQa8jU0).

Submission endpoint: POPUP_ENDPOINT is the SINGLE configuration
point - the Apps Script web app URL (/exec). Empty = unconfigured:
the popup then shows a recoverable error and keeps the visitor's
entries. Wiring order: deploy the script (see
tools/popup-leads-apps-script/DEPLOY.md), paste its /exec URL here,
re-run the generator, hand-add the same markup to course-aml-kyc.html
(it is hand-edited, never regenerated), deploy. Never put a
formResponse/entry.* URL here.

The popup markup is only included on course pages + the homepage
(+ jobs). Other pages' "Book free demo" links point at /#demo,
which opens this popup on arrival. Since 2026-12-18 the floating
"Chat with us" / "Call me back" buttons (contact-float.js) open
this same popup in chat/callback mode on every page: on pages
without static markup, contact-float.js lazy-loads popup-leads.js,
which injects identical markup (no auto-open there). The
preference radios and honeypot below are also injected by
popup-leads.js into older static markup, so pages do not need
regenerating for them; keep this template, the injected markup in
popup-leads.js and POPUP_ENDPOINT in sync.
"""

import html

# The Apps Script web app that creates a real Google Form response
# server-side and returns JSON {ok:true} only after it is recorded.
# Deployed 2026-12-04 (project "NaukriSala popup-leads handler");
# smoke-tested GET ok:true; end-to-end POST verified (1 response,
# all 8 values correct, dedupe + bad-phone produced no extra rows).
# NOTE: the script is redeployed after the 2026-12-05 Company removal;
# POPUP_ENDPOINT is updated to the new /exec URL when that lands.
POPUP_ENDPOINT = "https://script.google.com/macros/s/AKfycbxi_19gil99GmgX1uL3GlLpClVKBgzSP97sNABsPQd3GAXn-2F-HwrPcXOVV4ZbSTY2/exec"

# Copy rules (standing order): natural, direct, no corporate fluff,
# and NO em dashes anywhere in the popup copy.
POPUP_HEADING = "Find the Right Course for You"
POPUP_FORM_TITLE = "Talk to Our Advisor"
POPUP_SUBMIT = "REQUEST A CALL"

# Course-of-interest options (slug, display name), AML & KYC first.
# Display names match tools/courses.json and the values already
# recorded as the lead's Course; popup-leads.js preselects the
# page's course from the overlay's data-course (slug or name).
POPUP_COURSES = [
    ("aml-kyc", "AML & KYC Analyst"),
    ("servicenow", "ServiceNow Developer"),
    ("data-science-ai", "Data Science & AI Engineering"),
    ("stom", "STOM: Service Transition & Ops"),
    ("power-bi", "Power BI Developer"),
    ("data-analyst", "Data Analyst"),
    ("workday", "Workday Consultant"),
    ("python-fullstack", "Full Stack Python"),
    ("java-fullstack", "Full Stack Java Developer"),
    ("qa-testing", "Software Testing (QA)"),
    ("ib-operations", "Investment Banking Operations"),
    ("sap-fico", "SAP FICO (S/4HANA Finance)"),
    ("web-dev", "Web Development"),
    ("dotnet", ".NET Developer"),
    ("dbi", "Database & Business Intelligence"),
]


def popup_html(course_name, trigger=None):
    """The popup modal markup for one page.

    course_name: the course's display name (e.g. "AML & KYC Analyst")
      - auto-captured with every submission so each lead is tagged.
      The homepage uses "Homepage". The page URL is captured by
      popup-leads.js from location.href.
    trigger: None for course pages or "home" for the homepage
      (arrivals via /#demo open the popup; auto-open rules are the
      same everywhere since 2026-12-18).
    """
    course = html.escape(course_name, quote=True)
    endpoint = html.escape(POPUP_ENDPOINT, quote=True)
    trig = f' data-trigger="{html.escape(trigger, quote=True)}"' if trigger else ""
    options = "".join(
        f'<option value="{html.escape(name, quote=True)}" '
        f'data-slug="{html.escape(slug, quote=True)}">'
        f'{html.escape(name)}</option>'
        for slug, name in POPUP_COURSES)
    return f"""<div class="popup-leads-overlay" id="popupLeads" hidden role="dialog" aria-modal="true" aria-labelledby="popupLeadsTitle" data-course="{course}" data-endpoint="{endpoint}"{trig}>
  <div class="popup-leads-modal">
    <button type="button" class="popup-leads-close" id="popupLeadsClose" aria-label="Close">&times;</button>
    <div class="popup-leads-right">
      <h2 class="popup-leads-heading" id="popupLeadsTitle" tabindex="-1">{html.escape(POPUP_HEADING)}</h2>
      <h3 class="popup-leads-form-title">{html.escape(POPUP_FORM_TITLE)}</h3>
      <p class="popup-leads-status" id="popupLeadsStatus" role="status" aria-live="polite" tabindex="-1" hidden></p>
      <form class="popup-leads-form" id="popupLeadsForm" novalidate>
        <div class="field"><label for="pl-name">Full name <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-name" name="name" type="text" required autocomplete="name" aria-describedby="pl-name-error" placeholder="Your full name"><p class="field-error" id="pl-name-error" hidden></p></div>
        <div class="field"><label for="pl-phone">Mobile number <span class="required-mark" aria-hidden="true">*</span></label><div class="phone-row"><span class="phone-cc" aria-hidden="true">+91</span><input id="pl-phone" name="phone" type="tel" inputmode="numeric" required autocomplete="tel-national" aria-describedby="pl-phone-error" placeholder="98765 43210"></div><p class="field-error" id="pl-phone-error" hidden></p></div>
        <div class="field"><label for="pl-course">Course of interest <span class="required-mark" aria-hidden="true">*</span></label><select id="pl-course" name="course" required aria-describedby="pl-course-error">{options}</select><p class="field-error" id="pl-course-error" hidden></p></div>
        <div class="field"><label for="pl-email">Email (optional)</label><input id="pl-email" name="email" type="email" autocomplete="email" aria-describedby="pl-email-error" placeholder="you@example.com"><p class="field-error" id="pl-email-error" hidden></p></div>
        <fieldset class="field pref-field"><legend>Preferred way to contact (optional)</legend><div class="pref-options"><label class="pref-label" for="pl-pref-phone"><input id="pl-pref-phone" name="preferredContact" type="radio" value="Phone call"> Phone call</label><label class="pref-label" for="pl-pref-whatsapp"><input id="pl-pref-whatsapp" name="preferredContact" type="radio" value="WhatsApp"> WhatsApp</label></div></fieldset>
        <div class="field consent-field"><label class="consent-label" for="pl-consent"><input id="pl-consent" name="consent" type="checkbox" required aria-describedby="pl-consent-error"><span>I agree to be contacted by NaukriSala via call, email, WhatsApp or SMS, and I accept the <a href="terms">Terms of Service</a> and <a href="privacy">Privacy Policy</a>. <span class="required-mark" aria-hidden="true">*</span></span></label><p class="field-error" id="pl-consent-error" hidden></p></div>
        <div class="pl-honeypot" aria-hidden="true"><label>Company website<input id="pl-company-website" name="company_website" type="text" tabindex="-1" autocomplete="off"></label></div>
        <button type="submit" class="btn btn-primary popup-leads-submit" id="popupLeadsSubmit">{html.escape(POPUP_SUBMIT)} <span class="arr" aria-hidden="true">&rarr;</span></button>
      </form>
      <div class="popup-leads-success" id="popupLeadsSuccess" hidden>
        <p class="popup-leads-success-title" id="popupLeadsSuccessTitle">Thanks.</p>
        <p class="popup-leads-success-text"><a class="popup-leads-success-wa" href="https://wa.me/918120694235?text=Hi%20NaukriSala!%20I%20have%20a%20question." target="_blank" rel="noopener">Prefer to message us now? Open WhatsApp</a></p>
        <button type="button" class="btn btn-primary popup-leads-success-close" id="popupLeadsSuccessClose">Done</button>
      </div>
    </div>
  </div>
</div>"""
