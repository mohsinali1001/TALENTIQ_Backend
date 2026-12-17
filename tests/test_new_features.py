"""Tests for Auth, A*/Greedy search, Resume ATS, Jobs, CSP Scheduler, Mock Interviews, and Analytics."""
from __future__ import annotations

from tests.conftest import make_token


def test_full_auth_flow(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "ali@example.com",
            "password": "StrongPassword123!",
            "full_name": "Ali Khan",
            "role": "student",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()["data"]
    assert reg_data["access_token"]
    assert reg_data["user"]["role"] == "student"

    # Duplicate email returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "ali@example.com",
            "password": "StrongPassword123!",
            "full_name": "Ali Khan",
            "role": "student",
        },
    )
    assert dup.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "ali@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ali@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    tokens = login.json()["data"]
    access = tokens["access_token"]
    refresh = tokens["refresh_token"]

    # /auth/me
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["data"]["full_name"] == "Ali Khan"

    # Refresh token
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref.status_code == 200
    assert ref.json()["data"]["access_token"]

    # Change password & logout
    chg = client.post(
        "/api/v1/auth/change-password",
        json={"new_password": "NewStrongPassword99!"},
        headers={"Authorization": f"Bearer {access}"},
    )
    assert chg.status_code == 200
    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access}"})
    assert out.status_code == 200
    assert out.json()["data"]["logged_out"] is True


