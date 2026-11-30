#!/usr/bin/env python3
"""Negative tests for the blog-image hook gate (tools/validate_blog_hooks.py).

Each test deliberately breaks one hook rule and expects the validator to
fail with the slug named; the valid state is restored after every test.
Run from the repo root:

    python3 tools/test_blog_hooks.py [--root .]

Setup: builds a temp repo containing posts.js and tools/ (copied from the
real repo), then mutates ONLY the temp copy. The real repo is never
touched. The test articles are the first two CANVA image-ready slugs
(A and B) — local-pil records are excluded, because the design-ID test
(8b) assumes a Canva article.

Tests:
  1. Missing hook — an image-ready article with no image_hook fails.
  2. Duplicated hook — B's hook is set to A's hook; both are named.
  3. Blocked phrase — B's hook contains a banned buzzword.
  4. Unverified figure — B's hook carries a number that is not in the
     article body.
  5. Label mismatch — B's topic label does not match its track.
  6. Supporting too long — B's supporting text exceeds 55 chars.
  7. Hook repeats the title — B's hook is set to the article title.
  8. Local-PIL exception (1 Dec 2026) — (a) B re-recorded as
     image_source "local-pil" with canva_design_id null passes; (b) B
     with no design ID and no image_source (the Canva default) fails.
  0. Control — the unmutated temp copy passes (exit 0).
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def build_temp():
    tmp = Path(tempfile.mkdtemp(prefix="ns-bloghooks-test-"))
    shutil.copyfile(REPO / "posts.js", tmp / "posts.js")
    shutil.copytree(REPO / "tools", tmp / "tools")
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


def ready_slugs(root):
    posts = load_posts(root)
    return [p["slug"] for p in posts
            if isinstance(p.get("featured_image"), dict)
            and p.get("image_hook")
            and p.get("image_source") != "local-pil"]


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}"
          + (f" — {detail}" if detail and not cond else ""))
    return cond


def mutate(tmp, slug, **fields):
    posts = load_posts(tmp)
    for p in posts:
        if p["slug"] == slug:
            for k, v in fields.items():
                if v is None:
                    p.pop(k, None)
                else:
                    p[k] = v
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
        ready = ready_slugs(tmp)
        if len(ready) < 2:
            print("SETUP FAIL: need at least 2 image-ready articles with "
                  f"hooks (found {len(ready)})")
            return 2
        a, b = ready[0], ready[1]
        print(f"test articles: A={a} B={b}")
        posts = load_posts(tmp)
        hook_a = next(p["image_hook"] for p in posts if p["slug"] == a)
        title_b = next(p["title"] for p in posts if p["slug"] == b)

        # 0. Control.
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=tmp)
        ok &= check("control passes on the valid state", rc == 0, out[-300:])

        # 1. Missing hook on an image-ready article.
        t = build_temp()
        mutate(t, b, image_hook=None)
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 1 missing hook fails", rc != 0, out[-300:])
        ok &= check("Test 1 names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        # 2. Duplicated hook.
        t = build_temp()
        mutate(t, b, image_hook=hook_a)
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 2 duplicated hook fails", rc != 0, out[-300:])
        ok &= check("Test 2 names both slugs",
                    a in out and b in out, out[-300:])
        shutil.rmtree(t)

        # 3. Blocked phrase.
        t = build_temp()
        mutate(t, b, image_hook="Level Up Your Career")
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 3 blocked phrase fails", rc != 0, out[-300:])
        ok &= check("Test 3 names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        # 4. Unverified figure (5 is not in the article body).
        t = build_temp()
        mutate(t, b, image_hook="5 Checks Before You Approve")
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 4 unverified figure fails", rc != 0, out[-300:])
        ok &= check("Test 4 names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        # 5. Label mismatch.
        t = build_temp()
        mutate(t, b, image_topic_label="ServiceNow")
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 5 label mismatch fails", rc != 0, out[-300:])
        ok &= check("Test 5 names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        # 6. Supporting text too long (>55 chars).
        t = build_temp()
        mutate(t, b, image_supporting_text=(
            "This supporting line is deliberately far too long to pass"))
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 6 supporting too long fails", rc != 0, out[-300:])
        ok &= check("Test 6 names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        # 7. Hook repeats the complete article title.
        t = build_temp()
        mutate(t, b, image_hook=title_b)
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 7 hook repeats title fails", rc != 0, out[-300:])
        ok &= check("Test 7 names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        # 8. Local-PIL exception: B as a PIL-built image (no Canva
        # design) passes; B with no design ID and no image_source
        # (the Canva default) still fails.
        t = build_temp()
        mutate(t, b, image_source="local-pil", canva_design_id=None)
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 8a local-pil record without design ID passes",
                    rc == 0, out[-300:])
        shutil.rmtree(t)

        t = build_temp()
        mutate(t, b, canva_design_id=None)
        rc, out = run([sys.executable, "tools/validate_blog_hooks.py",
                       "--only", f"{a},{b}"], cwd=t)
        ok &= check("Test 8b canva record without design ID fails",
                    rc != 0, out[-300:])
        ok &= check("Test 8b names the slug", b in out, out[-300:])
        shutil.rmtree(t)

        print("ALL HOOK NEGATIVE TESTS PASSED" if ok else
              "HOOK NEGATIVE TESTS FAILED — see FAIL lines above")
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
