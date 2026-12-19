import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import DBConnectionWrapper, db_session
from app.models import FulfillmentStatus, OrderCreate, OrderItemOut, OrderOut, OrderStatusUpdate
from app.services.audit_service import record_audit_log
from app.services.email_service import send_email
from app.services.inventory_service import deduct_lifo_stock, restock_lifo_batch
from app.services.pricing_service import calculate_order_totals

router = APIRouter(prefix="/orders", tags=["Orders"])


def _parse_json(val: Any, default: Any = None) -> Any:
    if val is None:
        return default
    if isinstance(val, (list, dict)):
        return val
    return json.loads(val)


def _row_to_order(conn: DBConnectionWrapper, row: dict[str, Any]) -> OrderOut:
    item_rows = conn.fetchall(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
        (row["order_id"],),
    )
    items = [
        OrderItemOut(
            id=int(ir["id"]),
            order_id=ir["order_id"],
            product_id=ir["product_id"],
            business_id=ir["business_id"],
            product_name=ir["product_name"],
            selected_size=ir.get("selected_size"),
            selected_variant=ir.get("selected_variant"),
            quantity=int(ir["quantity"]),
            unit_price=float(ir["unit_price"]),
            gst_rate=float(ir["gst_rate"]),
            line_total=float(ir["line_total"]),
        )
        for ir in item_rows
    ]
    return OrderOut(
        order_id=row["order_id"],
        invoice_number=row["invoice_number"],
        customer_id=row.get("customer_id"),
        customer_snapshot=_parse_json(row.get("customer_snapshot"), {}),
        items=items,
        subtotal=float(row["subtotal"]),
        discount_amount=float(row["discount_amount"]),
        coupon_applied=row.get("coupon_applied"),
        shipping_charge=float(row["shipping_charge"]),
        shipping_method=row["shipping_method"],
        tax_breakdown=_parse_json(row.get("tax_breakdown"), {}),
        total_amount=float(row["total_amount"]),
        payment_status=row["payment_status"],
        payment_method=row["payment_method"],
        payment_transaction_id=row.get("payment_transaction_id"),
        fulfillment_status=row["fulfillment_status"],
        tracking_number=row.get("tracking_number"),
        carrier=row.get("carrier"),
        tracking_url=row.get("tracking_url"),
        lifo_allocations=_parse_json(row.get("lifo_allocations")),
        created_at=str(row["created_at"]),
    )


@router.get("", response_model=list[OrderOut])
def list_orders(
    fulfillment_status: FulfillmentStatus | None = None,
    customer_id: int | None = None,
) -> list[OrderOut]:
    query = "SELECT * FROM orders WHERE 1=1"
    params: list[Any] = []
    if fulfillment_status:
        query += " AND fulfillment_status = ?"
        params.append(fulfillment_status)
    if customer_id is not None:
        query += " AND customer_id = ?"
        params.append(customer_id)
    query += " ORDER BY created_at DESC"

    with db_session() as conn:
        rows = conn.fetchall(query, params)
        return [_row_to_order(conn, r) for r in rows]


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: str) -> OrderOut:
    with db_session() as conn:
        row = conn.fetchone("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")
        return _row_to_order(conn, row)


