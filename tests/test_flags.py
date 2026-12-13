"""Flags: stuck shipments (shipped, created more than 7 days before AS_OF) and customers with
more than 1 open ticket."""
from datetime import datetime, timedelta

from brew_buddy import config
from support_tool import db

AS_OF = config.AS_OF


def shipped(created_at: datetime, status: str = "shipped") -> db.Order:
    return db.Order("DB1", "9000000001", "Test A", created_at, status, "Delhivery", "DL1",
                    "560034", "Beans 250g x1", 399)


def test_the_7_day_edge():
    assert not db.is_stuck(shipped(AS_OF - timedelta(days=7)), AS_OF)
    assert db.is_stuck(shipped(AS_OF - timedelta(days=7, minutes=1)), AS_OF)
    assert not db.is_stuck(shipped(AS_OF - timedelta(days=3)), AS_OF)


def test_only_shipped_orders_can_be_stuck():
    month_ago = AS_OF - timedelta(days=30)
    for status in ("packed", "delivered", "returned"):
        assert not db.is_stuck(shipped(month_ago, status), AS_OF)
    assert db.is_stuck(shipped(month_ago), AS_OF)


def test_as_of_decides_not_the_clock():
    order = shipped(datetime(2026, 11, 20, 10, 12))  # Asha's DB10231
    assert not db.is_stuck(order, AS_OF)                          # 6 days 7 hours on 26 Nov
    assert db.is_stuck(order, datetime(2026, 11, 27, 10, 13))  # a day later it would be


def test_stuck_shipments_on_the_data(support_db):
    stuck = db.stuck_shipments(support_db, AS_OF)
    assert len(stuck) > 10  # the generator leaves about 3% stuck
    assert all(order.status == "shipped" and AS_OF - order.created_at > timedelta(days=7)
               for order in stuck)
    assert [o.created_at for o in stuck] == sorted(o.created_at for o in stuck)  # oldest first
    assert "DB10231" not in {order.order_id for order in stuck}
    every_shipped = support_db.execute("SELECT COUNT(*) FROM orders WHERE status = 'shipped'").fetchone()[0]
    assert len(stuck) < every_shipped  # recent shipments aren't flagged


def test_repeat_contacts_on_the_data(support_db):
    repeat = {contact.customer_phone: contact for contact in db.repeat_contacts(support_db)}
    assert repeat["9876500011"].customer_name == "Asha R"
    assert repeat["9876500011"].open_tickets == 2
    assert len(repeat) >= 3
    assert all(contact.open_tickets > 1 for contact in repeat.values())


def test_closed_tickets_dont_count(tmp_path):
    orders_csv = tmp_path / "orders.csv"
    orders_csv.write_text(
        "order_id,customer_phone,customer_name,created_at,status,courier,awb,pincode,items,total\n"
        "DB1,9000000001,Test A,2026-11-20T10:00:00,shipped,Delhivery,DL1,560034,Beans 250g x1,399\n"
        "DB2,9000000002,Test B,2026-11-20T10:00:00,shipped,Delhivery,DL2,560034,Beans 250g x1,399\n",
        encoding="utf-8")
    tickets_csv = tmp_path / "tickets.csv"
    tickets_csv.write_text(
        "ticket_id,customer_phone,created_at,channel,message,status\n"
        "T1,9000000001,2026-11-26T10:00:00,whatsapp,where is my order,open\n"
        "T2,9000000001,2026-11-26T11:00:00,email,where is my order,open\n"
        "T3,9000000002,2026-11-20T10:00:00,whatsapp,where is my order,closed\n"
        "T4,9000000002,2026-11-26T11:00:00,email,where is my order,open\n",
        encoding="utf-8")
    path = tmp_path / "test.db"
    db.build(path, orders_csv, tickets_csv)
    conn = db.connect(path)
    try:
        assert db.repeat_contacts(conn) == [db.RepeatContact("9000000001", "Test A", 2)]
        assert [t.ticket_id for t in db.open_tickets(conn)] == ["T1", "T2", "T4"]
    finally:
        conn.close()


def test_logic_never_reads_the_clock():
    """AS_OF from .env is "today"; datetime.now() or date.today() would make flags drift."""
    for name in ("db.py", "replies.py", "generate_data.py"):
        source = (config.ROOT / "support_tool" / name).read_text(encoding="utf-8")
        assert ".now(" not in source and ".today(" not in source, name
