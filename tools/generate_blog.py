"""Generate NaukriSala blog: blog.html index + blog/<slug>.html x100 from posts.js.
Source of truth: posts.js (NS_POSTS). Re-run after any template change.
Usage: python3 tools/generate_blog.py [--only slug1,slug2]  (from the repo root)

--only regenerates just those article pages and splices only their cards
into the existing blog.html — the batch-deploy mode. The fail-closed gates
still apply to every rendered article: missing featured image, missing alt
and hook errors all stop the build (see featured_image_for and the hook
gate below). Full builds still regenerate everything.

Editorial system (2026-11-30, upGrad-inspired, NaukriSala's own design):
- Listing: editorial header, search bar ("Search Articles & More",
  titles/topics/excerpts, exact-title matches first), category pills
  (no counts), image cards (one unique Canva illustration per article —
  never a shared track photo), read time, progressive loading in 12s:
  two automatic batches on scroll, then a "Show more blogs" button;
  ?page=N deep links + <noscript> page links for crawlers/no-JS.
- Articles: breadcrumb, category + title + read time + share row, hero
  image, Table of Contents (only when 2+ headings — built from the article's
  actual H2/H3s with injected anchor IDs), long-form body, byline,
  track-relevant CTA, "Keep exploring" (tools/related.py), post footer.
- No author names, dates or view counts anywhere: posts.js carries none,
  and inventing them would be wrong. Author/publisher is the NaukriSala
  organisation (matches the Article JSON-LD jsonld_gen.py injects).
- The generator writes the extensionless blog/<slug> file only. The .html
  twin is produced by tools/sync_blog_twins.py (copy + preserve the twin's
  JSON-LD block), then jsonld_gen.py re-injects Article + BreadcrumbList
  schema. Pipeline order: generate_blog.py -> sync_blog_twins.py ->
  apply_related.py -> jsonld_gen.py. The old surgical twin-patching is
  gone: it asserted the old template's markup and would break on any
  template change.

The "Keep exploring" section at the end of each post comes from
tools/related.py (related_for_post + render_related) — the single source of
truth for related links across the whole site."""
import html
import json
import os
import re
import subprocess
import sys
from urllib.parse import quote_plus

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from related import related_for_post, render_related
from validate_blog_hooks import validate as validate_hooks
from validate_blog_image_records import validate as validate_image_records
from author_data import (AUTHOR_PAGE_DISCLOSURE, REVIEW_DISCLOSURE,
                         REVIEW_STRIP_TEMPLATE,
                         format_date, load_authors, load_reference,
                         today_ist, validate_author_record, validate_post)
# Native counselling form (2026-12-02): the shared component in
# tools/counselling.py — one fragment + counselling.css + counselling.js
# used by the blog and course generators alike. It REPLACES the embedded
# Google Form iframe (which showed Google's UI inside a 1350px frame
# with its own scrollbar). The Google Form is still the response
# destination: the form posts to an Apps Script web app (see
# tools/counselling-apps-script/) that creates exactly one Form
# response server-side. The old embed constants are gone; the endpoint
# lives in tools/counselling.py (COUNSELLING_ENDPOINT, the single
# config point) — empty until the script is deployed (TEST first).
from counselling import counselling_html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
out = subprocess.run(['node', '-e',
    "const fs=require('fs');let src=fs.readFileSync('posts.js','utf8').replace('const NS_POSTS','NS_POSTS');eval(src);console.log(JSON.stringify(NS_POSTS))"],
    capture_output=True, text=True, check=True)
POSTS = json.loads(out.stdout)
assert len(POSTS) >= 100, len(POSTS)
assert len({p['slug'] for p in POSTS}) == len(POSTS)
TRACKS = ["AML & KYC","ServiceNow","STOM","Data Science & AI","Full Stack Python",
          "Cloud & DevOps","Testing","Finance Operations","Career Change",
          "Interviews & Resume","Jobs & Placement"]
assert sorted({p['track'] for p in POSTS}) == sorted(TRACKS)

class BuildError(Exception):
    """A missing/incomplete per-article image stops the build instead of
    silently reusing a shared photo."""


# --only slug1,slug2: targeted rebuild for a batch deploy. Only those
# article pages are rendered and only their listing cards are replaced in
# the existing blog.html — everything else is left byte-for-byte alone.
# The fail-closed gates still apply to every rendered article (missing
# image, missing alt, bad hook all stop the build); the full validators
# (tools/validate_blog_images.py + tools/validate_blog_hooks.py) run the
# complete gate, including cross-article duplicate checks, before deploy.
import argparse as _argparse
_ap = _argparse.ArgumentParser(description=__doc__)
_ap.add_argument("--only", default="",
                help="comma-separated slugs to regenerate (default: all)")
ONLY = {s.strip() for s in _ap.parse_args().only.split(",") if s.strip()}
_missing = ONLY - {p["slug"] for p in POSTS}
if _missing:
    raise BuildError(f"--only slug(s) not found in posts.js: "
                     f"{', '.join(sorted(_missing))}")
TARGETS = [p for p in POSTS if p["slug"] in ONLY] if ONLY else POSTS

# Hook gate, wired into the build: an article cannot be generated with a
# missing, duplicated or blocked hook. (Full builds check every post;
# --only checks the batch — the full hook validator runs separately and
# catches cross-batch duplicates before deploy.)
_hook_errors, _hook_warnings = validate_hooks(TARGETS)
for _w in _hook_warnings:
    print(f"WARNING (hook): {_w}")
if _hook_errors:
    raise BuildError("hook validation failed:\n" + "\n".join(_hook_errors))

# Image-record gate, wired into the build (Batch 2 prevention system): an
# article cannot be generated with a missing, duplicated, generic-named,
# wrong-sized, logo-less or bad-alt image. skip_twins=True here because
# the .html twins are regenerated by sync_blog_twins.py AFTER this script
# — the twin/OG/schema half runs in the full pre-deploy validator
# (python3 tools/validate_blog_image_records.py --all). The validator
# scopes itself to the AML & KYC cluster + posts carrying the new
# image-record fields, so builds never fail over the ~90 older posts.
_img_errors, _img_warnings = validate_image_records(TARGETS, ROOT,
                                                    skip_twins=True)
for _w in _img_warnings:
    print(f"WARNING (image record): {_w}")
if _img_errors:
    raise BuildError("image-record validation failed:\n" +
                     "\n".join(_img_errors))

# Author system (2026-12-02): every post carries author/date fields in
# posts.js; the byline, author card, author page and JSON-LD all render
# from those fields, so they cannot disagree. Fail-closed: a post with a
# missing author, a bad date or a changed publication date stops the
# build instead of shipping wrong metadata. Validation runs over ALL
# posts even in --only mode (it is cheap, and the frozen-reference check
# protects every original publication date).
AUTHORS = load_authors(ROOT)
for _a in AUTHORS.values():
    _ae = validate_author_record(_a)
    if _ae:
        raise BuildError("author record invalid:\n" + "\n".join(_ae))
_AUTHOR_REF = load_reference(ROOT)
_TODAY = today_ist()
_author_errors = []
for _p in POSTS:
    _author_errors.extend(validate_post(_p, AUTHORS, _AUTHOR_REF, _TODAY))
if _author_errors:
    raise BuildError("author/date validation failed:\n" +
                     "\n".join(_author_errors))
AUTHOR = AUTHORS["abhigyan-rai"]


