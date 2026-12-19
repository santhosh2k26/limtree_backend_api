import json

from fastapi import APIRouter, HTTPException, Query

from app.database import db_session
from app.models import WishlistAdd, WishlistItemOut

router = APIRouter(prefix="/wishlist", tags=["Wishlist"])


def _get_wishlist(conn, session_id: str) -> list[WishlistItemOut]:
    rows = conn.fetchall(
        """
        SELECT w.id, w.session_id, w.product_id, w.created_at,
               p.name AS product_name, p.business_id, p.sale_price, p.images
        FROM wishlist_items w
        JOIN products p ON p.id = w.product_id
        WHERE w.session_id = ?
        ORDER BY w.id DESC
        """,
        (session_id,),
    )
    return [
        WishlistItemOut(
            id=int(r["id"]),
            session_id=r["session_id"],
            product_id=r["product_id"],
            product_name=r["product_name"],
            business_id=r["business_id"],
            sale_price=float(r["sale_price"]),
            images=r["images"] if isinstance(r["images"], list) else json.loads(r["images"] or "[]"),
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]


@router.get("", response_model=list[WishlistItemOut])
def list_wishlist(session_id: str = Query(default="default")) -> list[WishlistItemOut]:
    with db_session() as conn:
        return _get_wishlist(conn, session_id)


@router.post("", response_model=list[WishlistItemOut], status_code=201)
def add_to_wishlist(
    payload: WishlistAdd,
    session_id: str = Query(default="default"),
) -> list[WishlistItemOut]:
    with db_session() as conn:
        product = conn.fetchone("SELECT id FROM products WHERE id = ?", (payload.product_id,))
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")

        sql = (
            "INSERT IGNORE INTO wishlist_items (session_id, product_id) VALUES (?, ?)"
            if conn.backend == "mysql"
            else "INSERT OR IGNORE INTO wishlist_items (session_id, product_id) VALUES (?, ?)"
        )
        conn.execute(sql, (session_id, payload.product_id))
        return _get_wishlist(conn, session_id)


@router.delete("/{product_id}", response_model=list[WishlistItemOut])
def remove_from_wishlist(
    product_id: str,
    session_id: str = Query(default="default"),
) -> list[WishlistItemOut]:
    with db_session() as conn:
        cur = conn.execute(
            "DELETE FROM wishlist_items WHERE session_id = ? AND product_id = ?",
            (session_id, product_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Wishlist item not found")
        return _get_wishlist(conn, session_id)


@router.delete("")
def clear_wishlist(session_id: str = Query(default="default")) -> dict[str, str]:
    with db_session() as conn:
        conn.execute("DELETE FROM wishlist_items WHERE session_id = ?", (session_id,))
    return {"status": "cleared", "session_id": session_id}
