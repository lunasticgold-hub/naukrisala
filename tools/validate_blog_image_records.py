#!/usr/bin/env python3
"""Validate NaukriSala blog image RECORDS — the Batch 2 prevention system.

Canonical image record (7 top-level fields, see
goals/placement-academy-launch/hidden_files/b2-image-record-schema.md):
heroImage, heroImageSrcset, ogImage, imageAlt, imageConcept, imageCredit,
imageGeneratedAt. Where a value already exists in the legacy record it is
copied verbatim (imageAlt IS featured_image_alt, imageConcept IS
visual_concept, heroImage IS featured_image.large); the validator reads the
new fields when present, falls back to the legacy fields otherwise, and
FAILS on any disagreement between the two.

    python3 tools/validate_blog_image_records.py [--root .] [--post <slug> | --all] [--skip-twins]

Exit 0 = every in-scope post passes. Exit 1 (non-zero) = at least one
error, listed per post with the slug named. Warnings never block.

SCOPE (deliberate, documented): only the AML & KYC cluster
(track == "AML & KYC") plus any post that carries one or more of the 7
new image-record fields, wherever its track is. The ~90 older posts
outside the cluster still share track images and have no per-article
record at all — that is the blog-images program's scope, not this batch's,
and this validator MUST NOT fail the build over them. A --post slug
outside the scope is rejected as out of scope; --all (the default) checks
exactly the in-scope set. Cross-post checks (duplicate hero) only cover
the posts actually checked in this run: --post checks single-post rules
only, --all checks duplicates too.

Checks (each is a hard error unless marked warning):
  1. Missing image: no featured_image record and no heroImage, or any of
     the four variant files (1600/1200/800/480) missing on disk. A missing
     image is a hard failure — there is NO fallback to a shared track
     image anywhere in this validator.
  2. Duplicate hero: two checked posts share one hero image — same
     heroImage path, or identical SHA-256 of the 1200w hero or the 1600w
     master. (Perceptual/near-duplicate detection stays in
     tools/validate_blog_images.py; this validator checks exact reuse.)
  3. Generic filename: the hero or master basename is a generic name
     (image/hero/featured/banner/cover/default, any image extension) or a
     bare track filename (e.g. aml-kyc.webp), or is not the canonical
     featured-1200.webp / featured-1600.webp under assets/blog/<slug>/.
     Any variant path outside assets/blog/<slug>/ (track photo, course
     photo, another post's file) is the same class of error.
  4. Dimensions: the 1600x900 source and the 1200x675 hero must exist on
     disk with exactly those dimensions (800x450 and 480x270 for the other
     variants); the record's width/height must match the master file, and
     must be present at all. Aspect ratio must be 16:9 within +/-2% —
     a portrait or incorrectly cropped image in a 16:9 slot fails here.
  5. Size budget: same budgets as tools/validate_blog_images.py —
     480px <= 60 KB, 800px <= 100 KB, 1200px <= 180 KB (errors); the
     1600px master warns above 300 KB (warning only, as there).
  6. Logo: the official Folded-N mark must be detectable in the logo
     zone of the master, checked the way tools/validate_blog_images.py
     does it — brand-blue (#3252A4, tolerance 45) pixels >= 20% of the
     logo box (48px safe area, 128px square, placement from
     image_logo_placement, default top-left). A missing logo leaves the
     zone plain cream.
  7. Alt text: imageAlt (or featured_image_alt) must be present, >= 4
     words, and must not be empty, must not repeat the article title, the
     image hook, or be a generic label ("Blog image").
  8. OG/schema match: the twin blog/<slug>.html must exist and its
     og:image, twitter:image (when present) and Article JSON-LD image
     (when present) must equal the post's own ogImage (the absolute URL
     of its heroImage). The twin hero must also reference the post's own
     heroImage. --skip-twins skips this check (use before regeneration;
     the full gate runs it).
  9. New-record agreement: when a post carries any of the 7 new fields,
     heroImage/heroImageSrcset/ogImage/imageAlt/imageConcept must agree
     with featured_image.large/.master, featured_image_alt and
     visual_concept; imageCredit must be present and imageGeneratedAt
     must be a valid YYYY-MM-DD date. A legacy post (none of the 7
     fields) is checked against its legacy fields and gets one warning
     that the canonical record is not yet written — not an error.

Importable: validate(posts, root, only=None, skip_twins=False) returns
(errors, warnings), mirroring tools/validate_blog_hooks.py so the blog
build (tools/generate_blog.py) can fail closed on record errors for the
articles it renders.
"""
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://naukrisala.in"

