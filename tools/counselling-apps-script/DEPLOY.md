# Deploying the counselling Apps Script web app

The native form posts to an Apps Script web app that creates a real
Google Form response server-side. The script cannot be deployed from
the sandbox (the `hatch_gws_cli script` service is blocked) — deploy
it in the browser, signed in as **lunasticgold@gmail.com** (the owner
of both counselling forms).

## 1. Create the script (TEST form first)

1. Open https://script.google.com and sign in as lunasticgold@gmail.com.
2. **New project**. Delete the default `myFunction` stub.
3. Paste the whole of `Code.gs` from this folder. The file as shipped
   is wired to the **TEST** form
   ("NaukriSala — Career Counselling Enquiries (TEST)",
   formId `1V7rL7PvE4DnTgyoSqi8CiEo4BDUnAH6NB3VcXBOat-I`).
4. Rename the project to **"NaukriSala counselling handler (TEST)"**.
5. Save (Ctrl/Cmd+S).

## 2. Deploy as a web app

1. **Deploy → New deployment → Web app** (gear icon).
2. Description: `Counselling handler — TEST form`.
3. **Execute as: Me** (lunasticgold@gmail.com).
4. **Who has access: Anyone** (required — the form posts from
   naukrisala.in with no Google sign-in; "Anyone" here means anyone
   with the URL, which is how the public form works).
5. **Deploy**. Authorise the script when prompted (the account's first
   run asks for permission to access Google Forms + Script Properties).
6. Copy the **Web app URL** — it ends in `/exec`.

## 3. Smoke-test the deployment (no form response created)

Open the `/exec` URL in a browser (GET). It must return JSON like:

```json
{"ok":true,"service":"naukrisala-counselling","form":"1V7rL7PvE4DnTgyoSqi8CiEo4BDUnAH6NB3VcXBOat-I"}
```

If it shows a Google sign-in page or an error, the deployment's
access setting is wrong — re-deploy with "Anyone".

## 4. Wire the site to the TEST endpoint

1. In `tools/counselling.py`, set `COUNSELLING_ENDPOINT` to the
   `/exec` URL (the single config point).
2. Re-run the generators (`tools/generate_blog.py`,
   `tools/sync_blog_twins.py`, `tools/apply_related.py`,
   `tools/generate_courses.py`) and the gates
   (`tools/check_blog_upgrade.py`, `tools/check_toc.py`,
   `tools/check_courses.py`).
3. Deploy the branch to staging/preview and verify end-to-end against
   the TEST form with synthetic details (name "Test Counselling",
   email `test-counselling-20261202@example.com`, mobile "+91 9876543210" (no space — the script validates the exact digits the form sends; the form displays it spaced as 98765 43210), grad year 2027, role Fresher, program "Full Stack Java
   Developer", consent checked):
   - Submit once → the TEST form's **Responses tab shows exactly one
     response** with all values correct.
   - Submit the same `submissionId` twice (browser devtools: resend
     the request) → still exactly one response (duplicate returns
     `{ok:true, duplicate:true}`).
   - Submit with a bad program value (e.g. `"Nope"`) → `{ok:false}`
     and no response is created.
   - Also verify the failure path (endpoint URL with one character
     changed) keeps the visitor's entries and re-enables the button.
4. Only after that passes: switch to production (step 5).

## 5. Switch to production (after TEST verification passes)

1. In this folder's `Code.gs`, comment out the TEST `FORM_ID` line and
   uncomment the production `FORM_ID` line
   (`1pqz_kOn0YvdmX34PASup2CAKnoK4rybPbDzsC9tbuuI`).
   Questions are found by title, which is identical in both forms, so
   nothing else changes.
2. In the same script project: **Deploy → Manage deployments → edit
   (pencil) → Version: New version → Deploy**. The `/exec` URL stays
   the same — the site needs no change.
3. Rename the project to "NaukriSala counselling handler".
4. Confirm the TEST form's response count is unchanged and the
   production form still has **0 responses** before the site goes live
   with real traffic.
5. **Never submit test data to the production form** — the Forms API
   cannot delete responses.

## What the script needs (access)

- The deploying account must own (or be an editor of) the form it
  writes to — lunasticgold@gmail.com owns both forms.
- The script's own authorisation covers Forms + Script Properties
  (the idempotency store). No other credentials, no service account,
  no OAuth client. Nothing secret is in the client code: the form ID
  lives only in this server-side script, and the `/exec` URL is the
  only value the browser ever sees.

## Version history
- v1 (2 Dec ~15:43 IST): first deploy, TEST form. GET health check OK.
- v2 (2 Dec ~16:44 IST): fixed question lookup — Forms API hex questionIds
  cannot be used with FormApp.getItemById() ("Cannot convert '6f8763b7' to
  int"); questions are now found by exact title. Same deployment ID /
  /exec URL. GET health check OK (TEST formId).
- v3 (2 Dec ~16:47 IST): fixed choice-question handling — there is no
  asChoiceItem() in FormApp; dropdowns are ListItems (asListItem),
  radios MultipleChoiceItems (asMultipleChoiceItem). The gradYear/role/
  program questions are DROP_DOWN in both forms. Same deployment ID /
  /exec URL. GET health check OK (TEST formId).
