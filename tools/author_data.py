"""Canonical author data + validation for the NaukriSala blog author system.

Single source of truth shared by tools/generate_blog.py (build) and
tools/check_authors.py (gate) so the two can never drift apart.

Rules enforced here (brief Phases 2, 10, 13):
- Dates come only from the frozen reference (tools/author_dates_reference.json,
  built from the Phase 1 coverage register). The generator never invents,
  randomises or overwrites a publication date.
- publicationDateStatus must agree with datePublished:
    exact_verified      -> a valid datePublished is present
    year_only_verified  -> datePublished is null (display "Originally
                           published in 2026", no exact date in schema)
    date_blocked        -> datePublished is null
    future_automated    -> datePublished is null; the generator refuses
                           to render such a post at all (a draft must be
                           given a real publication date before it ships)
- No future dates; dateModified and dateReviewed are never earlier than
  datePublished; dateReviewed is never in the future.
- Author and reviewer are the same person (internal author review). Any
  independent-review wording is banned everywhere.
"""
import json
import os
import re
import subprocess
from datetime import date, datetime
from zoneinfo import ZoneInfo

REVIEW_DISCLOSURE = ("This article was internally reviewed by its author for "
                     "clarity and accuracy. It was not independently reviewed "
                     "by an external subject-matter expert.")

REVIEW_STRIP_TEMPLATE = ("Reviewed and updated by {name} on {reviewed}. "
                         "This was an internal editorial review by the "
                         "article's author, not an independent external "
                         "review.")

# Wording that must never appear when author == reviewer (internal review).
BANNED_REVIEW_WORDING = [
    "independently reviewed",
    "expert-reviewed",
    "certified expert",
    "professionally verified",
    "compliance-certified reviewer",
    "medically reviewed",
    "legally reviewed",
]

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINKEDIN_RE = re.compile(
    r"^https://www\.linkedin\.com/in/[A-Za-z0-9][A-Za-z0-9\-]*/?$")

AUTHOR_PAGE_ID = "https://naukrisala.in/authors/abhigyan-rai#person"

# The disclosure, restated for the author page (which lists many articles
# rather than one): same claim as REVIEW_DISCLOSURE, pluralised.
AUTHOR_PAGE_DISCLOSURE = ("Articles on this blog are internally reviewed "
                          "by their author for clarity and accuracy. They "
                          "are not independently reviewed by an external "
                          "subject-matter expert.")


def today_ist():
    """Current date in Asia/Kolkata — the site's dates are IST dates."""
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def parse_iso(value):
    """Strict YYYY-MM-DD -> date, or None (never raises on bad input)."""
    if not isinstance(value, str) or not ISO_DATE_RE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def format_date(value):
    """'2026-10-25' -> '25 October 2026'. None/invalid -> None."""
    d = parse_iso(value)
    if d is None:
        return None
    return f"{d.day} {d.strftime('%B')} {d.year}"


def load_authors(root):
    """tools/authors.json -> {id: record}."""
    with open(os.path.join(root, "tools", "authors.json"),
              encoding="utf-8") as f:
        data = json.load(f)
    authors = {}
    for a in data["authors"]:
        authors[a["id"]] = a
    return authors


def load_reference(root):
    """Frozen date evidence -> {slug: {datePublished, dateModified,
    publicationDateStatus, evidence}}."""
    with open(os.path.join(root, "tools", "author_dates_reference.json"),
              encoding="utf-8") as f:
        return json.load(f)


def load_posts(root):
    """NS_POSTS from posts.js via node, exactly like generate_blog.py."""
    out = subprocess.run(
        ["node", "-e",
         "const fs=require('fs');let src=fs.readFileSync('posts.js','utf8')"
         ".replace('const NS_POSTS','NS_POSTS');eval(src);"
         "console.log(JSON.stringify(NS_POSTS))"],
        capture_output=True, text=True, check=True, cwd=root)
    return json.loads(out.stdout)


def validate_author_record(author):
    """Errors for one authors.json record (empty = OK)."""
    errors = []
    aid = author.get("id", "?")
    if not author.get("name"):
        errors.append(f"author {aid}: missing name")
    if not author.get("role"):
        errors.append(f"author {aid}: missing role")
    if not author.get("shortBio") or not author.get("fullBio"):
        errors.append(f"author {aid}: missing shortBio/fullBio")
    if author.get("fullBio") and author.get("shortBio") \
            and not author["fullBio"].startswith(author["shortBio"]):
        errors.append(f"author {aid}: shortBio is not the start of fullBio")
    url = author.get("linkedinUrl") or ""
    if not LINKEDIN_RE.match(url):
        errors.append(f"author {aid}: malformed LinkedIn URL {url!r}")
    if author.get("sameAs") != [url]:
        errors.append(f"author {aid}: sameAs must be exactly [linkedinUrl]")
    if author.get("authorPageUrl") != f"/authors/{author.get('slug')}":
        errors.append(f"author {aid}: authorPageUrl must be "
                      f"/authors/{author.get('slug')}")
    if author.get("profileImage") is not None:
        errors.append(f"author {aid}: profileImage must be null "
                      "(no approved photograph exists; monogram is used)")
    if not author.get("topics"):
        errors.append(f"author {aid}: missing topics")
    return errors


