-- ============================================================================
-- TalentIQ COMPLETE DATABASE SCHEMA (backend-aligned)
-- Generated from the uploaded TalentIQ FastAPI backend and bundled ML metadata.
-- Safe to re-run: uses IF NOT EXISTS / additive ALTERs / upserts.
-- Existing application data is preserved. Review before production execution.
-- ============================================================================

begin;

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------------------
-- 0. ENUM TYPES
-- ---------------------------------------------------------------------------
-- The current database already uses public.user_role for profiles.role.
-- Keep that type and add only missing application roles.
do $$
begin
    if not exists (
        select 1 from pg_type t join pg_namespace n on n.oid=t.typnamespace
        where n.nspname='public' and t.typname='user_role'
    ) then
        create type public.user_role as enum ('student','recruiter','placement_officer','hr_demo','admin');
    else
        alter type public.user_role add value if not exists 'student';
        alter type public.user_role add value if not exists 'recruiter';
        alter type public.user_role add value if not exists 'placement_officer';
        alter type public.user_role add value if not exists 'hr_demo';
        alter type public.user_role add value if not exists 'admin';
    end if;
end $$;

do $$
begin
    if not exists (
        select 1 from pg_type t join pg_namespace n on n.oid=t.typnamespace
        where n.nspname='public' and t.typname='prediction_type'
    ) then
        create type public.prediction_type as enum ('placement','attrition');
    else
        alter type public.prediction_type add value if not exists 'placement';
        alter type public.prediction_type add value if not exists 'attrition';
    end if;
end $$;

-- ---------------------------------------------------------------------------
-- 1. PROFILES / STUDENT PROFILE
-- ---------------------------------------------------------------------------
create table if not exists public.profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    full_name text not null default '',
    role public.user_role not null default 'student',
    account_status text not null default 'active' check (account_status in ('active','suspended')),
    consent_save_history boolean not null default true,
    consent_share_with_officers boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint profiles_full_name_length check (char_length(trim(full_name)) between 1 and 100)
);

alter table public.profiles add column if not exists full_name text;
alter table public.profiles add column if not exists role public.user_role default 'student';
alter table public.profiles add column if not exists account_status text not null default 'active';
alter table public.profiles add column if not exists consent_save_history boolean not null default true;
alter table public.profiles add column if not exists consent_share_with_officers boolean not null default false;
alter table public.profiles add column if not exists created_at timestamptz not null default now();
alter table public.profiles add column if not exists updated_at timestamptz not null default now();
update public.profiles set full_name='User' where full_name is null or trim(full_name)='';
update public.profiles set account_status='active' where account_status is null;
alter table public.profiles alter column full_name set not null;
do $$
begin
    if not exists (select 1 from pg_constraint where conrelid='public.profiles'::regclass and conname='profiles_account_status_check') then
        alter table public.profiles add constraint profiles_account_status_check check(account_status in ('active','suspended'));
    end if;
end $$;

