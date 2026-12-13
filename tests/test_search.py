"""Search: phone, order ID or AWB all lead to the same customer's whole history, newest first.
Each test database is built in a temp folder, so the real daily_brew.db is never touched."""
import pytest

from support_tool import db

ASHA_HISTORY = ["DB10233", "DB10231"]  # 25 Nov packed, then 20 Nov shipped


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "daily_brew.db"
    connection = db.connect(path)  # missing, so it's built from the CSVs
    yield connection
    connection.close()


def ids(orders: list[db.Order]) -> list[str]:
    return [order.order_id for order in orders]


def test_connect_builds_the_database_from_the_csvs(conn):
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1000
    assert conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 32
    assert conn.execute("SELECT COUNT(*) FROM replies").fetchone()[0] == 0


@pytest.mark.parametrize("query", [
    "+91 98765-00011",  # the plan's three
    "db10231",
    "DL883201",
    "9876500011",
    "09876500011",
    "919876500011",
    " DB-10233 ",       # the newer order finds the older one too
    "dl 883201",
])
def test_every_way_in_returns_ashas_whole_history_newest_first(conn, query):
    assert ids(db.search(conn, query)) == ASHA_HISTORY


def test_other_sample_customers(conn):
    assert ids(db.search(conn, "DB10234")) == ["DB10234"]   # Meera
    assert ids(db.search(conn, "bd772110")) == ["DB10232"]  # Rohit's AWB


@pytest.mark.parametrize("query", ["DB99999", "XX000000", "1234567890", "", "  - "])
def test_no_match_returns_nothing(conn, query):
    assert db.search(conn, query) == []


def test_orders_come_back_as_objects_with_real_dates(conn):
    newest = db.search(conn, "9876500011")[0]
    assert newest.status == "packed" and newest.awb is None and newest.courier is None
    assert newest.created_at.isoformat() == "2026-11-25T09:05:00"
    assert newest.total == 747


def test_a_long_history_is_sorted_by_created_at(conn):
    phone = conn.execute("SELECT customer_phone FROM orders GROUP BY customer_phone "
                         "ORDER BY COUNT(*) DESC LIMIT 1").fetchone()[0]
    history = db.search(conn, phone)
    assert len(history) > 5
    assert [o.created_at for o in history] == sorted((o.created_at for o in history), reverse=True)


def test_sorts_by_created_at_not_order_id(tmp_path):
    """In the sample, DB10234 is the oldest order despite the highest ID. Put it in one
    customer's history and it must come last."""
    orders_csv = tmp_path / "orders.csv"
    orders_csv.write_text(
        "order_id,customer_phone,customer_name,created_at,status,courier,awb,pincode,items,total\n"
        "DB10231,9000000001,Test A,2026-11-20T10:12:00,shipped,Delhivery,DL1,560034,Beans 250g x1,399\n"
        "DB10234,9000000001,Test A,2026-11-18T18:22:00,returned,Delhivery,DL2,560034,Beans 250g x1,399\n"
        "DB10232,9000000001,Test A,2026-11-21T14:40:00,delivered,BlueDart,BD1,560034,Beans 250g x1,399\n",
        encoding="utf-8")
    tickets_csv = tmp_path / "tickets.csv"
    tickets_csv.write_text("ticket_id,customer_phone,created_at,channel,message,status\n", encoding="utf-8")
    path = tmp_path / "test.db"
    db.build(path, orders_csv, tickets_csv)
    conn = db.connect(path)
    try:
        assert ids(db.search(conn, "DB10234")) == ["DB10232", "DB10231", "DB10234"]
    finally:
        conn.close()


@pytest.mark.parametrize("query, args, index", [
    (db.ORDERS_BY_PHONE, ("9876500011",), "idx_orders_phone_created"),
    (db.PHONE_BY["awb"], ("DL883201",), "idx_orders_awb"),
    (db.PHONE_BY["order_id"], ("DB10231",), "sqlite_autoindex_orders_1"),  # the primary key
])
def test_every_lookup_uses_an_index_and_never_sorts_separately(conn, query, args, index):
    plan = " | ".join(row["detail"] for row in conn.execute("EXPLAIN QUERY PLAN " + query, args))
    assert index in plan, plan
    assert "SCAN" not in plan, plan               # no full table scan
    assert "TEMP B-TREE" not in plan, plan        # the ORDER BY comes straight from the index


def test_clean_query():
    assert db.clean_query("+91 98765-00011") == "9876500011"
    assert db.clean_query("098765 00011") == "9876500011"
    assert db.clean_query(" db-10231 ") == "DB10231"
    assert db.query_kind("DB10231") == "order_id"
    assert db.query_kind("9876500011") == "phone"
    assert db.query_kind("DL883201") == "awb"
