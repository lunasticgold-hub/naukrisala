"""Generate NaukriSala blog: blog.html index + blog/<slug>.html x100 from posts.js.
Source of truth: posts.js (NS_POSTS). Re-run after any template change.
Usage: python3 tools/generate_blog.py [--only slug1,slug2]  (from the repo root)

--only regenerates just those article pages and splices only their cards
into the existing blog.html — the batch-deploy mode. The fail-closed gates
still apply to every rendered article: missing featured image, missing alt
and hook errors all stop the build (see featured_image_for and the hook
gate below). Full builds still regenerate everything.

Editorial system (2026-11-30, upGrad-inspired, NaukriSala's own design):
- Listing: editorial header, category pills (no counts), image cards
  (one unique Canva illustration per article — never a shared track
  photo), read time, progressive "Show more" (12 at a time; filters show
  all matches).
- Articles: breadcrumb, category + title + read time + share row, hero
  image, Quick Summary (excerpt + "In this article" from the real H2s),
  Table of Contents (only when 2+ headings — built from the article's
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


def featured_image_for(post):
    """Per-article featured image. Fail-closed: a post without one stops
    the build (see tools/validate_blog_images.py for the full gate).

    v2 (30 Nov 2026): the alt text lives top-level as featured_image_alt
    (the brief's data model) and is injected here as img["alt"] so the
    card/hero code below is unchanged."""
    img = post.get("featured_image")
    if not isinstance(img, dict):
        raise BuildError(
            f"Article {post['slug']} has no unique featured image")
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
    return img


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

LISTING_JS = """
var TRACK_BY_HASH = {"aml-kyc":"AML & KYC","servicenow":"ServiceNow","stom":"STOM","data-science-ai":"Data Science & AI","full-stack-python":"Full Stack Python","cloud-devops":"Cloud & DevOps","testing":"Testing","finance-operations":"Finance Operations","career-change":"Career Change","interviews-resume":"Interviews & Resume","jobs-placement":"Jobs & Placement"};
var CARDS_PER_PAGE = 12;
var currentFilter = 'all';
var shown = CARDS_PER_PAGE;
function renderBlog(){
  var cards = Array.prototype.slice.call(document.querySelectorAll('.blog-card'));
  var matching = cards.filter(function(c){return currentFilter === 'all' || c.getAttribute('data-track') === currentFilter;});
  cards.forEach(function(c){c.classList.add('is-hidden');});
  var limit = currentFilter === 'all' ? shown : matching.length;
  matching.forEach(function(c, i){if(i < limit) c.classList.remove('is-hidden');});
  var count = document.getElementById('blogCount');
  if(count){
    if(currentFilter === 'all'){
      count.textContent = 'Showing ' + Math.min(limit, matching.length) + ' of ' + matching.length + ' articles';
    } else {
      count.textContent = matching.length + (matching.length === 1 ? ' article' : ' articles') + ' in ' + currentFilter;
    }
  }
  var btn = document.getElementById('blogShowMore');
  if(btn){btn.style.display = (currentFilter === 'all' && matching.length > shown) ? '' : 'none';}
}
function applyFilter(t){
  currentFilter = t;
  shown = CARDS_PER_PAGE;
  document.querySelectorAll('.blog-filter').forEach(function(b){b.classList.toggle('active', b.getAttribute('data-track') === t);});
  renderBlog();
}
document.querySelectorAll('.blog-filter').forEach(function(btn){
  btn.addEventListener('click', function(){ applyFilter(btn.getAttribute('data-track')); });
});
var showMore = document.getElementById('blogShowMore');
if(showMore){showMore.addEventListener('click', function(){shown += CARDS_PER_PAGE; renderBlog();});}
var h = window.location.hash.replace('#','');
if(TRACK_BY_HASH[h]){applyFilter(TRACK_BY_HASH[h]);} else {renderBlog();}
"""

ARTICLE_JS = """
(function(){
  var b=document.querySelector('[data-share-url]');
  if(b){
    b.addEventListener('click',function(){
      var u=b.getAttribute('data-share-url');
      function done(){b.textContent='Link copied';b.classList.add('copied');setTimeout(function(){b.textContent='Copy link';b.classList.remove('copied');},2000);}
      function fallback(){var t=document.createElement('textarea');t.value=u;document.body.appendChild(t);t.select();try{document.execCommand('copy');done();}catch(e){}document.body.removeChild(t);}
      if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(u).then(done,function(){fallback();});}else{fallback();}
    });
  }
  var links=document.querySelectorAll('.toc a');
  if(!links.length) return;
  var heads=Array.prototype.slice.call(links).map(function(a){return document.getElementById(a.getAttribute('href').slice(1));}).filter(Boolean);
  function onScroll(){
    var pos=window.scrollY+120, cur=heads[0];
    heads.forEach(function(hh){if(hh.offsetTop<=pos)cur=hh;});
    links.forEach(function(a){a.classList.toggle('active', cur && a.getAttribute('href')==='#'+cur.id);});
  }
  window.addEventListener('scroll',onScroll,{passive:true});onScroll();
})();
"""

def chrome(prefix):
    """Site chrome (topbar/nav/footer) with path prefix '' (root) or '../' (blog/)."""
    home = '../' if prefix == '../' else './'
    nav = f"""<div class="topbar"><b>AML &amp; KYC Batch 9 begins 10 Jan 2027</b> &nbsp;·&nbsp; Free Demo Classes from 2–7 Jan &nbsp;·&nbsp; Enrolments Open</div>

