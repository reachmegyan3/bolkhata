"""Incoming payments: UPI, QR scan, tap & pay (NFC soundbox), card.

The shop's payment provider (PhonePe for Business, Paytm, Razorpay, Cashfree, a bank's
merchant API...) calls our webhook every time money lands in one of the shop's accounts.
BolKhata then
  1. stores it (once: the bank reference stops double counting),
  2. announces it in the language of the day ("SBI mein 500 rupaye aaye"),
  3. recognises the customer from the payer's UPI ID or name and offers to mark the khata
     as paid,
  4. keeps this month's Excel file up to date on disk without anyone touching anything.
"""
import hashlib
import hmac
import logging
import math
import os
import random
import re
import threading
from pathlib import Path

from . import db, reports

log = logging.getLogger("bolkhata.payments")

METHODS = {"upi", "qr", "tap", "card", "netbanking"}
MAX_AMOUNT = int(os.getenv("MAX_PAYMENT_INR", "1000000"))   # sanity cap: ₹10 lakh per alert

# RBI: merchants must not store card credentials. Anything that looks like a card number
# (13-19 digits, with or without spaces/dashes) is masked before it is saved anywhere.
_CARD_RE = re.compile(r"(?:\d[ -]?){13,19}")


def scrub(text: str | None, limit: int = 120) -> str | None:
    if not text:
        return None
    text = _CARD_RE.sub(lambda m: "XXXX" + re.sub(r"\D", "", m.group())[-4:], str(text))
    return text.strip()[:limit] or None


class PaymentError(ValueError):
    pass


def match_account(upi_id: str | None, label: str | None) -> dict | None:
    accs = db.accounts()
    for a in accs:
        if upi_id and a["upi_id"].lower() == upi_id.lower():
            return a
    for a in accs:
        if label and label.lower() in (a["label"].lower(), (a["bank"] or "").lower()):
            return a
    return accs[0] if accs and not (upi_id or label) else None


def match_customer(payer_name: str | None, payer_vpa: str | None) -> dict | None:
    """Phone number inside the payer's UPI ID (9000000001@ybl), else a unique name match."""
    digits = re.sub(r"\D", "", (payer_vpa or "").split("@")[0])
    if len(digits) >= 10:
        for c in db.customers():
            if c["phone"] and c["phone"][-10:] == digits[-10:]:
                return c
    if payer_name:
        from .engine import resolve_customers  # local import: engine imports this module
        found = resolve_customers(payer_name)
        if len(found) == 1:
            return found[0]
    return None


def record(amount, account_upi=None, account_label=None, method="upi", payer_name=None,
           payer_vpa=None, ref=None, source="webhook") -> dict | None:
    """Store one incoming payment. Returns the stored row, or None for a duplicate."""
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        raise PaymentError("amount is not a number")
    if not math.isfinite(amount) or amount <= 0 or amount > MAX_AMOUNT:
        raise PaymentError(f"amount must be between 1 and {MAX_AMOUNT}")
    amount = int(round(amount))
    payer_name, payer_vpa = scrub(payer_name), scrub(payer_vpa)
    account_label, account_upi = scrub(account_label, 40), scrub(account_upi, 80)
    ref = scrub(ref, 80)
    method = (method or "upi").lower()
    acc = match_account(account_upi, account_label)
    label = acc["label"] if acc else (account_label or account_upi or "UPI")
    cust = match_customer(payer_name, payer_vpa)
    p = db.add_payment(amount, label, acc["id"] if acc else None,
                       method if method in METHODS else "upi", payer_name, payer_vpa, ref, source,
                       cust["id"] if cust else None)
    if p:
        # a bill (counter or hotel checkout) waiting for exactly this amount is paid now
        try:
            from .inventory import match_payment_to_bill
            b = match_payment_to_bill(p)
            if b:
                p = dict(p, bill_id=b["id"], bill_no=b.get("bill_no"))
        except Exception:  # never lose a payment because of billing
            pass
        autosave()
    return p


_save_lock = threading.Lock()
_save_timer: threading.Timer | None = None


def autosave(delay: float | None = None) -> None:
    """Keep this month's Excel file up to date on disk, without anyone touching anything.

    When 50 payments arrive in one second (rush hour, several QR codes) the file is written
    once, a moment after the burst, instead of 50 times. Writing goes to a temp file first and
    is then swapped in, so the Excel file is never half-written.
    """
    global _save_timer
    delay = float(os.getenv("AUTOSAVE_DELAY", "2")) if delay is None else delay
    with _save_lock:
        if _save_timer is not None:
            return                      # a save is already scheduled; it will include this one
        _save_timer = threading.Timer(delay, _write_excel)
        _save_timer.daemon = True
        _save_timer.start()


def cancel_autosave() -> None:
    global _save_timer
    with _save_lock:
        if _save_timer is not None:
            _save_timer.cancel()
        _save_timer = None


def _write_excel() -> Path | None:
    global _save_timer
    with _save_lock:
        _save_timer = None
    db_path = os.getenv("DB_PATH") or ("/tmp/bolkhata.db" if os.getenv("VERCEL") else "bolkhata.db")
    folder = Path(os.getenv("REPORTS_DIR") or Path(db_path).resolve().parent / "reports")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        data, _, _ = reports.build("xlsx", "month")
        path = folder / f"bolkhata-{db.now().strftime('%Y-%m')}.xlsx"
        tmp = path.with_suffix(".xlsx.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)          # atomic swap
        return path
    except Exception as e:             # never lose a payment because a file couldn't be written
        log.warning("autosave failed: %s", e)
        return None


# ---------------------------------------------------------------- provider formats
def verify_razorpay(raw: bytes, signature: str | None) -> bool:
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def from_razorpay(event: dict) -> dict | None:
    """Razorpay `payment.captured` webhook -> our fields. Other events are ignored."""
    if event.get("event") != "payment.captured":
        return None
    e = event["payload"]["payment"]["entity"]
    notes = e.get("notes") or {}
    return {
        "amount": e["amount"] / 100,                      # Razorpay sends paise
        "account_label": notes.get("account") or "Razorpay",
        "method": "upi" if e.get("method") == "upi" else e.get("method", "upi"),
        "payer_name": notes.get("customer_name"),
        "payer_vpa": e.get("vpa") or (e.get("upi") or {}).get("vpa"),
        "ref": e.get("id"),
        "source": "razorpay",
    }


def demo_payment(amount: float | None = None) -> dict | None:
    """Fake incoming payment for demos: random account, amount and (sometimes) a customer.
    With `amount` (the bill on the counter), it is a walk-in customer scanning the bill's QR."""
    accs = db.accounts() or [{"label": "SBI", "upi_id": None}]
    acc = random.choice(accs)
    customers = [c for c in db.customers() if c["phone"]]
    payer = random.choice(customers + [None]) if customers and not amount else None
    return record(
        amount=amount or random.choice([50, 120, 200, 240, 350, 500]),
        account_upi=acc.get("upi_id"), account_label=acc["label"],
        method=random.choice(["upi", "qr", "tap"]),
        payer_name=payer["name"] if payer else "Walk-in customer",
        payer_vpa=f"{payer['phone'][-10:]}@ybl" if payer else "guest@okicici",
        ref=f"DEMO{db.now().strftime('%H%M%S')}{random.randint(100, 999)}",
        source="demo")
