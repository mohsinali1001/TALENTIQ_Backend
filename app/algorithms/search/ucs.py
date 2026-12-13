"""Uniform-Cost Search (UCS) over the TalentIQ skill graph (SR-01)."""
from __future__ import annotations

import heapq
import time

from app.algorithms.search.types import PathStep, SearchResult, SkillGraph


def _build_steps(
    slug_path: list[str],
    graph: SkillGraph,
    known_slugs: set[str],
) -> tuple[list[PathStep], int]:
    steps: list[PathStep] = []
    cumulative = 0
    order = 1
    for slug in slug_path:
        if slug in known_slugs:
            continue
        node = graph.nodes_by_slug[slug]
        cumulative += node.effort_weeks
        steps.append(
            PathStep(
                order=order,
                slug=node.slug,
                skill_name=node.skill_name,
                category=node.category,
                effort_weeks=node.effort_weeks,
                cumulative_weeks=cumulative,
            )
        )
        order += 1
    return steps, cumulative


def uniform_cost_search(
    graph: SkillGraph,
    known_slugs: set[str],
    goal_slug: str,
) -> SearchResult:
    """Find minimum-effort learning path from START to goal_slug using UCS."""
    start_ts = time.perf_counter()

    if goal_slug not in graph.nodes_by_slug:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="no_path",
            algorithm="ucs",
            execution_ms=elapsed,
            message="Target goal skill was not found in the skill graph.",
        )

    if goal_slug in known_slugs:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="already_qualified",
            algorithm="ucs",
            execution_ms=elapsed,
            message="You already meet the proficiency requirement for the target role's goal skill.",
        )

    # Frontier items: (total_cost, slug, path_tuple)
    # Virtual START connects to every known skill (cost 0) and every entry skill not known (cost effort_weeks).
    frontier: list[tuple[int, str, tuple[str, ...]]] = []
    best_cost: dict[str, int] = {}

    start_candidates = sorted(
        {
            slug
            for slug, node in graph.nodes_by_slug.items()
            if slug in known_slugs or node.is_entry
        }
    )
    for slug in start_candidates:
        cost = 0 if slug in known_slugs else graph.nodes_by_slug[slug].effort_weeks
        heapq.heappush(frontier, (cost, slug, (slug,)))
        best_cost[slug] = cost

    closed: set[str] = set()
    nodes_expanded = 0
    max_frontier = len(frontier)

    while frontier:
        max_frontier = max(max_frontier, len(frontier))
        cost, current, path = heapq.heappop(frontier)

        if current in closed:
            continue
        closed.add(current)
        nodes_expanded += 1

        if current == goal_slug:
            steps, total_weeks = _build_steps(list(path), graph, known_slugs)
            elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
            return SearchResult(
                status="found",
                algorithm="ucs",
                path=steps,
                total_effort_weeks=total_weeks,
                nodes_expanded=nodes_expanded,
                max_frontier_size=max_frontier,
                execution_ms=elapsed,
            )

        for nxt in sorted(graph.adjacency.get(current, ())):
            if nxt in closed or nxt not in graph.nodes_by_slug:
                continue
            step_cost = 0 if nxt in known_slugs else graph.nodes_by_slug[nxt].effort_weeks
            new_cost = cost + step_cost
            if nxt not in best_cost or new_cost < best_cost[nxt]:
                best_cost[nxt] = new_cost
                heapq.heappush(frontier, (new_cost, nxt, path + (nxt,)))

    elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
    return SearchResult(
        status="no_path",
        algorithm="ucs",
        nodes_expanded=nodes_expanded,
        max_frontier_size=max_frontier,
        execution_ms=elapsed,
        message="No prerequisite path reaches the target goal skill from your current or entry skills.",
    )
