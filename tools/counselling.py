"""Shared native career-counselling form (2026-12-02).

ONE component used by the blog generator (tools/generate_blog.py) and the
course generator (tools/generate_courses.py), so the form cannot drift
between pages. It replaces the embedded Google Form iframe everywhere it
appeared (111 blog articles); course pages get the same component in the
position that fits their layout.

Field options must match the Google Form's accepted values EXACTLY — the
Apps Script endpoint (tools/counselling-apps-script/Code.gs) submits them
verbatim, and Google rejects anything else. Source of truth:
~/workspace/naukrisala-counselling-form/form-details.md
(test-form.json / production-form.json). Do NOT "fix" the names to the
script.js catalogue spellings — the form uses "Full Stack Java Developer"
and "SAP FICO (S/4HANA Finance)" (renamed 2026-12-02 to match the live
catalogue).

Submission endpoint: COUNSELLING_ENDPOINT is the SINGLE configuration
point — the Apps Script web app URL (/exec). Empty = unconfigured: the
form then shows a recoverable error and keeps the visitor's entries.
Wiring order: deploy the script (TEST form first, see
tools/counselling-apps-script/DEPLOY.md), paste its /exec URL here,
re-run the generators, deploy. Never put a formResponse/entry.* URL here.
"""
import html

# The Apps Script web app that creates a real Google Form response
# server-side and returns JSON {ok:true} only after it is recorded.
# Set by the wiring step (TEST first); empty until then.
COUNSELLING_ENDPOINT = "https://script.google.com/macros/s/AKfycbyb2MOs0IO6QwlDb9fuvXXgRZ5c8TNL_Ac5kuh9sLWhXZzBCbq1bG1W1w2ns5pYjSrUCQ/exec"

COUNSELLING_INTRO = ("Tell us about your goals and the course "
                     "you\u2019re considering.")

GRAD_YEARS = ["I'm currently a student", "2026", "2027", "2028",
              "2029", "2030", "Before 2026"]
ROLES = ["Student", "Fresher", "Working professional", "Career switcher"]
PROGRAMS = [
    "AML & KYC Analyst", "ServiceNow Developer",
    "Data Science & AI Engineering", "STOM — Service Transition & Ops",
    "Power BI Developer", "Data Analyst", "Workday Consultant",
    "Full Stack Python", "Full Stack Java Developer",
    "Software Testing (QA)", "Investment Banking Operations",
    "SAP FICO (S/4HANA Finance)", "Web Development",
    ".NET Developer", "Database & Business Intelligence",
    "I'm not sure yet",
]
# Display labels for the program picker. The option VALUE must stay a
# PROGRAMS value (the Google Form's accepted value, submitted verbatim);
# the LABEL is what the visitor reads. Only STOM differs: the em dash in
# its value is load-bearing (Google rejects anything else), while the
# public-facing label uses a colon, like the rest of the site.
PROGRAM_LABELS = {
    "STOM — Service Transition & Ops": "STOM: Service Transition & Ops",
}


def program_value_for_display(display_name):
    """Counselling form value for a display name (courses.json name).

    The catalogue/display name and the Google Form value agree for every
    course except STOM, whose value keeps its em dash. Unknown names pass
    through unchanged so a future course fails loudly in counselling_html
    instead of silently submitting a wrong value.
    """
    for value, label in PROGRAM_LABELS.items():
        if display_name == label:
            return value
    return display_name
COUNTRIES = [
    ("+91", "India (+91)"), ("+1", "USA / Canada (+1)"),
    ("+44", "UK (+44)"), ("+61", "Australia (+61)"),
    ("+65", "Singapore (+65)"), ("+971", "UAE (+971)"),
    ("+880", "Bangladesh (+880)"), ("+92", "Pakistan (+92)"),
    ("+977", "Nepal (+977)"), ("+94", "Sri Lanka (+94)"),
]
CONSENT_TEXT = ("I agree to be contacted by NaukriSala about career "
                "guidance.")


def _options(values, selected=None, labels=None):
    out = []
    for v in values:
        sel = ' selected' if v == selected else ''
        label = labels.get(v, v) if labels else v
        out.append(f'<option value="{html.escape(v, quote=True)}"{sel}>'
                   f'{html.escape(label)}</option>')
    return "".join(out)


