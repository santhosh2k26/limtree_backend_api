import json
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session
from app.models import BusinessOut

router = APIRouter(prefix="/businesses", tags=["Businesses"])


def _parse_json(val: Any) -> Any:
    if val is None or isinstance(val, (list, dict)):
        return val
    return json.loads(val)


def _row_to_business(r: dict[str, Any]) -> BusinessOut:
    return BusinessOut(
        id=r["id"],
        name=r["name"],
        tagline=r["tagline"],
        category=r["category"],
        description=r.get("description"),
        badge=r.get("badge"),
        banner_img=r.get("banner_img"),
        attributes=_parse_json(r.get("attributes")),
        hsn_code=r["hsn_code"],
        gst_rate=float(r["gst_rate"]),
        return_window_days=int(r["return_window_days"]),
        created_at=str(r["created_at"]),
    )


@router.get("", response_model=list[BusinessOut])
def list_businesses() -> list[BusinessOut]:
    with db_session() as conn:
        rows = conn.fetchall("SELECT * FROM businesses ORDER BY created_at ASC")
        return [_row_to_business(r) for r in rows]


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(business_id: str) -> BusinessOut:
    with db_session() as conn:
        r = conn.fetchone("SELECT * FROM businesses WHERE id = ?", (business_id,))
        if not r:
            raise HTTPException(status_code=404, detail="Business not found")
        return _row_to_business(r)
