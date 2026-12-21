#!/bin/bash
# NaukriSala jobs board — daily backend refresh.
# Runs all fetchers (quota-limited ones self-skip when credits are exhausted),
# bumps the jobs.json cache-buster, commits and pushes to GitHub Pages.
# Called by the daily cron; safe to run manually too.
set -u
cd "$(dirname "$0")"

# --- publication gate (remediation, 30 Nov 2026) ---
# LAST_GOOD is the last known-good jobs.json, kept OUTSIDE the repo so it
# is never committed. It is the snapshot the live board keeps serving if a
# refresh fails validation: the run restores it and aborts instead of
# publishing bad data. ALERT_FILE is the visible operational alert: the
# morning jobs report surfaces it, and the file persists until a later
# refresh passes.
LAST_GOOD="$HOME/workspace/goals/placement-academy-launch/hidden_files/jobs-last-good.json"
ALERT_FILE="$HOME/workspace/goals/placement-academy-launch/hidden_files/jobs-refresh-ALERT"
alert() { echo "ALERT: $1"; echo "ALERT $(date -u +%FT%TZ): $1" >> "$ALERT_FILE"; }
cp jobs.json "$LAST_GOOD"

# API keys for the daily run (Jooble; Adzuna held, see below): stored in a
# locked file OUTSIDE this repo (0600, this account only) — never committed.
if [ -f "$HOME/.config/naukrisala/secrets.env" ]; then
  set -a; . "$HOME/.config/naukrisala/secrets.env"; set +a
fi

echo "=== refresh start: $(date -u +%FT%TZ) ==="

python3 fetch_ats.py 2>&1 | tail -3 || echo "[warn] fetch_ats failed"
python3 fetch_ats2.py 2>&1 | tail -3 || echo "[warn] fetch_ats2 failed"
python3 fetch_enterprise.py 2>&1 | tail -5 || echo "[warn] fetch_enterprise failed"
# AML-focused boards (verified 2026-10-24): strict aml_gate relevance only
python3 fetch_aml_boards.py 2>&1 | tail -3 || echo "[warn] fetch_aml_boards failed"
# Browser-boards engine (custom/SPA career pages; no-op until boards added)
python3 fetch_browser_boards.py 2>&1 | tail -3 || echo "[warn] fetch_browser_boards failed"
# Internal career-pages engine (direct-from-career-page pulls; no aggregators)
python3 fetch_career_pages.py 2>&1 | tail -3 || echo "[warn] fetch_career_pages failed"
# JSEARCH_LEAN=1 until the Nov 15 quota reset (95 credits left in this
# cycle; full run needs 159). Drop the prefix after the reset.
JSEARCH_LEAN=1 python3 fetch_jsearch.py 2>&1 | tail -2 || echo "[info] jsearch skipped (quota or error)"
python3 fetch_serpapi.py 2>&1 | tail -2 || echo "[info] serpapi skipped (quota or error)"

# Adzuna: HELD — key is test-tier only (25 calls, pending activation); the
# daily run must NOT consume it until the paid/free decision is made.
# python3 fetch_adzuna_aml.py 2>&1 | tail -2 || echo "[info] adzuna held (test tier)"
# Jooble: ~76 calls/run with 0.5s delays; skips cleanly without JOOBLE_KEY
python3 fetch_jooble.py 2>&1 | tail -2 || echo "[info] jooble skipped (no key or error)"
# Keyless feeds (added 2026-11-02): remote-first boards, India/remote-relevant only
python3 fetch_remoteok.py 2>&1 | tail -2 || echo "[info] remoteok skipped (error)"
python3 fetch_muse.py 2>&1 | tail -2 || echo "[info] muse skipped (error)"
# WhatJobs: keyless publisher feed (10-min timeout + one retry; a hang
# must not stall the morning run — WhatJobs has hung ~30 min before.
# fetch_whatjobs.py writes jobs.json directly (not atomic), so back it
# up first and restore it if both attempts fail.)
cp jobs.json /tmp/jobs.json.bak
if ! timeout 600 python3 fetch_whatjobs.py > /tmp/whatjobs_run.log 2>&1; then
  echo "[warn] whatjobs first attempt failed or timed out, retrying once"
  if ! timeout 600 python3 fetch_whatjobs.py > /tmp/whatjobs_run.log 2>&1; then
    echo "[info] whatjobs skipped (error) — restoring jobs.json backup"
    cp /tmp/jobs.json.bak jobs.json
  fi
fi
tail -2 /tmp/whatjobs_run.log

# Admin-hidden jobs (flagged in the admin panel; export is best-effort and
# never aborts the refresh — a failed export just means no flags this run)
python3 export_job_flags.py 2>&1 | tail -2 || echo "[warn] export_job_flags failed (no flags applied)"

# normalize new jobs (pull-date stamp, contract/city cleanup) and sort newest-first
python3 normalize_jobs.py 2>&1 | tail -2 || echo "[warn] normalize failed"

# re-tag everything with the strict classifier (title-first; unmatched -> General)
python3 retag_board.py 2>&1 | tail -3 || echo "[warn] retag failed"