@router.post("", response_model=OrderOut, status_code=201)
def create_order(payload: OrderCreate) -> OrderOut:
    with db_session() as conn:
        requested_items: list[dict[str, Any]] = []
        if payload.items:
            requested_items = [item.model_dump() for item in payload.items]
        else:
            cart_rows = conn.fetchall(
                "SELECT product_id, quantity, selected_size, selected_variant FROM cart_items WHERE session_id = ?",
                (payload.session_id,),
            )
            requested_items = [
                {
                    "product_id": r["product_id"],
                    "quantity": int(r["quantity"]),
                    "selected_size": r["selected_size"],
                    "selected_variant": r["selected_variant"],
                }
                for r in cart_rows
            ]

        if not requested_items:
            raise HTTPException(status_code=400, detail="No items provided and cart is empty")

        resolved_items: list[dict[str, Any]] = []
        all_lifo_allocations: list[dict[str, Any]] = []

        for item in requested_items:
            prod = conn.fetchone(
                """
                SELECT p.id, p.business_id, p.name, p.sale_price, b.gst_rate
                FROM products p
                JOIN businesses b ON b.id = p.business_id
                WHERE p.id = ? AND p.status = 'active'
                """,
                (item["product_id"],),
            )
            if not prod:
                raise HTTPException(
                    status_code=404,
                    detail=f"Product '{item['product_id']}' not found or inactive",
                )
            try:
                deductions = deduct_lifo_stock(conn, prod["id"], item["quantity"])
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            all_lifo_allocations.extend(deductions)
            unit_price = float(prod["sale_price"])
            gst_rate = float(prod["gst_rate"])
            line_total = round(unit_price * item["quantity"], 2)
            resolved_items.append(
                {
                    "product_id": prod["id"],
                    "business_id": prod["business_id"],
                    "product_name": prod["name"],
                    "selected_size": item.get("selected_size") or None,
                    "selected_variant": item.get("selected_variant") or None,
                    "quantity": item["quantity"],
                    "unit_price": unit_price,
                    "gst_rate": gst_rate,
                    "line_total": line_total,
                }
            )

        totals = calculate_order_totals(
            conn,
            resolved_items,
            payload.coupon_applied,
            payload.shipping_method,
        )

        customer_id = payload.customer_id
        if customer_id is None:
            existing_cust = conn.fetchone(
                "SELECT id FROM customers WHERE LOWER(email) = LOWER(?)",
                (payload.customer_email,),
            )
            if existing_cust:
                customer_id = int(existing_cust["id"])
            else:
                cur_cust = conn.execute(
                    """
                    INSERT INTO customers (name, email, phone, address_line1, city, state, pincode, country)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'India')
                    """,
                    (
                        payload.customer_name,
                        payload.customer_email,
                        payload.customer_phone,
                        payload.shipping_address,
                        payload.city,
                        payload.state,
                        payload.pincode,
                    ),
                )
                customer_id = int(cur_cust.lastrowid)

        order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
        invoice_number = f"INV-{uuid.uuid4().hex[:8].upper()}"
        customer_snapshot = {
            "name": payload.customer_name,
            "email": payload.customer_email,
            "phone": payload.customer_phone,
            "shipping_address": payload.shipping_address,
            "city": payload.city,
            "state": payload.state,
            "pincode": payload.pincode,
        }

        conn.execute(
            """
            INSERT INTO orders
                (order_id, invoice_number, customer_id, customer_snapshot, subtotal, discount_amount,
                 coupon_applied, shipping_charge, shipping_method, tax_breakdown, total_amount,
                 payment_status, payment_method, payment_transaction_id, fulfillment_status, lifo_allocations)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed', ?)
            """,
            (
                order_id,
                invoice_number,
                customer_id,
                json.dumps(customer_snapshot),
                totals["subtotal"],
                totals["discount_amount"],
                totals["coupon_applied"],
                totals["shipping_charge"],
                payload.shipping_method,
                json.dumps(totals["tax_breakdown"]),
                totals["total_amount"],
                payload.payment_status,
                payload.payment_method,
                payload.payment_transaction_id,
                json.dumps(all_lifo_allocations),
            ),
        )

        for item in resolved_items:
            conn.execute(
                """
                INSERT INTO order_items
                    (order_id, product_id, business_id, product_name, selected_size, selected_variant,
                     quantity, unit_price, gst_rate, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["product_id"],
                    item["business_id"],
                    item["product_name"],
                    item["selected_size"],
                    item["selected_variant"],
                    item["quantity"],
                    item["unit_price"],
                    item["gst_rate"],
                    item["line_total"],
                ),
            )

        if payload.clear_cart and not payload.items:
            conn.execute("DELETE FROM cart_items WHERE session_id = ?", (payload.session_id,))

        record_audit_log(
            conn,
            action="order_created",
            entity_type="order",
            entity_id=order_id,
            details={"total_amount": totals["total_amount"], "item_count": len(resolved_items)},
        )

        if payload.send_confirmation_email:
            send_email(
                conn,
                recipient=payload.customer_email,
                template_key="order_confirmation",
                variables={
                    "customer_name": payload.customer_name,
                    "order_id": order_id,
                    "total": f"{totals['total_amount']:.2f}",
                },
                email_type="order_confirmation",
                metadata={"order_id": order_id},
            )

        row = conn.fetchone("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        return _row_to_order(conn, row)


@router.patch("/{order_id}/status", response_model=OrderOut)
def update_order_status(order_id: str, payload: OrderStatusUpdate) -> OrderOut:
    with db_session() as conn:
        existing = conn.fetchone("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Order not found")

        prev_status = existing["fulfillment_status"]
        if prev_status == "Cancelled" and payload.fulfillment_status != "Cancelled":
            raise HTTPException(status_code=400, detail="Cannot reopen a cancelled order")

        if payload.fulfillment_status == "Cancelled" and prev_status != "Cancelled":
            order_items = conn.fetchall(
                "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
                (order_id,),
            )
            for item in order_items:
                restock_lifo_batch(conn, item["product_id"], int(item["quantity"]))

        payment_status = payload.payment_status or existing["payment_status"]
        tracking_number = payload.tracking_number if payload.tracking_number is not None else existing.get("tracking_number")
        conn.execute(
            "UPDATE orders SET fulfillment_status = ?, payment_status = ?, tracking_number = ? WHERE order_id = ?",
            (payload.fulfillment_status, payment_status, tracking_number, order_id),
        )

        record_audit_log(
            conn,
            action="order_status_updated",
            entity_type="order",
            entity_id=order_id,
            details={"from": prev_status, "to": payload.fulfillment_status},
        )

        if payload.send_status_email:
            snapshot = _parse_json(existing.get("customer_snapshot"), {})
            recipient = snapshot.get("email")
            if recipient:
                send_email(
                    conn,
                    recipient=recipient,
                    template_key="order_status_update",
                    variables={"order_id": order_id, "status": payload.fulfillment_status},
                    email_type="order_status",
                    metadata={"order_id": order_id, "status": payload.fulfillment_status},
                )

        row = conn.fetchone("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        return _row_to_order(conn, row)
