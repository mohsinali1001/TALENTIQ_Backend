"""Pydantic schemas for Placement (10 fields) and Attrition (28 fields) predictions (BE-10)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PlacementPredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cgpa: float = Field(ge=0.0, le=10.0)
    internships: int = Field(ge=0, le=10)
    projects: int = Field(ge=0, le=20)
    certifications: int = Field(ge=0, le=20)
    aptitude_score: int = Field(ge=0, le=100)
    soft_skills_rating: float = Field(ge=0.0, le=5.0)
    extracurricular_activities: Literal["Yes", "No"]
    placement_training: Literal["Yes", "No"]
    ssc_marks: int = Field(ge=0, le=100)
    hsc_marks: int = Field(ge=0, le=100)


class AttritionPredictRequest(BaseModel):
    """28 approved fields (Gender, MaritalStatus, EmployeeNumber, and identifiers forbidden)."""

    model_config = ConfigDict(extra="forbid")

    # Background
    age: int = Field(ge=18, le=65)
    education: int = Field(ge=1, le=5)
    education_field: Literal[
        "Life Sciences",
        "Medical",
        "Marketing",
        "Technical Degree",
        "Other",
        "Human Resources",
    ]

    # Job
    department: Literal["Research & Development", "Sales", "Human Resources"]
    job_role: Literal[
        "Sales Executive",
        "Research Scientist",
        "Laboratory Technician",
        "Manufacturing Director",
        "Healthcare Representative",
        "Manager",
        "Sales Representative",
        "Research Director",
        "Human Resources",
    ]
    job_level: int = Field(ge=1, le=5)
    business_travel: Literal["Non-Travel", "Travel_Rarely", "Travel_Frequently"]
    over_time: Literal["Yes", "No"]
    distance_from_home: int = Field(ge=0, le=100)

    # Compensation
    monthly_income: int = Field(ge=0, le=50000)
    daily_rate: int = Field(ge=0, le=5000)
    hourly_rate: int = Field(ge=0, le=500)
    monthly_rate: int = Field(ge=0, le=50000)
    percent_salary_hike: int = Field(ge=0, le=100)
    stock_option_level: int = Field(ge=0, le=3)

    # Experience
    total_working_years: int = Field(ge=0, le=50)
    num_companies_worked: int = Field(ge=0, le=20)
    years_at_company: int = Field(ge=0, le=50)
    years_in_current_role: int = Field(ge=0, le=50)
    years_since_last_promotion: int = Field(ge=0, le=50)
    years_with_curr_manager: int = Field(ge=0, le=50)
    training_times_last_year: int = Field(ge=0, le=20)

    # Ratings (1-4)
    environment_satisfaction: int = Field(ge=1, le=4)
    job_involvement: int = Field(ge=1, le=4)
    job_satisfaction: int = Field(ge=1, le=4)
    relationship_satisfaction: int = Field(ge=1, le=4)
    work_life_balance: int = Field(ge=1, le=4)
    performance_rating: int = Field(ge=1, le=4)

    @model_validator(mode="after")
    def validate_cross_field_rules(self) -> "AttritionPredictRequest":
        errors: list[str] = []
        if self.years_at_company > self.total_working_years:
            errors.append("years_at_company must be <= total_working_years")
        if self.years_in_current_role > self.years_at_company:
            errors.append("years_in_current_role must be <= years_at_company")
        if self.years_since_last_promotion > self.years_at_company:
            errors.append("years_since_last_promotion must be <= years_at_company")
        if self.years_with_curr_manager > self.years_at_company:
            errors.append("years_with_curr_manager must be <= years_at_company")
        if self.total_working_years > (self.age - 15):
            errors.append("total_working_years must be <= age - 15")
        if errors:
            raise ValueError("; ".join(errors))
        return self
