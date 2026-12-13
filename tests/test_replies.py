"""Replies: keyword intent picks the order, that order's status plus the intent picks the
template. One test per row of the plan's table, and the Done-when cases on the real tickets."""
from datetime import datetime, timedelta

import pytest

from brew_buddy import config
from support_tool import db, replies
from support_tool.replies import DAMAGED, REFUND, WHERE_IS

AS_OF = config.AS_OF
NOT_REACHED = "If it hasn't reached you"


def order(order_id: str, status: str, days_ago: float, courier: str | None = "Delhivery",
          awb: str | None = "DL123456", items: str = "Cold Brew 6-pack x1", total: int = 540) -> db.Order:
    if status == "packed":
        courier = awb = None
    return db.Order(order_id, "9000000001", "Kavya N", AS_OF - timedelta(days=days_ago), status,
                    courier, awb, "560034", items, total)


# detect_intent: damaged first, then refund, else where-is

@pytest.mark.parametrize("message, intent", [
    ("where is my order??", WHERE_IS),                      # T501, the spec
    ("I never got my coffee, refund please", REFUND),       # T502, the spec
    ("bottle leak ho gayi, refund chahiye", DAMAGED),       # mixed: damage wins over refund
    ("It LEAKED everywhere and I want my money back", DAMAGED),
    ("Two bottles arrived leaking", DAMAGED),
    ("I received the wrong item", DAMAGED),
    ("jar toota hua aaya hai", DAMAGED),
    ("beans ka packet kharab aaya", DAMAGED),
    ("I want my money back", REFUND),
    ("paise wapas kab aayenge?", REFUND),
    ("How do I return this?", REFUND),
    ("order kab aayega?", WHERE_IS),
    ("mera order abhi tak nahi aaya", WHERE_IS),
    ("Can you track my parcel?", WHERE_IS),
    ("hello??", WHERE_IS),                                  # no keyword at all
])
def test_detect_intent(message, intent):
    assert replies.detect_intent(message) == intent


# pick_order: the order the ticket is about

HISTORY = [
    order("DB3", "delivered", 10),
    order("DB1", "returned", 20),
    order("DB4", "shipped", 4),
    order("DB2", "delivered", 30),
    order("DB5", "packed", 1),
]


@pytest.mark.parametrize("intent, expected", [
    (DAMAGED, "DB3"),   # the latest delivered, though DB2 is also delivered
    (REFUND, "DB1"),    # a returned order beats a newer delivered one
    (WHERE_IS, "DB5"),  # the latest that isn't delivered or returned
])
def test_pick_order(intent, expected):
    assert replies.pick_order(intent, HISTORY).order_id == expected


def test_pick_order_falls_back_to_the_latest_order():
    history = [order("DB1", "shipped", 9), order("DB2", "packed", 1)]
    assert replies.pick_order(DAMAGED, history).order_id == "DB2"   # nothing delivered
    assert replies.pick_order(REFUND, history).order_id == "DB2"
    assert replies.pick_order(WHERE_IS, [order("DB1", "delivered", 9)]).order_id == "DB1"
    assert replies.pick_order(WHERE_IS, []) is None


# One test per row of the table

def suggest(message: str, history: list[db.Order]) -> replies.Suggestion:
    return replies.suggest_reply(message, history, AS_OF)


def test_where_is_packed():
    s = suggest("where is my order", [order("DB1", "delivered", 20), order("DB2", "packed", 1)])
    assert (s.template, s.order.order_id, s.check_intent) == ("where-is/packed", "DB2", False)
    assert "1–2 business days" in s.text and "3–7 business days" in s.text
    assert s.text.startswith("Hi Kavya,")


def test_where_is_shipped():
    s = suggest("order kab aayega?", [order("DB1", "shipped", 3, courier="Ekart", awb="EK100200")])
    assert s.template == "where-is/shipped"
    assert "Ekart" in s.text and "EK100200" in s.text and "track it" in s.text


def test_where_is_delivered():
    s = suggest("it says delivered but I didn't get it", [order("DB1", "delivered", 5, courier="BlueDart")])
    assert s.template == "where-is/delivered"
    assert NOT_REACHED in s.text and "BlueDart" in s.text


