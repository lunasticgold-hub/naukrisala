#!/usr/bin/env python3
"""Validate NaukriSala blog images — the publication gate for per-article
featured images.

Every article must have its own unique featured image (one Canva design per
slug, responsive WebP derivatives under assets/blog/<slug>/). This validator
fails the build (non-zero exit) on any error; warnings never block on their
own. Run after generate_blog.py, before any deploy:

    python3 tools/validate_blog_images.py [--root .] [--only slug,...]

Checks (in order):
  1. Every post record has topic_family, visual_concept and a complete
     featured_image object (master/large/medium/small paths, width, height,
     canva_media_id, source, licence). Image-ready posts additionally need
     the v2 top-level fields: canva_design_id, featured_image_alt,
     image_hook, image_topic_label, image_template (image_logo_placement
     defaults to "top-left").
     LOCAL-PIL EXCEPTION (1 Dec 2026, documented — see the publishing
     workflow): articles built locally with PIL carry top-level
     image_source "local-pil" and canva_design_id null; for those the
     Canva-ID requirements (canva_design_id top-level AND canva_media_id
     in featured_image) are SKIPPED. Every other check still applies
     (logo presence, exact/perceptual duplicates, alt, licence, budgets,
     twin agreement). A record with image_source "canva" — or no
     image_source at all — must still carry both Canva IDs.
  2. All four variant files exist under assets/blog/<slug>/ (no other
     location — course photos and old site photos are never blog images).
  3. Exact hash: SHA-256 of featured-1600.webp. Two slugs sharing one →
     error naming both slugs (Test 1).
  4. Perceptual hash: 64-bit dHash (PIL, vendored here — no imagehash
     dependency). Block on distance <= 8, warn on 9-16. Same-slug variants
     must score <= 4 against their own master (a resized copy of A assigned
     to B fails here — Test 2). A 16x16 dHash second signal is computed for
     pairs scoring 9-24 and reported as a warning only: its block thresholds
     are uncalibrated against the replacement library (see the 30 Nov image
     audit, section 10) and must not hard-fail until calibrated.
     v2 (30 Nov 2026): the shared Folded-N logo is MASKED before hashing
     (logo zone filled with the neighbouring background colour) so the
     logo cannot cause false duplicate matches; the hook text in the left
     negative space is part of the composition and IS hashed. The warn band
     may need recalibration once text-bearing images exist — record pairwise
     distances before changing thresholds.
  5. Canva IDs: canva_media_id (in featured_image) and canva_design_id
     (top-level, v2) present and unique per slug (one design reused for
     two articles fails — Test 4). Skipped for image_source "local-pil"
     (see check 1) — null IDs are not uniqueness-checked.
  6. Alt text (top-level featured_image_alt, v2) present, >= 4 words, not
     equal to the article title, not equal to the image hook, and not a
     generic label ("Blog image").
  7. Dimensions: recorded width/height match the actual files; master aspect
     ratio 16:9 within +/-2% (portrait sources are rejected).
  8. File sizes within budget: 480px <= 60 KB, 800px <= 100 KB,
     1200px <= 180 KB (errors); 1600px warns above 300 KB.
  9. Consistency: the live twin blog/<slug>.html uses the same canonical
     image in the card (800w variant + record alt), the hero, og:image and
     the Article schema image. Any mismatch → error. Missing twin → error
     (run generate_blog.py + sync_blog_twins.py first).
 10. No fallback: no post may reference a track-level image, a course photo
     or a generic banner. A missing image is a build failure, never a
     silent default (Test 3).
11. Logo presence (v2): the official Folded-N mark must be detectable in
     the logo zone of the master (brand-blue pixels >= 20% of the zone).
     A missing logo leaves the zone plain cream (Test 5).

Negative tests (run tools/test_blog_images.py): exact duplicate, resized
duplicate, missing image, duplicated Canva design ID, missing logo,
missing alt, missing source/licence, file-size budget, twin disagreement
— each must fail with the slugs named. Hook failure classes (missing
hook, duplicated hook, blocked phrase, unverified figure, label mismatch,
supporting too long) are covered by tools/test_blog_hooks.py. Restore the
valid state after every test.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://naukrisala.in"

# Budgets (bytes) from the blog-image brief.
BUDGETS = {"featured-480.webp": 60 * 1024,
           "featured-800.webp": 100 * 1024,
           "featured-1200.webp": 180 * 1024}
WARN_1600 = 300 * 1024
BLOCK_DHASH = 8        # <= 8: block (same/near-identical image)
WARN_DHASH = 16        # 9-16: warn
VARIANT_DHASH_MAX = 4  # a variant must be a resize of its own master

REQUIRED_IMAGE_FIELDS = ["master", "large", "medium", "small", "width",
                         "height", "canva_media_id", "source", "licence"]
# v2 top-level fields (alt + design ID moved out of featured_image).
REQUIRED_TOP_FIELDS = ["canva_design_id", "featured_image_alt",
                       "image_hook", "image_topic_label", "image_template"]

# Logo zone on the 1600x900 master, as fractions of width/height.
# Logo: 48px safe area, 128px (8%) wide, square — top-left by default.
LOGO_MASK_TOP_LEFT = (48 / 1600, 48 / 900, 176 / 1600, 176 / 900)
LOGO_MASK_BOTTOM_LEFT = (48 / 1600, 724 / 900, 176 / 1600, 852 / 900)

# Logo presence: the Folded-N mark in the logo box is solid brand blue.
# A missing logo leaves the box plain cream (~0% blue); the real mark
# fills ~57% of its box. 20% is a generous floor — it catches a missing
# or badly cropped logo without failing on a slightly different placement.
LOGO_BLUE = (50, 82, 164)  # #3252A4
LOGO_BLUE_MIN_FRACTION = 0.20


def logo_blue_fraction(path, placement):
    """Fraction of pixels in the logo box (on the 1600x900 master) that
    are within tolerance of the canonical brand blue #3252A4."""
    from PIL import Image
    im = Image.open(path).convert("RGB")
    w, h = im.size
    x0, y0, x1, y1 = logo_mask_box(placement)
    box = im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
    px = list(box.getdata())
    n = sum(1 for r, g, b in px
            if abs(r - LOGO_BLUE[0]) < 45
            and abs(g - LOGO_BLUE[1]) < 45
            and abs(b - LOGO_BLUE[2]) < 45)
    return n / len(px) if px else 0.0


