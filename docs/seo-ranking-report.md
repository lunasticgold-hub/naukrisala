# NaukriSala SEO ranking programme: Phases 1-10 report (15 Dec 2026)

Branch `seo-ranking`, base `f859037`. Nothing pushed, merged or deployed.
Owner said "do all phases" on 15 Dec 2026, lifting the per-phase gates.
Commits: Step 0 `d955567`, Phase 1 `baca209`, Phase 2 `6131554`,
Phase 3 `d9b1e4b`, Phase 4 `feb4892`, Phase 5 `75748d6`, Phase 6 `f57ddc7`,
Phase 7 `4b5e449`, Phase 8 `9684779`, Phase 9 `48e79d9`, Phase 10 `5d5847e`.

## Phase 1: duplicate URLs (repo-side done, activation pending owner)
- Audit of 150 HTML pages: 0 internal hrefs ending .html, 0 canonicals,
  OG or structured-data URLs ending .html, 0 .html URLs in sitemap.
  Canonicals on every indexable page (404/admin are noindex).
- Cloudflare redirect package: `config/cloudflare-redirect-rules.json` +
  `docs/cloudflare-redirects.md`. Two rules give one-hop 301s for any
  www/http/.html combination to https://naukrisala.in clean URLs, query
  strings preserved. No meta-refresh stubs.
- Verifier `tools/verify_redirects.py` run live 15 Dec: 149/149 .html URLs
  return 200 with no Location (FAIL, expected before Cloudflare, because
  GitHub Pages serves both forms). http://naukrisala.in/jobs returns 200.
  www still has the certificate problem. After nameserver move, rerun the
  verifier; every line must PASS.
- OWNER ACTION: Cloudflare account + zone, verify imported DNS (mail
  records DNS-only), GoDaddy nameserver change, proxy apex/www, add rules.
  Exact steps in docs/cloudflare-redirects.md.

## Phase 2: title/meta rewrites (done)
Exact owner wording applied to all 10 pages, H1/body unchanged, OG/Twitter
synced. Titles 52-60 chars, metas 125-155 chars, no trims needed.
Before/after table: docs/seo-phase2-before-after.md. Blog values stored as
seoTitle/seoDescription in posts.js; generator prefers them.
Flag: track-record "Since 2026" applied exactly as dictated, but the academy
was founded Sep 2025 and placement outcomes are unverified (Q14). Confirm
wording before deploy.

## Phase 3: KYC cluster (done)
Definition sentence applied as the opening of what-does-a-kyc-analyst-do.
All 5 cluster pages link to each other with descriptive anchors and to
/course-aml-kyc and /jobs. aml-vs-kyc-vs-cdd-vs-edd does not target
"CDD vs EDD" in title/intro and links to the CDD page with that anchor.
Competitors reported in docs/seo-phase3-cluster.md. No merges/deletes.

## Phase 4: per-job pages (done)
Generator `tools/generate_job_pages.py`, idempotent, removes stale pages,
writes jobs/manifest.json, jobs/removed-urls.json, jobs/skip-log.json.
AML & KYC jobs: 1,790 total, 498 eligible pages generated at
/jobs/<slug>-<id>, server-rendered, original summary from structured data,
employer text never copied, skills only when explicitly in title/snippet,
salary/type only from source. validThrough = posted_at + 30 days.
Skipped 1,292: validThrough already past 949, missing city 273,
missing company 64, thin (no usable snippet/skills) 6.
Jobs board first page (50 newest) is now static HTML inside #grid, AML
entries link to detail pages; JS board replaces it on load, filters/sort
unchanged. Removed pages: static host cannot return 410; removed-urls.json
feeds the Indexing API URL_DELETED and can drive a Cloudflare 410 rule.
Sample page: /jobs/12th-dec-26-walk-in-drive-financial-crime-ana-aml-rightsource-noida-js-bm5mbff0tu1oz0p3umrzyufbqufbqt09okvzd0jd
Sample JobPosting JSON-LD: title, original description, datePosted
2026-12-05, validThrough 2027-01-04, hiringOrganization AML RightSource,
jobLocation Noida IN, identifier, directApply false, employmentType
FULL_TIME, skills "KYC, AML, financial crime, compliance".

