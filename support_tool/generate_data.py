"""Grow the brief's sample data to about 1,000 orders, with tickets that fit those orders.

    python support_tool/generate_data.py --n 1000 --seed 42

Reads data/sample_orders.csv and data/sample_tickets.csv (the brief's rows, never edited) and
writes data/orders.csv and data/tickets.csv: the sample rows first and unchanged, then the new
ones. The 3 sample customers get no new orders, so tests and the demo stay predictable.
The same seed always writes the same files; tests/test_data.py checks the committed ones.

Rules the data follows:
- the 4 products and prices from the KB (kb-006); total = sum of quantity x price, items only
  (kb-014's shipping fee on small orders isn't modelled)
- created_at between 1 Sep 2026 and AS_OF; status follows age: under 2 days mostly packed,
  2-7 days mostly shipped, older mostly delivered, with about 4% returned and about 3% stuck
  in shipped so the flags have something to find. Stuck orders are 8-21 days old: a parcel
  still in transit months later would be lost, not stuck
- packed orders have no courier or AWB; every other order has both, and AWBs are unique
- one real metro pincode per customer
- each ticket message fits the customer's orders: damage reports only from customers with a
  delivered order, refund requests from customers with a returned or delivered order,
  where-is messages from customers with a packed or shipped order (plus two on delivered
  orders: "it says delivered but I didn't get it"). No message names an order ID.
"""
import argparse
import csv
import itertools
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):  # run as a script: put the repo root on the path for brew_buddy
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from brew_buddy import config

DATA_DIR = Path(__file__).resolve().parent / "data"
SAMPLE_ORDERS = DATA_DIR / "sample_orders.csv"
SAMPLE_TICKETS = DATA_DIR / "sample_tickets.csv"
ORDERS_CSV = DATA_DIR / "orders.csv"
TICKETS_CSV = DATA_DIR / "tickets.csv"

START = datetime(2026, 9, 1)
STUCK_MAX_AGE = timedelta(days=21)  # stuck shipments are 8 to 21 days old
FIRST_NEW_ORDER = 10235  # the sample orders are DB10231..DB10234
FIRST_NEW_TICKET = 503   # the sample tickets are T501 and T502

# kb-006, named the way the sample orders name them.
PRODUCTS = {
    "Cold Brew 6-pack": 540,
    "Hazelnut Cold Brew 6-pack": 570,
    "Beans 250g": 399,
    "Instant Coffee": 249,
}
COURIERS = {"Delhivery": "DL", "BlueDart": "BD", "Ekart": "EK", "XpressBees": "XB"}

# Real pincodes in Bengaluru, Mumbai, Delhi, Chennai, Hyderabad, Kolkata, Pune and the NCR.
PINCODES = [
    "560001", "560034", "560038", "560066", "560076", "560102",
    "400001", "400028", "400050", "400053", "400076", "400601",
    "110001", "110017", "110024", "110048", "110085", "110092",
    "600017", "600020", "600040", "600096",
    "500032", "500034", "500081",
    "700019", "700029", "700091",
    "411001", "411038", "411057",
    "122002", "122018", "201301",
]

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Ananya", "Anil", "Anjali", "Arjun", "Deepa", "Divya", "Farhan",
    "Gaurav", "Harsh", "Ishaan", "Isha", "Kabir", "Kavya", "Kiran", "Lakshmi", "Manish", "Meghna",
    "Mohit", "Neha", "Nikhil", "Nisha", "Pooja", "Pranav", "Priya", "Rahul", "Ravi", "Riya",
    "Sahil", "Sana", "Sanjay", "Shreya", "Siddharth", "Sneha", "Sunil", "Tanvi", "Varun", "Vikram",
    "Vivek", "Zoya", "Arnav", "Bhavna", "Chetan", "Esha", "Imran", "Jaya", "Karthik", "Lavanya",
]
LAST_INITIALS = "ABCDGIJKMNPRSTVY"