def logo_mask_box(placement):
    return (LOGO_MASK_BOTTOM_LEFT if placement == "bottom-left"
            else LOGO_MASK_TOP_LEFT)


def dhash(path, size=8, mask=None):
    """64-bit (or size*size-bit) difference hash via PIL, as in the 30 Nov
    audit: grayscale, Lanczos resize to (size+1)x(size), bit = pixel >
    left neighbour. When mask is a (x0, y0, x1, y1) box in fractions of
    width/height, the box is first filled with the median grey of the
    strip immediately right of it — v2: this removes the shared Folded-N
    logo from the hash so it cannot cause false duplicate matches."""
    from PIL import Image
    im = Image.open(path).convert("L")
    if mask:
        w, h = im.size
        x0, y0, x1, y1 = (int(mask[0] * w), int(mask[1] * h),
                         int(mask[2] * w), int(mask[3] * h))
        strip = im.crop((x1, y0, min(w, x1 + 80), y1))
        vals = sorted(strip.getdata())
        fill = vals[len(vals) // 2] if vals else 245
        solid = Image.new("L", (x1 - x0, y1 - y0), fill)
        im.paste(solid, (x0, y0))
    im = im.resize((size + 1, size), Image.LANCZOS)
    px = list(im.getdata())
    bits = []
    for y in range(size):
        for x in range(size):
            bits.append("1" if px[y * (size + 1) + x + 1] > px[y * (size + 1) + x]
                        else "0")
    return int("".join(bits), 2)


def hamming(a, b):
    return bin(a ^ b).count("1")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_posts(root):
    code = ("const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
            ".replace('const NS_POSTS','NS_POSTS');eval(src);"
            "console.log(JSON.stringify(NS_POSTS))")
    out = subprocess.run(["node", "-e", code], cwd=root, capture_output=True,
                         text=True, check=True)
    return json.loads(out.stdout)


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--only", default="",
                    help="comma-separated slugs to check (default: all)")
    ap.add_argument("--skip-twins", action="store_true",
                    help="skip the twin-consistency check (use before the "
                    "blog is regenerated; the full gate runs it)")
    args = ap.parse_args()
    root = Path(args.root)
    errors, warnings = [], []

    def err(msg):
        errors.append(msg)

    def warn(msg):
        warnings.append(msg)

    posts = load_posts(root)
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    if only:
        posts = [p for p in posts if p["slug"] in only]
        missing = only - {p["slug"] for p in posts}
        for s in sorted(missing):
            err(f"--only slug not found in posts.js: {s}")

    seen_media, seen_design, seen_hash = {}, {}, {}
    masters = {}  # slug -> (dhash8, dhash16, path)

    for p in posts:
        slug = p["slug"]
        for field in ("topic_family", "visual_concept"):
            if not p.get(field):
                err(f"{slug}: missing {field}")
        img = p.get("featured_image")
        if not isinstance(img, dict):
            err(f"{slug}: no featured_image — assign a unique image, "
                "do not fall back to a track image")
            continue
        for f in REQUIRED_IMAGE_FIELDS:
            # Local-PIL exception: a PIL-built image has no Canva media
            # ID by construction — the ID requirements are skipped for
            # image_source "local-pil" (see the module docstring).
            if f == "canva_media_id" and p.get("image_source") == "local-pil":
                continue
            if img.get(f) in (None, ""):
                err(f"{slug}: featured_image missing field {f!r}")
        # v2 top-level editorial fields (alt + design ID moved out of the
        # image object; hook/label/template are mandatory on image-ready
        # articles). image_logo_placement defaults to "top-left".
        for f in REQUIRED_TOP_FIELDS:
            if f == "canva_design_id" and p.get("image_source") == "local-pil":
                continue
            if p.get(f) in (None, ""):
                err(f"{slug}: missing top-level field {f!r} — v2 record "
                    "needs the hook fields (see the publishing workflow)")
        if errors and any(e.startswith(slug) for e in errors[-len(REQUIRED_IMAGE_FIELDS):]):
            pass  # still try the checks that can run

        # Paths must live under assets/blog/<slug>/ — never a course photo.
        for key in ("master", "large", "medium", "small"):
            path = img.get(key) or ""
            if not path.startswith(f"assets/blog/{slug}/"):
                err(f"{slug}: {key} {path!r} is not under "
                    f"assets/blog/{slug}/ — course/track images are not "
                    "blog images")

        # Files exist; dimensions match the record; budgets hold.
        from PIL import Image
        dims = {}
        for key, fname in (("master", "featured-1600.webp"),
                           ("large", "featured-1200.webp"),
                           ("medium", "featured-800.webp"),
                           ("small", "featured-480.webp")):
            fpath = root / "assets" / "blog" / slug / fname
            if not fpath.exists():
                err(f"{slug}: missing file {fpath.relative_to(root)}")
                continue
            try:
                with Image.open(fpath) as im:
                    dims[key] = im.size
            except Exception as exc:
                err(f"{slug}: unreadable image {fname}: {exc}")
                continue
            size = fpath.stat().st_size
            if fname in BUDGETS and size > BUDGETS[fname]:
                err(f"{slug}: {fname} is {size} bytes, over the "
                    f"{BUDGETS[fname]} byte budget")
            if fname == "featured-1600.webp" and size > WARN_1600:
                warn(f"{slug}: featured-1600.webp is {size} bytes "
                     "(over 300 KB guide)")
        if dims.get("master"):
            w, h = dims["master"]
            if (w, h) != (img.get("width"), img.get("height")):
                err(f"{slug}: recorded dimensions "
                    f"{img.get('width')}x{img.get('height')} do not match "
                    f"master file {w}x{h}")
            ar = w / h
            if abs(ar - 16 / 9) > (16 / 9) * 0.02:
                err(f"{slug}: master aspect ratio {ar:.3f} is not 16:9 "
                    "(+/-2%) — portrait/cropped sources are rejected")
        for key, expect in (("large", (1200, 675)), ("medium", (800, 450)),
                            ("small", (480, 270))):
            if key in dims and dims[key] != expect:
                err(f"{slug}: {key} variant is {dims[key][0]}x{dims[key][1]}, "
                    f"expected {expect[0]}x{expect[1]}")

        # Alt text (v2: top-level featured_image_alt): descriptive, not the
        # title, not the hook.
        alt = (p.get("featured_image_alt") or "").strip()
        if len(alt.split()) < 4:
            err(f"{slug}: alt text too short ({alt!r}) — describe the image, "
                "at least 4 words")
        if alt.lower() == (p.get("title") or "").strip().lower():
            err(f"{slug}: alt text repeats the article title — describe "
                "what the image shows instead")
        hook = (p.get("image_hook") or "").strip()
        if hook and alt.lower() == hook.lower():
            err(f"{slug}: alt text repeats the image hook — describe what "
                "the image shows instead")
        if alt.lower() in ("blog image", "image", "photo"):
            err(f"{slug}: alt text is a generic label ({alt!r})")

        # Canva IDs unique per slug: media ID lives in featured_image,
        # design ID lives top-level (v2).
        for field, seen, val in (("canva_media_id", seen_media,
                                  img.get("canva_media_id")),
                                 ("canva_design_id", seen_design,
                                  p.get("canva_design_id"))):
            if val:
                if val in seen:
                    err(f"{slug}: {field} {val} is already used by "
                        f"{seen[val]} — one Canva design per article")
                else:
                    seen[val] = slug

        # Exact hash + perceptual hash of the master.
        master_path = root / "assets" / "blog" / slug / "featured-1600.webp"
        if master_path.exists():
            digest = sha256_file(master_path)
            if digest in seen_hash:
                err(f"EXACT DUPLICATE: {seen_hash[digest]} and {slug} share "
                    f"featured image (sha256 {digest[:12]}...) — each article "
                    "needs its own image")
            else:
                seen_hash[digest] = slug
            # Stored hashes are GENERATED_BY_BUILD: verify them against the
            # file instead of trusting the record.
            if img.get("exact_hash") and img["exact_hash"] != digest:
                err(f"{slug}: stored exact_hash does not match "
                    "featured-1600.webp — recompute it, do not hand-edit")
            try:
                mask = logo_mask_box(p.get("image_logo_placement",
                                           "top-left"))
                dh8 = dhash(master_path, 8, mask=mask)
                dh16 = dhash(master_path, 16, mask=mask)
                masters[slug] = (dh8, dh16)
                if img.get("perceptual_hash") and \
                        img["perceptual_hash"] != format(dh8, "016x"):
                    err(f"{slug}: stored perceptual_hash does not match "
                        "featured-1600.webp — recompute it")
                # Variants must be resizes of this master.
                for key, fname in (("large", "featured-1200.webp"),
                                   ("medium", "featured-800.webp"),
                                   ("small", "featured-480.webp")):
                    vpath = root / "assets" / "blog" / slug / fname
                    if vpath.exists():
                        vd = dhash(vpath, 8, mask=mask)
                        if hamming(dh8, vd) > VARIANT_DHASH_MAX:
                            err(f"{slug}: {fname} is not a resize of its own "
                                "master (dHash distance "
                                f"{hamming(dh8, vd)}) — variants must belong "
                                "to the same canonical image")
            except Exception as exc:
                err(f"{slug}: could not hash master: {exc}")

        # Logo presence (v2): the official Folded-N mark must be in the
        # logo zone, undistorted. A missing logo leaves the zone plain
        # cream; the real mark fills ~57% of its box with brand blue.
        if master_path.exists():
            try:
                frac = logo_blue_fraction(
                    master_path, p.get("image_logo_placement", "top-left"))
                if frac < LOGO_BLUE_MIN_FRACTION:
                    err(f"{slug}: no official logo detected in the "
                        f"{p.get('image_logo_placement', 'top-left')} logo "
                        f"zone (brand-blue pixels {frac:.0%}, need "
                        f">= {LOGO_BLUE_MIN_FRACTION:.0%}) — the Folded-N "
                        "mark must be present and undistorted")
            except Exception as exc:
                err(f"{slug}: could not check the logo zone: {exc}")

        # Consistency: the article twin uses the canonical large variant
        # in the hero, og:image, twitter:image and the Article schema
        # image, and carries the record alt; the listing card in blog.html
        # uses the canonical medium variant with the same alt. (The twin
        # never references the medium variant — its hero is large/master —
        # so the medium check belongs to the listing, not the twin.)
        if args.skip_twins:
            continue
        twin = root / "blog" / f"{slug}.html"
        if not twin.exists():
            err(f"{slug}: twin blog/{slug}.html missing — run "
                "generate_blog.py + sync_blog_twins.py first")
        else:
            html_text = twin.read_text(encoding="utf-8")
            large_url = f"{BASE_URL}/{img.get('large') or ''}"
            m = re.search(r'<meta property="og:image" content="([^"]+)">',
                          html_text)
            if not m:
                err(f"{slug}: twin has no og:image")
            elif m.group(1) != large_url:
                err(f"{slug}: og:image is {m.group(1)}, expected the "
                    f"canonical large variant {large_url}")
            m = re.search(r'<meta name="twitter:image" content="([^"]+)">',
                          html_text)
            if m and m.group(1) != large_url:
                err(f"{slug}: twitter:image is {m.group(1)}, expected "
                    f"{large_url}")
            m = re.search(r'"@type":\s*"Article".*?"image":\s*"([^"]+)"',
                          html_text, re.S)
            if m and m.group(1) != large_url:
                err(f"{slug}: Article schema image is {m.group(1)}, "
                    f"expected {large_url}")
            if alt and f'alt="{alt}"' not in html_text:
                err(f"{slug}: twin does not carry the record alt text")
            listing_path = root / "blog.html"
            if not listing_path.exists():
                err(f"{slug}: blog.html missing — run generate_blog.py first")
            else:
                listing = listing_path.read_text(encoding="utf-8")
                medium = img.get("medium") or ""
                card_text = ""
                for cm in re.finditer(
                        r'<article class="blog-card"[^>]*>.*?</article>',
                        listing, re.S):
                    if f'href="blog/{slug}"' in cm.group(0):
                        card_text = cm.group(0)
                        break
                if not card_text:
                    err(f"{slug}: no listing card in blog.html")
                else:
                    if medium and medium not in card_text:
                        err(f"{slug}: listing card does not reference the "
                            f"medium variant {medium}")
                    if alt and f'alt="{alt}"' not in card_text:
                        err(f"{slug}: listing card does not carry the "
                            "record alt text")

    # Pairwise perceptual comparison across different slugs.
    slugs = sorted(masters)
    for i, a in enumerate(slugs):
        for b in slugs[i + 1:]:
            d8 = hamming(masters[a][0], masters[b][0])
            if d8 <= BLOCK_DHASH:
                err(f"PERCEPTUAL DUPLICATE: {a} and {b} score dHash {d8} "
                    "(<= 8) — distinct articles must not share near-identical "
                    "images")
            elif d8 <= WARN_DHASH:
                warn(f"{a} and {b} score dHash {d8} (9-16) — review for "
                     "excessive similarity")
            elif d8 <= 24:
                d16 = hamming(masters[a][1], masters[b][1])
                warn(f"{a} and {b} score dHash {d8} with 16x16 dHash {d16} "
                     "— second signal only, review if the images look alike")

    print(f"checked {len(posts)} articles: "
          f"{len(errors)} errors, {len(warnings)} warnings")
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
