"""Daily Brew support tool: search orders, answer open tickets, see the flags.

    streamlit run support_tool/app.py

This file only draws. Every decision (search, which order a ticket is about, which reply,
what's stuck) lives in db.py and replies.py, which the tests cover. DAILY_BREW_DB points it at
another database file (the tests use a temp one).
"""
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # streamlit puts support_tool/ on the path, not the repo root
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from brew_buddy import config  # noqa: E402
from support_tool import db, replies  # noqa: E402

AS_OF = config.AS_OF
DB_FILE = os.getenv("DAILY_BREW_DB", str(db.DB_PATH))
INTENT_LABELS = {replies.WHERE_IS: "Where is my order", replies.DAMAGED: "Damaged item",
                 replies.REFUND: "Refund"}
STUCK_STYLE = "background-color: rgba(255, 75, 75, 0.18)"


@st.cache_resource
def get_connection(path: str):
    return db.connect(Path(path))


def when(moment: datetime) -> str:
    return moment.strftime("%d %b %Y, %H:%M")


def order_line(order: db.Order) -> str:
    shipping = f" · {order.courier} {order.awb}" if order.awb else ""
    return (f"**{order.order_id}** · {order.status} · {order.items} · ₹{order.total:,}"
            f" · ordered {when(order.created_at)}{shipping}")


def orders_frame(orders: list[db.Order]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Order": o.order_id, "Ordered": when(o.created_at), "Status": o.status,
        "Stuck": "stuck" if db.is_stuck(o, AS_OF) else "", "Items": o.items,
        "Total (₹)": o.total, "Courier": o.courier or "", "AWB": o.awb or "",
    } for o in orders])


def highlight_stuck(frame: pd.DataFrame):
    return frame.style.apply(
        lambda row: [STUCK_STYLE if row["Stuck"] else ""] * len(row), axis=1)


def sidebar(conn) -> None:
    with st.sidebar:
        st.header("Daily Brew support")
        st.markdown(f"**Today, for this tool:** {when(AS_OF)}")
        st.caption("That's AS_OF in .env. Ages and flags count from it, not the real clock, "
                   "so they look the same whenever this runs.")
        for label, value in db.counts(conn).items():
            st.markdown(f"**{value:,}** {label}")


def search_tab(conn) -> None:
    query = st.text_input("Phone number, order ID or AWB", key="search",
                          placeholder="+91 98765-00011, DB10231 or DL883201")
    if not query.strip():
        st.caption("Messy input is fine: spaces, dashes, +91 or a leading 0, any case.")
        return
    orders = db.search(conn, query)
    if not orders:
        st.info(f"No customer found for {query!r}.")
        return
    newest = orders[0]
    st.subheader(f"{newest.customer_name} · {newest.customer_phone}")
    st.caption(f"{len(orders)} orders, newest first · pincode {newest.pincode}")
    stuck = [o.order_id for o in orders if db.is_stuck(o, AS_OF)]
    if stuck:
        st.warning(f"Stuck: {', '.join(stuck)} (shipped more than 7 days ago and still not delivered).")
    st.dataframe(highlight_stuck(orders_frame(orders)), hide_index=True, key="search_results")


def ticket_card(conn, ticket: db.Ticket, sent: db.SentReply | None, repeat: set[str]) -> None:
    orders = db.orders_for_phone(conn, ticket.customer_phone)
    suggestion = replies.suggest_reply(ticket.message, orders, AS_OF)
    with st.container(border=True, key=f"card_{ticket.ticket_id}"):
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.markdown(f"**{ticket.ticket_id}** · {ticket.channel} · {when(ticket.created_at)}")
            st.markdown(f"> {ticket.message}")
            badges = st.container(horizontal=True, gap="small")
            badges.badge(INTENT_LABELS[suggestion.intent], color="blue")
            if suggestion.check_intent:
                badges.badge("Check intent", color="orange", icon=":material/help:",
                             help="The intent doesn't fit this customer's orders: "
                                  "confirm which order they mean.")
            if suggestion.escalated:
                badges.badge("Stuck shipment", color="red", icon=":material/warning:")
            if ticket.customer_phone in repeat:
                badges.badge("More than 1 open ticket", color="violet")
            name = orders[0].customer_name if orders else "Unknown customer"
            st.markdown(f"**Customer:** {name} · {ticket.customer_phone}")
            if suggestion.order:
                st.markdown(f"**Reply is about:** {order_line(suggestion.order)}")
            others = replies.other_open_orders(orders, suggestion.order)
            if others:
                st.markdown("**Also on its way:**\n" + "\n".join(f"- {order_line(o)}" for o in others))
        with right:
            if sent:
                st.success(f"Sent {when(sent.sent_at)}", icon=":material/check_circle:")
                st.text_area("Reply sent", value=sent.text, height=320, disabled=True,
                             key=f"sent_{ticket.ticket_id}")
                return
            text = st.text_area("Suggested reply: edit it before sending", value=suggestion.text,
                                height=320, key=f"reply_{ticket.ticket_id}")
            if st.button("Mark as sent", key=f"send_{ticket.ticket_id}", type="primary",
                         disabled=not text.strip()):
                order_id = suggestion.order.order_id if suggestion.order else None
                # When it was sent is a record of the click, so it uses the real clock (not AS_OF).
                db.save_reply(conn, ticket.ticket_id, order_id, text, datetime.now().replace(microsecond=0))
                st.rerun()


def tickets_tab(conn) -> None:
    tickets = db.open_tickets(conn)
    sent = db.sent_replies(conn)
    repeat = {contact.customer_phone for contact in db.repeat_contacts(conn)}
    st.caption(f"{len(tickets)} open tickets, oldest first. The words pick the intent, the intent "
               "picks the order, and that order's status plus the intent picks the reply.")
    for ticket in tickets:
        ticket_card(conn, ticket, sent.get(ticket.ticket_id), repeat)


def flags_tab(conn) -> None:
    stuck = db.stuck_shipments(conn, AS_OF)
    st.subheader(f"Stuck shipments ({len(stuck)})")
    st.caption("Shipped, and ordered more than 7 days before AS_OF. The data has no shipped date, "
               "so the order date stands in for it: that flags a few extra orders, the safe side.")
    st.dataframe(pd.DataFrame([{
        "Order": o.order_id, "Customer": o.customer_name, "Phone": o.customer_phone,
        "Ordered": when(o.created_at), "Days since order": db.days_since_order(o, AS_OF),
        "Courier": o.courier, "AWB": o.awb, "Items": o.items,
    } for o in stuck]), hide_index=True, key="stuck_table")

    contacts = db.repeat_contacts(conn)
    st.subheader(f"Customers with more than 1 open ticket ({len(contacts)})")
    st.dataframe(pd.DataFrame([{
        "Customer": c.customer_name, "Phone": c.customer_phone, "Open tickets": c.open_tickets,
    } for c in contacts]), hide_index=True, key="repeat_table")


def main() -> None:
    st.set_page_config(page_title="Daily Brew · Where is my order?", page_icon="☕", layout="wide")
    conn = get_connection(DB_FILE)
    sidebar(conn)
    st.title("Where is my order?")
    search, tickets, flags = st.tabs(["Search", "Open tickets", "Flags"])
    with search:
        search_tab(conn)
    with tickets:
        tickets_tab(conn)
    with flags:
        flags_tab(conn)


main()
