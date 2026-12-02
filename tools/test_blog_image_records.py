#!/usr/bin/env python3
"""Negative tests for the Batch 2 image-record validator.

Each test deliberately breaks one failure class of
tools/validate_blog_image_records.py and expects it to fail (non-zero
exit) naming the slug; the valid state must pass. Run from the repo root:

    python3 tools/test_blog_image_records.py [--root .]

Setup: builds temp repos containing posts.js, blog.html, jsonld_gen.py,
tools/, the blog twins and assets/blog/ (copied from the real repo), then
mutates ONLY the temp copy. The real repo is never touched. The test
articles A and B are the first two AML & KYC slugs (both image-ready).

Tests:
  0. Control — the unmutated temp copy passes --all (0 errors). A
     failing control means the test setup is broken, not the gate. It
     also proves the posts outside the scope are NOT failed over
     (scope: AML & KYC + new-field posts only). The in-scope count is
     computed from the repo, not hardcoded: it was 21 before the IMG-B
     batch migrated 62 more posts to canonical records (2 Dec 2026).
  1. Missing image — (a) delete B's 1200w hero file: validator fails
     naming B; (b) drop featured_image from B: validator fails naming B.
     No track-image fallback is published in either case.
  2. Duplicate hero — B's hero + master become byte copies of A's.
     Expect: validator fails, naming both slugs.
  3. Generic filename — B's hero is re-recorded as hero.jpg (file
     present, dimensions correct). Expect: validator fails on the
     generic filename, naming B.
  4. Missing dimensions — (a) B's hero is resized to 1000x562: fails
     naming B with the expected 1200x675; (b) width/height dropped from
     B's featured_image: fails on the missing recorded dimensions.
  5. Oversized — B's 1200w variant is made to exceed the 180 KB budget.
     Expect: validator fails on the budget error, naming B.
  6. Logo absent — paint the logo zone of B's master plain cream.
     Expect: validator fails on the logo-presence check, naming B.
  7. Alt empty — drop B's featured_image_alt. Expect: validator fails
     naming B with the empty-alt error.
  8. Alt repeats title — set B's alt to B's title. Expect: validator
     fails naming B with the repeats-title error.
  9. OG/schema mismatch — corrupt B's twin og:image to another post's
     image. Expect: validator fails naming B and og:image.
 10. Wrong aspect ratio — B's master/hero replaced by portrait
     900x1600 / 675x1200 images. Expect: validator fails naming B with
     the aspect-ratio error.
 11. New-record agreement — (a) B migrated to the full 7-field canonical
     record passes; (b) the same record without imageCredit fails naming
     B; (c) the same record with imageGeneratedAt "30-11-2026" fails on
     the date format.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BASE_URL = "https://naukrisala.in"


def build_temp():
    tmp = Path(tempfile.mkdtemp(prefix="ns-imgrec-test-"))
    for name in ("posts.js", "blog.html", "jsonld_gen.py"):
        shutil.copyfile(REPO / name, tmp / name)
    shutil.copytree(REPO / "tools", tmp / "tools")
    shutil.copytree(REPO / "blog", tmp / "blog")
    src = REPO / "assets" / "blog"
    if src.exists():
        shutil.copytree(src, tmp / "assets" / "blog")
    return tmp


def load_posts(root):
    code = ("const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
            ".replace('const NS_POSTS','NS_POSTS');eval(src);"
            "console.log(JSON.stringify(NS_POSTS))")
    out = subprocess.run(["node", "-e", code], cwd=root, capture_output=True,
                         text=True, check=True)
    return json.loads(out.stdout)


def save_posts(root, posts):
    text = (root / "posts.js").read_text(encoding="utf-8")
    start = text.index("const NS_POSTS = [")
    end = text.rindex("];") + 2
    body = json.dumps(posts, ensure_ascii=False, indent=2)
    (root / "posts.js").write_text(
        text[:start] + "const NS_POSTS = " + body + text[end:],
        encoding="utf-8")


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def validate(tmp, *extra):
    return run([sys.executable, "tools/validate_blog_image_records.py",
                "--root", str(tmp), *extra], cwd=tmp)


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}"
          + (f" — {detail}" if detail and not cond else ""))
    return cond


def aml_slugs(root):
    posts = load_posts(root)
    return [p["slug"] for p in posts if p.get("track") == "AML & KYC"]


def in_scope_count(root):
    """In-scope posts per the validator's own rule (AML & KYC cluster +
    any post carrying a canonical image-record field). The count grows
    as batches migrate posts — it must be derived, never hardcoded.
    (Was hardcoded as 21 until the IMG batch migrated 14 more posts
    to canonical records, 2 Dec 2026.)"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import validate_blog_image_records as vir
    return sum(1 for p in load_posts(root) if vir.in_scope(p))


