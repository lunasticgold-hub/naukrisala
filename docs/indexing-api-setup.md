# Phase 7: Google Indexing API setup (owner steps)

The script is `tools/indexing_api.py`. It submits only job detail pages
(URL_UPDATED for new/changed, URL_DELETED for removed), respects the daily
quota (default 200), keeps a persistent queue/log, and dry-runs by default.
Nothing has been submitted yet; these one-time steps are yours:

1. Google Cloud Console (console.cloud.google.com), signed in as
   lunasticgold@gmail.com: create or pick a project, e.g. "naukrisala-seo".
2. APIs & Services, Library: enable "Web Search Indexing API".
3. IAM & Admin, Service Accounts: create one, e.g.
   "indexing@naukrisala-seo.iam.gserviceaccount.com". No project roles needed.
4. Open the service account, Keys, Add key, JSON. Download the key file and
   keep it outside the repo, e.g. ~/.config/naukrisala/indexing-key.json
   with permissions 600. Never commit it.
5. Search Console, naukrisala.in property, Settings, Users and permissions:
   add the service-account email as an Owner (the Indexing API requires
   owner-level access to the property).
6. Set the environment variable where the script runs:
   GOOGLE_INDEXING_SERVICE_ACCOUNT_JSON=/path/to/indexing-key.json
   Optional: INDEXING_API_DAILY_QUOTA=200 (raise only if Google grants more).
7. Dry-run first: `python3 tools/indexing_api.py`
   Then submit: `python3 tools/indexing_api.py --execute`
   State and logs persist in jobs/indexing-state.json (gitignored).
   Re-running is safe: already-submitted URLs are skipped until their
   lastmod changes; anything over quota stays queued for the next day.

Note: Google officially supports the Indexing API for JobPosting and
livestream pages, which is exactly this use. It speeds up discovery; it does
not guarantee indexing or ranking.
