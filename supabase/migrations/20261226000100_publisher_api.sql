-- NaukriSala Website Publisher API (Part 1) — new tables only.
-- Run in the WEBSITE Supabase project (ccibsfsnnyqdazomwrbw), SQL editor.
-- Safe to re-run. Creates no public access. Feature switches live in the
-- Edge Function settings and start OFF (see INSTALL.md).

create extension if not exists pgcrypto;
create schema if not exists ns_private;

-- Admin list. Created only if missing; if it already exists this adds the
-- two columns the check below can use, without touching existing rows.
create table if not exists ns_private.admins (
  user_id uuid primary key,
  email text unique,
  created_at timestamptz not null default now()
);
alter table ns_private.admins add column if not exists user_id uuid;
alter table ns_private.admins add column if not exists email text;
alter table ns_private.admins enable row level security;
revoke all on ns_private.admins from anon, authenticated;

-- True only for a signed-in user listed in ns_private.admins (by user id
-- or by email, whichever the existing table uses).
create or replace function ns_private.is_admin()
returns boolean
language plpgsql
security definer
set search_path = ''
stable
as $$
declare
  has_user_id boolean;
  has_email boolean;
  ok boolean := false;
begin
  if auth.uid() is null then return false; end if;
  select exists (select 1 from information_schema.columns
    where table_schema = 'ns_private' and table_name = 'admins' and column_name = 'user_id'),
         exists (select 1 from information_schema.columns
    where table_schema = 'ns_private' and table_name = 'admins' and column_name = 'email')
    into has_user_id, has_email;
  if has_user_id then
    execute 'select exists (select 1 from ns_private.admins where user_id = $1)'
      into ok using auth.uid();
    if ok then return true; end if;
  end if;
  if has_email then
    execute 'select exists (select 1 from ns_private.admins where lower(email) = lower($1))'
      into ok using coalesce(auth.jwt() ->> 'email', '');
    if ok then return true; end if;
  end if;
  return false;
end;
$$;
revoke all on function ns_private.is_admin() from public, anon;
grant execute on function ns_private.is_admin() to authenticated, service_role;

-- API keys: hash only, never the key itself.
create table if not exists public.ns_api_keys (
  id uuid primary key default gen_random_uuid(),
  key_type text not null check (key_type in ('crm', 'builder')),
  label text,
  key_hash text not null unique check (key_hash ~ '^[0-9a-f]{64}$'),
  last_four text not null check (char_length(last_four) = 4),
  expires_at timestamptz not null default (now() + interval '90 days'),
  cancelled_at timestamptz,
  last_used_at timestamptz,
  rate_limit_per_minute integer not null default 60 check (rate_limit_per_minute > 0),
  daily_limit integer not null default 1000 check (daily_limit > 0),
  created_by uuid,
  created_at timestamptz not null default now()
);

-- One row per published/attempted item. request_id is unique, so a retry
-- can never publish twice; the stored response is returned instead.
create table if not exists public.ns_publish_items (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null unique,
  crm_item_id text,
  item_type text not null check (item_type in ('blog', 'placement', 'media')),
  api_key_id uuid not null references public.ns_api_keys(id),
  status text not null check (status in
    ('approved', 'building', 'live', 'failed', 'refused', 'unpublished', 'uploaded')),
  payload jsonb not null default '{}'::jsonb,
  response jsonb,
  live_url text,
  external_id text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unpublished_at timestamptz
);
create index if not exists ns_publish_items_key_idx on public.ns_publish_items (api_key_id);
create index if not exists ns_publish_items_status_idx on public.ns_publish_items (item_type, status, created_at);

-- Audit log. Never stores keys, Authorization headers or review text.
create table if not exists public.ns_publish_log (
  id bigint generated always as identity primary key,
  request_id uuid unique,
  api_key_id uuid references public.ns_api_keys(id),
  item_id uuid references public.ns_publish_items(id),
  action text not null,
  result text not null check (result in ('ok', 'refused', 'error', 'duplicate')),
  reasons jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists ns_publish_log_key_time_idx
  on public.ns_publish_log (api_key_id, created_at desc);

alter table public.ns_api_keys enable row level security;
alter table public.ns_publish_items enable row level security;
alter table public.ns_publish_log enable row level security;

revoke all on public.ns_api_keys, public.ns_publish_items, public.ns_publish_log
  from anon, authenticated;
grant select, insert, update, delete
  on public.ns_api_keys, public.ns_publish_items, public.ns_publish_log
  to authenticated;
grant all on public.ns_api_keys, public.ns_publish_items, public.ns_publish_log
  to service_role;
grant usage, select on sequence public.ns_publish_log_id_seq to authenticated, service_role;

drop policy if exists "ns_api_keys_admin_only" on public.ns_api_keys;
create policy "ns_api_keys_admin_only" on public.ns_api_keys
  for all to authenticated
  using (ns_private.is_admin()) with check (ns_private.is_admin());

drop policy if exists "ns_publish_items_admin_only" on public.ns_publish_items;
create policy "ns_publish_items_admin_only" on public.ns_publish_items
  for all to authenticated
  using (ns_private.is_admin()) with check (ns_private.is_admin());

drop policy if exists "ns_publish_log_admin_only" on public.ns_publish_log;
create policy "ns_publish_log_admin_only" on public.ns_publish_log
  for all to authenticated
  using (ns_private.is_admin()) with check (ns_private.is_admin());
