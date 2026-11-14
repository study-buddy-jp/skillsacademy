-- Third-party commodity marketplace.
-- Customer commodity payments go directly to each seller. Skills Academy stores
-- order/referral evidence and records seller confirmation plus admin verification.
-- Promoter commissions are ledger entries only; no automated payout or escrow.

create extension if not exists pgcrypto;

create table if not exists public.marketplace_listings (
    id uuid primary key default gen_random_uuid(),
    seller_email text not null,
    seller_name text not null,
    title text not null,
    description text not null,
    price_kes numeric(12,2) not null check (price_kes > 0),
    payment_method text not null check (payment_method in (
        'mpesa_paybill','mpesa_till','mpesa_phone','bank_transfer',
        'website_checkout','whatsapp','other'
    )),
    payment_instructions text not null,
    external_url text not null default '',
    listing_fee_amount numeric(12,2) not null check (listing_fee_amount >= 0),
    listing_fee_listing_component numeric(12,2) not null default 0,
    listing_fee_promotion_component numeric(12,2) not null default 0,
    listing_fee_status text not null default 'pending'
        check (listing_fee_status in ('pending','paid','refunded')),
    listing_fee_reference text,
    listing_fee_paid_at timestamptz,
    status text not null default 'fee_pending'
        check (status in ('fee_pending','active','paused','rejected')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.marketplace_referral_links (
    id uuid primary key default gen_random_uuid(),
    listing_id uuid not null references public.marketplace_listings(id) on delete cascade,
    promoter_email text not null,
    referral_code text not null unique,
    click_count integer not null default 0 check (click_count >= 0),
    status text not null default 'active' check (status in ('active','disabled')),
    created_at timestamptz not null default now(),
    unique(listing_id, promoter_email)
);

create table if not exists public.marketplace_orders (
    id uuid primary key default gen_random_uuid(),
    order_reference text not null unique,
    listing_id uuid not null references public.marketplace_listings(id) on delete restrict,
    seller_email text not null,
    customer_email text not null,
    buyer_phone text not null default '',
    promoter_email text,
    referral_code text,
    amount_kes numeric(12,2) not null check (amount_kes > 0),
    status text not null default 'awaiting_payment'
        check (status in ('awaiting_payment','seller_confirmed','verified','rejected','cancelled')),
    seller_transaction_reference text,
    seller_confirmed_at timestamptz,
    verified_by text,
    verified_at timestamptz,
    created_at timestamptz not null default now()
);

create table if not exists public.marketplace_commissions (
    id uuid primary key default gen_random_uuid(),
    order_id uuid not null unique references public.marketplace_orders(id) on delete restrict,
    listing_id uuid not null references public.marketplace_listings(id) on delete restrict,
    promoter_email text not null,
    sale_amount_kes numeric(12,2) not null check (sale_amount_kes > 0),
    commission_rate numeric(5,2) not null default 2.50 check (commission_rate = 2.50),
    commission_amount_kes numeric(12,2) not null check (commission_amount_kes >= 0),
    status text not null default 'pending' check (status in ('pending','paid','reversed')),
    payment_reference text,
    paid_by text,
    paid_at timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists marketplace_listings_status_created_idx
    on public.marketplace_listings(status, created_at desc);
create index if not exists marketplace_listings_seller_idx
    on public.marketplace_listings(seller_email, created_at desc);
create index if not exists marketplace_referral_links_promoter_idx
    on public.marketplace_referral_links(promoter_email, created_at desc);
create index if not exists marketplace_orders_seller_idx
    on public.marketplace_orders(seller_email, created_at desc);
create index if not exists marketplace_orders_customer_idx
    on public.marketplace_orders(customer_email, created_at desc);
create index if not exists marketplace_orders_status_idx
    on public.marketplace_orders(status, created_at desc);
create index if not exists marketplace_commissions_promoter_idx
    on public.marketplace_commissions(promoter_email, status, created_at desc);

alter table public.marketplace_listings enable row level security;
alter table public.marketplace_referral_links enable row level security;
alter table public.marketplace_orders enable row level security;
alter table public.marketplace_commissions enable row level security;
