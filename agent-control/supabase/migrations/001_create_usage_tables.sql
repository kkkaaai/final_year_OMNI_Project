-- OMNI GTM: Auth + Billing Schema
-- Profiles, credits, and usage tracking for metered billing

-- Profiles (extends Supabase auth.users)
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text,
  display_name text,
  plan text not null default 'free' check (plan in ('free', 'pro')),
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

create policy "Users can read own profile"
  on public.profiles for select
  using (auth.uid() = id);

create policy "Users can update own profile"
  on public.profiles for update
  using (auth.uid() = id);

-- Credits (tracks remaining balance per user)
create table public.credits (
  user_id uuid primary key references public.profiles(id) on delete cascade,
  balance_cents integer not null default 500, -- $5.00 free credits on signup
  updated_at timestamptz not null default now()
);

alter table public.credits enable row level security;

create policy "Users can read own credits"
  on public.credits for select
  using (auth.uid() = user_id);

-- Usage log (every proxied API call)
create table public.usage_log (
  id bigserial primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  endpoint text not null check (endpoint in ('chat', 'whisper')),
  tokens_in integer not null default 0,
  tokens_out integer not null default 0,
  cost_cents integer not null default 0,
  created_at timestamptz not null default now()
);

alter table public.usage_log enable row level security;

create policy "Users can read own usage"
  on public.usage_log for select
  using (auth.uid() = user_id);

-- Index for fast usage queries
create index idx_usage_log_user_created on public.usage_log(user_id, created_at desc);

-- Auto-create profile + credits on signup
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer set search_path = ''
as $$
begin
  insert into public.profiles (id, email)
  values (new.id, new.email);

  insert into public.credits (user_id)
  values (new.id);

  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Atomically check and deduct credits (called by edge functions BEFORE upstream calls)
create or replace function public.deduct_credits(
  p_user_id uuid,
  p_cost_cents integer
)
returns boolean
language plpgsql
security definer set search_path = ''
as $$
declare
  current_balance integer;
begin
  select balance_cents into current_balance
  from public.credits
  where user_id = p_user_id
  for update;

  if current_balance is null or current_balance < p_cost_cents then
    return false;
  end if;

  update public.credits
  set balance_cents = balance_cents - p_cost_cents,
      updated_at = now()
  where user_id = p_user_id;

  return true;
end;
$$;

-- Refund credits on upstream failure (called when proxied API call fails)
create or replace function public.refund_credits(
  p_user_id uuid,
  p_amount_cents integer
)
returns void
language plpgsql
security definer set search_path = ''
as $$
begin
  update public.credits
  set balance_cents = balance_cents + p_amount_cents,
      updated_at = now()
  where user_id = p_user_id;
end;
$$;
