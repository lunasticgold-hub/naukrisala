#!/usr/bin/env python3
"""Fixture tests for tools/indexing_api.py (no network, no credentials)."""
import importlib.util
import os
import sys

spec = importlib.util.spec_from_file_location(
    "indexing_api", os.path.join(os.path.dirname(__file__), "indexing_api.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

manifest = {"pages": [
    {"type": "job", "url": "/jobs/aml-analyst-acme-pune-1", "lastmod": "2026-12-15"},
    {"type": "city", "url": "/jobs/aml-kyc/pune", "lastmod": "2026-12-15"},
    {"type": "job", "url": "/jobs/kyc-analyst-beta-mumbai-2", "lastmod": "2026-12-10"},
]}
removed = {"removed": [{"url": "/jobs/old-role-gamma-delhi-3"},
                       {"url": "/blog/not-a-job"}]}
state = {"submitted": {
    "https://naukrisala.in/jobs/kyc-analyst-beta-mumbai-2":
        {"type": "URL_UPDATED", "date": "2026-12-11", "lastmod": "2026-12-10"}},
    "daily": {}, "log": []}

queue = mod.build_queue(manifest, removed, state)
urls = [(q["type"], q["url"]) for q in queue]
assert urls == [
    ("URL_UPDATED", "https://naukrisala.in/jobs/aml-analyst-acme-pune-1"),
    ("URL_DELETED", "https://naukrisala.in/jobs/old-role-gamma-delhi-3"),
], urls
assert mod.is_job_url("https://naukrisala.in/jobs/x-1")
assert not mod.is_job_url("https://naukrisala.in/jobs/aml-kyc/pune")
assert not mod.is_job_url("https://naukrisala.in/blog/x")
assert not mod.is_job_url("https://naukrisala.in/jobs")
try:
    mod.publish("token", "https://naukrisala.in/blog/x", "URL_UPDATED")
    raise AssertionError("non-job URL was not refused")
except ValueError:
    pass
print("test_indexing_api: PASS")
