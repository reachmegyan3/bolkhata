"""Stock and billing: products, suppliers (with GSTIN), purchases (stock in) and sales bills.

Rules this module enforces:
- A sales bill gets its invoice number only when it is fully paid (or written to a customer's
  khata as udhaar). Unpaid bills never use up an invoice number, so numbers stay in sequence.
- Cash: the amount received must cover the total; the change is worked out. Short -> no bill.
- UPI / card: the bill waits until the payment alert for the exact amount arrives (or the biller
  confirms the card machine said "approved").
- Stock goes down when a bill is completed and up when a purchase is saved; every change is
  written to stock_moves so the stock can always be explained.
- Prices are MRP (GST included), as in Indian retail. GST is worked out back from the price and
  shown as CGST + SGST (intra-state).
"""
import io
import os
import re
from datetime import timedelta

from . import db

SHOP = os.getenv("SHOP_NAME", "BolKhata Kirana Store")

# ---------------------------------------------------------------- GSTIN
_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        v = _B36.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return _B36[(36 - total % 36) % 36]


def gstin_valid(gstin: str | None) -> bool:
    """Format + check digit, as on the GST portal (state code 01-38 also checked)."""
    if not gstin:
        return False
    g = gstin.strip().upper()
    if not _GSTIN_RE.match(g) or not 1 <= int(g[:2]) <= 38:
        return False
    return gstin_checksum(g[:14]) == g[14]


def find_gstin(text: str) -> str | None:
    """Pull a GSTIN out of speech or typed text, even when spoken with spaces
    ("two one A A B C S ..." usually arrives as "21 AABCS 1234 F 1 Z 5")."""
    up = text.upper()
    m = re.search(r"(GSTIN|GST\s*(NUMBER|NO|NUM|NAMBAR|NAMBER)?)", up)
    tail = up[m.end():] if m else up
    compact = re.sub(r"[^0-9A-Z]", "", tail)
    best = None
    for i in range(0, max(0, len(compact) - 14)):
        cand = compact[i:i + 15]
        if _GSTIN_RE.match(cand):
            if gstin_valid(cand):
                return cand
            best = best or cand
    return best


# ---------------------------------------------------------------- GST maths
def split_gst(amount: float, rate: float) -> tuple[float, float]:
    """Price includes GST -> (taxable value, GST)."""
    gst = round(amount * rate / (100 + rate), 2) if rate else 0.0
    return round(amount - gst, 2), gst


# ---------------------------------------------------------------- products & suppliers
def products(business_id: int | None = None, kind: str | None = None) -> list[dict]:
    q, args = "SELECT * FROM products WHERE 1=1", []
    if business_id:
        q, args = q + " AND business_id = ?", args + [business_id]
    if kind:
        q, args = q + " AND kind = ?", args + [kind]
    with db._lock:
        return [dict(r) for r in db._db().execute(q + " ORDER BY name", args)]


def product(pid: int) -> dict | None:
    with db._lock:
        r = db._db().execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        return dict(r) if r else None


def product_by_name(name: str) -> dict | None:
    """Exact name, then fuzzy (any word of the product name, any script)."""
    from .translit import name_score
    prods = products()
    for p in prods:
        if p["name"].lower() == name.lower():
            return p
    best, best_score = None, 0.0
    for p in prods:
        score = max((name_score(w, part) for w in name.split() for part in p["name"].split()),
                    default=0)
        if score > best_score:
            best, best_score = p, score
    return best if best_score >= 2 else None


def add_product(name: str, unit: str = "piece", price: float = 0, gst_rate: float = 0,
                hsn: str | None = None, stock: float = 0, reorder: float = 5,
                business_id: int = 1, category: str | None = None, kind: str = "goods",
                cost: float = 0, barcode: str | None = None) -> dict:
    with db._lock:
        if category:
            db._db().execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (category,))
        db._db().execute(
            "INSERT OR IGNORE INTO products (name, unit, price_inr, gst_rate, hsn, stock_qty, "
            "reorder_level, created_at, business_id, category, kind, cost_inr, barcode) "
            "VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)",
            (name.strip(), unit, price, gst_rate, hsn, reorder, db.now().isoformat(), business_id,
             category, kind, cost or 0, barcode))
        p = dict(db._db().execute("SELECT * FROM products WHERE name = ?", (name.strip(),)).fetchone())
        db._db().commit()
    if stock:
        move_stock(p["id"], stock, "adjust")
    return product(p["id"])


