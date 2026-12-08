"""Shared lead-capture popup (2026-12-04, v4 redesign 2026-12-05).

ONE component used by the course generator (tools/generate_courses.py),
so the popup cannot drift between course pages. It shows a SINGLE
white-panel modal, collects 7 fields, and posts them (plus the course
name and page URL, auto-captured) to an Apps Script web app that
creates exactly one Google Form response.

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

Triggers (popup-leads.js), once per session (sessionStorage), close
button + click-outside + Escape to dismiss:
  - course pages (default): ~4 seconds after the page opens.
  - homepage (data-trigger="home"): 30 seconds on the page OR
    scrolled past ~50%, whichever comes first.
The popup markup is only included on course pages + the homepage,
so it never appears elsewhere.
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
POPUP_NOTE = ("By submitting this form, you agree to our Terms of "
              "Service & Privacy Policy and to be contacted by us via "
              "Call/Email/WhatsApp/SMS.")


def popup_html(course_name, trigger=None):
    """The popup modal markup for one page.

    course_name: the course's display name (e.g. "AML & KYC Analyst")
      - auto-captured with every submission so each lead is tagged.
      The homepage uses "Homepage". The page URL is captured by
      popup-leads.js from location.href.
    trigger: None for course pages (~4s trigger) or "home" for the
      homepage (30s OR scrolled past ~50%).
    """
    course = html.escape(course_name, quote=True)
    endpoint = html.escape(POPUP_ENDPOINT, quote=True)
    trig = f' data-trigger="{html.escape(trigger, quote=True)}"' if trigger else ""
    return f"""<div class="popup-leads-overlay" id="popupLeads" hidden role="dialog" aria-modal="true" aria-labelledby="popupLeadsTitle" data-course="{course}" data-endpoint="{endpoint}"{trig}>
  <div class="popup-leads-modal">
    <button type="button" class="popup-leads-close" id="popupLeadsClose" aria-label="Close">&times;</button>
    <div class="popup-leads-right">
      <h2 class="popup-leads-heading" id="popupLeadsTitle">{html.escape(POPUP_HEADING)}</h2>
      <h3 class="popup-leads-form-title">{html.escape(POPUP_FORM_TITLE)}</h3>
      <p class="popup-leads-status" id="popupLeadsStatus" role="status" aria-live="polite" tabindex="-1" hidden></p>
      <form class="popup-leads-form" id="popupLeadsForm" novalidate>
        <div class="field"><label for="pl-name">Name <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-name" name="name" type="text" required autocomplete="name" aria-describedby="pl-name-error" placeholder="Your full name"><p class="field-error" id="pl-name-error" hidden></p></div>
        <div class="field"><label for="pl-email">Email <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-email" name="email" type="email" required autocomplete="email" aria-describedby="pl-email-error" placeholder="you@example.com"><p class="field-error" id="pl-email-error" hidden></p></div>
        <div class="field"><label for="pl-phone">Phone number <span class="required-mark" aria-hidden="true">*</span></label><div class="phone-row"><span class="phone-cc" aria-hidden="true">+91</span><input id="pl-phone" name="phone" type="tel" inputmode="numeric" required autocomplete="tel-national" aria-describedby="pl-phone-error" placeholder="98765 43210"></div><p class="field-error" id="pl-phone-error" hidden></p></div>
        <div class="field"><label for="pl-job">Job title <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-job" name="jobTitle" type="text" required autocomplete="organization-title" aria-describedby="pl-job-error" placeholder="Your current job title"><p class="field-error" id="pl-job-error" hidden></p></div>
        <div class="field"><label for="pl-gradyear">Graduation year <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-gradyear" name="gradYear" type="text" required aria-describedby="pl-gradyear-error" placeholder="e.g. 2024"><p class="field-error" id="pl-gradyear-error" hidden></p></div>
        <div class="field"><label for="pl-workexp">Total work experience <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-workexp" name="workExperience" type="text" required aria-describedby="pl-workexp-error" placeholder="e.g. 2 years (or Fresher)"><p class="field-error" id="pl-workexp-error" hidden></p></div>
        <div class="field"><label for="pl-profile">Current profile <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-profile" name="currentProfile" type="text" required aria-describedby="pl-profile-error" placeholder="e.g. KYC Analyst at HDFC Bank"><p class="field-error" id="pl-profile-error" hidden></p></div>
        <button type="submit" class="btn btn-primary popup-leads-submit" id="popupLeadsSubmit">{html.escape(POPUP_SUBMIT)} <span class="arr" aria-hidden="true">&rarr;</span></button>
        <p class="popup-leads-note">By submitting this form, you agree to our <a href="terms">Terms of Service</a> &amp; <a href="privacy">Privacy Policy</a> and to be contacted by us via Call/Email/WhatsApp/SMS.</p>
      </form>
      <div class="popup-leads-success" id="popupLeadsSuccess" hidden>
        <p class="popup-leads-success-title">Thanks, we will call you shortly.</p>
        <p class="popup-leads-success-text">Our advisor will reach out on the number you shared to help you pick the right course.</p>
        <button type="button" class="btn btn-primary popup-leads-success-close" id="popupLeadsSuccessClose">Done</button>
      </div>
    </div>
  </div>
</div>"""
