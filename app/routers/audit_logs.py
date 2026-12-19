import json
from typing import Any

from fastapi import APIRouter, Query

from app.database import db_session

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("")
def list_audit_logs(
    entity_type: str | None = None,
    entity_id: str | None = None,
    action: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    query = "SELECT * FROM audit_logs WHERE 1=1"
    params: list[Any] = []
    if entity_type:
        query += " AND entity_type = ?"
        params.append(entity_type)
    if entity_id:
        query += " AND entity_id = ?"
        params.append(entity_id)
    if action:
        query += " AND action = ?"
        params.append(action)

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with db_session() as conn:
        rows = conn.fetchall(query, params)
        result = []
        for r in rows:
            details = r.get("details")
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except json.JSONDecodeError:
                    pass
            result.append(
                {
                    "id": int(r["id"]),
                    "action": r["action"],
                    "entity_type": r.get("entity_type"),
                    "entity_id": r.get("entity_id"),
                    "details": details,
                    "created_at": str(r["created_at"]),
                }
            )
        return result
