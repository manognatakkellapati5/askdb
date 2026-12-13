"""Seed script to generate the AskDB demo SQLite e-commerce database."""

from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    create_engine,
    event,
)
from sqlalchemy.engine import Connection
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry

from backend.app.core.config import get_settings

SEED_ANCHOR_END = datetime(2026, 12, 1, 23, 59, 59)
DEFAULT_ORDER_COUNT = 5000
TWO_YEARS_DAYS = 730

CATEGORIES_DATA: list[tuple[str, str]] = [
    ("Electronics", "Consumer electronics, audio gear, and smart devices"),
    ("Home & Kitchen", "Cookware, small appliances, and home organization"),
    ("Apparel", "Everyday clothing, outerwear, and footwear"),
    ("Books", "Technical manuals, fiction, and business titles"),
    ("Sports & Outdoors", "Fitness accessories, camping gear, and hydration"),
    ("Beauty & Personal Care", "Skincare, grooming essentials, and hair care"),
    ("Toys & Games", "Board games, puzzles, and educational kits"),
    ("Office Supplies", "Desk accessories, notebooks, and ergonomic tools"),
]

PRODUCT_PREFIXES = (
    "Pro",
    "Essential",
    "Compact",
    "Ultra",
    "Classic",
    "Studio",
    "Everyday",
    "Smart",
)
PRODUCT_NOUNS: dict[int, tuple[str, ...]] = {
    1: ("Wireless Earbuds", "USB-C Hub", "Mechanical Keyboard", "Portable Charger", "Webcam"),
    2: ("Pour-Over Kettle", "Cast Iron Skillet", "Air Fryer", "Storage Set", "French Press"),
    3: ("Merino Crewneck", "Trail Jacket", "Running Shoes", "Canvas Tote", "Chino Pants"),
    4: ("SQL Field Guide", "System Design Handbook", "Clean Architecture", "Data Atlas", "Novel"),
    5: ("Yoga Mat", "Insulated Flask", "Resistance Bands", "Daypack", "Camp Lantern"),
    6: ("Vitamin C Serum", "Hydrating Cleanser", "Mineral Sunscreen", "Hair Oil", "Lip Balm"),
    7: (
        "Strategy Board Game",
        "1000-Piece Puzzle",
        "STEM Circuit Kit",
        "Card Deck",
        "Wooden Blocks",
    ),
    8: ("Aluminum Laptop Stand", "Dot-Grid Notebook", "Gel Pen Pack", "Desk Mat", "Monitor Arm"),
}

FIRST_NAMES = (
    "Aarav",
    "Elena",
    "Marcus",
    "Priya",
    "Liam",
    "Sofia",
    "Noah",
    "Maya",
    "Ethan",
    "Chloe",
    "Lucas",
    "Zara",
)
LAST_NAMES = (
    "Patel",
    "Chen",
    "Rivera",
    "Kim",
    "Johnson",
    "Singh",
    "Muller",
    "Silva",
    "Okafor",
    "Novak",
    "Tanaka",
    "Wright",
)
COUNTRIES = ("United States", "Canada", "United Kingdom", "Germany", "India", "Australia")
SEGMENTS = ("consumer", "consumer", "consumer", "vip", "business")
ORDER_STATUSES = ("completed", "completed", "completed", "shipped", "processing", "cancelled")
PAYMENT_METHODS = ("credit_card", "debit_card", "paypal", "apple_pay", "bank_transfer")


