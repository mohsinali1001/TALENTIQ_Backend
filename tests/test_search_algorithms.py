"""Unit tests for pure UCS and BFS search algorithms (SR-02)."""
from __future__ import annotations

from app.algorithms.search.bfs import breadth_first_search
from app.algorithms.search.types import SkillGraph, SkillNodeInfo
from app.algorithms.search.ucs import uniform_cost_search


def _sample_graph() -> SkillGraph:
    # Start(entry='a') -> 'b'(cost 10) -> 'goal'(cost 1)   [BFS: 2 steps after entry, total cost 12]
    # Start(entry='a') -> 'c'(cost 2) -> 'd'(cost 2) -> 'goal'(cost 1)  [UCS: 3 steps after entry, total cost 6]
    nodes = {
        "a": SkillNodeInfo("1", "a", "Skill A", "Foundation", 1, True),
        "b": SkillNodeInfo("2", "b", "Skill B", "Data", 10, False),
        "c": SkillNodeInfo("3", "c", "Skill C", "Data", 2, False),
        "d": SkillNodeInfo("4", "d", "Skill D", "Data", 2, False),
        "goal": SkillNodeInfo("5", "goal", "Goal Skill", "AI/ML", 1, False),
        "island": SkillNodeInfo("6", "island", "Unreachable", "Web", 3, False),
    }
    adj = {
        "a": ("b", "c"),
        "b": ("goal",),
        "c": ("d",),
        "d": ("goal",),
        "goal": (),
        "island": (),
    }
    return SkillGraph(nodes_by_slug=nodes, adjacency=adj)


def test_ucs_vs_bfs_different_paths():
    g = _sample_graph()
    ucs_res = uniform_cost_search(g, known_slugs=set(), goal_slug="goal")
    bfs_res = breadth_first_search(g, known_slugs=set(), goal_slug="goal")

    assert ucs_res.status == "found"
    assert [s.slug for s in ucs_res.path] == ["a", "c", "d", "goal"]
    assert ucs_res.total_effort_weeks == 6

    assert bfs_res.status == "found"
    assert [s.slug for s in bfs_res.path] == ["a", "b", "goal"]
    assert bfs_res.total_effort_weeks == 12
    assert ucs_res.nodes_expanded > 0
    assert ucs_res.max_frontier_size > 0


def test_unreachable_goal_and_already_qualified():
    g = _sample_graph()
    no_path = uniform_cost_search(g, known_slugs=set(), goal_slug="island")
    assert no_path.status == "no_path"
    assert no_path.path == []

    already = uniform_cost_search(g, known_slugs={"goal"}, goal_slug="goal")
    assert already.status == "already_qualified"
    assert already.total_effort_weeks == 0
    assert already.path == []