# Ticket messages, English and Hinglish. None names an order ID.
WHERE_IS_MESSAGES = [
    "Hi, where is my order? It's been a few days.",
    "Any update on my order? Still waiting",
    "Can you share the tracking details for my order?",
    "Ordered last week and nothing yet. Where is it??",
    "Hello, when will my order arrive?",
    "order kab aayega?",
    "mera order abhi tak nahi aaya, kab tak aayega?",
    "bhai mera parcel kahan hai? track nahi ho raha",
]
DELIVERED_NOT_RECEIVED_MESSAGES = [
    "The app says my order was delivered but I never received it.",
    "tracking shows delivered but parcel nahi mila",
]
# Damage reports that fit the first item of the delivered order.
DAMAGED_MESSAGES = {
    "Cold Brew 6-pack": ["Two of the cold brew bottles arrived leaking, the box is all wet.",
                         "bottle leak ho gayi, refund chahiye"],
    "Hazelnut Cold Brew 6-pack": ["One hazelnut cold brew bottle came cracked.",
                                  "hazelnut wali bottle tooti hui aayi"],
    "Beans 250g": ["The beans pack was torn open when it arrived, half of it spilled.",
                   "beans ka packet kharab aaya hai"],
    "Instant Coffee": ["The instant coffee jar arrived broken.",
                       "coffee jar toota hua aaya hai"],
}
WRONG_ITEM_MESSAGE = "I received the wrong item in my order."
REFUND_RETURNED_MESSAGES = [
    "The parcel went back to you last week. When will I get my refund?",
    "paise wapas kab aayenge? order return ho gaya tha",
]
REFUND_DELIVERED_MESSAGES = [
    "I want to return my order and get my money back.",
    "Can I get a refund for my last order?",
]
FOLLOW_UPS = {
    "where-is": "Following up again, where is my order? No reply yet.",
    "damaged": "Following up on my damaged order, please reply.",
    "refund": "Following up on my refund request, please check.",
}
ASHA_PHONE = "9876500011"
ASHA_FOLLOW_UP = ("hello?? still no update on my order", datetime(2026, 11, 26, 15, 20))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def stamp(moment: datetime) -> str:
    """The sample's format: 2026-11-20T10:12:00, naive local time."""
    return moment.isoformat(timespec="seconds")


