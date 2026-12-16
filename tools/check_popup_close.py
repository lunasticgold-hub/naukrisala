"""Regression guard: popup close (cross) must always be visible.

Bug fixed 2026-12-16: the ~850px tall lead popup was flex-centred
with no max-height above 720px width, so on short laptop / Mac /
tablet-landscape viewports the panel top (and the cross) sat above
the visible screen and overlay scrolling could not recover it. On
phones the modal itself scrolled, so the absolutely-positioned
cross scrolled away with the form, and the heading ran underneath
it. The fix caps the modal to 100dvh and scrolls only the inner
panel; this guard fails if the cross ever leaves the viewport
again, before or after scrolling the form.

Run: ~/workspace/pw-venv/bin/python tools/check_popup_close.py
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/opt/meta-chromium/chrome"
POLICY = "/run/hatch/runtime-cell/browser-webgl-allowed-domains.txt"

# Mac/laptop (incl. browser-chrome-shortened heights), tablet both
# ways, phones down to small Android.
VIEWPORTS = [
    (1512, 850), (1440, 760), (1366, 768), (1280, 720),
    (1180, 820), (1024, 768), (820, 1180), (768, 1024),
    (430, 932), (390, 844), (360, 740), (320, 568),
]

# (page, overlay id, close id, heading selector)
POPUPS = [
    ("course-aml-kyc.html", "popupLeads", "popupLeadsClose",
     ".popup-leads-heading"),
    ("index.html", "popupLeads", "popupLeadsClose",
     ".popup-leads-heading"),
    ("jobs.html", "jobAlertsPopup", "jobAlertsPopupClose",
     "#jobAlertsPopup .job-alerts-form h2"),
]

MEASURE = """([overlayId, closeId, headingSel]) => {
  const o = document.getElementById(overlayId);
  const c = document.getElementById(closeId);
  const md = o.querySelector('.popup-leads-modal');
  const hd = document.querySelector(headingSel);
  const r = (e) => { const x = e.getBoundingClientRect();
    return {x: x.x, y: x.y, right: x.right, bottom: x.bottom,
            w: x.width, h: x.height}; };
  const cr = r(c);
  const hit = document.elementFromPoint(cr.x + cr.w / 2, cr.y + cr.h / 2);
  return {
    vw: window.innerWidth, vh: window.innerHeight,
    modal: r(md), close: cr,
    closeTopmost: hit === c,
    headingClearance: hd
      ? parseFloat(getComputedStyle(hd).paddingRight)
        + parseFloat(getComputedStyle(hd).marginRight)
      : null,
  };
}"""


def check(failures, tag, m):
    c, md = m["close"], m["modal"]
    if c["x"] < 0 or c["y"] < 0 or c["right"] > m["vw"] or c["bottom"] > m["vh"]:
        failures.append(f"{tag}: cross outside viewport {c} in {m['vw']}x{m['vh']}")
    if md["y"] < 0 or md["bottom"] > m["vh"] + 1:
        failures.append(f"{tag}: modal outside viewport y={md['y']:.0f} "
                        f"bottom={md['bottom']:.0f} vh={m['vh']}")
    if c["w"] < 40 or c["h"] < 40:
        failures.append(f"{tag}: cross touch target too small {c['w']}x{c['h']}")
    if not m["closeTopmost"]:
        failures.append(f"{tag}: cross is covered by another element")
    if m["headingClearance"] is not None and m["headingClearance"] < 52:
        failures.append(f"{tag}: heading clearance {m['headingClearance']}px "
                        "lets text run under the cross")


def main():
    from playwright.sync_api import sync_playwright

    args = ["--no-sandbox", "--allow-file-access-from-files"]
    if os.path.exists(POLICY):
        sha = hashlib.sha256(open(POLICY, "rb").read()).hexdigest()
        args += [f"--hatch-webgl-allowed-domains-file={POLICY}",
                 f"--hatch-webgl-allowed-domains-sha256={sha}"]

    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=args)
        for page_name, overlay_id, close_id, heading_sel in POPUPS:
            for w, h in VIEWPORTS:
                tag = f"{page_name} {w}x{h}"
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                page.route("**fonts.g**", lambda r: r.abort())
                page.goto("file://" + os.path.join(ROOT, page_name))
                page.evaluate(
                    f"document.getElementById('{overlay_id}').hidden = false")
                page.wait_for_timeout(350)  # let the pop animation finish
                check(failures, tag, page.evaluate(
                    MEASURE, [overlay_id, close_id, heading_sel]))
                # Scroll the form to the bottom: cross must stay put.
                page.evaluate(
                    "const i = document.querySelector("
                    f"'#{overlay_id} .popup-leads-right');"
                    "if (i) i.scrollTop = i.scrollHeight;")
                page.wait_for_timeout(80)
                check(failures, tag + " scrolled", page.evaluate(
                    MEASURE, [overlay_id, close_id, heading_sel]))
                ctx.close()
            # The cross must actually dismiss, at a short laptop size.
            ctx = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx.new_page()
            page.route("**fonts.g**", lambda r: r.abort())
            page.goto("file://" + os.path.join(ROOT, page_name))
            page.evaluate(
                f"document.getElementById('{overlay_id}').hidden = false")
            page.wait_for_timeout(350)
            page.click(f"#{close_id}")
            page.wait_for_timeout(80)
            if not page.evaluate(
                    f"document.getElementById('{overlay_id}').hidden"):
                # popup-leads.js only wires course/home; the jobs popup
                # is wired by job-alerts.js. Both must close on click.
                failures.append(f"{page_name}: clicking cross did not close")
            ctx.close()
        browser.close()

    if failures:
        print(f"{len(failures)} FAILURE(S):")
        for f in failures:
            print("  - " + f)
        sys.exit(1)
    print(f"Popup close guard PASS: {len(POPUPS)} popups x "
          f"{len(VIEWPORTS)} viewports, before and after scrolling.")


if __name__ == "__main__":
    main()
