from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_limetree.db"

    import app.config as config

    monkeypatch.setattr(config, "DB_BACKEND", "sqlite")
    monkeypatch.setattr(config, "DB_PATH", db_file)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def test_root_health_businesses_and_products(client: TestClient):
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["status"] == "ok"

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    businesses = client.get("/api/businesses").json()
    assert len(businesses) == 3
    gst_by_id = {b["id"]: b["gst_rate"] for b in businesses}
    assert gst_by_id == {"riyaa-trends": 5.0, "glow-home": 18.0, "earkart": 3.0}

    products = client.get("/api/products").json()
    assert len(products) == 3


def test_product_and_customer_crud(client: TestClient):
    created = client.post(
        "/api/products",
        json={
            "business_id": "glow-home",
            "name": "Lavender Linen Mist",
            "category": "Room Mists",
            "sku": "GH-MIST-999",
            "base_price": 999.0,
            "sale_price": 799.0,
            "images": ["assets/lavender.jpg"],
        },
    )
    assert created.status_code == 201
    pid = created.json()["id"]

    patched = client.patch(f"/api/products/{pid}", json={"sale_price": 849.0})
    assert patched.status_code == 200
    assert patched.json()["sale_price"] == 849.0

    deleted = client.delete(f"/api/products/{pid}")
    assert deleted.status_code == 200

    cust = client.post(
        "/api/customers",
        json={
            "name": "Riya Sharma",
            "email": "riya@example.com",
            "phone": "9876543210",
            "address_line1": "12 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
        },
    )
    assert cust.status_code == 201
    assert cust.json()["email"] == "riya@example.com"


def test_cart_wishlist_order_lifo_and_returns(client: TestClient):
    session = "cust-1"

    w_add = client.post("/api/wishlist", params={"session_id": session}, json={"product_id": "ek-001"})
    assert w_add.status_code == 201
    assert len(w_add.json()) == 1

    c_add = client.post(
        "/api/cart/items",
        params={"session_id": session, "promo_code": "LIMETREE10"},
        json={"product_id": "gh-001", "quantity": 2, "selected_size": "200g", "selected_variant": "Amber Jar"},
    )
    assert c_add.status_code == 201
    cart = c_add.json()
    assert cart["subtotal"] == 2598.0
    assert cart["discount_amount"] == 259.8
    assert cart["coupon_applied"] == "LIMETREE10"

    batch_res = client.post(
        "/api/inventory/batches",
        json={
            "product_id": "gh-001",
            "batch_code": "NEW-GH-001",
            "quantity": 5,
            "cost_price": 600.0,
        },
    )
    assert batch_res.status_code == 201

    order_res = client.post(
        "/api/orders",
        json={
            "session_id": session,
            "customer_name": "Ananya",
            "customer_email": "ananya@example.com",
            "customer_phone": "9988776655",
            "shipping_address": "12 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
            "coupon_applied": "LIMETREE10",
        },
    )
    assert order_res.status_code == 201
    order = order_res.json()
    assert order["fulfillment_status"] == "Confirmed"
    assert order["items"][0]["gst_rate"] == 18.0
    assert order["lifo_allocations"][0]["batch_code"] == "NEW-GH-001"

    batches = client.get("/api/inventory/batches", params={"product_id": "gh-001"}).json()
    newest_batch = next(b for b in batches if b["batch_code"] == "NEW-GH-001")
    assert newest_batch["quantity"] == 3

    assert client.get("/api/cart", params={"session_id": session}).json()["items"] == []

    ret_res = client.post(
        "/api/returns",
        json={
            "order_id": order["order_id"],
            "product_id": "gh-001",
            "reason": "Wrong fragrance",
        },
    )
    assert ret_res.status_code == 201
    ret_id = ret_res.json()["id"]

    approve_res = client.patch(
        f"/api/returns/{ret_id}/status",
        json={"status": "approved", "restock": True, "restock_quantity": 1},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    val = client.get("/api/inventory/valuation").json()
    assert val["valuation_method"] == "LIFO"
    assert val["total_units"] > 0

    logs = client.get("/api/audit-logs").json()
    assert len(logs) >= 3


def test_settings_promo_codes_and_email_otp(client: TestClient):
    promos = client.get("/api/promo-codes").json()
    assert any(p["code"] == "LIMETREE10" for p in promos)

    s_get = client.get("/api/settings")
    assert s_get.status_code == 200
    assert s_get.json()["store_name"] == "LIMETREE"

    s_put = client.put("/api/settings", json={"free_shipping_threshold": 1499.0})
    assert s_put.status_code == 200
    assert s_put.json()["free_shipping_threshold"] == 1499.0

    otp_send = client.post("/api/email/otp/send", json={"email": "user@example.com", "purpose": "login"})
    assert otp_send.status_code == 200
    dev_otp = otp_send.json()["dev_otp"]

    otp_verify = client.post(
        "/api/email/otp/verify",
        json={"email": "user@example.com", "otp": dev_otp, "purpose": "login"},
    )
    assert otp_verify.status_code == 200
    assert otp_verify.json()["verified"] is True
    assert "verification_token" in otp_verify.json()

    logs = client.get("/api/email/logs", params={"recipient": "user@example.com"}).json()
    assert len(logs) == 1
    assert logs[0]["status"] == "sent"
