"""SQLite ledger: customers, transactions, restock_items (schema from the Round 1 prompt).

Balances are always recomputed from transactions, so a correction or undo can
never leave the khata out of sync.
"""
import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import demo

TZ = ZoneInfo(os.getenv("TZ_NAME", "Asia/Kolkata"))
_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT,
    balance_inr INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER REFERENCES customers(id),
    type TEXT NOT NULL CHECK (type IN ('udhaar', 'cash', 'payment')),
    items_json TEXT NOT NULL DEFAULT '[]',
    amount_inr INTEGER NOT NULL,
    raw_transcript TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,              -- what BolKhata says: "SBI", "HDFC current"
    bank TEXT,
    upi_id TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER REFERENCES accounts(id),
    account_label TEXT NOT NULL,
    amount_inr INTEGER NOT NULL,
    method TEXT NOT NULL DEFAULT 'upi',   -- upi, qr, tap, card
    payer_name TEXT,
    payer_vpa TEXT,
    ref TEXT UNIQUE,                       -- bank/PSP reference, stops double counting
    source TEXT NOT NULL DEFAULT 'webhook',
    customer_id INTEGER REFERENCES customers(id),
    khata_txn_id INTEGER REFERENCES transactions(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    unit TEXT NOT NULL DEFAULT 'piece',
    price_inr REAL NOT NULL DEFAULT 0,        -- selling price (MRP, GST included)
    gst_rate REAL NOT NULL DEFAULT 0,         -- percent: 0, 5, 12, 18, 28
    hsn TEXT,
    stock_qty REAL NOT NULL DEFAULT 0,
    reorder_level REAL NOT NULL DEFAULT 5,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    gstin TEXT,
    gstin_valid INTEGER NOT NULL DEFAULT 0,
    phone TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER REFERENCES suppliers(id),
    invoice_no TEXT,
    total_inr REAL NOT NULL DEFAULT 0,
    gst_inr REAL NOT NULL DEFAULT 0,
    paid_inr REAL NOT NULL DEFAULT 0,
    payment_mode TEXT,
    raw_transcript TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    purchase_id INTEGER NOT NULL REFERENCES purchases(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty REAL NOT NULL,
    cost_inr REAL
);
CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_no TEXT UNIQUE,                       -- given only when fully paid (or written to khata)
    status TEXT NOT NULL DEFAULT 'open',       -- open, awaiting_payment, paid, udhaar, cancelled
    customer_id INTEGER REFERENCES customers(id),
    payment_mode TEXT,                         -- cash, upi, card, udhaar
    subtotal_inr REAL NOT NULL DEFAULT 0,      -- taxable value
    gst_inr REAL NOT NULL DEFAULT 0,
    total_inr REAL NOT NULL DEFAULT 0,
    paid_inr REAL NOT NULL DEFAULT 0,
    change_inr REAL NOT NULL DEFAULT 0,
    payment_id INTEGER REFERENCES payments(id),
    raw_transcript TEXT,
    created_at TEXT NOT NULL,
    paid_at TEXT
);
CREATE TABLE IF NOT EXISTS bill_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bill_id INTEGER NOT NULL REFERENCES bills(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    name TEXT NOT NULL,
    qty REAL NOT NULL,
    unit TEXT,
    rate_inr REAL NOT NULL,
    gst_rate REAL NOT NULL DEFAULT 0,
    amount_inr REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    change_qty REAL NOT NULL,
    reason TEXT NOT NULL,                      -- purchase, sale, adjust
    ref_id INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,                 -- "Gupta Kirana", "Sea View Hotel"
    kind TEXT NOT NULL DEFAULT 'kirana',       -- kirana, hotel, bar, store, pharmacy, restaurant
    city TEXT,
    gstin TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE                  -- Grocery, Dairy, Medicines, Beverages, Room, Service
);
CREATE TABLE IF NOT EXISTS product_batches (   -- expiry matters for medicines, dairy, packaged food
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    purchase_id INTEGER REFERENCES purchases(id),
    batch_no TEXT,
    expiry_date TEXT,                          -- YYYY-MM-DD
    qty_received REAL NOT NULL,
    qty_left REAL NOT NULL,
    cost_inr REAL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supplier_payments ( -- money the owner pays suppliers after delivery
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    purchase_id INTEGER REFERENCES purchases(id),
    amount_inr REAL NOT NULL,
    mode TEXT,                                 -- cash, upi, neft, cheque
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id),
    number TEXT NOT NULL,                      -- "101"
    room_type TEXT NOT NULL,                   -- Standard, Deluxe, Suite
    product_id INTEGER REFERENCES products(id),-- the room-night tariff (price + GST rate)
    status TEXT NOT NULL DEFAULT 'free',       -- free, occupied, cleaning
    UNIQUE (business_id, number)
);
CREATE TABLE IF NOT EXISTS stays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    guest_name TEXT NOT NULL,
    guest_phone TEXT,
    guests INTEGER NOT NULL DEFAULT 1,
    checkin_at TEXT NOT NULL,
    nights INTEGER NOT NULL DEFAULT 1,
    rate_inr REAL NOT NULL,                    -- per night, GST included
    advance_inr REAL NOT NULL DEFAULT 0,
    advance_mode TEXT,
    checkout_at TEXT,
    bill_id INTEGER REFERENCES bills(id),      -- final bill, made at checkout
    status TEXT NOT NULL DEFAULT 'in'          -- in, out, cancelled
);
CREATE TABLE IF NOT EXISTS stay_services (     -- room service, laundry, minibar, spa during the stay
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stay_id INTEGER NOT NULL REFERENCES stays(id),
    product_id INTEGER REFERENCES products(id),
    name TEXT NOT NULL,
    qty REAL NOT NULL DEFAULT 1,
    rate_inr REAL NOT NULL,
    gst_rate REAL NOT NULL DEFAULT 0,
    amount_inr REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_txn_created ON transactions(created_at);
CREATE INDEX IF NOT EXISTS idx_bills_status ON bills(status, created_at);
CREATE INDEX IF NOT EXISTS idx_moves_product ON stock_moves(product_id, created_at);
CREATE INDEX IF NOT EXISTS idx_stays_status ON stays(business_id, status);
CREATE TABLE IF NOT EXISTS restock_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name TEXT NOT NULL,
    quantity TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);
