-- Part 1, step 2: close the open door.
-- Restrict existing private tables to ns_private.admins.
--
-- BEFORE RUNNING: make sure every website admin is listed in
-- ns_private.admins (INSTALL.md step 3), and save the current policies
-- with the query in INSTALL.md. This file drops the existing policies on
-- the tables below and recreates only the ones listed here. It does not
-- delete or change any rows.
--
-- Tables and why:
--   ns_leads, ns_students, ns_blog_drafts, ns_job_flags, ns_site_edits
--     Private admin-panel data. Any signed-in user could read/write them
--     under "authenticated using (true)" style policies. Admin-only now.
--   ns_payments, ns_payment_events
--     Repo policy was select to authenticated using (true): any signed-in
--     user could read payments. Admin read only now. Writes stay
--     service-role only (Edge Functions), exactly as before.
--   ns_job_alerts
--     Repo policy: anon insert (public signup, kept) + authenticated
--     select using (true). Read becomes admin-only; signup unchanged.
--   ns_placements
--     Published cards must stay public (placements-strip.js reads them
--     with the anon key). Public read of published rows kept, limited to
--     the public columns; all writes and unpublished rows admin-only.
-- Tables that do not exist in this project are skipped.

do $$
declare
  t text;
  p record;
  private_tables text[] := array[
    'ns_leads','ns_students','ns_blog_drafts','ns_job_flags','ns_site_edits',
    'ns_payments','ns_payment_events','ns_job_alerts','ns_placements'];
begin
  foreach t in array private_tables loop
    if to_regclass('public.' || t) is null then
      raise notice 'skip %, table not found', t;
      continue;
    end if;
    execute format('alter table public.%I enable row level security', t);
    for p in
      select policyname from pg_policies
      where schemaname = 'public' and tablename = t
    loop
      execute format('drop policy %I on public.%I', p.policyname, t);
    end loop;
  end loop;
end $$;

-- Admin-panel private tables: admins only, all actions.
do $$
declare t text;
begin
  foreach t in array array['ns_leads','ns_students','ns_blog_drafts','ns_job_flags','ns_site_edits'] loop
    if to_regclass('public.' || t) is null then continue; end if;
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format(
      'create policy %I on public.%I for all to authenticated '
      'using (ns_private.is_admin()) with check (ns_private.is_admin())',
      t || '_admin_only', t);
  end loop;
end $$;

-- Payments: admin read only; service role writes (unchanged).
do $$
declare t text;
begin
  foreach t in array array['ns_payments','ns_payment_events'] loop
    if to_regclass('public.' || t) is null then continue; end if;
    execute format('revoke all on public.%I from anon, authenticated', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format(
      'create policy %I on public.%I for select to authenticated '
      'using (ns_private.is_admin())', t || '_admin_read', t);
  end loop;
end $$;

-- Job alerts: public signup insert kept exactly; reading admin-only.
do $$
begin
  if to_regclass('public.ns_job_alerts') is not null then
    revoke all on public.ns_job_alerts from anon, authenticated;
    grant insert on public.ns_job_alerts to anon;
    grant select, update, delete on public.ns_job_alerts to authenticated;
    create policy "ns_job_alerts_public_signup" on public.ns_job_alerts
      for insert to anon with check (consent = true);
    create policy "ns_job_alerts_admin_read" on public.ns_job_alerts
      for select to authenticated using (ns_private.is_admin());
    create policy "ns_job_alerts_admin_write" on public.ns_job_alerts
      for update to authenticated
      using (ns_private.is_admin()) with check (ns_private.is_admin());
    create policy "ns_job_alerts_admin_delete" on public.ns_job_alerts
      for delete to authenticated using (ns_private.is_admin());
  end if;
end $$;

-- Placements: published rows public (public columns only), rest admin-only.
do $$
begin
  if to_regclass('public.ns_placements') is not null then
    revoke all on public.ns_placements from anon, authenticated;
    -- Columns placements-strip.js reads. company/company_logo stay private;
    -- the public generated columns company_public/company_logo_public are used.
    grant select (id, name, photo_url, track, course, placed_text, jump_text,
      before_text, after_text, quote, company_public, company_logo_public,
      linkedin_url, sort_order, published, created_at)
      on public.ns_placements to anon, authenticated;
    grant select, insert, update, delete on public.ns_placements to authenticated;
    create policy "ns_placements_public_read" on public.ns_placements
      for select to anon, authenticated using (published = true);
    create policy "ns_placements_admin_all" on public.ns_placements
      for all to authenticated
      using (ns_private.is_admin()) with check (ns_private.is_admin());
  end if;
end $$;
