#!/usr/bin/env python3
"""Staging preview for the blog-image migration: contact sheet per article.

Reads ~/workspace/blog-images-staging/manifest-12.json (written by the
export step; top-level "entries" list) and renders a reviewable HTML
contact sheet showing, for each ready article, the card crop (800w), hero
crop (1200w) and mobile crop (480w), plus slug, title, topic family,
Canva IDs, alt text, file sizes and hashes. Quota-blocked articles render
as grey placeholders so the reviewer sees exactly what is missing.

Usage:
  python3 tools/preview_blog_images.py [--manifest PATH] [--out DIR]

The output directory gets a copy of the WebP derivatives next to
contact-sheet.html so the preview is portable (open the HTML file in a
browser). Nothing here touches production files.
"""
import argparse
import json
import shutil
from pathlib import Path

HOME = Path.home()
DEFAULT_MANIFEST = HOME / "workspace" / "blog-images-staging" / \
    "manifest-12.json"
DEFAULT_OUT = HOME / "workspace" / "goals" / \
    "placement-academy-launch" / "files" / "blog-images-staging"
CANVA_FOLDER = "https://www.canva.com/folder/FAHcafNVWzQ"

# manifest file key -> output filename
VARIANTS = {"featured_1600": "featured-1600.webp",
            "featured_1200": "featured-1200.webp",
            "featured_800": "featured-800.webp",
            "featured_480": "featured-480.webp"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    entries = manifest["entries"] if isinstance(manifest, dict) \
        and "entries" in manifest else manifest
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ready = [e for e in entries if e.get("status") == "ready"]
    blocked = [e for e in entries if e.get("status") != "ready"]

    # Copy derivatives next to the sheet.
    for e in ready:
        slug = e["slug"]
        dest = out / slug
        dest.mkdir(parents=True, exist_ok=True)
        for key, fname in VARIANTS.items():
            src = HOME / "workspace" / e["files"][key]
            if src.exists():
                shutil.copyfile(src, dest / fname)

    def card(e):
        slug = e["slug"]
        if e.get("status") != "ready":
            return (f'<section class="blocked"><h2>{slug}</h2>'
                    f'<p class="meta">{e.get("title", "")} · '
                    f'{e.get("track", "")} · {e.get("topic_family", "")}</p>'
                    f'<p class="blocked-note">Quota-blocked — no image yet. '
                    'Retry after the Canva credit reset (Tue 1 Dec 2026, '
                    '05:30 IST) with the identical prompt. '
                    f'Media in Canva: {e.get("canva_media_id") or "not generated yet"}</p>'
                    f'<p class="meta">Concept: {e.get("visual_concept", "")}</p></section>')
        sizes = e.get("file_bytes", {})
        design = e.get("canva_layer_design_id") or e.get("canva_design_id") or ""
        design_url = e.get("canva_design_url", "")
        hook = e.get("image_hook", "")
        template = e.get("image_template", "")
        support = e.get("image_supporting_text", "")
        return (f'<section><h2>{slug}</h2>'
                f'<p class="meta">{e.get("title", "")} · {e.get("track", "")}'
                f' · {e.get("topic_family", "")}</p>'
                f'<p class="meta">Hook: <strong>{hook}</strong>'
                + (f' · {support}' if support else '')
                + f' · Template: {template} · Logo: '
                f'{e.get("image_logo_placement", "top-left")}</p>'
                f'<div class="shots">'
                f'<figure><img src="{slug}/featured-800.webp" width="800" '
                f'height="450" alt=""><figcaption>Card · 800×450 · '
                f'{sizes.get("featured_800", "?")} bytes</figcaption></figure>'
                f'<figure><img src="{slug}/featured-1200.webp" width="1200" '
                f'height="675" alt=""><figcaption>Hero · 1200×675 · '
                f'{sizes.get("featured_1200", "?")} bytes</figcaption></figure>'
                f'<figure class="mobile"><img src="{slug}/featured-480.webp" '
                f'width="480" height="270" alt=""><figcaption>Mobile · '
                f'480×270 · {sizes.get("featured_480", "?")} '
                f'bytes</figcaption></figure></div>'
                f'<dl>'
                f'<dt>Alt text</dt><dd>{e.get("alt", "")}</dd>'
                f'<dt>Visual concept</dt><dd>{e.get("visual_concept", "")}</dd>'
                f'<dt>Source</dt><dd>'
                + ('Local PIL composite — no Canva design '
                   '(built while Canva credits were at 100%)'
                   if e.get("image_source") == "local-pil"
                   else 'Canva (AI-generated illustration)')
                + f'</dd>'
                f'<dt>Canva media ID</dt><dd>{e.get("canva_media_id", "")}</dd>'
                f'<dt>Canva design ID</dt><dd>{design}'
                + (f' (<a href="{design_url}">open in Canva</a>)' if design_url else '')
                + f'</dd>'
                f'<dt>SHA-256 (1600w)</dt><dd>{e.get("sha256", "")[:16]}…</dd>'
                f'<dt>dHash</dt><dd>{e.get("dhash", "")}</dd>'
                f'</dl></section>')

    body = "\n".join(card(e) for e in entries)
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>NaukriSala blog images — staging contact sheet</title>
<style>
body{{font-family:Inter,system-ui,sans-serif;max-width:1100px;margin:0 auto;
padding:24px;color:#100D0A;background:#F5EFE4}}
h1{{font-size:28px}}h2{{font-size:18px;word-break:break-all}}
.meta{{color:#616161}}.shots{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
.shots img{{width:100%;height:auto;display:block;border-radius:8px}}
.shots .mobile{{grid-column:1 / -1;max-width:390px}}
figure{{margin:0}}figcaption{{font-size:13px;color:#616161;margin-top:4px}}
section{{background:#fff;border:1px solid #E4E4E4;border-radius:12px;
padding:20px;margin-bottom:20px}}
section.blocked{{background:#F3F5FA}}
.blocked-note{{color:#1F3365;font-weight:600}}
dt{{font-weight:700;font-size:13px}}dd{{margin:0 0 8px;font-size:14px}}
</style></head><body>
<h1>NaukriSala blog images — staging contact sheet</h1>
<p>{len(ready)} of {len(entries)} articles ready · {len(blocked)} quota-blocked
· Canva folder: <a href="{CANVA_FOLDER}">NaukriSala Blog Editorial Images</a></p>
<p>Review for: repetition, relevance, inconsistent style, misleading people
or environments, crop failures, excessive similarity, unreadable imagery at
card size, overuse of blue, generic stock-photo appearance.</p>
{body}
</body></html>"""
    (out / "contact-sheet.html").write_text(html, encoding="utf-8")
    print(f"contact sheet: {out / 'contact-sheet.html'} "
          f"({len(ready)} ready, {len(blocked)} blocked)")


if __name__ == "__main__":
    main()
