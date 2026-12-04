"""Playwright verification for the lead-capture popup, v4 (2026-12-05).

Single white panel (~520px): main heading + subheading + 5 fields.
No left blue panel, no logo, no Company field.

Checks, on file:// copies of the worktree pages:
  Course pages (desktop + mobile):
  - popup appears ~4s after load; hidden at 1s
  - single white panel: NO .popup-leads-left, NO .popup-leads-mark,
    NO .popup-leads-pill; both headings in the white part
  - all 5 fields present and required; phone has +91 prefix
  - data-course matches the page's course; endpoint attribute present
  - close button dismisses; sessionStorage flag set (once per session)
  - no horizontal overflow at 390px
  Homepage:
  - popup hidden at 2s and at 5s with no scroll (must wait for 30s)
  - popup appears after scrolling past ~50%
  - popup appears after 30s with no scroll (fresh page)
  - data-course="Homepage", data-trigger="home", 5 fields, no Company
Screenshots into ~/workspace/popup-leads-preview/.
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/opt/meta-chromium/chrome"
POLICY = "/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt"
SHOTS = os.path.join(os.path.expanduser("~"), "workspace", "popup-leads-preview")
os.makedirs(SHOTS, exist_ok=True)

FIELDS = ["pl-name", "pl-email", "pl-phone", "pl-job", "pl-gradyear"]


def policy_sha():
    return hashlib.sha256(open(POLICY, "rb").read()).hexdigest()


def popup_state(page):
    return page.evaluate("""() => {
      const o = document.getElementById('popupLeads');
      if (!o) return { exists: false };
      const t = (s) => { const el = document.querySelector(s); return el ? el.textContent.trim() : null; };
      return {
        exists: true,
        hidden: o.hidden,
        course: o.getAttribute('data-course'),
        trigger: o.getAttribute('data-trigger'),
        endpoint: o.getAttribute('data-endpoint'),
        heading: t('.popup-leads-heading'),
        formTitle: t('.popup-leads-form-title'),
        fields: %s.map(id => !!document.getElementById(id)),
        required: %s.map(id => document.getElementById(id).required),
        hasCompany: !!document.getElementById('pl-company'),
        hasLeft: !!document.querySelector('.popup-leads-left'),
        hasMark: !!document.querySelector('.popup-leads-mark'),
        hasPill: !!document.querySelector('.popup-leads-pill'),
        phoneCC: t('.phone-cc'),
        submit: t('#popupLeadsSubmit'),
        note: t('.popup-leads-note'),
        close: !!document.getElementById('popupLeadsClose'),
        sessionFlag: sessionStorage.getItem('ns-popup-leads'),
        overflow: document.documentElement.scrollWidth > window.innerWidth,
      };
    }""" % (FIELDS, FIELDS))


def check_common(failures, tag, st, course, trigger=None):
    if not st["exists"]:
        failures.append(f"{tag}: popup markup missing")
        return False
    if st["course"] != course:
        failures.append(f"{tag}: data-course={st['course']!r} expected {course!r}")
    if trigger is not None and st["trigger"] != trigger:
        failures.append(f"{tag}: data-trigger={st['trigger']!r} expected {trigger!r}")
    if not st["endpoint"]:
        failures.append(f"{tag}: data-endpoint missing")
    if st["heading"] != "Find the Right Course for You":
        failures.append(f"{tag}: heading={st['heading']!r}")
    if st["formTitle"] != "Talk to Our Advisor":
        failures.append(f"{tag}: formTitle={st['formTitle']!r}")
    if not all(st["fields"]):
        failures.append(f"{tag}: missing fields {st['fields']}")
    if not all(st["required"]):
        failures.append(f"{tag}: not all fields required {st['required']}")
    if st["hasCompany"]:
        failures.append(f"{tag}: Company field still present")
    if st["hasLeft"]:
        failures.append(f"{tag}: left blue panel still present")
    if st["hasMark"]:
        failures.append(f"{tag}: logo mark still present")
    if st["hasPill"]:
        failures.append(f"{tag}: pill still present")
    if st["phoneCC"] != "+91":
        failures.append(f"{tag}: phoneCC={st['phoneCC']!r}")
    if "REQUEST A CALL" not in (st["submit"] or ""):
        failures.append(f"{tag}: submit={st['submit']!r}")
    if st["sessionFlag"] != "1":
        failures.append(f"{tag}: sessionStorage flag={st['sessionFlag']!r}")
    if st["overflow"]:
        failures.append(f"{tag}: horizontal overflow")
    return True


def main():
    from playwright.sync_api import sync_playwright
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            args=["--no-sandbox", "--allow-file-access-from-files",
                  f"--hatch-webgl-allowed-domains-file={POLICY}",
                  f"--hatch-webgl-allowed-domains-sha256={policy_sha()}"])
        # --- Course pages ---
        for fname, course in [("course-servicenow.html", "ServiceNow Developer"),
                              ("course-power-bi.html", "Power BI Developer")]:
            for width, label in [(1280, "desktop"), (390, "mobile")]:
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                page.route("**fonts.g**", lambda r: r.abort())
                page.goto("file://" + os.path.join(ROOT, fname))
                page.wait_for_timeout(1000)
                if not page.evaluate("document.getElementById('popupLeads').hidden"):
                    failures.append(f"{fname} {label}: popup visible at 1s (should wait ~4s)")
                page.wait_for_timeout(4500)
                st = popup_state(page)
                if st.get("hidden"):
                    failures.append(f"{fname} {label}: popup NOT visible at ~5.5s")
                    ctx.close()
                    continue
                check_common(failures, f"{fname} {label}", st, course)
                shot = os.path.join(SHOTS, f"v4-{fname.replace('.html', '')}-{label}.png")
                page.screenshot(path=shot, full_page=False)
                print(f"OK {fname} {label}: single-panel popup, course={st['course']!r}, fields={sum(st['fields'])}/5, shot={shot}")
                page.click("#popupLeadsClose")
                page.wait_for_timeout(300)
                if not page.evaluate("document.getElementById('popupLeads').hidden"):
                    failures.append(f"{fname} {label}: close button did not dismiss")
                ctx.close()
        # --- Homepage: scroll trigger ---
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.route("**fonts.g**", lambda r: r.abort())
        page.goto("file://" + os.path.join(ROOT, "index.html"))
        page.wait_for_timeout(2000)
        if not page.evaluate("document.getElementById('popupLeads').hidden"):
            failures.append("index scroll: popup visible at 2s (must wait for 30s or scroll)")
        page.wait_for_timeout(3000)
        if not page.evaluate("document.getElementById('popupLeads').hidden"):
            failures.append("index scroll: popup visible at 5s with no scroll (must wait for 30s)")
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight * 0.6)")
        page.wait_for_timeout(1500)
        st = popup_state(page)
        if st.get("hidden"):
            failures.append("index scroll: popup NOT visible after scrolling past 50%")
        else:
            check_common(failures, "index scroll", st, "Homepage", trigger="home")
            shot = os.path.join(SHOTS, "v4-index-scroll-desktop.png")
            page.screenshot(path=shot, full_page=False)
            print(f"OK index scroll: popup on scroll, course={st['course']!r}, fields={sum(st['fields'])}/5, shot={shot}")
        ctx.close()
        # --- Homepage: 30s timer (fresh page, no scroll) ---
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.route("**fonts.g**", lambda r: r.abort())
        page.goto("file://" + os.path.join(ROOT, "index.html"))
        page.wait_for_timeout(5000)
        if not page.evaluate("document.getElementById('popupLeads').hidden"):
            failures.append("index timer: popup visible at 5s with no scroll (must wait 30s)")
        page.wait_for_timeout(27000)
        st = popup_state(page)
        if st.get("hidden"):
            failures.append("index timer: popup NOT visible at ~32s with no scroll")
        else:
            check_common(failures, "index timer", st, "Homepage", trigger="home")
            shot = os.path.join(SHOTS, "v4-index-timer-desktop.png")
            page.screenshot(path=shot, full_page=False)
            print(f"OK index timer: popup at 30s, course={st['course']!r}, fields={sum(st['fields'])}/5, shot={shot}")
        ctx.close()
        browser.close()
    if failures:
        print(f"\n{len(failures)} FAILURE(S):")
        for f in failures:
            print("  - " + f)
        sys.exit(1)
    print("\nAll popup checks PASS.")


if __name__ == "__main__":
    main()
