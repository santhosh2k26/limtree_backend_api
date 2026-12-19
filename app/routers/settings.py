import json
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session
from app.models import StoreSettingsUpdate
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/settings", tags=["Store Settings"])


def _format_settings(row: dict[str, Any]) -> dict[str, Any]:
    countries = row.get("supported_international_countries")
    if isinstance(countries, str):
        countries = json.loads(countries)
    return {
        "id": int(row["id"]),
        "store_name": row["store_name"],
        "tagline": row["tagline"],
        "support_email": row["support_email"],
        "support_phone": row["support_phone"],
        "support_whatsapp": row["support_whatsapp"],
        "support_hours": row["support_hours"],
        "legal_entity": row["legal_entity"],
        "gstin": row["gstin"],
        "registered_state": row["registered_state"],
        "state_code": row["state_code"],
        "registered_address": row["registered_address"],
        "free_shipping_threshold": float(row["free_shipping_threshold"]),
        "standard_shipping_rate": float(row["standard_shipping_rate"]),
        "express_shipping_rate": float(row["express_shipping_rate"]),
        "international_shipping_enabled": bool(row["international_shipping_enabled"]),
        "international_flat_rate": float(row["international_flat_rate"]),
        "supported_international_countries": countries or [],
        "hide_out_of_stock": bool(row["hide_out_of_stock"]),
        "inventory_costing_method": row["inventory_costing_method"],
        "return_eligible_days": int(row["return_eligible_days"]),
        "updated_at": str(row["updated_at"]),
    }


@router.get("")
def get_settings() -> dict[str, Any]:
    with db_session() as conn:
        row = conn.fetchone("SELECT * FROM store_settings WHERE id = 1")
        if not row:
            raise HTTPException(status_code=404, detail="Store settings not found")
        return _format_settings(row)


@router.put("")
def update_settings(payload: StoreSettingsUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    with db_session() as conn:
        existing = conn.fetchone("SELECT * FROM store_settings WHERE id = 1")
        if not existing:
            raise HTTPException(status_code=404, detail="Store settings not found")
        if updates:
            col_map = {
                k: (1 if v else 0) if k == "hide_out_of_stock" else v
                for k, v in updates.items()
            }
            set_clause = ", ".join(f"{c} = ?" for c in col_map)
            conn.execute(
                f"UPDATE store_settings SET {set_clause} WHERE id = 1",
                list(col_map.values()),
            )
            record_audit_log(
                conn,
                action="store_settings_updated",
                entity_type="store_settings",
                entity_id="1",
                details={"keys": list(updates.keys())},
            )
        row = conn.fetchone("SELECT * FROM store_settings WHERE id = 1")
        return _format_settings(row)
