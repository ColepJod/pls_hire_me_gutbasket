"""SQLite for the support tool: build daily_brew.db from the CSVs, then look orders up.

connect() builds data/daily_brew.db from data/orders.csv and data/tickets.csv the first time
(delete the file to rebuild it). Rows come back as Order and Ticket objects with created_at
already a datetime, so Python code never compares date strings.

created_at is stored as fixed-width ISO 8601 text (2026-11-20T10:12:00, normalised on load),
which sorts in date order. That's what lets idx_orders_phone_created hand back a customer's
orders already sorted, newest first, without a separate sort step.
"""
import csv
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = DATA_DIR / "daily_brew.db"
ORDERS_CSV = DATA_DIR / "orders.csv"
TICKETS_CSV = DATA_DIR / "tickets.csv"

SCHEMA = """
CREATE TABLE orders (
    order_id       TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    customer_name  TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('packed', 'shipped', 'delivered', 'returned')),
    courier        TEXT,
    awb            TEXT,
    pincode        TEXT NOT NULL,
    items          TEXT NOT NULL,
    total          INTEGER NOT NULL
);
CREATE INDEX idx_orders_phone_created ON orders (customer_phone, created_at);
CREATE INDEX idx_orders_awb ON orders (awb);

CREATE TABLE tickets (
    ticket_id      TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    channel        TEXT NOT NULL,
    message        TEXT NOT NULL,
    status         TEXT NOT NULL
);

CREATE TABLE replies (
    reply_id  INTEGER PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets (ticket_id),
    order_id  TEXT REFERENCES orders (order_id),
    text      TEXT NOT NULL,
    sent_at   TEXT NOT NULL
);
"""

# The one query behind every search: the index finds the customer and returns their orders
# already in created_at order (C5 shows the query plan).
ORDERS_BY_PHONE = "SELECT * FROM orders WHERE customer_phone = ? ORDER BY created_at DESC"
PHONE_BY = {
    "order_id": "SELECT customer_phone FROM orders WHERE order_id = ?",
    "awb": "SELECT customer_phone FROM orders WHERE awb = ?",
}

# Customers with more than 1 open ticket, with the name from their latest order.
REPEAT_CONTACTS = """
SELECT t.customer_phone,
       (SELECT o.customer_name FROM orders o WHERE o.customer_phone = t.customer_phone
        ORDER BY o.created_at DESC LIMIT 1) AS customer_name,
       COUNT(*) AS open_tickets
FROM tickets t
WHERE t.status = 'open'
GROUP BY t.customer_phone
HAVING COUNT(*) > 1
ORDER BY open_tickets DESC, t.customer_phone
"""

STUCK_AFTER = timedelta(days=7)


@dataclass(frozen=True)
class Order:
    order_id: str
    customer_phone: str
    customer_name: str
    created_at: datetime
    status: str
    courier: str | None
    awb: str | None
    pincode: str
    items: str
    total: int


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    customer_phone: str
    created_at: datetime
    channel: str
    message: str
    status: str


@dataclass(frozen=True)
class RepeatContact:
    customer_phone: str
    customer_name: str | None  # None if the phone has no orders
    open_tickets: int


@dataclass(frozen=True)
class SentReply:
    reply_id: int
    ticket_id: str
    order_id: str | None
    text: str
    sent_at: datetime


def _stamp(text: str) -> str:
    """Parse and re-format, so every stored date has the same width and sorts correctly."""
    return datetime.fromisoformat(text).isoformat(timespec="seconds")


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def build(db_path: Path = DB_PATH, orders_csv: Path = ORDERS_CSV,
          tickets_csv: Path = TICKETS_CSV) -> None:
    """Write a fresh database from the CSVs. It's built under a temporary name and moved into
    place at the end, so a failed build never leaves a half-filled daily_brew.db behind."""
    orders = [(r["order_id"], r["customer_phone"], r["customer_name"], _stamp(r["created_at"]),
               r["status"], r["courier"] or None, r["awb"] or None, r["pincode"], r["items"],
               int(r["total"])) for r in _read_csv(orders_csv)]
    tickets = [(r["ticket_id"], r["customer_phone"], _stamp(r["created_at"]), r["channel"],
                r["message"], r["status"]) for r in _read_csv(tickets_csv)]
    tmp_path = db_path.with_name(db_path.stem + ".tmp.db")
    tmp_path.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp_path)
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", orders)
        conn.executemany("INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)", tickets)
        conn.commit()
    finally:
        conn.close()
    tmp_path.replace(db_path)


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open the database, building it from the CSVs first if the file is missing."""
    if not db_path.exists():
        build(db_path)
    conn = sqlite3.connect(db_path, check_same_thread=False)  # Streamlit reruns on other threads
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def to_order(row: sqlite3.Row) -> Order:
    return Order(**{**dict(row), "created_at": datetime.fromisoformat(row["created_at"])})


def to_ticket(row: sqlite3.Row) -> Ticket:
    return Ticket(**{**dict(row), "created_at": datetime.fromisoformat(row["created_at"])})


def clean_query(raw: str) -> str:
    """'+91 98765-00011' -> '9876500011', ' db-10231 ' -> 'DB10231', 'dl883201' -> 'DL883201'.
    Strips spaces and dashes, drops +91 (or 91 on a 12-digit number) and a leading 0."""
    text = re.sub(r"[\s-]+", "", raw).upper()
    if text.startswith("+91"):
        text = text[3:]
    elif re.fullmatch(r"91\d{10}", text):
        text = text[2:]
    elif re.fullmatch(r"0\d{10}", text):
        text = text[1:]
    return text


def query_kind(cleaned: str) -> str:
    """DB plus digits is an order ID, 10 digits a phone number, anything else an AWB."""
    if re.fullmatch(r"DB\d+", cleaned):
        return "order_id"
    if re.fullmatch(r"\d{10}", cleaned):
        return "phone"
    return "awb"


def orders_for_phone(conn: sqlite3.Connection, phone: str) -> list[Order]:
    """All of a customer's orders, newest first by created_at (never by order_id)."""
    return [to_order(row) for row in conn.execute(ORDERS_BY_PHONE, (phone,))]