## Phase 5: city landing pages (done)
11 pages at /jobs/aml-kyc/<city> for cities with >=10 live AML jobs.
Threshold and headline count use live AML jobs; each page lists all of them
newest first, detailed pages linked internally, the rest to the employer.
Live/detailed: Bengaluru 514/156, Mumbai 304/104, Hyderabad 159/63,
Pune 139/37, Gurugram 98/43, Chennai 73/22, Noida 64/21, Delhi 41/13,
Kochi 28/12, Ahmedabad 18/2, Kolkata 11/3. Each links /course-aml-kyc.

## Phase 6: sitemaps and robots (done)
sitemap-index.xml + sitemap-pages.xml (35) + sitemap-blog.xml (111) +
sitemap-jobs.xml (509: 498 jobs + 11 cities); sitemap-images.xml (652
images) referenced from the index; sitemap.xml mirrors the index so the
existing Search Console submission stays valid. Clean URLs only.
lastmod: git history for pages/blog, posting dates for job/city pages,
never build time. robots.txt references the index + image sitemap,
blocks nothing. daily_refresh.sh regenerates job/city pages and sitemaps
after the publication gate (non-blocking) and stages them, including
deletions of stale job pages.

## Phase 7: Indexing API (script done, owner setup pending)
tools/indexing_api.py: job detail pages only (refuses city/blog/other),
URL_UPDATED + URL_DELETED, daily quota (default 200), persistent queue/log
in jobs/indexing-state.json (gitignored), env-var credentials only,
dry-run by default. Fixture tests pass (tools/test_indexing_api.py).
Dry-run 15 Dec: queued 498, batch 200, deferred 298, nothing submitted.
OWNER ACTION: Google Cloud project, enable Web Search Indexing API,
service account + JSON key outside repo, add service account as Owner in
Search Console, set GOOGLE_INDEXING_SERVICE_ACCOUNT_JSON.
Steps: docs/indexing-api-setup.md.

## Phase 8: free tools SEO pages (done)
The four tools already had their own pages; they now have search-friendly
titles (52-55 chars) and metas (140-147 chars), a crawlable intro section,
and links to jobs, courses and each other: /resume-evaluator, /skill-gap,
/socrates, /apply. Existing /ai-tools page and tools untouched.

## Phase 9: job alerts (built, backend activation pending owner)
Signup (name, WhatsApp, track, explicit consent) on the jobs board and all
509 generated job/city pages via job-alerts.js. Backend artifact:
docs/supabase-job-alerts.sql (ns_job_alerts, public insert-only RLS, read
requires login). job-alerts-config.js ships empty: until configured, the
form honestly says signup is not switched on and offers a WhatsApp link;
it never fakes success and collects nothing. OWNER ACTION: run the SQL in
Supabase, paste project URL + anon key into job-alerts-config.js, test.
Steps: docs/job-alerts-setup.md. Telegram link not added: no URL given.

## Phase 10: schema (done)
Audit of 658 HTML files: Organization 656, BreadcrumbList 655,
JobPosting 498, Article 111, Course 15/15 course pages, WebSite 147.
Filled Organization on generated job/city pages and BreadcrumbList on the
19 root pages that lacked it. No FAQPage added (137 pre-existing).
All JSON-LD parses, 0 errors.

## Final verification (15 Dec 2026, branch)
- Em-dash guard: PASS, 708 files.
- Internal .html hrefs: 0. JSON-LD parse errors: 0.
- Sitemap XML: index/pages/blog/jobs/images all valid.
- Random sample, 3 job + 3 city + 3 tool pages: file exists, core content
  in HTML source, canonical clean, present in correct sitemap. PASS.
- Local server spot check: city page, tool page, sitemap-index, robots
  return 200. Clean-URL behaviour itself is GitHub Pages/Cloudflare side.
- Indexing API fixture tests PASS; posts.js and job-alerts.js syntax OK.

## Not done, and why
- Live 301s: impossible on GitHub Pages; needs owner Cloudflare activation.
- Indexing API submissions: needs owner service account + GSC owner add.
- Job-alert data collection: needs owner Supabase SQL + config keys.
- Telegram footer link: no channel URL provided.
- Deploy/push/merge: not authorized; branch awaits owner review. Note the
  daily refresh on main will not generate job pages/sitemaps until this
  branch merges, and the first post-merge refresh creates ~509 pages.
