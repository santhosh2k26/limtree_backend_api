import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session, utc_now_str
from app.models import ReturnCreate, ReturnOut, ReturnStatus, ReturnStatusUpdate
from app.services.audit_service import record_audit_log
from app.services.inventory_service import restock_lifo_batch

router = APIRouter(prefix="/returns", tags=["Returns"])


def _row_to_return(row: dict[str, Any]) -> ReturnOut:
    return ReturnOut(
        id=row["id"],
        order_id=row["order_id"],
        product_id=row["product_id"],
        reason=row["reason"],
        status=row["status"],
        refund_amount=float(row["refund_amount"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


@router.get("", response_model=list[ReturnOut])
def list_returns(
    status: ReturnStatus | None = None,
    order_id: str | None = None,
) -> list[ReturnOut]:
    query = "SELECT * FROM returns WHERE 1=1"
    params: list[Any] = []
    if status:
        query += " AND status = ?"
        params.append(status)
    if order_id:
        query += " AND order_id = ?"
        params.append(order_id)
    query += " ORDER BY created_at DESC"

    with db_session() as conn:
        rows = conn.fetchall(query, params)
        return [_row_to_return(r) for r in rows]


@router.post("", response_model=ReturnOut, status_code=201)
def create_return(payload: ReturnCreate) -> ReturnOut:
    with db_session() as conn:
        order = conn.fetchone("SELECT order_id FROM orders WHERE order_id = ?", (payload.order_id,))
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        matching = conn.fetchall(
            "SELECT quantity, unit_price FROM order_items WHERE order_id = ? AND product_id = ?",
            (payload.order_id, payload.product_id),
        )
        if not matching:
            raise HTTPException(status_code=400, detail="Product was not part of this order")

        refund_amount = round(float(matching[0]["unit_price"]), 2)
        return_id = f"RET-{uuid.uuid4().hex[:8].upper()}"

        conn.execute(
            """
            INSERT INTO returns (id, order_id, product_id, reason, status, refund_amount)
            VALUES (?, ?, ?, ?, 'requested', ?)
            """,
            (return_id, payload.order_id, payload.product_id, payload.reason, refund_amount),
        )

        record_audit_log(
            conn,
            action="return_requested",
            entity_type="return",
            entity_id=return_id,
            details={"order_id": payload.order_id, "product_id": payload.product_id},
        )
        row = conn.fetchone("SELECT * FROM returns WHERE id = ?", (return_id,))
        return _row_to_return(row)


@router.patch("/{return_id}/status", response_model=ReturnOut)
def update_return_status(return_id: str, payload: ReturnStatusUpdate) -> ReturnOut:
    with db_session() as conn:
        existing = conn.fetchone("SELECT * FROM returns WHERE id = ?", (return_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Return request not found")

        if payload.status in ("approved", "refunded") and payload.restock and existing["status"] not in ("approved", "refunded"):
            restock_lifo_batch(conn, existing["product_id"], payload.restock_quantity)

        refund_amount = (
            payload.refund_amount if payload.refund_amount is not None else float(existing["refund_amount"])
        )

        if conn.backend == "sqlite":
            conn.execute(
                "UPDATE returns SET status = ?, refund_amount = ?, updated_at = ? WHERE id = ?",
                (payload.status, refund_amount, utc_now_str(), return_id),
            )
        else:
            conn.execute(
                "UPDATE returns SET status = ?, refund_amount = ? WHERE id = ?",
                (payload.status, refund_amount, return_id),
            )

        record_audit_log(
            conn,
            action="return_status_updated",
            entity_type="return",
            entity_id=return_id,
            details={"from": existing["status"], "to": payload.status},
        )
        row = conn.fetchone("SELECT * FROM returns WHERE id = ?", (return_id,))
        return _row_to_return(row)
