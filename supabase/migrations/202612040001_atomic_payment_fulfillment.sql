-- Atomic, idempotent fulfilment for wallet credits and renewable DGS entitlements.
-- Additive only: this migration does not alter or delete existing tables or records.

create table if not exists public.payment_fulfillments (
    checkout_id text primary key,
    email text not null,
    fulfillment_type text not null,
    fulfilled_at timestamptz not null default now()
);

revoke all on table public.payment_fulfillments from public, anon, authenticated;
grant all on table public.payment_fulfillments to service_role;

create or replace function public.fulfill_paid_payment(p_checkout_id text)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_payment public.payments%rowtype;
    v_bot public.chatbots%rowtype;
    v_bot_patch public.chatbots%rowtype;
    v_user public.users%rowtype;
    v_user_patch public.users%rowtype;
    v_skill text;
    v_email text;
    v_kind text;
    v_coins integer;
    v_rest text;
    v_plan text;
    v_slug text;
    v_bot_count integer;
    v_rows integer;
    v_expiry date;
    v_existing_expiry date;
begin
    select * into v_payment
      from public.payments
     where checkout_id = p_checkout_id
     for update;

    if not found then
        raise exception 'Payment not found';
    end if;
    if coalesce(v_payment.status, '') <> 'paid' then
        raise exception 'Payment is not confirmed as paid';
    end if;

    v_skill := coalesce(v_payment.skill, '');
    v_email := lower(trim(coalesce(v_payment.email, '')));
    if v_email = '' then
        raise exception 'Paid payment has no account email';
    end if;

    if v_skill like 'coin_topup:%' then
        v_coins := nullif(substring(v_skill from '^coin_topup:([0-9]+)$'), '')::integer;
        if v_coins is null or v_coins < 1 or v_coins > 1000000 then
            raise exception 'Invalid coin top-up amount';
        end if;
        v_kind := 'coin_topup';
    elsif v_skill like 'chatbot_%' then
        v_rest := substring(v_skill from 9);
        v_plan := lower(trim(split_part(v_rest, ':', 1)));
        v_slug := case when position(':' in v_rest) > 0
                       then nullif(substring(v_rest from position(':' in v_rest) + 1), '')
                       else null end;
        if v_plan not in ('starter', 'growth', 'pro') then
            raise exception 'Unknown chatbot subscription plan';
        end if;
        v_kind := 'chatbot_subscription';
    elsif v_skill = 'community_premium' then
        v_kind := 'community_premium';
    else
        return jsonb_build_object('ok', true, 'skipped', true);
    end if;

    -- The payment row lock serializes concurrent callbacks for the same checkout.
    -- The unique checkout_id is a second idempotency barrier.
    insert into public.payment_fulfillments (checkout_id, email, fulfillment_type)
    values (p_checkout_id, v_email, v_kind)
    on conflict (checkout_id) do nothing;
    get diagnostics v_rows = row_count;
    if v_rows = 0 then
        return jsonb_build_object('ok', true, 'duplicate', true, 'checkout_id', p_checkout_id);
    end if;

    if v_kind = 'coin_topup' then
        update public.users
           set coin_balance = coalesce(coin_balance, 0) + v_coins
         where lower(email) = v_email;
        get diagnostics v_rows = row_count;
        if v_rows = 0 then
            raise exception 'Account not found for coin top-up';
        end if;

    elsif v_kind = 'chatbot_subscription' then
        if v_slug is not null then
            select * into v_bot
              from public.chatbots
             where lower(email) = v_email and slug = v_slug
             for update;
        else
            select count(*) into v_bot_count
              from public.chatbots
             where lower(email) = v_email;
            if v_bot_count <> 1 then
                raise exception 'Legacy chatbot payment cannot be assigned unambiguously';
            end if;
            select * into v_bot
              from public.chatbots
             where lower(email) = v_email
             for update;
        end if;
        if not found then
            raise exception 'Target chatbot not found for payment';
        end if;

        v_existing_expiry := nullif(to_jsonb(v_bot)->>'plan_expires', '')::date;
        v_expiry := greatest(current_date, coalesce(v_existing_expiry, current_date)) + 30;
        v_bot_patch := jsonb_populate_record(
            null::public.chatbots,
            jsonb_build_object('plan', v_plan, 'plan_expires', v_expiry::text, 'active', true)
        );
        update public.chatbots
           set plan = v_bot_patch.plan,
               plan_expires = v_bot_patch.plan_expires,
               active = true
         where id::text = v_bot.id::text and lower(email) = v_email;

    elsif v_kind = 'community_premium' then
        select * into v_user
          from public.users
         where lower(email) = v_email
         for update;
        if not found then
            raise exception 'Account not found for community premium';
        end if;
        v_existing_expiry := nullif(to_jsonb(v_user)->>'premium_until', '')::date;
        v_expiry := greatest(current_date, coalesce(v_existing_expiry, current_date)) + 30;
        v_user_patch := jsonb_populate_record(
            null::public.users,
            jsonb_build_object('premium_until', v_expiry::text)
        );
        update public.users
           set premium_until = v_user_patch.premium_until
         where lower(email) = v_email;
    end if;

    return jsonb_build_object('ok', true, 'checkout_id', p_checkout_id, 'kind', v_kind);
