-- Freelance service checkout and DGS website-order workflow.
-- Safe to run after 202611140001_freelance_workflows.sql.

alter table public.freelance_service_payments
    add column if not exists related_order_id uuid,
    add column if not exists metadata jsonb not null default '{}'::jsonb;

create table if not exists public.dgs_website_orders (
    id uuid primary key default gen_random_uuid(),
    customer_email text not null,
    service_type text not null check (service_type in (
        'Business website','Portfolio website','E-commerce website',
        'Website redesign','Landing page','Custom web application','Other'
    )),
    brief text not null,
    quote_amount numeric(12,2) check (quote_amount is null or quote_amount > 0),
    currency text not null default 'KES' check (currency in ('KES','USD')),
    status text not null default 'quote_requested' check (status in (
        'quote_requested','quoted','payment_pending','paid','in_progress','completed','cancelled'
    )),
    quoted_by text,
    quoted_at timestamptz,
    paid_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'freelance_service_payments_related_order_id_fkey'
    ) then
        alter table public.freelance_service_payments
            add constraint freelance_service_payments_related_order_id_fkey
            foreign key (related_order_id) references public.dgs_website_orders(id) on delete set null;
    end if;
end $$;

create index if not exists freelance_service_payments_reference_idx
    on public.freelance_service_payments(provider_reference);
create index if not exists freelance_service_payments_job_type_idx
    on public.freelance_service_payments(related_job_id, payment_type, status);
create index if not exists freelance_service_payments_order_idx
    on public.freelance_service_payments(related_order_id, status);
create index if not exists dgs_website_orders_customer_idx
    on public.dgs_website_orders(customer_email, created_at desc);
create index if not exists dgs_website_orders_status_idx
    on public.dgs_website_orders(status, created_at desc);

alter table public.dgs_website_orders enable row level security;
