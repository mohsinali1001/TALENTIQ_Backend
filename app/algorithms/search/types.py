"""Pure data structures for skill-path search (SR-01, no DB or web imports)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SkillNodeInfo:
    id: str
    slug: str
    skill_name: str
    category: str
    effort_weeks: int
    is_entry: bool


@dataclass(frozen=True)
class SkillGraph:
    nodes_by_slug: dict[str, SkillNodeInfo]
    adjacency: dict[str, tuple[str, ...]]  # from_slug -> sorted tuple of to_slug


@dataclass(frozen=True)
class PathStep:
    order: int
    slug: str
    skill_name: str
    category: str
    effort_weeks: int
    cumulative_weeks: int


@dataclass
class SearchResult:
    status: str  # "found" | "already_qualified" | "no_path"
    algorithm: str  # "ucs" | "bfs"
    path: list[PathStep] = field(default_factory=list)
    total_effort_weeks: int = 0
    nodes_expanded: int = 0
    max_frontier_size: int = 0
    execution_ms: float = 0.0
    message: str | None = None
