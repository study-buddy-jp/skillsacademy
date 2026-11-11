-- Run once in the Supabase SQL Editor for the Skills Academy project.
create table if not exists public.community_posts (
    id text primary key,
    email text not null,
    name text not null,
    post_type text not null check (post_type in ('offer', 'need', 'general')),
    text text not null check (char_length(text) between 3 and 2000),
    price text not null default '',
    skill text not null default '',
    show_wa boolean not null default false,
    whatsapp text not null default '',
    created_ts bigint not null
);

create index if not exists community_posts_created_ts_idx
    on public.community_posts (created_ts desc);

create index if not exists community_posts_type_created_idx
    on public.community_posts (post_type, created_ts desc);

create table if not exists public.community_likes (
    id text primary key,
    post_id text not null references public.community_posts(id) on delete cascade,
    email text not null,
    created_ts bigint not null,
    constraint community_likes_post_email_unique unique (post_id, email)
);

create index if not exists community_likes_post_id_idx
    on public.community_likes (post_id);

alter table public.community_posts enable row level security;
alter table public.community_likes enable row level security;
