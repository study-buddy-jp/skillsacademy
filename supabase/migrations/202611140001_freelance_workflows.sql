-- Freelance marketplace workflow schema.
-- All work budgets and earnings are agreement records only. This migration
-- deliberately creates no escrow, deposit, payout, or withdrawal mechanism.
-- API access is server-side only; do not expose service-role credentials.

create extension if not exists pgcrypto;

create table if not exists public.freelance_profiles (
    id uuid primary key default gen_random_uuid(),
    email text not null unique,
    display_name text not null,
    headline text not null default '',
    bio text not null default '',
    skills text[] not null default '{}',
    portfolio_url text not null default '',
    country text not null default 'Kenya',
    roles text[] not null default '{}',
    profile_status text not null default 'active'
        check (profile_status in ('active','paused','suspended')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.freelance_jobs (
    id uuid primary key default gen_random_uuid(),
    client_email text not null,
    title text not null,
    description text not null,
    category text not null default 'Other',
    skills text[] not null default '{}',
    budget_amount numeric(12,2) not null check (budget_amount > 0),
    budget_currency text not null default 'KES',
    work_type text not null default 'remote'
        check (work_type in ('remote','onsite','hybrid')),
    location text not null default 'Remote',
    deadline timestamptz,
    status text not null default 'open'
        check (status in ('draft','open','in_progress','completed','cancelled','closed')),
    promotion_status text not null default 'not_promoted'
        check (promotion_status in ('not_promoted','pending_payment','promoted','expired')),
    promotion_expires_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.freelance_applications (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.freelance_jobs(id) on delete cascade,
    freelancer_email text not null,
    proposal text not null,
    proposed_amount numeric(12,2),
    currency text not null default 'KES',
    estimated_days integer,
    status text not null default 'submitted'
        check (status in ('submitted','shortlisted','accepted','rejected','withdrawn')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique(job_id, freelancer_email)
);

create table if not exists public.freelance_agreements (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null unique references public.freelance_jobs(id) on delete restrict,
    client_email text not null,
    freelancer_email text not null,
    agreed_amount numeric(12,2) not null check (agreed_amount > 0),
    currency text not null default 'KES',
    commission_rate numeric(5,2) not null default 10.00
        check (commission_rate >= 0 and commission_rate <= 100),
    commission_amount numeric(12,2) not null,
    freelancer_net_amount numeric(12,2) not null,
    scope_summary text not null,
    agreed_deadline timestamptz,
    client_confirmed_at timestamptz,
    freelancer_confirmed_at timestamptz,
    status text not null default 'awaiting_confirmation'
        check (status in ('awaiting_confirmation','active','completed','cancelled','disputed')),
    money_handling text not null default 'direct_between_parties'
        check (money_handling = 'direct_between_parties'),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.freelance_submissions (
    id uuid primary key default gen_random_uuid(),
    agreement_id uuid not null references public.freelance_agreements(id) on delete cascade,
    submitted_by text not null,
    submission_note text not null,
    deliverable_url text not null default '',
    revision_number integer not null default 0 check (revision_number >= 0),
    status text not null default 'submitted'
        check (status in ('submitted','revision_requested','approved')),
    client_feedback text not null default '',
    submitted_at timestamptz not null default now(),
    reviewed_at timestamptz
);

-- This is a non-cash record of agreed/confirmed earnings and commission.
-- It must never be described as a withdrawable balance or payment.
create table if not exists public.freelance_ledger (
    id uuid primary key default gen_random_uuid(),
    agreement_id uuid not null references public.freelance_agreements(id) on delete restrict,
    user_email text not null,
    entry_type text not null
        check (entry_type in ('agreed_gross','platform_commission','agreed_net','completion_record')),
    amount numeric(12,2) not null check (amount >= 0),
    currency text not null default 'KES',
    description text not null default '',
    recorded_at timestamptz not null default now(),
    unique(agreement_id, user_email, entry_type)
);

-- Separate actual payments: only promotion and DGS website-service orders.
create table if not exists public.freelance_service_payments (
    id uuid primary key default gen_random_uuid(),
    payer_email text not null,
    payment_type text not null
        check (payment_type in ('job_promotion','dgs_website_service')),
    related_job_id uuid references public.freelance_jobs(id) on delete set null,
    amount numeric(12,2) not null check (amount > 0),
    currency text not null default 'KES',
    provider text not null default 'paystack',
    provider_reference text unique,
    status text not null default 'pending'
        check (status in ('pending','paid','failed')),
    created_at timestamptz not null default now(),
    paid_at timestamptz
);

create index if not exists freelance_jobs_status_created_idx
    on public.freelance_jobs(status, created_at desc);
create index if not exists freelance_jobs_client_idx
    on public.freelance_jobs(client_email, created_at desc);
create index if not exists freelance_applications_freelancer_idx
    on public.freelance_applications(freelancer_email, created_at desc);
create index if not exists freelance_applications_job_idx
    on public.freelance_applications(job_id, created_at desc);
create index if not exists freelance_agreements_client_idx
    on public.freelance_agreements(client_email, created_at desc);
create index if not exists freelance_agreements_freelancer_idx
    on public.freelance_agreements(freelancer_email, created_at desc);
create index if not exists freelance_ledger_user_idx
    on public.freelance_ledger(user_email, recorded_at desc);
create index if not exists freelance_service_payments_payer_idx
    on public.freelance_service_payments(payer_email, created_at desc);

-- RLS is enabled; the Flask API performs authenticated access using the
-- server-side Supabase key. No anon/authenticated direct table access is granted.
alter table public.freelance_profiles enable row level security;
alter table public.freelance_jobs enable row level security;
alter table public.freelance_applications enable row level security;
alter table public.freelance_agreements enable row level security;
alter table public.freelance_submissions enable row level security;
alter table public.freelance_ledger enable row level security;
alter table public.freelance_service_payments enable row level security;
