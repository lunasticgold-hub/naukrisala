#!/usr/bin/env python3
"""Daily WhatsApp job-alert sender (built 2026-12-16).

Reads signups from Supabase ns_job_alerts (opted_out = false), matches
new jobs from jobs.json by track, dedupes through ns_job_alert_sends so
nobody gets the same job twice, and caps at 50 people/day.

Two modes, chosen automatically:
- Cloud API mode: when WHATSAPP_TOKEN, PHONE_NUMBER_ID and
  JOB_ALERT_TEMPLATE are present in ~/.config/naukrisala/secrets.env,
  sends an approved template message via Meta's official WhatsApp
  Cloud API. Template body must be:
    Hi {{1}}, new {{2}} openings on NaukriSala:
    {{3}}
    Reply STOP to stop alerts.
- Manual mode (no Cloud API credentials yet): prints a digest with a
  ready-to-tap wa.me link per person and records the jobs as
  channel=manual_digest so tomorrow's digest does not repeat them.
  A human taps each link and presses send in WhatsApp. No unofficial
  automation, no ban risk.

Usage: python3 tools/send_job_alerts.py [--dry-run]
--dry-run prints the digest and records nothing.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = os.path.expanduser("~/.config/naukrisala/secrets.env")
MAX_PEOPLE_PER_DAY = 50
MAX_JOBS_PER_PERSON = 5
NEW_WITHIN_DAYS = 3

TRACK_LABELS = {
    "aml-kyc": "AML & KYC Analyst", "data-science-ai": "Data Science & AI",
    "data-analyst": "Data Analyst", "power-bi": "Power BI Developer",
    "python-fullstack": "Full Stack Python", "java-fullstack": "Full Stack Java",
    "web-dev": "Web Development", "dotnet": ".NET Developer",
    "servicenow": "ServiceNow Developer", "workday": "Workday Consultant",
    "sap-fico": "SAP FICO", "dbi": "Database & BI",
    "ib-operations": "Investment Banking Operations",
    "qa-testing": "Software Testing (QA)", "stom": "STOM",
    "android": "Android Developer", "general": "General",
}


def load_secrets():
    env = {}
    if os.path.exists(SECRETS):
        for line in open(SECRETS):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if v})
    return env


def supa(env, method, path, body=None):
    url = env["SUPABASE_NS_URL"].rstrip("/") + "/rest/v1" + path
    req = urllib.request.Request(
        url, data=json.dumps(body).encode() if body is not None else None,
        method=method)
    key = env["SUPABASE_NS_SERVICE_KEY"]
    req.add_header("apikey", key)
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    req.add_header("Prefer", "return=minimal")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else None


def send_template(env, phone, name, track_label, jobs_text):
    payload = {
        "messaging_product": "whatsapp",
        "to": "91" + phone,
        "type": "template",
        "template": {
            "name": env["JOB_ALERT_TEMPLATE"],
            "language": {"code": "en"},
            "components": [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": name.split()[0]},
                    {"type": "text", "text": track_label},
                    {"type": "text", "text": jobs_text},
                ],
            }],
        },
    }
    req = urllib.request.Request(
        "https://graph.facebook.com/v21.0/%s/messages" % env["PHONE_NUMBER_ID"],
        data=json.dumps(payload).encode(), method="POST")
    req.add_header("Authorization", "Bearer " + env["WHATSAPP_TOKEN"])
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status


def main():
    dry = "--dry-run" in sys.argv
    env = load_secrets()
    cloud = all(env.get(k) for k in
                ("WHATSAPP_TOKEN", "PHONE_NUMBER_ID", "JOB_ALERT_TEMPLATE"))

    signups = supa(env, "GET",
                   "/ns_job_alerts?opted_out=eq.false&select=id,name,whatsapp,track"
                   "&order=id.asc") or []
    sent_rows = supa(env, "GET",
                     "/ns_job_alert_sends?select=alert_id,job_id") or []
    already = {(r["alert_id"], r["job_id"]) for r in sent_rows}

    with open(os.path.join(ROOT, "jobs.json")) as f:
        jobs = json.load(f)["jobs"]
    cutoff = (date.today() - timedelta(days=NEW_WITHIN_DAYS)).isoformat()
    fresh = [j for j in jobs
             if (j.get("posted_at") or "")[:10] >= cutoff]
    fresh.sort(key=lambda j: j.get("posted_at") or "", reverse=True)

    print("mode=%s signups=%d fresh_jobs=%d dry_run=%s"
          % ("cloud_api" if cloud else "manual_digest",
             len(signups), len(fresh), dry))
    people_done = 0
    for s in signups:
        if people_done >= MAX_PEOPLE_PER_DAY:
            print("daily cap %d reached, rest tomorrow" % MAX_PEOPLE_PER_DAY)
            break
        track = s["track"]
        matches = [j for j in fresh
                   if (track == "general" or j.get("course") == track)
                   and (s["id"], str(j.get("id"))) not in already
                   ][:MAX_JOBS_PER_PERSON]
        if not matches:
            print("- %s (%s): no new matching jobs" % (s["name"], track))
            continue
        label = TRACK_LABELS.get(track, track)
        lines = []
        for j in matches:
            where = j.get("city") or j.get("location") or "India"
            lines.append("- %s at %s (%s)\n  %s" % (
                j.get("title", "").strip(), j.get("company", "").strip(),
                where, j.get("direct_url") or j.get("url") or ""))
        jobs_text = "\n".join(lines)
        message = ("Hi %s, new %s openings on NaukriSala:\n%s\n"
                   "More on naukrisala.in/jobs. Reply STOP to stop alerts."
                   % (s["name"].split()[0], label, jobs_text))
        channel = "cloud_api" if cloud else "manual_digest"
        if cloud and not dry:
            try:
                status = send_template(env, s["whatsapp"], s["name"],
                                       label, jobs_text)
                print("- %s (%s): sent via Cloud API, %d jobs, http %s"
                      % (s["name"], track, len(matches), status))
            except urllib.error.HTTPError as e:
                print("- %s (%s): Cloud API error http %s, not recorded"
                      % (s["name"], track, e.code))
                continue
            time.sleep(12)  # stay under 5 messages/minute
        else:
            link = "https://wa.me/91%s?text=%s" % (
                s["whatsapp"], urllib.parse.quote(message))
            print("- %s (%s): %d jobs\n  tap to send: %s"
                  % (s["name"], track, len(matches), link))
        if not dry:
            supa(env, "POST", "/ns_job_alert_sends",
                 [{"alert_id": s["id"], "job_id": str(j.get("id")),
                   "channel": channel} for j in matches])
        people_done += 1
    print("people_alerted=%d" % people_done)


if __name__ == "__main__":
    main()