"""

SEED_CUSTOMERS = [
    # name, phone (dummy numbers), opening udhaar
    ("Ramesh Sharma", "919000000001", 900),
    ("Ramesh Verma", "919000000002", 300),
    ("Sunita Devi", "919000000003", 450),
]


def now() -> datetime:
    return datetime.now(TZ)


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        # On Vercel only /tmp is writable (and it is wiped when the server sleeps)
        path = os.getenv("DB_PATH") or ("/tmp/bolkhata.db" if os.getenv("VERCEL") else "bolkhata.db")
        if os.path.dirname(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
        _conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
        _conn.row_factory = sqlite3.Row
        # many payments at once (several QR codes, several server workers): WAL lets reads
        # continue during writes, busy_timeout makes writers wait instead of failing
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA busy_timeout=30000")
        _conn.execute("PRAGMA synchronous=NORMAL")
        _conn.executescript(SCHEMA)
        _migrate(_conn)
        # several server processes may start together: take the write lock before seeding
        # so the sample data is created exactly once
        _conn.execute("BEGIN IMMEDIATE")
        if _conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0:
            _seed_accounts(_conn)
        if _conn.execute("SELECT COUNT(*) FROM businesses").fetchone()[0] == 0:
            _seed_businesses(_conn)
        if _conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            _seed_products(_conn)
        if _conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 0:
            _seed(_conn)
            demo.seed(_conn, now())       # a week of realistic shop activity (DEMO_DATA=off to skip)
            _conn.commit()
            from . import demo_business
            demo_business.seed(now())     # suppliers, stock, bills, and a hotel (same switch)
        _conn.commit()
    return _conn


# columns added after the first release: older databases get them on start-up
MIGRATIONS = {
    "payments": {"bill_id": "INTEGER REFERENCES bills(id)"},
    "products": {"business_id": "INTEGER NOT NULL DEFAULT 1", "category": "TEXT",
                 "kind": "TEXT NOT NULL DEFAULT 'goods'",   # goods (stock counted) or service
                 "barcode": "TEXT", "cost_inr": "REAL NOT NULL DEFAULT 0"},
    "suppliers": {"address": "TEXT", "state_code": "TEXT"},
    "purchases": {"business_id": "INTEGER NOT NULL DEFAULT 1", "invoice_date": "TEXT",
                  "due_date": "TEXT"},
    "purchase_items": {"batch_no": "TEXT", "expiry_date": "TEXT", "gst_rate": "REAL"},
    "bills": {"business_id": "INTEGER NOT NULL DEFAULT 1", "stay_id": "INTEGER REFERENCES stays(id)"},
    "stock_moves": {"business_id": "INTEGER NOT NULL DEFAULT 1", "balance_after": "REAL",
                    "note": "TEXT"},
}


def _migrate(conn: sqlite3.Connection) -> None:
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, ddl in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _seed(conn: sqlite3.Connection) -> None:
    opened = (now() - timedelta(days=3)).isoformat()
    for name, phone, opening in SEED_CUSTOMERS:
        cur = conn.execute("INSERT INTO customers (name, phone, balance_inr, created_at) "
                           "VALUES (?, ?, ?, ?)", (name, phone, opening, opened))
        conn.execute("INSERT INTO transactions (customer_id, type, items_json, amount_inr, "
                     "raw_transcript, note, created_at) VALUES (?, 'udhaar', '[]', ?, NULL, "
                     "'opening balance', ?)", (cur.lastrowid, opening, opened))
    conn.commit()


# GST rates and HSN codes for the starter catalog. Check with your CA before real use.
GST_HSN = {"Aata": (5, "1101"), "Chawal": (5, "1006"), "Dal": (5, "0713"), "Tel": (5, "1514"),
           "Cheeni": (5, "1701"), "Amul Doodh": (0, "0401"), "Parle-G": (18, "1905"),
           "Namak": (0, "2501"), "Sabun": (18, "3401"), "Chai Patti": (5, "0902"),
           "Ande": (0, "0407"), "Maggi": (12, "1902")}
START_STOCK = {"kg": 40, "litre": 20, "packet": 30, "piece": 60}


CATEGORY = {"Aata": "Grocery", "Chawal": "Grocery", "Dal": "Grocery", "Tel": "Grocery",
            "Cheeni": "Grocery", "Namak": "Grocery", "Amul Doodh": "Dairy", "Ande": "Dairy",
            "Parle-G": "Packaged food", "Maggi": "Packaged food", "Chai Patti": "Beverages",
            "Sabun": "Personal care"}


def _seed_businesses(conn: sqlite3.Connection) -> None:
    """Business 1 is the shop this app was set up for. Demo data adds a hotel."""
    conn.execute("INSERT INTO businesses (name, kind, city, gstin, created_at) VALUES (?, ?, ?, ?, ?)",
                 (os.getenv("SHOP_NAME", "BolKhata Kirana Store"), "kirana", os.getenv("SHOP_CITY"),
                  os.getenv("SHOP_GSTIN") or None, now().isoformat()))
    conn.commit()


def _seed_products(conn: sqlite3.Connection) -> None:
    from .vocab import CATALOG
    for name, _aliases, unit, price in CATALOG:
        gst, hsn = GST_HSN.get(name, (0, None))
        cat = CATEGORY.get(name, "Grocery")
        conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (cat,))
        conn.execute("INSERT OR IGNORE INTO products (name, unit, price_inr, gst_rate, hsn, stock_qty, "
                     "reorder_level, created_at, business_id, category, cost_inr) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                     (name, unit, price, gst, hsn, START_STOCK.get(unit, 20), 5, now().isoformat(),
                      cat, round(price * 0.85, 2)))
    conn.commit()


def _seed_accounts(conn: sqlite3.Connection) -> None:
    """Bank accounts from env: SHOP_UPI_ACCOUNTS="SBI=shop@sbi,HDFC=shop@hdfcbank",
    or a single SHOP_UPI_ID. The first one is the default QR."""
    raw = os.getenv("SHOP_UPI_ACCOUNTS", "").strip()
    pairs = [p.split("=", 1) for p in raw.split(",") if "=" in p]
    if not pairs and os.getenv("SHOP_UPI_ID", "").strip():
        pairs = [["UPI", os.getenv("SHOP_UPI_ID").strip()]]
    for i, (label, upi) in enumerate(pairs):
        conn.execute("INSERT INTO accounts (label, bank, upi_id, is_default, created_at) "
                     "VALUES (?, ?, ?, ?, ?)", (label.strip(), label.strip(), upi.strip(),
                                                int(i == 0), now().isoformat()))
    conn.commit()


def reset() -> None:
    with _lock:
        conn = _db()
        conn.executescript("DELETE FROM stay_services; DELETE FROM stays; DELETE FROM rooms; "
                           "DELETE FROM supplier_payments; DELETE FROM product_batches; "
                           "DELETE FROM categories; DELETE FROM businesses; "
                           "DELETE FROM stock_moves; DELETE FROM bill_items; DELETE FROM bills; "
                           "DELETE FROM purchase_items; DELETE FROM purchases; "
                           "DELETE FROM suppliers; DELETE FROM payments; DELETE FROM transactions; "
                           "DELETE FROM restock_items; DELETE FROM customers; DELETE FROM products; "
                           "DELETE FROM accounts; DELETE FROM sqlite_sequence;")
        _seed_accounts(conn)
        _seed_businesses(conn)
        _seed_products(conn)
        _seed(conn)
        demo.seed(conn, now())
        conn.commit()
        from . import demo_business
        demo_business.seed(now())
        conn.commit()


def customers() -> list[dict]:
    with _lock:
        return [dict(r) for r in _db().execute("SELECT * FROM customers ORDER BY name")]


def customer(cid: int) -> dict | None:
    with _lock:
        r = _db().execute("SELECT * FROM customers WHERE id = ?", (cid,)).fetchone()
        return dict(r) if r else None


def add_customer(name: str, phone: str | None = None) -> dict:
    with _lock:
        cur = _db().execute("INSERT INTO customers (name, phone, balance_inr, created_at) "
                            "VALUES (?, ?, 0, ?)", (name, phone, now().isoformat()))
        _db().commit()
        return customer(cur.lastrowid)


def set_phone(cid: int, phone: str | None) -> None:
    with _lock:
        _db().execute("UPDATE customers SET phone = ? WHERE id = ?", (phone, cid))
        _db().commit()


def _recompute(cid: int | None) -> None:
    if cid is None:
        return
    bal = _db().execute(
        "SELECT COALESCE(SUM(CASE type WHEN 'udhaar' THEN amount_inr "
        "WHEN 'payment' THEN -amount_inr ELSE 0 END), 0) FROM transactions WHERE customer_id = ?",
        (cid,)).fetchone()[0]
    _db().execute("UPDATE customers SET balance_inr = ? WHERE id = ?", (bal, cid))


def add_transaction(customer_id, ttype, items, amount, raw, note=None) -> dict:
    with _lock:
        cur = _db().execute(
            "INSERT INTO transactions (customer_id, type, items_json, amount_inr, raw_transcript, "
            "note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (customer_id, ttype, json.dumps(items, ensure_ascii=False), int(round(amount)), raw,
             note, now().isoformat()))
        _recompute(customer_id)
        _db().commit()
        return transaction(cur.lastrowid)


def transaction(tid: int) -> dict | None:
    with _lock:
        r = _db().execute("SELECT * FROM transactions WHERE id = ?", (tid,)).fetchone()
        return dict(r) if r else None


def latest_transaction() -> dict | None:
    """Most recent entry made today by voice (opening balances can't be undone)."""
    with _lock:
        r = _db().execute("SELECT * FROM transactions WHERE COALESCE(note, '') != 'opening balance' "
                          "ORDER BY id DESC LIMIT 1").fetchone()
        return dict(r) if r else None


def update_amount(tid: int, amount: float, note: str) -> dict:
    with _lock:
        _db().execute("UPDATE transactions SET amount_inr = ?, note = ? WHERE id = ?",
                      (int(round(amount)), note, tid))
        t = transaction(tid)
        _recompute(t["customer_id"])
        _db().commit()
        return t


def delete_transaction(tid: int) -> dict | None:
    with _lock:
        t = transaction(tid)
        if t:
            _db().execute("DELETE FROM transactions WHERE id = ?", (tid,))
            _recompute(t["customer_id"])
            _db().commit()
        return t


def add_restock(item_name: str, quantity: str | None = None) -> dict:
    with _lock:
        r = _db().execute("SELECT * FROM restock_items WHERE item_name = ? AND status = 'pending'",
                          (item_name,)).fetchone()
        if r:
            return dict(r)
        cur = _db().execute("INSERT INTO restock_items (item_name, quantity, status, created_at) "
                            "VALUES (?, ?, 'pending', ?)", (item_name, quantity, now().isoformat()))
        _db().commit()
        return dict(_db().execute("SELECT * FROM restock_items WHERE id = ?",
                                  (cur.lastrowid,)).fetchone())


def set_restock_status(rid: int, status: str) -> None:
    with _lock:
        _db().execute("UPDATE restock_items SET status = ? WHERE id = ?", (status, rid))
        _db().commit()


def today_summary() -> dict:
    today = now().date().isoformat()
    with _lock:
        rows = _db().execute(
            "SELECT type, COALESCE(SUM(amount_inr), 0) AS total, COUNT(*) AS n FROM transactions "
            "WHERE substr(created_at, 1, 10) = ? AND COALESCE(note, '') != 'opening balance' "
            "GROUP BY type", (today,)).fetchall()
    s = {"cash": 0, "udhaar": 0, "payment": 0, "entries": 0}
    for r in rows:
        s[r["type"]] = r["total"]
        s["entries"] += r["n"]
    s["total_baaki"] = sum(c["balance_inr"] for c in customers())
    return s


def state() -> dict:
    with _lock:
        txns = [dict(r) for r in _db().execute(
            "SELECT t.*, c.name AS customer_name, c.phone AS customer_phone FROM transactions t "
            "LEFT JOIN customers c ON c.id = t.customer_id ORDER BY t.id DESC LIMIT 40")]
        restock = [dict(r) for r in _db().execute(
            "SELECT * FROM restock_items ORDER BY status = 'done', id DESC")]
    for t in txns:
        t["items"] = json.loads(t.pop("items_json") or "[]")
    return {"summary": today_summary(), "customers": customers(), "transactions": txns,
            "restock": restock}


# ---------------------------------------------------------------- bank accounts + payments
def accounts() -> list[dict]:
    with _lock:
        return [dict(r) for r in _db().execute("SELECT * FROM accounts ORDER BY is_default DESC, id")]


def add_account(label: str, bank: str | None, upi_id: str) -> dict:
    with _lock:
        first = _db().execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0
        cur = _db().execute("INSERT INTO accounts (label, bank, upi_id, is_default, created_at) "
                            "VALUES (?, ?, ?, ?, ?)", (label, bank, upi_id, int(first),
                                                       now().isoformat()))
        _db().commit()
        return dict(_db().execute("SELECT * FROM accounts WHERE id = ?", (cur.lastrowid,)).fetchone())


def delete_account(aid: int) -> None:
    with _lock:
        _db().execute("DELETE FROM accounts WHERE id = ?", (aid,))
        if not _db().execute("SELECT COUNT(*) FROM accounts WHERE is_default = 1").fetchone()[0]:
            _db().execute("UPDATE accounts SET is_default = 1 WHERE id = "
                          "(SELECT MIN(id) FROM accounts)")
        _db().commit()


def default_account() -> dict | None:
    acc = accounts()
    return acc[0] if acc else None


def add_payment(amount: int, account_label: str, account_id: int | None, method: str,
                payer_name: str | None, payer_vpa: str | None, ref: str | None,
                source: str, customer_id: int | None) -> dict | None:
    """Store an incoming payment. Returns None if this bank reference was already stored."""
    with _lock:
        # INSERT OR IGNORE + UNIQUE(ref): even if two server processes get the same bank alert
        # at the same moment, the database keeps exactly one copy
        cur = _db().execute(
            "INSERT OR IGNORE INTO payments (account_id, account_label, amount_inr, method, "
            "payer_name, payer_vpa, ref, source, customer_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (account_id, account_label, int(round(amount)), method, payer_name, payer_vpa, ref,
             source, customer_id, now().isoformat()))
        _db().commit()
        if cur.rowcount == 0:
            return None
        return payment(cur.lastrowid)


