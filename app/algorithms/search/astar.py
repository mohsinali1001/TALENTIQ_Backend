"""A* Search over the TalentIQ skill graph with an admissible heuristic."""
from __future__ import annotations

import heapq
import time

from app.algorithms.search.types import SearchResult, SkillGraph
from app.algorithms.search.ucs import _build_steps


def _heuristic(slug: str, goal_slug: str, graph: SkillGraph, known_slugs: set[str]) -> int:
    """Admissible heuristic: any node != goal must still pay at least goal's effort_weeks."""
    if slug == goal_slug or goal_slug in known_slugs:
        return 0
    return graph.nodes_by_slug[goal_slug].effort_weeks


def astar_search(
    graph: SkillGraph,
    known_slugs: set[str],
    goal_slug: str,
) -> SearchResult:
    """Find minimum-effort learning path from START to goal_slug using A*."""
    start_ts = time.perf_counter()

    if goal_slug not in graph.nodes_by_slug:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="no_path",
            algorithm="astar",
            execution_ms=elapsed,
            message="Target goal skill was not found in the skill graph.",
        )

    if goal_slug in known_slugs:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return SearchResult(
            status="already_qualified",
            algorithm="astar",
            execution_ms=elapsed,
            message="You already meet the proficiency requirement for the target role's goal skill.",
        )

    # Frontier items: (f_score, g_score, slug, path_tuple)
    frontier: list[tuple[int, int, str, tuple[str, ...]]] = []
    best_g: dict[str, int] = {}

    start_candidates = sorted(
        {
            slug
            for slug, node in graph.nodes_by_slug.items()
            if slug in known_slugs or node.is_entry
        }
    )
    for slug in start_candidates:
        g = 0 if slug in known_slugs else graph.nodes_by_slug[slug].effort_weeks
        h = _heuristic(slug, goal_slug, graph, known_slugs)
        heapq.heappush(frontier, (g + h, g, slug, (slug,)))
        best_g[slug] = g

    closed: set[str] = set()
    nodes_expanded = 0
    max_frontier = len(frontier)

    while frontier:
        max_frontier = max(max_frontier, len(frontier))
        _f, g, current, path = heapq.heappop(frontier)

        if current in closed:
            continue
        closed.add(current)
        nodes_expanded += 1

        if current == goal_slug:
            steps, total_weeks = _build_steps(list(path), graph, known_slugs)
            elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
            return SearchResult(
                status="found",
                algorithm="astar",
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
            new_g = g + step_cost
            if nxt not in best_g or new_g < best_g[nxt]:
                best_g[nxt] = new_g
                h = _heuristic(nxt, goal_slug, graph, known_slugs)
                heapq.heappush(frontier, (new_g + h, new_g, nxt, path + (nxt,)))

    elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
    return SearchResult(
        status="no_path",
        algorithm="astar",
        nodes_expanded=nodes_expanded,
        max_frontier_size=max_frontier,
        execution_ms=elapsed,
        message="No prerequisite path reaches the target goal skill from your current or entry skills.",
    )
