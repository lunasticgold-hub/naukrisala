# SEO Step 0 investigation (15 Dec 2026, branch seo-ranking, base f859037)

## Stack
- Static HTML on GitHub Pages (CNAME naukrisala.in, GoDaddy DNS), no framework, no server.
- 37 root .html pages, 111 blog articles, authors/, checkout/.
- Generators (Python, tools/): generate_blog.py (posts.js -> blog HTML; NO main guard, never import), generate_courses.py, jsonld_gen.py (always --only=<slug>), apply_related.py, sync_blog_twins.py.
- Jobs: fetch_*.py fetchers (sequential only) -> normalize_jobs.py -> jobs.json (10,411 jobs, 1,790 AML & KYC) -> jobs.html renders client-side from jobs.json. Daily refresh ~07:38 IST.
- Backend: Supabase (admin/students/leads), Razorpay, Google Forms/Apps Script for counselling + popup leads. No app server.

## Duplicate URLs (Phase 1 reality)
- Live check: /blog/what-does-a-kyc-analyst-do.html = 200 AND /blog/what-does-a-kyc-analyst-do = 200. Same /jobs.html and /jobs. http:// = 200 (Enforce HTTPS off). www = TLS failure (cert covers apex only).
- Already clean: canonical tags on 149 pages point to clean URLs; 0 internal hrefs end in .html; sitemap 146 clean URLs, 0 .html; 0 OG/structured-data .html URLs.
- GitHub Pages has NO redirect config: true 301 /x.html -> /x, http->https, www->apex are impossible at this host. Options:
  A. Cloudflare free in front (nameserver move at GoDaddy, his action): redirect rules do all three in one hop, fixes www cert + HTTPS. Recommended.
  B. Migrate hosting to Vercel/Netlify (redirect config in repo).
  C. Accept canonical-only (current state; Google mostly consolidates, impressions still split in reports).
- Meta-refresh stub pages are NOT 301s and would replace real pages; not recommended.

## Phase 2 readiness
- All 10 named pages exist. Every proposed title <=60 chars (SAR exactly 60), every meta <=155 (CDD exactly 155). No trims needed.
- Flag: track-record "Since 2026" vs founded 14 Sep 2025; placement outcomes still unverified (Q14). Wording is his; confirm before apply.
- Blog title/meta live in posts.js + generated HTML: edit both or regenerate carefully.

## Phase 3 cluster
- All 5 cluster pages exist. Neighbours that may compete: what-does-an-aml-analyst-do, what-kyc-analysts-check-new-account, kyc-documents-spotting-mismatch, aml-kyc-career-path-progression.
- AML freeze (1 Dec) said no new AML articles/deployment without his yes; this brief is that yes for edits to existing pages, confirm scope.

## Phase 4 per-job pages
- AML data: 1,790 jobs; company 1,726, city 1,494, snippet 1,583, salary_text 56, posted_at all, no expiry/validThrough, no skills field, no full description (snippet only, max ~280 chars).
- Existing unmerged branch feature/job-detail-and-direct-posts already builds static JobPosting pages but only for employer-direct/direct sources (20 of 1,790 AML eligible) pending source republishing approval. This brief asks AML-wide with original summaries: decision needed on aggregator-sourced jobs (JSearch/Jooble/SerpApi terms) before generating ~1,500 pages.
- validThrough: no real expiry in data. Google wants a future date; inventing one conflicts with the never-invent rule. Options: omit (loses rich result after datePosted ages), or posted+30d labelled as listing expiry with 410 when job leaves feed.

## Phases 5-10 readiness
- AML cities >=10 jobs: Bengaluru 514, Mumbai 304, Hyderabad 159, Pune 139, Gurugram 98, Chennai 73, Noida 64, Delhi 41, Kochi 28, Ahmedabad 18, Kolkata 11 (296 no city).
- Sitemaps today: sitemap.xml (146, no lastmod) + sitemap-images.xml (652). Split + lastmod feasible from git/file dates; jobs sitemap regenerates in daily refresh.
- Indexing API: needs his Google Cloud service account + owner add in Search Console; script + queue feasible, job pages only.
- AI tools: one ai-tools.html page (title "AI Tools | NaukriSala"), tools are sections/widgets, not separate pages; Phase 8 may need 4 pages or anchored sections with unique meta impossible on one URL. Decision needed.
- Job alerts: existing backend = Supabase + Apps Script forms; WhatsApp number collection needs consent wording; propose simplest after Phase 4.
- Schema today: Organization/WebSite/WebPage sitewide, Course+CourseInstance+Offer+BreadcrumbList on course pages, Article+ImageObject+FAQPage on blogs, FAQPage homepage. Phase 10 mostly done; audit gaps.
