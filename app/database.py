import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import pymysql
from pymysql.cursors import DictCursor

from app import config

# SQLite mirror of the Ubuntu MySQL `limetree` schema (used for local fallback & pytest)
SQLITE_MIRROR_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS businesses (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  tagline TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL,
  description TEXT,
  badge TEXT,
  banner_img TEXT,
  attributes TEXT,
  hsn_code TEXT NOT NULL,
  gst_rate REAL NOT NULL DEFAULT 18.0,
  return_window_days INTEGER NOT NULL DEFAULT 7,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO businesses (id, name, tagline, category, hsn_code, gst_rate, return_window_days) VALUES
  ('riyaa-trends', 'Riyaa Trends', 'Modern Everyday Comfort & Elevated Tailoring', 'Clothing & Fashion', '610910', 5.0, 7),
  ('glow-home', 'Glow Home', 'Hand-Poured Luxury Scented Candles & Home Fragrance', 'Home Fragrance', '340600', 18.0, 7),
  ('earkart', 'Earkart', 'Handcrafted Earrings & Minimalist Ear Studs', 'Fashion Jewellery', '711790', 3.0, 7);

CREATE TABLE IF NOT EXISTS products (
  id TEXT PRIMARY KEY,
  business_id TEXT NOT NULL,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  sku TEXT NOT NULL UNIQUE,
  description TEXT,
  base_price REAL NOT NULL,
  sale_price REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','draft','archived')),
  rating REAL NOT NULL DEFAULT 5.0,
  reviews_count INTEGER NOT NULL DEFAULT 0,
  hsn_code TEXT NOT NULL DEFAULT '',
  images TEXT NOT NULL DEFAULT '[]',
  components TEXT,
  spin_360 TEXT,
  features TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS customers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  phone TEXT NOT NULL,
  address_line1 TEXT NOT NULL DEFAULT '',
  city TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT '',
  pincode TEXT NOT NULL DEFAULT '',
  country TEXT NOT NULL DEFAULT 'India',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS promo_codes (
  code TEXT PRIMARY KEY,
  discount_type TEXT NOT NULL CHECK (discount_type IN ('percent', 'flat')),
  discount_value REAL NOT NULL,
  min_order_amount REAL NOT NULL DEFAULT 0,
  max_discount REAL,
  is_active INTEGER NOT NULL DEFAULT 1,
  expires_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS orders (
  order_id TEXT PRIMARY KEY,
  invoice_number TEXT NOT NULL UNIQUE,
  customer_id INTEGER,
  customer_snapshot TEXT NOT NULL,
  subtotal REAL NOT NULL,
  discount_amount REAL NOT NULL DEFAULT 0,
  coupon_applied TEXT,
  shipping_charge REAL NOT NULL DEFAULT 0,
  shipping_method TEXT NOT NULL DEFAULT 'Standard Delivery',
  tax_breakdown TEXT NOT NULL,
  total_amount REAL NOT NULL,
  payment_status TEXT NOT NULL DEFAULT 'Paid',
  payment_method TEXT NOT NULL DEFAULT 'Razorpay Test Gateway',
  payment_transaction_id TEXT,
  fulfillment_status TEXT NOT NULL DEFAULT 'Confirmed',
  tracking_number TEXT,
  carrier TEXT DEFAULT 'Delhivery Surface Logistics',
  tracking_url TEXT DEFAULT 'https://www.delhivery.com',
  lifo_allocations TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id TEXT NOT NULL,
  product_id TEXT NOT NULL,
  business_id TEXT NOT NULL,
  product_name TEXT NOT NULL,
  selected_size TEXT,
  selected_variant TEXT,
  quantity INTEGER NOT NULL,
  unit_price REAL NOT NULL,
  gst_rate REAL NOT NULL DEFAULT 0,
  line_total REAL NOT NULL,
  FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
  FOREIGN KEY (business_id) REFERENCES businesses(id)
);

CREATE TABLE IF NOT EXISTS store_settings (
  id INTEGER PRIMARY KEY,
  store_name TEXT NOT NULL,
  tagline TEXT NOT NULL DEFAULT '',
  support_email TEXT NOT NULL DEFAULT '',
  support_phone TEXT NOT NULL DEFAULT '',
  support_whatsapp TEXT NOT NULL DEFAULT '',
  support_hours TEXT NOT NULL DEFAULT '',
  legal_entity TEXT NOT NULL DEFAULT '',
  gstin TEXT NOT NULL DEFAULT '',
  registered_state TEXT NOT NULL DEFAULT '',
  state_code TEXT NOT NULL DEFAULT '',
  registered_address TEXT NOT NULL DEFAULT '',
  free_shipping_threshold REAL NOT NULL DEFAULT 999.0,
  standard_shipping_rate REAL NOT NULL DEFAULT 49.0,
  express_shipping_rate REAL NOT NULL DEFAULT 99.0,
  international_shipping_enabled INTEGER NOT NULL DEFAULT 1,
  international_flat_rate REAL NOT NULL DEFAULT 799.0,
  supported_international_countries TEXT NOT NULL DEFAULT '[]',
  hide_out_of_stock INTEGER NOT NULL DEFAULT 0,
  inventory_costing_method TEXT NOT NULL DEFAULT 'LIFO',
  return_eligible_days INTEGER NOT NULL DEFAULT 7,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS inventory_batches (
  id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL,
  batch_code TEXT NOT NULL,
  quantity INTEGER NOT NULL DEFAULT 0,
  cost_price REAL DEFAULT 0,
  expiry_date TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS returns (
  id TEXT PRIMARY KEY,
  order_id TEXT NOT NULL,
  product_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'requested',
  refund_amount REAL NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  action TEXT NOT NULL,
  entity_type TEXT,
  entity_id TEXT,
  details TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS cart_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL DEFAULT 'default',
  product_id TEXT NOT NULL,
  quantity INTEGER NOT NULL,
  selected_size TEXT NOT NULL DEFAULT '',
  selected_variant TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(session_id, product_id, selected_size, selected_variant),
  FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS wishlist_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL DEFAULT 'default',
  product_id TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(session_id, product_id),
  FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS email_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recipient TEXT NOT NULL,
  subject TEXT NOT NULL,
  template_key TEXT,
  email_type TEXT NOT NULL DEFAULT 'general',
  status TEXT NOT NULL,
  message_id TEXT,
  error_message TEXT,
  metadata TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS email_otp (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL,
  purpose TEXT NOT NULL DEFAULT 'otp_verification',
  otp_hash TEXT NOT NULL,
  token_hash TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  max_attempts INTEGER NOT NULL DEFAULT 5,
  is_used INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT NOT NULL,
  verified_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS email_templates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  template_key TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  subject TEXT NOT NULL,
  html_body TEXT NOT NULL,
  text_body TEXT,
  variables TEXT DEFAULT '[]',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class DBConnectionWrapper:
    """Uniform wrapper over PyMySQL (DictCursor) and SQLite3 (dict rows) using `?` placeholders."""

    def __init__(self, raw_conn: Any, backend: str) -> None:
        self.raw = raw_conn
        self.backend = backend

    def _adapt_sql(self, sql: str) -> str:
        if self.backend == "mysql":
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> Any:
        adapted = self._adapt_sql(sql)
        cur = self.raw.cursor()
        cur.execute(adapted, tuple(params))
        return cur

    def fetchone(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> dict[str, Any] | None:
        row = self.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
        rows = self.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()


def get_connection(db_path: Path | None = None) -> DBConnectionWrapper:
    if config.DB_BACKEND == "mysql" and db_path is None:
        conn = pymysql.connect(
            host=config.MYSQL_HOST,
            port=config.MYSQL_PORT,
            user=config.MYSQL_USER,
            password=config.MYSQL_PASSWORD,
            database=config.MYSQL_DB,
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
        )
        return DBConnectionWrapper(conn, "mysql")

    target = db_path or config.DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return DBConnectionWrapper(conn, "sqlite")


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[DBConnectionWrapper]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def seed_default_templates(conn: DBConnectionWrapper) -> None:
    templates = [
        (
            "otp_verification",
            "OTP Verification",
            "Your Limetree verification code: {{otp}}",
            "<h2>Limetree Verification</h2><p>Your one-time code is <strong>{{otp}}</strong>. It expires in {{expiry_minutes}} minutes.</p>",
            "Limetree Verification: Your one-time code is {{otp}}. It expires in {{expiry_minutes}} minutes.",
            json.dumps(["otp", "expiry_minutes", "purpose"]),
        ),
        (
            "order_confirmation",
            "Order Confirmation",
            "Limetree Order Confirmed — {{order_id}}",
            "<h2>Thank you for your order, {{customer_name}}!</h2><p>Order <strong>{{order_id}}</strong> totaling <strong>₹{{total}}</strong> has been received.</p>",
            "Thank you for your order, {{customer_name}}! Order {{order_id}} totaling ₹{{total}} has been received.",
            json.dumps(["customer_name", "order_id", "total"]),
        ),
        (
            "order_status_update",
            "Order Status Update",
            "Limetree Order {{order_id}} is now {{status}}",
            "<h2>Order Update</h2><p>Your order <strong>{{order_id}}</strong> status is now <strong>{{status}}</strong>.</p>",
            "Your Limetree order {{order_id}} status is now {{status}}.",
            json.dumps(["order_id", "status"]),
        ),
    ]
    insert_sql = (
        "INSERT IGNORE INTO email_templates (template_key, name, subject, html_body, text_body, variables, is_active) VALUES (?, ?, ?, ?, ?, ?, 1)"
        if conn.backend == "mysql"
        else "INSERT OR IGNORE INTO email_templates (template_key, name, subject, html_body, text_body, variables, is_active) VALUES (?, ?, ?, ?, ?, ?, 1)"
    )
    for tpl in templates:
        conn.execute(insert_sql, tpl)


def seed_default_promo_codes(conn: DBConnectionWrapper) -> None:
    promos = [
        ("LIMETREE10", "percent", 10.0, 500.0, 500.0),
        ("WELCOME200", "flat", 200.0, 1200.0, None),
        ("GLOW15", "percent", 15.0, 1000.0, 750.0),
    ]
    insert_sql = (
        "INSERT IGNORE INTO promo_codes (code, discount_type, discount_value, min_order_amount, max_discount, is_active) VALUES (?, ?, ?, ?, ?, 1)"
        if conn.backend == "mysql"
        else "INSERT OR IGNORE INTO promo_codes (code, discount_type, discount_value, min_order_amount, max_discount, is_active) VALUES (?, ?, ?, ?, ?, 1)"
    )
    for p in promos:
        conn.execute(insert_sql, p)


def seed_sqlite_store_defaults(conn: DBConnectionWrapper) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO store_settings
            (id, store_name, tagline, free_shipping_threshold, standard_shipping_rate, express_shipping_rate, supported_international_countries)
        VALUES (1, 'LIMETREE', 'Multi-Business Lifestyle & Craft Collective', 999.0, 49.0, 99.0, '["United States", "United Kingdom"]')
        """
    )
    count = conn.fetchone("SELECT COUNT(*) AS cnt FROM products")["cnt"]
    if count > 0:
        return
    sample_products = [
        ("rt-001", "riyaa-trends", "Emerald Linen Kurta Set", "Ethnic Wear", "RT-KUR-001", "Breathable handloom linen kurta.", 2999.0, 2499.0, "610910", ["assets/riyaa-kurta.jpg"], 25),
        ("gh-001", "glow-home", "Forest Moss & Cedar Candle", "Scented Candles", "GH-CND-001", "Hand-poured soy wax candle.", 1499.0, 1299.0, "340600", ["assets/hd-isolated-candle.png"], 40),
        ("ek-001", "earkart", "Emerald Halo Studs", "Earrings", "EK-EAR-001", "18k gold-plated emerald studs.", 3299.0, 2799.0, "711790", ["assets/hd-isolated-jewellery.png"], 20),
    ]
    for pid, biz, name, cat, sku, desc, base_p, sale_p, hsn, imgs, stock in sample_products:
        conn.execute(
            """
            INSERT INTO products (id, business_id, name, category, sku, description, base_price, sale_price, status, hsn_code, images)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (pid, biz, name, cat, sku, desc, base_p, sale_p, hsn, json.dumps(imgs)),
        )
        conn.execute(
            """
            INSERT INTO inventory_batches (id, product_id, batch_code, quantity, cost_price)
            VALUES (?, ?, ?, ?, ?)
            """,
            (f"batch-0000000000000000-{pid}", pid, f"INIT-{sku}", stock, round(sale_p * 0.45, 2)),
        )


def init_db(db_path: Path | None = None) -> None:
    if config.DB_BACKEND == "mysql" and db_path is None:
        with db_session() as conn:
            conn.fetchone("SELECT 1 AS ok")
            seed_default_templates(conn)
            seed_default_promo_codes(conn)
        return

    with db_session(db_path) as conn:
        conn.raw.executescript(SQLITE_MIRROR_SCHEMA)
        seed_default_templates(conn)
        seed_default_promo_codes(conn)
        seed_sqlite_store_defaults(conn)
