-- Skills Academy social community schema.
-- Run this complete script once in the Supabase SQL Editor.
create table if not exists public.community_profiles (
    email text primary key,
    username text not null unique check (username ~ '^[a-z0-9_]{3,24}$'),
    display_name text not null default '',
    bio text not null default '',
    location text not null default '',
    website text not null default '',
    skills text not null default '',
    is_private boolean not null default false,
    updated_ts bigint not null
);

create table if not exists public.community_posts (
    id text primary key,
    email text not null,
    name text not null,
    post_type text not null check (post_type in ('offer', 'need', 'general', 'showcase')),
    text text not null check (char_length(text) between 3 and 2000),
    price text not null default '',
    skill text not null default '',
    show_wa boolean not null default false,
    whatsapp text not null default '',
    created_ts bigint not null
);
-- Upgrade installations that ran the earlier community schema.
alter table public.community_posts drop constraint if exists community_posts_post_type_check;
alter table public.community_posts add constraint community_posts_post_type_check
    check (post_type in ('offer', 'need', 'general', 'showcase'));

create index if not exists community_posts_created_ts_idx on public.community_posts (created_ts desc);
create index if not exists community_posts_email_created_idx on public.community_posts (email, created_ts desc);

create table if not exists public.community_likes (
    id text primary key,
    post_id text not null references public.community_posts(id) on delete cascade,
    email text not null,
    created_ts bigint not null,
    constraint community_likes_post_email_unique unique (post_id, email)
);
create index if not exists community_likes_post_id_idx on public.community_likes (post_id);

create table if not exists public.community_comments (
    id text primary key,
    post_id text not null references public.community_posts(id) on delete cascade,
    email text not null,
    name text not null,
    text text not null check (char_length(text) between 1 and 1000),
    created_ts bigint not null
);
create index if not exists community_comments_post_created_idx on public.community_comments (post_id, created_ts);

create table if not exists public.community_saves (
    id text primary key,
    post_id text not null references public.community_posts(id) on delete cascade,
    email text not null,
    created_ts bigint not null,
    constraint community_saves_post_email_unique unique (post_id, email)
);
create index if not exists community_saves_email_idx on public.community_saves (email);

alter table public.community_profiles enable row level security;
alter table public.community_posts enable row level security;
alter table public.community_likes enable row level security;
alter table public.community_comments enable row level security;
alter table public.community_saves enable row level security;

-- Social interactions: real follow relationships and private direct messages.
create table if not exists public.community_follows (
    follower_email text not null,
    following_email text not null,
    created_ts bigint not null,
    constraint community_follows_pk primary key (follower_email, following_email),
    constraint community_follows_not_self check (follower_email <> following_email)
);
create index if not exists community_follows_following_idx
    on public.community_follows (following_email, created_ts desc);
create index if not exists community_follows_follower_idx
    on public.community_follows (follower_email, created_ts desc);

create table if not exists public.community_messages (
    id text primary key,
    sender_email text not null,
    recipient_email text not null,
    text text not null check (char_length(text) between 1 and 4000),
    created_ts bigint not null,
    read_ts bigint,
    constraint community_messages_not_self check (sender_email <> recipient_email)
);
create index if not exists community_messages_sender_idx
    on public.community_messages (sender_email, created_ts desc);
create index if not exists community_messages_recipient_idx
    on public.community_messages (recipient_email, created_ts desc);

alter table public.community_follows enable row level security;
alter table public.community_messages enable row level security;


-- Media attachments for profile avatars and community photo/video posts.
alter table public.community_profiles add column if not exists avatar_url text not null default '';
alter table public.community_posts add column if not exists media_url text not null default '';
alter table public.community_posts add column if not exists media_type text not null default '';
alter table public.community_posts drop constraint if exists community_posts_text_check;
alter table public.community_posts add constraint community_posts_text_check
    check ((char_length(text) between 3 and 2000) or (char_length(text) = 0 and media_url <> ''));
alter table public.community_posts drop constraint if exists community_posts_media_type_check;
alter table public.community_posts add constraint community_posts_media_type_check
    check (media_type in ('', 'image', 'video'));

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('community-media', 'community-media', true, 26214400,
        array['image/jpeg','image/png','image/webp','video/mp4','video/webm','video/quicktime'])
on conflict (id) do update set public = excluded.public,
    file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;


-- Friend requests and mutual friendships.
CREATE TABLE IF NOT EXISTS public.community_follow_requests (
    id TEXT PRIMARY KEY,
    sender_email TEXT NOT NULL,
    recipient_email TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined')),
    created_ts BIGINT NOT NULL,
    responded_ts BIGINT,
    CONSTRAINT community_follow_requests_not_self
        CHECK (sender_email <> recipient_email)
);

CREATE INDEX IF NOT EXISTS community_follow_requests_recipient_status_idx
    ON public.community_follow_requests (recipient_email, status, created_ts DESC);

CREATE UNIQUE INDEX IF NOT EXISTS community_follow_requests_one_pending_idx
    ON public.community_follow_requests (sender_email, recipient_email)
    WHERE status = 'pending';

ALTER TABLE public.community_follow_requests ENABLE ROW LEVEL SECURITY;


-- Independent one-way follows; never mixed with mutual friend relationships.
CREATE TABLE IF NOT EXISTS public.community_user_follows (
    follower_email TEXT NOT NULL,
    following_email TEXT NOT NULL,
    created_ts BIGINT NOT NULL,
    CONSTRAINT community_user_follows_pk PRIMARY KEY (follower_email, following_email),
    CONSTRAINT community_user_follows_not_self CHECK (follower_email <> following_email)
);
CREATE INDEX IF NOT EXISTS community_user_follows_following_idx ON public.community_user_follows (following_email, created_ts DESC);
CREATE INDEX IF NOT EXISTS community_user_follows_follower_idx ON public.community_user_follows (follower_email, created_ts DESC);
ALTER TABLE public.community_user_follows ENABLE ROW LEVEL SECURITY;

 
-- One-way member presence. Online means active within the last 120 seconds.
CREATE TABLE IF NOT EXISTS public.community_presence (
    email TEXT PRIMARY KEY,
    last_seen BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS community_presence_last_seen_idx
    ON public.community_presence (last_seen DESC);
ALTER TABLE public.community_presence ENABLE ROW LEVEL SECURITY;
