"""Realistic demo data, so a fresh BolKhata looks like a shop that has been running for a week.

On first launch (and on "Demo data reset karo") the app gets:
  - 12 customers with a week of udhaar, payments and cash sales
  - entries for today, so "aaj ka total" is not zero
  - 3 demo bank accounts (SBI, HDFC, Paytm) with UPI / QR / tap & pay payments
  - a restock list
The 3 starter customers keep their balances (Ramesh Sharma ₹900, Ramesh Verma ₹300,
Sunita Devi ₹450) so the demo script ("Sharma" -> kul baaki 1,140) still works.

Set DEMO_DATA=off for a real shop: it then starts with only the 3 starter customers.
"""
import json
import os
import random
import sqlite3
from datetime import datetime, timedelta

from .vocab import ITEM_PRICE, ITEM_UNIT

EXTRA_CUSTOMERS = [
    ("Mohan Das", "919000000004"),
    ("Anita Patel", "919000000005"),
    ("Suresh Nayak", "919000000006"),
    ("Fatima Khan", "919000000007"),
    ("Rajesh Kumar", "919000000008"),
    ("Priya Iyer", "919000000009"),
    ("Bikash Sahoo", "919000000010"),
    ("Lakshmi Reddy", "919000000011"),
    ("Arjun Bora", "919000000012"),
]
DEMO_ACCOUNTS = [("SBI", "kirana.demo@sbi"), ("HDFC", "kirana.demo@hdfcbank"),
                 ("Paytm", "kirana.demo@paytm")]
QTY = {"kg": [1, 2, 5], "litre": [1, 2], "packet": [1, 2, 3, 4], "piece": [6, 12]}
SPOKEN = {
    "udhaar": "{name} ji ka {what} {amt} rupaye udhaar likh lo",
    "payment": "{name} ji ne {amt} rupaye diye",
    "cash": "{what} {amt} rupaye cash",
}


def enabled() -> bool:
    return os.getenv("DEMO_DATA", "on").lower() != "off"


def _basket(rng: random.Random) -> tuple[list[dict], int]:
    items, total = [], 0
    for name in rng.sample(list(ITEM_PRICE), rng.randint(1, 3)):
        unit = ITEM_UNIT[name]
        qty = rng.choice(QTY.get(unit, [1, 2]))
        items.append({"name": name, "qty": qty, "unit": unit})
        total += qty * ITEM_PRICE[name]
    return items, total


def _what(items: list[dict]) -> str:
    return ", ".join(f"{i['qty']} {i['unit']} {i['name']}" for i in items)


