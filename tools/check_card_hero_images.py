#!/usr/bin/env python3
"""Regression check: every blog card must show the same artwork as the
article hero it opens.

For each post in posts.js, verify:
  1. The listing card in blog.html uses the post's own featured_image
     (small/medium variants for v2 posts).
  2. Every author-page card in authors/abhigyan-rai.html uses the same
     record (the author page is regenerated only on full builds, so a
     --only image batch used to leave it serving stale photos — this is
     the check that catches that).
  3. The twin hero in blog/<slug>.html uses the same record
     (large/master for v2 posts).
  4. Every referenced image file exists on disk.
  5. No card/hero references an image outside assets/blog/<slug>/ —
     this catches stale per-track course photos, generic stock photos
     and any other category-photo fallback.
  6. (Warning only) the card thumbnail and the hero are perceptually
     the same artwork (dHash hamming <= 8, the band the duplicate
     validator uses to block).

Legacy posts without a featured_image dict are checked more loosely:
card and hero must reference the same single file and it must exist.

Usage: python3 tools/check_card_hero_images.py   (from the repo root)
Exit 0 when every card matches its hero; exit 1 otherwise.
"""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

CARD_RE = re.compile(r'<article class="blog-card"[^>]*>.*?</article>', re.S)
LIB_RE = re.compile(
    r'<article class="blog-card author-lib-card"[^>]*>.*?</article>', re.S)
HERO_RE = re.compile(r'<figure class="post-hero">(.*?)</figure>', re.S)
URL_RE = re.compile(r'''(?:src|srcset)\s*=\s*["']([^"']+)''')
OG_RE = re.compile(r'''og:image["']?\s+content=["']([^"']+)''')
DHASH_WARN = 8


def load_posts(root):
    code = ("const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
            ".replace('const NS_POSTS','NS_POSTS');eval(src);"
            "console.log(JSON.stringify(NS_POSTS))")
    out = subprocess.run(["node", "-e", code], cwd=root, capture_output=True,
                         text=True, check=True)
    return json.loads(out.stdout)


def norm_url(u):
    """Absolute/relative/page-relative image URL -> repo-relative path."""
    u = u.strip().split()[0]
    u = re.sub(r'^https?://[^/]+', '', u)
    u = u.split('?')[0].split('#')[0]
    while u.startswith('../'):
        u = u[3:]
    return u.lstrip('/')


def urls_in(block):
    urls = set()
    for m in URL_RE.finditer(block):
        for part in m.group(1).split(','):
            u = part.strip().split()[0]
            if u:
                urls.add(norm_url(u))
    return urls


def dhash(path):
    """8x8 dHash, same method as tools/validate_blog_images.py."""
    from PIL import Image
    img = Image.open(path).convert("L").resize((9, 8), Image.LANCZOS)
    px = list(img.getdata())
    bits = []
    for row in range(8):
        for col in range(8):
            bits.append(1 if px[row * 9 + col + 1] > px[row * 9 + col] else 0)
    return bits


def hamming(a, b):
    return sum(x != y for x, y in zip(a, b))


