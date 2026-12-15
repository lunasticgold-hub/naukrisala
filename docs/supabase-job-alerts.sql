-- NaukriSala job alerts (SEO Phase 9). Run once in the NaukriSala Supabase
-- project SQL editor. Public form can INSERT only; reading requires login.
create table if not exists public.ns_job_alerts (
  id bigint generated always as identity primary key,
  name text not null check (char_length(name) between 2 and 80),
  whatsapp text not null check (whatsapp ~ '^[6-9][0-9]{9}$'),
  track text not null check (track in (
    'aml-kyc','data-science-ai','data-analyst','power-bi','python-fullstack',
    'java-fullstack','web-dev','dotnet','servicenow','workday','sap-fico',
    'dbi','ib-operations','qa-testing','stom','android','general')),
  consent boolean not null check (consent = true),
  source text,
  created_at timestamptz not null default now()
);
alter table public.ns_job_alerts enable row level security;
drop policy if exists "anon can sign up" on public.ns_job_alerts;
create policy "anon can sign up" on public.ns_job_alerts
  for insert to anon with check (consent = true);
drop policy if exists "authenticated can read" on public.ns_job_alerts;
create policy "authenticated can read" on public.ns_job_alerts
  for select to authenticated using (true);
