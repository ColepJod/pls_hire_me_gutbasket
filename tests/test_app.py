"""The Streamlit page, run headless with AppTest on a temp database, plus the logic it calls
(save_reply, sent_replies, counts, other_open_orders). The page only draws, so these check
that the right things reach the screen and that "Mark as sent" saves the edited text."""
from datetime import datetime, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from brew_buddy import config
from support_tool import db, replies

APP = str(config.ROOT / "support_tool" / "app.py")


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    path = tmp_path / "daily_brew.db"
    monkeypatch.setenv("DAILY_BREW_DB", str(path))
    return path


@pytest.fixture
def app(db_file):
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def frame(at: AppTest, column: str):
    """The one table on the page that has this column."""
    found = [df.value for df in at.dataframe if column in df.value.columns]
    assert len(found) == 1, f"{len(found)} tables with a {column!r} column"
    return found[0]


# Logic

def test_save_reply_keeps_the_latest_per_ticket(tmp_path):
    path = tmp_path / "test.db"
    conn = db.connect(path)
    try:
        assert db.sent_replies(conn) == {}
        db.save_reply(conn, "T501", "DB10233", "first try", datetime(2026, 12, 13, 10, 0))
        db.save_reply(conn, "T501", "DB10233", "second try", datetime(2026, 12, 13, 10, 5))
        db.save_reply(conn, "T502", "DB10234", "refund on its way", datetime(2026, 12, 13, 10, 7))
        sent = db.sent_replies(conn)
        assert sent["T501"].text == "second try" and sent["T501"].sent_at == datetime(2026, 12, 13, 10, 5)
        assert sent["T502"].order_id == "DB10234"
        assert db.counts(conn)["replies sent"] == 3
        assert db.counts(conn)["open tickets"] == 28  # sending doesn't close a ticket
        with pytest.raises(ValueError):
            db.save_reply(conn, "T501", "DB10233", "   ", datetime(2026, 12, 13, 10, 9))
    finally:
        conn.close()


def test_counts(support_db):
    assert db.counts(support_db) == {"orders": 1000, "customers": 303, "tickets": 32,
                                     "open tickets": 28, "replies sent": 0}


def test_other_open_orders(support_db):
    asha = db.orders_for_phone(support_db, "9876500011")
    about = replies.pick_order(replies.WHERE_IS, asha)  # DB10233, packed
    assert [o.order_id for o in replies.other_open_orders(asha, about)] == ["DB10231"]
    meera = db.orders_for_phone(support_db, "9876500033")
    assert replies.other_open_orders(meera, meera[0]) == []  # returned isn't on its way


def test_days_since_order():
    order = db.Order("DB1", "9000000001", "Test A", config.AS_OF - timedelta(days=7, minutes=1),
                     "shipped", "Ekart", "EK1", "560034", "Beans 250g x1", 399)
    assert db.days_since_order(order, config.AS_OF) == 7


# The page

def test_page_draws_three_tabs_and_the_sidebar(app):
    assert [tab.label for tab in app.tabs] == ["Search", "Open tickets", "Flags"]
    sidebar = " ".join(md.value for md in app.sidebar.markdown)
    assert "**1,000** orders" in sidebar and "**28** open tickets" in sidebar
    assert "**Today, for this tool:** 26 Nov 2026, 18:00" in sidebar  # AS_OF, not the clock


@pytest.mark.parametrize("query", ["+91 98765-00011", "db10231", "DL883201"])
def test_search_shows_the_whole_history_newest_first(app, query):
    app.text_input(key="search").input(query).run()
    assert not app.exception
    assert app.subheader[0].value == "Asha R · 9876500011"
    assert list(frame(app, "Stuck")["Order"]) == ["DB10233", "DB10231"]


def test_search_with_no_match(app):
    app.text_input(key="search").input("DB99999").run()
    assert "No customer found" in app.info[0].value


def test_one_card_per_open_ticket_with_its_suggested_reply(app):
    assert len([ta for ta in app.text_area if ta.key.startswith("reply_")]) == 28
    assert app.text_area(key="reply_T501").value.startswith("Hi Asha,")
    assert "DB10233" in app.text_area(key="reply_T501").value
    assert "refund of ₹540" in app.text_area(key="reply_T502").value


def test_mark_as_sent_saves_the_edited_text(app, db_file):
    edited = "Hi Asha,\n\nYour order DB10233 ships tomorrow.\n\nThanks,\nDaily Brew Support"
    app.text_area(key="reply_T501").input(edited).run()
    app.button(key="send_T501").click().run()
    assert not app.exception
    assert app.text_area(key="sent_T501").value == edited  # the card now shows what was sent
    assert "reply_T501" not in {ta.key for ta in app.text_area}
    conn = db.connect(db_file)
    try:
        saved = db.sent_replies(conn)["T501"]
        assert (saved.text, saved.order_id) == (edited, "DB10233")
    finally:
        conn.close()


def test_flags_tab_tables(app, support_db):
    stuck = frame(app, "Days since order")
    assert len(stuck) == len(db.stuck_shipments(support_db, config.AS_OF))
    assert (stuck["Days since order"] >= 7).all()
    repeat = frame(app, "Open tickets")
    assert "9876500011" in set(repeat["Phone"])
    assert (repeat["Open tickets"] > 1).all()