def build_metadata() -> tuple[MetaData, dict[str, Table]]:
    """Define the normalized e-commerce schema tables."""
    metadata = MetaData()

    categories = Table(
        "categories",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("name", String(100), nullable=False, unique=True),
        Column("description", String(255), nullable=False),
    )
    customers = Table(
        "customers",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("name", String(120), nullable=False),
        Column("email", String(160), nullable=False, unique=True),
        Column("country", String(80), nullable=False),
        Column("segment", String(40), nullable=False),
        Column("created_at", DateTime, nullable=False),
    )
    products = Table(
        "products",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("category_id", Integer, ForeignKey("categories.id"), nullable=False),
        Column("name", String(160), nullable=False),
        Column("sku", String(40), nullable=False, unique=True),
        Column("unit_price", Numeric(10, 2), nullable=False),
        Column("in_stock", Boolean, nullable=False),
    )
    orders = Table(
        "orders",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("customer_id", Integer, ForeignKey("customers.id"), nullable=False),
        Column("order_date", DateTime, nullable=False),
        Column("status", String(30), nullable=False),
        Column("total_amount", Numeric(10, 2), nullable=False),
    )
    order_items = Table(
        "order_items",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("order_id", Integer, ForeignKey("orders.id"), nullable=False),
        Column("product_id", Integer, ForeignKey("products.id"), nullable=False),
        Column("quantity", Integer, nullable=False),
        Column("unit_price", Numeric(10, 2), nullable=False),
        Column("line_total", Numeric(10, 2), nullable=False),
    )
    payments = Table(
        "payments",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("order_id", Integer, ForeignKey("orders.id"), nullable=False),
        Column("payment_method", String(40), nullable=False),
        Column("status", String(30), nullable=False),
        Column("amount", Numeric(10, 2), nullable=False),
        Column("paid_at", DateTime, nullable=True),
    )

    tables = {
        "categories": categories,
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": order_items,
        "payments": payments,
    }
    return metadata, tables


