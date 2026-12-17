"""Greedy Best-First Search over the TalentIQ skill graph."""
from __future__ import annotations

import heapq
import time
from collections import deque

from app.algorithms.search.types import SearchResult, SkillGraph
from app.algorithms.search.ucs import _build_steps


def _reverse_hop_distances(graph: SkillGraph, goal_slug: str) -> dict[str, int]:
    """Compute shortest unweighted hop distance from each node to goal_slug."""
    rev: dict[str, list[str]] = {}
    for src, dsts in graph.adjacency.items():
        for dst in dsts:
            rev.setdefault(dst, []).append(src)

    dist: dict[str, int] = {goal_slug: 0}
    q: deque[str] = deque([goal_slug])
    while q:
        cur = q.popleft()
        for prev in rev.get(cur, []):
            if prev not in dist:
                dist[prev] = dist[cur] + 1
                q.append(prev)
    return dist


def greedy_best_first_search(
    graph: SkillGraph,
    known_slugs: set[str],
    goal_slug: str,
) -> SearchResult:
    """Fast heuristic-guided search prioritizing nodes closest in hops and effort to goal_slug."""
    start_ts = time.perf_counter()

    if goal_slug not in graph.nodes_by_slug:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="no_path",
            algorithm="greedy",
            execution_ms=elapsed,
            message="Target goal skill was not found in the skill graph.",
        )

    if goal_slug in known_slugs:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="already_qualified",
            algorithm="greedy",
            execution_ms=elapsed,
            message="You already meet the proficiency requirement for the target role's goal skill.",
        )

    hop_dist = _reverse_hop_distances(graph, goal_slug)
    inf = 10**6

    # Frontier: (hop_distance_to_goal, step_effort, slug, path_tuple)
    frontier: list[tuple[int, int, str, tuple[str, ...]]] = []
    visited: set[str] = set()

    start_candidates = sorted(
        {
            slug
            for slug, node in graph.nodes_by_slug.items()
            if slug in known_slugs or node.is_entry
        }
    )
    for slug in start_candidates:
        step_cost = 0 if slug in known_slugs else graph.nodes_by_slug[slug].effort_weeks
        heapq.heappush(frontier, (hop_dist.get(slug, inf), step_cost, slug, (slug,)))
        visited.add(slug)

    nodes_expanded = 0
    max_frontier = len(frontier)

    while frontier:
        max_frontier = max(max_frontier, len(frontier))
        _h, _cost, current, path = heapq.heappop(frontier)
        nodes_expanded += 1

        if current == goal_slug:
            steps, total_weeks = _build_steps(list(path), graph, known_slugs)
            elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
            return SearchResult(
                status="found",
                algorithm="greedy",
                path=steps,
                total_effort_weeks=total_weeks,
                nodes_expanded=nodes_expanded,
                max_frontier_size=max_frontier,
                execution_ms=elapsed,
            )

        for nxt in sorted(graph.adjacency.get(current, ())):
            if nxt in visited or nxt not in graph.nodes_by_slug:
                continue
            visited.add(nxt)
            step_cost = 0 if nxt in known_slugs else graph.nodes_by_slug[nxt].effort_weeks
            heapq.heappush(frontier, (hop_dist.get(nxt, inf), step_cost, nxt, path + (nxt,)))

    elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
    return SearchResult(
        status="no_path",
        algorithm="greedy",
        nodes_expanded=nodes_expanded,
        max_frontier_size=max_frontier,
        execution_ms=elapsed,
        message="No prerequisite path reaches the target goal skill from your current or entry skills.",
    )