create table if not exists public.student_profiles (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null unique references public.profiles(id) on delete cascade,
    cgpa numeric(4,2) check (cgpa between 0 and 10),
    internships smallint check (internships between 0 and 10),
    projects smallint check (projects between 0 and 20),
    certifications smallint check (certifications between 0 and 20),
    aptitude_score smallint check (aptitude_score between 0 and 100),
    soft_skills_rating numeric(3,2) check (soft_skills_rating between 0 and 5),
    extracurricular_activities text check (extracurricular_activities in ('Yes','No')),
    placement_training text check (placement_training in ('Yes','No')),
    ssc_marks smallint check (ssc_marks between 0 and 100),
    hsc_marks smallint check (hsc_marks between 0 and 100),
    updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- 2. SKILLS GRAPH / CAREER ROLES
-- ---------------------------------------------------------------------------
create table if not exists public.skill_nodes (
    id uuid primary key default gen_random_uuid(),
    slug text not null unique,
    skill_name text not null,
    category text not null check (category in ('Foundation','Data','AI/ML','Web','Backend','Engineering','Soft skill')),
    description text,
    effort_weeks smallint not null default 2 check (effort_weeks between 1 and 26),
    is_entry boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.skill_nodes add column if not exists created_at timestamptz not null default now();
alter table public.skill_nodes add column if not exists updated_at timestamptz not null default now();

create table if not exists public.skill_edges (
    id uuid primary key default gen_random_uuid(),
    from_skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    to_skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    constraint skill_edges_pair_unique unique(from_skill_id,to_skill_id),
    constraint skill_edges_no_self check(from_skill_id <> to_skill_id)
);

create table if not exists public.career_roles (
    id uuid primary key default gen_random_uuid(),
    slug text not null unique,
    role_name text not null,
    description text,
    goal_skill_id uuid not null references public.skill_nodes(id) on delete restrict,
    is_active boolean not null default true,
    created_at timestamptz not null default now()
);

alter table public.career_roles add column if not exists created_at timestamptz not null default now();

create table if not exists public.role_required_skills (
    id uuid primary key default gen_random_uuid(),
    role_id uuid not null references public.career_roles(id) on delete cascade,
    skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    constraint role_required_skills_pair_unique unique(role_id,skill_id)
);

create table if not exists public.user_skills (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    proficiency_level smallint not null default 1 check (proficiency_level between 1 and 3),
    created_at timestamptz not null default now(),
    constraint user_skills_pair_unique unique(user_id,skill_id)
);

-- ---------------------------------------------------------------------------
-- 3. MODEL REGISTRY / PREDICTIONS / AUDIT LOG
-- ---------------------------------------------------------------------------
create table if not exists public.model_registry (
    id uuid primary key default gen_random_uuid(),
    model_key text not null check (model_key in ('placement','attrition')),
    version text not null default '1.0.0',
    algorithm text not null,
    artifact_name text not null,
    sklearn_version text not null,
    trained_at date not null,
    dataset_name text not null,
    dataset_rows integer not null check(dataset_rows > 0),
    feature_schema jsonb not null,
    metrics jsonb not null,
    comparison jsonb,
    limitations text not null,
    is_active boolean not null default true,
    created_at timestamptz not null default now(),
    constraint model_registry_model_version_unique unique(model_key,version)
);

-- Additive reconciliation for the already-existing model_registry table.
alter table public.model_registry add column if not exists model_key text;
alter table public.model_registry add column if not exists version text default '1.0.0';
alter table public.model_registry add column if not exists algorithm text;
alter table public.model_registry add column if not exists artifact_name text;
alter table public.model_registry add column if not exists sklearn_version text;
alter table public.model_registry add column if not exists trained_at date;
alter table public.model_registry add column if not exists dataset_name text;
alter table public.model_registry add column if not exists dataset_rows integer;
alter table public.model_registry add column if not exists feature_schema jsonb;
alter table public.model_registry add column if not exists metrics jsonb;
alter table public.model_registry add column if not exists comparison jsonb;
alter table public.model_registry add column if not exists limitations text;
alter table public.model_registry add column if not exists is_active boolean not null default true;
alter table public.model_registry add column if not exists created_at timestamptz not null default now();

-- Backfill legacy model rows before applying NOT NULL. The two official rows
-- are subsequently overwritten with exact bundled training metadata below.
update public.model_registry set
    version=coalesce(version,'1.0.0'),
    algorithm=coalesce(algorithm,'Unknown'),
    artifact_name=coalesce(artifact_name,'unknown.joblib'),
    sklearn_version=coalesce(sklearn_version,'unknown'),
    trained_at=coalesce(trained_at,current_date),
    dataset_name=coalesce(dataset_name,'Unknown'),
    dataset_rows=coalesce(dataset_rows,1),
    feature_schema=coalesce(feature_schema,'{}'::jsonb),
    metrics=coalesce(metrics,'{}'::jsonb),
    limitations=coalesce(limitations,'Metadata not available for this legacy row.');

alter table public.model_registry alter column model_key set not null;
alter table public.model_registry alter column version set not null;
alter table public.model_registry alter column algorithm set not null;
alter table public.model_registry alter column artifact_name set not null;
alter table public.model_registry alter column sklearn_version set not null;
alter table public.model_registry alter column trained_at set not null;
alter table public.model_registry alter column dataset_name set not null;
alter table public.model_registry alter column dataset_rows set not null;
alter table public.model_registry alter column feature_schema set not null;
alter table public.model_registry alter column metrics set not null;
alter table public.model_registry alter column limitations set not null;

-- Unique key required by train_models.py ON CONFLICT(model_key, version).
do $$
begin
    if exists (
        select 1 from public.model_registry
        group by model_key,version having count(*)>1
    ) then
        raise exception 'Duplicate model_registry (model_key, version) rows exist. Resolve duplicates before applying this schema.';
    end if;
end $$;
create unique index if not exists model_registry_model_key_version_uidx
    on public.model_registry(model_key,version);

create table if not exists public.predictions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    model_id uuid not null references public.model_registry(id) on delete restrict,
    prediction_type public.prediction_type not null,
    input_snapshot jsonb not null default '{}'::jsonb,
    predicted_label text not null,
    positive_probability numeric(6,4) check (positive_probability between 0 and 1),
    probabilities jsonb,
    top_factors jsonb,
    warnings jsonb not null default '[]'::jsonb,
    model_version text not null,
    created_at timestamptz not null default now()
);

-- Reconcile older predictions table without removing its current enum type.
alter table public.predictions add column if not exists user_id uuid;
alter table public.predictions add column if not exists model_id uuid;
alter table public.predictions add column if not exists prediction_type text;
alter table public.predictions add column if not exists input_snapshot jsonb not null default '{}'::jsonb;
alter table public.predictions add column if not exists predicted_label text;
alter table public.predictions add column if not exists positive_probability numeric(6,4);
alter table public.predictions add column if not exists probabilities jsonb;
alter table public.predictions add column if not exists top_factors jsonb;
alter table public.predictions add column if not exists warnings jsonb not null default '[]'::jsonb;
alter table public.predictions add column if not exists model_version text;
alter table public.predictions add column if not exists created_at timestamptz not null default now();

-- If prediction_type was created earlier under a different enum type name,
-- ensure that exact column type supports the two values used by the API.
do $$
declare v_type regtype; v_kind char;
begin
    select a.atttypid::regtype,t.typtype into v_type,v_kind
    from pg_attribute a join pg_class c on c.oid=a.attrelid
    join pg_namespace n on n.oid=c.relnamespace join pg_type t on t.oid=a.atttypid
    where n.nspname='public' and c.relname='predictions' and a.attname='prediction_type' and not a.attisdropped;
    if v_kind='e' then
        execute format('alter type %s add value if not exists %L',v_type,'placement');
        execute format('alter type %s add value if not exists %L',v_type,'attrition');
    end if;
end $$;

create table if not exists public.audit_log (
    id uuid primary key default gen_random_uuid(),
    actor_id uuid references public.profiles(id) on delete set null,
    action text not null,
    entity text not null,
    entity_id text,
    details jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- Audit-log compatibility: support the backend's actual entity/entity_id fields.
-- If a previous schema used target_table/target_id, migrate those values only
-- when those columns really exist (avoids the 42703 error seen previously).
alter table public.audit_log add column if not exists actor_id uuid;
alter table public.audit_log add column if not exists action text;
alter table public.audit_log add column if not exists entity text;
alter table public.audit_log add column if not exists entity_id text;
alter table public.audit_log add column if not exists details jsonb;
alter table public.audit_log add column if not exists created_at timestamptz not null default now();
do $$
begin
    if exists (select 1 from information_schema.columns where table_schema='public' and table_name='audit_log' and column_name='target_table') then
        execute 'update public.audit_log set entity=coalesce(entity,target_table) where entity is null';
    end if;
    if exists (select 1 from information_schema.columns where table_schema='public' and table_name='audit_log' and column_name='target_id') then
        execute 'update public.audit_log set entity_id=coalesce(entity_id,target_id) where entity_id is null';
    end if;
end $$;
update public.audit_log set entity='unknown' where entity is null or trim(entity)='';
update public.audit_log set action='unknown' where action is null or trim(action)='';
update public.audit_log set details='{}'::jsonb where details is null;
alter table public.audit_log alter column action set not null;
alter table public.audit_log alter column entity set not null;
alter table public.audit_log alter column details set default '{}'::jsonb;
-- Remove obsolete legacy columns after copying their contents into backend field names.
do $$
begin
    if exists (select 1 from information_schema.columns where table_schema='public' and table_name='audit_log' and column_name='target_table') then
        alter table public.audit_log drop column target_table;
    end if;
    if exists (select 1 from information_schema.columns where table_schema='public' and table_name='audit_log' and column_name='target_id') then
        alter table public.audit_log drop column target_id;
    end if;
end $$;

-- ---------------------------------------------------------------------------
-- 4. JOBS / APPLICATIONS / SAVED JOBS / COMPANIES
-- ---------------------------------------------------------------------------
create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    recruiter_id uuid not null references public.profiles(id) on delete cascade,
    title text not null,
    company_name text not null,
    description text not null,
    required_skills jsonb not null default '[]'::jsonb,
    location text not null default 'Remote',
    job_type text not null default 'full_time' check(job_type in ('full_time','part_time','internship','contract')),
    remote_type text not null default 'hybrid' check(remote_type in ('remote','hybrid','onsite')),
    min_salary integer,
    max_salary integer,
    status text not null default 'active' check(status in ('active','paused','closed')),
    created_at timestamptz not null default now(),
    constraint jobs_salary_range check(min_salary is null or max_salary is null or min_salary<=max_salary)
);

create table if not exists public.job_applications (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.jobs(id) on delete cascade,
    student_id uuid not null references public.profiles(id) on delete cascade,
    cover_letter text,
    resume_text text not null,
    status text not null default 'applied' check(status in ('applied','under_review','shortlisted','interview','accepted','rejected')),
    ai_score numeric(5,2),
    ai_tier text check(ai_tier in ('green','yellow','red')),
    score_breakdown jsonb not null default '{}'::jsonb,
    matched_skills jsonb not null default '[]'::jsonb,
    missing_skills jsonb not null default '[]'::jsonb,
    rank integer,
    recruiter_notes text,
    created_at timestamptz not null default now(),
    constraint job_applications_job_student_unique unique(job_id,student_id)
);

create table if not exists public.saved_jobs (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references public.profiles(id) on delete cascade,
    job_id uuid not null references public.jobs(id) on delete cascade,
    created_at timestamptz not null default now(),
    constraint saved_jobs_student_job_unique unique(student_id,job_id)
);

create table if not exists public.companies (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null unique references public.profiles(id) on delete cascade,
    company_name text not null,
    industry text not null,
    website text,
    headquarters text not null default 'Remote',
    company_size text not null default '11-50',
    description text not null,
    created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- 5. INTERVIEWS / SCHEDULING / MESSAGING / NOTIFICATIONS / OTHER FEATURES
-- ---------------------------------------------------------------------------
create table if not exists public.interview_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    target_role text not null,
    questions jsonb not null default '[]'::jsonb,
    status text not null default 'in_progress' check(status in ('in_progress','completed')),
    overall_score numeric(5,2),
    rating text,
    created_at timestamptz not null default now()
);

create table if not exists public.interview_answers (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references public.interview_sessions(id) on delete cascade,
    user_id uuid not null references public.profiles(id) on delete cascade,
    question_id integer not null,
    answer_text text not null,
    score numeric(4,2) not null,
    feedback text,
    strengths jsonb not null default '[]'::jsonb,
    improvements jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists public.interview_schedules (
    id uuid primary key default gen_random_uuid(),
    created_by uuid not null references public.profiles(id) on delete cascade,
    title text not null,
    job_id uuid references public.jobs(id) on delete set null,
    assignments jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists public.notifications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    title text not null,
    message text not null,
    category text not null default 'general',
    is_read boolean not null default false,
    created_at timestamptz not null default now()
);

create table if not exists public.student_verifications (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null unique references public.profiles(id) on delete cascade,
    university_name text not null,
    degree text not null,
    student_id_number text not null,
    batch_year integer not null,
    cgpa numeric(4,2) not null,
    status text not null default 'pending' check(status in ('pending','approved','rejected')),
    remarks text,
    reviewed_by uuid references public.profiles(id) on delete set null,
    created_at timestamptz not null default now()
);

create table if not exists public.conversations (
    id uuid primary key default gen_random_uuid(),
    application_id uuid not null unique references public.job_applications(id) on delete cascade,
    job_id uuid not null references public.jobs(id) on delete cascade,
    student_id uuid not null references public.profiles(id) on delete cascade,
    recruiter_id uuid not null references public.profiles(id) on delete cascade,
    created_at timestamptz not null default now()
);

create table if not exists public.messages (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid not null references public.conversations(id) on delete cascade,
    sender_id uuid not null references public.profiles(id) on delete cascade,
    recipient_id uuid not null references public.profiles(id) on delete cascade,
    body text not null,
    is_read boolean not null default false,
    created_at timestamptz not null default now()
);

create table if not exists public.skill_assessments (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    topic text not null,
    score_pct numeric(5,2) not null,
    correct_count integer not null,
    total_questions integer not null,
    passed boolean not null default false,
    created_at timestamptz not null default now(),
    constraint skill_assessments_counts check(correct_count>=0 and total_questions>=0 and correct_count<=total_questions)
);

create table if not exists public.coach_messages (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    job_id uuid references public.jobs(id) on delete set null,
    user_message text not null,
    assistant_reply text not null,
    created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- 6. REQUIRED UNIQUE INDEXES / QUERY INDEXES
-- ---------------------------------------------------------------------------
-- Remove duplicate graph/profile associations before enforcing application-level uniqueness.
delete from public.user_skills a using public.user_skills b
where a.user_id=b.user_id and a.skill_id=b.skill_id and a.ctid>b.ctid;
delete from public.skill_edges a using public.skill_edges b
where a.from_skill_id=b.from_skill_id and a.to_skill_id=b.to_skill_id and a.ctid>b.ctid;

create unique index if not exists student_profiles_user_id_uidx on public.student_profiles(user_id);
create unique index if not exists user_skills_user_skill_uidx on public.user_skills(user_id,skill_id);
create unique index if not exists skill_edges_pair_uidx on public.skill_edges(from_skill_id,to_skill_id);
create unique index if not exists role_required_skills_pair_uidx on public.role_required_skills(role_id,skill_id);
create unique index if not exists saved_jobs_student_job_uidx on public.saved_jobs(student_id,job_id);
create unique index if not exists job_applications_job_student_uidx on public.job_applications(job_id,student_id);
create unique index if not exists conversations_application_uidx on public.conversations(application_id);
create unique index if not exists companies_owner_uidx on public.companies(owner_id);
create unique index if not exists student_verifications_student_uidx on public.student_verifications(student_id);
create index if not exists predictions_user_created_idx on public.predictions(user_id,created_at desc);
create index if not exists predictions_type_created_idx on public.predictions(prediction_type,created_at desc);
create index if not exists jobs_status_created_idx on public.jobs(status,created_at desc);
create index if not exists job_applications_job_idx on public.job_applications(job_id,created_at desc);
create index if not exists job_applications_student_idx on public.job_applications(student_id,created_at desc);
create index if not exists notifications_user_read_created_idx on public.notifications(user_id,is_read,created_at desc);
create index if not exists messages_conversation_created_idx on public.messages(conversation_id,created_at);
create index if not exists interview_sessions_user_created_idx on public.interview_sessions(user_id,created_at desc);
create index if not exists audit_log_created_idx on public.audit_log(created_at desc);

-- ---------------------------------------------------------------------------
-- 7. AUTH PROFILE TRIGGER
-- ---------------------------------------------------------------------------
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
    v_role text;
    v_name text;
begin
    v_role := coalesce(new.raw_user_meta_data->>'role','student');
    if v_role not in ('student','recruiter','placement_officer','hr_demo') then
        v_role := 'student';
    end if;
    v_name := left(coalesce(nullif(trim(new.raw_user_meta_data->>'full_name'),''), split_part(coalesce(new.email,''),'@',1), 'User'),100);
    if trim(v_name)='' then v_name := 'User'; end if;

    insert into public.profiles(id,full_name,role,account_status)
    values(new.id,v_name,v_role::public.user_role,'active')
    on conflict(id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- 8. ROLE HELPER AND ADMIN SUMMARY RPC
-- ---------------------------------------------------------------------------
create or replace function public.current_app_role()
returns text
language sql
stable
security definer
set search_path = public
as $$
    select p.role::text from public.profiles p where p.id=auth.uid()
$$;

-- Drop the existing signature first because PostgreSQL cannot remove a
-- previously defined parameter DEFAULT through CREATE OR REPLACE.
drop function if exists public.admin_prediction_summary(text);

create function public.admin_prediction_summary(p_caller_role text)
returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
declare
    v_role text;
    v_result jsonb;
begin
    -- The backend calls this RPC using its service-role client after its own
    -- AuthContext role check. Do not expose this function to anon/authenticated.
    if p_caller_role not in ('admin','placement_officer') then
        raise exception 'Forbidden' using errcode='42501';
    end if;

    select jsonb_build_object(
        'total_predictions',(select count(*) from public.predictions),
        'counts_by_type',jsonb_build_object(
            'placement',(select count(*) from public.predictions where prediction_type::text='placement'),
            'attrition',(select count(*) from public.predictions where prediction_type::text='attrition')
        ),
        'placement_outcome_split',jsonb_build_object(
            'Placed',(select count(*) from public.predictions where prediction_type::text='placement' and predicted_label='Placed'),
            'NotPlaced',(select count(*) from public.predictions where prediction_type::text='placement' and predicted_label<>'Placed')
        ),
        'placement_averages',jsonb_build_object(
            'cgpa',(select round(avg(cgpa),2) from public.student_profiles),
            'internships',(select round(avg(internships),2) from public.student_profiles),
            'projects',(select round(avg(projects),2) from public.student_profiles)
        ),
        'predictions_last_30_days',coalesce((
            select jsonb_agg(jsonb_build_object('date',d.day,'count',d.cnt) order by d.day)
            from (select created_at::date as day,count(*) as cnt from public.predictions
                  where created_at>=now()-interval '30 days' group by created_at::date) d
        ),'[]'::jsonb),
        'users_by_role',coalesce((select jsonb_object_agg(role_name,cnt) from
            (select role::text as role_name,count(*) as cnt from public.profiles group by role::text) r),'{}'::jsonb)
    ) into v_result;
    return v_result;
end;
$$;

revoke all on function public.admin_prediction_summary(text) from public, anon, authenticated;
grant execute on function public.admin_prediction_summary(text) to service_role;
grant execute on function public.current_app_role() to anon,authenticated;

-- Remove the obsolete no-argument overload from the previous schema, if present.
drop function if exists public.admin_prediction_summary();

-- ---------------------------------------------------------------------------
-- 9. ROW LEVEL SECURITY
-- ---------------------------------------------------------------------------
-- The backend's service-role client performs privileged application operations.
-- Caller-scoped requests use RLS, especially officer access to consented
-- placement records. RLS is enabled on every application table.
alter table public.profiles enable row level security;
alter table public.student_profiles enable row level security;
alter table public.skill_nodes enable row level security;
alter table public.skill_edges enable row level security;
alter table public.career_roles enable row level security;
alter table public.role_required_skills enable row level security;
alter table public.user_skills enable row level security;
alter table public.model_registry enable row level security;
alter table public.predictions enable row level security;
alter table public.audit_log enable row level security;
alter table public.jobs enable row level security;
alter table public.job_applications enable row level security;
alter table public.saved_jobs enable row level security;
alter table public.companies enable row level security;
alter table public.interview_sessions enable row level security;
alter table public.interview_answers enable row level security;
alter table public.interview_schedules enable row level security;
alter table public.notifications enable row level security;
alter table public.student_verifications enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.skill_assessments enable row level security;
alter table public.coach_messages enable row level security;

-- Drop and recreate only policies owned by this schema script.
drop policy if exists talentiq_profiles_select on public.profiles;
create policy talentiq_profiles_select on public.profiles for select to authenticated
using (id=auth.uid() or (public.current_app_role()='placement_officer' and consent_share_with_officers=true));
drop policy if exists talentiq_profiles_update on public.profiles;
create policy talentiq_profiles_update on public.profiles for update to authenticated
using(id=auth.uid()) with check(id=auth.uid());

-- Prevent direct authenticated users from changing their own role/status.
revoke update on public.profiles from anon,authenticated;
grant update(full_name,consent_save_history,consent_share_with_officers,updated_at) on public.profiles to authenticated;

drop policy if exists talentiq_student_profiles_own on public.student_profiles;
create policy talentiq_student_profiles_own on public.student_profiles for all to authenticated
using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_user_skills_own on public.user_skills;
create policy talentiq_user_skills_own on public.user_skills for all to authenticated
using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_predictions_own on public.predictions;
create policy talentiq_predictions_own on public.predictions for all to authenticated
using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_predictions_consent_read on public.predictions;
create policy talentiq_predictions_consent_read on public.predictions for select to authenticated
using(prediction_type::text='placement' and public.current_app_role()='placement_officer'
      and exists(select 1 from public.profiles p where p.id=predictions.user_id and p.consent_share_with_officers=true));

-- Public/reference data read by authenticated application users.
drop policy if exists talentiq_skill_nodes_read on public.skill_nodes;
create policy talentiq_skill_nodes_read on public.skill_nodes for select to anon,authenticated using(true);
drop policy if exists talentiq_skill_edges_read on public.skill_edges;
create policy talentiq_skill_edges_read on public.skill_edges for select to anon,authenticated using(true);
drop policy if exists talentiq_career_roles_read on public.career_roles;
create policy talentiq_career_roles_read on public.career_roles for select to anon,authenticated using(is_active=true or public.current_app_role()='admin');
drop policy if exists talentiq_role_required_skills_read on public.role_required_skills;
create policy talentiq_role_required_skills_read on public.role_required_skills for select to anon,authenticated using(true);
drop policy if exists talentiq_model_registry_read on public.model_registry;
create policy talentiq_model_registry_read on public.model_registry for select to anon,authenticated using(is_active=true);
drop policy if exists talentiq_jobs_read on public.jobs;
create policy talentiq_jobs_read on public.jobs for select to anon,authenticated using(status='active' or recruiter_id=auth.uid() or public.current_app_role()='admin');
drop policy if exists talentiq_companies_read on public.companies;
create policy talentiq_companies_read on public.companies for select to anon,authenticated using(true);

-- User-owned records; service-role backend routes bypass RLS by design.
drop policy if exists talentiq_saved_jobs_own on public.saved_jobs;
create policy talentiq_saved_jobs_own on public.saved_jobs for all to authenticated using(student_id=auth.uid()) with check(student_id=auth.uid());
drop policy if exists talentiq_interview_sessions_own on public.interview_sessions;
create policy talentiq_interview_sessions_own on public.interview_sessions for all to authenticated using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_interview_answers_own on public.interview_answers;
create policy talentiq_interview_answers_own on public.interview_answers for all to authenticated using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_notifications_own on public.notifications;
create policy talentiq_notifications_own on public.notifications for all to authenticated using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_verifications_own on public.student_verifications;
create policy talentiq_verifications_own on public.student_verifications for select to authenticated using(student_id=auth.uid() or public.current_app_role() in ('placement_officer','admin'));
drop policy if exists talentiq_conversations_participant on public.conversations;
create policy talentiq_conversations_participant on public.conversations for select to authenticated using(student_id=auth.uid() or recruiter_id=auth.uid() or public.current_app_role()='admin');
drop policy if exists talentiq_messages_participant on public.messages;
create policy talentiq_messages_participant on public.messages for select to authenticated using(sender_id=auth.uid() or recipient_id=auth.uid());
drop policy if exists talentiq_assessments_own on public.skill_assessments;
create policy talentiq_assessments_own on public.skill_assessments for all to authenticated using(user_id=auth.uid()) with check(user_id=auth.uid());
drop policy if exists talentiq_coach_messages_own on public.coach_messages;
create policy talentiq_coach_messages_own on public.coach_messages for all to authenticated using(user_id=auth.uid()) with check(user_id=auth.uid());

-- No client-side access to audit records, schedules, or recruiter application
-- data is granted here. These are accessed by the trusted backend service role.

-- ---------------------------------------------------------------------------
-- 10. SEED SKILL GRAPH AND CAREER ROLE REFERENCE DATA
-- ---------------------------------------------------------------------------
insert into public.skill_nodes(slug,skill_name,category,effort_weeks,is_entry) values
('python-basics','Python Programming','Foundation',3,true),
('sql-fundamentals','SQL & Relational Databases','Data',2,true),
('git-github','Git & GitHub','Engineering',1,true),
('html-css-js','HTML, CSS & JavaScript','Web',4,true),
('data-structures','Data Structures & Algorithms','Foundation',4,false),
('pandas-numpy','Pandas & NumPy','Data',2,false),
('scikit-learn','Machine Learning (Scikit-Learn)','AI/ML',4,false),
('deep-learning','Deep Learning & PyTorch','AI/ML',5,false),
('mlops-deployment','MLOps & Model Serving','AI/ML',3,false),
('fastapi-backend','FastAPI REST APIs','Backend',3,false),
('postgresql-supabase','PostgreSQL & Supabase','Backend',2,false),
('docker-cloud','Docker & Cloud Deployment','Engineering',3,false),
('react-frontend','React & TypeScript','Web',4,false),
('powerbi-tableau','Data Visualization (Power BI)','Data',2,false),
('system-design','System Design & Architecture','Engineering',4,false)
on conflict(slug) do update set skill_name=excluded.skill_name,category=excluded.category,effort_weeks=excluded.effort_weeks,is_entry=excluded.is_entry;

insert into public.skill_edges(from_skill_id,to_skill_id)
select a.id,b.id from public.skill_nodes a join public.skill_nodes b on
(a.slug,b.slug) in (
('python-basics','data-structures'),('python-basics','pandas-numpy'),('python-basics','fastapi-backend'),
('pandas-numpy','scikit-learn'),('sql-fundamentals','pandas-numpy'),('sql-fundamentals','postgresql-supabase'),
('sql-fundamentals','powerbi-tableau'),('scikit-learn','deep-learning'),('deep-learning','mlops-deployment'),
('fastapi-backend','docker-cloud'),('postgresql-supabase','fastapi-backend'),('docker-cloud','mlops-deployment'),
('docker-cloud','system-design'),('html-css-js','react-frontend'),('git-github','docker-cloud'))
on conflict(from_skill_id,to_skill_id) do nothing;

insert into public.career_roles(slug,role_name,description,goal_skill_id,is_active)
select r.slug,r.role_name,r.description,s.id,true from (values
('ai-ml-engineer','AI / ML Engineer','Build, train, and deploy production ML models.','mlops-deployment'),
('backend-developer','Backend Developer','Design scalable REST APIs and databases.','docker-cloud'),
('full-stack-developer','Full-Stack Developer','Build end-to-end web apps with React & FastAPI.','system-design'),
('data-analyst','Data Analyst','Analyze datasets and build executive dashboards.','powerbi-tableau')
) as r(slug,role_name,description,goal_slug)
join public.skill_nodes s on s.slug=r.goal_slug
on conflict(slug) do update set role_name=excluded.role_name,description=excluded.description,goal_skill_id=excluded.goal_skill_id;

insert into public.role_required_skills(role_id,skill_id)
select cr.id,sn.id from public.career_roles cr join public.skill_nodes sn on
(cr.slug='ai-ml-engineer' and sn.slug in ('python-basics','pandas-numpy','scikit-learn','deep-learning','mlops-deployment')) or
(cr.slug='backend-developer' and sn.slug in ('python-basics','sql-fundamentals','postgresql-supabase','fastapi-backend','docker-cloud')) or
(cr.slug='full-stack-developer' and sn.slug in ('html-css-js','react-frontend','fastapi-backend','docker-cloud','system-design')) or
(cr.slug='data-analyst' and sn.slug in ('sql-fundamentals','python-basics','pandas-numpy','powerbi-tableau'))
on conflict(role_id,skill_id) do nothing;


insert into public.model_registry(
    model_key,version,algorithm,artifact_name,sklearn_version,trained_at,
    dataset_name,dataset_rows,feature_schema,metrics,comparison,limitations,is_active
) values (
    'placement','1.0.0','Logistic Regression','placement_v1.joblib',
    '1.8.0','2026-12-05'::date,'Student Placement Dataset (student_placement.csv)',7182,
    '{"column_order":["CGPA","Internships","Projects","Workshops/Certifications","AptitudeTestScore","SoftSkillsRating","ExtracurricularActivities","PlacementTraining","SSC_Marks","HSC_Marks"],"api_to_dataset":{"cgpa":"CGPA","internships":"Internships","projects":"Projects","certifications":"Workshops/Certifications","aptitude_score":"AptitudeTestScore","soft_skills_rating":"SoftSkillsRating","extracurricular_activities":"ExtracurricularActivities","placement_training":"PlacementTraining","ssc_marks":"SSC_Marks","hsc_marks":"HSC_Marks"},"fields":[{"api_field":"cgpa","dataset_column":"CGPA","type":"float","hard_range":[0.0,10.0],"trained_range":[6.5,9.1]},{"api_field":"internships","dataset_column":"Internships","type":"int","hard_range":[0,10],"trained_range":[0.0,2.0]},{"api_field":"projects","dataset_column":"Projects","type":"int","hard_range":[0,20],"trained_range":[0.0,3.0]},{"api_field":"certifications","dataset_column":"Workshops/Certifications","type":"int","hard_range":[0,20],"trained_range":[0.0,3.0]},{"api_field":"aptitude_score","dataset_column":"AptitudeTestScore","type":"int","hard_range":[0,100],"trained_range":[60.0,90.0]},{"api_field":"soft_skills_rating","dataset_column":"SoftSkillsRating","type":"float","hard_range":[0.0,5.0],"trained_range":[3.0,4.8]},{"api_field":"extracurricular_activities","dataset_column":"ExtracurricularActivities","type":"enum","allowed_values":["No","Yes"]},{"api_field":"placement_training","dataset_column":"PlacementTraining","type":"enum","allowed_values":["No","Yes"]},{"api_field":"ssc_marks","dataset_column":"SSC_Marks","type":"int","hard_range":[0,100],"trained_range":[55.0,90.0]},{"api_field":"hsc_marks","dataset_column":"HSC_Marks","type":"int","hard_range":[0,100],"trained_range":[57.0,88.0]}]}'::jsonb,'{"accuracy":0.7919,"positive_label":"Placed","precision":0.7582,"recall":0.7341,"f1":0.746,"per_class":{"Placed":{"precision":0.7582,"recall":0.7341,"f1":0.746},"NotPlaced":{"precision":0.8147,"recall":0.8331,"f1":0.8238}},"confusion_matrix":{"labels":["NotPlaced","Placed"],"matrix":[[699,140],[159,439]]},"test_rows":1437,"duplicates_removed":43}'::jsonb,'[{"algorithm":"Logistic Regression","accuracy":0.7919,"precision_placed":0.7582,"recall_placed":0.7341,"f1_placed":0.746,"cv5_macro_f1_mean":0.7954},{"algorithm":"Decision Tree","accuracy":0.7898,"precision_placed":0.7782,"recall_placed":0.6923,"f1_placed":0.7327,"cv5_macro_f1_mean":0.7704},{"algorithm":"KNN","accuracy":0.7801,"precision_placed":0.7423,"recall_placed":0.7224,"f1_placed":0.7322,"cv5_macro_f1_mean":0.7693}]'::jsonb,'Trained on 7,182 deduplicated synthetic/academic records with narrow feature ranges (e.g., CGPA 6.5-9.1, Aptitude 60-90). Out-of-range inputs trigger warnings. Predictions are statistical estimates, not placement guarantees.',true
)
on conflict(model_key,version) do update set
    algorithm=excluded.algorithm,
    artifact_name=excluded.artifact_name,
    sklearn_version=excluded.sklearn_version,
    trained_at=excluded.trained_at,
    dataset_name=excluded.dataset_name,
    dataset_rows=excluded.dataset_rows,
    feature_schema=excluded.feature_schema,
    metrics=excluded.metrics,
    comparison=excluded.comparison,
    limitations=excluded.limitations,
    is_active=true;


insert into public.model_registry(
    model_key,version,algorithm,artifact_name,sklearn_version,trained_at,
    dataset_name,dataset_rows,feature_schema,metrics,comparison,limitations,is_active
) values (
    'attrition','1.0.0','Logistic Regression','attrition_v1.joblib',
    '1.8.0','2026-12-05'::date,'IBM HR Analytics Employee Attrition (WA_Fn-UseC_-HR-Employee-Attrition.csv)',1470,
    '{"column_order":["Age","BusinessTravel","DailyRate","Department","DistanceFromHome","Education","EducationField","EnvironmentSatisfaction","HourlyRate","JobInvolvement","JobLevel","JobRole","JobSatisfaction","MonthlyIncome","MonthlyRate","NumCompaniesWorked","OverTime","PercentSalaryHike","PerformanceRating","RelationshipSatisfaction","StockOptionLevel","TotalWorkingYears","TrainingTimesLastYear","WorkLifeBalance","YearsAtCompany","YearsInCurrentRole","YearsSinceLastPromotion","YearsWithCurrManager"],"api_to_dataset":{"age":"Age","business_travel":"BusinessTravel","daily_rate":"DailyRate","department":"Department","distance_from_home":"DistanceFromHome","education":"Education","education_field":"EducationField","environment_satisfaction":"EnvironmentSatisfaction","hourly_rate":"HourlyRate","job_involvement":"JobInvolvement","job_level":"JobLevel","job_role":"JobRole","job_satisfaction":"JobSatisfaction","monthly_income":"MonthlyIncome","monthly_rate":"MonthlyRate","num_companies_worked":"NumCompaniesWorked","over_time":"OverTime","percent_salary_hike":"PercentSalaryHike","performance_rating":"PerformanceRating","relationship_satisfaction":"RelationshipSatisfaction","stock_option_level":"StockOptionLevel","total_working_years":"TotalWorkingYears","training_times_last_year":"TrainingTimesLastYear","work_life_balance":"WorkLifeBalance","years_at_company":"YearsAtCompany","years_in_current_role":"YearsInCurrentRole","years_since_last_promotion":"YearsSinceLastPromotion","years_with_curr_manager":"YearsWithCurrManager"},"fields":[{"api_field":"age","dataset_column":"Age","type":"int","trained_range":[18,60]},{"api_field":"business_travel","dataset_column":"BusinessTravel","type":"enum","allowed_values":["Non-Travel","Travel_Frequently","Travel_Rarely"]},{"api_field":"daily_rate","dataset_column":"DailyRate","type":"int","trained_range":[102,1499]},{"api_field":"department","dataset_column":"Department","type":"enum","allowed_values":["Human Resources","Research & Development","Sales"]},{"api_field":"distance_from_home","dataset_column":"DistanceFromHome","type":"int","trained_range":[1,29]},{"api_field":"education","dataset_column":"Education","type":"int","trained_range":[1,5]},{"api_field":"education_field","dataset_column":"EducationField","type":"enum","allowed_values":["Human Resources","Life Sciences","Marketing","Medical","Other","Technical Degree"]},{"api_field":"environment_satisfaction","dataset_column":"EnvironmentSatisfaction","type":"int","trained_range":[1,4]},{"api_field":"hourly_rate","dataset_column":"HourlyRate","type":"int","trained_range":[30,100]},{"api_field":"job_involvement","dataset_column":"JobInvolvement","type":"int","trained_range":[1,4]},{"api_field":"job_level","dataset_column":"JobLevel","type":"int","trained_range":[1,5]},{"api_field":"job_role","dataset_column":"JobRole","type":"enum","allowed_values":["Healthcare Representative","Human Resources","Laboratory Technician","Manager","Manufacturing Director","Research Director","Research Scientist","Sales Executive","Sales Representative"]},{"api_field":"job_satisfaction","dataset_column":"JobSatisfaction","type":"int","trained_range":[1,4]},{"api_field":"monthly_income","dataset_column":"MonthlyIncome","type":"int","trained_range":[1009,19999]},{"api_field":"monthly_rate","dataset_column":"MonthlyRate","type":"int","trained_range":[2094,26999]},{"api_field":"num_companies_worked","dataset_column":"NumCompaniesWorked","type":"int","trained_range":[0,9]},{"api_field":"over_time","dataset_column":"OverTime","type":"enum","allowed_values":["No","Yes"]},{"api_field":"percent_salary_hike","dataset_column":"PercentSalaryHike","type":"int","trained_range":[11,25]},{"api_field":"performance_rating","dataset_column":"PerformanceRating","type":"int","trained_range":[3,4]},{"api_field":"relationship_satisfaction","dataset_column":"RelationshipSatisfaction","type":"int","trained_range":[1,4]},{"api_field":"stock_option_level","dataset_column":"StockOptionLevel","type":"int","trained_range":[0,3]},{"api_field":"total_working_years","dataset_column":"TotalWorkingYears","type":"int","trained_range":[0,40]},{"api_field":"training_times_last_year","dataset_column":"TrainingTimesLastYear","type":"int","trained_range":[0,6]},{"api_field":"work_life_balance","dataset_column":"WorkLifeBalance","type":"int","trained_range":[1,4]},{"api_field":"years_at_company","dataset_column":"YearsAtCompany","type":"int","trained_range":[0,40]},{"api_field":"years_in_current_role","dataset_column":"YearsInCurrentRole","type":"int","trained_range":[0,18]},{"api_field":"years_since_last_promotion","dataset_column":"YearsSinceLastPromotion","type":"int","trained_range":[0,15]},{"api_field":"years_with_curr_manager","dataset_column":"YearsWithCurrManager","type":"int","trained_range":[0,17]}]}'::jsonb,'{"accuracy":0.8367,"positive_label":"Yes","precision":0.4906,"recall":0.5532,"f1":0.52,"per_class":{"Yes":{"precision":0.4906,"recall":0.5532,"f1":0.52},"No":{"precision":0.9129,"recall":0.8907,"f1":0.9016}},"confusion_matrix":{"labels":["No","Yes"],"matrix":[[220,27],[21,26]]},"test_rows":294}'::jsonb,'[{"variant":"Before removing Gender & MaritalStatus (30 features)","accuracy":0.8435,"precision":0.5094,"recall":0.5745,"f1":0.54},{"variant":"After removing Gender & MaritalStatus (28 features)","accuracy":0.8367,"precision":0.4906,"recall":0.5532,"f1":0.52}]'::jsonb,'Trained on 1,470 IBM HR synthetic rows with 16.1% positive class (Yes). Gender and MaritalStatus were excluded for fairness. Precision on Yes is ~0.51, meaning roughly half of positive alerts are false alarms. Statistical estimate only; never use for HR decisions.',true
)
on conflict(model_key,version) do update set
    algorithm=excluded.algorithm,
    artifact_name=excluded.artifact_name,
    sklearn_version=excluded.sklearn_version,
    trained_at=excluded.trained_at,
    dataset_name=excluded.dataset_name,
    dataset_rows=excluded.dataset_rows,
    feature_schema=excluded.feature_schema,
    metrics=excluded.metrics,
    comparison=excluded.comparison,
    limitations=excluded.limitations,
    is_active=true;


-- ---------------------------------------------------------------------------
-- 11. GRANTS / POSTGREST SCHEMA CACHE / VERIFICATION
-- ---------------------------------------------------------------------------
grant usage on schema public to anon,authenticated,service_role;
grant select on public.skill_nodes,public.skill_edges,public.career_roles,
    public.role_required_skills,public.model_registry,public.jobs,public.companies
    to anon,authenticated;
grant select,insert,update,delete on all tables in schema public to service_role;

-- Ensure the authenticated client can perform only the own-record operations
-- explicitly covered by RLS policies. Backend service_role remains privileged.
grant select on public.profiles,public.student_profiles,public.user_skills,public.predictions,
    public.saved_jobs,public.interview_sessions,public.interview_answers,public.notifications,
    public.student_verifications,public.conversations,public.messages,public.skill_assessments,
    public.coach_messages to authenticated;
grant insert,update,delete on public.student_profiles,public.user_skills,public.predictions,
    public.saved_jobs,public.interview_sessions,public.interview_answers,public.notifications,
    public.skill_assessments,public.coach_messages to authenticated;

commit;

-- Run this after the script to refresh PostgREST if the API still reports stale columns:
-- NOTIFY pgrst, 'reload schema';

-- Verification queries:
select model_key,version,algorithm,artifact_name,sklearn_version,trained_at,dataset_rows,is_active
from public.model_registry order by model_key;

select table_name from information_schema.tables
where table_schema='public' and table_type='BASE TABLE'
order by table_name;
