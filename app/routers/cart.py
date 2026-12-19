import json

from fastapi import APIRouter, HTTPException, Query

from app.database import db_session, utc_now_str
from app.models import CartItemOut, CartItemUpdate, CartItemUpsert, CartSummaryOut
from app.services.inventory_service import get_product_stock
from app.services.pricing_service import calculate_order_totals

router = APIRouter(prefix="/cart", tags=["Cart"])


def _parse_images(val) -> list[str]:
    if not val:
        return []
    return val if isinstance(val, list) else json.loads(val)


def _build_cart_summary(conn, session_id: str, promo_code: str | None) -> CartSummaryOut:
    rows = conn.fetchall(
        """
        SELECT c.id, c.session_id, c.product_id, c.quantity, c.selected_size, c.selected_variant,
               p.name AS product_name, p.business_id, p.sale_price AS unit_price, p.images,
               b.gst_rate
        FROM cart_items c
        JOIN products p ON p.id = c.product_id
        JOIN businesses b ON b.id = p.business_id
        WHERE c.session_id = ?
        ORDER BY c.id ASC
        """,
        (session_id,),
    )

    items: list[CartItemOut] = []
    pricing_lines: list[dict] = []
    for r in rows:
        unit_price = float(r["unit_price"])
        gst_rate = float(r["gst_rate"])
        line_total = round(unit_price * r["quantity"], 2)
        pricing_lines.append(
            {"line_total": line_total, "gst_rate": gst_rate, "business_id": r["business_id"]}
        )
        items.append(
            CartItemOut(
                id=int(r["id"]),
                session_id=r["session_id"],
                product_id=r["product_id"],
                product_name=r["product_name"],
                business_id=r["business_id"],
                unit_price=unit_price,
                gst_rate=gst_rate,
                quantity=int(r["quantity"]),
                selected_size=r["selected_size"],
                selected_variant=r["selected_variant"],
                line_total=line_total,
                images=_parse_images(r.get("images")),
            )
        )

    totals = calculate_order_totals(conn, pricing_lines, promo_code)
    return CartSummaryOut(
        session_id=session_id,
        items=items,
        subtotal=totals["subtotal"],
        discount_amount=totals["discount_amount"],
        gst_amount=totals["gst_amount"],
        shipping_charge=totals["shipping_charge"],
        total_amount=totals["total_amount"],
        coupon_applied=totals["coupon_applied"],
    )


@router.get("", response_model=CartSummaryOut)
def get_cart(
    session_id: str = Query(default="default"),
    promo_code: str | None = Query(default=None),
) -> CartSummaryOut:
    with db_session() as conn:
        return _build_cart_summary(conn, session_id, promo_code)


@router.post("/items", response_model=CartSummaryOut, status_code=201)
def add_or_increment_cart_item(
    payload: CartItemUpsert,
    session_id: str = Query(default="default"),
    promo_code: str | None = Query(default=None),
) -> CartSummaryOut:
    now = utc_now_str()
    with db_session() as conn:
        product = conn.fetchone(
            "SELECT id, status FROM products WHERE id = ?",
            (payload.product_id,),
        )
        if not product or product["status"] != "active":
            raise HTTPException(status_code=404, detail="Product not found or inactive")

        stock = get_product_stock(conn, payload.product_id)
        existing = conn.fetchone(
            """
            SELECT id, quantity FROM cart_items
            WHERE session_id = ? AND product_id = ? AND selected_size = ? AND selected_variant = ?
            """,
            (session_id, payload.product_id, payload.selected_size, payload.selected_variant),
        )

        new_qty = payload.quantity + (int(existing["quantity"]) if existing else 0)
        if new_qty > stock:
            raise HTTPException(
                status_code=400,
                detail=f"Requested quantity ({new_qty}) exceeds available stock ({stock})",
            )

        if existing:
            conn.execute(
                "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE id = ?",
                (new_qty, now, existing["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO cart_items
                    (session_id, product_id, quantity, selected_size, selected_variant)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    payload.product_id,
                    payload.quantity,
                    payload.selected_size,
                    payload.selected_variant,
                ),
            )
        return _build_cart_summary(conn, session_id, promo_code)


@router.patch("/items/{item_id}", response_model=CartSummaryOut)
def update_cart_item(
    item_id: int,
    payload: CartItemUpdate,
    session_id: str = Query(default="default"),
    promo_code: str | None = Query(default=None),
) -> CartSummaryOut:
    with db_session() as conn:
        row = conn.fetchone(
            "SELECT id, product_id FROM cart_items WHERE id = ? AND session_id = ?",
            (item_id, session_id),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Cart item not found")
        stock = get_product_stock(conn, row["product_id"])
        if payload.quantity > stock:
            raise HTTPException(
                status_code=400,
                detail=f"Requested quantity ({payload.quantity}) exceeds available stock ({stock})",
            )
        conn.execute(
            "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE id = ?",
            (payload.quantity, utc_now_str(), item_id),
        )
        return _build_cart_summary(conn, session_id, promo_code)


@router.delete("/items/{item_id}", response_model=CartSummaryOut)
def remove_cart_item(
    item_id: int,
    session_id: str = Query(default="default"),
    promo_code: str | None = Query(default=None),
) -> CartSummaryOut:
    with db_session() as conn:
        cur = conn.execute(
            "DELETE FROM cart_items WHERE id = ? AND session_id = ?",
            (item_id, session_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Cart item not found")
        return _build_cart_summary(conn, session_id, promo_code)


@router.delete("", response_model=CartSummaryOut)
def clear_cart(session_id: str = Query(default="default")) -> CartSummaryOut:
    with db_session() as conn:
        conn.execute("DELETE FROM cart_items WHERE session_id = ?", (session_id,))
        return _build_cart_summary(conn, session_id, None)