@pytest.mark.parametrize("message", ["where is my order", "refund please", "the bottle was leaking"])
def test_returned_gets_the_refund_reply_whatever_the_intent(message):
    s = suggest(message, [order("DB1", "returned", 12, total=1110)])
    assert (s.template, s.check_intent) == ("returned", False)
    assert "refund of ₹1,110" in s.text and "5–7 business days" in s.text


def test_damaged_delivered():
    s = suggest("Two bottles arrived leaking", [order("DB1", "delivered", 5), order("DB2", "packed", 1)])
    assert (s.template, s.order.order_id) == ("damaged/delivered", "DB1")  # not the newer packed one
    assert "photo" in s.text and "48 hours" in s.text and "replacement or a refund" in s.text
    assert NOT_REACHED not in s.text


def test_refund_delivered():
    s = suggest("Can I get a refund?", [order("DB1", "delivered", 5)])
    assert s.template == "refund/delivered"
    assert "damaged, leaking or wrong" in s.text and "Opened food items can't be returned" in s.text


@pytest.mark.parametrize("message", ["my bottle is broken", "refund please"])
def test_intent_with_no_fitting_order_asks_to_check(message):
    s = suggest(message, [order("DB1", "shipped", 3, courier="Ekart", awb="EK100200")])
    assert (s.template, s.check_intent) == ("check-intent", True)
    assert "EK100200" in s.text                       # the status reply...
    assert replies.CONFIRM in s.text                  # ...plus the question


def test_a_stuck_shipment_adds_an_escalation_line():
    history = [order("DB1", "shipped", 9, courier="XpressBees", awb="XB555666"), order("DB2", "packed", 1)]
    s = suggest("where is my order", history)
    assert s.order.order_id == "DB2" and s.escalated == ("DB1",)
    assert "escalating it with XpressBees" in s.text and "XB555666" in s.text


def test_escalating_the_order_the_reply_is_about_doesnt_repeat_it():
    s = suggest("where is my order", [order("DB1", "shipped", 9, courier="Ekart", awb="EK100200")])
    assert s.order.order_id == "DB1" and s.escalated == ("DB1",)
    assert "escalating it with Ekart" in s.text and s.text.count("EK100200") == 1


def test_no_escalation_without_a_stuck_shipment():
    s = suggest("where is my order", [order("DB1", "shipped", 7)])  # exactly 7 days: not stuck
    assert s.escalated == () and "escalating" not in s.text


# The Done-when cases, on the real tickets

@pytest.fixture(scope="module")
def suggestions(support_db) -> dict[str, tuple[db.Ticket, replies.Suggestion]]:
    return {t.ticket_id: (t, replies.suggest_reply(t.message, db.orders_for_phone(support_db, t.customer_phone), AS_OF))
            for t in db.open_tickets(support_db)}


def test_t501_asha_gets_the_packed_reply_for_db10233(suggestions):
    _, s = suggestions["T501"]
    assert (s.intent, s.order.order_id, s.template) == (WHERE_IS, "DB10233", "where-is/packed")
    assert s.text.startswith("Hi Asha,") and "Instant Coffee x3, ₹747" in s.text


def test_t502_meera_gets_the_refund_reply_for_db10234(suggestions):
    _, s = suggestions["T502"]
    assert (s.intent, s.order.order_id, s.template) == (REFUND, "DB10234", "returned")
    assert s.text.startswith("Hi Meera,") and "refund of ₹540" in s.text


def test_damage_tickets_on_delivered_orders_get_the_damage_reply(suggestions):
    damaged = [s for _, s in suggestions.values() if s.intent == DAMAGED]
    assert len(damaged) >= 5
    for s in damaged:
        assert s.order.status == "delivered" and s.template == "damaged/delivered"
        assert NOT_REACHED not in s.text


def test_no_generated_ticket_lands_on_check_intent(suggestions):
    assert [ticket_id for ticket_id, (_, s) in suggestions.items() if s.check_intent] == []


def test_every_reply_is_filled_from_the_data(suggestions):
    templates = set()
    for ticket, s in suggestions.values():
        templates.add(s.template)
        assert s.order is not None and s.order.customer_phone == ticket.customer_phone
        assert s.order.order_id in s.text
        assert "None" not in s.text and "{" not in s.text, ticket.ticket_id
    # the data uses every row of the table except check-intent
    assert templates == {"where-is/packed", "where-is/shipped", "where-is/delivered",
                         "returned", "damaged/delivered", "refund/delivered"}
