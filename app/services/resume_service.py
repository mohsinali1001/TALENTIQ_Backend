"""AI Resume Parser & TF-IDF ATS Job-Match Scorer."""
from __future__ import annotations

import io
import re
from typing import Any

from fastapi import status
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.exceptions import AppError

MAX_RESUME_BYTES = 10 * 1024 * 1024  # 10 MB

SKILL_DICTIONARY: dict[str, list[str]] = {
    "Programming": [
        "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust", "php", "ruby", "kotlin",
    ],
    "Web": [
        "react", "next.js", "vue", "angular", "html", "css", "tailwind", "fastapi", "django", "flask", "node.js", "express",
    ],
    "AI/ML": [
        "machine learning", "deep learning", "scikit-learn", "tensorflow", "pytorch", "nlp", "computer vision",
        "pandas", "numpy", "llm", "langchain", "rag", "hugging face", "xgboost", "transformers",
    ],
    "Cloud": [
        "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd", "github actions", "linux", "nginx",
    ],
    "Databases": [
        "postgresql", "mysql", "mongodb", "redis", "supabase", "firebase", "sqlite", "sql", "dynamodb",
    ],
    "Tools": [
        "git", "github", "jira", "postman", "pytest", "figma", "vs code", "swagger", "openapi", "graphql",
    ],
    "Data": [
        "power bi", "tableau", "excel", "spark", "airflow", "etl", "data analysis", "statistics",
    ],
}

ALL_SKILLS: list[str] = sorted({s for group in SKILL_DICTIONARY.values() for s in group})

SECTION_HEADERS = {
    "education": ("education", "academic", "qualifications", "degrees"),
    "experience": ("experience", "work history", "employment", "internships", "career history"),
    "certifications": ("certifications", "certificates", "licenses", "courses"),
    "projects": ("projects", "key projects", "academic projects", "personal projects"),
}

RELEVANT_FIELDS = (
    "computer science", "software", "engineering", "information technology", "it",
    "data science", "artificial intelligence", "ai", "mathematics", "statistics",
)


def extract_pdf_text(file_bytes: bytes) -> str:
    if len(file_bytes) > MAX_RESUME_BYTES:
        raise AppError(status.HTTP_413_CONTENT_TOO_LARGE, "FILE_TOO_LARGE", "Resume PDF exceeds 10 MB limit.")
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
    except Exception as exc:
        raise AppError(status.HTTP_400_BAD_REQUEST, "INVALID_PDF", f"Could not read PDF file: {exc}") from exc

    if len(text) < 20:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "EMPTY_RESUME",
            "Could not extract readable text from the PDF.",
        )
    return text


def extract_skills(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for skill in ALL_SKILLS:
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            found.append(skill)
    return found


def _extract_sections(text: str) -> dict[str, str]:
    lines = [line.strip() for line in text.splitlines()]
    sections: dict[str, list[str]] = {k: [] for k in SECTION_HEADERS}
    current: str | None = None

    for line in lines:
        clean = re.sub(r"[^a-zA-Z ]", "", line).strip().lower()
        matched_header = None
        if 2 <= len(clean) <= 35:
            for sec, aliases in SECTION_HEADERS.items():
                if any(clean == a or clean.startswith(a + " ") for a in aliases):
                    matched_header = sec
                    break
        if matched_header:
            current = matched_header
            continue
        if current and line:
            sections[current].append(line)

    return {k: "\n".join(v) for k, v in sections.items()}


def parse_resume_text(text: str, filename: str | None = None) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    email_match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    phone_match = re.search(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)?\d{3}[\s.-]?\d{4}", text)

    name = None
    for ln in lines[:6]:
        if "@" in ln or re.search(r"\d{4}", ln):
            continue
        words = ln.split()
        if 2 <= len(words) <= 5 and len(ln) <= 50:
            name = ln
            break

    skills = extract_skills(text)
    sections = _extract_sections(text)

    return {
        "filename": filename,
        "name": name,
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0) if phone_match else None,
        "skills": skills,
        "skills_count": len(skills),
        "sections": sections,
        "raw_text_length": len(text),
    }


def _tfidf_similarity(doc_a: str, doc_b: str) -> float:
    if not doc_a.strip() or not doc_b.strip():
        return 0.0
    try:
        vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=5000, sublinear_tf=True)
        matrix = vec.fit_transform([doc_a, doc_b])
        sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
        return min(round(sim * 3.0 * 100.0, 2), 100.0)
    except ValueError:
        return 0.0


def _score_education(edu_text: str, full_text: str) -> float:
    combined = (edu_text + "\n" + full_text).lower()
    if any(k in combined for k in ("phd", "ph.d", "doctorate")):
        base = 100.0
    elif any(k in combined for k in ("master", "m.sc", "msc", "ms ", "m.tech", "mba")):
        base = 90.0
    elif any(k in combined for k in ("bachelor", "b.sc", "bsc", "bs ", "b.tech", "b.e.", "undergraduate")):
        base = 75.0
    elif edu_text.strip():
        base = 40.0
    else:
        base = 30.0

    bonus = 10.0 if any(f in combined for f in RELEVANT_FIELDS) else 0.0
    return min(base + bonus, 100.0)


def _score_certifications(cert_text: str, required_skills: list[str]) -> float:
    if not cert_text.strip():
        return 0.0
    lines = [ln for ln in cert_text.splitlines() if ln.strip()]
    line_score = min(len(lines) * 20.0, 60.0)
    lowered = cert_text.lower()
    relevant = sum(1 for s in required_skills if s.lower() in lowered)
    rel_score = min(relevant * 20.0, 40.0)
    return min(line_score + rel_score, 100.0)