MOVE_REASONS = ("purchase", "sale", "return", "damage", "expired", "adjust", "transfer")


def move_stock(pid: int, change: float, reason: str, ref_id: int | None = None,
               note: str | None = None) -> None:
    """Every stock change is one row in stock_moves (the stock ledger); products.stock_qty
    is the running balance. Services (room nights, laundry) are not counted."""
    with db._lock:
        p = db._db().execute("SELECT kind, business_id, stock_qty FROM products WHERE id = ?",
                             (pid,)).fetchone()
        if not p or p["kind"] == "service":
            return
        bal = round(p["stock_qty"] + change, 3)
        db._db().execute("UPDATE products SET stock_qty = ? WHERE id = ?", (bal, pid))
        db._db().execute("INSERT INTO stock_moves (product_id, change_qty, reason, ref_id, created_at, "
                         "business_id, balance_after, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (pid, change, reason, ref_id, db.now().isoformat(), p["business_id"], bal, note))
        if change < 0:
            _consume_batches(pid, -change)
        db._db().commit()


def _consume_batches(pid: int, qty: float) -> None:
    """Sell the batch that expires first (FEFO), so old stock does not go to waste."""
    rows = db._db().execute(
        "SELECT id, qty_left FROM product_batches WHERE product_id = ? AND qty_left > 0 "
        "ORDER BY COALESCE(expiry_date, '9999'), id", (pid,)).fetchall()
    for r in rows:
        if qty <= 0:
            break
        take = min(qty, r["qty_left"])
        db._db().execute("UPDATE product_batches SET qty_left = qty_left - ? WHERE id = ?", (take, r["id"]))
        qty -= take


def low_stock(business_id: int | None = None) -> list[dict]:
    return [p for p in products(business_id, "goods") if p["stock_qty"] <= p["reorder_level"]]


def expiring(days: int = 30) -> list[dict]:
    """Batches still in stock that expire within `days` (already expired ones first)."""
    limit = (db.now() + timedelta(days=days)).date().isoformat()
    with db._lock:
        return [dict(r) for r in db._db().execute(
            "SELECT b.*, p.name, p.unit FROM product_batches b JOIN products p ON p.id = b.product_id "
            "WHERE b.qty_left > 0 AND b.expiry_date IS NOT NULL AND b.expiry_date <= ? "
            "ORDER BY b.expiry_date", (limit,))]


def stock_ledger(pid: int, limit: int = 50) -> list[dict]:
    with db._lock:
        return [dict(r) for r in db._db().execute(
            "SELECT * FROM stock_moves WHERE product_id = ? ORDER BY id DESC LIMIT ?", (pid, limit))]


def suppliers() -> list[dict]:
    with db._lock:
        rows = db._db().execute(
            "SELECT s.*, "
            "(SELECT COALESCE(SUM(total_inr), 0) FROM purchases WHERE supplier_id = s.id) AS billed_inr, "
            "(SELECT COALESCE(SUM(paid_inr), 0) FROM purchases WHERE supplier_id = s.id) "
            "+ (SELECT COALESCE(SUM(amount_inr), 0) FROM supplier_payments WHERE supplier_id = s.id) "
            "AS paid_inr FROM suppliers s ORDER BY s.name")
        out = [dict(r) for r in rows]
    for s in out:
        s["due_inr"] = round(s["billed_inr"] - s["paid_inr"], 2)
    return out


def supplier_by_name(name: str) -> dict | None:
    from .translit import name_score, tokenize
    best, best_score = None, 0.0
    for s in suppliers():
        score = sum(max((name_score(w, part) for w in tokenize(name)), default=0)
                    for part in s["name"].split())
        if score > best_score:
            best, best_score = s, score
    return best if best_score >= 2 else None


def pay_supplier(supplier_id: int, amount: float, mode: str | None = None,
                 note: str | None = None, purchase_id: int | None = None) -> dict:
    """Owner pays a supplier later (part or full). Returns the supplier with the new due."""
    with db._lock:
        db._db().execute("INSERT INTO supplier_payments (supplier_id, purchase_id, amount_inr, mode, "
                         "note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                         (supplier_id, purchase_id, float(amount), mode, note, db.now().isoformat()))
        db._db().commit()
    return next(s for s in suppliers() if s["id"] == supplier_id)


def get_or_create_supplier(name: str, gstin: str | None = None) -> dict:
    from .translit import name_score
    with db._lock:
        found = None
        for s in [dict(r) for r in db._db().execute("SELECT * FROM suppliers")]:
            if gstin and s["gstin"] == gstin:
                found = s
                break
            if sum(name_score(a, b) for a in name.split() for b in s["name"].split()) >= 3:
                found = s
                break
        if found:
            if gstin and not found["gstin"]:
                db._db().execute("UPDATE suppliers SET gstin = ?, gstin_valid = ? WHERE id = ?",
                                 (gstin, int(gstin_valid(gstin)), found["id"]))
                db._db().commit()
            return found
        cur = db._db().execute("INSERT INTO suppliers (name, gstin, gstin_valid, created_at, state_code) "
                               "VALUES (?, ?, ?, ?, ?)", (name.strip(), gstin, int(gstin_valid(gstin)),
                                                          db.now().isoformat(), gstin[:2] if gstin else None))
        db._db().commit()
        return dict(db._db().execute("SELECT * FROM suppliers WHERE id = ?", (cur.lastrowid,)).fetchone())


# ---------------------------------------------------------------- purchases (stock in)
def add_purchase(supplier_name: str, items: list[dict], total: float | None = None,
                 paid: float = 0, mode: str | None = None, invoice_no: str | None = None,
                 gstin: str | None = None, raw: str | None = None, business_id: int = 1,
                 invoice_date: str | None = None, due_date: str | None = None) -> dict:
    """items: [{"product": name, "qty": n, "cost": per-unit cost, "unit", "batch_no", "expiry_date"}]
    (cost, unit, batch and expiry are optional)."""
    sup = get_or_create_supplier(supplier_name, gstin)
    lines, computed, gst = [], 0.0, 0.0
    for it in items:
        p = product_by_name(it["product"]) or add_product(it["product"], it.get("unit") or "piece",
                                                          business_id=business_id)
        qty = float(it.get("qty") or 1)
        cost = it.get("cost")
        line_total = qty * float(cost) if cost else None
        if line_total:
            computed += line_total
            gst += split_gst(line_total, p["gst_rate"])[1]
        lines.append((p, qty, cost, it.get("batch_no"), it.get("expiry_date")))
    total = float(total) if total else round(computed, 2)
    if total and not gst:  # total known, no per-item costs: estimate GST from the items' rates
        rates = [ln[0]["gst_rate"] for ln in lines] or [0]
        gst = split_gst(total, sum(rates) / len(rates))[1]
    with db._lock:
        cur = db._db().execute(
            "INSERT INTO purchases (supplier_id, invoice_no, total_inr, gst_inr, paid_inr, "
            "payment_mode, raw_transcript, created_at, business_id, invoice_date, due_date) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (sup["id"], invoice_no, total, round(gst, 2), min(float(paid or 0), total or float(paid or 0)),
             mode, raw, db.now().isoformat(), business_id,
             invoice_date or db.now().date().isoformat(), due_date))
        pid = cur.lastrowid
        for p, qty, cost, batch, expiry in lines:
            db._db().execute("INSERT INTO purchase_items (purchase_id, product_id, qty, cost_inr, "
                             "batch_no, expiry_date, gst_rate) VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (pid, p["id"], qty, cost, batch, expiry, p["gst_rate"]))
            db._db().execute("INSERT INTO product_batches (product_id, purchase_id, batch_no, expiry_date, "
                             "qty_received, qty_left, cost_inr, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             (p["id"], pid, batch, expiry, qty, qty, cost, db.now().isoformat()))
            if cost:
                db._db().execute("UPDATE products SET cost_inr = ? WHERE id = ?", (cost, p["id"]))
        db._db().commit()
    for p, qty, *_ in lines:
        move_stock(p["id"], qty, "purchase", pid, f"from {sup['name']}")
    return purchase(pid)


def purchase(pid: int) -> dict:
    with db._lock:
        r = dict(db._db().execute(
            "SELECT p.*, s.name AS supplier_name, s.gstin, s.gstin_valid FROM purchases p "
            "JOIN suppliers s ON s.id = p.supplier_id WHERE p.id = ?", (pid,)).fetchone())
        r["items"] = [dict(x) for x in db._db().execute(
            "SELECT pi.*, pr.name, pr.unit FROM purchase_items pi JOIN products pr "
            "ON pr.id = pi.product_id WHERE purchase_id = ?", (pid,))]
    r["due_inr"] = round(r["total_inr"] - r["paid_inr"], 2)
    return r


def purchases_since(day_iso: str) -> list[dict]:
    with db._lock:
        ids = [r[0] for r in db._db().execute(
            "SELECT id FROM purchases WHERE substr(created_at, 1, 10) >= ? ORDER BY id DESC", (day_iso,))]
    return [purchase(i) for i in ids]


# ---------------------------------------------------------------- bills (sales)
def _recalc(bid: int) -> None:
    with db._lock:
        rows = db._db().execute("SELECT amount_inr, gst_rate FROM bill_items WHERE bill_id = ?",
                                (bid,)).fetchall()
        total = round(sum(r["amount_inr"] for r in rows), 2)
        gst = round(sum(split_gst(r["amount_inr"], r["gst_rate"])[1] for r in rows), 2)
        db._db().execute("UPDATE bills SET total_inr = ?, gst_inr = ?, subtotal_inr = ? WHERE id = ?",
                         (total, gst, round(total - gst, 2), bid))
        db._db().commit()


def bill(bid: int) -> dict | None:
    with db._lock:
        r = db._db().execute("SELECT b.*, c.name AS customer_name, c.phone AS customer_phone FROM bills b "
                             "LEFT JOIN customers c ON c.id = b.customer_id WHERE b.id = ?", (bid,)).fetchone()
        if not r:
            return None
        b = dict(r)
        b["items"] = [dict(x) for x in db._db().execute(
            "SELECT * FROM bill_items WHERE bill_id = ? ORDER BY id", (bid,))]
    b["due_inr"] = round(max(0.0, b["total_inr"] - b["paid_inr"]), 2)
    b["cgst_inr"] = b["sgst_inr"] = round(b["gst_inr"] / 2, 2)
    return b


def active_bill() -> dict | None:
    """The bill on the counter right now (being built or waiting for payment)."""
    with db._lock:
        r = db._db().execute("SELECT id FROM bills WHERE status IN ('open', 'awaiting_payment') "
                             "ORDER BY id DESC LIMIT 1").fetchone()  # counter or hotel checkout
    return bill(r[0]) if r else None


def new_bill(raw: str | None = None, business_id: int = 1, stay_id: int | None = None) -> dict:
    old = active_bill()
    if old:
        cancel_bill(old["id"])
    with db._lock:
        cur = db._db().execute("INSERT INTO bills (status, raw_transcript, created_at, business_id, stay_id) "
                               "VALUES ('open', ?, ?, ?, ?)", (raw, db.now().isoformat(), business_id, stay_id))
        db._db().commit()
    return bill(cur.lastrowid)


def add_to_bill(bid: int, product_id: int, qty: float) -> list[str]:
    """Add an item. Returns warnings (e.g. not enough stock)."""
    p = product(product_id)
    warnings = []
    with db._lock:
        existing = db._db().execute("SELECT id, qty FROM bill_items WHERE bill_id = ? AND product_id = ?",
                                    (bid, product_id)).fetchone()
        new_qty = (existing["qty"] if existing else 0) + qty
        if p["kind"] != "service" and new_qty > p["stock_qty"]:
            warnings.append(p["name"])
        amount = round(new_qty * p["price_inr"], 2)
        if existing:
            db._db().execute("UPDATE bill_items SET qty = ?, amount_inr = ? WHERE id = ?",
                             (new_qty, amount, existing["id"]))
        else:
            db._db().execute(
                "INSERT INTO bill_items (bill_id, product_id, name, qty, unit, rate_inr, gst_rate, "
                "amount_inr) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (bid, product_id, p["name"], qty, p["unit"], p["price_inr"], p["gst_rate"], amount))
        db._db().commit()
    _recalc(bid)
    return warnings


def remove_from_bill(bid: int, item_id: int) -> None:
    with db._lock:
        db._db().execute("DELETE FROM bill_items WHERE id = ? AND bill_id = ?", (item_id, bid))
        db._db().commit()
    _recalc(bid)


def set_mode(bid: int, mode: str) -> dict:
    with db._lock:
        db._db().execute("UPDATE bills SET payment_mode = ?, status = 'awaiting_payment' WHERE id = ? "
                         "AND status IN ('open', 'awaiting_payment')", (mode, bid))
        db._db().commit()
    return bill(bid)


def _next_bill_no() -> str:
    year = db.now().year
    with db._lock:
        n = db._db().execute("SELECT COUNT(*) FROM bills WHERE bill_no LIKE ?",
                             (f"BK-{year}-%",)).fetchone()[0]
    return f"BK-{year}-{n + 1:04d}"


def receive(bid: int, amount: float, payment_id: int | None = None) -> dict:
    """Money received for a bill. The bill is completed only when the full amount is in."""
    with db._lock:
        b = bill(bid)
        if not b or b["status"] not in ("open", "awaiting_payment"):
            return b
        paid = round(b["paid_inr"] + float(amount), 2)
        change = round(max(0.0, paid - b["total_inr"]), 2) if b["payment_mode"] == "cash" else 0.0
        db._db().execute("UPDATE bills SET paid_inr = ?, change_inr = ?, payment_id = COALESCE(?, payment_id) "
                         "WHERE id = ?", (paid, change, payment_id, bid))
        db._db().commit()
        if paid + 0.001 >= b["total_inr"] and b["total_inr"] > 0:
            return _complete(bid, "paid")
    return bill(bid)


def to_khata(bid: int, customer: dict) -> dict:
    """Udhaar bill: completed, and the amount goes to the customer's khata."""
    with db._lock:
        db._db().execute("UPDATE bills SET customer_id = ?, payment_mode = 'udhaar' WHERE id = ?",
                         (customer["id"], bid))
        db._db().commit()
    return _complete(bid, "udhaar")


def _complete(bid: int, status: str) -> dict:
    b = bill(bid)
    if not b["items"]:
        return b
    with db._lock:
        no = _next_bill_no()
        db._db().execute("UPDATE bills SET status = ?, bill_no = ?, paid_at = ? WHERE id = ?",
                         (status, no, db.now().isoformat(), bid))
        db._db().commit()
    if not b.get("stay_id"):          # hotel minibar items left stock when they were served
        for it in b["items"]:
            move_stock(it["product_id"], -it["qty"], "sale", bid, f"bill {no}")
    items = [{"name": i["name"], "qty": i["qty"], "unit": i["unit"]} for i in b["items"]]
    if status == "udhaar":
        db.add_transaction(b["customer_id"], "udhaar", items, b["total_inr"], b["raw_transcript"],
                           f"Bill {no}")
    else:
        db.add_transaction(b["customer_id"], "cash", items, b["total_inr"], b["raw_transcript"],
                           f"Bill {no} · {(b['payment_mode'] or '').upper()}")
    if b.get("stay_id"):
        from .hotel import on_bill_complete
        on_bill_complete(b)
    try:
        from .payments import autosave
        autosave()
    except Exception:
        pass
    return bill(bid)


def cancel_bill(bid: int) -> None:
    with db._lock:
        db._db().execute("UPDATE bills SET status = 'cancelled' WHERE id = ? AND status IN "
                         "('open', 'awaiting_payment')", (bid,))
        db._db().commit()


def match_payment_to_bill(payment: dict) -> dict | None:
    """A UPI / card payment alert for exactly the amount of the bill waiting on the counter
    completes that bill. Returns the completed bill."""
    b = active_bill()
    if not b or b["status"] != "awaiting_payment" or b["payment_mode"] not in ("upi", "card"):
        return None
    if abs(b["due_inr"] - payment["amount_inr"]) > 0.5:
        return None
    with db._lock:
        db._db().execute("UPDATE payments SET bill_id = ? WHERE id = ?", (b["id"], payment["id"]))
        db._db().commit()
    return receive(b["id"], payment["amount_inr"], payment["id"])


def bills_since(day_iso: str, include_open: bool = False) -> list[dict]:
    statuses = "('paid', 'udhaar', 'open', 'awaiting_payment')" if include_open else "('paid', 'udhaar')"
    with db._lock:
        ids = [r[0] for r in db._db().execute(
            f"SELECT id FROM bills WHERE status IN {statuses} AND substr(COALESCE(paid_at, created_at), 1, 10) >= ? "
            "ORDER BY id DESC", (day_iso,))]
    return [bill(i) for i in ids]


# ---------------------------------------------------------------- receipt PDF (80 mm)
def bill_pdf(bid: int) -> bytes:
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    b = bill(bid)
    lines = 16 + 2 * len(b["items"])
    width, height = 80 * mm, (40 + lines * 5) * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    y = height - 8 * mm

    def ascii_(s):
        return (str(s) if s is not None else "").replace("₹", "Rs.").encode("ascii", "ignore").decode()

    def row(left, right="", bold=False, size=8):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(4 * mm, y, ascii_(left))
        if right:
            c.drawRightString(width - 4 * mm, y, ascii_(right))
        y -= 4.5 * mm

    def rule():
        nonlocal y
        c.line(4 * mm, y + 2 * mm, width - 4 * mm, y + 2 * mm)
        y -= 1.5 * mm

    with db._lock:
        biz = db._db().execute("SELECT name, city, gstin FROM businesses WHERE id = ?",
                               (b.get("business_id") or 1,)).fetchone()
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(width / 2, y, ascii_(biz["name"] if biz else SHOP))
    y -= 5 * mm
    if biz and biz["city"]:
        c.setFont("Helvetica", 7)
        c.drawCentredString(width / 2, y, ascii_(biz["city"]))
        y -= 4 * mm
    shop_gstin = (biz["gstin"] if biz and biz["gstin"] else "") or os.getenv("SHOP_GSTIN", "")
    if shop_gstin:
        c.setFont("Helvetica", 7)
        c.drawCentredString(width / 2, y, f"GSTIN: {shop_gstin}")
        y -= 4 * mm
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(width / 2, y, "TAX INVOICE" if b["status"] == "paid" else "UDHAAR BILL")
    y -= 6 * mm
    row(f"Bill: {b['bill_no'] or '-'}", (b["paid_at"] or b["created_at"])[:16].replace("T", " "))
    if b["customer_name"]:
        row(f"Customer: {b['customer_name']}")
    rule()
    row("Item", "Amount", bold=True)
    for it in b["items"]:
        row(f"{it['name']}  ({it['qty']:g} {it['unit'] or ''} x Rs.{it['rate_inr']:g})", f"{it['amount_inr']:.2f}")
        row(f"   HSN/GST {it['gst_rate']:g}%", size=6)
    rule()
    row("Taxable value", f"{b['subtotal_inr']:.2f}")
    row("CGST", f"{b['cgst_inr']:.2f}")
    row("SGST", f"{b['sgst_inr']:.2f}")
    row("TOTAL", f"Rs. {b['total_inr']:.2f}", bold=True, size=10)
    rule()
    mode = {"cash": "Cash", "upi": "UPI", "card": "Card", "udhaar": "Udhaar (khata)"}.get(b["payment_mode"], "-")
    paid = b["paid_inr"]
    if b.get("stay_id"):
        with db._lock:
            st = db._db().execute("SELECT advance_inr, advance_mode FROM stays WHERE id = ?",
                                  (b["stay_id"],)).fetchone()
        if st and st["advance_inr"]:
            adv_mode = {"cash": "Cash", "upi": "UPI", "card": "Card"}.get(st["advance_mode"], "")
            row(f"Advance at check-in {adv_mode}".strip(), f"{st['advance_inr']:.2f}")
            paid -= st["advance_inr"]
    if b["payment_mode"] != "advance" and (paid > 0.004 or b["status"] != "paid"):
        row(f"Paid by: {mode}", f"{paid:.2f}" if b["status"] == "paid" else "")
    if b["change_inr"]:
        row("Change returned", f"{b['change_inr']:.2f}")
    y -= 2 * mm
    c.setFont("Helvetica", 7)
    c.drawCentredString(width / 2, y, "Dhanyavaad! Made with BolKhata (voice billing)")
    c.showPage()
    c.save()
    return buf.getvalue()


def stock_value() -> float:
    """Stock on hand at cost price (falls back to selling price when cost is unknown)."""
    return round(sum(max(p["stock_qty"], 0) * (p["cost_inr"] or p["price_inr"])
                     for p in products(kind="goods")), 2)


def summary_json() -> dict:
    return {"products": products(), "low_stock": [p["name"] for p in low_stock()],
            "active_bill": active_bill(), "stock_value_inr": stock_value(),
            "suppliers": suppliers(), "expiring": expiring(30)}


