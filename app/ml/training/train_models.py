"""Offline training script for TalentIQ placement and attrition models (RT-01..RT-09).

Run from repository root:
    python backend/app/ml/training/train_models.py
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

RANDOM_STATE = 42
REPO_ROOT = Path(__file__).resolve().parents[4]
ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"
MIGRATIONS_DIR = REPO_ROOT / "supabase" / "migrations"


def _eval_binary(y_true: pd.Series, y_pred: np.ndarray, pos_label: str) -> dict[str, Any]:
    neg_label = [lbl for lbl in sorted(y_true.unique()) if lbl != pos_label][0]
    cm = confusion_matrix(y_true, y_pred, labels=[neg_label, pos_label]).tolist()
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "positive_label": pos_label,
        "precision": round(float(precision_score(y_true, y_pred, pos_label=pos_label, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, pos_label=pos_label, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, pos_label=pos_label, zero_division=0)), 4),
        "per_class": {
            pos_label: {
                "precision": round(float(precision_score(y_true, y_pred, pos_label=pos_label, zero_division=0)), 4),
                "recall": round(float(recall_score(y_true, y_pred, pos_label=pos_label, zero_division=0)), 4),
                "f1": round(float(f1_score(y_true, y_pred, pos_label=pos_label, zero_division=0)), 4),
            },
            neg_label: {
                "precision": round(float(precision_score(y_true, y_pred, pos_label=neg_label, zero_division=0)), 4),
                "recall": round(float(recall_score(y_true, y_pred, pos_label=neg_label, zero_division=0)), 4),
                "f1": round(float(f1_score(y_true, y_pred, pos_label=neg_label, zero_division=0)), 4),
            },
        },
        "confusion_matrix": {
            "labels": [neg_label, pos_label],
            "matrix": cm,
        },
        "test_rows": int(len(y_true)),
    }


def _build_preprocessor(numeric_cols: list[str], categorical_cols: list[str]) -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), numeric_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_cols),
        ],
        remainder="drop",
    )


def train_placement() -> dict[str, Any]:
    csv_path = REPO_ROOT / "student placement model" / "student_placement.csv"
    df_raw = pd.read_csv(csv_path)
    raw_rows = len(df_raw)
    df = df_raw.drop_duplicates().reset_index(drop=True)
    duplicates_removed = raw_rows - len(df)

    target_col = "PlacementStatus"
    X = df.drop(columns=[target_col])
    y = df[target_col]

    categorical_cols = ["ExtracurricularActivities", "PlacementTraining"]
    numeric_cols = [c for c in X.columns if c not in categorical_cols]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=RANDOM_STATE
    )

    candidates = {
        "Logistic Regression": LogisticRegression(max_iter=1000, random_state=RANDOM_STATE),
        "Decision Tree": DecisionTreeClassifier(max_depth=8, min_samples_leaf=10, random_state=RANDOM_STATE),
        "KNN": KNeighborsClassifier(n_neighbors=7),
    }

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    comparison: list[dict[str, Any]] = []
    trained_pipelines: dict[str, Pipeline] = {}

    for name, clf in candidates.items():
        pipe = Pipeline([
            ("preprocessor", _build_preprocessor(numeric_cols, categorical_cols)),
            ("classifier", clf),
        ])
        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_test)
        metrics = _eval_binary(y_test, y_pred, pos_label="Placed")
        cv_f1 = cross_val_score(
            pipe, X_train, y_train, cv=cv, scoring="f1_macro"
        )
        comparison.append({
            "algorithm": name,
            "accuracy": metrics["accuracy"],
            "precision_placed": metrics["precision"],
            "recall_placed": metrics["recall"],
            "f1_placed": metrics["f1"],
            "cv5_macro_f1_mean": round(float(cv_f1.mean()), 4),
        })
        trained_pipelines[name] = pipe

    # DD-01: Select by F1(Placed); if close (within 0.01), prefer Logistic Regression or Decision Tree
    best_f1 = max(row["f1_placed"] for row in comparison)
    interpretable = [r for r in comparison if r["algorithm"] in ("Logistic Regression", "Decision Tree") and (best_f1 - r["f1_placed"]) <= 0.015]
    if interpretable:
        winner_row = max(interpretable, key=lambda r: r["f1_placed"])
    else:
        winner_row = max(comparison, key=lambda r: r["f1_placed"])

    winner_name = winner_row["algorithm"]
    winner_pipe = trained_pipelines[winner_name]
    winner_pred = winner_pipe.predict(X_test)
    winner_metrics = _eval_binary(y_test, winner_pred, pos_label="Placed")
    winner_metrics["duplicates_removed"] = duplicates_removed

    artifact_name = "placement_v1.joblib"
    joblib.dump(winner_pipe, ARTIFACTS_DIR / artifact_name)

    api_map = {
        "CGPA": "cgpa",
        "Internships": "internships",
        "Projects": "projects",
        "Workshops/Certifications": "certifications",
        "AptitudeTestScore": "aptitude_score",
        "SoftSkillsRating": "soft_skills_rating",
        "ExtracurricularActivities": "extracurricular_activities",
        "PlacementTraining": "placement_training",
        "SSC_Marks": "ssc_marks",
        "HSC_Marks": "hsc_marks",
    }
    hard_limits = {
        "cgpa": [0.0, 10.0],
        "internships": [0, 10],
        "projects": [0, 20],
        "certifications": [0, 20],
        "aptitude_score": [0, 100],
        "soft_skills_rating": [0.0, 5.0],
        "ssc_marks": [0, 100],
        "hsc_marks": [0, 100],
    }

    fields = []
    for col in X.columns:
        api_name = api_map[col]
        if col in numeric_cols:
            fields.append({
                "api_field": api_name,
                "dataset_column": col,
                "type": "float" if col in ("CGPA", "SoftSkillsRating") else "int",
                "hard_range": hard_limits[api_name],
                "trained_range": [round(float(X[col].min()), 2), round(float(X[col].max()), 2)],
            })
        else:
            fields.append({
                "api_field": api_name,
                "dataset_column": col,
                "type": "enum",
                "allowed_values": sorted(X[col].unique().tolist()),
            })

    # 6 golden test rows from test split
    golden_rows = []
    for idx in X_test.index[:6]:
        row_dict = {api_map[k]: (float(v) if isinstance(v, (np.floating, float)) else int(v) if isinstance(v, (np.integer, int)) else str(v)) for k, v in X_test.loc[idx].items()}
        expected_label = str(winner_pipe.predict(X_test.loc[[idx]])[0])
        golden_rows.append({"input": row_dict, "expected_label": expected_label})

    meta = {
        "model_key": "placement",
        "version": "1.0.0",
        "algorithm": winner_name,
        "artifact_name": artifact_name,
        "sklearn_version": sklearn.__version__,
        "trained_at": date.today().isoformat(),
        "dataset_name": "Student Placement Dataset (student_placement.csv)",
        "dataset_rows": int(len(df)),
        "feature_schema": {
            "column_order": list(X.columns),
            "api_to_dataset": {v: k for k, v in api_map.items()},
            "fields": fields,
        },
        "metrics": winner_metrics,
        "comparison": comparison,
        "limitations": (
            "Trained on 7,182 deduplicated synthetic/academic records with narrow feature ranges "
            "(e.g., CGPA 6.5-9.1, Aptitude 60-90). Out-of-range inputs trigger warnings. "
            "Predictions are statistical estimates, not placement guarantees."
        ),
        "golden_rows": golden_rows,
    }
    (ARTIFACTS_DIR / "placement_v1.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def train_attrition() -> dict[str, Any]:
    csv_path = REPO_ROOT / "Employee Attrition Prediction" / "WA_Fn-UseC_-HR-Employee-Attrition.csv"
    df = pd.read_csv(csv_path)

    drop_always = ["EmployeeNumber", "EmployeeCount", "StandardHours", "Over18"]
    target_col = "Attrition"

    # Baseline WITH Gender and MaritalStatus (RT-07)
    X_with = df.drop(columns=drop_always + [target_col])
    y = df[target_col]
    cat_with = X_with.select_dtypes(include=["object", "string"]).columns.tolist()
    num_with = [c for c in X_with.columns if c not in cat_with]
    Xw_tr, Xw_te, yw_tr, yw_te = train_test_split(X_with, y, test_size=0.20, stratify=y, random_state=RANDOM_STATE)
    pipe_with = Pipeline([
        ("preprocessor", _build_preprocessor(num_with, cat_with)),
        ("classifier", LogisticRegression(C=0.1, max_iter=1000, class_weight={"No": 1, "Yes": 3}, random_state=RANDOM_STATE)),
    ])
    pipe_with.fit(Xw_tr, yw_tr)
    before_metrics = _eval_binary(yw_te, pipe_with.predict(Xw_te), pos_label="Yes")

    # Fair model WITHOUT Gender and MaritalStatus (DD-02)
    X = df.drop(columns=drop_always + ["Gender", "MaritalStatus", target_col])
    cat_cols = X.select_dtypes(include=["object", "string"]).columns.tolist()
    num_cols = [c for c in X.columns if c not in cat_cols]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, stratify=y, random_state=RANDOM_STATE)
    pipe = Pipeline([
        ("preprocessor", _build_preprocessor(num_cols, cat_cols)),
        ("classifier", LogisticRegression(C=0.1, max_iter=1000, class_weight={"No": 1, "Yes": 3}, random_state=RANDOM_STATE)),
    ])
    pipe.fit(X_train, y_train)
    after_metrics = _eval_binary(y_test, pipe.predict(X_test), pos_label="Yes")

    artifact_name = "attrition_v1.joblib"
    joblib.dump(pipe, ARTIFACTS_DIR / artifact_name)

    api_map = {
        "Age": "age",
        "BusinessTravel": "business_travel",
        "DailyRate": "daily_rate",
        "Department": "department",
        "DistanceFromHome": "distance_from_home",
        "Education": "education",
        "EducationField": "education_field",
        "EnvironmentSatisfaction": "environment_satisfaction",
        "HourlyRate": "hourly_rate",
        "JobInvolvement": "job_involvement",
        "JobLevel": "job_level",
        "JobRole": "job_role",
        "JobSatisfaction": "job_satisfaction",
        "MonthlyIncome": "monthly_income",
        "MonthlyRate": "monthly_rate",
        "NumCompaniesWorked": "num_companies_worked",
        "OverTime": "over_time",
        "PercentSalaryHike": "percent_salary_hike",
        "PerformanceRating": "performance_rating",
        "RelationshipSatisfaction": "relationship_satisfaction",
        "StockOptionLevel": "stock_option_level",
        "TotalWorkingYears": "total_working_years",
        "TrainingTimesLastYear": "training_times_last_year",
        "WorkLifeBalance": "work_life_balance",
        "YearsAtCompany": "years_at_company",
        "YearsInCurrentRole": "years_in_current_role",
        "YearsSinceLastPromotion": "years_since_last_promotion",
        "YearsWithCurrManager": "years_with_curr_manager",
    }

    fields = []
    for col in X.columns:
        api_name = api_map[col]
        if col in num_cols:
            fields.append({
                "api_field": api_name,
                "dataset_column": col,
                "type": "int",
                "trained_range": [int(X[col].min()), int(X[col].max())],
            })
        else:
            fields.append({
                "api_field": api_name,
                "dataset_column": col,
                "type": "enum",
                "allowed_values": sorted(X[col].unique().tolist()),
            })

    golden_rows = []
    for idx in X_test.index[:6]:
        row_dict = {api_map[k]: (int(v) if isinstance(v, (np.integer, int)) else str(v)) for k, v in X_test.loc[idx].items()}
        expected_label = str(pipe.predict(X_test.loc[[idx]])[0])
        golden_rows.append({"input": row_dict, "expected_label": expected_label})

    meta = {
        "model_key": "attrition",
        "version": "1.0.0",
        "algorithm": "Logistic Regression",
        "artifact_name": artifact_name,
        "sklearn_version": sklearn.__version__,
        "trained_at": date.today().isoformat(),
        "dataset_name": "IBM HR Analytics Employee Attrition (WA_Fn-UseC_-HR-Employee-Attrition.csv)",
        "dataset_rows": int(len(df)),
        "feature_schema": {
            "column_order": list(X.columns),
            "api_to_dataset": {v: k for k, v in api_map.items()},
            "fields": fields,
        },
        "metrics": after_metrics,
        "comparison": [
            {"variant": "Before removing Gender & MaritalStatus (30 features)", **{k: before_metrics[k] for k in ("accuracy", "precision", "recall", "f1")}},
            {"variant": "After removing Gender & MaritalStatus (28 features)", **{k: after_metrics[k] for k in ("accuracy", "precision", "recall", "f1")}},
        ],
        "limitations": (
            "Trained on 1,470 IBM HR synthetic rows with 16.1% positive class (Yes). "
            "Gender and MaritalStatus were excluded for fairness. Precision on Yes is ~0.51, "
            "meaning roughly half of positive alerts are false alarms. Statistical estimate only; never use for HR decisions."
        ),
        "golden_rows": golden_rows,
    }
    (ARTIFACTS_DIR / "attrition_v1.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def write_model_registry_sql(metas: list[dict[str, Any]]) -> None:
    lines = [
        "-- TalentIQ 005_seed_models.sql",
        "-- Generated automatically by backend/app/ml/training/train_models.py (DB-31).",
        "",
    ]
    for m in metas:
        feat_json = json.dumps(m["feature_schema"]).replace("'", "''")
        metrics_json = json.dumps(m["metrics"]).replace("'", "''")
        comp_json = json.dumps(m["comparison"]).replace("'", "''")
        lim = m["limitations"].replace("'", "''")
        lines.append(f"""INSERT INTO public.model_registry (
    model_key, version, algorithm, artifact_name, sklearn_version,
    trained_at, dataset_name, dataset_rows, feature_schema, metrics,
    comparison, limitations, is_active
) VALUES (
    '{m["model_key"]}',
    '{m["version"]}',
    '{m["algorithm"]}',
    '{m["artifact_name"]}',
    '{m["sklearn_version"]}',
    '{m["trained_at"]}',
    '{m["dataset_name"].replace("'", "''")}',
    {m["dataset_rows"]},
    '{feat_json}'::jsonb,
    '{metrics_json}'::jsonb,
    '{comp_json}'::jsonb,
    '{lim}',
    true
)
ON CONFLICT (model_key, version) DO UPDATE SET
    algorithm = EXCLUDED.algorithm,
    artifact_name = EXCLUDED.artifact_name,
    sklearn_version = EXCLUDED.sklearn_version,
    trained_at = EXCLUDED.trained_at,
    dataset_name = EXCLUDED.dataset_name,
    dataset_rows = EXCLUDED.dataset_rows,
    feature_schema = EXCLUDED.feature_schema,
    metrics = EXCLUDED.metrics,
    comparison = EXCLUDED.comparison,
    limitations = EXCLUDED.limitations,
    is_active = EXCLUDED.is_active;
""")
    (MIGRATIONS_DIR / "005_seed_models.sql").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    MIGRATIONS_DIR.mkdir(parents=True, exist_ok=True)
    p_meta = train_placement()
    a_meta = train_attrition()
    write_model_registry_sql([p_meta, a_meta])
    print("Placement winner:", p_meta["algorithm"], "F1:", p_meta["metrics"]["f1"])
    print("Attrition:", a_meta["algorithm"], "F1:", a_meta["metrics"]["f1"])
    print("Saved artifacts and 005_seed_models.sql successfully.")


if __name__ == "__main__":
    main()