def counselling_html(prefix="", program=None, variant="sidebar"):
    """One native counselling form.

    prefix: "" on root pages, "../" on blog articles (privacy link).
    program: a PROGRAMS value to preselect (course pages pass their own
      course); None leaves the placeholder selected.
    variant: "sidebar" (blog article right column — fields stacked, the
      section is a grid item) or "block" (course pages — two-column
      field grid on wide screens, same single form markup).

    The form needs JavaScript to submit (counselling.js) — without it
    the page still reads normally and the form stays visible. No PII is
    ever put in a URL, an analytics event, or a log.
    """
    if program is not None and program not in PROGRAMS:
        raise ValueError(f"counselling program not an accepted value: "
                         f"{program!r}")
    grad_options = _options(GRAD_YEARS)
    role_options = _options(ROLES)
    prog_options = _options(PROGRAMS, selected=program,
                              labels=PROGRAM_LABELS)
    cc_options = "".join(
        f'<option value="{html.escape(v, quote=True)}"'
        f'{" selected" if v == "+91" else ""}>{html.escape(label)}</option>'
        for v, label in COUNTRIES)
    cls = ("counselling counselling-sidebar" if variant == "sidebar"
           else "counselling counselling-block")
    return (f'<section class="{cls}" id="counselling" '
            f'aria-labelledby="counsellingTitle">'
            f'<h2 id="counsellingTitle">Get Free Career Counselling</h2>'
            f'<p class="counselling-intro">'
            f'{html.escape(COUNSELLING_INTRO)}</p>'
            f'<p class="counselling-status" id="counsellingStatus" '
            f'role="status" aria-live="polite" tabindex="-1" hidden></p>'
            f'<form class="counselling-form" id="counsellingForm" '
            f'data-endpoint="{html.escape(COUNSELLING_ENDPOINT, quote=True)}" '
            f'novalidate>'
            f'<div class="counselling-grid">'
            f'<div class="field"><label for="cf-name">Full name '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<input id="cf-name" name="name" type="text" required '
            f'autocomplete="name" aria-describedby="cf-name-error" '
            f'placeholder="Your full name">'
            f'<p class="field-error" id="cf-name-error" hidden></p></div>'
            f'<div class="field"><label for="cf-email">Email address '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<input id="cf-email" name="email" type="email" required '
            f'autocomplete="email" aria-describedby="cf-email-error" '
            f'placeholder="you@example.com">'
            f'<p class="field-error" id="cf-email-error" hidden></p></div>'
            f'<div class="field"><label for="cf-mobile">Mobile number '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<div class="phone-row">'
            f'<select id="cf-cc" name="cc" aria-label="Country code">'
            f'{cc_options}</select>'
            f'<input id="cf-mobile" name="mobile" type="tel" '
            f'inputmode="numeric" required autocomplete="tel-national" '
            f'aria-describedby="cf-mobile-error" '
            f'placeholder="98765 43210"></div>'
            f'<p class="field-error" id="cf-mobile-error" hidden></p></div>'
            f'<div class="field"><label for="cf-gradyear">Graduation year '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<select id="cf-gradyear" name="gradyear" required '
            f'aria-describedby="cf-gradyear-error">'
            f'<option value="" selected>Select graduation year</option>'
            f'{grad_options}</select>'
            f'<p class="field-error" id="cf-gradyear-error" hidden></p></div>'
            f'<div class="field"><label for="cf-role">Current role or '
            f'career stage '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<select id="cf-role" name="role" required '
            f'aria-describedby="cf-role-error">'
            f'<option value="" selected>Select your current stage</option>'
            f'{role_options}</select>'
            f'<p class="field-error" id="cf-role-error" hidden></p></div>'
            f'<div class="field"><label for="cf-program">Program of '
            f'interest '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<select id="cf-program" name="program" required '
            f'aria-describedby="cf-program-error">'
            f'<option value="">Select a program</option>'
            f'{prog_options}</select>'
            f'<p class="field-error" id="cf-program-error" hidden></p></div>'
            f'<div class="field field-consent">'
            f'<input id="cf-consent" name="consent" type="checkbox" required '
            f'aria-describedby="cf-consent-error">'
            f'<label for="cf-consent">{html.escape(CONSENT_TEXT)} '
            f'See our <a href="{prefix}privacy">privacy policy</a>. '
            f'<span class="required-mark" aria-hidden="true">*</span></label>'
            f'<p class="field-error" id="cf-consent-error" hidden></p></div>'
            f'</div>'
            f'<button type="submit" class="btn btn-primary '
            f'counselling-submit" id="counsellingSubmit">'
            f'Request free counselling</button>'
            f'<p class="counselling-note">We only use these details to '
            f'follow up about career guidance.</p>'
            f'</form></section>')
