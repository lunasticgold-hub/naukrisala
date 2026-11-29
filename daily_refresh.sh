#!/bin/bash
# NaukriSala jobs board — daily backend refresh.
# Runs all fetchers (quota-limited ones self-skip when credits are exhausted),
# bumps the jobs.json cache-buster, commits and pushes to GitHub Pages.
# Called by the daily cron; safe to run manually too.
set -u
cd "$(dirname "$0")"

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

# refresh every static count fallback from the new jobs.json (homepage bars,
# donut, proof strip, jobs/courses/how-it-works fallbacks, COURSE_OPENINGS).
# The live JS overwrites these on every load; the fallbacks are what crawlers
# and no-JS readers see, so they must match too. Warn-only: a sync failure
# must never block the board itself from updating.
python3 tools/sync_job_counts.py 2>&1 | tail -5 || echo "[warn] count sync failed (static fallbacks may be stale; live JS still updates them)"
python3 tools/check_counts.py 2>&1 | tail -5 || echo "[warn] count-consistency check failed — see above"

# bump cache-buster so browsers pick up the fresh jobs.json
V=$(date +%Y%m%d%H%M)
sed -i "s|jobs.json?v=[0-9]*[a-z]*|jobs.json?v=${V}|" jobs.html

if git diff --quiet jobs.json jobs.html index.html courses.html how-it-works.html course-aml-kyc.html script.js skill-gap.html naukrisala-vs-career-cracker.html; then
  echo "no changes to push"
  exit 0
fi

git add jobs.json jobs.html index.html courses.html how-it-works.html course-aml-kyc.html script.js skill-gap.html naukrisala-vs-career-cracker.html ats_boards.json ats_boards2.json enterprise_boards.json aml_boards.json browser_boards.json career_pages.json fetch_remoteok.py fetch_muse.py \
        jsearch_usage.json serpapi_usage.json 2>/dev/null
N=$(python3 -c "import json; print(json.load(open('jobs.json'))['total'])")
AML=$(python3 -c "
import json
d = json.load(open('jobs.json'))
print(sum(1 for j in d['jobs'] if j.get('course')=='aml-kyc'))")
git commit -q -m "Jobs: daily refresh (board: ${N}, ${AML} AML/KYC)"
git push -q
echo "pushed OK — board total: ${N}, AML/KYC: ${AML}"
