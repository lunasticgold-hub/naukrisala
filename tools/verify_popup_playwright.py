"""Playwright verification for the course-popup modal (2026-12-04).

Checks, on file:// copies of the worktree pages:
  - popup appears ~4s after load on a course page (desktop + mobile)
  - two-panel layout renders: left dark panel (pill, heading, subtext,
    Folded N mark) and right form panel (6 fields, submit, note)
  - all 6 fields present and required; phone has +91 prefix
  - data-course matches the page's course; endpoint attribute present
  - close button dismisses; sessionStorage flag set (once per session)
  - no horizontal overflow at 390px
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


def policy_sha():
    return hashlib.sha256(open(POLICY, "rb").read()).hexdigest()


def main():
    from playwright.sync_api import sync_playwright
    pages = [
        ("course-servicenow.html", "ServiceNow Developer"),
        ("course-power-bi.html", "Power BI Developer"),
    ]
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            args=["--no-sandbox", "--allow-file-access-from-files",
                  f"--hatch-webgl-allowed-domains-file={POLICY}",
                  f"--hatch-webgl-allowed-domains-sha256={policy_sha()}"])
        for fname, course in pages:
            for width, label in [(1280, "desktop"), (390, "mobile")]:
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                page.route("**fonts.g**", lambda r: r.abort())
                url = "file://" + os.path.join(ROOT, fname)
                page.goto(url)
                # Popup is hidden at load; trigger fires at ~4s.
                page.wait_for_timeout(1000)
                hidden_at_1s = page.evaluate(
                    "document.getElementById('popupLeads').hidden")
                if not hidden_at_1s:
                    failures.append(f"{fname} {label}: popup visible at 1s (should wait ~4s)")
                page.wait_for_timeout(4500)
                visible = page.evaluate(
                    "!(document.getElementById('popupLeads').hidden)")
                if not visible:
                    failures.append(f"{fname} {label}: popup NOT visible at ~5.5s")
                    ctx.close()
                    continue
                # Content checks
                checks = page.evaluate("""() => {
                  const o = document.getElementById('popupLeads');
                  const t = (s) => { const el = document.querySelector(s); return el ? el.textContent.trim() : null; };
                  return {
                    course: o.getAttribute('data-course'),
                    endpoint: o.getAttribute('data-endpoint'),
                    pill: t('.popup-leads-pill'),
                    heading: t('#popupLeadsTitle'),
                    sub: t('.popup-leads-sub'),
                    formTitle: t('.popup-leads-form-title'),
                    fields: ['pl-name','pl-email','pl-phone','pl-job','pl-gradyear','pl-company'].map(id => !!document.getElementById(id)),
                    required: ['pl-name','pl-email','pl-phone','pl-job','pl-gradyear','pl-company'].map(id => document.getElementById(id).required),
                    phoneCC: t('.phone-cc'),
                    submit: t('#popupLeadsSubmit'),
                    note: t('.popup-leads-note'),
                    mark: !!document.querySelector('.popup-leads-mark'),
                    close: !!document.getElementById('popupLeadsClose'),
                    sessionFlag: sessionStorage.getItem('ns-popup-leads'),
                    overflow: document.documentElement.scrollWidth > window.innerWidth,
                  };
                }""")
                if checks["course"] != course:
                    failures.append(f"{fname} {label}: data-course={checks['course']!r} expected {course!r}")
                if checks["endpoint"] is None:
                    failures.append(f"{fname} {label}: data-endpoint missing")
                if checks["heading"] != "Find the Right Course for You":
                    failures.append(f"{fname} {label}: heading={checks['heading']!r}")
                if checks["formTitle"] != "Talk to Our Advisor":
                    failures.append(f"{fname} {label}: formTitle={checks['formTitle']!r}")
                if not all(checks["fields"]):
                    failures.append(f"{fname} {label}: missing fields {checks['fields']}")
                if not all(checks["required"]):
                    failures.append(f"{fname} {label}: not all fields required {checks['required']}")
                if checks["phoneCC"] != "+91":
                    failures.append(f"{fname} {label}: phoneCC={checks['phoneCC']!r}")
                if "REQUEST A CALL" not in (checks["submit"] or ""):
                    failures.append(f"{fname} {label}: submit={checks['submit']!r}")
                if not checks["mark"]:
                    failures.append(f"{fname} {label}: Folded N mark missing")
                if checks["sessionFlag"] != "1":
                    failures.append(f"{fname} {label}: sessionStorage flag={checks['sessionFlag']!r}")
                if checks["overflow"]:
                    failures.append(f"{fname} {label}: horizontal overflow")
                shot = os.path.join(SHOTS, f"{fname.replace('.html','')}-{label}.png")
                page.screenshot(path=shot, full_page=False)
                print(f"OK {fname} {label}: popup visible, course={checks['course']!r}, fields={sum(checks['fields'])}/6, shot={shot}")
                # Close button dismisses
                page.click("#popupLeadsClose")
                page.wait_for_timeout(300)
                hidden_after = page.evaluate("document.getElementById('popupLeads').hidden")
                if not hidden_after:
                    failures.append(f"{fname} {label}: close button did not dismiss")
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