NEW_FIELDS = ("heroImage", "heroImageSrcset", "ogImage", "imageAlt",
              "imageConcept", "imageCredit", "imageGeneratedAt")

# Same budgets as tools/validate_blog_images.py.
BUDGETS = {"featured-480.webp": 60 * 1024,
           "featured-800.webp": 100 * 1024,
           "featured-1200.webp": 180 * 1024}
WARN_1600 = 300 * 1024

# Logo zone / presence: identical approach to validate_blog_images.py.
LOGO_MASK_TOP_LEFT = (48 / 1600, 48 / 900, 176 / 1600, 176 / 900)
LOGO_MASK_BOTTOM_LEFT = (48 / 1600, 724 / 900, 176 / 1600, 852 / 900)
LOGO_BLUE = (50, 82, 164)  # #3252A4
LOGO_BLUE_MIN_FRACTION = 0.20

GENERIC_STEMS = {"image", "hero", "featured", "banner", "cover", "default",
                 "aml-kyc", "aml", "kyc"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def logo_mask_box(placement):
    return (LOGO_MASK_BOTTOM_LEFT if placement == "bottom-left"
            else LOGO_MASK_TOP_LEFT)


def logo_blue_fraction(path, placement):
    """Fraction of pixels in the logo box (on the 1600x900 master) within
    tolerance of the canonical brand blue #3252A4 — same method as
    tools/validate_blog_images.py."""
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


def in_scope(post):
    """AML & KYC cluster, plus any post carrying a new image-record field."""
    return post.get("track") == "AML & KYC" or any(
        post.get(f) not in (None, "") for f in NEW_FIELDS)


def _norm(s):
    return re.sub(r"[^a-z0-9 ]+", "", (s or "").lower()).strip()


def _generic_reason(basename):
    """Why a filename is generic, or None if it is a specific name."""
    stem = Path(basename).stem.lower()
    if stem in GENERIC_STEMS:
        return f"generic filename {basename!r}"
    return None


def validate(posts, root, only=None, skip_twins=False):
    """Check image records. `posts` is the loaded NS_POSTS list; `only`
    (a set of slugs, or None) restricts which records are checked — the
    scope filter still applies inside it. Returns (errors, warnings)."""
    root = Path(root)
    only = set(only or [])
    errors, warnings = [], []

    def err(msg):
        errors.append(msg)

    def warn(msg):
        warnings.append(msg)

    checked = [p for p in posts
               if (not only or p["slug"] in only) and in_scope(p)]
    seen_hero_path, seen_hero_hash, seen_master_hash = {}, {}, {}

    for p in checked:
        slug = p["slug"]
        img = p.get("featured_image") or {}
        has_new = any(p.get(f) not in (None, "") for f in NEW_FIELDS)

        # --- resolve the canonical record (new fields win, legacy fills) ---
        hero = p.get("heroImage") or img.get("large")
        master = img.get("master")
        if not master and hero and "featured-1200.webp" in hero:
            master = hero.replace("featured-1200.webp",
                                  "featured-1600.webp")
        medium = img.get("medium")
        small = img.get("small")
        if hero and not medium and "featured-1200.webp" in hero:
            medium = hero.replace("featured-1200.webp",
                                  "featured-800.webp")
        if hero and not small and "featured-1200.webp" in hero:
            small = hero.replace("featured-1200.webp",
                                 "featured-480.webp")
        og = p.get("ogImage") or (f"{BASE_URL}/{hero}" if hero else None)
        alt = p.get("imageAlt") or p.get("featured_image_alt") or ""
        concept = p.get("imageConcept") or p.get("visual_concept") or ""

        # --- 9. new-record agreement (only for migrated posts) ---
        if has_new:
            if p.get("heroImage") and img.get("large") \
                    and p["heroImage"] != img["large"]:
                err(f"{slug}: heroImage {p['heroImage']!r} disagrees with "
                    f"featured_image.large {img['large']!r} — fix the "
                    "record, do not guess which side is right")
            if p.get("imageAlt") and p.get("featured_image_alt") \
                    and p["imageAlt"] != p["featured_image_alt"]:
                err(f"{slug}: imageAlt disagrees with featured_image_alt")
            if p.get("imageConcept") and p.get("visual_concept") \
                    and p["imageConcept"] != p["visual_concept"]:
                err(f"{slug}: imageConcept disagrees with visual_concept")
            if p.get("ogImage") and hero \
                    and p["ogImage"] != f"{BASE_URL}/{hero}":
                err(f"{slug}: ogImage {p['ogImage']!r} is not the absolute "
                    f"URL of heroImage ({BASE_URL}/{hero})")
            if p.get("heroImageSrcset"):
                expect = (f"{hero} 1200w, {master} 1600w"
                          if hero and master else None)
                if expect and p["heroImageSrcset"] != expect:
                    err(f"{slug}: heroImageSrcset "
                        f"{p['heroImageSrcset']!r} does not match the "
                        f"canonical srcset {expect!r}")
            if not (p.get("imageCredit") or "").strip():
                err(f"{slug}: missing imageCredit — a migrated record "
                    "needs the attribution string (see the schema doc)")
            gen = p.get("imageGeneratedAt")
            if not gen:
                err(f"{slug}: missing imageGeneratedAt — a migrated "
                    "record needs the YYYY-MM-DD generation date")
            elif not DATE_RE.match(gen):
                err(f"{slug}: imageGeneratedAt {gen!r} is not YYYY-MM-DD")
            else:
                try:
                    datetime.strptime(gen, "%Y-%m-%d")
                except ValueError:
                    err(f"{slug}: imageGeneratedAt {gen!r} is not a valid "
                        "calendar date")
        else:
            warn(f"{slug}: no canonical image-record fields yet "
                 "(heroImage/ogImage/imageAlt/imageConcept/imageCredit/"
                 "imageGeneratedAt) — legacy featured_image record used")

        # --- 1. missing image (hard failure, never a track fallback) ---
        if not isinstance(p.get("featured_image"), dict) and not hero:
            err(f"{slug}: no image record — assign a unique image, do not "
                "fall back to a track image")
            continue
        if not hero:
            err(f"{slug}: missing heroImage — assign a unique image, do "
                "not fall back to a track image")
            continue

        # --- 3. paths: own directory, canonical names, no generic names ---
        for label, path, canonical in (
                ("heroImage", hero, "featured-1200.webp"),
                ("master", master, "featured-1600.webp"),
                ("medium", medium, "featured-800.webp"),
                ("small", small, "featured-480.webp")):
            if not path:
                err(f"{slug}: missing image file for {label} — a missing "
                    "image is a hard failure, never a track-image fallback")
                continue
            if not path.startswith(f"assets/blog/{slug}/"):
                err(f"{slug}: {label} {path!r} is not under "
                    f"assets/blog/{slug}/ — track/course images and other "
                    "posts' images are not this article's image")
                continue
            base = Path(path).name
            reason = _generic_reason(base)
            if reason:
                err(f"{slug}: {label} has a {reason} — use the canonical "
                    f"{canonical} name")
            elif base != canonical:
                err(f"{slug}: {label} is {base!r}, not the canonical "
                    f"{canonical} — rename it, do not reuse a shared file")

        # --- 1/4/5. files exist, dimensions exact, size budgets ---
        from PIL import Image
        dims = {}
        for label, path, fname, expect in (
                ("master", master, "featured-1600.webp", (1600, 900)),
                ("hero", hero, "featured-1200.webp", (1200, 675)),
                ("medium", medium, "featured-800.webp", (800, 450)),
                ("small", small, "featured-480.webp", (480, 270))):
            if not path:
                continue
            fpath = root / path
            if not fpath.exists():
                err(f"{slug}: missing image file {path} — a missing image "
                    "is a hard failure, never a track-image fallback")
                continue
            try:
                with Image.open(fpath) as im:
                    dims[label] = im.size
            except Exception as exc:
                err(f"{slug}: unreadable image {path}: {exc}")
                continue
            size = fpath.stat().st_size
            if fname in BUDGETS and size > BUDGETS[fname]:
                err(f"{slug}: {fname} is {size} bytes, over the "
                    f"{BUDGETS[fname]} byte budget")
            if fname == "featured-1600.webp" and size > WARN_1600:
                warn(f"{slug}: featured-1600.webp is {size} bytes "
                     "(over 300 KB guide)")
            if dims[label] != expect:
                err(f"{slug}: {label} is {dims[label][0]}x{dims[label][1]}, "
                    f"expected {expect[0]}x{expect[1]} — the required "
                    "dimensions are missing")
            ar = dims[label][0] / dims[label][1]
            if abs(ar - 16 / 9) > (16 / 9) * 0.02:
                err(f"{slug}: {label} aspect ratio {ar:.3f} is not 16:9 "
                    "(+/-2%) — portrait/cropped sources are rejected")
        if dims.get("master"):
            if img.get("width") is None or img.get("height") is None:
                err(f"{slug}: featured_image is missing recorded "
                    "dimensions (width/height)")
            elif (img["width"], img["height"]) != dims["master"]:
                err(f"{slug}: recorded dimensions "
                    f"{img['width']}x{img['height']} do not match master "
                    f"file {dims['master'][0]}x{dims['master'][1]}")

        # --- 2. duplicate hero (exact hash / same path, checked posts) ---
        for label, path, seen in (("heroImage", hero, seen_hero_path),
                                  ("hero file", hero, seen_hero_hash),
                                  ("master file", master, seen_master_hash)):
            if not path:
                continue
            fpath = root / path
            if label == "heroImage":
                key = path
                if key in seen:
                    err(f"DUPLICATE HERO: {seen[key]} and {slug} share "
                        f"heroImage {path!r} — each article needs its own "
                        "image")
                else:
                    seen[key] = slug
            elif fpath.exists():
                digest = sha256_file(fpath)
                if digest in seen:
                    err(f"EXACT DUPLICATE: {seen[digest]} and {slug} share "
                        f"the same {label} (sha256 {digest[:12]}...) — each "
                        "article needs its own image")
                else:
                    seen[digest] = slug

        # --- 6. logo presence in the master logo zone ---
        master_path = root / master if master else None
        if master_path and master_path.exists():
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

        # --- 7. alt text ---
        alt = (alt or "").strip()
        if not alt:
            err(f"{slug}: alt text empty — describe what the image shows")
        else:
            if len(alt.split()) < 4:
                err(f"{slug}: alt text too short ({alt!r}) — describe the "
                    "image, at least 4 words")
            if _norm(alt) == _norm(p.get("title") or "") and alt:
                err(f"{slug}: alt text repeats the article title — "
                    "describe what the image shows instead")
            hook = (p.get("image_hook") or "").strip()
            if hook and alt.lower() == hook.lower():
                err(f"{slug}: alt text repeats the image hook — describe "
                    "what the image shows instead")
            if alt.lower() in ("blog image", "image", "photo"):
                err(f"{slug}: alt text is a generic label ({alt!r})")
        if not (concept or "").strip() and has_new:
            err(f"{slug}: imageConcept empty — record what the image "
                "depicts")

        # --- 8. OG/schema match against the twin ---
        if skip_twins:
            continue
        twin = root / "blog" / f"{slug}.html"
        if not twin.exists():
            err(f"{slug}: twin blog/{slug}.html missing — run "
                "generate_blog.py + sync_blog_twins.py first")
            continue
        html_text = twin.read_text(encoding="utf-8")
        m = re.search(r'<meta property="og:image" content="([^"]+)">',
                      html_text)
        if not m:
            err(f"{slug}: twin has no og:image")
        elif og and m.group(1) != og:
            err(f"{slug}: og:image is {m.group(1)}, expected the post's "
                f"own heroImage {og}")
        m = re.search(r'<meta name="twitter:image" content="([^"]+)">',
                      html_text)
        if m and og and m.group(1) != og:
            err(f"{slug}: twitter:image is {m.group(1)}, expected {og}")
        m = re.search(r'"@type":\s*"Article".*?"image":\s*"([^"]+)"',
                      html_text, re.S)
        if m and og and m.group(1) != og:
            err(f"{slug}: Article schema image is {m.group(1)}, expected "
                f"{og}")
        if hero and hero not in html_text:
            err(f"{slug}: twin does not reference the post's own heroImage "
                f"{hero}")

    return errors, warnings


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--post", default="",
                    help="validate a single post by slug")
    ap.add_argument("--all", action="store_true",
                    help="validate the full in-scope set (default)")
    ap.add_argument("--skip-twins", action="store_true",
                    help="skip the twin-consistency check (use before the "
                    "blog is regenerated; the full gate runs it)")
    args = ap.parse_args()
    if args.post and args.all:
        print("ERROR: --post and --all are mutually exclusive")
        return 2
    root = Path(args.root)
    posts = load_posts(root)
    if args.post:
        slug = args.post
        match = [p for p in posts if p["slug"] == slug]
        if not match:
            print(f"ERROR: --post slug not found in posts.js: {slug}")
            return 2
        if not in_scope(match[0]):
            print(f"ERROR: --post slug {slug} is out of scope for this "
                  "validator (track is "
                  f"{match[0].get('track')!r} and it carries no "
                  "image-record fields)")
            return 2
        only = {slug}
    else:
        only = None
    errors, warnings = validate(posts, root, only=only,
                                skip_twins=args.skip_twins)
    n = len([p for p in posts
             if (not only or p["slug"] in only) and in_scope(p)])
    print(f"checked {n} in-scope articles: "
          f"{len(errors)} errors, {len(warnings)} warnings")
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
