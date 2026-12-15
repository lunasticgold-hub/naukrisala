# Phase 9: job alerts activation (owner steps)

Built on the branch: signup form (name, WhatsApp number, track, consent) on
the jobs board and every generated job/city page, via job-alerts.js.
It is NOT collecting data yet. Until the backend is configured, the form
says so honestly and offers a WhatsApp link instead of faking success.

To switch it on:
1. Supabase dashboard, NaukriSala project, SQL editor: run
   docs/supabase-job-alerts.sql (creates ns_job_alerts, insert-only for the
   public, read only when logged in).
2. Project Settings, API: copy the project URL and the anon public key.
3. Put both into job-alerts-config.js (supabaseUrl, supabaseAnonKey).
   The anon key is safe to ship in the browser; RLS blocks reads.
4. Deploy, submit a test signup, and confirm the row appears in
   Table Editor, ns_job_alerts.
5. Sending alerts is a separate step: export new rows and message them from
   the NaukriSala WhatsApp number, or wire a WhatsApp API sender later.
   Honour STOP replies by deleting or flagging the row.

Telegram: no channel URL was given, so no Telegram link was added. Share the
URL and it goes in the footer next to the WhatsApp contact.

## Daily sender (built 2026-12-16)
`tools/send_job_alerts.py` runs daily after the jobs refresh. It matches
signups to new jobs by track, dedupes via `ns_job_alert_sends`, caps at
50 people/day, 5 jobs/person. Without WhatsApp Cloud API credentials it
prints a manual digest with wa.me tap-to-send links. Add
`WHATSAPP_TOKEN`, `PHONE_NUMBER_ID` and `JOB_ALERT_TEMPLATE` (approved
template, body: "Hi {{1}}, new {{2}} openings on NaukriSala: {{3}}
Reply STOP to stop alerts.") to `~/.config/naukrisala/secrets.env` and
it sends automatically via Meta's official Cloud API. Opt-outs:
set `opted_out=true` on the signup row.
