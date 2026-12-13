"""Shared API response envelope and pagination metadata (F-901)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total: int


def ok(data: Any = None, meta: dict[str, Any] | PaginationMeta | None = None) -> dict[str, Any]:
    meta_dict = meta.model_dump() if isinstance(meta, BaseModel) else meta
    return {
        "success": True,
        "data": data,
        "meta": meta_dict,
    }
