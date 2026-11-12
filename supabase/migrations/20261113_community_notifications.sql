-- Skills Academy community notifications
-- Run once in Supabase SQL Editor before deploying the matching backend.
create table if not exists public.community_notifications (
    id text primary key,
    recipient_email text not null,
    actor_email text,
    kind text not null check (kind in ('like', 'comment', 'call')),
    message text not null,
    post_id text,
    call_id text,
    created_ts bigint not null,
    read_ts bigint
);
create index if not exists community_notifications_recipient_created_idx
    on public.community_notifications (recipient_email, created_ts desc);
create index if not exists community_notifications_unread_idx
    on public.community_notifications (recipient_email, read_ts)
    where read_ts is null;
alter table public.community_notifications enable row level security;