def image_dimensions(path):
    """True (width, height) of a JPEG or PNG file, stdlib only. Used so
    legacy images are never described with the v2 1200x675 dimensions."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return (int.from_bytes(data[16:20], "big"),
                int.from_bytes(data[20:24], "big"))
    if data[:2] != b"\xff\xd8":
        raise BuildError(f"Cannot read dimensions of {path}: not JPEG/PNG")
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            raise BuildError(f"Cannot read dimensions of {path}: bad JPEG")
        while data[i + 1] == 0xFF:  # fill bytes
            i += 1
        marker = data[i + 1]
        if marker in (0xC0, 0xC2):  # SOF0 / SOF2: precision, h, w
            return (int.from_bytes(data[i + 7:i + 9], "big"),
                    int.from_bytes(data[i + 5:i + 7], "big"))
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg_len = int.from_bytes(data[i + 2:i + 4], "big")
        if seg_len < 2:
            raise BuildError(f"Cannot read dimensions of {path}: bad JPEG")
        i += 2 + seg_len
    raise BuildError(f"Cannot read dimensions of {path}: no SOF marker")


def legacy_image_for(post):
    """Image for the 90 pre-cluster posts, which carry no per-article
    featured_image. Their live pages already use a track/course photo;
    reuse exactly that file and alt so regeneration does not change any
    visible image. The live twin hero and the live listing card must
    agree (same file, same alt) — if they don't, fail loudly instead of
    guessing which one is right. There is no generic fallback photo: a
    post whose live image cannot be established stops the build.
    (Verified 2 Dec 2026: all 90 legacy posts agree on src and alt.)
    variants=False: the single legacy file has no responsive variants,
    so cards/heroes render it as a plain <img> with its TRUE dimensions
    — never the v2 1200x675 / 800x450 numbers."""
    twin = os.path.join(ROOT, "blog", post["slug"] + ".html")
    if not os.path.exists(twin):
        raise BuildError(
            f"Article {post['slug']} has no featured_image and no twin "
            "to read a legacy image from")
    t = open(twin, encoding="utf-8").read()
    hm = re.search(r'<figure class="post-hero">(.*?)</figure>', t, re.S)
    if not hm:
        raise BuildError(
            f"Article {post['slug']} has no featured_image and no "
            "post-hero in its twin")
    himg = re.search(r'<img[^>]*>', hm.group(1))
    if not himg:
        raise BuildError(
            f"Article {post['slug']} has no featured_image and no hero "
            "img in its twin")
    hsrc = re.search(r'src="([^"]+)"', himg.group(0))
    halt = re.search(r'alt="([^"]*)"', himg.group(0))
    if not hsrc or not halt or not halt.group(1).strip():
        raise BuildError(
            f"Article {post['slug']} has no featured_image and its twin "
            "hero has no usable src/alt")
    root_src = hsrc.group(1)
    if root_src.startswith("../"):
        root_src = root_src[3:]
    # Cross-check the listing card (read before blog.html is rewritten
    # by this run): the live card must show the same image and alt.
    listing = open(os.path.join(ROOT, "blog.html"),
                   encoding="utf-8").read()
    card = None
    for mm in CARD_RE.finditer(listing):
        if f'href="blog/{post["slug"]}"' in mm.group(0):
            card = mm.group(0)
            break
    if card is None:
        raise BuildError(
            f"Article {post['slug']} has no featured_image and no card "
            "in blog.html to cross-check")
    cimg = re.search(r'<img[^>]*>', card)
    csrc = re.search(r'src="([^"]+)"', cimg.group(0)).group(1)
    calt = re.search(r'alt="([^"]*)"', cimg.group(0)).group(1)
    if csrc != root_src or calt != halt.group(1):
        raise BuildError(
            f"Article {post['slug']}: twin hero ({root_src}) and listing "
            f"card ({csrc}) disagree — refusing to pick one")
    w, h = image_dimensions(os.path.join(ROOT, root_src))
    return {"master": root_src, "large": root_src, "medium": root_src,
            "small": root_src, "alt": halt.group(1), "variants": False,
            "width": w, "height": h}


def featured_image_for(post):
    """Per-article featured image. Fail-closed: a post without one stops
    the build (see tools/validate_blog_images.py for the full gate).

    v2 (30 Nov 2026): the alt text lives top-level as featured_image_alt
    (the brief's data model) and is injected here as img["alt"] so the
    card/hero code below is unchanged.
    Legacy (2 Dec 2026): the 90 pre-cluster posts carry no
    featured_image; their image is read from the live pages
    (legacy_image_for) — same file, same alt, nothing changed."""
    img = post.get("featured_image")
    if not isinstance(img, dict):
        return legacy_image_for(post)
    for field in ("master", "large", "medium", "small"):
        if not img.get(field):
            raise BuildError(
                f"Article {post['slug']} featured_image missing {field!r}")
    alt = (post.get("featured_image_alt") or "").strip()
    if len(alt.split()) < 4:
        raise BuildError(
            f"Article {post['slug']} has no usable featured_image_alt "
            "(describe the image in >= 4 words)")
    img = dict(img)
    img["alt"] = alt
    # v2 featured images are built at 1200x675 (large) / 1600x900
    # (master) with 480w/800w WebP variants.
    img["variants"] = True
    img["width"] = 1200
    img["height"] = 675
    return img


def card_image_html(img, prefix, href):
    """The image half of a listing/library card. v2 posts get the
    responsive WebP picture; legacy posts (variants=False) get a plain
    <img> of the single live file with its TRUE dimensions — never the
    v2 800x450 numbers, and never a srcset that points twice at one
    file. The legacy alt is preserved verbatim from the live page."""
    alt = html.escape(img["alt"])
    if img.get("variants"):
        small, medium = img["small"], img["medium"]
        return (f'<a class="blog-card-img" href="{href}" tabindex="-1" '
                f'aria-hidden="true"><picture><source type="image/webp" '
                f'srcset="{prefix}{small} 480w, {prefix}{medium} 800w" '
                f'sizes="(max-width: 600px) 100vw, 33vw"><img '
                f'src="{prefix}{medium}" srcset="{prefix}{small} 480w, '
                f'{prefix}{medium} 800w" sizes="(max-width: 600px) 100vw, '
                f'33vw" width="800" height="450" alt="{alt}" loading="lazy" '
                f'decoding="async"></picture></a>')
    return (f'<a class="blog-card-img" href="{href}" tabindex="-1" '
            f'aria-hidden="true"><img src="{prefix}{img["large"]}" '
            f'width="{img["width"]}" height="{img["height"]}" alt="{alt}" '
            f'loading="lazy" decoding="async"></a>')


# NOTE (2026-11-30): TRACK_IMAGES is retired. The blog used one photo per
# track (11 files for 100 articles); every article now carries its own
# featured_image in posts.js. There is no track-level fallback anywhere —
# a post without one fails the build above. Course-card photos live in
# script.js (COURSES) and are not blog images.
# Track -> (CTA label, root-relative href) for the article footer CTA.
TRACK_COURSE = {
    "AML & KYC": ("AML & KYC course", "course-aml-kyc"),
    "ServiceNow": ("ServiceNow course", "course-servicenow"),
    "STOM": ("STOM course", "course-stom"),
    "Data Science & AI": ("Data Science & AI course", "course-data-science-ai"),
    "Full Stack Python": ("Full Stack Python course", "course-full-stack-python"),
    "Cloud & DevOps": ("All courses", "courses"),
    "Testing": ("All courses", "courses"),
    "Finance Operations": ("All courses", "courses"),
    "Career Change": ("All courses", "courses"),
    "Interviews & Resume": ("All courses", "courses"),
    "Jobs & Placement": ("Jobs board", "jobs"),
}
TRACK_HASH = {"AML & KYC": "aml-kyc", "ServiceNow": "servicenow",
              "STOM": "stom", "Data Science & AI": "data-science-ai",
              "Full Stack Python": "full-stack-python",
              "Cloud & DevOps": "cloud-devops", "Testing": "testing",
              "Finance Operations": "finance-operations",
              "Career Change": "career-change",
              "Interviews & Resume": "interviews-resume",
              "Jobs & Placement": "jobs-placement"}
BASE_URL = "https://naukrisala.in"

# Topic URLs (brief §2, 2026-12-02): /blog?topic=<slug> is the ONE
# shareable convention for a blog topic. The old #<slug> hash still
# works as a fallback (LISTING_JS reads it when no ?topic= is present),
# so old bookmarks and in-page anchors keep working.
def topic_url(track, prefix=""):
    """Shareable topic URL. prefix '' on blog.html, '../' elsewhere."""
    slug = TRACK_HASH[track]
    return f"{prefix}blog?topic={slug}" if prefix else f"?topic={slug}"

# Counselling form: the native component (tools/counselling.py). The
# iframe embed it replaces is documented in
# ~/workspace/naukrisala-blog-upgrade-audit/counselling-integration.md
# (route history: formResponse POST cannot confirm acceptance, and the
# Apps Script CLI route was blocked in the sandbox — the script is now
# deployed by hand from the browser, see
# tools/counselling-apps-script/DEPLOY.md).

LISTING_JS = r"""
var TRACK_BY_HASH = {"aml-kyc":"AML & KYC","servicenow":"ServiceNow","stom":"STOM","data-science-ai":"Data Science & AI","full-stack-python":"Full Stack Python","cloud-devops":"Cloud & DevOps","testing":"Testing","finance-operations":"Finance Operations","career-change":"Career Change","interviews-resume":"Interviews & Resume","jobs-placement":"Jobs & Placement"};
var HASH_BY_TRACK = {}; Object.keys(TRACK_BY_HASH).forEach(function(k){ HASH_BY_TRACK[TRACK_BY_HASH[k]] = k; });
var CARDS_PER_PAGE = 12;
var currentFilter = 'all';
var currentQuery = '';
var currentQueryRaw = '';
var shown = CARDS_PER_PAGE;
var autoCycles = 0;
var scrolled = false;
var appending = false;
var pubOrder = [];
var grid = null;
var sentinel = null;
var observer = null;

function nsNorm(s){
  return (s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').replace(/\s+/g, ' ').replace(/^\s+|\s+$/g, '');
}

function nsCardData(c){
  if(!c._ns){
    var t = c.querySelector('h2 a');
    var p = c.querySelector('.blog-card-body p');
    c._ns = {
      title: nsNorm(t ? t.textContent : ''),
      track: nsNorm(c.getAttribute('data-track') || ''),
      excerpt: nsNorm(p ? p.textContent : '')
    };
  }
  return c._ns;
}

function nsMatching(){
  var list = pubOrder.filter(function(c){
    return currentFilter === 'all' || c.getAttribute('data-track') === currentFilter;
  });
  if(!currentQuery) return list;
  var scored = [];
  list.forEach(function(c, i){
    var d = nsCardData(c);
    var tier = -1;
    if(d.title === currentQuery) tier = 0;
    else if(d.title.indexOf(currentQuery) !== -1) tier = 1;
    else if(d.track.indexOf(currentQuery) !== -1) tier = 2;
    else if(d.excerpt.indexOf(currentQuery) !== -1) tier = 3;
    if(tier !== -1) scored.push({c: c, tier: tier, i: i});
  });
  scored.sort(function(a, b){ return (a.tier - b.tier) || (a.i - b.i); });
  return scored.map(function(s){ return s.c; });
}

function nsVisibleCount(matching){
  return Math.min(shown, matching.length);
}

function syncPageParam(){
  try{
    var matching = nsMatching();
    var visible = nsVisibleCount(matching);
    var page = Math.max(1, Math.ceil(visible / CARDS_PER_PAGE));
    var params = new URLSearchParams();
    if(currentQueryRaw) params.set('q', currentQueryRaw);
    if(currentFilter !== 'all' && HASH_BY_TRACK[currentFilter]) params.set('topic', HASH_BY_TRACK[currentFilter]);
    if(page > 1) params.set('page', String(page));
    var qs = params.toString();
    var url = window.location.pathname + (qs ? '?' + qs : '') + window.location.hash;
    window.history.replaceState(null, '', url);
  }catch(e){}
}

function armObserver(){
  if(!sentinel) return;
  if(observer) return;
  if(!('IntersectionObserver' in window)){
    autoCycles = 2;
    return;
  }
  observer = new IntersectionObserver(function(entries){
    for(var i = 0; i < entries.length; i++){
      if(entries[i].isIntersecting) tryAutoLoad();
    }
  }, {rootMargin: '400px 0px 400px 0px'});
  observer.observe(sentinel);
}

function disarmObserver(){
  if(observer){ observer.disconnect(); observer = null; }
}

function tryAutoLoad(){
  if(appending || !scrolled || autoCycles >= 2) return;
  var matching = nsMatching();
  if(shown >= matching.length) return;
  appending = true;
  autoCycles += 1;
  shown = Math.min(shown + CARDS_PER_PAGE, matching.length);
  scrolled = false;
  renderBlog();
  appending = false;
}

function loadMoreManual(){
  if(appending) return;
  var matching = nsMatching();
  if(shown >= matching.length) return;
  appending = true;
  shown = Math.min(shown + CARDS_PER_PAGE, matching.length);
  renderBlog();
  appending = false;
  var btn = document.getElementById('blogShowMore');
  if(btn && btn.style.display !== 'none'){ try{ btn.focus({preventScroll: true}); }catch(e){ btn.focus(); } }
}

function renderBlog(){
  var matching = nsMatching();
  var total = matching.length;
  var visible = nsVisibleCount(matching);
  var order;
  if(currentQuery){
    var rest = pubOrder.filter(function(c){ return matching.indexOf(c) === -1; });
    order = matching.concat(rest);
  } else {
    order = pubOrder;
  }
  order.forEach(function(c){ grid.appendChild(c); });
  pubOrder.forEach(function(c){ c.classList.add('is-hidden'); });
  matching.forEach(function(c, i){ if(i < visible) c.classList.remove('is-hidden'); });
  var count = document.getElementById('blogCount');
  if(count){
    var label;
    if(total === 0){
      label = 'No articles found';
      if(currentQueryRaw) label += ' for \u201c' + currentQueryRaw + '\u201d';
      if(currentFilter !== 'all') label += ' in ' + currentFilter;
    } else {
      label = 'Showing ' + visible + ' of ' + total + (total === 1 ? ' article' : ' articles');
      if(currentQueryRaw) label += ' for \u201c' + currentQueryRaw + '\u201d';
      if(currentFilter !== 'all') label += ' in ' + currentFilter;
    }
    count.textContent = label;
  }
  var empty = document.getElementById('blogEmpty');
  if(empty){
    empty.hidden = total !== 0;
    var q = document.getElementById('blogEmptyQuery');
    if(q) q.textContent = currentQueryRaw ? '\u201c' + currentQueryRaw + '\u201d' : '';
  }
  var btn = document.getElementById('blogShowMore');
  var moreRemain = total > visible;
  var showBtn = moreRemain && autoCycles >= 2;
  if(btn){
    var hadFocus = (document.activeElement === btn);
    btn.style.display = showBtn ? '' : 'none';
    if(hadFocus && !showBtn){
      var c2 = document.getElementById('blogCount');
      if(c2) c2.focus();
    }
  }
  if(moreRemain && autoCycles < 2){ armObserver(); } else { disarmObserver(); }
  if(moreRemain && autoCycles < 2 && document.documentElement.scrollHeight <= window.innerHeight + 1){ scrolled = true; }
  syncPageParam();
}

function resetView(){
  shown = CARDS_PER_PAGE;
  autoCycles = 0;
  scrolled = false;
  renderBlog();
}

function applyFilter(t){
  currentFilter = t;
  document.querySelectorAll('.blog-filter').forEach(function(b){
    var on = b.getAttribute('data-track') === t;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  resetView();
}

function applyQuery(raw){
  currentQueryRaw = (raw || '').replace(/^\s+|\s+$/g, '');
  currentQuery = nsNorm(raw);
  resetView();
}

window.addEventListener('scroll', function(){
  scrolled = true;
  if(!sentinel || !observer) return;
  var r = sentinel.getBoundingClientRect();
  if(r.top < window.innerHeight + 400 && r.bottom > -400) tryAutoLoad();
}, {passive: true});
document.querySelectorAll('.blog-filter').forEach(function(btn){
  btn.addEventListener('click', function(){ applyFilter(btn.getAttribute('data-track')); });
});
var showMore = document.getElementById('blogShowMore');
if(showMore){ showMore.addEventListener('click', loadMoreManual); }
var searchForm = document.getElementById('blogSearchForm');
var searchInput = document.getElementById('blogSearchInput');
if(searchInput){
  searchInput.addEventListener('input', function(){ applyQuery(searchInput.value); });
  searchInput.addEventListener('search', function(){ applyQuery(searchInput.value); });
}
if(searchForm){
  searchForm.addEventListener('submit', function(e){
    e.preventDefault();
    if(searchInput) applyQuery(searchInput.value);
  });
}
var clearSearch = document.getElementById('blogClearSearch');
if(clearSearch){
  clearSearch.addEventListener('click', function(){
    if(searchInput){ searchInput.value = ''; }
    applyQuery('');
    if(searchInput) searchInput.focus();
  });
}
var resetFilters = document.getElementById('blogResetFilters');
if(resetFilters){
  resetFilters.addEventListener('click', function(){
    if(searchInput){ searchInput.value = ''; }
    currentQuery = '';
    currentQueryRaw = '';
    applyFilter('all');
    if(searchInput) searchInput.focus();
  });
}
grid = document.querySelector('.blog-grid');
sentinel = document.getElementById('blogSentinel');
pubOrder = Array.prototype.slice.call(document.querySelectorAll('.blog-card'));
function readUrlState(){
  var page = 1;
  var q = '';
  var topic = '';
  try{
    var params = new URLSearchParams(window.location.search);
    var p = parseInt(params.get('page'), 10);
    if(!isNaN(p) && p > 1) page = p;
    q = params.get('q') || '';
    topic = params.get('topic') || '';
  }catch(e){}
  currentFilter = 'all';
  if(topic && TRACK_BY_HASH[topic]){ currentFilter = TRACK_BY_HASH[topic]; }
  else {
    var h = window.location.hash.replace('#', '');
    if(TRACK_BY_HASH[h]){ currentFilter = TRACK_BY_HASH[h]; }
  }
  document.querySelectorAll('.blog-filter').forEach(function(b){
    var on = b.getAttribute('data-track') === currentFilter;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  if(searchInput){ searchInput.value = q; }
  currentQueryRaw = q.replace(/^\s+|\s+$/g, '');
  currentQuery = nsNorm(q);
  shown = CARDS_PER_PAGE * page;
  autoCycles = Math.min(Math.max(page - 1, 0), 2);
  renderBlog();
}
(function initBlog(){
  readUrlState();
  window.addEventListener('popstate', function(){ readUrlState(); });
})();
"""

ARTICLE_JS = r"""
(function(){
  function setLabel(btn, text){
    var l = btn.querySelector('.share-action-label');
    if(l){ l.textContent = text; } else { btn.textContent = text; }
  }
  function copyText(url, done){
    function fallback(){
      var t = document.createElement('textarea');
      t.value = url; t.style.position = 'fixed'; t.style.opacity = '0';
      document.body.appendChild(t); t.select();
      try{ document.execCommand('copy'); done(); }catch(e){}
      document.body.removeChild(t);
    }
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(url).then(done, function(){ fallback(); });
    } else { fallback(); }
  }
  Array.prototype.slice.call(document.querySelectorAll('[data-share-url]:not([data-share-more])')).forEach(function(b){
    b.addEventListener('click', function(){
      var u = b.getAttribute('data-share-url');
      function done(){
        setLabel(b, 'Link copied'); b.classList.add('copied');
        setTimeout(function(){ setLabel(b, 'Copy link'); b.classList.remove('copied'); }, 2000);
      }
      copyText(u, done);
    });
  });
  Array.prototype.slice.call(document.querySelectorAll('[data-share-more]')).forEach(function(b){
    b.addEventListener('click', function(){
      var u = b.getAttribute('data-share-url');
      var t = b.getAttribute('data-share-title') || document.title;
      function done(){
        setLabel(b, 'Link copied'); b.classList.add('copied');
        setTimeout(function(){ setLabel(b, 'More'); b.classList.remove('copied'); }, 2000);
      }
      if(navigator.share){
        navigator.share({title: t, url: u}).catch(function(err){
          if(err && err.name === 'AbortError') return;
          copyText(u, done);
        });
      } else { copyText(u, done); }
    });
  });

  var links = Array.prototype.slice.call(document.querySelectorAll('.post-contents-nav a, .post-contents-mobile nav a'));
  var heads = links.map(function(a){ return document.getElementById(a.getAttribute('href').slice(1)); }).filter(Boolean);
  var lastActive = null;
  function updateContents(){
    if(!heads.length) return;
    var pos = window.scrollY + 120, cur = heads[0];
    heads.forEach(function(hh){ if(hh.offsetTop <= pos) cur = hh; });
    links.forEach(function(a){ a.classList.toggle('active', !!(cur && a.getAttribute('href') === '#' + cur.id)); });
    if(cur && cur.id !== lastActive){
      lastActive = cur.id;
      var side = document.querySelector('.post-contents-nav a.active');
      if(side && side.scrollIntoView){ try{ side.scrollIntoView({block: 'nearest'}); }catch(e){} }
    }
  }

  var bar = document.querySelector('.reading-progress-fill');
  var body = document.querySelector('.post-body');
  function updateProgress(){
    if(!bar || !body) return;
    var rect = body.getBoundingClientRect();
    var top = rect.top + window.scrollY;
    var h = body.offsetHeight || 1;
    var range = h - window.innerHeight;
    var p;
    if(range <= 0){
      p = (rect.bottom <= window.innerHeight) ? 1 : 0;
    } else {
      p = (window.scrollY - top) / range;
    }
    if(p < 0) p = 0; if(p > 1) p = 1;
    bar.style.width = (p * 100).toFixed(2) + '%';
  }

  var ticking = false;
  function onScroll(){
    if(ticking) return;
    ticking = true;
    requestAnimationFrame(function(){
      ticking = false;
      updateContents();
      updateProgress();
    });
  }
  window.addEventListener('scroll', onScroll, {passive: true});
  window.addEventListener('resize', function(){ updateContents(); updateProgress(); });
  window.addEventListener('load', function(){ updateContents(); updateProgress(); });
  updateContents();
  updateProgress();
})();
"""

def chrome(prefix):
    """Site chrome (topbar/nav/footer) with path prefix '' (root) or '../' (blog/)."""
    home = '../' if prefix == '../' else './'
    nav = f"""<div class="topbar"><b>AML &amp; KYC Batch 9 begins 14 Jan 2027</b> &nbsp;·&nbsp; Free Demo Classes from 7–11 Jan &nbsp;·&nbsp; Enrolments Open</div>

<header class="nav" id="nav">
  <div class="wrap nav-inner">
    <a class="brand" href="{home}">
      <img class="brand-mark-img" src="{prefix}assets/brand/ns-logo-blue.png" width="112" height="112" alt="NaukriSala logo">
      <span class="brand-word">naukrisala<span class="brand-dot">.</span></span>
    </a>
    <nav class="nav-links" id="navLinks">
      <a href="{prefix}courses">Courses</a>
      <a href="{prefix}how-it-works">How it works</a>
      <a href="{prefix}fees">Fees</a>
      <a href="{prefix}jobs">Jobs</a>
      <a href="{prefix}ai-tools">AI Tools</a>
      <a href="{prefix}faq">FAQ</a>
      <a href="{prefix}blog" style="color:var(--brand-blue-text);font-weight:700">Blog</a>
      <a class="nav-contact-menu" href="{prefix}contact">Contact</a>
    </nav>
    <div class="nav-cta">
      <a class="btn btn-outline btn-sm nav-contact" href="{home}contact">Contact</a>
      <a class="btn btn-primary btn-sm" href="{home}#demo">Book free demo <span class="arr">→</span></a>
      <button type="button" class="nav-toggle" id="navToggle" aria-label="Menu" aria-expanded="false" aria-controls="navLinks">☰</button>
    </div>
  </div>
</header>"""
    foot = f"""<footer class="footer">
  <div class="wrap footer-grid">
    <div class="foot-brand">
      <a class="brand" href="{home}">
        <img class="brand-mark-img" src="{prefix}assets/brand/ns-logo-blue.png" width="112" height="112" alt="NaukriSala logo">
        <span class="brand-word">naukrisala<span class="brand-dot">.</span></span>
      </a>
      <div class="foot-social">
        <a class="soc-x" href="https://x.com/Naukrisala?s=20" target="_blank" rel="noopener" aria-label="NaukriSala on X" title="NaukriSala on X"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg></a>
        <a class="soc-li" href="https://www.linkedin.com/company/naukrysala-academy/home/?viewAsMember=true" target="_blank" rel="noopener" aria-label="NaukriSala on LinkedIn" title="NaukriSala on LinkedIn"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.225 0z"/></svg></a>
        <a class="soc-ig" href="https://www.instagram.com/naukrisala/" target="_blank" rel="noopener" aria-label="NaukriSala on Instagram" title="NaukriSala on Instagram"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2" width="20" height="20" rx="5"/><path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"/><line x1="17.5" y1="6.5" x2="17.51" y2="6.5"/></svg></a>
      </div>
      <p class="fine">Get placed first. Pay from your salary.</p>
      <a class="foot-cta" href="{home}#demo">Book a free demo <span class="arr">→</span></a>
      <p class="foot-cta-sub">AML &amp; KYC Batch 9 begins 14 Jan 2027 · Free Demo Classes from 7–11 Jan · Enrolments Open</p>
    </div>
    <nav class="foot-col">
      <h2>Top courses</h2>
      <a href="{prefix}course-aml-kyc">AML &amp; KYC</a>
      <a href="{prefix}course-servicenow">ServiceNow</a>
      <a href="{prefix}course-stom">STOM</a>
      <a href="{prefix}course-data-science-ai">Data Science &amp; AI</a>
      <a href="{prefix}course-full-stack-python">Full Stack Python</a>
      <a href="{prefix}courses">All courses</a>
    </nav>
    <nav class="foot-col">
      <h2>AI tools</h2>
      <a href="{prefix}socrates">AI Interview Coach</a>
      <a href="{prefix}resume-evaluator">Resume Evaluator</a>
      <a href="{prefix}skill-gap">Skill Gap</a>
      <a href="{prefix}apply">Apply Assistant</a>
    </nav>
    <nav class="foot-col">
      <h2>Company</h2>
      <a href="{prefix}how-it-works">How it works</a>
      <a href="{prefix}fees">Fees</a>
      <a href="{prefix}jobs">Jobs</a>
      <a href="{prefix}faq">FAQ</a>
      <a href="{prefix}contact">Contact</a>
      <a href="{prefix}track-record">Track record</a>
      <a href="{prefix}blog">Blog</a>
      <a href="{prefix}terms">Terms</a>
      <a href="{prefix}privacy">Privacy</a>
      <a href="{prefix}refund-policy">Refund Policy</a>
    </nav>
    <div class="foot-col">
      <h2>Contact</h2>
      <a href="tel:+918120694235">+91 81206 94235</a>
      <a href="https://wa.me/918120694235">Chat on WhatsApp</a>
    </div>
  </div>
  <div class="foot-mark" aria-hidden="true">#GetPlaced</div>
  <div class="wrap foot-bar">
    <p>© 2026 NaukriSala. All rights reserved.</p>
  </div>
</footer>


<script src="{prefix}script.js?v=20270101a"></script>
<script src="{prefix}contact-float.js?v=20270101a"></script>
<div class="sticky-cta" id="stickyCta" role="region" aria-label="Get placed">
  <p>Ready to get placed? Talk to us at <a href="tel:+918120694235">81206 94235</a> or <a class="sticky-cta-btn" href="{home}#demo">Book a free demo <span aria-hidden="true">&rarr;</span></a></p>
  <button type="button" class="sticky-cta-close" aria-label="Dismiss">&times;</button>
</div>
<script>(function(){{var b=document.getElementById('stickyCta');if(!b)return;try{{if(localStorage.getItem('ns-sticky-cta')==='0'){{b.hidden=true;return;}}}}catch(e){{}}var x=b.querySelector('.sticky-cta-close');if(x)x.addEventListener('click',function(){{b.hidden=true;try{{localStorage.setItem('ns-sticky-cta','0');}}catch(e){{}}}});}})();</script>"""
    return nav, foot

def head(title, desc, canon, prefix, og_type="website", og_image=None,
         og_width=None, og_height=None, extra_css=(), exact_title=False):
    img = og_image or f"{BASE_URL}/assets/brand/ns-logo-blue.png"
    og_dims = ""
    if og_width and og_height:
        og_dims = (f'\n<meta property="og:image:width" content="{og_width}">'
                   f'\n<meta property="og:image:height" content="{og_height}">')
    extra_links = "".join(
        f'\n<link rel="stylesheet" href="{prefix}{href}">'
        for href in extra_css)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-6780L68WJM"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', 'G-6780L68WJM');
</script>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html.escape(title if exact_title else title + " | NaukriSala")}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="https://naukrisala.in/{canon}">
<meta property="og:title" content="{html.escape(title if exact_title else title + ' | NaukriSala')}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="https://naukrisala.in/{canon}">
<meta property="og:image" content="{img}">{og_dims}
<meta property="og:site_name" content="NaukriSala">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title if exact_title else title + ' | NaukriSala')}">
<meta name="twitter:description" content="{html.escape(desc)}">
<meta name="twitter:image" content="{img}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{prefix}styles.css?v=20270101a">
<link rel="stylesheet" href="{prefix}home.css?v=20261202a">
<link rel="stylesheet" href="{prefix}blog.css?v=20261202e">{extra_links}
<link rel="stylesheet" href="{prefix}contact-float.css?v=20270101a">
<link rel="icon" type="image/png" href="{prefix}assets/brand/ns-logo-blue.png">
</head>
<body>
<a class="skip-link" href="#main">Skip to main content</a>
"""

def slugify(text):
    s = re.sub(r'<[^>]+>', '', text)
    s = html.unescape(s).lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s or 'section'

def add_heading_ids(body):
    """Inject unique anchor IDs into H2/H3s; return (new body, headings)."""
    seen = {}
    headings = []
    def repl(m):
        level, text = m.group(1), m.group(2)
        base = slugify(text)
        n = seen.get(base, 0) + 1
        seen[base] = n
        hid = base if n == 1 else f"{base}-{n}"
        headings.append((level, text, hid))
        return f'<h{level} id="{hid}">{text}</h{level}>'
    return re.sub(r'<h([23])>([^<]+)</h\1>', repl, body), headings

def _contents_items(headings):
    return ''.join(
        f'<li class="{"contents-h3" if lvl == "3" else "contents-h2"}">'
        f'<a href="#{hid}">{html.escape(text)}</a></li>'
        for lvl, text, hid in headings)

def contents_html(headings):
    """Desktop Contents panel: sticky sidebar nav + the 'Ask for career
    guidance' link beneath it. Generated from the article body's actual
    H2/H3s (see add_heading_ids). Shown whenever the article has at
    least one section — the 2026-12-02 TOC audit found 76 of 111
    articles have exactly one H2 (thin legacy posts, ~144 words) and
    the old >= 2 threshold hid Contents from all of them; a one-entry
    panel still navigates honestly and keeps the 3-column layout
    consistent. No sections at all (0 headings) is the only exception
    — no sections are ever invented."""
    if len(headings) < 1:
        return ''
    return (f'<aside class="post-contents" aria-label="Contents">'
            f'<nav class="post-contents-nav" aria-label="Contents">'
            f'<p class="post-contents-label">Contents</p>'
            f'<ol>{_contents_items(headings)}</ol></nav>'
            f'<a class="contents-guidance" href="#counselling">Ask for '
            f'career guidance <span aria-hidden="true">&rarr;</span></a>'
            f'</aside>')

def contents_mobile_html(headings):
    """Mobile Contents control: a native <details> above the article
    body, same heading list as the sidebar. Omitted with it (0
    headings only — see contents_html). <details>/<summary> is
    keyboard-accessible by default and announces its expanded state."""
    if len(headings) < 1:
        return ''
    return (f'<details class="post-contents-mobile">'
            f'<summary>Contents</summary>'
            f'<nav aria-label="Contents">'
            f'<ol>{_contents_items(headings)}</ol></nav></details>')

def share_html(post):
    url = f"{BASE_URL}/blog/{post['slug']}"
    text = quote_plus(post['title'])
    u = quote_plus(url)
    return (f'<div class="share-row" role="group" aria-label="Share this article">'
            f'<button type="button" class="share-btn" data-share-url="{url}"><span class="share-action-label">Copy link</span></button>'
            f'<a class="share-btn" href="https://wa.me/?text={text}%20{u}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="share-btn" href="https://twitter.com/intent/tweet?text={text}&amp;url={u}" target="_blank" rel="noopener">X</a>'
            f'<a class="share-btn" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" target="_blank" rel="noopener">LinkedIn</a>'
            f'</div>')

# Locally bundled share icons (brief §5) — no external icon font.
X_SVG = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
         '<path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214'
         '-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm'
         '-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>')
REDDIT_SVG = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
              '<path d="M12 2.5c-1.4 0-2.5 1.1-2.5 2.5 0 .3.1.6.2.9C5.6 6.8 '
              '3 9.6 3 12.5c0 4 4 7.5 9 7.5s9-3.5 9-7.5c0-2.9-2.6-5.7-6.7-6.6'
              '.1-.3.2-.6.2-.9 0-1.4-1.1-2.5-2.5-2.5zM7.6 10.2c.8 0 1.4.6 1.4'
              ' 1.4s-.6 1.4-1.4 1.4-1.4-.6-1.4-1.4.6-1.4 1.4-1.4zm8.8 0c.8 0 '
              '1.4.6 1.4 1.4s-.6 1.4-1.4 1.4-1.4-.6-1.4-1.4.6-1.4 1.4-1.4zM12 '
              '14.6c-1.6 0-3-.8-3.7-2h7.4c-.7 1.2-2.1 2-3.7 2z"/></svg>')
COPY_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
            'aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2"/>'
            '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
            '</svg>')
SHARE_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
             'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" '
             'cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.6" y1="13.5" '
             'x2="15.4" y2="17.5"/><line x1="15.4" y1="6.5" x2="8.6" y2="10.5"/>'
             '</svg>')

def share_end_html(post):
    """'Share this article' row below the author card (brief §5): X,
    LinkedIn, Reddit, Copy link, More. Share links open in a new tab, so
    the reader's article stays open. The copy button only ever says
    'Link copied' after the copy actually succeeds (see ARTICLE_JS)."""
    url = f"{BASE_URL}/blog/{post['slug']}"
    text = quote_plus(post['title'])
    u = quote_plus(url)
    title = html.escape(post['title'], quote=True)
    return (f'<section class="share-end" aria-labelledby="shareEndTitle">'
            f'<h2 id="shareEndTitle">Share this article</h2>'
            f'<div class="share-actions" role="group" aria-label="Share this article">'
            f'<a class="share-action" href="https://twitter.com/intent/tweet?text={text}&amp;url={u}" target="_blank" rel="noopener" aria-label="Share on X">{X_SVG}<span class="share-action-label">X</span></a>'
            f'<a class="share-action" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" target="_blank" rel="noopener" aria-label="Share on LinkedIn">{LINKEDIN_SVG}<span class="share-action-label">LinkedIn</span></a>'
            f'<a class="share-action" href="https://www.reddit.com/submit?url={u}&amp;title={text}" target="_blank" rel="noopener" aria-label="Share on Reddit">{REDDIT_SVG}<span class="share-action-label">Reddit</span></a>'
            f'<button type="button" class="share-action" data-share-url="{url}" aria-label="Copy article link">{COPY_SVG}<span class="share-action-label">Copy link</span></button>'
            f'<button type="button" class="share-action" data-share-more data-share-url="{url}" data-share-title="{title}" aria-label="More sharing options">{SHARE_SVG}<span class="share-action-label">More</span></button>'
            f'</div></section>')

# ---------- author system ----------
# Reuse the footer's inline LinkedIn SVG (soc-li) — no new asset.
LINKEDIN_SVG = ('<svg viewBox="0 0 24 24" fill="currentColor" '
                'aria-hidden="true"><path d="M20.447 20.452h-3.554v-5.569'
                'c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 '
                '2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 '
                '3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 '
                '7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 '
                '2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 '
                '2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452z'
                'M22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 '
                '24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 '
                '.774 23.2 0 22.225 0z"/></svg>')

EDITORIAL_POINTS = [
    "Use clear language, so a reader new to a role can follow every guide.",
    "Focus on practical career decisions, not theory for its own sake.",
    "Explain job roles and workplace skills as they actually work.",
    "Connect learning with current job-market requirements.",
    "Separate verified facts from general guidance.",
    "Avoid job guarantees and unsupported claims.",
    "Review time-sensitive material when content is updated.",
]

AUTHOR_LIB_JS = """
(function(){
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.author-filter'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('.author-lib-grid .author-lib-card'));
  var count = document.getElementById('authorLibCount');
  var moreBtn = document.getElementById('authorMore');
  var limit = 12, currentTrack = 'all';
  function applyFilter(track){
    currentTrack = track;
    var shown = 0, visible = 0;
    cards.forEach(function(c){
      var match = track === 'all' || c.getAttribute('data-track') === track;
      if(match) shown += 1;
      var show = match && visible < limit;
      if(show) visible += 1;
      c.classList.toggle('is-hidden', !show);
    });
    if(moreBtn){ moreBtn.hidden = shown <= limit; }
    buttons.forEach(function(b){
      var active = b.getAttribute('data-track') === track;
      b.classList.toggle('active', active);
      b.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    if(count){ count.textContent = shown + (shown === 1 ? ' article' : ' articles'); }
  }
  buttons.forEach(function(b){
    b.addEventListener('click', function(){ limit = 12; applyFilter(b.getAttribute('data-track')); });
  });
  if(moreBtn){ moreBtn.addEventListener('click', function(){ limit += 12; applyFilter(currentTrack); }); }
  applyFilter('all');
})();
"""


def linkedin_button(author):
    """LinkedIn button: the footer's inline SVG + visible text label.
    External link: target _blank, rel noopener, accessible label."""
    return (f'<a class="author-linkedin" href="'
            f'{html.escape(author["linkedinUrl"])}" target="_blank" '
            f'rel="noopener" aria-label="{html.escape(author["name"])} on '
            f'LinkedIn">{LINKEDIN_SVG}<span>LinkedIn</span></a>')


def dates_line(post):
    """'Published 25 October 2026 · Updated 30 November 2026' — semantic
    <time> elements (with classes, so jsonld_gen.py can read the same
    values back for the schema). Year-only posts get plain text and no
    exact date anywhere."""
    pub = post.get("datePublished")
    if pub:
        out = (f'<span class="byline-seg">Published '
               f'<time class="byline-published" '
               f'datetime="{pub}">{format_date(pub)}</time></span>')
    else:
        out = ('<span class="byline-seg">Originally published in '
               '2026</span>')
    upd = post.get("dateModified")
    if upd:
        out += (f' <span aria-hidden="true">·</span> '
                f'<span class="byline-seg">Updated '
                f'<time class="byline-updated" '
                f'datetime="{upd}">{format_date(upd)}</time></span>')
    return out


def byline_html(post):
    """Compact byline under the H1: author (linked), genuine publication
    date or 'Originally published in 2026', updated date when the article
    was meaningfully changed, review date. Read time lives in .post-meta
    already and is not duplicated here."""
    a = AUTHORS[post["authorId"]]
    rev = post.get("dateReviewed")
    rev_html = ""
    if rev:
        rev_html = (f' <span aria-hidden="true">·</span> '
                    f'<span class="byline-seg">Reviewed '
                    f'<time class="byline-reviewed" datetime="{rev}">'
                    f'{format_date(rev)}</time></span>')
    return (f'<p class="post-byline-compact">'
            f'<span class="byline-seg">Written by '
            f'<a href="../authors/abhigyan-rai">'
            f'{html.escape(a["name"])}</a></span>'
            f' <span aria-hidden="true">·</span> {dates_line(post)}'
            f'{rev_html}'
            f' <span aria-hidden="true">·</span> '
            f'<a class="byline-counselling" href="#counselling">'
            f'Get free career counselling</a></p>')


def author_card_html(post):
    """Author card + internal-review strip. Replaces the old organisation
    .post-byline block (one bio block per page). The AR monogram is
    decorative (aria-hidden). The review strip uses the brief's exact
    wording plus the disclosure sentence."""
    a = AUTHORS[post["authorId"]]
    rev = post.get("dateReviewed")
    strip = REVIEW_STRIP_TEMPLATE.format(name=a["name"],
                                         reviewed=format_date(rev))
    strip = strip.replace(
        format_date(rev),
        f'<time datetime="{rev}">{format_date(rev)}</time>', 1)
    lines = [
        '<section class="author-card" aria-label="About the author">',
        '  <span class="author-monogram" aria-hidden="true">AR</span>',
        '  <div class="author-card-body">',
        f'    <p class="author-card-name">{html.escape(a["name"])}</p>',
        f'    <p class="author-card-role">{html.escape(a["role"])}</p>',
        f'    <p class="author-card-bio">{html.escape(a["shortBio"])}</p>',
        f'    <p class="author-card-topics">Writes about: '
        f'<a href="{topic_url(post["track"], "../")}">'
        f'{html.escape(post["track"])}</a></p>',
        '    <div class="author-card-actions">',
        '      <a class="author-card-profile" '
        'href="../authors/abhigyan-rai">View author profile '
        '<span aria-hidden="true">&rarr;</span></a>',
        f'      {linkedin_button(a)}',
        '    </div>',
        '  </div>',
        '</section>',
        '<div class="author-review-strip">',
        f'  <p>{strip}</p>',
        f'  <p>{html.escape(REVIEW_DISCLOSURE)}</p>',
        '</div>',
    ]
    return "\n".join("      " + ln if ln else ln for ln in lines)


def author_library_card(p):
    """One author-page library card: the article's own featured image,
    topic, title, excerpt, publication/updated dates, read time, link.
    Same card skeleton as the blog listing, so the two cannot drift."""
    img = featured_image_for(p)
    return f'''<article class="blog-card author-lib-card" data-track="{html.escape(p["track"])}">
        {card_image_html(img, "../", "../blog/" + p["slug"])}
        <div class="blog-card-body">
          <a class="blog-tag" href="{topic_url(p["track"], "../")}">{html.escape(p["track"])}</a>
          <h2><a class="title-link" href="../blog/{p["slug"]}">{html.escape(p["title"])}</a></h2>
          <p>{html.escape(p["excerpt"])}</p>
          <p class="author-lib-dates">{dates_line(p)}</p>
          <div class="blog-card-meta"><span class="blog-read">{p["read"]} min read</span><a class="blog-more" href="../blog/{p["slug"]}">Read article &rarr;</a></div>
        </div>
      </article>'''


def featured_posts(posts):
    """Featured articles: the 3 most recently meaningfully updated
    (dateModified desc, slug asc for determinism). Falls back to the
    newest publications when nothing carries a modification date."""
    by_slug = sorted(posts, key=lambda p: p["slug"])
    by_stamp = sorted(
        by_slug,
        key=lambda p: p.get("dateModified") or p.get("datePublished") or "",
        reverse=True)
    return by_stamp[:3]


# Meta description for the author page. The full approved bio (447 chars)
# is far too long for a search snippet, so the page's meta/OG/Twitter
# description and the ProfilePage schema description use this shortened
# form - the bio's own first sentence plus its opening claim, no new
# wording. The full bio stays verbatim as the visible hero bio and as
# the Person schema description (both gate-enforced in check_authors.py).
AUTHOR_PAGE_META = ("Abhigyan Rai is the founder of NaukriSala, an online "
                    "placement-focused career academy. He writes practical "
                    "career guidance.")


def render_author_page():
    """The canonical author page. Article count, topic list, featured
    articles and the full library are all computed from posts.js — never
    hard-coded, never maintained by hand. Full builds only (--only skips
    it: it derives from every post)."""
    a = AUTHOR
    total = len(POSTS)
    topics = sorted({p["track"] for p in POSTS})
    topic_links = ", ".join(
        f'<a href="{topic_url(t, "../")}">{html.escape(t)}</a>'
        for t in topics)
    feat_cards = "\n".join(author_library_card(p)
                           for p in featured_posts(POSTS))
    lib_cards = "\n".join(author_library_card(p) for p in POSTS)
    filters = ('<button type="button" class="blog-filter author-filter '
               'active" data-track="all" aria-pressed="true">All topics'
               '</button>' + "".join(
                   f'<button type="button" class="blog-filter author-filter"'
                   f' data-track="{html.escape(t)}" aria-pressed="false">'
                   f'{html.escape(t)}</button>' for t in TRACKS))
    points = "".join(f"<li>{html.escape(x)}</li>"
                     for x in EDITORIAL_POINTS)
    nav_a, foot_a = chrome('../')
    page = head(f"{a['name']}, Founder of NaukriSala", AUTHOR_PAGE_META,
                "authors/abhigyan-rai", '../', og_type="profile") + nav_a + f"""
<main id="main">
  <section class="section">
    <div class="wrap author-wrap">
      <nav class="crumbs" aria-label="Breadcrumb">
        <a href="../">Home</a><span aria-hidden="true">&rsaquo;</span>
        <a href="../blog">Blog</a><span aria-hidden="true">&rsaquo;</span>
        <span aria-current="page">Abhigyan Rai</span>
      </nav>
      <section class="author-hero" aria-labelledby="author-name">
        <span class="author-monogram author-monogram-lg" aria-hidden="true">AR</span>
        <div class="author-hero-body">
          <h1 id="author-name">{html.escape(a["name"])}</h1>
          <p class="author-hero-role">{html.escape(a["role"])}</p>
          <p class="author-hero-bio">{html.escape(a["fullBio"])}</p>
          <p class="author-hero-stats"><strong>{total} articles</strong> &middot; <strong>{len(topics)} topics</strong></p>
          <p class="author-hero-topics">Writes about: {topic_links}</p>
          {linkedin_button(a)}
        </div>
      </section>
      <section class="author-section" aria-labelledby="author-approach">
        <h2 id="author-approach">How Abhigyan writes</h2>
        <p>Abhigyan writes the guides on this blog himself, and each one is internally reviewed by him. His working principles:</p>
        <ul class="author-approach-list">{points}</ul>
        <p>These are the principles Abhigyan follows when writing and reviewing his own articles. They describe how he writes. They are not an independent editorial policy.</p>
        <p class="author-disclosure">{html.escape(AUTHOR_PAGE_DISCLOSURE)}</p>
      </section>
      <section class="author-section" aria-labelledby="author-featured">
        <h2 id="author-featured">Featured articles</h2>
        <p class="author-section-sub">Recently updated guides, chosen by latest meaningful update.</p>
        <div class="blog-grid author-featured-grid">
{feat_cards}
        </div>
      </section>
      <section class="author-section" aria-labelledby="author-library">
        <h2 id="author-library">All articles by Abhigyan Rai</h2>
        <p class="author-lib-count" id="authorLibCount">{total} articles</p>
        <div class="blog-filters author-filters" role="group" aria-label="Filter articles by topic">{filters}</div>
        <div class="blog-grid author-lib-grid">
{lib_cards}
        </div>
        <button type="button" class="btn btn-outline author-more" id="authorMore">Load more articles</button>
      </section>
      <div class="post-cta">
        <p><strong>Your next step.</strong> Want structured training for your next move? Browse all 15 NaukriSala programmes and pick the track that fits.</p>
        <a class="btn btn-primary" href="../courses">All courses <span class="arr">&rarr;</span></a>
      </div>
    </div>
  </section>
</main>

""" + foot_a + f"""
<script>{AUTHOR_LIB_JS}</script>
</body>
</html>
"""
    os.makedirs("authors", exist_ok=True)
    open("authors/abhigyan-rai", "w", encoding="utf-8").write(page)
    open("authors/abhigyan-rai.html", "w", encoding="utf-8").write(page)

# ---------- blog listing: search + two-cycle loading ----------
# Search bar + empty state + pagination links for the listing page only.
# The search CSS lives inline here (listing-only styles, same precedent as
# the fees page inline <style>): no versioned-stylesheet bump is needed,
# and the 111 article pages are untouched.
SEARCH_STYLE = """
      <style>
      .blog-top{display:flex;align-items:flex-start;justify-content:space-between;gap:32px}
      .blog-top .blog-head{flex:1 1 auto;min-width:0}
      .blog-search{position:relative;flex:0 0 380px;max-width:380px;margin:10px 0 0}
      .blog-search-label{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
      .blog-search-icon{position:absolute;left:16px;top:50%;transform:translateY(-50%);display:flex;color:var(--muted);pointer-events:none}
      .blog-search-icon svg{width:18px;height:18px}
      .blog-search input[type=search]{width:100%;height:48px;padding:0 58px 0 46px;font:500 15px var(--font-b);color:var(--ink);background:#F4F4F5;border:1px solid var(--line-soft);border-radius:999px;outline:none}
      .blog-search input[type=search]::-webkit-search-cancel-button,.blog-search input[type=search]::-webkit-search-decoration{display:none}
      .blog-search input[type=search]::placeholder{color:var(--muted)}
      .blog-search input[type=search]:focus{border-color:var(--brand-blue);outline:2px solid var(--focus-color);outline-offset:2px;background:#fff}
      .blog-search-go{position:absolute;right:6px;top:50%;transform:translateY(-50%);width:36px;height:36px;border:none;border-radius:50%;background:var(--brand-blue);color:#fff;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
      .blog-search-go:hover{background:var(--brand-blue-hover)}
      .blog-search-go:focus-visible{outline:2px solid var(--focus-color);outline-offset:2px}
      .blog-search-go svg{width:18px;height:18px}
      .blog-empty{margin:8px 0 30px;padding:28px 24px;border:1px solid var(--line-soft);border-radius:12px;background:#fff;text-align:center}
      .blog-empty p{font-size:16px;color:var(--ink2);margin:0 0 16px}
      .blog-empty-actions{display:flex;gap:10px;justify-content:center;flex-wrap:wrap}
      .blog-empty-btn{font:700 14px var(--font-b);color:var(--navy);background:#fff;border:1px solid var(--line);border-radius:999px;padding:9px 18px;cursor:pointer}
      .blog-empty-btn:hover{border-color:var(--brand-blue);color:var(--brand-blue)}
      #blogSentinel{height:1px}
      .blog-pages{margin-top:28px;text-align:center;font-size:14px;color:var(--muted)}
      .blog-pages a{color:var(--brand-blue);font-weight:700;margin:0 4px;text-decoration:none}
      .blog-pages a:hover{text-decoration:underline}
      @media(max-width:900px){.blog-top{flex-direction:column;gap:0}.blog-search{flex:none;width:100%;max-width:none;margin:20px 0 0}}
      </style>
"""

SEARCH_FORM = """
      <form class="blog-search" id="blogSearchForm" role="search" action="/blog" method="get">
        <label class="blog-search-label" for="blogSearchInput">Search articles</label>
        <span class="blog-search-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><line x1="16.5" y1="16.5" x2="21" y2="21"/></svg></span>
        <input type="search" id="blogSearchInput" name="q" placeholder="Search Articles &amp; More" autocomplete="off">
        <button type="submit" class="blog-search-go" aria-label="Search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg></button>
      </form>
"""

EMPTY_HTML = """
      <div class="blog-empty" id="blogEmpty" hidden>
        <p>No articles match <span id="blogEmptyQuery"></span>. Try a different search or reset the filters.</p>
        <div class="blog-empty-actions">
          <button type="button" class="blog-empty-btn" id="blogClearSearch">Clear search</button>
          <button type="button" class="blog-empty-btn" id="blogResetFilters">Reset filters</button>
        </div>
      </div>
"""

# ---------- blog.html ----------
nav, foot = chrome('')
filters = (f'<button type="button" class="blog-filter active" data-track="all">All topics</button>' + ''.join(
    f'<button type="button" class="blog-filter" data-track="{html.escape(t)}">{html.escape(t)}</button>' for t in TRACKS))
def card_html(p):
    """One listing card. The image is the article's own featured image:
    responsive WebP (480w small / 800w medium) for v2 posts, the single
    live file with true dimensions for legacy posts (see
    card_image_html); descriptive alt (never the title) for v2 posts —
    legacy alts are preserved verbatim from the live page."""
    img = featured_image_for(p)
    return f'''      <article class="blog-card" data-track="{html.escape(p["track"])}">
        {card_image_html(img, "", "blog/" + p["slug"])}
        <div class="blog-card-body">
          <a class="blog-tag" href="{topic_url(p["track"])}">{html.escape(p["track"])}</a>
          <h2><a class="title-link" href="blog/{p["slug"]}">{html.escape(p["title"])}</a></h2>
          <p>{html.escape(p["excerpt"])}</p>
          <div class="blog-card-meta"><span class="blog-read">{p["read"]} min read</span><a class="blog-more" href="blog/{p["slug"]}">Read article &rarr;</a></div>
        </div>
      </article>'''


CARD_RE = re.compile(r'<article class="blog-card"[^>]*>.*?</article>', re.S)


def replace_card(listing, p):
    """Splice a freshly rendered card into the existing blog.html listing,
    replacing only the <article> block for this slug. The other 99 cards
    are left byte-for-byte alone. Fails if the card is not found (the
    listing is out of sync — regenerate it fully). The match starts at
    `<article`, so the rendered card's leading indent is stripped to keep
    the listing's indentation intact."""
    new = card_html(p).lstrip()
    found = []

    def repl(m):
        if f'href="blog/{p["slug"]}"' in m.group(0):
            found.append(True)
            return new
        return m.group(0)

    out = CARD_RE.sub(repl, listing)
    if not found:
        raise BuildError(
            f"listing card for {p['slug']} not found in blog.html — "
            "regenerate the full listing")
    return out


if ONLY:
    # Targeted rebuild: only these cards change in the existing listing.
    _listing = open('blog.html', encoding='utf-8').read()
    for _p in TARGETS:
        _listing = replace_card(_listing, _p)
    open('blog.html', 'w', encoding='utf-8').write(_listing)
else:
    cards = '\n'.join(card_html(p) for p in POSTS)
    # 12 = CARDS_PER_PAGE in LISTING_JS; one link per batch of the library.
    page_links = ' '.join(f'<a href="?page={n}">{n}</a>'
                          for n in range(1, (len(POSTS) + 11) // 12 + 1))
    blog_html = (head('Blog', 'Practical guides for the careers NaukriSala trains for: compliance, ServiceNow, data, cloud, and the job hunt itself.', 'blog', '') + nav + f"""
<main id="main">
  <section class="section">
    <div class="wrap">
      <div class="blog-top">
      <div class="blog-head">
        <p class="eyebrow"><span class="dot"></span>Blog</p>
        <h1>Insights for your next career move.</h1>
        <p class="blog-lede">Practical knowledge, industry insights and career guidance to help you understand the roles you're working towards.</p>
      </div>
{SEARCH_STYLE}{SEARCH_FORM}      </div>
      <p class="blog-count" id="blogCount" role="status" aria-live="polite" tabindex="-1"></p>
      <div class="blog-filters">{filters}</div>
      <div class="blog-grid">
{cards}
      </div>
      <div id="blogSentinel" aria-hidden="true"></div>
{EMPTY_HTML}
      <div class="show-more-wrap"><button type="button" class="show-more-btn" id="blogShowMore">Show more blogs</button></div>
      <noscript><nav class="blog-pages" aria-label="Blog pages">Pages: {page_links}</nav></noscript>
    </div>
  </section>
</main>

""" + foot + f"""
<script>{LISTING_JS}</script>
</body>
</html>
""")
    open('blog.html', 'w', encoding='utf-8').write(blog_html)

# ---------- post pages ----------
nav2, foot2 = chrome('../')
os.makedirs('blog', exist_ok=True)
# "Keep exploring": same-track guides first, then the track's
# course/jobs pages — see tools/related.py.
for p in POSTS:
    if ONLY and p["slug"] not in ONLY:
        continue
    related_html = render_related(related_for_post(p, POSTS), prefix='../',
                                  current='blog/' + p['slug'], indent='      ')
    body, headings = add_heading_ids(p['body'])
    img = featured_image_for(p)
    hero_alt = html.escape(img["alt"])
    if img.get("variants"):
        hero = (f'<figure class="post-hero"><picture><source type="image/webp" srcset="../{img["large"]} 1200w, ../{img["master"]} 1600w" sizes="(max-width: 760px) 100vw, 760px"><img fetchpriority="high" src="../{img["large"]}" srcset="../{img["large"]} 1200w, ../{img["master"]} 1600w" sizes="(max-width: 760px) 100vw, 760px" width="1200" height="675" alt="{hero_alt}" decoding="async"></picture></figure>')
    else:
        # Legacy single file: plain <img> with its TRUE dimensions, as
        # the live page already had it — no invented srcset, no 1200x675.
        hero = (f'<figure class="post-hero"><img fetchpriority="high" src="../{img["large"]}" width="{img["width"]}" height="{img["height"]}" alt="{hero_alt}" decoding="async"></figure>')
    cta_label, cta_href = TRACK_COURSE[p['track']]
    # Per-post CTA anchor (posts.js "course_cta") when present, for the
    # track's own course page only — never overrides a non-course CTA
    # such as "Jobs board" or "All courses".
    if p.get("course_cta") and cta_href.startswith("course-"):
        cta_label = p["course_cta"]
    if cta_href.startswith('course-'):
        cta_line = (f"Want to learn {html.escape(p['track'])} properly? The "
                    f"{html.escape(p['track'])} programme covers this in live "
                    f"classes, with interview prep and placement support.")
    elif cta_href == 'jobs':
        cta_line = ("Looking for your next role? See live openings matched "
                    "to these guides on the jobs board.")
    else:
        cta_line = ("Want structured training for your next move? Browse all "
                    "15 NaukriSala programmes and pick the track that fits.")
    has_contents = len(headings) >= 1
    layout_class = ("post-layout" if has_contents
                    else "post-layout post-layout-single")
    page = head(p.get('seoTitle', p['title']), p.get('seoDescription', p['excerpt']), f"blog/{p['slug']}", '../', exact_title=bool(p.get('seoTitle')),
                og_type='article',
                og_image=f"{BASE_URL}/{img['large']}",
                og_width=img["width"], og_height=img["height"],
                extra_css=("counselling.css?v=20270101a",)) + nav2 + f"""
<div class="reading-progress" aria-hidden="true"><div class="reading-progress-fill"></div></div>
<main id="main">
  <section class="section">
    <div class="wrap post-wrap">
      <nav class="crumbs" aria-label="Breadcrumb">
        <a href="../">Home</a><span aria-hidden="true">&rsaquo;</span>
        <a href="../blog">Blog</a><span aria-hidden="true">&rsaquo;</span>
        <a href="{topic_url(p['track'], '../')}">{html.escape(p['track'])}</a><span aria-hidden="true">&rsaquo;</span>
        <span aria-current="page">{html.escape(p['title'])}</span>
      </nav>
      <a class="eyebrow" href="{topic_url(p['track'], '../')}"><span class="dot"></span>{html.escape(p['track'])}</a>
      <h1>{html.escape(p['title'])}</h1>
      <div class="post-meta"><span class="blog-read">{p['read']} min read</span>{share_html(p)}</div>
      {byline_html(p)}
      {hero}
    </div>
    <div class="wrap post-layout-wrap">
      <div class="{layout_class}">
{contents_html(headings)}
        <div class="post-main">
{contents_mobile_html(headings)}
          <div class="post-body">{body}</div>
{author_card_html(p)}
{share_end_html(p)}
{related_html}
          <div class="post-cta">
            <p><strong>Your next step.</strong> {cta_line}</p>
            <a class="btn btn-primary" href="../{cta_href}">{html.escape(cta_label)} <span class="arr">&rarr;</span></a>
          </div>
          <div class="post-foot">
            <a class="link-arrow" href="../blog">&larr; Back to the blog</a>
            <a class="btn btn-primary" href="../#demo">Book a free demo <span class="arr">→</span></a>
          </div>
        </div>
{counselling_html("../", variant="sidebar")}
      </div>
    </div>
  </section>
</main>

""" + foot2 + f"""
<script src="../counselling.js?v=20270101a"></script>
<script>{ARTICLE_JS}</script>
</body>
</html>
"""
    # The generator writes the extensionless file only. The .html twin is
    # produced by tools/sync_blog_twins.py (copy + preserve the twin's
    # JSON-LD block), then jsonld_gen.py refreshes the schema. Pipeline:
    # generate_blog.py -> sync_blog_twins.py -> apply_related.py -> jsonld_gen.py
    open(f"blog/{p['slug']}", 'w', encoding='utf-8').write(page)

# ---------- author page ----------
# Full builds only: the page derives from every post, so a --only batch
# must not regenerate it from a partial set.
if not ONLY:
    render_author_page()
print('generated blog.html +', len(TARGETS) if ONLY else len(POSTS),
      'post pages (extensionless; twins via sync_blog_twins.py)'
      + (' — --only: ' + ', '.join(sorted(ONLY)) if ONLY else ''))
