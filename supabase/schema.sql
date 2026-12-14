-- ============================================================================
-- TalentIQ Complete Supabase PostgreSQL Schema, RLS Policies & Seed Data
-- Run this once in Supabase Dashboard -> SQL Editor -> New Query -> Run
-- ============================================================================

create extension if not exists "pgcrypto";

-- ----------------------------------------------------------------------------
-- 1. PROFILES & STUDENT PROFILES
-- ----------------------------------------------------------------------------
create table if not exists public.profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    full_name text not null default '',
    role text not null default 'student'
        check (role in ('student', 'recruiter', 'placement_officer', 'hr_demo', 'admin')),
    account_status text not null default 'active' check (account_status in ('active', 'suspended')),
    consent_save_history boolean not null default true,
    consent_share_with_officers boolean not null default false,
    created_at timestamptz not null default now()
);

create table if not exists public.student_profiles (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null unique references public.profiles(id) on delete cascade,
    cgpa numeric(4,2) not null default 0,
    internships integer not null default 0,
    projects integer not null default 0,
    certifications integer not null default 0,
    aptitude_score integer not null default 0,
    soft_skills_rating numeric(3,2) not null default 0,
    extracurricular_activities text not null default 'No' check (extracurricular_activities in ('Yes', 'No')),
    placement_training text not null default 'No' check (placement_training in ('Yes', 'No')),
    ssc_marks integer not null default 0,
    hsc_marks integer not null default 0,
    updated_at timestamptz not null default now()
);

-- Auto-create profile row when a new user signs up via Supabase Auth
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
as $$
declare
    v_role text;
    v_name text;
begin
    v_role := coalesce(new.raw_user_meta_data->>'role', 'student');
    if v_role not in ('student', 'recruiter', 'placement_officer', 'hr_demo') then
        v_role := 'student';
    end if;
    v_name := coalesce(new.raw_user_meta_data->>'full_name', split_part(new.email, '@', 1));

    insert into public.profiles (id, full_name, role)
    values (new.id, v_name, v_role)
    on conflict (id) do nothing;

    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- ----------------------------------------------------------------------------
-- 2. SKILLS GRAPH & CAREER ROLES
-- ----------------------------------------------------------------------------
create table if not exists public.skill_nodes (
    id uuid primary key default gen_random_uuid(),
    slug text not null unique,
    skill_name text not null,
    category text not null check (category in ('Foundation', 'Data', 'AI/ML', 'Web', 'Backend', 'Engineering', 'Soft skill')),
    description text,
    effort_weeks integer not null default 2 check (effort_weeks >= 1 and effort_weeks <= 26),
    is_entry boolean not null default false,
    created_at timestamptz not null default now()
);

create table if not exists public.skill_edges (
    id uuid primary key default gen_random_uuid(),
    from_skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    to_skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    unique (from_skill_id, to_skill_id),
    check (from_skill_id <> to_skill_id)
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

create table if not exists public.role_required_skills (
    id uuid primary key default gen_random_uuid(),
    role_id uuid not null references public.career_roles(id) on delete cascade,
    skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    unique (role_id, skill_id)
);

create table if not exists public.user_skills (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    skill_id uuid not null references public.skill_nodes(id) on delete cascade,
    proficiency_level integer not null default 1 check (proficiency_level between 1 and 3),
    created_at timestamptz not null default now(),
    unique (user_id, skill_id)
);

-- ----------------------------------------------------------------------------
-- 3. ML MODELS, PREDICTIONS & AUDIT LOG
-- ----------------------------------------------------------------------------
create table if not exists public.model_registry (
    id uuid primary key default gen_random_uuid(),
    model_key text not null,
    version text not null default '1.0.0',
    is_active boolean not null default true,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    unique (model_key, version)
);

create table if not exists public.predictions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    model_id uuid references public.model_registry(id) on delete set null,
    prediction_type text not null check (prediction_type in ('placement', 'attrition')),
    input_snapshot jsonb not null default '{}'::jsonb,
    predicted_label text not null,
    positive_probability numeric(6,4),
    probabilities jsonb not null default '{}'::jsonb,
    top_factors jsonb,
    warnings jsonb not null default '[]'::jsonb,
    model_version text,
    created_at timestamptz not null default now()
);