# --- publication gate (remediation, 30 Nov 2026) ---
# 1. Validate the refreshed jobs data. On failure the last known-good
#    snapshot is restored and the run aborts — the live board keeps serving
#    the previous deploy; nothing inconsistent is committed or pushed.
#    (Output goes to a temp log first: a pipe to tail would mask the exit
#    code, so the gate reads it from the file instead.)
if ! python3 tools/validate_jobs.py jobs.json > /tmp/ns-validate.log 2>&1; then
  tail -5 /tmp/ns-validate.log
  alert "jobs.json validation failed — restored last known-good snapshot, aborting refresh"
  cp "$LAST_GOOD" jobs.json
  exit 1
fi
tail -3 /tmp/ns-validate.log
# 1b. Sort validation (jobs-sort fix, 30 Nov 2026): the refreshed dataset
#     must be globally newest-first under the canonical comparator, with
#     no future posting date surviving. Same restore-and-abort as step 1.
if ! python3 tools/validate_sort.py jobs.json > /tmp/ns-validate-sort.log 2>&1; then
  tail -5 /tmp/ns-validate-sort.log
  alert "jobs sort validation failed — restored last known-good snapshot, aborting refresh"
  cp "$LAST_GOOD" jobs.json
  exit 1
fi
tail -3 /tmp/ns-validate-sort.log
# 2. Regenerate every static count fallback from the validated snapshot.
#    Strict: a sync failure aborts the run, it never publishes stale fallbacks.
if ! python3 tools/sync_job_counts.py > /tmp/ns-sync.log 2>&1; then
  tail -5 /tmp/ns-sync.log
  alert "count sync failed — aborting refresh, nothing published"
  exit 1
fi
tail -3 /tmp/ns-sync.log
# 3. Consistency check is a hard gate, not a warning: if the rendered pages
#    disagree with the snapshot, nothing is committed or pushed.
if ! python3 tools/check_counts.py > /tmp/ns-check.log 2>&1; then
  tail -5 /tmp/ns-check.log
  alert "count-consistency check failed — aborting refresh, nothing published"
  exit 1
fi
tail -3 /tmp/ns-check.log
rm -f "$ALERT_FILE"
# SEO Phases 4-6: regenerate static AML job/city pages and split sitemaps
# from the validated snapshot. Non-blocking: a generator failure keeps the
# previous pages/sitemaps and never stops the board refresh.
python3 tools/generate_job_pages.py 2>&1 | tail -2 || echo "[warn] job page generation failed"
python3 sitemap_gen.py 2>&1 | tail -2 || echo "[warn] sitemap generation failed"
python3 tools/seo_hygiene.py 2>&1 | tail -3 || echo "[warn] SEO hygiene defects found, see output above"
# 4. "(do not use)" feed-marker check (audit fix #1, 18 Dec 2026): the
#    marker must not survive into the data or any rendered page. Hard
#    gate like the count check: nothing is committed or pushed.
if ! python3 tools/check_no_do_not_use.py > /tmp/ns-dnu.log 2>&1; then
  tail -5 /tmp/ns-dnu.log
  alert "'(do not use)' marker found after generation — aborting refresh, nothing published"
  exit 1
fi
tail -2 /tmp/ns-dnu.log

# bump cache-buster so browsers pick up the fresh jobs.json
V=$(date +%Y%m%d%H%M)
sed -i "s|jobs.json?v=[0-9]*[a-z]*|jobs.json?v=${V}|" jobs.html

if git diff --quiet jobs.json board-counts.json jobs.html sitemap.xml sitemap-index.xml sitemap-pages.xml sitemap-blog.xml sitemap-jobs.xml jobs/manifest.json jobs/removed-urls.json jobs/skip-log.json index.html courses.html how-it-works.html course-aml-kyc.html course-data-science-ai.html course-full-stack-python.html course-servicenow.html course-stom.html course-power-bi.html course-data-analyst.html course-workday.html course-java-fullstack.html course-qa-testing.html course-ib-operations.html course-sap-fico.html course-web-development.html course-dotnet.html course-dbi.html script.js skill-gap.html naukrisala-vs-career-cracker.html; then
  echo "no changes to push"
  exit 0
fi

git add jobs.json board-counts.json jobs.html sitemap.xml sitemap-index.xml sitemap-pages.xml sitemap-blog.xml sitemap-jobs.xml jobs/manifest.json jobs/removed-urls.json jobs/skip-log.json ":(glob)jobs/*.html" ":(glob)jobs/aml-kyc/*.html" index.html courses.html how-it-works.html course-aml-kyc.html course-data-science-ai.html course-full-stack-python.html course-servicenow.html course-stom.html course-power-bi.html course-data-analyst.html course-workday.html course-java-fullstack.html course-qa-testing.html course-ib-operations.html course-sap-fico.html course-web-development.html course-dotnet.html course-dbi.html script.js skill-gap.html naukrisala-vs-career-cracker.html ats_boards.json ats_boards2.json enterprise_boards.json aml_boards.json browser_boards.json career_pages.json fetch_remoteok.py fetch_muse.py \
        jsearch_usage.json serpapi_usage.json 2>/dev/null
git add -u -- ":(glob)jobs/*.html" ":(glob)jobs/aml-kyc/*.html" 2>/dev/null
N=$(python3 -c "import json; print(json.load(open('jobs.json'))['total'])")
AML=$(python3 -c "
import json
d = json.load(open('jobs.json'))
print(sum(1 for j in d['jobs'] if j.get('course')=='aml-kyc'))")
git commit -q -m "Jobs: daily refresh (board: ${N}, ${AML} AML/KYC)"
git push -q
echo "pushed OK — board total: ${N}, AML/KYC: ${AML}"
