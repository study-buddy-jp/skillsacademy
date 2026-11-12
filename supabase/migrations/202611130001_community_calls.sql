-- Skills Academy in-app voice/video call signaling.
-- The Flask backend accesses this table with the Supabase service-role key.
-- Never expose the service-role key or LiveKit API secret in the browser.
create table if not exists public.community_calls (
    id text primary key,
    caller_email text not null,
    recipient_email text not null,
    room_name text not null unique,
    call_type text not null check (call_type in ('voice', 'video')),
    status text not null check (status in ('ringing', 'accepted', 'declined', 'cancelled', 'ended', 'missed')),
    created_ts bigint not null,
    updated_ts bigint not null,
    answered_ts bigint,
    ended_ts bigint,
    constraint community_calls_different_members check (caller_email <> recipient_email)
);

create index if not exists community_calls_caller_active_idx
    on public.community_calls (caller_email, status, created_ts desc);
create index if not exists community_calls_recipient_active_idx
    on public.community_calls (recipient_email, status, created_ts desc);

alter table public.community_calls enable row level security;

-- No direct client policies are created. Only the trusted backend service-role
-- connection should read or write call invitations and room metadata.