def between(rng: random.Random, lo: datetime, hi: datetime) -> datetime:
    """A random whole minute in [lo, hi]."""
    minutes = int((hi - lo).total_seconds() // 60)
    return lo + timedelta(minutes=rng.randint(0, max(minutes, 0)))


def make_customers(rng: random.Random, count: int, taken: set[str]) -> list[dict]:
    customers = []
    while len(customers) < count:
        phone = f"{rng.choice('6789')}{rng.randrange(10**9):09d}"
        if phone in taken:
            continue
        taken.add(phone)
        customers.append({"phone": phone,
                          "name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}",
                          "pincode": rng.choice(PINCODES),
                          "weight": rng.choice([1, 1, 1, 2, 4])})  # a few repeat buyers
    return customers


def random_created_at(rng: random.Random, as_of: datetime) -> datetime:
    """A whole minute between START and as_of, during waking hours (07:00 to 23:59)."""
    days = (as_of - START).days
    while True:
        moment = START + timedelta(days=rng.randint(0, days), minutes=rng.randint(7 * 60, 24 * 60 - 1))
        if moment <= as_of:
            return moment


def status_for_age(rng: random.Random, age: timedelta) -> str:
    roll = rng.random()
    if age < timedelta(days=2):
        return "packed" if roll < 0.8 else "shipped"
    if age <= timedelta(days=7):
        return "shipped" if roll < 0.75 else "delivered"
    if roll < 0.045:
        return "returned"
    if age <= STUCK_MAX_AGE and roll < 0.045 + 0.25:
        return "shipped"  # stuck: about 1 in 4 orders 8-21 days old, about 3% of all orders
    return "delivered"


def make_items(rng: random.Random) -> tuple[str, int]:
    """("Cold Brew 6-pack x1; Beans 250g x2", 1338): the items text and its total."""
    kinds = rng.choices([1, 2, 3], weights=[70, 25, 5])[0]
    lines, total = [], 0
    for product in rng.sample(list(PRODUCTS), kinds):
        quantity = rng.choices([1, 2, 3], weights=[70, 22, 8])[0]
        lines.append(f"{product} x{quantity}")
        total += quantity * PRODUCTS[product]
    return "; ".join(lines), total


def make_awb(rng: random.Random, courier: str, taken: set[str]) -> str:
    while True:
        awb = f"{COURIERS[courier]}{rng.randrange(10**6):06d}"
        if awb not in taken:
            taken.add(awb)
            return awb


def make_orders(rng: random.Random, n_new: int, customers: list[dict],
                as_of: datetime, taken_awbs: set[str]) -> list[dict]:
    # Every customer orders at least once; the rest go to customers by weight.
    buyers = rng.sample(customers, len(customers))
    buyers += rng.choices(customers, weights=[c["weight"] for c in customers],
                          k=n_new - len(customers))
    orders = []
    for customer in buyers:
        moment = random_created_at(rng, as_of)
        status = status_for_age(rng, as_of - moment)
        courier = "" if status == "packed" else rng.choice(list(COURIERS))
        items, total = make_items(rng)
        orders.append({"customer_phone": customer["phone"], "customer_name": customer["name"],
                       "created": moment, "status": status, "courier": courier,
                       "awb": make_awb(rng, courier, taken_awbs) if courier else "",
                       "pincode": customer["pincode"], "items": items, "total": total})
    orders.sort(key=lambda order: order["created"])
    for number, order in enumerate(orders, start=FIRST_NEW_ORDER):
        order["order_id"] = f"DB{number}"
    return orders


def _latest(orders: list[dict], statuses: tuple[str, ...]) -> dict | None:
    """The newest order (by created_at) with one of these statuses."""
    matching = [order for order in orders if order["status"] in statuses]
    return max(matching, key=lambda order: order["created"]) if matching else None


def make_tickets(rng: random.Random, orders: list[dict], as_of: datetime) -> list[dict]:
    """About 30 tickets on the new customers' orders, plus a second one for Asha."""
    by_phone: dict[str, list[dict]] = {}
    for order in orders:
        by_phone.setdefault(order["customer_phone"], []).append(order)
    phones = list(by_phone)  # insertion order, so the same seed picks the same customers
    used: set[str] = set()

    def age(order: dict) -> timedelta:
        return as_of - order["created"]

    def pick(about) -> tuple[str, dict]:
        """A random customer not used yet whose orders fit, and the order the ticket is about.
        about(history) returns that order, or None when the customer doesn't fit."""
        fits = []
        for phone in phones:
            if phone not in used:
                order = about(by_phone[phone])
                if order is not None:
                    fits.append((phone, order))
        phone, order = rng.choice(fits)
        used.add(phone)
        return phone, order

    def where_is(history):
        order = _latest(history, ("packed", "shipped"))
        return order if order and age(order) >= timedelta(days=1) else None

    def delivered_not_received(history):
        latest = max(history, key=lambda order: order["created"])
        fits = (latest["status"] == "delivered" and not _latest(history, ("packed", "shipped"))
                and timedelta(days=3) <= age(latest) <= timedelta(days=15))
        return latest if fits else None

    def damaged(history):
        order = _latest(history, ("delivered",))
        return order if order and age(order) <= timedelta(days=20) else None

    def refund_returned(history):
        order = _latest(history, ("returned",))
        return order if order and age(order) <= timedelta(days=45) else None

    def refund_delivered(history):
        if _latest(history, ("returned",)):
            return None  # the reply would be about the returned order instead
        return damaged(history)

    def closed(history):
        order = _latest(history, ("delivered",))
        return order if order and timedelta(days=10) <= age(order) <= timedelta(days=60) else None

    def damage_message(order: dict) -> str:
        first_product = order["items"].split(" x")[0]
        return rng.choice(DAMAGED_MESSAGES[first_product] * 2 + [WRONG_ITEM_MESSAGE])

    def shuffled(messages: list[str]):
        """Each message once in random order, then again: fewer repeats than rng.choice."""
        return itertools.cycle(rng.sample(messages, len(messages)))

    where = shuffled(WHERE_IS_MESSAGES)
    not_received = shuffled(DELIVERED_NOT_RECEIVED_MESSAGES)
    returned = shuffled(REFUND_RETURNED_MESSAGES)
    refund = shuffled(REFUND_DELIVERED_MESSAGES)
    # (intent, which customers fit and which order it's about, the message), one per ticket
    plan = ([("where-is", where_is, lambda order: next(where))] * 9
            + [("where-is", delivered_not_received, lambda order: next(not_received))] * 2
            + [("damaged", damaged, damage_message)] * 6
            + [("refund", refund_returned, lambda order: next(returned))] * 3
            + [("refund", refund_delivered, lambda order: next(refund))] * 2)
    open_tickets = []
    for intent, about, message in plan:
        phone, order = pick(about)
        lo = max(as_of - timedelta(days=3), order["created"] + timedelta(hours=2))
        open_tickets.append({"intent": intent, "customer_phone": phone, "message": message(order),
                             "created": between(rng, lo, as_of - timedelta(hours=1)),
                             "channel": rng.choice(["whatsapp", "whatsapp", "email"]),
                             "status": "open"})

    # Three customers write again on the other channel, so they have 2 open tickets.
    follow_ups = []
    for first in rng.sample([t for t in open_tickets if t["intent"] != "refund"], 3):
        follow_ups.append({**first, "message": FOLLOW_UPS[first["intent"]],
                           "channel": "email" if first["channel"] == "whatsapp" else "whatsapp",
                           "created": between(rng, first["created"], as_of)})

    closed_tickets = []
    for _ in range(4):
        phone, order = pick(closed)
        closed_tickets.append({"customer_phone": phone, "message": rng.choice(WHERE_IS_MESSAGES),
                               "created": order["created"] + timedelta(days=rng.randint(3, 5),
                                                                       minutes=rng.randint(0, 600)),
                               "channel": rng.choice(["whatsapp", "email"]), "status": "closed"})

    asha_message, asha_time = ASHA_FOLLOW_UP
    asha = {"customer_phone": ASHA_PHONE, "message": asha_message, "created": asha_time,
            "channel": "whatsapp", "status": "open"}

    tickets = sorted(open_tickets + follow_ups + closed_tickets + [asha],
                     key=lambda ticket: ticket["created"])
    for number, ticket in enumerate(tickets, start=FIRST_NEW_TICKET):
        ticket["ticket_id"] = f"T{number}"
    return tickets


def generate(n: int = 1000, seed: int = 42, new_customers: int = 300,
             as_of: datetime = config.AS_OF) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """The full orders and tickets rows, as CSV strings: the sample rows, then the new ones."""
    rng = random.Random(seed)
    sample_orders, sample_tickets = read_csv(SAMPLE_ORDERS), read_csv(SAMPLE_TICKETS)
    taken_phones = {row["customer_phone"] for row in sample_orders}
    taken_awbs = {row["awb"] for row in sample_orders if row["awb"]}

    customers = make_customers(rng, new_customers, taken_phones)
    new_orders = make_orders(rng, n - len(sample_orders), customers, as_of, taken_awbs)
    new_tickets = make_tickets(rng, new_orders, as_of)

    orders = sample_orders + [
        {"order_id": o["order_id"], "customer_phone": o["customer_phone"],
         "customer_name": o["customer_name"], "created_at": stamp(o["created"]),
         "status": o["status"], "courier": o["courier"], "awb": o["awb"],
         "pincode": o["pincode"], "items": o["items"], "total": str(o["total"])}
        for o in new_orders]
    tickets = sample_tickets + [
        {"ticket_id": t["ticket_id"], "customer_phone": t["customer_phone"],
         "created_at": stamp(t["created"]), "channel": t["channel"], "message": t["message"],
         "status": t["status"]}
        for t in new_tickets]
    return orders, tickets


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n", type=int, default=1000, help="total orders, sample rows included")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--customers", type=int, default=300, help="new customers")
    args = parser.parse_args(argv)

    orders, tickets = generate(args.n, args.seed, args.customers)
    write_csv(ORDERS_CSV, orders, list(orders[0]))
    write_csv(TICKETS_CSV, tickets, list(tickets[0]))
    print(f"wrote {len(orders)} orders to {ORDERS_CSV.relative_to(config.ROOT)} and "
          f"{len(tickets)} tickets to {TICKETS_CSV.relative_to(config.ROOT)} (as of {stamp(config.AS_OF)})")


if __name__ == "__main__":
    main()