def search(conn: sqlite3.Connection, query: str) -> list[Order]:
    """Phone, order ID or AWB -> ALL of that customer's orders, newest first; [] if no match."""
    cleaned = clean_query(query)
    if not cleaned:
        return []
    kind = query_kind(cleaned)
    if kind == "phone":
        phone = cleaned
    else:
        row = conn.execute(PHONE_BY[kind], (cleaned,)).fetchone()
        if row is None:
            return []
        phone = row["customer_phone"]
    return orders_for_phone(conn, phone)


def open_tickets(conn: sqlite3.Connection) -> list[Ticket]:
    """Every open ticket, oldest first, so the longest wait gets answered first."""
    rows = conn.execute("SELECT * FROM tickets WHERE status = 'open' ORDER BY created_at")
    return [to_ticket(row) for row in rows]


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Row counts for the sidebar, so the reviewer knows what the tool is looking at."""
    queries = {
        "orders": "SELECT COUNT(*) FROM orders",
        "customers": "SELECT COUNT(DISTINCT customer_phone) FROM orders",
        "tickets": "SELECT COUNT(*) FROM tickets",
        "open tickets": "SELECT COUNT(*) FROM tickets WHERE status = 'open'",
        "replies sent": "SELECT COUNT(*) FROM replies",
    }
    return {label: conn.execute(sql).fetchone()[0] for label, sql in queries.items()}


# Replies

def save_reply(conn: sqlite3.Connection, ticket_id: str, order_id: str | None, text: str,
               sent_at: datetime) -> int:
    """Save the reply support actually sent (after any edits). The ticket stays open."""
    if not text.strip():
        raise ValueError("a reply can't be empty")
    with conn:  # commits, or rolls back on an error
        cursor = conn.execute(
            "INSERT INTO replies (ticket_id, order_id, text, sent_at) VALUES (?, ?, ?, ?)",
            (ticket_id, order_id, text, sent_at.isoformat(timespec="seconds")))
    return cursor.lastrowid


def sent_replies(conn: sqlite3.Connection) -> dict[str, SentReply]:
    """The latest reply saved for each ticket, by ticket_id."""
    latest = {}
    for row in conn.execute("SELECT * FROM replies ORDER BY reply_id"):
        latest[row["ticket_id"]] = SentReply(**{**dict(row),
                                                "sent_at": datetime.fromisoformat(row["sent_at"])})
    return latest


# Flags

def is_stuck(order: Order, as_of: datetime) -> bool:
    """Shipped, and created more than 7 days before as_of; exactly 7 days is not stuck.
    The data has no shipped date, so created_at stands in for it. An order ships after it's
    created, so this flags a few extra orders: the safe side for support."""
    return order.status == "shipped" and as_of - order.created_at > STUCK_AFTER


def days_since_order(order: Order, as_of: datetime) -> int:
    """Whole days between the order and as_of: 7 days and 1 minute counts as 7."""
    return (as_of - order.created_at).days


def stuck_shipments(conn: sqlite3.Connection, as_of: datetime) -> list[Order]:
    """Every stuck order, oldest first. The 7-day test runs in Python on datetimes, not in SQL,
    so no date strings are compared and the 7-day edge is exact."""
    rows = conn.execute("SELECT * FROM orders WHERE status = 'shipped' ORDER BY created_at")
    return [order for order in map(to_order, rows) if is_stuck(order, as_of)]


def repeat_contacts(conn: sqlite3.Connection) -> list[RepeatContact]:
    """Customers with more than 1 open ticket, most tickets first."""
    return [RepeatContact(**dict(row)) for row in conn.execute(REPEAT_CONTACTS)]
