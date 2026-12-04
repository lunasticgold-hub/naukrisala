# Deploying the course-popup Apps Script web app

The course-page popup posts to an Apps Script web app that creates a
real Google Form response server-side. The script cannot be deployed
from the sandbox (the `hatch_gws_cli script` service is blocked) -
deploy it in the browser, signed in as **lunasticgold@gmail.com**
(the owner of the popup-leads form).

## 1. Create the script

1. Open https://script.google.com and sign in as lunasticgold@gmail.com.
2. **New project**. Delete the default `myFunction` stub.
3. Paste the whole of `Code.gs` from this folder. The file as shipped
   is wired to the popup-leads form
   ("NaukriSala - Course Popup Leads",
   formId `1dvB5-XeH_i7d3k-VXIb0G0WxGwCtvHrErYBSbQa8jU0`).
4. Rename the project to **"NaukriSala popup-leads handler"**.
5. Save (Ctrl/Cmd+S).

## 2. Deploy as a web app

1. **Deploy → New deployment → Web app** (gear icon).
2. Description: `Popup leads handler`.
3. **Execute as: Me** (lunasticgold@gmail.com).
4. **Who has access: Anyone** (required - the popup posts from
   naukrisala.in with no Google sign-in; "Anyone" here means anyone
   with the URL, which is how the public form works).
5. **Deploy**. Authorise the script when prompted (the account's first
   run asks for permission to access Google Forms + Script Properties).
6. Copy the **Web app URL** - it ends in `/exec`.

## 3. Smoke-test the deployment (no form response created)

Open the `/exec` URL in a browser (GET). It must return JSON like:

```json
{"ok":true,"service":"naukrisala-popup-leads","form":"1dvB5-XeH_i7d3k-VXIb0G0WxGwCtvHrErYBSbQa8jU0"}
```

If it shows a Google sign-in page or an error, the deployment's
access setting is wrong - re-deploy with "Anyone".

## 4. Verify end-to-end with a test submission

Use a browser test page (a data: URL that fetch-POSTs the JSON below
and shows the response) - curl does NOT reliably test Apps Script,
because Google's 302 redirect chain drops curl's POST body. Test
values (clearly marked, so they are identifiable in the response
list):

```json
{
  "name": "Test Popup",
  "email": "test-popup-20261204@example.com",
  "phone": "+91 9876543210",
  "jobTitle": "Test Analyst",
  "gradYear": "2027",
  "course": "AML & KYC Analyst",
  "pageUrl": "https://naukrisala.in/course-aml-kyc",
  "submissionId": "ns-popup-test-20261204-001"
}
```

Checks:
- Submit once → the form returns `{ok:true}` AND the form's
  **Responses tab shows exactly one response** with all values
  correct (course "AML & KYC Analyst", page URL
  "https://naukrisala.in/course-aml-kyc").
- Submit the same `submissionId` twice → still exactly one response
  (duplicate returns `{ok:true, duplicate:true}`).
- Submit with a bad gradYear value (e.g. `"Nope"`) → `{ok:false}`
  and no response is created.
- Submit with a bad phone (e.g. `"+91 12345"`) → `{ok:false}` and no
  response is created.
- Also verify the failure path (endpoint URL with one character
  changed) keeps the visitor's entries and re-enables the button.

## 5. Wire the site to the endpoint

1. In `tools/popup_leads.py`, set `POPUP_ENDPOINT` to the `/exec`
   URL (the single config point).
2. Re-run `tools/generate_courses.py`, hand-add the same markup to
   `course-aml-kyc.html` (it is hand-edited, never regenerated), and
   run the gates (`tools/check_courses.py`,
   `tools/audit_seo_full.py`).
3. Deploy the branch and live-verify on 2-3 course pages.

## What the script needs (access)

- The deploying account must own (or be an editor of) the form it
  writes to - lunasticgold@gmail.com owns the popup-leads form.
- The script's own authorisation covers Forms + Script Properties
  (the idempotency store). No other credentials, no service account,
  no OAuth client. Nothing secret is in the client code: the form ID
  lives only in this server-side script, and the `/exec` URL is the
  only value the browser ever sees.

## Version history
- v1 (4 Dec 2026): first deploy. Form "NaukriSala - Course Popup
  Leads" (8 questions). GET health check OK.
- v2 (5 Dec 2026): Company field removed from the form (now 7
  questions), the popup, and this script. REDEPLOY required: paste
  this file over the v1 project, Deploy → New deployment (same
  settings: Execute as Me, Anyone), and update POPUP_ENDPOINT in
  tools/popup_leads.py to the NEW /exec URL. The old /exec URL keeps
  working until then, but it still expects a company value, so the
  v4 popup (no company) would fail against it. Also verify a test
  submission with NO company value and one with course "Homepage".
