-- Web Push subscriptions for incoming community-call alerts.
-- The Flask backend uses the Supabase service-role key; do not expose this table to anon/authenticated clients.
create table if not exists public.community_push_subscriptions (
  id text primary key, email text not null, endpoint text not null unique,
  p256dh text not null, auth text not null, created_ts bigint not null, updated_ts bigint not null
);
create index if not exists community_push_subscriptions_email_idx on public.community_push_subscriptions (email);
alter table public.community_push_subscriptions enable row level security;
