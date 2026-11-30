#!/usr/bin/env python3
"""Negative tests for the blog-image publication gate.

Each test deliberately breaks one rule and expects the gate to fail with
the slugs named; the valid state is restored after every test. Run from the
repo root:

    python3 tools/test_blog_images.py [--root .]

Setup: builds a temp repo containing posts.js, tools/, the blog twins and
assets/blog/ (copied from the real repo), then mutates ONLY the temp copy.
The real repo is never touched. The test articles A and B are the first
two CANVA image-ready slugs (local-pil records are excluded — the
design-ID tests assume Canva articles).

Tests:
  1. Exact duplicate — Article B's master is a byte copy of Article A's.
     Expect: validate_blog_images.py fails, naming both slugs.
  2. Resized duplicate — Article B's master is a resized copy of A's.
     Expect: validator fails on the perceptual duplicate.
  3. Missing image — (a) delete one variant file: validator fails;
     (b) drop featured_image from one post: generate_blog.py fails with a
     BuildError naming the slug. No fallback is published in either case.
  4. Duplicated Canva design ID — two posts share one canva_design_id.
     Expect: validator fails naming both slugs.
  5. Missing logo — paint the logo zone of B's master plain cream.
     Expect: validator fails on the logo-presence check, naming B.
  6. Missing alt — drop featured_image_alt from B: generate_blog.py
     --only B fails with a BuildError naming B.
  7. Missing source/licence — delete licence from B's featured_image.
     Expect: validator fails naming B.
  8. File-size budget — B's 800w variant is made to exceed 100 KB.
     Expect: validator fails on the budget error, naming B.
  9. Twin disagreement — after a full --only pipeline run the validator
     passes; corrupting the twin's og:image makes it fail naming the slug.
  10. Local-PIL exception (1 Dec 2026) — (a) B re-recorded as
      image_source "local-pil" with canva_design_id null and no
      canva_media_id passes the validator (every other check still
      applies); (b) the same record with image_source "canva" fails
      naming B; (c) the same record with image_source absent fails
      naming B. The Canva-ID requirement is skipped only for local-pil.
  0. Control — the unmutated temp copy passes the validator (exit 0).
     A failing control means the test setup is broken, not the gate.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def build_temp():
    tmp = Path(tempfile.mkdtemp(prefix="ns-blogimg-test-"))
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
    """Write posts.js back, preserving the file's shape (one JS literal)."""
    text = (root / "posts.js").read_text(encoding="utf-8")
    start = text.index("const NS_POSTS = [")
    end = text.rindex("];") + 2
    body = json.dumps(posts, ensure_ascii=False, indent=2)
    # posts.js uses 2-space indent objects with slug-first field order;
    # json.dumps keeps insertion order, which load_posts preserved.
    (root / "posts.js").write_text(
        text[:start] + "const NS_POSTS = " + body + text[end:],
        encoding="utf-8")


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def ready_slugs(root):
    """Slugs with a complete featured_image + files on disk. Canva
    records only (image_source != "local-pil"): the design-ID tests
    (4, 10) assume A and B are Canva articles — a local-pil B would
    make Test 10a trivially true and Test 4 test the wrong thing."""
    posts = load_posts(root)
    ready = []
    for p in posts:
        img = p.get("featured_image")
        if isinstance(img, dict) and img.get("master"):
            if p.get("image_source") == "local-pil":
                continue
            if (root / "assets" / "blog" / p["slug"] /
                    "featured-1600.webp").exists():
                ready.append(p["slug"])
    return ready


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}"
          + (f" — {detail}" if detail and not cond else ""))
    return cond


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(REPO))
    args = ap.parse_args()
    root = Path(args.root)
    tmp = build_temp()
    ok = True
    try:
        ready = ready_slugs(tmp)
        if len(ready) < 2:
            print("SETUP FAIL: need at least 2 ready articles with images "
                  f"in assets/blog/ (found {len(ready)}) — run the image "
                  "migration first")
            return 2
        a, b = ready[0], ready[1]
        print(f"test articles: A={a} B={b}")

        # 0. Control: unmutated copy passes. --skip-twins: the live twins
        # still carry the pre-migration markup until the blog is
        # regenerated (which needs all 100 images); the twin-consistency
        # half of the gate is exercised by the full run after migration.
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(tmp), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=tmp)
        ok &= check("control passes on the valid state", rc == 0, out[-500:])

        # 1. Exact duplicate: B's master becomes a byte copy of A's.
        t1 = build_temp()
        shutil.copyfile(t1 / "assets" / "blog" / a / "featured-1600.webp",
                        t1 / "assets" / "blog" / b / "featured-1600.webp")
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t1), "--only", f"{a},{b}"], cwd=t1)
        ok &= check("Test 1 exact duplicate fails", rc != 0, out[-300:])
        ok &= check("Test 1 names both slugs",
                    a in out and b in out, out[-300:])
        shutil.rmtree(t1)

        # 2. Resized duplicate: B's master is a resized copy of A's.
        t2 = build_temp()
        from PIL import Image
        with Image.open(t2 / "assets" / "blog" / a /
                        "featured-1600.webp") as im:
            im.resize((1000, 562), Image.LANCZOS).save(
                t2 / "assets" / "blog" / b / "featured-1600.webp", "WEBP",
                quality=85)
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t2), "--only", f"{a},{b}"], cwd=t2)
        ok &= check("Test 2 resized duplicate fails", rc != 0, out[-300:])
        ok &= check("Test 2 names both slugs",
                    a in out and b in out, out[-300:])
        shutil.rmtree(t2)

        # 3a. Missing file: delete B's 800w variant.
        t3 = build_temp()
        (t3 / "assets" / "blog" / b / "featured-800.webp").unlink()
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t3), "--only", f"{a},{b}"], cwd=t3)
        ok &= check("Test 3a missing variant fails", rc != 0, out[-300:])
        ok &= check("Test 3a names the slug", b in out, out[-300:])
        shutil.rmtree(t3)

        # 3b. Missing record: drop featured_image from the FIRST post in
        # posts.js (it is a ready article) — the generator must fail naming
        # it, because it raises on the first imageless post in file order.
        # No fallback is published.
        t3b = build_temp()
        posts = load_posts(t3b)
        first = posts[0]["slug"]
        if not posts[0].get("featured_image"):
            print("  [SKIP] Test 3b: first post has no image to drop")
        else:
            posts[0].pop("featured_image", None)
            save_posts(t3b, posts)
            rc, out = run([sys.executable, "tools/generate_blog.py"],
                          cwd=t3b)
            ok &= check("Test 3b generator fails without an image", rc != 0,
                        out[-300:])
            ok &= check("Test 3b names the slug", first in out, out[-300:])
        shutil.rmtree(t3b)

        # 4. Duplicated Canva design ID.
        t4 = build_temp()
        posts = load_posts(t4)
        design_a = next(p["canva_design_id"]
                        for p in posts if p["slug"] == a)
        for p in posts:
            if p["slug"] == b:
                p["canva_design_id"] = design_a
        save_posts(t4, posts)
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t4), "--only", f"{a},{b}"], cwd=t4)
        ok &= check("Test 4 duplicated Canva design ID fails", rc != 0,
                    out[-300:])
        ok &= check("Test 4 names both slugs",
                    a in out and b in out, out[-300:])
        shutil.rmtree(t4)

        # 5. Missing logo: paint B's master logo zone plain cream.
        t5 = build_temp()
        from PIL import Image
        with Image.open(t5 / "assets" / "blog" / b /
                        "featured-1600.webp") as im:
            im = im.convert("RGB")
            cream = Image.new("RGB", (128, 128), (245, 239, 228))
            im.paste(cream, (48, 48))
            im.save(t5 / "assets" / "blog" / b / "featured-1600.webp",
                    "WEBP", quality=82)
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t5), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=t5)
        ok &= check("Test 5 missing logo fails", rc != 0, out[-300:])
        ok &= check("Test 5 names the slug and the logo check",
                    b in out and "no official logo" in out, out[-300:])
        shutil.rmtree(t5)

        # 6. Missing alt: drop featured_image_alt from B — the --only
        # generator must fail with a BuildError naming B.
        t6 = build_temp()
        posts = load_posts(t6)
        for p in posts:
            if p["slug"] == b:
                p.pop("featured_image_alt", None)
        save_posts(t6, posts)
        rc, out = run([sys.executable, "tools/generate_blog.py",
                       "--only", b], cwd=t6)
        ok &= check("Test 6 generator fails without alt text", rc != 0,
                    out[-300:])
        ok &= check("Test 6 names the slug", b in out, out[-300:])
        shutil.rmtree(t6)

        # 7. Missing source/licence: delete licence from B's record.
        t7 = build_temp()
        posts = load_posts(t7)
        for p in posts:
            if p["slug"] == b:
                p["featured_image"].pop("licence", None)
        save_posts(t7, posts)
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t7), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=t7)
        ok &= check("Test 7 missing licence fails", rc != 0, out[-300:])
        ok &= check("Test 7 names the slug", b in out, out[-300:])
        shutil.rmtree(t7)

        # 8. File-size budget: make B's 800w variant exceed 100 KB by
        # adding noise (a valid WebP that is simply too big).
        t8 = build_temp()
        with Image.open(t8 / "assets" / "blog" / b /
                        "featured-800.webp") as im:
            noisy = Image.effect_noise(im.size, 60).convert("RGB")
            base = im.convert("RGB")
            merged = Image.blend(base, noisy, 0.5)
            merged.save(t8 / "assets" / "blog" / b / "featured-800.webp",
                        "WEBP", quality=95, method=0)
        big = (t8 / "assets" / "blog" / b / "featured-800.webp").stat().st_size
        ok &= check("Test 8 setup: noisy 800w exceeds the budget",
                    big > 100 * 1024, f"{big} bytes")
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t8), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=t8)
        ok &= check("Test 8 budget failure fails", rc != 0, out[-300:])
        ok &= check("Test 8 names the slug and the budget",
                    b in out and "over the" in out and "budget" in out,
                    out[-300:])
        shutil.rmtree(t8)

        # 9. Twin disagreement: run the full --only pipeline in the temp
        # copy — the full gate (no --skip-twins) must then pass — then
        # corrupt B's twin og:image and expect a failure naming B.
        t9 = build_temp()
        rc, out = run([sys.executable, "tools/generate_blog.py",
                       "--only", f"{a},{b}"], cwd=t9)
        ok &= check("Test 9 setup: --only generation succeeds", rc == 0,
                    out[-300:])
        rc, out = run([sys.executable, "tools/sync_blog_twins.py",
                       "--only", f"{a},{b}"], cwd=t9)
        ok &= check("Test 9 setup: twin sync succeeds", rc == 0, out[-300:])
        rc, out = run([sys.executable, "tools/apply_related.py",
                       "--only", f"{a},{b}"], cwd=t9)
        ok &= check("Test 9 setup: apply_related succeeds", rc == 0,
                    out[-300:])
        rc, out = run([sys.executable, "jsonld_gen.py",
                       f"--only={a},{b}"], cwd=t9)
        ok &= check("Test 9 setup: jsonld injection succeeds", rc == 0,
                    out[-300:])
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t9), "--only", f"{a},{b}"], cwd=t9)
        ok &= check("Test 9 control: full gate passes after the pipeline",
                    rc == 0, out[-500:])
        twin_b = (t9 / "blog" / f"{b}.html").read_text(encoding="utf-8")
        twin_b = twin_b.replace(
            f"https://naukrisala.in/assets/blog/{b}/featured-1200.webp",
            "https://naukrisala.in/assets/courses/aml-kyc.jpg", 1)
        (t9 / "blog" / f"{b}.html").write_text(twin_b, encoding="utf-8")
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t9), "--only", f"{a},{b}"], cwd=t9)
        ok &= check("Test 9 corrupted og:image fails", rc != 0, out[-300:])
        ok &= check("Test 9 names the slug and og:image",
                    b in out and "og:image" in out, out[-300:])
        shutil.rmtree(t9)

        # 10. Local-PIL exception: B re-recorded as a PIL-built image
        # (no Canva IDs anywhere) must PASS; the same record as an
        # explicit Canva image, or with image_source absent, must FAIL.
        def to_local_pil(tmp, image_source="local-pil"):
            # One load/mutate/save cycle: save_posts rewrites the file so
            # the array no longer ends in "];" — a second save on the same
            # temp copy would fail to find the end marker.
            posts = load_posts(tmp)
            for p in posts:
                if p["slug"] == b:
                    if image_source is None:
                        p.pop("image_source", None)
                    else:
                        p["image_source"] = image_source
                    p["canva_design_id"] = None
                    p["featured_image"].pop("canva_media_id", None)
            save_posts(tmp, posts)

        t10a = build_temp()
        to_local_pil(t10a)
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t10a), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=t10a)
        ok &= check("Test 10a local-pil record without Canva IDs passes",
                    rc == 0, out[-500:])
        shutil.rmtree(t10a)

        t10b = build_temp()
        to_local_pil(t10b, image_source="canva")
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t10b), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=t10b)
        ok &= check("Test 10b canva record without Canva IDs fails",
                    rc != 0, out[-300:])
        ok &= check("Test 10b names the slug and the design ID",
                    b in out and "canva_design_id" in out, out[-300:])
        shutil.rmtree(t10b)

        t10c = build_temp()
        to_local_pil(t10c, image_source=None)
        rc, out = run([sys.executable, "tools/validate_blog_images.py",
                       "--root", str(t10c), "--skip-twins",
                       "--only", f"{a},{b}"], cwd=t10c)
        ok &= check("Test 10c no image_source without Canva IDs fails",
                    rc != 0, out[-300:])
        ok &= check("Test 10c names the slug", b in out, out[-300:])
        shutil.rmtree(t10c)

        print("ALL NEGATIVE TESTS PASSED" if ok else
              "NEGATIVE TESTS FAILED — see FAIL lines above")
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
