from typing import Any

from fastapi import APIRouter, HTTPException

from app.database import db_session
from app.models import CustomerCreate, CustomerOut, CustomerUpdate
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/customers", tags=["Customers"])


def _row_to_customer(row: dict[str, Any]) -> CustomerOut:
    return CustomerOut(
        id=int(row["id"]),
        name=row["name"],
        email=row["email"],
        phone=row["phone"],
        address_line1=row["address_line1"],
        city=row["city"],
        state=row["state"],
        pincode=row["pincode"],
        country=row["country"],
        created_at=str(row["created_at"]),
    )


@router.get("", response_model=list[CustomerOut])
def list_customers(email: str | None = None) -> list[CustomerOut]:
    with db_session() as conn:
        if email:
            rows = conn.fetchall(
                "SELECT * FROM customers WHERE LOWER(email) = LOWER(?)",
                (email,),
            )
        else:
            rows = conn.fetchall("SELECT * FROM customers ORDER BY id DESC")
        return [_row_to_customer(r) for r in rows]


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int) -> CustomerOut:
    with db_session() as conn:
        row = conn.fetchone("SELECT * FROM customers WHERE id = ?", (customer_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Customer not found")
        return _row_to_customer(row)


@router.post("", response_model=CustomerOut, status_code=201)
def create_customer(payload: CustomerCreate) -> CustomerOut:
    with db_session() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO customers
                    (name, email, phone, address_line1, city, state, pincode, country)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.name,
                    payload.email,
                    payload.phone,
                    payload.address_line1,
                    payload.city,
                    payload.state,
                    payload.pincode,
                    payload.country,
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=409, detail="Customer email already exists or invalid data") from exc

        cid = cur.lastrowid
        record_audit_log(
            conn,
            action="customer_created",
            entity_type="customer",
            entity_id=str(cid),
            details={"email": payload.email},
        )
        row = conn.fetchone("SELECT * FROM customers WHERE id = ?", (cid,))
        return _row_to_customer(row)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, payload: CustomerUpdate) -> CustomerOut:
    updates = payload.model_dump(exclude_unset=True)
    with db_session() as conn:
        existing = conn.fetchone("SELECT * FROM customers WHERE id = ?", (customer_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Customer not found")
        if updates:
            set_clause = ", ".join(f"{c} = ?" for c in updates)
            conn.execute(
                f"UPDATE customers SET {set_clause} WHERE id = ?",
                list(updates.values()) + [customer_id],
            )
        row = conn.fetchone("SELECT * FROM customers WHERE id = ?", (customer_id,))
        return _row_to_customer(row)