end;
$$;

revoke all on function public.fulfill_paid_payment(text) from public, anon, authenticated;
grant execute on function public.fulfill_paid_payment(text) to service_role;

-- Atomically charge the existing coin balance and create a freelance bid.
-- Locking the task row serializes duplicate submissions for the same task.
create or replace function public.submit_freelance_bid(
    p_task_id text,
    p_bidder_email text,
    p_bidder_name text,
    p_proposal text,
    p_bid_amount_kes numeric,
    p_coins integer
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $task_bid$
declare
    v_task public.freelance_tasks%rowtype;
    v_user public.users%rowtype;
    v_user_patch public.users%rowtype;
    v_bid public.task_bids%rowtype;
    v_email text;
    v_balance numeric;
    v_rows integer;
begin
    v_email := lower(trim(coalesce(p_bidder_email, '')));
    if v_email = '' or p_task_id is null or trim(p_task_id) = ''
       or p_proposal is null or trim(p_proposal) = ''
       or p_bid_amount_kes is null or p_bid_amount_kes < 1
       or p_coins is null or p_coins < 1 then
        return jsonb_build_object('ok', false, 'error', 'invalid_input');
    end if;

    select * into v_task
      from public.freelance_tasks
     where id::text = p_task_id
     for update;
    if not found then
        return jsonb_build_object('ok', false, 'error', 'task_not_found');
    end if;
    if lower(v_task.poster_email) = v_email then
        return jsonb_build_object('ok', false, 'error', 'self_bid');
    end if;
    if coalesce(v_task.status, '') <> 'open' then
        return jsonb_build_object('ok', false, 'error', 'task_closed');
    end if;

    if exists (
        select 1 from public.task_bids
         where task_id::text = p_task_id and lower(bidder_email) = v_email
    ) then
        return jsonb_build_object('ok', true, 'already', true);
    end if;

    select * into v_user
      from public.users
     where lower(email) = v_email
     for update;
    if not found then
        return jsonb_build_object('ok', false, 'error', 'account_not_found');
    end if;

    v_balance := coalesce(nullif(to_jsonb(v_user)->>'coin_balance', '')::numeric, 0);
    if v_balance < p_coins then
        return jsonb_build_object('ok', false, 'error', 'insufficient_coins',
                                  'coin_balance', v_balance);
    end if;

    v_user_patch := jsonb_populate_record(
        null::public.users,
        jsonb_build_object('coin_balance', (v_balance - p_coins)::text)
    );
    update public.users
       set coin_balance = v_user_patch.coin_balance
     where lower(email) = v_email;

    v_bid := jsonb_populate_record(
        null::public.task_bids,
        jsonb_build_object(
            'id', gen_random_uuid()::text,
            'task_id', p_task_id,
            'bidder_email', v_email,
            'bidder_name', left(coalesce(p_bidder_name, ''), 120),
            'proposal', left(p_proposal, 500),
            'bid_amount_kes', p_bid_amount_kes,
            'status', 'pending',
            'ts', extract(epoch from clock_timestamp())::bigint
        )
    );
    insert into public.task_bids
        (id, task_id, bidder_email, bidder_name, proposal, bid_amount_kes, status, ts)
    values
        (v_bid.id, v_bid.task_id, v_bid.bidder_email, v_bid.bidder_name,
         v_bid.proposal, v_bid.bid_amount_kes, v_bid.status, v_bid.ts);

    v_balance := v_balance - p_coins;
    return jsonb_build_object('ok', true, 'coin_balance', v_balance,
                              'coins_deducted', p_coins);
end;
$task_bid$;

revoke all on function public.submit_freelance_bid(text, text, text, text, numeric, integer)
    from public, anon, authenticated;
grant execute on function public.submit_freelance_bid(text, text, text, text, numeric, integer)
    to service_role;
