"""Breadth-First Search (BFS) over the TalentIQ skill graph (SR-01, F-407)."""
from __future__ import annotations

import time
from collections import deque

from app.algorithms.search.types import SearchResult, SkillGraph
from app.algorithms.search.ucs import _build_steps


def breadth_first_search(
    graph: SkillGraph,
    known_slugs: set[str],
    goal_slug: str,
) -> SearchResult:
    """Find fewest-step learning path from START to goal_slug using BFS."""
    start_ts = time.perf_counter()

    if goal_slug not in graph.nodes_by_slug:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="no_path",
            algorithm="bfs",
            execution_ms=elapsed,
            message="Target goal skill was not found in the skill graph.",
        )

    if goal_slug in known_slugs:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="already_qualified",
            algorithm="bfs",
            execution_ms=elapsed,
            message="You already meet the proficiency requirement for the target role's goal skill.",
        )

    queue: deque[tuple[str, tuple[str, ...]]] = deque()
    visited: set[str] = set()

    start_candidates = sorted(
        {
            slug
            for slug, node in graph.nodes_by_slug.items()
            if slug in known_slugs or node.is_entry
        }
    )
    for slug in start_candidates:
        visited.add(slug)
        queue.append((slug, (slug,)))

    nodes_expanded = 0
    max_frontier = len(queue)

    while queue:
        max_frontier = max(max_frontier, len(queue))
        current, path = queue.popleft()
        nodes_expanded += 1

        if current == goal_slug:
            steps, total_weeks = _build_steps(list(path), graph, known_slugs)
            elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
            return SearchResult(
                status="found",
                algorithm="bfs",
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
            queue.append((nxt, path + (nxt,)))

    elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
    return SearchResult(
        status="no_path",
        algorithm="bfs",
        nodes_expanded=nodes_expanded,
        max_frontier_size=max_frontier,
        execution_ms=elapsed,
        message="No prerequisite path reaches the target goal skill from your current or entry skills.",
    )
