#!/usr/bin/env python3
"""Google Indexing API submitter for NaukriSala job pages only (SEO Phase 7).

Queues new/updated job pages (URL_UPDATED) from jobs/manifest.json and
removed job pages (URL_DELETED) from jobs/removed-urls.json, respects the
daily quota, persists queue + submission log, and refuses any non-job URL
(city landing pages included: job detail pages only).

Dry-run by default: prints what would be submitted, touches no network.
Pass --execute to submit. Credentials come from the environment only:
  GOOGLE_INDEXING_SERVICE_ACCOUNT_JSON  path to the service-account key JSON
  INDEXING_API_DAILY_QUOTA              optional, default 200
  INDEXING_STATE_PATH                   optional state file location
Setup steps for the owner: docs/indexing-api-setup.md
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://naukrisala.in"
ENDPOINT = "https://indexing.googleapis.com/v3/urlNotifications:publish"
SCOPE = "https://www.googleapis.com/auth/indexing"


def is_job_url(url):
    return (url.startswith(SITE + "/jobs/")
            and not url.startswith(SITE + "/jobs/aml-kyc/")
            and url != SITE + "/jobs")


def load_state(path):
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    return {"submitted": {}, "daily": {}, "log": []}


def build_queue(manifest, removed, state):
    queue = []
    for entry in manifest.get("pages", []):
        if entry.get("type") != "job":
            continue
        url = SITE + entry["url"]
        if not is_job_url(url):
            continue
        prev = state["submitted"].get(url)
        if prev and prev.get("type") == "URL_UPDATED" \
                and prev.get("lastmod", "") >= entry.get("lastmod", ""):
            continue
        queue.append({"url": url, "type": "URL_UPDATED",
                      "lastmod": entry.get("lastmod", "")})
    for entry in removed.get("removed", []):
        url = SITE + entry["url"]
        if not is_job_url(url):
            continue
        prev = state["submitted"].get(url)
        if prev and prev.get("type") == "URL_DELETED":
            continue
        queue.append({"url": url, "type": "URL_DELETED", "lastmod": ""})
    return queue


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def access_token(key_path):
    creds = json.load(open(key_path, encoding="utf-8"))
    now = int(time.time())
    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = b64url(json.dumps({
        "iss": creds["client_email"], "scope": SCOPE,
        "aud": "https://oauth2.googleapis.com/token",
        "iat": now, "exp": now + 3600}).encode())
    signing_input = f"{header}.{claims}".encode()
    with tempfile.NamedTemporaryFile("w", delete=False) as fh:
        fh.write(creds["private_key"])
        key_file = fh.name
    os.chmod(key_file, 0o600)
    try:
        sig = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key_file],
            input=signing_input, capture_output=True, check=True).stdout
    finally:
        os.unlink(key_file)
    jwt = signing_input.decode() + "." + b64url(sig)
    body = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": jwt}).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token",
                                 data=body)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)["access_token"]


def publish(token, url, typ):
    if not is_job_url(url):
        raise ValueError(f"refusing non-job URL: {url}")
    body = json.dumps({"url": url, "type": typ}).encode()
    req = urllib.request.Request(
        ENDPOINT, data=body, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:300]
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()[:300]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute", action="store_true",
                    help="actually submit (default: dry-run, no network)")
    ap.add_argument("--manifest", default=os.path.join(ROOT, "jobs", "manifest.json"))
    ap.add_argument("--removed", default=os.path.join(ROOT, "jobs", "removed-urls.json"))
    args = ap.parse_args()

    quota = int(os.environ.get("INDEXING_API_DAILY_QUOTA", "200"))
    state_path = os.environ.get(
        "INDEXING_STATE_PATH",
        os.path.join(ROOT, "jobs", "indexing-state.json"))
    manifest = json.load(open(args.manifest, encoding="utf-8"))
    removed = {"removed": []}
    if os.path.exists(args.removed):
        removed = json.load(open(args.removed, encoding="utf-8"))
    state = load_state(state_path)
    queue = build_queue(manifest, removed, state)
    today = date.today().isoformat()
    used = state["daily"].get(today, 0)
    allowed = max(0, quota - used)
    batch, deferred = queue[:allowed], queue[allowed:]
    print(f"queued={len(queue)} quota={quota} used_today={used} "
          f"batch={len(batch)} deferred={len(deferred)}")
    for item in batch[:10]:
        print(f"  {item['type']} {item['url']}")
    if len(batch) > 10:
        print(f"  ... and {len(batch) - 10} more")
    if not args.execute:
        print("dry-run: nothing submitted. Pass --execute to submit.")
        return 0
    key_path = os.environ.get("GOOGLE_INDEXING_SERVICE_ACCOUNT_JSON")
    if not key_path or not os.path.exists(key_path):
        print("ERROR: set GOOGLE_INDEXING_SERVICE_ACCOUNT_JSON to the "
              "service-account key path. See docs/indexing-api-setup.md")
        return 2
    token = access_token(key_path)
    accepted = rejected = 0
    for item in batch:
        status, detail = publish(token, item["url"], item["type"])
        ok = status == 200
        accepted += ok
        rejected += not ok
        state["log"].append({"date": today, "url": item["url"],
                             "type": item["type"], "status": status,
                             "detail": detail})
        if ok:
            state["submitted"][item["url"]] = {
                "type": item["type"], "date": today,
                "lastmod": item["lastmod"]}
        state["daily"][today] = state["daily"].get(today, 0) + 1
    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1)
    print(f"submitted: accepted={accepted} rejected={rejected} "
          f"deferred={len(deferred)}")
    return 0 if rejected == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
