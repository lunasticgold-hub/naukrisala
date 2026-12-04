"""Shared course-page lead-capture popup (2026-12-04).

ONE component used by the course generator (tools/generate_courses.py),
so the popup cannot drift between course pages. It shows a two-panel
modal a few seconds after a course page opens, collects 6 fields, and
posts them (plus the course name and page URL, auto-captured) to an
Apps Script web app that creates exactly one Google Form response.

Field options must match the Google Form's accepted values EXACTLY —
the Apps Script endpoint (tools/popup-leads-apps-script/Code.gs)
submits them verbatim, and Google rejects anything else. Source of
truth: the form "NaukriSala — Course Popup Leads"
(formId 1dvB5-XeH_i7d3k-VXIb0G0WxGwCtvHrErYBSbQa8jU0).
Graduation year uses "I am currently a student" (no apostrophe) to
match that form's dropdown options.

Submission endpoint: POPUP_ENDPOINT is the SINGLE configuration
point — the Apps Script web app URL (/exec). Empty = unconfigured:
the popup then shows a recoverable error and keeps the visitor's
entries. Wiring order: deploy the script (see
tools/popup-leads-apps-script/DEPLOY.md), paste its /exec URL here,
re-run the generator, hand-add the same markup to course-aml-kyc.html
(it is hand-edited, never regenerated), deploy. Never put a
formResponse/entry.* URL here.

Trigger (popup-leads.js): ~4 seconds after the page opens, once per
session (sessionStorage), close button + click-outside + Escape to
dismiss. The popup markup is only included on course pages, so it
never appears elsewhere.
"""

import html

# The Apps Script web app that creates a real Google Form response
# server-side and returns JSON {ok:true} only after it is recorded.
# Deployed 2026-12-04 (project "NaukriSala popup-leads handler");
# smoke-tested GET ok:true; end-to-end POST verified (1 response,
# all 8 values correct, dedupe + bad-phone produced no extra rows).
POPUP_ENDPOINT = "https://script.google.com/macros/s/AKfycbwKH8w-Tfecch7fFny7TsChRUftiKQZ-ul2xeK5MF3Rn4o47E8PAsCxFBiMFCwr-k9h/exec"

GRAD_YEARS = ["I am currently a student", "2026", "2027", "2028",
              "2029", "2030", "Before 2026"]

# Copy rules (standing order): natural, direct, no corporate fluff,
# and NO em dashes anywhere in the popup copy.
POPUP_PILL = "Free career guidance"
POPUP_HEADING = "Find the Right Course for You"
POPUP_SUBTEXT = ("Practical, placement-first training with mentors "
                 "who work in the industry.")
POPUP_FORM_TITLE = "Talk to Our Advisor"
POPUP_SUBMIT = "REQUEST A CALL"
POPUP_NOTE = ("By submitting this form, you agree to our Terms of "
              "Service & Privacy Policy and to be contacted by us via "
              "Call/Email/WhatsApp/SMS.")


def _grad_options():
    out = ['<option value="" selected>Select graduation year</option>']
    for v in GRAD_YEARS:
        out.append(f'<option value="{html.escape(v, quote=True)}">'
                   f'{html.escape(v)}</option>')
    return "".join(out)


def popup_html(course_name):
    """The popup modal markup for one course page.

    course_name: the course's display name (e.g. "AML & KYC Analyst")
      — auto-captured with every submission so each lead is tagged.
    The page URL is captured by popup-leads.js from location.href.
    """
    course = html.escape(course_name, quote=True)
    endpoint = html.escape(POPUP_ENDPOINT, quote=True)
    return f"""<div class="popup-leads-overlay" id="popupLeads" hidden role="dialog" aria-modal="true" aria-labelledby="popupLeadsTitle" data-course="{course}" data-endpoint="{endpoint}">
  <div class="popup-leads-modal">
    <button type="button" class="popup-leads-close" id="popupLeadsClose" aria-label="Close">&times;</button>
    <div class="popup-leads-left">
      <span class="popup-leads-pill">{html.escape(POPUP_PILL)}</span>
      <h2 id="popupLeadsTitle">{html.escape(POPUP_HEADING)}</h2>
      <p class="popup-leads-sub">{html.escape(POPUP_SUBTEXT)}</p>
      <div class="popup-leads-visual" aria-hidden="true">
        <img class="popup-leads-mark" src="assets/brand/ns-logo-cream.png" alt="">
        <span class="popup-leads-glow"></span>
      </div>
    </div>
    <div class="popup-leads-right">
      <h3 class="popup-leads-form-title">{html.escape(POPUP_FORM_TITLE)}</h3>
      <p class="popup-leads-status" id="popupLeadsStatus" role="status" aria-live="polite" tabindex="-1" hidden></p>
      <form class="popup-leads-form" id="popupLeadsForm" novalidate>
        <div class="field"><label for="pl-name">Name <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-name" name="name" type="text" required autocomplete="name" aria-describedby="pl-name-error" placeholder="Your full name"><p class="field-error" id="pl-name-error" hidden></p></div>
        <div class="field"><label for="pl-email">Email <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-email" name="email" type="email" required autocomplete="email" aria-describedby="pl-email-error" placeholder="you@example.com"><p class="field-error" id="pl-email-error" hidden></p></div>
        <div class="field"><label for="pl-phone">Phone number <span class="required-mark" aria-hidden="true">*</span></label><div class="phone-row"><span class="phone-cc" aria-hidden="true">+91</span><input id="pl-phone" name="phone" type="tel" inputmode="numeric" required autocomplete="tel-national" aria-describedby="pl-phone-error" placeholder="98765 43210"></div><p class="field-error" id="pl-phone-error" hidden></p></div>
        <div class="field"><label for="pl-job">Job title <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-job" name="jobTitle" type="text" required autocomplete="organization-title" aria-describedby="pl-job-error" placeholder="Your current job title"><p class="field-error" id="pl-job-error" hidden></p></div>
        <div class="field"><label for="pl-gradyear">Graduation year <span class="required-mark" aria-hidden="true">*</span></label><select id="pl-gradyear" name="gradYear" required aria-describedby="pl-gradyear-error">{_grad_options()}</select><p class="field-error" id="pl-gradyear-error" hidden></p></div>
        <div class="field"><label for="pl-company">Company <span class="required-mark" aria-hidden="true">*</span></label><input id="pl-company" name="company" type="text" required autocomplete="organization" aria-describedby="pl-company-error" placeholder="Your current company"><p class="field-error" id="pl-company-error" hidden></p></div>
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