def _enable_sqlite_foreign_keys(engine: Engine) -> None:
    """Ensure SQLite enforces foreign key constraints on every connection."""
    if engine.dialect.name != "sqlite":
        return

    @event.listens_for(engine, "connect")
    def _set_pragma(
        dbapi_connection: DBAPIConnection,
        _connection_record: ConnectionPoolEntry,
    ) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _ensure_sqlite_parent_dir(database_url: str) -> Path | None:
    """Create the parent directory for file-based SQLite URLs and return the file path."""
    if not database_url.startswith("sqlite:///"):
        return None
    raw_path = database_url.removeprefix("sqlite:///")
    if raw_path == ":memory:":
        return None
    db_path = Path(raw_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def _generate_categories() -> list[dict[str, Any]]:
    return [
        {"id": idx, "name": name, "description": desc}
        for idx, (name, desc) in enumerate(CATEGORIES_DATA, start=1)
    ]


def _generate_customers(rng: random.Random, count: int) -> list[dict[str, Any]]:
    base_start = SEED_ANCHOR_END - timedelta(days=TWO_YEARS_DAYS + 365)
    rows: list[dict[str, Any]] = []
    for idx in range(1, count + 1):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        rows.append(
            {
                "id": idx,
                "name": f"{first} {last}",
                "email": f"{first.lower()}.{last.lower()}.{idx}@example.com",
                "country": rng.choice(COUNTRIES),
                "segment": rng.choice(SEGMENTS),
                "created_at": base_start + timedelta(seconds=rng.randint(0, 365 * 86400)),
            }
        )
    return rows


def _generate_products(rng: random.Random) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    product_id = 1
    for category_id, nouns in PRODUCT_NOUNS.items():
        for noun in nouns:
            for prefix in rng.sample(PRODUCT_PREFIXES, k=3):
                price = Decimal(f"{rng.randint(12, 349)}.{rng.choice(('00', '49', '95', '99'))}")
                rows.append(
                    {
                        "id": product_id,
                        "category_id": category_id,
                        "name": f"{prefix} {noun}",
                        "sku": f"SKU-{product_id:04d}",
                        "unit_price": price,
                        "in_stock": rng.random() > 0.08,
                    }
                )
                product_id += 1
    return rows


def _generate_orders_and_children(
    rng: random.Random,
    num_orders: int,
    num_customers: int,
    products: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    window_start = SEED_ANCHOR_END - timedelta(days=TWO_YEARS_DAYS)
    total_seconds = TWO_YEARS_DAYS * 86400

    orders_rows: list[dict[str, Any]] = []
    item_rows: list[dict[str, Any]] = []
    payment_rows: list[dict[str, Any]] = []
    item_id = 1

    for order_id in range(1, num_orders + 1):
        order_date = window_start + timedelta(seconds=rng.randint(0, total_seconds))
        status = rng.choice(ORDER_STATUSES)
        chosen_products = rng.sample(products, k=rng.randint(1, 4))

        order_total = Decimal("0.00")
        for prod in chosen_products:
            qty = rng.randint(1, 4)
            unit_price: Decimal = prod["unit_price"]
            line_total = (unit_price * qty).quantize(Decimal("0.01"))
            order_total += line_total
            item_rows.append(
                {
                    "id": item_id,
                    "order_id": order_id,
                    "product_id": prod["id"],
                    "quantity": qty,
                    "unit_price": unit_price,
                    "line_total": line_total,
                }
            )
            item_id += 1

        orders_rows.append(
            {
                "id": order_id,
                "customer_id": rng.randint(1, num_customers),
                "order_date": order_date,
                "status": status,
                "total_amount": order_total,
            }
        )

        if status == "cancelled":
            pay_status = rng.choice(("failed", "refunded"))
            paid_at = None if pay_status == "failed" else order_date + timedelta(minutes=15)
        elif status == "processing":
            pay_status = rng.choice(("pending", "paid"))
            paid_at = None if pay_status == "pending" else order_date + timedelta(minutes=5)
        else:
            pay_status = "paid"
            paid_at = order_date + timedelta(minutes=rng.randint(1, 30))

        payment_rows.append(
            {
                "id": order_id,
                "order_id": order_id,
                "payment_method": rng.choice(PAYMENT_METHODS),
                "status": pay_status,
                "amount": order_total,
                "paid_at": paid_at,
            }
        )

    return orders_rows, item_rows, payment_rows


def _insert_in_batches(
    conn: Connection,
    table: Table,
    rows: list[dict[str, Any]],
    batch_size: int = 1000,
) -> None:
    for start in range(0, len(rows), batch_size):
        conn.execute(table.insert(), rows[start : start + batch_size])


def seed_database(
    database_url: str | None = None,
    *,
    num_orders: int = DEFAULT_ORDER_COUNT,
    num_customers: int = 1000,
    seed: int = 42,
) -> Path | None:
    """Create and populate the demo e-commerce database."""
    resolved_url = database_url or get_settings().database_url
    db_path = _ensure_sqlite_parent_dir(resolved_url)

    engine = create_engine(resolved_url, future=True)
    _enable_sqlite_foreign_keys(engine)
    metadata, tables = build_metadata()

    rng = random.Random(seed)
    categories_rows = _generate_categories()
    customers_rows = _generate_customers(rng, count=num_customers)
    products_rows = _generate_products(rng)
    orders_rows, item_rows, payment_rows = _generate_orders_and_children(
        rng,
        num_orders=num_orders,
        num_customers=num_customers,
        products=products_rows,
    )

    try:
        metadata.drop_all(engine)
        metadata.create_all(engine)

        with engine.begin() as conn:
            _insert_in_batches(conn, tables["categories"], categories_rows)
            _insert_in_batches(conn, tables["customers"], customers_rows)
            _insert_in_batches(conn, tables["products"], products_rows)
            _insert_in_batches(conn, tables["orders"], orders_rows)
            _insert_in_batches(conn, tables["order_items"], item_rows)
            _insert_in_batches(conn, tables["payments"], payment_rows)
    finally:
        engine.dispose()

    return db_path


def main() -> None:
    """CLI entrypoint for seeding the demo SQLite database."""
    parser = argparse.ArgumentParser(description="Seed the AskDB e-commerce SQLite database.")
    parser.add_argument("--database-url", type=str, default=None, help="Target SQLAlchemy DB URL")
    parser.add_argument("--orders", type=int, default=DEFAULT_ORDER_COUNT, help="Number of orders")
    args = parser.parse_args()

    db_path = seed_database(args.database_url, num_orders=args.orders)
    target = str(db_path) if db_path is not None else (args.database_url or "configured database")
    print(f"Seeded AskDB demo database at {target} with {args.orders} orders.")


if __name__ == "__main__":
    main()
