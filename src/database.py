# This file manages SQLite database connections and operations for retrieving order and ticket information.
import sqlite3
from datetime import date, datetime, timedelta

from src.config import DB_PATH


def get_connection():
    """Open the database. Rows can be read like dictionaries."""
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def create_database():
    """Delete old tables and create fresh ones with sample orders."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = get_connection()

    connection.execute("DROP TABLE IF EXISTS return_requests")
    connection.execute("DROP TABLE IF EXISTS orders")

    connection.execute("""
        CREATE TABLE orders (
            order_id TEXT PRIMARY KEY,
            customer_name TEXT,
            product_name TEXT,
            category TEXT,
            price REAL,
            order_status TEXT,
            delivery_date TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE return_requests (
            ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT,
            decision TEXT,
            reason_code TEXT,
            explanation TEXT,
            session_id TEXT,
            review_status TEXT,
            reviewer_note TEXT,
            created_at TEXT,
            reviewed_at TEXT
        )
    """)

    # (order_id, customer, product, category, price, status, days since delivery)
    sample_orders = [
        ("ORD1001", "Aman Singh", "Cotton Shirt", "Fashion", 1499, "Delivered", 5),
        ("ORD1002", "Priya Sharma", "Bluetooth Headphones", "Electronics", 24999, "Delivered", 3),
        ("ORD1003", "Rahul Verma", "Denim Jacket", "Fashion", 2299, "Delivered", 45),
        ("ORD1004", "Neha Gill", "Smartphone", "Electronics", 15999, "Delivered", 12),
        ("ORD1005", "Karan Mehta", "Table Lamp", "Home", 3200, "Shipped", None),
        ("ORD1006", "Simran Kaur", "Running Shoes", "Fashion", 3499, "Cancelled", None),
        ("ORD1007", "Vikram Rao", "Python Handbook", "Books", 650, "Delivered", "MISSING"),
        ("ORD1008", "Anjali Das", "Innerwear Pack", "Innerwear", 799, "Delivered", 4),
        ("ORD1009", "Rohit Jain", "Gaming Laptop", "Electronics", 89999, "Delivered", 2),
        ("ORD1010", "Meera Nair", "Kurta Set", "Fashion", 1899, "Returned", 10),
        ("ORD1011", "Sandeep Kumar", "Toy Robot", "Toys", 1299, "Delivered", 6),
        ("ORD1012", "Pooja Bansal", "Novel Collection", "Books", 1200, "Delivered", 15),

        # Three additional sample orders for evaluation
        ("ORD1013", "Harpreet Kaur", "Grocery Essentials", "Grocery", 850, "Delivered", 2),
        ("ORD1014", "Arjun Malhotra", "Casual Shoes", "Fashion", 2499, "Delivered", 32),
        ("ORD1015", "Riya Kapoor", "Wireless Speaker", "Electronics", 7999, "Delivered", 20),
    ]

    today = date.today()

    for order_id, customer, product, category, price, status, days in sample_orders:
        if days is None or days == "MISSING":
            delivery_date = None
        else:
            delivery_date = (today - timedelta(days=days)).isoformat()

        connection.execute(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)",
            (order_id, customer, product, category, price, status, delivery_date),
        )

    connection.commit()
    connection.close()


def save_return_request(order_id, decision, reason_code, explanation, session_id):
    """Store a decision. Escalated requests wait for a human reviewer."""
    review_status = "pending" if decision == "escalated" else "not_needed"
    created_at = datetime.now().isoformat(timespec="seconds")

    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO return_requests "
        "(order_id, decision, reason_code, explanation, session_id, review_status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (order_id, decision, reason_code, explanation, session_id, review_status, created_at),
    )

    connection.commit()
    ticket_id = cursor.lastrowid
    connection.close()

    return ticket_id


def has_open_request(order_id):
    """True if this order already has an approved or pending request."""
    connection = get_connection()
    row = connection.execute(
        "SELECT 1 FROM return_requests WHERE order_id = ? AND "
        "(decision = 'approved' OR review_status IN ('pending', 'human_approved'))",
        (order_id,),
    ).fetchone()

    connection.close()
    return row is not None


def get_requests_for_order(order_id):
    connection = get_connection()
    rows = connection.execute(
        "SELECT * FROM return_requests WHERE order_id = ?", (order_id,)
    ).fetchall()

    connection.close()
    return [dict(row) for row in rows]


def count_requests():
    connection = get_connection()
    total = connection.execute(
        "SELECT COUNT(*) FROM return_requests"
    ).fetchone()[0]

    connection.close()
    return total


def get_pending_reviews():
    connection = get_connection()
    rows = connection.execute(
        "SELECT * FROM return_requests "
        "WHERE review_status = 'pending' ORDER BY ticket_id"
    ).fetchall()

    connection.close()
    return [dict(row) for row in rows]


def review_request(ticket_id, approve, reviewer_note):
    """A human approves or rejects a pending ticket."""
    new_status = "human_approved" if approve else "human_rejected"
    reviewed_at = datetime.now().isoformat(timespec="seconds")

    connection = get_connection()
    cursor = connection.execute(
        "UPDATE return_requests SET review_status = ?, "
        "reviewer_note = ?, reviewed_at = ? "
        "WHERE ticket_id = ? AND review_status = 'pending'",
        (new_status, reviewer_note, reviewed_at, ticket_id),
    )

    connection.commit()
    changed = cursor.rowcount
    connection.close()

    return changed


def get_all_requests():
    connection = get_connection()
    rows = connection.execute(
        "SELECT * FROM return_requests ORDER BY ticket_id DESC"
    ).fetchall()

    connection.close()
    return [dict(row) for row in rows]


def get_all_orders():
    connection = get_connection()
    rows = connection.execute(
        "SELECT * FROM orders ORDER BY order_id"
    ).fetchall()

    connection.close()
    return [dict(row) for row in rows]
