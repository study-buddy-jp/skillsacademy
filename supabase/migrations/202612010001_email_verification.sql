-- DGS email verification prerequisites.
-- Additive and safe to re-run. Existing users remain verified; new signups
-- explicitly set account_verified=false in the backend.
alter table public.users
    add column if not exists account_verified boolean not null default true;

create table if not exists public.account_verification_codes (
    id text primary key,
    email text not null,
    code_hash text not null,
    expires_ts bigint not null,
    attempts integer not null default 0,
    created_ts bigint not null
);

create index if not exists account_verification_codes_email_created_idx
    on public.account_verification_codes (email, created_ts desc);

alter table public.account_verification_codes enable row level security;

-- The Flask service accesses this table using the Supabase service-role key.
-- No client-facing policies are created.
