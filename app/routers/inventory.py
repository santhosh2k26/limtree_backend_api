import time
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session
from app.models import InventoryBatchCreate, InventoryBatchOut
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _row_to_batch(row: dict[str, Any]) -> InventoryBatchOut:
    return InventoryBatchOut(
        id=row["id"],
        product_id=row["product_id"],
        batch_code=row["batch_code"],
        quantity=int(row["quantity"]),
        cost_price=float(row["cost_price"] or 0),
        expiry_date=str(row["expiry_date"]) if row.get("expiry_date") is not None else None,
        created_at=str(row["created_at"]),
    )


@router.get("/batches", response_model=list[InventoryBatchOut])
def list_batches(product_id: str | None = None) -> list[InventoryBatchOut]:
    query = "SELECT * FROM inventory_batches WHERE 1=1"
    params: list[Any] = []
    if product_id:
        query += " AND product_id = ?"
        params.append(product_id)
    query += " ORDER BY created_at DESC, id DESC"

    with db_session() as conn:
        rows = conn.fetchall(query, params)
        return [_row_to_batch(r) for r in rows]


@router.post("/batches", response_model=InventoryBatchOut, status_code=201)
def create_batch(payload: InventoryBatchCreate) -> InventoryBatchOut:
    batch_id = f"batch-{int(time.time() * 1_000_000)}-{uuid.uuid4().hex[:4]}"
    with db_session() as conn:
        prod = conn.fetchone("SELECT id FROM products WHERE id = ?", (payload.product_id,))
        if not prod:
            raise HTTPException(status_code=404, detail="Product not found")

        conn.execute(
            """
            INSERT INTO inventory_batches (id, product_id, batch_code, quantity, cost_price, expiry_date)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                payload.product_id,
                payload.batch_code,
                payload.quantity,
                payload.cost_price,
                payload.expiry_date,
            ),
        )

        record_audit_log(
            conn,
            action="inventory_batch_added",
            entity_type="inventory_batch",
            entity_id=batch_id,
            details={
                "product_id": payload.product_id,
                "quantity": payload.quantity,
                "cost_price": payload.cost_price,
            },
        )
        row = conn.fetchone("SELECT * FROM inventory_batches WHERE id = ?", (batch_id,))
        return _row_to_batch(row)


@router.get("/valuation")
def get_lifo_valuation() -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.fetchall(
            """
            SELECT b.product_id, p.name AS product_name, p.business_id,
                   SUM(b.quantity) AS units_remaining,
                   ROUND(SUM(b.quantity * COALESCE(b.cost_price, 0)), 2) AS total_cost_value
            FROM inventory_batches b
            JOIN products p ON p.id = b.product_id
            WHERE b.quantity > 0
            GROUP BY b.product_id, p.name, p.business_id
            ORDER BY p.business_id, p.name
            """
        )

        by_product = [
            {
                "product_id": r["product_id"],
                "product_name": r["product_name"],
                "business_id": r["business_id"],
                "units_remaining": int(r["units_remaining"] or 0),
                "total_cost_value": float(r["total_cost_value"] or 0.0),
            }
            for r in rows
        ]
        total_units = sum(r["units_remaining"] for r in by_product)
        total_value = round(sum(r["total_cost_value"] for r in by_product), 2)
        return {
            "valuation_method": "LIFO",
            "total_units": total_units,
            "total_cost_value": total_value,
            "products": by_product,
        }
