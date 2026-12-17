"""Career path and skill gap service using pure UCS / BFS search (M4)."""
from __future__ import annotations

from typing import Any

from fastapi import status

from app.algorithms.search.astar import astar_search
from app.algorithms.search.bfs import breadth_first_search
from app.algorithms.search.greedy import greedy_best_first_search
from app.algorithms.search.types import SkillGraph, SkillNodeInfo
from app.algorithms.search.ucs import uniform_cost_search
from app.core.exceptions import AppError
from app.repositories.profile_repo import ProfileRepository
from app.repositories.skill_repo import SkillRepository


class CareerService:
    def list_roles_with_requirements(self, skill_repo: SkillRepository) -> list[dict[str, Any]]:
        nodes = {n["id"]: n for n in skill_repo.list_skill_nodes()}
        roles = skill_repo.list_career_roles(active_only=True)
        reqs = skill_repo.list_role_required_skills()

        reqs_by_role: dict[str, list[dict[str, Any]]] = {}
        for r in reqs:
            node = nodes.get(r["skill_id"])
            if node:
                reqs_by_role.setdefault(r["role_id"], []).append(
                    {
                        "id": node["id"],
                        "slug": node["slug"],
                        "skill_name": node["skill_name"],
                        "category": node["category"],
                        "effort_weeks": node["effort_weeks"],
                    }
                )

        result = []
        for role in roles:
            goal = nodes.get(role["goal_skill_id"])
            result.append(
                {
                    "id": role["id"],
                    "slug": role["slug"],
                    "role_name": role["role_name"],
                    "description": role.get("description"),
                    "goal_skill": {
                        "id": goal["id"],
                        "slug": goal["slug"],
                        "skill_name": goal["skill_name"],
                    }
                    if goal
                    else None,
                    "required_skills": reqs_by_role.get(role["id"], []),
                }
            )
        return result

    def search_learning_path(
        self,
        role_slug: str,
        algorithm: str,
        user_id: str,
        known_min_level: int,
        skill_repo: SkillRepository,
        profile_repo: ProfileRepository,
    ) -> dict[str, Any]:
        raw_nodes = skill_repo.list_skill_nodes()
        raw_edges = skill_repo.list_skill_edges()
        roles = skill_repo.list_career_roles(active_only=True)
        reqs = skill_repo.list_role_required_skills()
        user_skills = profile_repo.get_user_skills(user_id)

        role = next((r for r in roles if r["slug"] == role_slug), None)
        if not role:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", f"Career role '{role_slug}' not found.")

        nodes_by_id: dict[str, SkillNodeInfo] = {}
        nodes_by_slug: dict[str, SkillNodeInfo] = {}
        for n in raw_nodes:
            info = SkillNodeInfo(
                id=n["id"],
                slug=n["slug"],
                skill_name=n["skill_name"],
                category=n["category"],
                effort_weeks=int(n["effort_weeks"]),
                is_entry=bool(n["is_entry"]),
            )
            nodes_by_id[info.id] = info
            nodes_by_slug[info.slug] = info

        adj_sets: dict[str, set[str]] = {slug: set() for slug in nodes_by_slug}
        for e in raw_edges:
            src = nodes_by_id.get(e["from_skill_id"])
            dst = nodes_by_id.get(e["to_skill_id"])
            if src and dst:
                adj_sets[src.slug].add(dst.slug)
        adjacency = {k: tuple(sorted(v)) for k, v in adj_sets.items()}

        graph = SkillGraph(nodes_by_slug=nodes_by_slug, adjacency=adjacency)

        known_slugs: set[str] = set()
        for us in user_skills:
            if int(us.get("proficiency_level", 0)) >= known_min_level:
                node = nodes_by_id.get(us["skill_id"])
                if node:
                    known_slugs.add(node.slug)

        goal_node = nodes_by_id.get(role["goal_skill_id"])
        if not goal_node:
            raise AppError(status.HTTP_404_NOT_FOUND, "NOT_FOUND", "Role goal skill not found.")

        if algorithm == "bfs":
            search_res = breadth_first_search(graph, known_slugs, goal_node.slug)
        elif algorithm == "astar":
            search_res = astar_search(graph, known_slugs, goal_node.slug)
        elif algorithm == "greedy":
            search_res = greedy_best_first_search(graph, known_slugs, goal_node.slug)
        else:
            search_res = uniform_cost_search(graph, known_slugs, goal_node.slug)

        path_slugs = {step.slug for step in search_res.path}
        required_ids = [r["skill_id"] for r in reqs if r["role_id"] == role["id"]]
        gap = []
        for sid in required_ids:
            node = nodes_by_id.get(sid)
            if node and node.slug not in known_slugs:
                gap.append(
                    {
                        "id": node.id,
                        "slug": node.slug,
                        "skill_name": node.skill_name,
                        "category": node.category,
                        "effort_weeks": node.effort_weeks,
                        "on_path": node.slug in path_slugs,
                    }
                )
        gap.sort(key=lambda item: item["slug"])

        return {
            "role": {
                "slug": role["slug"],
                "role_name": role["role_name"],
                "goal_skill_slug": goal_node.slug,
            },
            "status": search_res.status,
            "message": search_res.message,
            "algorithm": search_res.algorithm,
            "known_skills": sorted(known_slugs),
            "skill_gap": gap,
            "path": [
                {
                    "order": s.order,
                    "slug": s.slug,
                    "skill_name": s.skill_name,
                    "category": s.category,
                    "effort_weeks": s.effort_weeks,
                    "cumulative_weeks": s.cumulative_weeks,
                }
                for s in search_res.path
            ],
            "total_effort_weeks": search_res.total_effort_weeks,
            "metrics": {
                "nodes_expanded": search_res.nodes_expanded,
                "max_frontier_size": search_res.max_frontier_size,
                "execution_ms": search_res.execution_ms,
            },
        }


career_service = CareerService()
