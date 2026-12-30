# Install Part 1: Website Publisher API

For a non-technical person. Follow the steps in order. Nothing goes live
for blogs or placements: both switches start OFF. Cost stays ₹0.

You need: access to the website Supabase project and the website GitHub
repository. Do not share any key or password in chat, WhatsApp or email.

## 1. Which Supabase project

Use the **website** Supabase project (the one the site already uses,
project ref `ccibsfsnnyqdazomwrbw`). Not the CRM project.

## 2. Save the current policies (safety copy)

1. Open Supabase → your website project → **SQL Editor**.
2. Run this and save the result in a private note:

```sql
select schemaname, tablename, policyname, roles, cmd, qual, with_check
from pg_policies where schemaname = 'public' order by tablename, policyname;
```

## 3. Make sure admins are listed

1. In the SQL Editor, check who is an admin:

```sql
select * from ns_private.admins;
```

2. If the table is missing or your admin email/user id is not there, first
   run step 4's first SQL file, then add yourself (use your real admin
   login email; find the user id in Authentication → Users):

```sql
insert into ns_private.admins (user_id, email)
values ('PASTE-USER-ID-HERE', 'PASTE-ADMIN-EMAIL-HERE')
on conflict do nothing;
```

3. Also turn OFF public sign-up: Authentication → Providers → Email →
   turn off "Allow new users to sign up". Admins are invited only.

## 4. Run the SQL files, in this order

In the SQL Editor, paste and run each file fully, one at a time:

1. `supabase/migrations/20261226000100_publisher_api.sql`
   Creates `ns_api_keys`, `ns_publish_items`, `ns_publish_log`, all locked
   to admins only. No public access.
2. `supabase/migrations/20261226000200_restrict_private_tables.sql`
   Limits existing private tables (leads, students, drafts, payments,
   job alerts reading, placements writing) to admins. Public job-alert
   signup, payments and published placement cards keep working.

If a file shows an error, stop and note the exact message. Do not run the
next step.

## 5. Deploy the Edge Function

Option A, Supabase dashboard: Edge Functions → Deploy a new function →
name it exactly `publisher` → paste `supabase/functions/publisher/index.ts`
and add `supabase/functions/_shared/publisher-core.ts` as a shared file.

Option B, Supabase CLI from the website repository folder:

```bash
supabase link --project-ref ccibsfsnnyqdazomwrbw
supabase functions deploy publisher --no-verify-jwt
```

**Important setting:** this function checks the publisher API key itself,
so Supabase's built-in login (JWT) check must be OFF for this function
only. That is what `--no-verify-jwt` does, and `supabase/config.toml` in
this ZIP records the same setting (`verify_jwt = false`). In the
dashboard: Edge Functions → publisher → Settings → turn OFF
"Verify JWT". Without this, every CRM/builder call is rejected before
the function runs. This does not make the API public: no key, no access.

## 6. Setting names (names only, never share values)

Edge Functions → Secrets. `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`
already exist in every Supabase project; do not change them. Add only if
you want to change behaviour:

- `NS_BLOG_PUBLISHING_ENABLED` — leave unset or `false` (OFF) for now.
- `NS_PLACEMENT_PUBLISHING_ENABLED` — leave unset or `false` (OFF) for now.
- `NS_POSTS_JS_URL` — optional, defaults to the live posts.js.
- `NS_APPROVED_COURSE_FACTS_JSON` — optional approved course facts for
  `/context`, as JSON. Leave unset until facts are approved.

Later parts use these names in other places (not now): `NS_PUBLISHER_URL`
and `NS_PUBLISHER_KEY` in Vercel, `NS_BUILDER_KEY` in GitHub Actions
secrets. You will paste key values there yourself in Parts 2 and 5.

## 7. Update the admin panel files

Replace `admin.html` and `admin.js` in the website repository with the
versions in this ZIP (same folders), commit and push. Wait for GitHub
Pages to update, then open the admin panel and log in. A new
**API keys** tab appears. Nothing else in the panel changes.

## 8. Create and manage API keys

1. Admin panel → **API keys** → choose type: CRM key (`nspub_`) or blog
   builder key (`nsbld_`) → add a label → **Create key**.
2. The full key shows **once**. Copy it straight into Vercel
   (`NS_PUBLISHER_KEY`) or GitHub secrets (`NS_BUILDER_KEY`) yourself.
3. Afterwards you see only its last four characters, expiry (90 days),
   last used date, and a **Cancel key** button. Cancel stops it at once.
4. Only a SHA-256 hash is stored. Nobody can read the key back.

## 9. Test safely (switches still OFF)

With a test CRM key, from a terminal (replace the key; never share it):

```bash
curl -H "Authorization: Bearer PASTE-KEY-HERE" \
  https://ccibsfsnnyqdazomwrbw.supabase.co/functions/v1/publisher/health
```

Expect `status: ok`, both switches `false`, and remaining limits.
Then check: a wrong key is refused; the builder key cannot open
`/context`; `/leads` is refused; sending a blog is refused with
"switched off". Log in to the admin panel as a non-admin test user and
confirm leads and payments cannot be read. Confirm the public site,
job-alert signup, checkout and placement cards still work.

## 10. Stop here

Part 1 is installed and switched off. Do not turn the switches on until
Parts 2 to 5 are installed and Abhigyan approves.