<header class="nav" id="nav">
  <div class="wrap nav-inner">
    <a class="brand" href="{home}">
      <img class="brand-mark-img" src="{prefix}assets/brand/ns-logo-blue.png" alt="NaukriSala logo">
      <span class="brand-word">naukrisala<span class="brand-dot">.</span></span>
    </a>
    <nav class="nav-links" id="navLinks">
      <a href="{prefix}courses">Courses</a>
      <a href="{prefix}how-it-works">How it works</a>
      <a href="{prefix}fees">Fees</a>
      <a href="{prefix}jobs">Jobs</a>
      <a href="{prefix}ai-tools">AI Tools</a>
      <a href="{prefix}faq">FAQ</a>
      <a href="{prefix}blog">Blog</a>
    </nav>
    <div class="nav-cta">
      <a class="btn btn-outline btn-sm nav-contact" href="{home}contact">Contact</a>
      <a class="btn btn-primary btn-sm" href="{home}#demo">Book free demo <span class="arr">→</span></a>
      <button type="button" class="nav-toggle" id="navToggle" aria-label="Menu">☰</button>
    </div>
  </div>
</header>"""
    foot = f"""<footer class="footer">
  <div class="wrap footer-grid">
    <div class="foot-brand">
      <a class="brand" href="{home}">
        <img class="brand-mark-img" src="{prefix}assets/brand/ns-logo-blue.png" alt="NaukriSala logo">
        <span class="brand-word">naukrisala<span class="brand-dot">.</span></span>
      </a>
      <div class="foot-social">
        <a class="soc-x" href="https://x.com/Naukrisala?s=20" target="_blank" rel="noopener" aria-label="NaukriSala on X" title="NaukriSala on X"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg></a>
        <a class="soc-li" href="https://www.linkedin.com/company/naukrysala-academy/home/?viewAsMember=true" target="_blank" rel="noopener" aria-label="NaukriSala on LinkedIn" title="NaukriSala on LinkedIn"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.225 0z"/></svg></a>
        <a class="soc-ig" href="https://www.instagram.com/naukrisala/" target="_blank" rel="noopener" aria-label="NaukriSala on Instagram" title="NaukriSala on Instagram"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2" width="20" height="20" rx="5"/><path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"/><line x1="17.5" y1="6.5" x2="17.51" y2="6.5"/></svg></a>
      </div>
      <p class="fine">Get placed first. Pay from your salary.</p>
      <a class="foot-cta" href="{home}#demo">Book a free demo <span class="arr">→</span></a>
      <p class="foot-cta-sub">AML &amp; KYC Batch 9 begins 10 Jan 2027 · Free Demo Classes from 2–7 Jan · Enrolments Open</p>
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


<script src="{prefix}script.js"></script>
<script src="{prefix}contact-float.js?v=20261123c"></script>
<div class="sticky-cta" id="stickyCta" role="region" aria-label="Get placed">
  <p>Ready to get placed? Talk to us at <a href="tel:+918120694235">81206 94235</a> or <a class="sticky-cta-btn" href="{home}#demo">Book a free demo <span aria-hidden="true">&rarr;</span></a></p>
  <button type="button" class="sticky-cta-close" aria-label="Dismiss">&times;</button>