create table if not exists public.audit_log (
    id uuid primary key default gen_random_uuid(),
    actor_id uuid references public.profiles(id) on delete set null,
    action text not null,
    target_table text not null,
    target_id text not null,
    details jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 4. JOBS BOARD, APPLICATIONS & SAVED JOBS
-- ----------------------------------------------------------------------------
create table if not exists public.jobs (
    id uuid primary key default gen_random_uuid(),
    recruiter_id uuid not null references public.profiles(id) on delete cascade,
    title text not null,
    company_name text not null,
    description text not null,
    required_skills jsonb not null default '[]'::jsonb,
    location text not null default 'Remote',
    job_type text not null default 'full_time' check (job_type in ('full_time', 'part_time', 'internship', 'contract')),
    remote_type text not null default 'hybrid' check (remote_type in ('remote', 'hybrid', 'onsite')),
    min_salary integer,
    max_salary integer,
    status text not null default 'active' check (status in ('active', 'paused', 'closed')),
    created_at timestamptz not null default now()
);

create table if not exists public.job_applications (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.jobs(id) on delete cascade,
    student_id uuid not null references public.profiles(id) on delete cascade,
    cover_letter text,
    resume_text text not null,
    status text not null default 'applied'
        check (status in ('applied', 'under_review', 'shortlisted', 'interview', 'accepted', 'rejected')),
    ai_score numeric(5,2),
    ai_tier text check (ai_tier in ('green', 'yellow', 'red')),
    score_breakdown jsonb not null default '{}'::jsonb,
    matched_skills jsonb not null default '[]'::jsonb,
    missing_skills jsonb not null default '[]'::jsonb,
    rank integer,
    recruiter_notes text,
    created_at timestamptz not null default now(),
    unique (job_id, student_id)
);

create table if not exists public.saved_jobs (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references public.profiles(id) on delete cascade,
    job_id uuid not null references public.jobs(id) on delete cascade,
    created_at timestamptz not null default now(),
    unique (student_id, job_id)
);

-- ----------------------------------------------------------------------------
-- 5. MOCK INTERVIEWS, CSP SCHEDULES & NOTIFICATIONS
-- ----------------------------------------------------------------------------
create table if not exists public.interview_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    target_role text not null,
    questions jsonb not null default '[]'::jsonb,
    status text not null default 'in_progress' check (status in ('in_progress', 'completed')),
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
    status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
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

create table if not exists public.skill_assessments (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    topic text not null,
    score_pct numeric(5,2) not null,
    correct_count integer not null,
    total_questions integer not null,
    passed boolean not null default false,
    created_at timestamptz not null default now()
);

create table if not exists public.coach_messages (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references public.profiles(id) on delete cascade,
    job_id uuid references public.jobs(id) on delete set null,
    user_message text not null,
    assistant_reply text not null,
    created_at timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 6. ADMIN SUMMARY RPC
-- ----------------------------------------------------------------------------
create or replace function public.admin_prediction_summary()
returns jsonb
language plpgsql
security definer
as $$
declare
    v_total integer;
    v_placed integer;
    v_not_placed integer;
begin
    select count(*) into v_total from public.predictions;
    select count(*) into v_placed from public.predictions where prediction_type = 'placement' and predicted_label = 'Placed';
    select count(*) into v_not_placed from public.predictions where prediction_type = 'placement' and predicted_label <> 'Placed';

    return jsonb_build_object(
        'total_predictions', v_total,
        'counts_by_type', jsonb_build_object(
            'placement', (select count(*) from public.predictions where prediction_type = 'placement'),
            'attrition', (select count(*) from public.predictions where prediction_type = 'attrition')
        ),
        'placement_outcome_split', jsonb_build_object('Placed', v_placed, 'NotPlaced', v_not_placed),
        'placement_averages', jsonb_build_object(
            'cgpa', (select round(avg(cgpa), 2) from public.student_profiles),
            'internships', (select round(avg(internships), 2) from public.student_profiles),
            'projects', (select round(avg(projects), 2) from public.student_profiles)
        ),
        'predictions_last_30_days', '[]'::jsonb,
        'users_by_role', (
            select coalesce(jsonb_object_agg(role, cnt), '{}'::jsonb)
            from (select role, count(*) as cnt from public.profiles group by role) t
        )
    );
end;
$$;

-- ----------------------------------------------------------------------------
-- 7. ROW LEVEL SECURITY (RLS)
-- ----------------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.student_profiles enable row level security;
alter table public.user_skills enable row level security;
alter table public.predictions enable row level security;
alter table public.skill_nodes enable row level security;
alter table public.skill_edges enable row level security;
alter table public.career_roles enable row level security;
alter table public.role_required_skills enable row level security;
alter table public.model_registry enable row level security;
alter table public.jobs enable row level security;
alter table public.job_applications enable row level security;
alter table public.saved_jobs enable row level security;
alter table public.interview_sessions enable row level security;
alter table public.interview_answers enable row level security;
alter table public.interview_schedules enable row level security;
alter table public.notifications enable row level security;
alter table public.student_verifications enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.companies enable row level security;
alter table public.skill_assessments enable row level security;
alter table public.coach_messages enable row level security;

-- Public read on skill graph, career roles, active jobs, model registry
drop policy if exists "Public read skill_nodes" on public.skill_nodes;
create policy "Public read skill_nodes" on public.skill_nodes for select using (true);

drop policy if exists "Public read skill_edges" on public.skill_edges;
create policy "Public read skill_edges" on public.skill_edges for select using (true);

drop policy if exists "Public read career_roles" on public.career_roles;
create policy "Public read career_roles" on public.career_roles for select using (true);

drop policy if exists "Public read role_required_skills" on public.role_required_skills;
create policy "Public read role_required_skills" on public.role_required_skills for select using (true);

drop policy if exists "Public read model_registry" on public.model_registry;
create policy "Public read model_registry" on public.model_registry for select using (true);

drop policy if exists "Public read jobs" on public.jobs;
create policy "Public read jobs" on public.jobs for select using (true);

-- User-owned policies
drop policy if exists "Own profile read" on public.profiles;
create policy "Own profile read" on public.profiles for select using (auth.uid() = id);
drop policy if exists "Own profile update" on public.profiles;
create policy "Own profile update" on public.profiles for update using (auth.uid() = id);

drop policy if exists "Own student_profile" on public.student_profiles;
create policy "Own student_profile" on public.student_profiles for all using (auth.uid() = user_id);

drop policy if exists "Own user_skills" on public.user_skills;
create policy "Own user_skills" on public.user_skills for all using (auth.uid() = user_id);

drop policy if exists "Own predictions" on public.predictions;
create policy "Own predictions" on public.predictions for all using (auth.uid() = user_id);

drop policy if exists "Own saved_jobs" on public.saved_jobs;
create policy "Own saved_jobs" on public.saved_jobs for all using (auth.uid() = student_id);

drop policy if exists "Own notifications" on public.notifications;
create policy "Own notifications" on public.notifications for all using (auth.uid() = user_id);

drop policy if exists "Own student_verifications" on public.student_verifications;
create policy "Own student_verifications" on public.student_verifications for all using (auth.uid() = student_id);

drop policy if exists "Participant conversations" on public.conversations;
create policy "Participant conversations" on public.conversations for select using (auth.uid() = student_id or auth.uid() = recruiter_id);

drop policy if exists "Participant messages" on public.messages;
create policy "Participant messages" on public.messages for select using (auth.uid() = sender_id or auth.uid() = recipient_id);

drop policy if exists "Public read companies" on public.companies;
create policy "Public read companies" on public.companies for select using (true);

drop policy if exists "Own skill_assessments" on public.skill_assessments;
create policy "Own skill_assessments" on public.skill_assessments for all using (auth.uid() = user_id);

drop policy if exists "Own coach_messages" on public.coach_messages;
create policy "Own coach_messages" on public.coach_messages for all using (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 8. SEED DATA (ML Models + Skills Graph + Career Roles)
-- ----------------------------------------------------------------------------
insert into public.model_registry (model_key, version, is_active) values
    ('placement', '1.0.0', true),
    ('attrition', '1.0.0', true)
on conflict (model_key, version) do nothing;

insert into public.skill_nodes (slug, skill_name, category, effort_weeks, is_entry) values
    ('python-basics', 'Python Programming', 'Foundation', 3, true),
    ('sql-fundamentals', 'SQL & Relational Databases', 'Data', 2, true),
    ('git-github', 'Git & GitHub', 'Engineering', 1, true),
    ('html-css-js', 'HTML, CSS & JavaScript', 'Web', 4, true),
    ('data-structures', 'Data Structures & Algorithms', 'Foundation', 4, false),
    ('pandas-numpy', 'Pandas & NumPy', 'Data', 2, false),
    ('scikit-learn', 'Machine Learning (Scikit-Learn)', 'AI/ML', 4, false),
    ('deep-learning', 'Deep Learning & PyTorch', 'AI/ML', 5, false),
    ('mlops-deployment', 'MLOps & Model Serving', 'AI/ML', 3, false),
    ('fastapi-backend', 'FastAPI REST APIs', 'Backend', 3, false),
    ('postgresql-supabase', 'PostgreSQL & Supabase', 'Backend', 2, false),
    ('docker-cloud', 'Docker & Cloud Deployment', 'Engineering', 3, false),
    ('react-frontend', 'React & TypeScript', 'Web', 4, false),
    ('powerbi-tableau', 'Data Visualization (Power BI)', 'Data', 2, false),
    ('system-design', 'System Design & Architecture', 'Engineering', 4, false)
on conflict (slug) do nothing;

-- Prerequisite edges (DAG)
insert into public.skill_edges (from_skill_id, to_skill_id)
select a.id, b.id from public.skill_nodes a, public.skill_nodes b
where (a.slug, b.slug) in (
    ('python-basics', 'data-structures'),
    ('python-basics', 'pandas-numpy'),
    ('python-basics', 'fastapi-backend'),
    ('pandas-numpy', 'scikit-learn'),
    ('sql-fundamentals', 'pandas-numpy'),
    ('sql-fundamentals', 'postgresql-supabase'),
    ('sql-fundamentals', 'powerbi-tableau'),
    ('scikit-learn', 'deep-learning'),
    ('deep-learning', 'mlops-deployment'),
    ('fastapi-backend', 'docker-cloud'),
    ('postgresql-supabase', 'fastapi-backend'),
    ('docker-cloud', 'mlops-deployment'),
    ('docker-cloud', 'system-design'),
    ('html-css-js', 'react-frontend'),
    ('git-github', 'docker-cloud')
)
on conflict (from_skill_id, to_skill_id) do nothing;

-- Career roles
insert into public.career_roles (slug, role_name, description, goal_skill_id, is_active)
select r.slug, r.role_name, r.description, n.id, true
from (values
    ('ai-ml-engineer', 'AI / ML Engineer', 'Build, train, and deploy production ML models.', 'mlops-deployment'),
    ('backend-developer', 'Backend Developer', 'Design scalable REST APIs and databases.', 'docker-cloud'),
    ('full-stack-developer', 'Full-Stack Developer', 'Build end-to-end web apps with React & FastAPI.', 'system-design'),
    ('data-analyst', 'Data Analyst', 'Analyze datasets and build executive dashboards.', 'powerbi-tableau')
) as r(slug, role_name, description, goal_slug)
join public.skill_nodes n on n.slug = r.goal_slug
on conflict (slug) do nothing;

-- Required skills per career role
insert into public.role_required_skills (role_id, skill_id)
select cr.id, sn.id
from public.career_roles cr
join public.skill_nodes sn on (
    (cr.slug = 'ai-ml-engineer' and sn.slug in ('python-basics', 'pandas-numpy', 'scikit-learn', 'deep-learning', 'mlops-deployment')) or
    (cr.slug = 'backend-developer' and sn.slug in ('python-basics', 'sql-fundamentals', 'postgresql-supabase', 'fastapi-backend', 'docker-cloud')) or
    (cr.slug = 'full-stack-developer' and sn.slug in ('html-css-js', 'react-frontend', 'fastapi-backend', 'docker-cloud', 'system-design')) or
    (cr.slug = 'data-analyst' and sn.slug in ('sql-fundamentals', 'python-basics', 'pandas-numpy', 'powerbi-tableau'))
)
on conflict (role_id, skill_id) do nothing;
