"""Mock Interview question generation and answer evaluation service."""
from __future__ import annotations

import re
from typing import Any

from fastapi import status
from supabase import Client

from app.core.exceptions import AppError
from app.repositories.supabase_client import maybe_data

QUESTION_BANK: dict[str, list[dict[str, Any]]] = {
    "python": [
        {
            "category": "technical",
            "difficulty": "medium",
            "question": "Explain how Python manages memory and how decorators work under the hood.",
            "keywords": ["reference", "garbage", "function", "wrapper", "closure", "scope"],
        },
        {
            "category": "technical",
            "difficulty": "hard",
            "question": "When would you choose async/await over multiprocessing in a Python backend?",
            "keywords": ["io", "cpu", "gil", "event loop", "concurrency", "parallel"],
        },
    ],
    "fastapi": [
        {
            "category": "technical",
            "difficulty": "medium",
            "question": "How does FastAPI use Pydantic and dependency injection to validate requests and enforce auth?",
            "keywords": ["pydantic", "depends", "validation", "schema", "middleware", "jwt"],
        },
    ],
    "machine learning": [
        {
            "category": "technical",
            "difficulty": "medium",
            "question": "How do you prevent overfitting and handle class imbalance in a classification model?",
            "keywords": ["cross-validation", "regularization", "smote", "precision", "recall", "f1", "roc"],
        },
        {
            "category": "technical",
            "difficulty": "hard",
            "question": "Explain the bias-variance tradeoff and how Random Forest or Gradient Boosting addresses it.",
            "keywords": ["bias", "variance", "bagging", "boosting", "ensemble", "trees"],
        },
    ],
    "sql": [
        {
            "category": "technical",
            "difficulty": "medium",
            "question": "What is the difference between INNER JOIN, LEFT JOIN, and indexing strategies for slow queries?",
            "keywords": ["join", "index", "explain", "null", "foreign key", "performance"],
        },
    ],
    "react": [
        {
            "category": "technical",
            "difficulty": "medium",
            "question": "How do React hooks like useEffect and useMemo work, and how do you avoid unnecessary re-renders?",
            "keywords": ["state", "dependency", "memo", "render", "virtual dom", "props"],
        },
    ],
    "system_design": [
        {
            "category": "system_design",
            "difficulty": "hard",
            "question": "Design a scalable job-matching API that scores 10,000 resumes against a job description under 5 seconds.",
            "keywords": ["cache", "queue", "async", "database", "index", "batch", "load balancer"],
        },
        {
            "category": "system_design",
            "difficulty": "medium",
            "question": "How would you design secure role-based authentication and rate limiting for a multi-tenant web app?",
            "keywords": ["jwt", "rbac", "redis", "rate limit", "token", "https", "rls"],
        },
    ],
    "behavioral": [
        {
            "category": "behavioral",
            "difficulty": "easy",
            "question": "Tell me about a challenging technical bug or deadline you faced and how you resolved it.",
            "keywords": ["situation", "task", "action", "result", "learned", "team", "debug"],
        },
        {
            "category": "behavioral",
            "difficulty": "medium",
            "question": "Describe a time you disagreed with a teammate on an architecture decision. How did you handle it?",
            "keywords": ["communication", "tradeoff", "data", "compromise", "outcome", "feedback"],
        },
    ],
}


