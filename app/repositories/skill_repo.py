"""Repository for skill_nodes, skill_edges, career_roles, role_required_skills, and audit_log."""
from __future__ import annotations

from typing import Any

from supabase import Client

from app.repositories.supabase_client import maybe_data


class SkillRepository:
    def __init__(self, client: Client) -> None:
        self.client = client

    def list_skill_nodes(self) -> list[dict[str, Any]]:
        res = self.client.table("skill_nodes").select("*").order("category").order("skill_name").execute()
        return res.data or []

    def list_skill_edges(self) -> list[dict[str, Any]]:
        res = self.client.table("skill_edges").select("*").execute()
        return res.data or []

    def list_career_roles(self, active_only: bool = True) -> list[dict[str, Any]]:
        query = self.client.table("career_roles").select("*")
        if active_only:
            query = query.eq("is_active", True)
        res = query.order("role_name").execute()
        return res.data or []

    def list_role_required_skills(self) -> list[dict[str, Any]]:
        res = self.client.table("role_required_skills").select("*").execute()
        return res.data or []

    def create_skill_node(self, payload: dict[str, Any]) -> dict[str, Any]:
        res = self.client.table("skill_nodes").insert(payload).execute()
        return res.data[0]

    def update_skill_node(self, skill_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        res = self.client.table("skill_nodes").update(payload).eq("id", skill_id).execute()
        return res.data[0] if res.data else None

    def delete_skill_node(self, skill_id: str) -> bool:
        res = self.client.table("skill_nodes").delete().eq("id", skill_id).execute()
        return bool(res.data)

    def create_skill_edge(self, from_skill_id: str, to_skill_id: str) -> dict[str, Any]:
        res = (
            self.client.table("skill_edges")
            .insert({"from_skill_id": from_skill_id, "to_skill_id": to_skill_id})
            .execute()
        )
        return res.data[0]

    def delete_skill_edge(self, edge_id: str) -> bool:
        res = self.client.table("skill_edges").delete().eq("id", edge_id).execute()
        return bool(res.data)

    def create_career_role(
        self, role_payload: dict[str, Any], required_skill_ids: list[str]
    ) -> dict[str, Any]:
        res = self.client.table("career_roles").insert(role_payload).execute()
        role = res.data[0]
        if required_skill_ids:
            rows = [{"role_id": role["id"], "skill_id": sid} for sid in required_skill_ids]
            self.client.table("role_required_skills").insert(rows).execute()
        return role

    def update_career_role(
        self,
        role_id: str,
        role_payload: dict[str, Any],
        required_skill_ids: list[str] | None,
    ) -> dict[str, Any] | None:
        role = None
        if role_payload:
            res = self.client.table("career_roles").update(role_payload).eq("id", role_id).execute()
            role = res.data[0] if res.data else None
        else:
            res = self.client.table("career_roles").select("*").eq("id", role_id).maybe_single().execute()
            role = maybe_data(res)

        if role and required_skill_ids is not None:
            self.client.table("role_required_skills").delete().eq("role_id", role_id).execute()
            if required_skill_ids:
                rows = [{"role_id": role_id, "skill_id": sid} for sid in required_skill_ids]
                self.client.table("role_required_skills").insert(rows).execute()
        return role

    def delete_career_role(self, role_id: str) -> bool:
        res = self.client.table("career_roles").delete().eq("id", role_id).execute()
        return bool(res.data)

    def write_audit_log(
        self,
        actor_id: str,
        action: str,
        entity: str,
        entity_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.client.table("audit_log").insert(
            {
                "actor_id": actor_id,
                "action": action,
                "entity": entity,
                "entity_id": entity_id,
                "details": details,
            }
        ).execute()