def validate_post(post, authors, reference, today):
    """Errors for one posts.js record (empty = OK). Dates are checked
    against the frozen reference so an original publication date can
    never be silently overwritten."""
    errors = []
    slug = post.get("slug", "?")

    def err(msg):
        errors.append(f"{slug}: {msg}")

    author_id = post.get("authorId")
    reviewer_id = post.get("reviewerId")
    if not author_id:
        err("missing authorId")
    elif author_id not in authors:
        err(f"authorId {author_id!r} not in authors.json")
    if not reviewer_id:
        err("missing reviewerId")
    elif reviewer_id not in authors:
        err(f"reviewerId {reviewer_id!r} not in authors.json")
    if author_id and reviewer_id and author_id != reviewer_id:
        err("authorId != reviewerId — only internal author review is "
            "supported; a different reviewer needs independent-review "
            "wording, which is not approved")

    pub = parse_iso(post.get("datePublished"))
    status = post.get("publicationDateStatus")
    if status == "exact_verified":
        if pub is None:
            err("publicationDateStatus exact_verified but no valid "
                "datePublished")
    elif status == "year_only_verified":
        if post.get("datePublished") is not None:
            err("publicationDateStatus year_only_verified but "
                "datePublished is set — year-only posts must not carry "
                "an exact date")
    elif status == "date_blocked":
        if post.get("datePublished") is not None:
            err("publicationDateStatus date_blocked but datePublished "
                "is set")
    elif status == "future_automated":
        if post.get("datePublished") is not None:
            err("publicationDateStatus future_automated but "
                "datePublished is set")
    else:
        err(f"unknown publicationDateStatus {status!r}")
    if pub is not None and pub > today:
        err(f"datePublished {post.get('datePublished')} is in the future")
    if status == "future_automated":
        err("publicationDateStatus future_automated — the post is a "
            "draft and must not be rendered; give it a real publication "
            "date before it ships")

    mod = parse_iso(post.get("dateModified"))
    if post.get("dateModified") is not None and mod is None:
        err(f"dateModified {post.get('dateModified')!r} is not a valid "
            "ISO date")
    if mod is not None:
        if mod > today:
            err(f"dateModified {post.get('dateModified')} is in the future")
        if pub is not None and mod < pub:
            err(f"dateModified {post.get('dateModified')} is earlier than "
                "datePublished")

    rev = parse_iso(post.get("dateReviewed"))
    if post.get("dateReviewed") is None or rev is None:
        err("missing or invalid dateReviewed")
    else:
        if rev > today:
            err(f"dateReviewed {post.get('dateReviewed')} is in the future")
        if pub is not None and rev < pub:
            err(f"dateReviewed {post.get('dateReviewed')} is earlier than "
                "datePublished")

    if post.get("reviewType") != "internal_author_review":
        err(f"reviewType must be internal_author_review, got "
            f"{post.get('reviewType')!r}")
    if post.get("reviewDisclosure") != REVIEW_DISCLOSURE:
        err("reviewDisclosure differs from the canonical disclosure")

    if reference is not None:
        ref = reference.get(slug)
        if ref is None:
            err("no entry in author_dates_reference.json")
        else:
            if post.get("datePublished") != ref.get("datePublished"):
                err(f"datePublished {post.get('datePublished')!r} != frozen "
                    f"reference {ref.get('datePublished')!r} — original "
                    "publication dates must never be overwritten")
            if post.get("dateModified") != ref.get("dateModified"):
                err(f"dateModified {post.get('dateModified')!r} != frozen "
                    f"reference {ref.get('dateModified')!r}")
            if post.get("publicationDateStatus") != \
                    ref.get("publicationDateStatus"):
                err("publicationDateStatus differs from the frozen "
                    "reference — a year-only post must never be silently "
                    "given an exact date")

    # Banned wording: scoped to the article's own metadata (title +
    # excerpt), not the body — the body is topical content that may
    # legitimately discuss independent review as a concept (e.g. code
    # review). Review claims about the article itself only ever appear
    # in the generator-controlled byline / author card / review strip,
    # which the gate scans separately.
    hay = " ".join(str(post.get(f) or "") for f in ("title", "excerpt"))
    low = hay.lower()
    for phrase in BANNED_REVIEW_WORDING:
        if phrase in low:
            err(f"banned review wording in article metadata: {phrase!r}")
    return errors