</div>
<script>(function(){{var b=document.getElementById('stickyCta');if(!b)return;try{{if(localStorage.getItem('ns-sticky-cta')==='0'){{b.hidden=true;return;}}}}catch(e){{}}var x=b.querySelector('.sticky-cta-close');if(x)x.addEventListener('click',function(){{b.hidden=true;try{{localStorage.setItem('ns-sticky-cta','0');}}catch(e){{}}}});}})();</script>"""
    return nav, foot

def head(title, desc, canon, prefix, og_type="website", og_image=None,
         og_width=None, og_height=None):
    img = og_image or f"{BASE_URL}/assets/brand/ns-logo-blue.png"
    og_dims = ""
    if og_width and og_height:
        og_dims = (f'\n<meta property="og:image:width" content="{og_width}">'
                   f'\n<meta property="og:image:height" content="{og_height}">')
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
<title>{html.escape(title)} | NaukriSala</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="https://naukrisala.in/{canon}">
<meta property="og:title" content="{html.escape(title)} | NaukriSala">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="https://naukrisala.in/{canon}">
<meta property="og:image" content="{img}">{og_dims}
<meta property="og:site_name" content="NaukriSala">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title)} | NaukriSala">
<meta name="twitter:description" content="{html.escape(desc)}">
<meta name="twitter:image" content="{img}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{prefix}styles.css?v=20261130h">
<link rel="stylesheet" href="{prefix}home.css?v=20261130b">
<link rel="stylesheet" href="{prefix}blog.css?v=20261130c">
<link rel="stylesheet" href="{prefix}contact-float.css?v=20261130a">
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

def summary_html(post, headings):
    """Quick Summary: the excerpt plus 'In this article' from the real H2s."""
    h2s = [(t, i) for lvl, t, i in headings if lvl == '2']
    items = ''.join(
        f'<li><a href="#{i}">{html.escape(t)}</a></li>' for t, i in h2s)
    covers = (f'<p class="summary-covers">In this article:</p><ul>{items}</ul>'
              if items else '')
    return (f'<aside class="summary-box" aria-label="Quick summary">'
            f'<p class="summary-label">Quick summary</p>'
            f'<p>{html.escape(post["excerpt"])}</p>{covers}</aside>')

def toc_html(headings):
    """Table of Contents from the real headings. None when under 2 — a
    one-item TOC helps nobody; it appears once the article has sections."""
    if len(headings) < 2:
        return ''
    items = ''.join(
        f'<li class="{"toc-h3" if lvl == "3" else "toc-h2"}">'
        f'<a href="#{hid}">{html.escape(text)}</a></li>'
        for lvl, text, hid in headings)
    return (f'<nav class="toc" aria-label="On this page">'
            f'<p class="toc-label">On this page</p><ol>{items}</ol></nav>')

def share_html(post):
    url = f"{BASE_URL}/blog/{post['slug']}"
    text = quote_plus(post['title'])
    u = quote_plus(url)
    return (f'<div class="share-row" role="group" aria-label="Share this article">'
            f'<button type="button" class="share-btn" data-share-url="{url}">Copy link</button>'
            f'<a class="share-btn" href="https://wa.me/?text={text}%20{u}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="share-btn" href="https://twitter.com/intent/tweet?text={text}&amp;url={u}" target="_blank" rel="noopener">X</a>'
            f'<a class="share-btn" href="https://www.linkedin.com/sharing/share-offsite/?url={u}" target="_blank" rel="noopener">LinkedIn</a>'
            f'</div>')

# ---------- blog.html ----------
nav, foot = chrome('')
filters = (f'<button type="button" class="blog-filter active" data-track="all">All topics</button>' + ''.join(
    f'<button type="button" class="blog-filter" data-track="{html.escape(t)}">{html.escape(t)}</button>' for t in TRACKS))
def card_html(p):
    """One listing card. The image is the article's own featured image:
    responsive WebP (480w small / 800w medium), explicit dimensions so the
    card never shifts, descriptive alt (never the title)."""
    img = featured_image_for(p)
    alt = html.escape(img["alt"])
    small, medium = img["small"], img["medium"]
    return f'''      <article class="blog-card" data-track="{html.escape(p["track"])}">
        <a class="blog-card-img" href="blog/{p["slug"]}" tabindex="-1" aria-hidden="true"><picture><source type="image/webp" srcset="{small} 480w, {medium} 800w" sizes="(max-width: 600px) 100vw, 33vw"><img src="{medium}" srcset="{small} 480w, {medium} 800w" sizes="(max-width: 600px) 100vw, 33vw" width="800" height="450" alt="{alt}" loading="lazy" decoding="async"></picture></a>
        <div class="blog-card-body">
          <span class="blog-tag">{html.escape(p["track"])}</span>
          <h2><a href="blog/{p["slug"]}">{html.escape(p["title"])}</a></h2>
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
    blog_html = (head('Blog', 'Practical guides for the careers NaukriSala trains for — compliance, ServiceNow, data, cloud, and the job hunt itself.', 'blog', '') + nav + f"""
