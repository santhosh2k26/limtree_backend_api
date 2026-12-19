import time
import uuid
from typing import Any

from app.database import DBConnectionWrapper


def get_product_stock(conn: DBConnectionWrapper, product_id: str) -> int:
    row = conn.fetchone(
        "SELECT COALESCE(SUM(quantity), 0) AS total_stock FROM inventory_batches WHERE product_id = ?",
        (product_id,),
    )
    return int(row["total_stock"]) if row else 0


def deduct_lifo_stock(
    conn: DBConnectionWrapper,
    product_id: str,
    quantity: int,
) -> list[dict[str, Any]]:
    """Deduct stock from inventory_batches in LIFO order (most recently created first)."""
    product = conn.fetchone("SELECT id, name FROM products WHERE id = ?", (product_id,))
    if not product:
        raise ValueError(f"Product '{product_id}' not found")

    available = get_product_stock(conn, product_id)
    if available < quantity:
        raise ValueError(
            f"Insufficient stock for '{product['name']}' (available={available}, requested={quantity})"
        )

    batches = conn.fetchall(
        """
        SELECT id, batch_code, quantity, cost_price
        FROM inventory_batches
        WHERE product_id = ? AND quantity > 0
        ORDER BY created_at DESC, id DESC
        """,
        (product_id,),
    )

    remaining_to_deduct = quantity
    deductions: list[dict[str, Any]] = []

    for batch in batches:
        if remaining_to_deduct <= 0:
            break
        take = min(int(batch["quantity"]), remaining_to_deduct)
        conn.execute(
            "UPDATE inventory_batches SET quantity = quantity - ? WHERE id = ?",
            (take, batch["id"]),
        )
        deductions.append(
            {
                "batch_id": batch["id"],
                "batch_code": batch["batch_code"],
                "product_id": product_id,
                "quantity": take,
                "cost_price": float(batch["cost_price"] or 0),
            }
        )
        remaining_to_deduct -= take

    return deductions


def restock_lifo_batch(
    conn: DBConnectionWrapper,
    product_id: str,
    quantity: int,
) -> str:
    """Create a restock batch in inventory_batches."""
    product = conn.fetchone("SELECT id, sale_price FROM products WHERE id = ?", (product_id,))
    if not product:
        raise ValueError(f"Product '{product_id}' not found")

    batch_id = f"batch-{int(time.time() * 1_000_000)}-{uuid.uuid4().hex[:4]}"
    batch_code = f"RST-{product_id.upper()}"
    conn.execute(
        """
        INSERT INTO inventory_batches (id, product_id, batch_code, quantity, cost_price)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            product_id,
            batch_code,
            quantity,
            round(float(product["sale_price"]) * 0.45, 2),
        ),
    )
    return batch_id
