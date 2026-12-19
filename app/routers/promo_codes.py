from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session
from app.models import PromoCodeCreate, PromoCodeOut

router = APIRouter(prefix="/promo-codes", tags=["Promo Codes"])


def _row_to_promo(row: dict[str, Any]) -> PromoCodeOut:
    return PromoCodeOut(
        code=row["code"],
        discount_type=row["discount_type"],
        discount_value=float(row["discount_value"]),
        min_order_amount=float(row["min_order_amount"]),
        max_discount=float(row["max_discount"]) if row.get("max_discount") is not None else None,
        is_active=bool(row["is_active"]),
        expires_at=str(row["expires_at"]) if row.get("expires_at") is not None else None,
        created_at=str(row["created_at"]),
    )


@router.get("", response_model=list[PromoCodeOut])
def list_promo_codes(active_only: bool = True) -> list[PromoCodeOut]:
    query = "SELECT * FROM promo_codes"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY code ASC"
    with db_session() as conn:
        rows = conn.fetchall(query)
        return [_row_to_promo(r) for r in rows]


@router.post("", response_model=PromoCodeOut, status_code=201)
def create_promo_code(payload: PromoCodeCreate) -> PromoCodeOut:
    code_upper = payload.code.strip().upper()
    with db_session() as conn:
        try:
            conn.execute(
                """
                INSERT INTO promo_codes
                    (code, discount_type, discount_value, min_order_amount, max_discount, is_active, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code_upper,
                    payload.discount_type,
                    payload.discount_value,
                    payload.min_order_amount,
                    payload.max_discount,
                    1 if payload.is_active else 0,
                    payload.expires_at,
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=409, detail="Promo code already exists") from exc
        row = conn.fetchone("SELECT * FROM promo_codes WHERE code = ?", (code_upper,))
        return _row_to_promo(row)


@router.delete("/{code}")
def deactivate_promo_code(code: str) -> dict[str, str]:
    with db_session() as conn:
        cur = conn.execute("UPDATE promo_codes SET is_active = 0 WHERE UPPER(code) = UPPER(?)", (code,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Promo code not found")
    return {"status": "deactivated", "code": code.upper()}