<main id="main">
  <section class="section">
    <div class="wrap">
      <div class="blog-head">
        <p class="eyebrow"><span class="dot"></span>Blog</p>
        <h1>Insights for your next career move.</h1>
        <p class="blog-lede">Practical knowledge, industry insights and career guidance to help you understand the roles you're working towards.</p>
      </div>
      <p class="blog-count" id="blogCount"></p>
      <div class="blog-filters">{filters}</div>
      <div class="blog-grid">
{cards}
      </div>
      <div class="show-more-wrap"><button type="button" class="show-more-btn" id="blogShowMore">Show more articles</button></div>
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
    page = head(p['title'], p['excerpt'], f"blog/{p['slug']}", '../',
                og_type='article',
                og_image=f"{BASE_URL}/{img['large']}",
                og_width=1200, og_height=675) + nav2 + f"""
<main id="main">
  <section class="section">
    <div class="wrap post-wrap">
      <nav class="crumbs" aria-label="Breadcrumb">
        <a href="../">Home</a><span aria-hidden="true">&rsaquo;</span>
        <a href="../blog">Blog</a><span aria-hidden="true">&rsaquo;</span>
        <a href="../blog#{TRACK_HASH[p['track']]}">{html.escape(p['track'])}</a><span aria-hidden="true">&rsaquo;</span>
        <span aria-current="page">{html.escape(p['title'])}</span>
      </nav>
      <p class="eyebrow"><span class="dot"></span>{html.escape(p['track'])}</p>
      <h1>{html.escape(p['title'])}</h1>
      <div class="post-meta"><span class="blog-read">{p['read']} min read</span>{share_html(p)}</div>
      <figure class="post-hero"><picture><source type="image/webp" srcset="../{img['large']} 1200w, ../{img['master']} 1600w" sizes="(max-width: 760px) 100vw, 760px"><img src="../{img['large']}" srcset="../{img['large']} 1200w, ../{img['master']} 1600w" sizes="(max-width: 760px) 100vw, 760px" width="1200" height="675" alt="{hero_alt}" decoding="async"></picture></figure>
      {summary_html(p, headings)}
      {toc_html(headings)}
      <div class="post-body">{body}</div>
{related_html}
      <div class="post-byline">
        <img src="../assets/brand/ns-logo-blue.png" alt="NaukriSala logo">
        <div>
          <p class="byline-name">NaukriSala</p>
          <p class="byline-text">NaukriSala is a placement-first training academy — 100% online. Our guides explain the roles we train for, in plain language.</p>
        </div>
      </div>
      <div class="post-cta">
        <p><strong>Your next step.</strong> {cta_line}</p>
        <a class="btn btn-primary" href="../{cta_href}">{html.escape(cta_label)} <span class="arr">&rarr;</span></a>
      </div>
      <div class="post-foot">
        <a class="link-arrow" href="../blog">&larr; Back to the blog</a>
        <a class="btn btn-primary" href="../#demo">Book a free demo <span class="arr">→</span></a>
      </div>
    </div>
  </section>
</main>

""" + foot2 + f"""
<script>{ARTICLE_JS}</script>
</body>
</html>
"""
    # The generator writes the extensionless file only. The .html twin is
    # produced by tools/sync_blog_twins.py (copy + preserve the twin's
    # JSON-LD block), then jsonld_gen.py refreshes the schema. Pipeline:
    # generate_blog.py -> sync_blog_twins.py -> apply_related.py -> jsonld_gen.py
    open(f"blog/{p['slug']}", 'w', encoding='utf-8').write(page)
print('generated blog.html +', len(TARGETS) if ONLY else len(POSTS),
      'post pages (extensionless; twins via sync_blog_twins.py)'
      + (' — --only: ' + ', '.join(sorted(ONLY)) if ONLY else ''))