def test_astar_and_greedy_compare(client, fake_db):
    fake_db["skill_nodes"].extend(
        [
            {"id": "n1", "slug": "python", "skill_name": "Python", "category": "Foundation", "effort_weeks": 2, "is_entry": True},
            {"id": "n2", "slug": "ml", "skill_name": "ML", "category": "AI/ML", "effort_weeks": 4, "is_entry": False},
            {"id": "n3", "slug": "dl", "skill_name": "Deep Learning", "category": "AI/ML", "effort_weeks": 5, "is_entry": False},
        ]
    )
    fake_db["skill_edges"].extend(
        [
            {"id": "e1", "from_skill_id": "n1", "to_skill_id": "n2"},
            {"id": "e2", "from_skill_id": "n2", "to_skill_id": "n3"},
        ]
    )
    fake_db["career_roles"].append(
        {"id": "r1", "slug": "ml-eng", "role_name": "ML Engineer", "goal_skill_id": "n3", "is_active": True}
    )

    token = make_token("student-1")
    res = client.post(
        "/api/v1/career-path/compare",
        json={"role_slug": "ml-eng"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    algos = res.json()["data"]["algorithms"]
    assert algos["astar"]["total_effort_weeks"] == algos["ucs"]["total_effort_weeks"] == 11
    assert algos["greedy"]["status"] == "found"


def test_resume_parse_and_ats_score(client):
    token = make_token("student-1")
    resume_text = """
    Sara Ahmed
    sara.ahmed@example.com | +92-300-1234567
    Education
    Bachelor of Science in Computer Science
    Experience
    Backend Python Developer using FastAPI, PostgreSQL, Docker, and Git.
    Built REST APIs and machine learning pipelines with scikit-learn and pandas.
    Projects
    TalentIQ AI Recruitment System using FastAPI, Supabase, and React.
    Certifications
    AWS Cloud Practitioner
    """
    parsed = client.post(
        "/api/v1/resume/parse-text",
        json={"resume_text": resume_text},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert parsed.status_code == 200
    assert "python" in parsed.json()["data"]["skills"]
    assert parsed.json()["data"]["email"] == "sara.ahmed@example.com"

    ats = client.post(
        "/api/v1/resume/ats-score",
        json={
            "resume_text": resume_text,
            "job_title": "Python Backend & ML Engineer",
            "job_description": "Looking for Python, FastAPI, PostgreSQL, Docker, and scikit-learn experience.",
            "required_skills": ["python", "fastapi", "postgresql", "docker", "kubernetes"],
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ats.status_code == 200
    data = ats.json()["data"]
    assert 0 <= data["overall_score"] <= 100
    assert "python" in data["matched_skills"]
    assert "kubernetes" in data["missing_skills"]


def test_jobs_ats_pipeline_and_notifications(client):
    hr_token = make_token("hr-1")
    student_token = make_token("student-1")

    job_res = client.post(
        "/api/v1/jobs",
        json={
            "title": "Junior AI Engineer",
            "company_name": "TechCorp",
            "description": "Build FastAPI services and scikit-learn ML pipelines.",
            "required_skills": ["python", "fastapi", "scikit-learn"],
            "location": "Lahore",
            "job_type": "full_time",
            "remote_type": "hybrid",
        },
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["data"]["id"]

    apply_res = client.post(
        f"/api/v1/jobs/{job_id}/apply",
        json={
            "resume_text": "Bachelor in Computer Science. Experience in Python, FastAPI, scikit-learn, Docker.",
            "cover_letter": "Excited to join TechCorp!",
        },
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert apply_res.status_code == 201
    app_data = apply_res.json()["data"]
    assert app_data["ai_score"] > 0

    # Recruiter updates status -> student gets notification
    upd = client.patch(
        f"/api/v1/jobs/applications/{app_data['id']}/status",
        json={"status": "shortlisted", "recruiter_notes": "Strong Python & FastAPI match."},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["status"] == "shortlisted"

    notif = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {student_token}"})
    assert notif.status_code == 200
    assert notif.json()["data"]["unread_count"] >= 1


def test_csp_interview_scheduler(client):
    hr_token = make_token("hr-1")
    res = client.post(
        "/api/v1/scheduler/solve",
        json={
            "slot_order": ["Mon-10:00", "Mon-11:00"],
            "candidates": [
                {"candidate_id": "c1", "candidate_name": "Ayesha", "rank": 1, "available_slots": ["Mon-10:00", "Mon-11:00"], "rounds": ["technical"]},
                {"candidate_id": "c2", "candidate_name": "Bilal", "rank": 2, "available_slots": ["Mon-10:00", "Mon-11:00"], "rounds": ["technical"]},
            ],
            "interviewers": [
                {"interviewer_id": "i1", "name": "Dr. Tariq", "qualified_rounds": ["technical"], "available_slots": ["Mon-10:00", "Mon-11:00"]},
            ],
            "rooms": [
                {"room_id": "r1", "name": "Room A", "available_slots": ["Mon-10:00", "Mon-11:00"]},
            ],
        },
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["status"] == "solved"
    assert data["conflicts"] == 0
    assert data["scheduled_count"] == 2


def test_mock_interview_and_readiness_analytics(client):
    student_token = make_token("student-1")
    start = client.post(
        "/api/v1/interviews/start",
        json={"target_role": "Backend Developer", "skills": ["python", "fastapi", "sql"], "num_questions": 3},
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert start.status_code == 201
    session = start.json()["data"]
    sid = session["id"]

    for q in session["questions"]:
        ans = client.post(
            f"/api/v1/interviews/{sid}/answer",
            json={
                "question_id": q["question_id"],
                "answer_text": "In my previous project, I used Python, FastAPI, Pydantic, and SQL indexes to optimize performance because the query latency was high, resulting in a 50% speedup.",
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert ans.status_code == 200
        assert 1.0 <= ans.json()["data"]["score"] <= 10.0

    detail = client.get(f"/api/v1/interviews/{sid}", headers={"Authorization": f"Bearer {student_token}"})
    assert detail.status_code == 200
    assert detail.json()["data"]["session"]["status"] == "completed"

    readiness = client.get("/api/v1/analytics/readiness", headers={"Authorization": f"Bearer {student_token}"})
    assert readiness.status_code == 200
    assert readiness.json()["data"]["readiness_index"] > 0

    what_if = client.post(
        "/api/v1/analytics/placement-what-if",
        json={
            "baseline": {
                "cgpa": 6.5, "internships": 0, "projects": 1, "certifications": 0,
                "aptitude_score": 60, "soft_skills_rating": 3.0,
                "extracurricular_activities": "No", "placement_training": "No",
                "ssc_marks": 65, "hsc_marks": 65,
            },
            "simulated": {
                "cgpa": 8.8, "internships": 2, "projects": 4, "certifications": 3,
                "aptitude_score": 88, "soft_skills_rating": 4.6,
                "extracurricular_activities": "Yes", "placement_training": "Yes",
                "ssc_marks": 85, "hsc_marks": 85,
            },
        },
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert what_if.status_code == 200
    assert "probability_delta_pct" in what_if.json()["data"]


def test_security_headers_and_rate_limiting(client):
    res = client.get("/api/v1/health")
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"

    # Trigger login rate limit (10/min)
    for _ in range(10):
        client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "bad"})
    limited = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "bad"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"


def test_university_verification_and_messaging_and_recruiter_tools(client):
    student_token = make_token("student-1")
    officer_token = make_token("officer-1")
    hr_token = make_token("hr-1")
    outsider_token = make_token("student-2")

    # 1. University verification flow
    sub = client.post(
        "/api/v1/university/verify-request",
        json={
            "university_name": "FAST NUCES",
            "degree": "BS Computer Science",
            "student_id_number": "21L-1234",
            "batch_year": 2025,
            "cgpa": 3.65,
        },
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert sub.status_code == 201

    rev = client.post(
        "/api/v1/university/verifications/student-1/review",
        json={"decision": "approved", "remarks": "Verified against registrar records."},
        headers={"Authorization": f"Bearer {officer_token}"},
    )
    assert rev.status_code == 200
    assert rev.json()["data"]["status"] == "approved"

    # 2. AI Job Description generator + Job + Application + Messaging + CSV Export + Recruiter Overview
    jd = client.post(
        "/api/v1/jobs/ai-description",
        json={
            "title": "MLOps Engineer",
            "company_name": "CloudAI",
            "required_skills": ["python", "docker", "fastapi"],
        },
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert jd.status_code == 200
    assert "MLOps Engineer" in jd.json()["data"]["description"]

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "MLOps Engineer",
            "company_name": "CloudAI",
            "description": jd.json()["data"]["description"],
            "required_skills": ["python", "docker", "fastapi"],
        },
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert job.status_code == 201
    job_id = job.json()["data"]["id"]

    app_res = client.post(
        f"/api/v1/jobs/{job_id}/apply",
        json={"resume_text": "BS CS graduate skilled in Python, Docker, FastAPI, PostgreSQL."},
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert app_res.status_code == 201
    app_id = app_res.json()["data"]["id"]

    # Messaging between recruiter and student
    conv = client.post(
        "/api/v1/messaging/conversations",
        json={"application_id": app_id},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert conv.status_code == 201
    conv_id = conv.json()["data"]["id"]

    msg = client.post(
        f"/api/v1/messaging/conversations/{conv_id}/messages",
        json={"body": "Hi! Are you available for a technical screen this week?"},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert msg.status_code == 201

    # Outsider gets 404 (prevents ID enumeration)
    outsider_read = client.get(
        f"/api/v1/messaging/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {outsider_token}"},
    )
    assert outsider_read.status_code == 404

    # Student sees unread count = 1
    unread = client.get("/api/v1/messaging/unread-count", headers={"Authorization": f"Bearer {student_token}"})
    assert unread.status_code == 200
    assert unread.json()["data"]["unread_count"] == 1

    # CSV Export & Recruiter Overview
    csv_res = client.get(f"/api/v1/jobs/{job_id}/export", headers={"Authorization": f"Bearer {hr_token}"})
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]

    overview = client.get("/api/v1/analytics/recruiter-overview", headers={"Authorization": f"Bearer {hr_token}"})
    assert overview.status_code == 200
    assert overview.json()["data"]["total_applications"] == 1


def test_batch_ranking_comparison_companies_coach_and_quizzes(client):
    hr_token = make_token("hr-1")
    student1_token = make_token("student-1")
    student2_token = make_token("student-2")
    officer_token = make_token("officer-1")

    # Company profile
    comp = client.put(
        "/api/v1/companies/me",
        json={
            "company_name": "TalentIQ Labs",
            "industry": "AI & Software",
            "website": "https://talentiq.example.com",
            "headquarters": "Islamabad",
            "company_size": "51-200",
            "description": "Building AI-powered career intelligence tools.",
        },
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert comp.status_code == 200
    assert comp.json()["data"]["company_name"] == "TalentIQ Labs"

    # Job + 2 applicants -> shared TF-IDF rank-all -> compare -> bulk status
    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Senior Python Engineer",
            "company_name": "TalentIQ Labs",
            "description": "Build FastAPI backends with PostgreSQL, Docker, and scikit-learn.",
            "required_skills": ["python", "fastapi", "postgresql", "docker"],
        },
        headers={"Authorization": f"Bearer {hr_token}"},
    ).json()["data"]

    app1 = client.post(
        f"/api/v1/jobs/{job['id']}/apply",
        json={"resume_text": "BS CS. Experience: Python, FastAPI, PostgreSQL, Docker, scikit-learn."},
        headers={"Authorization": f"Bearer {student1_token}"},
    ).json()["data"]
    app2 = client.post(
        f"/api/v1/jobs/{job['id']}/apply",
        json={"resume_text": "Experience: HTML, CSS, JavaScript frontend."},
        headers={"Authorization": f"Bearer {student2_token}"},
    ).json()["data"]

    ranked = client.post(f"/api/v1/jobs/{job['id']}/rank-all", headers={"Authorization": f"Bearer {hr_token}"})
    assert ranked.status_code == 200
    rlist = ranked.json()["data"]["rankings"]
    assert rlist[0]["rank"] == 1
    assert rlist[0]["application_id"] == app1["id"]

    cmp = client.post(
        f"/api/v1/jobs/{job['id']}/compare-candidates",
        json={"application_ids": [app1["id"], app2["id"]]},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert cmp.status_code == 200
    assert len(cmp.json()["data"]["candidates"]) == 2

    bulk = client.patch(
        "/api/v1/jobs/applications/bulk-status",
        json={"application_ids": [app1["id"]], "status": "shortlisted"},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["data"]["updated_count"] == 1

    # Skill assessment quiz + badge + verified talent directory
    quiz = client.post(
        "/api/v1/assessments/submit",
        json={"topic": "python", "answers": {"1": 1, "2": 1, "3": 2}},
        headers={"Authorization": f"Bearer {student1_token}"},
    )
    assert quiz.status_code == 200
    assert quiz.json()["data"]["passed"] is True

    client.post(
        "/api/v1/university/verify-request",
        json={
            "university_name": "NUST",
            "degree": "BS Software Engineering",
            "student_id_number": "2021-NUST-99",
            "batch_year": 2025,
            "cgpa": 3.8,
        },
        headers={"Authorization": f"Bearer {student1_token}"},
    )
    client.post(
        "/api/v1/university/verifications/student-1/review",
        json={"decision": "approved"},
        headers={"Authorization": f"Bearer {officer_token}"},
    )

    talent = client.get("/api/v1/companies/talent-directory?q=python", headers={"Authorization": f"Bearer {hr_token}"})
    assert talent.status_code == 200
    assert len(talent.json()["data"]) == 1
    assert "python" in talent.json()["data"][0]["verified_badges"]

    # AI Career Coach & Bullet Rewriter
    coach = client.post(
        "/api/v1/coach/chat",
        json={"message": "Who are the top candidates?", "job_id": job["id"]},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert coach.status_code == 200
    assert "Top candidates" in coach.json()["data"]["reply"]

    bullet = client.post(
        "/api/v1/coach/improve-bullet",
        json={"bullet": "Built REST APIs using FastAPI", "target_role": "Backend Engineer"},
        headers={"Authorization": f"Bearer {student1_token}"},
    )
    assert bullet.status_code == 200
    assert len(bullet.json()["data"]["improved_options"]) == 3