def seed(conn: sqlite3.Connection, now: datetime) -> None:
    """Add a week of shop activity. Call right after the 3 starter customers are created."""
    if not enabled():
        return
    rng = random.Random(42)

    def at(days_ago: int, hour: int) -> str:
        t = now - timedelta(days=days_ago)
        t = t.replace(hour=hour, minute=rng.randint(0, 59), second=rng.randint(0, 59))
        return min(t, now - timedelta(minutes=rng.randint(5, 60))).isoformat()

    def txn(cid, ttype, items, amount, when, raw):
        cur = conn.execute(
            "INSERT INTO transactions (customer_id, type, items_json, amount_inr, raw_transcript, "
            "note, created_at) VALUES (?, ?, ?, ?, ?, NULL, ?)",
            (cid, ttype, json.dumps(items), amount, raw, when))
        return cur.lastrowid

    # customers
    ids = {}
    for name, phone in EXTRA_CUSTOMERS:
        cur = conn.execute("INSERT INTO customers (name, phone, balance_inr, created_at) "
                           "VALUES (?, ?, 0, ?)", (name, phone, (now - timedelta(days=8)).isoformat()))
        ids[name] = (cur.lastrowid, phone)

    # demo bank accounts (only if the shop hasn't configured real ones)
    accounts = [dict(r) for r in conn.execute("SELECT * FROM accounts")]
    if not accounts:
        for i, (label, upi) in enumerate(DEMO_ACCOUNTS):
            conn.execute("INSERT INTO accounts (label, bank, upi_id, is_default, created_at) "
                         "VALUES (?, ?, ?, ?, ?)", (label, label, upi, int(i == 0), now.isoformat()))
        accounts = [dict(r) for r in conn.execute("SELECT * FROM accounts")]

    # a week of activity: udhaar for regulars, some pay back by UPI, walk-in cash sales
    pay_n = 0
    for days_ago in range(6, -1, -1):
        for hour in (8, 9, 10, 18, 19, 20):
            if days_ago == 0 and hour > now.hour:
                continue
            # credit sale to a regular
            if rng.random() < 0.7:
                name = rng.choice(list(ids))
                items, amt = _basket(rng)
                txn(ids[name][0], "udhaar", items, amt, at(days_ago, hour),
                    SPOKEN["udhaar"].format(name=name.split()[0], what=_what(items), amt=amt))
            # walk-in cash / UPI sale
            for _ in range(rng.randint(1, 3)):
                items, amt = _basket(rng)
                txn(None, "cash", items, amt, at(days_ago, hour),
                    SPOKEN["cash"].format(what=_what(items), amt=amt))
            # a regular pays back by UPI / QR / tap & pay -> payment alert + khata entry
            if rng.random() < 0.45:
                name = rng.choice(list(ids))
                cid, phone = ids[name]
                due = conn.execute(
                    "SELECT COALESCE(SUM(CASE type WHEN 'udhaar' THEN amount_inr WHEN 'payment' "
                    "THEN -amount_inr ELSE 0 END), 0) FROM transactions WHERE customer_id = ?",
                    (cid,)).fetchone()[0]
                if due >= 50:
                    amt = int(min(due, rng.choice([100, 200, 300, 500])))
                    acc = rng.choice(accounts)
                    method = rng.choice(["upi", "qr", "tap"])
                    when = at(days_ago, hour)
                    tid = txn(cid, "payment", [], amt, when,
                              SPOKEN["payment"].format(name=name.split()[0], amt=amt))
                    conn.execute("UPDATE transactions SET note = ? WHERE id = ?",
                                 (f"{method.upper()} · {acc['label']}", tid))
                    pay_n += 1
                    conn.execute(
                        "INSERT INTO payments (account_id, account_label, amount_inr, method, "
                        "payer_name, payer_vpa, ref, source, customer_id, khata_txn_id, created_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (acc["id"], acc["label"], amt, method, name.upper(), f"{phone[-10:]}@ybl",
                         f"DEMO-REF-{pay_n:04d}", "demo", cid, tid, when))
            # walk-in UPI payments that are not khata (just shop income)
            if rng.random() < 0.5:
                acc = rng.choice(accounts)
                pay_n += 1
                conn.execute(
                    "INSERT INTO payments (account_id, account_label, amount_inr, method, payer_name, "
                    "payer_vpa, ref, source, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (acc["id"], acc["label"], rng.choice([20, 35, 60, 99, 150, 240]),
                     rng.choice(["upi", "qr", "tap"]), "Walk-in customer", "guest@okicici",
                     f"DEMO-REF-{pay_n:04d}", "demo", at(days_ago, hour)))

    # things that ran out
    for item, qty in (("Amul Doodh", "20 packet"), ("Cheeni", "10 kg"), ("Parle-G", "2 dozen")):
        conn.execute("INSERT INTO restock_items (item_name, quantity, status, created_at) "
                     "VALUES (?, ?, 'pending', ?)", (item, qty, at(0, min(now.hour, 9))))

    # balances = sum of each customer's entries
    conn.execute(
        "UPDATE customers SET balance_inr = (SELECT COALESCE(SUM(CASE type WHEN 'udhaar' THEN "
        "amount_inr WHEN 'payment' THEN -amount_inr ELSE 0 END), 0) FROM transactions "
        "WHERE transactions.customer_id = customers.id)")
    conn.commit()