def score_resume_against_job(
    resume_text: str,
    job_title: str,
    job_description: str,
    required_skills: list[str] | None = None,
) -> dict[str, Any]:
    parsed = parse_resume_text(resume_text)
    candidate_skills = set(parsed["skills"])
    job_text = f"{job_title}\n{job_description}"
    req_skills = sorted({s.strip().lower() for s in (required_skills or []) if s.strip()} | set(extract_skills(job_text)))

    if req_skills:
        matched = sorted(s for s in req_skills if s in candidate_skills)
        missing = sorted(s for s in req_skills if s not in candidate_skills)
        skills_score = round((len(matched) / len(req_skills)) * 100.0, 2)
    else:
        matched = sorted(candidate_skills)
        missing = []
        skills_score = min(len(candidate_skills) * 10.0, 100.0)

    sections = parsed["sections"]
    exp_doc = (sections["experience"] + "\n" + sections["experience"] + "\n" + resume_text).strip()
    experience_score = _tfidf_similarity(job_text, exp_doc)
    education_score = _score_education(sections["education"], resume_text)
    certifications_score = _score_certifications(sections["certifications"], req_skills)
    projects_doc = sections["projects"] or resume_text
    projects_score = _tfidf_similarity(job_text, projects_doc)

    overall = round(
        0.35 * skills_score
        + 0.30 * experience_score
        + 0.15 * education_score
        + 0.10 * certifications_score
        + 0.10 * projects_score,
        2,
    )

    tier = "green" if overall >= 80 else ("yellow" if overall >= 60 else "red")
    breakdown = {
        "skills": skills_score,
        "experience": experience_score,
        "education": education_score,
        "certifications": certifications_score,
        "projects": projects_score,
    }
    strengths = [k for k, v in breakdown.items() if v >= 80]
    weaknesses = [k for k, v in breakdown.items() if v < 60]

    recommendations: list[str] = []
    if missing:
        recommendations.append(f"Add or demonstrate missing skills: {', '.join(missing[:6])}.")
    if experience_score < 60:
        recommendations.append("Tailor experience bullet points using keywords and metrics from the job description.")
    if projects_score < 60:
        recommendations.append("Highlight relevant projects with measurable impact and tech stack details.")
    if certifications_score < 40:
        recommendations.append("Include relevant certifications or completed specialized coursework.")

    return {
        "overall_score": overall,
        "tier": tier,
        "breakdown": breakdown,
        "matched_skills": matched,
        "missing_skills": missing,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "recommendations": recommendations,
        "parsed_profile": parsed,
    }


def score_candidates_batch(
    job_title: str,
    job_description: str,
    required_skills: list[str] | None,
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Score and rank all applicants for a job together in a shared TF-IDF space."""
    if not candidates:
        return []

    job_text = f"{job_title}\n{job_description}"
    exp_docs: list[str] = []
    proj_docs: list[str] = []
    parsed_list: list[dict[str, Any]] = []

    for cand in candidates:
        rtext = cand.get("resume_text", "")
        parsed = parse_resume_text(rtext)
        parsed_list.append(parsed)
        sec = parsed["sections"]
        exp_docs.append((sec["experience"] + "\n" + sec["experience"] + "\n" + rtext).strip() or rtext)
        proj_docs.append(sec["projects"] or rtext)

    def _batch_sims(docs: list[str]) -> list[float]:
        try:
            vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=5000, sublinear_tf=True)
            matrix = vec.fit_transform([job_text] + docs)
            sims = cosine_similarity(matrix[0:1], matrix[1:])[0]
            return [min(round(float(s) * 3.0 * 100.0, 2), 100.0) for s in sims]
        except ValueError:
            return [0.0 for _ in docs]

    exp_sims = _batch_sims(exp_docs)
    proj_sims = _batch_sims(proj_docs)
    req_skills = sorted({s.strip().lower() for s in (required_skills or []) if s.strip()} | set(extract_skills(job_text)))

    scored: list[dict[str, Any]] = []
    for idx, cand in enumerate(candidates):
        rtext = cand.get("resume_text", "")
        parsed = parsed_list[idx]
        cand_skills = set(parsed["skills"])
        if req_skills:
            matched = sorted(s for s in req_skills if s in cand_skills)
            missing = sorted(s for s in req_skills if s not in cand_skills)
            skills_score = round((len(matched) / len(req_skills)) * 100.0, 2)
        else:
            matched = sorted(cand_skills)
            missing = []
            skills_score = min(len(cand_skills) * 10.0, 100.0)

        sec = parsed["sections"]
        edu_score = _score_education(sec["education"], rtext)
        cert_score = _score_certifications(sec["certifications"], req_skills)
        exp_score = exp_sims[idx]
        proj_score = proj_sims[idx]

        overall = round(
            0.35 * skills_score + 0.30 * exp_score + 0.15 * edu_score + 0.10 * cert_score + 0.10 * proj_score,
            2,
        )
        tier = "green" if overall >= 80 else ("yellow" if overall >= 60 else "red")
        scored.append(
            {
                "application_id": cand["id"],
                "student_id": cand.get("student_id"),
                "ai_score": overall,
                "ai_tier": tier,
                "score_breakdown": {
                    "skills": skills_score,
                    "experience": exp_score,
                    "education": edu_score,
                    "certifications": cert_score,
                    "projects": proj_score,
                },
                "matched_skills": matched,
                "missing_skills": missing,
            }
        )

    scored.sort(key=lambda x: x["ai_score"], reverse=True)
    for rank, item in enumerate(scored, start=1):
        item["rank"] = rank
    return scored