def main():
    posts = load_posts(ROOT)
    listing = open('blog.html', encoding='utf-8').read()
    author_path = os.path.join('authors', 'abhigyan-rai.html')
    author = (open(author_path, encoding='utf-8').read()
              if os.path.exists(author_path) else None)
    errors, warnings = [], []

    def err(slug, where, detail):
        errors.append(f"FAIL {slug} [{where}]: {detail}")

    def warn(slug, where, detail):
        warnings.append(f"WARN {slug} [{where}]: {detail}")

    cards = {}
    for m in CARD_RE.finditer(listing):
        block = m.group(0)
        sm = re.search(r'href="blog/([^"]+)"', block)
        if sm:
            cards.setdefault(sm.group(1), []).append(block)
    lib_cards = {}
    if author is not None:
        for m in LIB_RE.finditer(author):
            block = m.group(0)
            sm = re.search(r'href="\.\./blog/([^"]+)"', block)
            if sm:
                lib_cards.setdefault(sm.group(1), []).append(block)

    for p in posts:
        slug = p['slug']
        img = p.get('featured_image')
        v2 = isinstance(img, dict)
        # --- listing card ---
        blocks = cards.get(slug, [])
        if len(blocks) != 1:
            err(slug, 'listing', f"expected 1 card in blog.html, found {len(blocks)}")
            continue
        card_urls = urls_in(blocks[0])
        if not card_urls:
            err(slug, 'listing', 'card has no image')
        # --- author-page cards ---
        if author is None:
            err(slug, 'author', 'authors/abhigyan-rai.html is missing')
        else:
            ablocks = lib_cards.get(slug, [])
            if not ablocks:
                err(slug, 'author', 'no card on the author page')
            for i, b in enumerate(ablocks):
                au = urls_in(b)
                if not au:
                    err(slug, 'author', f'card #{i + 1} has no image')
                elif v2 and au != {img['small'], img['medium']}:
                    err(slug, 'author',
                        f"card #{i + 1} shows {sorted(au)}, expected "
                        f"{sorted({img['small'], img['medium']})}")
        # --- twin hero ---
        twin_path = os.path.join('blog', slug + '.html')
        if not os.path.exists(twin_path):
            err(slug, 'hero', f'twin {twin_path} is missing')
            continue
        twin = open(twin_path, encoding='utf-8').read()
        hm = HERO_RE.search(twin)
        if not hm:
            err(slug, 'hero', 'no post-hero figure in twin')
            continue
        hero_urls = urls_in(hm.group(1))
        og = OG_RE.search(twin)
        og_url = norm_url(og.group(1)) if og else None
        if not hero_urls:
            err(slug, 'hero', 'hero has no image')
        # --- same-record + same-artwork checks ---
        if v2:
            want_card = {img['small'], img['medium']}
            want_hero = {img['large'], img['master']}
            if card_urls != want_card:
                err(slug, 'listing',
                    f"card shows {sorted(card_urls)}, expected {sorted(want_card)}")
            if hero_urls != want_hero:
                err(slug, 'hero',
                    f"hero shows {sorted(hero_urls)}, expected {sorted(want_hero)}")
            if og_url is not None and og_url != img['large']:
                err(slug, 'hero', f"og:image is {og_url}, expected {img['large']}")
        else:
            if card_urls != hero_urls:
                err(slug, 'listing',
                    f"card {sorted(card_urls)} != hero {sorted(hero_urls)}")
        # --- stale-fallback + missing-file checks (all image refs) ---
        for where, us in (('listing', card_urls), ('hero', hero_urls)):
            for u in us:
                if u.startswith('assets/blog/'):
                    stem = u.split('/')[2] if u.count('/') >= 2 else ''
                    if stem != slug:
                        err(slug, where, f"image from another article's folder: {u}")
                elif v2:
                    err(slug, where, f"stale fallback outside assets/blog/{slug}/: {u}")
                if not os.path.exists(os.path.join(ROOT, u)):
                    err(slug, where, f"missing file: {u}")
        if author is not None:
            for b in lib_cards.get(slug, []):
                for u in urls_in(b):
                    if not u.startswith(f'assets/blog/{slug}/'):
                        err(slug, 'author', f"stale fallback: {u}")
                    if not os.path.exists(os.path.join(ROOT, u)):
                        err(slug, 'author', f"missing file: {u}")
        # --- perceptual warning: card thumbnail vs hero same artwork ---
        if v2:
            small_p = os.path.join(ROOT, img['small'])
            large_p = os.path.join(ROOT, img['large'])
            if os.path.exists(small_p) and os.path.exists(large_p):
                try:
                    d = hamming(dhash(small_p), dhash(large_p))
                    if d > DHASH_WARN:
                        warn(slug, 'artwork',
                             f"card thumbnail vs hero dHash distance {d} "
                             f"(> {DHASH_WARN}); check the images match)")
                except Exception as exc:  # unreadable image: file check above covers it
                    warn(slug, 'artwork', f"dHash unreadable: {exc}")

    n_cards = sum(len(v) for v in cards.values())
    n_lib = sum(len(v) for v in lib_cards.values())
    print(f"checked {len(posts)} articles: {n_cards} listing cards, "
          f"{n_lib} author-page cards, {len(posts)} heroes")
    for w in warnings:
        print(w)
    for e in errors:
        print(e)
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    print('PASS — every card matches its hero' if not errors
          else 'FAIL — card/hero mismatches found (see above)')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
