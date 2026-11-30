#!/usr/bin/env python3
"""Validate NaukriSala blog image hooks — the v2 editorial-copy gate.

Every article record carries a short editorial hook that is printed on its
featured image (plus a topic label and an optional supporting line). This
validator fails (non-zero exit) on any error; warnings never block.

    python3 tools/validate_blog_hooks.py [--root .] [--only slug,...]

Fails when:
  - hook missing, or <3 or >7 words, or >48 chars without a documented
    exception (image_hook_exception, reason string, max 60 chars)
  - hook duplicates another article's hook (case-insensitive)
  - hook exactly repeats the complete article title (case-insensitive,
    punctuation ignored)
  - hook contains a blocked buzzword or clickbait phrase
  - hook contains a figure (number, %, LPA, Rs) not present in the
    article body (figures must be verifiable from the article itself)
  - hook has excessive punctuation (>1 '!' or '?', any '!!' or '...')
  - topic label != the article's track, or >24 chars
  - supporting text >55 chars
  - canva_design_id missing on an image-ready article (featured_image
    present). On a pending article (no featured_image yet) it warns
    instead of failing — the design does not exist yet.
    LOCAL-PIL EXCEPTION (1 Dec 2026): articles with top-level
    image_source "local-pil" have no Canva design by construction, so
    the design-ID check is skipped for them; every other check still
    applies. A record with image_source "canva" — or no image_source —
    must still carry a design ID.

Run alongside tools/validate_blog_images.py after every batch.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BLOCKED_PHRASES = [
    "level up", "learn more", "future ready", "unlock success",
    "transform your career", "next-generation skills", "master your future",
    "you won't believe", "you wont believe", "shocking", "secret",
    "guaranteed", "mind-blowing", "mind blowing", "instant",
    "doctors hate", "number one trick", "one weird trick",
]
FIGURE_RE = re.compile(r"(\d+(?:\.\d+)?\s*(?:%|lpa|rs\.?|crore|lakh|k\b))|"
                       r"(\b\d+\b)", re.IGNORECASE)


def norm(s):
    return re.sub(r"[^a-z0-9 ]+", "", (s or "").lower()).strip()


def load_posts(root):
    code = ("const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
            ".replace('const NS_POSTS','NS_POSTS');eval(src);"
            "console.log(JSON.stringify(NS_POSTS))")
    out = subprocess.run(["node", "-e", code], cwd=root, capture_output=True,
                         text=True, check=True)
    return json.loads(out.stdout)


def validate(posts, only=None):
    """Check hook records. `posts` is the loaded NS_POSTS list; `only`
    (a set of slugs, or None for all) restricts which records are
    checked. Returns (errors, warnings). Importable so the blog build
    (tools/generate_blog.py) can fail closed on hook errors for the
    articles it renders."""
    only = set(only or [])
    errors, warnings = [], []

    def err(msg):
        errors.append(msg)

    def warn(msg):
        warnings.append(msg)

    seen_hooks = {}
    for p in posts:
        slug = p["slug"]
        if only and slug not in only:
            continue
        hook = (p.get("image_hook") or "").strip()
        title = (p.get("title") or "").strip()
        label = (p.get("image_topic_label") or "").strip()
        support = (p.get("image_supporting_text") or "").strip()
        template = (p.get("image_template") or "").strip()
        body = re.sub(r"<[^>]+>", " ", p.get("body") or "")
        body_text = f"{title} {body}"

        if not hook:
            # No hook yet: only an error on image-ready articles.
            if p.get("featured_image"):
                err(f"{slug}: image-ready article has no image_hook")
            else:
                warn(f"{slug}: no image_hook yet (pending article)")
            continue

        words = hook.split()
        if len(words) < 3 or len(words) > 7:
            err(f"{slug}: hook {hook!r} is {len(words)} words — "
                "hooks are 3-7 words")
        if len(hook) > 48:
            exc = (p.get("image_hook_exception") or "").strip()
            if not exc:
                err(f"{slug}: hook {hook!r} is {len(hook)} chars (>48) — "
                    "shorten it or record image_hook_exception with a reason")
            elif len(hook) > 60:
                err(f"{slug}: hook {hook!r} is {len(hook)} chars — even "
                    "documented exceptions cap at 60")
        key = norm(hook)
        if key in seen_hooks:
            err(f"{slug}: hook {hook!r} duplicates {seen_hooks[key]}'s "
                "hook — every article needs a unique hook")
        else:
            seen_hooks[key] = slug
        if norm(hook) == norm(title):
            err(f"{slug}: hook repeats the complete article title — "
                "write a hook, not the title")
        lowered = hook.lower()
        for phrase in BLOCKED_PHRASES:
            if phrase in lowered:
                err(f"{slug}: hook {hook!r} contains blocked phrase "
                    f"{phrase!r}")
        if hook.count("!") + hook.count("?") > 1 or "!!" in hook \
                or "..." in hook:
            err(f"{slug}: hook {hook!r} has excessive punctuation")
        if hook != hook.strip() or "  " in hook:
            err(f"{slug}: hook {hook!r} has leading/trailing/double spaces")
        # Figures must be verifiable from the article itself.
        for m in FIGURE_RE.finditer(hook):
            fig = m.group(0).strip()
            num = re.search(r"\d+(?:\.\d+)?", fig).group(0)
            if num not in body_text and fig.lower() not in body_text.lower():
                err(f"{slug}: hook figure {fig!r} does not appear in the "
                    "article — hooks must not carry unverified figures")
        if not label:
            err(f"{slug}: missing image_topic_label")
        elif label != p.get("track"):
            err(f"{slug}: image_topic_label {label!r} does not match the "
                f"article track {p.get('track')!r}")
        elif len(label) > 24:
            err(f"{slug}: image_topic_label {label!r} is {len(label)} "
                "chars (>24)")
        if len(support) > 55:
            err(f"{slug}: image_supporting_text is {len(support)} chars "
                "(>55) — shorten it or drop it")
        if support and norm(support) == key:
            err(f"{slug}: supporting text repeats the hook")
        if template not in ("editorial-photograph",
                            "conceptual-illustration", "process-workflow",
                            "object-led", "interface-inspired",
                            "comparison-decision"):
            err(f"{slug}: image_template {template!r} is not one of the "
                "six approved families")
        if not p.get("canva_design_id"):
            # Local-PIL exception: a PIL-built image has no Canva design
            # by construction — skip the ID check for image_source
            # "local-pil". Every other check still applies.
            if p.get("image_source") == "local-pil":
                pass
            elif p.get("featured_image"):
                err(f"{slug}: image-ready article has no canva_design_id")
            else:
                warn(f"{slug}: no canva_design_id yet (pending article)")

    return errors, warnings


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--only", default="",
                    help="comma-separated slugs to check (default: all)")
    args = ap.parse_args()
    root = Path(args.root)

    posts = load_posts(root)
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    errors, warnings = validate(posts, only)
    if only:
        missing = only - {p["slug"] for p in posts}
        for s in sorted(missing):
            errors.append(f"--only slug not found in posts.js: {s}")

    print(f"checked {len(posts) if not only else len(only)} articles: "
          f"{len(errors)} errors, {len(warnings)} warnings")
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
