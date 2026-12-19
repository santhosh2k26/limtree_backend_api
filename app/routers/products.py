import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.database import db_session, utc_now_str
from app.models import BusinessId, ProductCreate, ProductOut, ProductStatus, ProductUpdate
from app.services.audit_service import record_audit_log
from app.services.inventory_service import get_product_stock

router = APIRouter(prefix="/products", tags=["Products"])


def _parse_json(val: Any, default: Any = None) -> Any:
    if val is None:
        return default
    if isinstance(val, (list, dict)):
        return val
    return json.loads(val)


def _row_to_product(conn, row: dict[str, Any]) -> ProductOut:
    stock = get_product_stock(conn, row["id"])
    return ProductOut(
        id=row["id"],
        business_id=row["business_id"],
        name=row["name"],
        category=row["category"],
        sku=row["sku"],
        description=row.get("description"),
        base_price=float(row["base_price"]),
        sale_price=float(row["sale_price"]),
        status=row["status"],
        rating=float(row["rating"]),
        reviews_count=int(row["reviews_count"]),
        hsn_code=row["hsn_code"],
        images=_parse_json(row.get("images"), []),
        components=_parse_json(row.get("components")),
        spin_360=_parse_json(row.get("spin_360")),
        features=_parse_json(row.get("features")),
        stock=stock,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


@router.get("", response_model=list[ProductOut])
def list_products(
    business_id: BusinessId | None = None,
    category: str | None = None,
    search: str | None = None,
    status: ProductStatus | None = Query(default="active"),
) -> list[ProductOut]:
    query = "SELECT * FROM products WHERE 1=1"
    params: list[Any] = []

    if status:
        query += " AND status = ?"
        params.append(status)
    if business_id:
        query += " AND business_id = ?"
        params.append(business_id)
    if category:
        query += " AND LOWER(category) = LOWER(?)"
        params.append(category)
    if search:
        query += " AND (LOWER(name) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)"
        term = f"%{search.lower()}%"
        params.extend([term, term])

    query += " ORDER BY business_id, created_at ASC"
    with db_session() as conn:
        rows = conn.fetchall(query, params)
        return [_row_to_product(conn, r) for r in rows]


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: str) -> ProductOut:
    with db_session() as conn:
        row = conn.fetchone("SELECT * FROM products WHERE id = ?", (product_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Product not found")
        return _row_to_product(conn, row)


@router.post("", response_model=ProductOut, status_code=201)
def create_product(payload: ProductCreate) -> ProductOut:
    product_id = payload.id or f"prod-{uuid.uuid4().hex[:8]}"
    with db_session() as conn:
        existing = conn.fetchone("SELECT id FROM products WHERE id = ?", (product_id,))
        if existing:
            raise HTTPException(status_code=409, detail="Product ID already exists")

        hsn_code = payload.hsn_code
        if not hsn_code:
            biz = conn.fetchone("SELECT hsn_code FROM businesses WHERE id = ?", (payload.business_id,))
            hsn_code = biz["hsn_code"] if biz else ""

        try:
            conn.execute(
                """
                INSERT INTO products
                    (id, business_id, name, category, sku, description, base_price, sale_price, status,
                     rating, reviews_count, hsn_code, images, components, spin_360, features)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    payload.business_id,
                    payload.name,
                    payload.category,
                    payload.sku,
                    payload.description,
                    payload.base_price,
                    payload.sale_price,
                    payload.status,
                    payload.rating,
                    payload.reviews_count,
                    hsn_code,
                    json.dumps(payload.images),
                    json.dumps(payload.components) if payload.components is not None else None,
                    json.dumps(payload.spin_360) if payload.spin_360 is not None else None,
                    json.dumps(payload.features) if payload.features is not None else None,
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        record_audit_log(
            conn,
            action="product_created",
            entity_type="product",
            entity_id=product_id,
            details={"name": payload.name, "business_id": payload.business_id, "sku": payload.sku},
        )
        row = conn.fetchone("SELECT * FROM products WHERE id = ?", (product_id,))
        return _row_to_product(conn, row)


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: str, payload: ProductUpdate) -> ProductOut:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return get_product(product_id)

    with db_session() as conn:
        existing = conn.fetchone("SELECT * FROM products WHERE id = ?", (product_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Product not found")

        column_map: dict[str, Any] = {}
        for field, val in updates.items():
            if field in ("images", "components", "spin_360", "features"):
                column_map[field] = json.dumps(val) if val is not None else None
            else:
                column_map[field] = val
        if conn.backend == "sqlite":
            column_map["updated_at"] = utc_now_str()

        set_clause = ", ".join(f"{col} = ?" for col in column_map)
        values = list(column_map.values()) + [product_id]
        try:
            conn.execute(f"UPDATE products SET {set_clause} WHERE id = ?", values)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        record_audit_log(
            conn,
            action="product_updated",
            entity_type="product",
            entity_id=product_id,
            details={"fields": list(updates.keys())},
        )
        row = conn.fetchone("SELECT * FROM products WHERE id = ?", (product_id,))
        return _row_to_product(conn, row)


@router.delete("/{product_id}")
def delete_product(product_id: str) -> dict[str, str]:
    with db_session() as conn:
        existing = conn.fetchone("SELECT id FROM products WHERE id = ?", (product_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Product not found")
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        record_audit_log(
            conn,
            action="product_deleted",
            entity_type="product",
            entity_id=product_id,
        )
    return {"status": "deleted", "id": product_id}