def migrate_b(tmp, slug, credit=True, date="2026-11-30"):
    """Write the full 7-field canonical record onto one post."""
    posts = load_posts(tmp)
    for p in posts:
        if p["slug"] == slug:
            img = p["featured_image"]
            p["heroImage"] = img["large"]
            p["heroImageSrcset"] = (f"{img['large']} 1200w, "
                                    f"{img['master']} 1600w")
            p["ogImage"] = f"{BASE_URL}/{img['large']}"
            p["imageAlt"] = p["featured_image_alt"]
            p["imageConcept"] = p["visual_concept"]
            if credit:
                p["imageCredit"] = ("Muse AI illustration, composited "
                                    "locally with PIL — NaukriSala original "
                                    "illustration")
            p["imageGeneratedAt"] = date
    save_posts(tmp, posts)


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(REPO))
    args = ap.parse_args()
    root = Path(args.root)
    tmp = build_temp()
    ok = True
    try:
        slugs = aml_slugs(tmp)
        if len(slugs) < 2:
            print("SETUP FAIL: need at least 2 AML & KYC posts with images "
                  f"(found {len(slugs)})")
            return 2
        a, b = slugs[0], slugs[1]
        print(f"test articles: A={a} B={b} (AML cluster: {len(slugs)} posts)")

        # 0. Control: unmutated copy passes --all (scope proof included:
        # the posts outside the scope must not fail it). The in-scope
        # count is computed from the repo with the validator's own
        # scope rule — it grows as more posts migrate to canonical
        # records (21 before IMG-B, 83 after).
        rc, out = validate(tmp, "--all")
        ok &= check("Test 0 control passes on the valid state", rc == 0,
                    out[-500:])
        n_scope = in_scope_count(tmp)
        ok &= check(f"Test 0 checks the {n_scope} in-scope articles",
                    f"checked {n_scope} in-scope articles" in out,
                    out[-300:])

        # 1a. Missing file: delete B's 1200w hero.
        t1 = build_temp()
        (t1 / "assets" / "blog" / b / "featured-1200.webp").unlink()
        rc, out = validate(t1, "--post", b)
        ok &= check("Test 1a missing hero file fails", rc != 0, out[-300:])
        ok &= check("Test 1a names the slug", b in out, out[-300:])
        shutil.rmtree(t1)

        # 1b. Missing record: drop featured_image from B.
        t1b = build_temp()
        posts = load_posts(t1b)
        for p in posts:
            if p["slug"] == b:
                p.pop("featured_image", None)
        save_posts(t1b, posts)
        rc, out = validate(t1b, "--post", b)
        ok &= check("Test 1b missing image record fails", rc != 0,
                    out[-300:])
        ok &= check("Test 1b names the slug", b in out, out[-300:])
        shutil.rmtree(t1b)

        # 2. Duplicate hero: B's hero + master become byte copies of A's.
        t2 = build_temp()
        shutil.copyfile(t2 / "assets" / "blog" / a / "featured-1600.webp",
                        t2 / "assets" / "blog" / b / "featured-1600.webp")
        shutil.copyfile(t2 / "assets" / "blog" / a / "featured-1200.webp",
                        t2 / "assets" / "blog" / b / "featured-1200.webp")
        rc, out = validate(t2, "--all")
        ok &= check("Test 2 duplicate hero fails", rc != 0, out[-300:])
        ok &= check("Test 2 names both slugs",
                    a in out and b in out, out[-300:])
        shutil.rmtree(t2)

        # 3. Generic filename: B's hero re-recorded as hero.jpg.
        t3 = build_temp()
        shutil.copyfile(t3 / "assets" / "blog" / b / "featured-1200.webp",
                        t3 / "assets" / "blog" / b / "hero.jpg")
        posts = load_posts(t3)
        for p in posts:
            if p["slug"] == b:
                p["featured_image"]["large"] = \
                    f"assets/blog/{b}/hero.jpg"
        save_posts(t3, posts)
        rc, out = validate(t3, "--post", b)
        ok &= check("Test 3 generic filename fails", rc != 0, out[-300:])
        ok &= check("Test 3 names the slug and the generic filename",
                    b in out and "generic filename" in out, out[-300:])
        shutil.rmtree(t3)

        # 4a. Missing dimensions: B's hero resized to 1000x562.
        t4 = build_temp()
        from PIL import Image
        with Image.open(t4 / "assets" / "blog" / b /
                        "featured-1200.webp") as im:
            im.resize((1000, 562), Image.LANCZOS).save(
                t4 / "assets" / "blog" / b / "featured-1200.webp", "WEBP",
                quality=85)
        rc, out = validate(t4, "--post", b)
        ok &= check("Test 4a wrong hero dimensions fails", rc != 0,
                    out[-300:])
        ok &= check("Test 4a names the expected 1200x675",
                    b in out and "1200x675" in out, out[-300:])
        shutil.rmtree(t4)

        # 4b. Recorded dimensions dropped from B's featured_image.
        t4b = build_temp()
        posts = load_posts(t4b)
        for p in posts:
            if p["slug"] == b:
                p["featured_image"].pop("width", None)
                p["featured_image"].pop("height", None)
        save_posts(t4b, posts)
        rc, out = validate(t4b, "--post", b)
        ok &= check("Test 4b missing recorded dimensions fails", rc != 0,
                    out[-300:])
        ok &= check("Test 4b names the slug", b in out, out[-300:])
        shutil.rmtree(t4b)

        # 5. Oversized: B's 1200w variant made to exceed the 180 KB budget.
        t5 = build_temp()
        noisy = Image.effect_noise((1200, 675), 128).convert("RGB")
        noisy.save(t5 / "assets" / "blog" / b / "featured-1200.webp",
                   "WEBP", quality=95, method=0)
        big = (t5 / "assets" / "blog" / b /
               "featured-1200.webp").stat().st_size
        ok &= check("Test 5 setup: noisy 1200w exceeds the budget",
                    big > 180 * 1024, f"{big} bytes")
        rc, out = validate(t5, "--post", b)
        ok &= check("Test 5 budget failure fails", rc != 0, out[-300:])
        ok &= check("Test 5 names the slug and the budget",
                    b in out and "over the" in out and "budget" in out,
                    out[-300:])
        shutil.rmtree(t5)

        # 6. Logo absent: paint B's master logo zone plain cream.
        t6 = build_temp()
        with Image.open(t6 / "assets" / "blog" / b /
                        "featured-1600.webp") as im:
            im = im.convert("RGB")
            cream = Image.new("RGB", (128, 128), (245, 239, 228))
            im.paste(cream, (48, 48))
            im.save(t6 / "assets" / "blog" / b / "featured-1600.webp",
                    "WEBP", quality=82)
        rc, out = validate(t6, "--post", b)
        ok &= check("Test 6 missing logo fails", rc != 0, out[-300:])
        ok &= check("Test 6 names the slug and the logo check",
                    b in out and "no official logo" in out, out[-300:])
        shutil.rmtree(t6)

        # 7. Alt empty: drop B's featured_image_alt.
        t7 = build_temp()
        posts = load_posts(t7)
        for p in posts:
            if p["slug"] == b:
                p["featured_image_alt"] = ""
        save_posts(t7, posts)
        rc, out = validate(t7, "--post", b)
        ok &= check("Test 7 empty alt fails", rc != 0, out[-300:])
        ok &= check("Test 7 names the slug and the alt error",
                    b in out and "alt text empty" in out, out[-300:])
        shutil.rmtree(t7)

        # 8. Alt repeats title: set B's alt to B's title.
        t8 = build_temp()
        posts = load_posts(t8)
        for p in posts:
            if p["slug"] == b:
                p["featured_image_alt"] = p["title"]
        save_posts(t8, posts)
        rc, out = validate(t8, "--post", b)
        ok &= check("Test 8 alt repeating the title fails", rc != 0,
                    out[-300:])
        ok &= check("Test 8 names the slug and the title error",
                    b in out and "repeats the article title" in out,
                    out[-300:])
        shutil.rmtree(t8)

        # 9. OG/schema mismatch: corrupt B's twin og:image.
        t9 = build_temp()
        twin = t9 / "blog" / f"{b}.html"
        text = twin.read_text(encoding="utf-8")
        text = text.replace(
            f"{BASE_URL}/assets/blog/{b}/featured-1200.webp",
            f"{BASE_URL}/assets/blog/{a}/featured-1200.webp", 1)
        twin.write_text(text, encoding="utf-8")
        rc, out = validate(t9, "--post", b)
        ok &= check("Test 9 corrupted og:image fails", rc != 0, out[-300:])
        ok &= check("Test 9 names the slug and og:image",
                    b in out and "og:image" in out, out[-300:])
        shutil.rmtree(t9)

        # 10. Wrong aspect ratio: portrait master + hero for B.
        t10 = build_temp()
        with Image.open(t10 / "assets" / "blog" / b /
                        "featured-1600.webp") as im:
            im.resize((900, 1600), Image.LANCZOS).save(
                t10 / "assets" / "blog" / b / "featured-1600.webp", "WEBP",
                quality=85)
        with Image.open(t10 / "assets" / "blog" / b /
                        "featured-1200.webp") as im:
            im.resize((675, 1200), Image.LANCZOS).save(
                t10 / "assets" / "blog" / b / "featured-1200.webp", "WEBP",
                quality=85)
        rc, out = validate(t10, "--post", b)
        ok &= check("Test 10 portrait image fails", rc != 0, out[-300:])
        ok &= check("Test 10 names the slug and the aspect ratio",
                    b in out and "aspect ratio" in out, out[-300:])
        shutil.rmtree(t10)

        # 11a. Migrated record (all 7 fields, correct) passes.
        t11a = build_temp()
        migrate_b(t11a, b)
        rc, out = validate(t11a, "--post", b)
        ok &= check("Test 11a fully migrated record passes", rc == 0,
                    out[-500:])
        shutil.rmtree(t11a)

        # 11b. Migrated record without imageCredit fails.
        t11b = build_temp()
        migrate_b(t11b, b, credit=False)
        rc, out = validate(t11b, "--post", b)
        ok &= check("Test 11b migrated record without credit fails",
                    rc != 0, out[-300:])
        ok &= check("Test 11b names the slug and imageCredit",
                    b in out and "imageCredit" in out, out[-300:])
        shutil.rmtree(t11b)

        # 11c. Migrated record with a non-YYYY-MM-DD date fails.
        t11c = build_temp()
        migrate_b(t11c, b, date="30-11-2026")
        rc, out = validate(t11c, "--post", b)
        ok &= check("Test 11c bad imageGeneratedAt format fails", rc != 0,
                    out[-300:])
        ok &= check("Test 11c names the slug and the date field",
                    b in out and "imageGeneratedAt" in out, out[-300:])
        shutil.rmtree(t11c)

        print("ALL NEGATIVE TESTS PASSED" if ok else
              "NEGATIVE TESTS FAILED — see FAIL lines above")
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
