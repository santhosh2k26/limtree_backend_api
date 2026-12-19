from datetime import datetime, timezone
from typing import Any

from app.database import DBConnectionWrapper


def get_store_settings_row(conn: DBConnectionWrapper) -> dict[str, Any]:
    row = conn.fetchone("SELECT * FROM store_settings WHERE id = 1")
    if not row:
        return {
            "free_shipping_threshold": 999.0,
            "standard_shipping_rate": 49.0,
            "express_shipping_rate": 99.0,
        }
    return row


def calculate_order_totals(
    conn: DBConnectionWrapper,
    line_items: list[dict[str, Any]],
    coupon_code: str | None = None,
    shipping_method: str = "Standard Delivery",
) -> dict[str, Any]:
    """Calculate subtotal, promo discount, per-business GST breakdown, shipping, and total."""
    subtotal = round(sum(float(item["line_total"]) for item in line_items), 2)
    discount_amount = 0.0
    applied_coupon: str | None = None

    if coupon_code:
        code_upper = coupon_code.strip().upper()
        promo = conn.fetchone(
            "SELECT * FROM promo_codes WHERE UPPER(code) = ? AND is_active = 1",
            (code_upper,),
        )
        if promo:
            not_expired = True
            if promo.get("expires_at"):
                exp = promo["expires_at"]
                if isinstance(exp, str):
                    exp = datetime.fromisoformat(exp)
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                not_expired = datetime.now(timezone.utc) <= exp

            if not_expired and subtotal >= float(promo["min_order_amount"]):
                applied_coupon = promo["code"]
                if promo["discount_type"] == "percent":
                    raw_disc = subtotal * (float(promo["discount_value"]) / 100.0)
                    if promo.get("max_discount") is not None:
                        raw_disc = min(raw_disc, float(promo["max_discount"]))
                    discount_amount = round(raw_disc, 2)
                elif promo["discount_type"] == "flat":
                    discount_amount = round(min(subtotal, float(promo["discount_value"])), 2)

    discount_ratio = (discount_amount / subtotal) if subtotal > 0 else 0.0
    gst_amount = 0.0
    by_business: dict[str, float] = {}
    for item in line_items:
        taxable_line = float(item["line_total"]) * (1.0 - discount_ratio)
        line_gst = round(taxable_line * (float(item["gst_rate"]) / 100.0), 2)
        gst_amount += line_gst
        biz = item.get("business_id", "unknown")
        by_business[biz] = round(by_business.get(biz, 0.0) + line_gst, 2)
    gst_amount = round(gst_amount, 2)

    settings = get_store_settings_row(conn)
    free_threshold = float(settings.get("free_shipping_threshold", 999.0))
    std_rate = float(settings.get("standard_shipping_rate", 49.0))
    exp_rate = float(settings.get("express_shipping_rate", 99.0))

    taxable_total = max(0.0, subtotal - discount_amount)
    if subtotal == 0:
        shipping_charge = 0.0
    elif "express" in shipping_method.lower():
        shipping_charge = exp_rate
    else:
        shipping_charge = 0.0 if taxable_total >= free_threshold else std_rate

    total_amount = round(taxable_total + gst_amount + shipping_charge, 2)

    return {
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "gst_amount": gst_amount,
        "shipping_charge": round(shipping_charge, 2),
        "total_amount": total_amount,
        "coupon_applied": applied_coupon,
        "tax_breakdown": {
            "total_gst": gst_amount,
            "by_business": by_business,
        },
    }
