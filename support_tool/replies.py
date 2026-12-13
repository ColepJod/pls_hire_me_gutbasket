"""Suggested replies: the ticket's words give the intent, the intent picks the order the ticket
is about, and that order's status plus the intent picks the template.

Intent comes from two keyword lists, which live only here. They're matched as lowercase
substrings, so "leak" also catches leaking and leaked. Damaged is checked first, because
"it leaked, I want a refund" is a damage report. Refund comes next, and everything else is
where-is, the tool's main job.

Templates are filled only from the order's data (first name, order ID, items, total, courier,
AWB) and the KB's own facts (kb-004 timings, kb-017 returns), so a reply never makes a
promise the KB doesn't.
"""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from support_tool.db import Order, is_stuck

DAMAGED, REFUND, WHERE_IS = "damaged", "refund", "where-is"

DAMAGED_KEYWORDS = ("damage", "broken", "leak", "crack", "spill", "wrong item",
                    "toota", "tooti", "kharab")
REFUND_KEYWORDS = ("refund", "money back", "paise wapas", "paisa wapas", "return")

CONFIRM = "Could you confirm which order you mean?"
SIGN_OFF = "Thanks,\nDaily Brew Support"


@dataclass(frozen=True)
class Suggestion:
    intent: str
    order: Order | None        # the order the reply is about
    template: str              # the table row: "where-is/packed", "returned", "check-intent"...
    text: str
    check_intent: bool         # intent and order don't fit: the card shows a Check intent badge
    escalated: tuple[str, ...]  # the customer's stuck orders, escalated in the reply


def detect_intent(message: str) -> str:
    text = message.lower()
    if any(word in text for word in DAMAGED_KEYWORDS):
        return DAMAGED
    if any(word in text for word in REFUND_KEYWORDS):
        return REFUND
    return WHERE_IS


def _is_delivered(order: Order) -> bool:
    return order.status == "delivered"


def _is_returned(order: Order) -> bool:
    return order.status == "returned"


def _on_its_way(order: Order) -> bool:
    return order.status not in ("delivered", "returned")


# What each intent looks for, in order of preference.
WANTED: dict[str, tuple[Callable[[Order], bool], ...]] = {
    DAMAGED: (_is_delivered,),
    REFUND: (_is_returned, _is_delivered),
    WHERE_IS: (_on_its_way,),
}


def pick_order(intent: str, orders: list[Order]) -> Order | None:
    """The order the ticket is about, newest first by created_at: damaged -> the latest
    delivered; refund -> the latest returned, else the latest delivered; where-is -> the latest
    that isn't delivered or returned. If there's no such order, the latest order."""
    newest_first = sorted(orders, key=lambda order: order.created_at, reverse=True)
    for wanted in WANTED[intent]:
        for order in newest_first:
            if wanted(order):
                return order
    return newest_first[0] if newest_first else None


def other_open_orders(orders: list[Order], about: Order | None) -> list[Order]:
    """The customer's other orders still on their way, newest first: "where is my order" may
    mean one of these rather than the order the reply is about."""
    newest_first = sorted(orders, key=lambda order: order.created_at, reverse=True)
    return [order for order in newest_first if _on_its_way(order) and order != about]


def _what(o: Order) -> str:
    return f"{o.order_id} ({o.items}, ₹{o.total:,})"


def _packed(o: Order) -> str:
    return (f"Your order {_what(o)} is packed and will ship within 1–2 business days. "
            "Once it ships, delivery takes 3–7 business days depending on your pin code.")


def _shipped(o: Order) -> str:
    return (f"Your order {_what(o)} has shipped with {o.courier}. Its tracking number (AWB) is "
            f"{o.awb}, and you can track it on the {o.courier} website.")


def _delivered(o: Order) -> str:
    return (f"Your order {_what(o)} shows as delivered. If it hasn't reached you, reply to this "
            f"message and we'll raise it with {o.courier} right away.")


def _returned(o: Order) -> str:
    return (f"Your order {_what(o)} has been returned to us. The refund of ₹{o.total:,} will "
            "reach your original payment method within 5–7 business days.")


def _damaged(o: Order) -> str:
    return (f"I'm sorry there was a problem with your order {_what(o)}. Please reply with a photo "
            "of the item and the box within 48 hours of delivery, and we'll send you a "
            "replacement or a refund.")


def _refund_policy(o: Order) -> str:
    return (f"About a refund for your order {_what(o)}: we refund or replace items that arrive "
            "damaged, leaking or wrong, when it's reported within 48 hours of delivery with a "
            "photo of the item and the box. Opened food items can't be returned otherwise. "
            "If something was wrong with your order, reply with a photo and we'll sort it out.")


# One template per (intent, status) pair the data uses. A returned order gets the refund
# reply whatever the intent.
TEMPLATES: dict[tuple[str, str], Callable[[Order], str]] = {
    (WHERE_IS, "packed"): _packed,
    (WHERE_IS, "shipped"): _shipped,
    (WHERE_IS, "delivered"): _delivered,
    (DAMAGED, "delivered"): _damaged,
    (REFUND, "delivered"): _refund_policy,
}


def _template(intent: str, status: str) -> tuple[str, Callable[[Order], str]] | None:
    if status == "returned":
        return "returned", _returned
    if (intent, status) in TEMPLATES:
        return f"{intent}/{status}", TEMPLATES[(intent, status)]
    return None


def _escalation(stuck: Order, about: Order) -> str:
    if stuck == about:  # the reply already names the order, courier and AWB
        return (f"It's taking longer than it should to arrive, so we're escalating it with "
                f"{stuck.courier} today.")
    return (f"Order {stuck.order_id} is taking longer than it should to arrive, so we're "
            f"escalating it with {stuck.courier} today (AWB {stuck.awb}).")


def suggest_reply(message: str, orders: list[Order], as_of: datetime) -> Suggestion:
    """The suggested reply to a ticket, from its message and all of the customer's orders."""
    intent = detect_intent(message)
    order = pick_order(intent, orders)
    if order is None:  # a ticket from a phone with no orders
        text = ("Hi,\n\nThanks for reaching out. Could you share your order number (it starts "
                f"with DB) so we can check it for you?\n\n{SIGN_OFF}")
        return Suggestion(intent, None, "no-order", text, True, ())

    found = _template(intent, order.status)
    check_intent = found is None
    if check_intent:  # e.g. damaged, but nothing delivered yet: the status reply, then ask
        key, body = "check-intent", f"{TEMPLATES[(WHERE_IS, order.status)](order)} {CONFIRM}"
    else:
        key, fill = found
        body = fill(order)

    stuck = sorted((o for o in orders if is_stuck(o, as_of)), key=lambda o: o.created_at)
    paragraphs = [f"Hi {order.customer_name.split()[0]},", body]
    paragraphs += [_escalation(o, order) for o in stuck]
    paragraphs.append(SIGN_OFF)
    return Suggestion(intent, order, key, "\n\n".join(paragraphs), check_intent,
                      tuple(o.order_id for o in stuck))
