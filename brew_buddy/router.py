"""Order-status shortcut: "where is my order?" gets a fixed handover from kb-004, no LLM call.

Built for precision. A wrong handover gives a real question a canned answer (worse quality);
a miss only costs one LLM call (a few paise). So: policy and damage/refund messages are
ruled out first, and only clear order-status phrasings or an order ID trigger it.
Tuned on the test set only, never on eval/heldout.csv.
"""
import re

_FLAGS = re.IGNORECASE

ORDER_ID = re.compile(r"\bDB[\s-]?(\d{4,6})\b", _FLAGS)

# Clear "where is it?" phrasings, in English and Hinglish.
STATUS_PATTERNS = [re.compile(p, _FLAGS) for p in (
    r"\bwhere(['’]?s| is)\s+(my|the)\s+(order|parcel|package)\b",
    r"\b(order|parcel|package)\b.{0,20}\b(has\s?n['’]?t|has not|have\s?n['’]?t|have not|did\s?n['’]?t|did not"
    r"|not|never|still not)\s+(yet\s+)?(arrived?|come|reached|been delivered|delivered)\b",
    r"\b(not|never|have\s?n['’]?t|have not|did\s?n['’]?t|did not)\s+(yet\s+)?(received|got|get)\b.{0,15}\b(order|parcel|package)\b",
    r"\btrack(ing)?\b.{0,12}\b(order|parcel|package)\b",
    r"\border\s+status\b",
    r"\bstatus\s+of\s+(my|the)\s+order\b",
    r"\border\b.{0,15}\bkab\s+aa?yega\b",
    r"\border\b.{0,15}\b(nahi|nahin|nhi)\s+aa?ya\b",
)]

# Ruled out first, so these still reach the LLM even with "order" or an order ID in them.
NOT_STATUS_PATTERNS = [re.compile(p, _FLAGS) for p in (
    r"\bhow\s+(long|many\s+days)\b",               # how long does delivery take (kb-004)
    r"\bdo\s+you\s+(deliver|ship)\b",              # do you deliver to ... (kb-019)
    r"\bcancel",                                   # can I cancel my order (kb-016)
    r"\b(damage|broken|leak|crack|spill|wrong\s+item|refund|return)",  # a complaint (kb-017)
)]

ANGRY = re.compile(r"!{2,}|\b(ridiculous|unacceptable|worst|pathetic|useless|terrible"
                   r"|disgusting|fed\s+up|frustrat\w*|angry)\b", _FLAGS)


def find_order_id(message: str) -> str | None:
    """The first order ID in the message, normalised: "db-10240" -> "DB10240"."""
    match = ORDER_ID.search(message)
    return f"DB{match[1]}" if match else None


def is_order_status(message: str) -> bool:
    if any(p.search(message) for p in NOT_STATUS_PATTERNS):
        return False
    return find_order_id(message) is not None or any(p.search(message) for p in STATUS_PATTERNS)


def is_angry(message: str) -> bool:
    return ANGRY.search(message) is not None


def handover_reply(message: str) -> str:
    """The fixed reply, built from kb-004 only: ship and delivery times, then the handover."""
    order_id = find_order_id(message)
    opening = ("I'm really sorry about this, I understand how frustrating it is."
               if is_angry(message) else "Sorry for the wait!")
    timing = ("Orders ship in 1–2 business days, and delivery takes 3–7 business days "
              "depending on your pin code.")
    if order_id:
        handover = (f"Thanks for sharing your order number, {order_id}. I'm passing it to our "
                    "support team so they can check its status for you.")
    else:
        handover = ("Please share your order number (it starts with DB) and I'll connect you "
                    "to our support team so they can check its status.")
    return f"{opening} {timing} {handover}"
