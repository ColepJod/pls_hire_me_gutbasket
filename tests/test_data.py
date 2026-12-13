"""The generated Part C data (support_tool/data/orders.csv and tickets.csv): the classic
generator bugs (totals, AWBs on packed orders, dates after AS_OF) and the sample rows kept."""
import re
from collections import defaultdict
from datetime import datetime, timedelta

from brew_buddy import config
from support_tool import generate_data as gen

ORDERS = gen.read_csv(gen.ORDERS_CSV)
TICKETS = gen.read_csv(gen.TICKETS_CSV)
SAMPLE_ORDERS = gen.read_csv(gen.SAMPLE_ORDERS)
SAMPLE_TICKETS = gen.read_csv(gen.SAMPLE_TICKETS)
STATUSES = {"packed", "shipped", "delivered", "returned"}
ITEM = re.compile(r"^(?P<product>.+) x(?P<quantity>[1-9]\d*)$")


def when(row: dict[str, str]) -> datetime:
    return datetime.fromisoformat(row["created_at"])


def test_committed_files_are_what_the_generator_writes():
    """Catches hand edits, and a generator change without regenerating the files."""
    orders, tickets = gen.generate(n=1000, seed=42)
    assert orders == ORDERS
    assert tickets == TICKETS


def test_about_1000_orders_for_about_300_new_customers():
    assert len(ORDERS) == 1000
    new_phones = {row["customer_phone"] for row in ORDERS} - {row["customer_phone"] for row in SAMPLE_ORDERS}
    assert len(new_phones) == 300


def test_sample_rows_kept_exactly_and_sample_customers_get_no_new_orders():
    assert ORDERS[:4] == SAMPLE_ORDERS
    assert TICKETS[:2] == SAMPLE_TICKETS
    sample_phones = {row["customer_phone"] for row in SAMPLE_ORDERS}
    assert [row for row in ORDERS if row["customer_phone"] in sample_phones] == SAMPLE_ORDERS


def test_order_ids_and_awbs_are_unique():
    ids = [row["order_id"] for row in ORDERS]
    awbs = [row["awb"] for row in ORDERS if row["awb"]]
    assert len(ids) == len(set(ids))
    assert len(awbs) == len(set(awbs))
    assert all(re.fullmatch(r"DB\d{5}", order_id) for order_id in ids)


def row_problems(row: dict[str, str]) -> list[str]:
    problems = []
    if row["status"] not in STATUSES:
        problems.append(f"status {row['status']!r}")
    # total = sum of quantity x price, with the KB's prices
    total = 0
    for part in row["items"].split("; "):
        match = ITEM.match(part)
        if not match or match["product"] not in gen.PRODUCTS:
            problems.append(f"item {part!r}")
            continue
        total += int(match["quantity"]) * gen.PRODUCTS[match["product"]]
    if int(row["total"]) != total:
        problems.append(f"total {row['total']} but items add up to {total}")
    # packed orders have no courier or AWB; every other order has both, with the courier's prefix
    if row["status"] == "packed":
        if row["courier"] or row["awb"]:
            problems.append("packed order with a courier or AWB")
    elif row["courier"] not in gen.COURIERS or not re.fullmatch(gen.COURIERS[row["courier"]] + r"\d{6}", row["awb"]):
        problems.append(f"courier {row['courier']!r} with AWB {row['awb']!r}")
    if not gen.START <= when(row) <= config.AS_OF:
        problems.append(f"created_at {row['created_at']} outside 1 Sep to AS_OF")
    if not re.fullmatch(r"\d{6}", row["pincode"]):
        problems.append(f"pincode {row['pincode']!r}")
    return problems


def test_every_order_row():
    """Totals match items, packed orders have no AWB, every date is at or before AS_OF."""
    bad = {row["order_id"]: problems for row in ORDERS if (problems := row_problems(row))}
    assert bad == {}


def test_row_checks_catch_the_classic_bugs():
    good = dict(SAMPLE_ORDERS[1])  # DB10232, delivered, Beans 250g x2, 798
    assert row_problems(good) == []
    assert row_problems({**good, "total": "799"})
    assert row_problems({**good, "status": "packed"})  # packed with a BlueDart AWB
    assert row_problems({**good, "created_at": "2026-11-26T18:01:00"})  # a minute after AS_OF


def test_one_name_and_one_pincode_per_customer():
    names, pincodes = defaultdict(set), defaultdict(set)
    for row in ORDERS:
        names[row["customer_phone"]].add(row["customer_name"])
        pincodes[row["customer_phone"]].add(row["pincode"])
    assert all(len(found) == 1 for found in names.values())
    assert all(len(found) == 1 for found in pincodes.values())


def test_statuses_follow_age_with_a_few_returned_and_stuck():
    returned = [row for row in ORDERS if row["status"] == "returned"]
    stuck = [row for row in ORDERS
             if row["status"] == "shipped" and config.AS_OF - when(row) > timedelta(days=7)]
    assert 0.02 <= len(returned) / len(ORDERS) <= 0.06
    assert 0.01 <= len(stuck) / len(ORDERS) <= 0.05
    assert all(config.AS_OF - when(row) <= gen.STUCK_MAX_AGE for row in stuck)  # stuck, not lost
    new = ORDERS[4:]
    assert all(row["status"] in ("packed", "shipped") for row in new
               if config.AS_OF - when(row) < timedelta(days=2))
    assert all(config.AS_OF - when(row) > timedelta(days=7) for row in new if row["status"] == "returned")


def test_tickets():
    ids = [row["ticket_id"] for row in TICKETS]
    assert len(ids) == len(set(ids))
    assert len(TICKETS) == 32  # T501, T502 and 30 new ones
    first_order = {}
    for row in ORDERS:
        phone = row["customer_phone"]
        first_order[phone] = min(first_order.get(phone, when(row)), when(row))
    for row in TICKETS:
        assert row["status"] in ("open", "closed")
        assert row["channel"] in ("whatsapp", "email")
        assert row["customer_phone"] in first_order, row["ticket_id"]  # a ticket from a customer
        assert first_order[row["customer_phone"]] <= when(row) <= config.AS_OF, row["ticket_id"]
        assert not re.search(r"DB\d", row["message"], re.IGNORECASE), row["ticket_id"]


def test_asha_and_some_others_have_two_open_tickets():
    open_per_phone = defaultdict(int)
    for row in TICKETS:
        if row["status"] == "open":
            open_per_phone[row["customer_phone"]] += 1
    repeat = {phone for phone, count in open_per_phone.items() if count > 1}
    assert "9876500011" in repeat  # Asha
    assert len(repeat) >= 3