def payment(pid: int) -> dict | None:
    with _lock:
        r = _db().execute("SELECT p.*, c.name AS customer_name FROM payments p LEFT JOIN customers c "
                          "ON c.id = p.customer_id WHERE p.id = ?", (pid,)).fetchone()
        return dict(r) if r else None


def payments_after(pid: int) -> list[dict]:
    with _lock:
        return [dict(r) for r in _db().execute(
            "SELECT p.*, c.name AS customer_name FROM payments p LEFT JOIN customers c "
            "ON c.id = p.customer_id WHERE p.id > ? ORDER BY p.id", (pid,))]


def payments_since(day_iso: str) -> list[dict]:
    with _lock:
        return [dict(r) for r in _db().execute(
            "SELECT p.*, c.name AS customer_name FROM payments p LEFT JOIN customers c "
            "ON c.id = p.customer_id WHERE substr(p.created_at, 1, 10) >= ? ORDER BY p.id DESC",
            (day_iso,))]


def last_payment_id() -> int:
    with _lock:
        return _db().execute("SELECT COALESCE(MAX(id), 0) FROM payments").fetchone()[0]


def link_payment(pid: int, txn_id: int) -> None:
    with _lock:
        _db().execute("UPDATE payments SET khata_txn_id = ? WHERE id = ?", (txn_id, pid))
        _db().commit()
