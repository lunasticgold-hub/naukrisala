# Phase 1: duplicate URL redirects (Cloudflare package)

Status: repo-side package ready, NOT live. GitHub Pages has no redirect
configuration, so true 301s need Cloudflare in front of the site. Activation
is an owner action (below); nothing in DNS was changed by this branch.

## Repo audit (15 Dec 2026, branch seo-ranking)
- 150 HTML pages checked (37 root, 111 blog, 1 author, checkout).
- Internal hrefs ending in .html: 0.
- Canonical tags pointing at .html URLs: 0. Canonicals present on every
  indexable page (404.html and admin.html are noindex and have none).
- Open Graph URLs ending in .html: 0. Structured-data URLs ending in .html: 0.
- sitemap.xml .html URLs: 0.

## Rules to apply
Machine-readable copy: `config/cloudflare-redirect-rules.json`.
In Cloudflare dashboard: zone naukrisala.in, Rules, Redirect Rules, create
two rules in this order. Both: type Dynamic, status 301, preserve query
string ON.

Rule 1, index.html to directory root:
- When: `(http.request.uri.path matches "^(/.*)?/index\\.html$") or (http.request.uri.path eq "/index.html")`
- Target: `concat("https://naukrisala.in", regex_replace(http.request.uri.path, "/index\\.html$", "/"))`

Rule 2, www/http/.html to https apex clean URL (one hop for any combination):
- When: `(http.host eq "www.naukrisala.in") or (not ssl) or (http.request.uri.path matches "\\.html$")`
- Target: `concat("https://naukrisala.in", regex_replace(http.request.uri.path, "\\.html$", ""))`

Also enable: SSL/TLS mode Full (or Flexible only if origin HTTPS is off),
Always Use HTTPS can stay off because Rule 2 handles http in the same hop as
www/.html; turning it on as well can add a second hop for www+http+.html.

## Owner activation steps
1. Create a free Cloudflare account and add zone naukrisala.in; let it import
   existing DNS records and check every record matches GoDaddy (A/CNAME for
   the site, MX/SPF/DKIM/DMARC for mail must be DNS-only, not proxied).
2. At GoDaddy, replace the nameservers with the two Cloudflare nameservers.
3. Wait for the zone to show Active, set the apex and www records to Proxied.
4. Add the two Redirect Rules above.
5. Run `python3 tools/verify_redirects.py` and confirm every line passes.

## Verification
`tools/verify_redirects.py` curls every .html URL on the live site (plus http
and www variants of clean URLs) and reports status + Location per URL.
Before Cloudflare activation it is expected to FAIL: GitHub Pages serves
both /x.html and /x with 200, http with 200, and www has a certificate error.
After activation every .html URL must 301 to the clean URL, which returns 200.
