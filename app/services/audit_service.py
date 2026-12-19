import json
from typing import Any

from app.database import DBConnectionWrapper


def record_audit_log(
    conn: DBConnectionWrapper,
    *,
    action: str,
    entity_type: str = "",
    entity_id: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (action, entity_type, entity_id, details)
        VALUES (?, ?, ?, ?)
        """,
        (action, entity_type, entity_id, json.dumps(details or {})),
    )
