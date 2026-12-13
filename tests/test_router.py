"""The order-status shortcut: what triggers it, what must not, and the fixed reply.
Phrases are made up or from the test set; none comes from eval/heldout.csv."""
import pytest

import retrieval_report
from brew_buddy import router

TRIGGERS = [
    "My order hasn't arrived.",
    "My order hasn’t arrived yet",            # curly apostrophe, as phones type it
    "Where is my order?",
    "where's my parcel",
    "Can you track my order please",
    "What's my order status?",
    "I have not received my order",
    "order kab aayega?",
    "mera order abhi tak nahi aaya",
    "DB10231",
    "any update on db-10231?",
]

NOT_TRIGGERS = [
    "How many days does delivery take to Pune?",  # Q6: a delivery-time policy question
    "How long does delivery take?",
    "Do you deliver to Kochi?",
    "Can I cancel my order?",
    "Can I cancel order DB10231?",                # an ID, but a cancellation question
    "My order DB10231 arrived leaking, I want a refund",  # an ID, but a damage report
    "This is ridiculous!! I paid ₹540 and the bottles came leaking. Fix this NOW.",  # Q10
    "Can I order the hazelnut cold brew online?",
    "What's the minimum order for free delivery?",
    "How do I make cold brew at home?",
]


@pytest.mark.parametrize("message", TRIGGERS)
def test_triggers(message):
    assert router.is_order_status(message)


@pytest.mark.parametrize("message", NOT_TRIGGERS)
def test_does_not_trigger(message):
    assert not router.is_order_status(message)


def test_only_q5_skips_the_llm_on_the_test_set():
    skipped = [row.qid for row in retrieval_report.load_test_set() if router.is_order_status(row.question)]
    assert skipped == ["Q5"]


def test_reply_without_id_asks_for_the_order_number():
    reply = router.handover_reply("My order hasn't arrived.")
    assert reply.startswith("Sorry for the wait!")
    assert "share your order number" in reply
    assert "1–2 business days" in reply and "3–7 business days" in reply


def test_reply_with_id_thanks_them_for_it_instead():
    reply = router.handover_reply("where is my order db 10231")
    assert "Thanks for sharing your order number, DB10231." in reply
    assert "share your order number (" not in reply


def test_angry_reply_opens_with_an_apology():
    reply = router.handover_reply("Where is my order?? This is ridiculous!!")
    assert reply.startswith("I'm really sorry about this")
