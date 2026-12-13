# Daily Brew take-home

## Part C · Would it stay fast at 1 lakh orders?

Yes. Every search ends in one query, and SQLite answers it from an index instead of reading the
table. This is `EXPLAIN QUERY PLAN` for that query, on the 1,000-order database (SQLite 3.45.3):

```text
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_phone = ? ORDER BY created_at DESC
SEARCH orders USING INDEX idx_orders_phone_created (customer_phone=?)
```

A search by order ID or AWB first finds the customer's phone, and each of those has its own index:

```text
SELECT customer_phone FROM orders WHERE order_id = ?   SEARCH orders USING INDEX sqlite_autoindex_orders_1 (order_id=?)
SELECT customer_phone FROM orders WHERE awb = ?        SEARCH orders USING INDEX idx_orders_awb (awb=?)
```

To print the three plans yourself:

```powershell
python -c "from support_tool import db; c = db.connect(); [print(r['detail']) for q in (db.ORDERS_BY_PHONE, *db.PHONE_BY.values()) for r in c.execute('EXPLAIN QUERY PLAN ' + q, ('x',))]"
```

Why it stays fast:

- An index works like the index at the back of a book: look the phone number up and jump to its
  rows, without reading the other 99,999.
- SQLite stores each index as a B-tree, a sorted tree that finds a key in about log₂ n steps:
  about 17 for 1 lakh rows, against 1 lakh rows read by a full scan.
- `idx_orders_phone_created` is on `(customer_phone, created_at)`, so a customer's orders sit side
  by side, already in date order. SQLite reads them backwards for `DESC`, which is why the plan has
  no `USE TEMP B-TREE FOR ORDER BY` line: there's no separate sort.
- `order_id` is the primary key (`sqlite_autoindex_orders_1`) and the AWB has its own index, so
  those searches cost one index lookup more.
- `tests/test_search.py` checks all three plans: each must name its index, with no `SCAN` and no
  `TEMP B-TREE`. A schema change that loses an index fails the tests.

I haven't timed a 1-lakh table. The query plan is the proof here; a timed benchmark is in the
"next" list.
