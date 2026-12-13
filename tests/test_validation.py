"""Validation tests for placement limits, attrition cross-field rules, and forbidden fields."""
from __future__ import annotations

from tests.conftest import make_token


VALID_PLACEMENT = {
    "cgpa": 8.0,
    "internships": 1,
    "projects": 2,
    "certifications": 2,
    "aptitude_score": 78,
    "soft_skills_rating": 4.2,
    "extracurricular_activities": "Yes",
    "placement_training": "Yes",
    "ssc_marks": 80,
    "hsc_marks": 78,
}

VALID_ATTRITION = {
    "age": 32,
    "education": 3,
    "education_field": "Life Sciences",
    "department": "Research & Development",
    "job_role": "Research Scientist",
    "job_level": 2,
    "business_travel": "Travel_Rarely",
    "over_time": "No",
    "distance_from_home": 5,
    "monthly_income": 6000,
    "daily_rate": 800,
    "hourly_rate": 65,
    "monthly_rate": 15000,
    "percent_salary_hike": 14,
    "stock_option_level": 1,
    "total_working_years": 8,
    "num_companies_worked": 2,
    "years_at_company": 5,
    "years_in_current_role": 3,
    "years_since_last_promotion": 1,
    "years_with_curr_manager": 3,
    "training_times_last_year": 3,
    "environment_satisfaction": 3,
    "job_involvement": 3,
    "job_satisfaction": 3,
    "relationship_satisfaction": 3,
    "work_life_balance": 3,
    "performance_rating": 3,
}


def test_placement_boundary_and_invalid_values(client):
    headers = {"Authorization": f"Bearer {make_token('student-1')}"}

    # At boundary -> 200
    at_limit = {**VALID_PLACEMENT, "cgpa": 10.0, "internships": 0, "ssc_marks": 100}
    res_ok = client.post("/api/v1/placement/predict", json=at_limit, headers=headers)
    assert res_ok.status_code == 200

    # Above/below -> 422
    for bad_patch in [
        {"cgpa": -0.1},
        {"cgpa": 10.1},
        {"internships": 11},
        {"projects": -1},
        {"aptitude_score": 101},
        {"soft_skills_rating": 5.5},
        {"extracurricular_activities": "Maybe"},
        {"unknown_field": 123},
    ]:
        res_bad = client.post(
            "/api/v1/placement/predict",
            json={**VALID_PLACEMENT, **bad_patch},
            headers=headers,
        )
        assert res_bad.status_code == 422
        body = res_bad.json()
        assert body["success"] is False
        assert body["error"]["code"] == "VALIDATION_ERROR"


def test_attrition_cross_field_and_forbidden_fields(client):
    headers = {"Authorization": f"Bearer {make_token('hr-1')}"}

    # All 5 cross-field rules
    violations = [
        {"years_at_company": 10, "total_working_years": 8},
        {"years_in_current_role": 6, "years_at_company": 5},
        {"years_since_last_promotion": 6, "years_at_company": 5},
        {"years_with_curr_manager": 6, "years_at_company": 5},
        {"age": 20, "total_working_years": 6, "years_at_company": 2, "years_in_current_role": 1, "years_since_last_promotion": 0, "years_with_curr_manager": 1},
    ]
    for patch in violations:
        res = client.post("/api/v1/attrition/predict", json={**VALID_ATTRITION, **patch}, headers=headers)
        assert res.status_code == 422

    # Forbidden fields (Gender, MaritalStatus, EmployeeNumber)
    for forbidden in [{"gender": "Male"}, {"marital_status": "Single"}, {"employee_number": 999}]:
        res = client.post("/api/v1/attrition/predict", json={**VALID_ATTRITION, **forbidden}, headers=headers)
        assert res.status_code == 422