class InterviewService:
    def generate_questions(self, target_role: str, skills: list[str], num_questions: int) -> list[dict[str, Any]]:
        pool: list[dict[str, Any]] = []
        lowered_skills = [s.strip().lower() for s in skills]

        for skill_key, items in QUESTION_BANK.items():
            if skill_key in ("system_design", "behavioral"):
                continue
            if any(skill_key in sk or sk in skill_key for sk in lowered_skills):
                pool.extend(items)

        # Always include general technical + system design + behavioral questions
        if len(pool) < num_questions:
            for key in ("python", "sql", "machine learning", "fastapi", "react"):
                for q in QUESTION_BANK[key]:
                    if q not in pool:
                        pool.append(q)

        pool.extend(QUESTION_BANK["system_design"])
        pool.extend(QUESTION_BANK["behavioral"])

        selected = pool[:num_questions]
        questions: list[dict[str, Any]] = []
        for idx, q in enumerate(selected, start=1):
            questions.append(
                {
                    "question_id": idx,
                    "category": q["category"],
                    "difficulty": q["difficulty"],
                    "question": f"[{target_role}] {q['question']}",
                    "expected_keywords": q["keywords"],
                }
            )
        return questions

    def evaluate_answer(self, question: dict[str, Any], answer_text: str) -> dict[str, Any]:
        cleaned = answer_text.strip()
        if len(cleaned) < 10:
            return {
                "score": 2.0,
                "feedback": "Answer is too brief. Provide concrete technical details or examples.",
                "strengths": [],
                "improvements": ["Expand your explanation with real examples and key concepts."],
                "matched_keywords": [],
            }

        lowered = cleaned.lower()
        words = re.findall(r"\b\w+\b", lowered)
        word_count = len(words)
        keywords = question.get("expected_keywords", [])
        matched = [kw for kw in keywords if kw in lowered]

        kw_ratio = (len(matched) / len(keywords)) if keywords else 0.5
        length_score = min(word_count / 45.0, 1.0)
        star_bonus = 0.8 if any(w in lowered for w in ("result", "impact", "because", "therefore", "example")) else 0.0

        raw_score = 3.0 + (kw_ratio * 4.5) + (length_score * 1.7) + star_bonus
        score = round(min(max(raw_score, 1.0), 10.0), 1)

        strengths: list[str] = []
        improvements: list[str] = []
        if matched:
            strengths.append(f"Covered key concepts: {', '.join(matched[:4])}.")
        if word_count >= 35:
            strengths.append("Good depth and explanation length.")
        else:
            improvements.append("Add more depth (aim for 40+ words with specific examples).")

        missing_kw = [kw for kw in keywords if kw not in matched]
        if missing_kw:
            improvements.append(f"Consider mentioning: {', '.join(missing_kw[:3])}.")

        feedback = (
            "Strong, well-structured answer."
            if score >= 8.0
            else ("Solid answer with room for deeper specifics." if score >= 6.0 else "Needs clearer structure and stronger technical keywords.")
        )

        return {
            "score": score,
            "feedback": feedback,
            "strengths": strengths,
            "improvements": improvements,
            "matched_keywords": matched,
        }

    def start_session(
        self,
        user_id: str,
        target_role: str,
        skills: list[str],
        num_questions: int,
        sb_admin: Client,
    ) -> dict[str, Any]:
        questions = self.generate_questions(target_role, skills, num_questions)
        payload = {
            "user_id": user_id,
            "target_role": target_role,
            "questions": questions,
            "status": "in_progress",
            "overall_score": None,
            "rating": None,
        }
        res = sb_admin.table("interview_sessions").insert(payload).execute()
        session = maybe_data(res)[0] if res.data else payload
        return session

    def submit_answer(
        self,
        session_id: str,
        user_id: str,
        question_id: int,
        answer_text: str,
        sb_admin: Client,
    ) -> dict[str, Any]:
        res = (
            sb_admin.table("interview_sessions")
            .select("*")
            .eq("id", session_id)
            .eq("user_id", user_id)
            .maybe_single()
            .execute()
        )
        session = maybe_data(res)
        if not session:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Interview session not found.")

        questions = session.get("questions", [])
        question = next((q for q in questions if q.get("question_id") == question_id), None)
        if not question:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Question not found in this session.")

        evaluation = self.evaluate_answer(question, answer_text)
        answer_row = {
            "session_id": session_id,
            "user_id": user_id,
            "question_id": question_id,
            "answer_text": answer_text,
            "score": evaluation["score"],
            "feedback": evaluation["feedback"],
            "strengths": evaluation["strengths"],
            "improvements": evaluation["improvements"],
        }
        sb_admin.table("interview_answers").insert(answer_row).execute()

        all_ans = (
            sb_admin.table("interview_answers")
            .select("*")
            .eq("session_id", session_id)
            .execute()
        ).data or []

        if len(all_ans) >= len(questions) and questions:
            avg_10 = sum(float(a["score"]) for a in all_ans) / len(all_ans)
            overall_100 = round(avg_10 * 10.0, 1)
            rating = (
                "Excellent"
                if overall_100 >= 90
                else ("Good" if overall_100 >= 75 else ("Average" if overall_100 >= 60 else "Needs Practice"))
            )
            sb_admin.table("interview_sessions").update(
                {"status": "completed", "overall_score": overall_100, "rating": rating}
            ).eq("id", session_id).execute()

        return {"question_id": question_id, **evaluation}


interview_service = InterviewService()
