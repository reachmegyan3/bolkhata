"""Demo data for stock, billing and the hotel, so the owner's questions have real answers.

Case study: one owner, two businesses in Odisha.
  1. the kirana store (business 1): three suppliers with GSTINs, a week of deliveries with batches
     and expiry dates, supplier payments, counter bills paid by cash / UPI / card / udhaar,
     and a few items running low.
  2. Sea View Hotel, Puri (business 2): 5 rooms, a service list (tea, breakfast, laundry, spa...),
     guests who checked out (paid by UPI / card), one guest staying with services, and one
     who paid in full at check-in.
All names, phone numbers and GSTINs are made up (the GSTINs pass the checksum but belong to no one).
"""
from contextlib import contextmanager
from datetime import datetime, timedelta

from . import db

_real_now = db.now


@contextmanager
def _at(when: datetime):
    """Write rows as if it were `when` (the app's functions all read the time from db.now)."""
    db.now = lambda: when
    try:
        yield
    finally:
        db.now = _real_now


def demo_gstin(state: str, pan: str) -> str:
    from .inventory import gstin_checksum
    first = f"{state}{pan}1Z"
    return first + gstin_checksum(first)


SUPPLIERS = [("Kalinga Wholesale Traders", "AAKFK4821P"), ("Utkal Dairy Agency", "ABCFU7310M"),
             ("Mahanadi FMCG Distributors", "AADFM5562Q")]

HOTEL_ROOMS = [("101", "Standard", 1800), ("102", "Standard", 1800), ("201", "Deluxe", 3200),
               ("202", "Deluxe", 3200), ("301", "Suite", 8500)]
# name, unit, price, GST %, kind (check rates with your CA)
HOTEL_SERVICES = [("Tea", "cup", 30, 5, "service"), ("Coffee", "cup", 50, 5, "service"),
                  ("Breakfast", "plate", 250, 5, "service"), ("Meal Thali", "plate", 350, 5, "service"),
                  ("Laundry", "piece", 60, 18, "service"), ("Spa", "session", 1500, 18, "service"),
                  ("Taxi", "trip", 800, 5, "service"), ("Mineral Water", "bottle", 20, 5, "goods")]


def seed(now: datetime) -> None:
    from . import demo, hotel, inventory
    if not demo.enabled():
        return

    def day(d, h, m=0):   # never in the future, even when the app starts at 6 am
        t = (now - timedelta(days=d)).replace(hour=h, minute=m, second=0, microsecond=0)
        return min(t, now - timedelta(minutes=5 + d))

    # ---------------- kirana: suppliers, deliveries (with batches / expiry), supplier payments
    gst = {name: demo_gstin("21", pan) for name, pan in SUPPLIERS}
    k, u, m = (s[0] for s in SUPPLIERS)
    exp = lambda days: (now + timedelta(days=days)).date().isoformat()
    deliveries = [
        (6, k, "KWT/2611", [("Aata", 40, 38), ("Chawal", 50, 52), ("Dal", 20, 98), ("Cheeni", 25, 40)], 7000, "upi"),
        (5, u, "UDA-0912", [("Amul Doodh", 30, 24, "B-DL24", exp(2)), ("Ande", 120, 6, None, exp(9))], 0, None),
        (3, m, "MFD/7781", [("Maggi", 48, 12, "MG2409", exp(20)), ("Parle-G", 60, 8, "PG118", exp(75)),
                            ("Sabun", 24, 32), ("Chai Patti", 10, 105)], 2000, "cash"),
        (1, u, "UDA-0937", [("Amul Doodh", 20, 24, "B-DL27", exp(5))], 480, "cash"),
    ]
    for d, sup, inv, lines, paid, mode in deliveries:
        with _at(day(d, 9, 30)):
            items = [{"product": ln[0], "qty": ln[1], "cost": ln[2],
                      "batch_no": ln[3] if len(ln) > 3 else None,
                      "expiry_date": ln[4] if len(ln) > 4 else None} for ln in lines]
            inventory.add_purchase(sup, items, None, paid, mode, inv, gst[sup],
                                   f"{sup} se maal aaya", invoice_date=day(d, 9).date().isoformat(),
                                   due_date=(day(d, 9) + timedelta(days=15)).date().isoformat())
    with _at(day(2, 18)):
        s = inventory.supplier_by_name(u)
        inventory.pay_supplier(s["id"], 500, "upi", "part payment")

    # ---------------- kirana: counter bills over the week
    bills = [(5, 11, [("Aata", 5), ("Tel", 1)], "cash", 600), (4, 10, [("Maggi", 4), ("Parle-G", 3)], "upi", None),
             (3, 19, [("Chawal", 10), ("Dal", 2)], "card", None), (2, 12, [("Sabun", 3), ("Namak", 2)], "cash", 150),
             (1, 17, [("Amul Doodh", 4), ("Ande", 12)], "upi", None), (1, 20, [("Cheeni", 2)], "udhaar", None),
             (0, 8, [("Chai Patti", 1), ("Amul Doodh", 2)], "cash", 200), (0, 9, [("Maggi", 2)], "upi", None)]
    udhaar_customer = next((c for c in db.customers() if c["name"] == "Mohan Das"), None)
    for d, h, items, mode, given in bills:
        when = min(day(d, h, 15), now - timedelta(minutes=20))
        with _at(when):
            b = inventory.new_bill("counter")
            for name, qty in items:
                p = inventory.product_by_name(name)
                if p:
                    inventory.add_to_bill(b["id"], p["id"], qty)
            if mode == "udhaar" and udhaar_customer:
                inventory.set_mode(b["id"], "udhaar")
                inventory.to_khata(b["id"], udhaar_customer)
                continue
            b = inventory.set_mode(b["id"], mode)
            inventory.receive(b["id"], given or b["total_inr"])
    with _at(now - timedelta(minutes=30)):        # make the low-stock list interesting
        for name, left in (("Cheeni", 3), ("Namak", 2), ("Tel", 4)):
            p = inventory.product_by_name(name)
            if p and p["stock_qty"] > left:
                inventory.move_stock(p["id"], left - p["stock_qty"], "damage", None, "demo: stock running out")

    # ---------------- Sea View Hotel, Puri
    with _at(day(10, 9)):
        h = hotel.add_business("Sea View Hotel", "hotel", "Puri", demo_gstin("21", "AAFFS9087K"))
        for number, rtype, tariff in HOTEL_ROOMS:
            hotel.add_room(h["id"], number, rtype, tariff)
        for name, unit, price, rate, kind in HOTEL_SERVICES:
            inventory.add_product(name, unit, price, rate, None, 48 if kind == "goods" else 0, 10,
                                  business_id=h["id"], category="Hotel service", kind=kind,
                                  cost=round(price * 0.4, 2))

    def stay(d_in, h_in, room, guest, nights, advance, mode, services, out=None):
        with _at(day(d_in, h_in)):
            s = hotel.check_in(room, guest, nights, h["id"], phone=None, guests=2,
                               advance=advance, advance_mode=mode)
        for (d, hr, name, qty, amt) in services:
            with _at(day(d, hr)):
                hotel.add_service(s["id"], name, qty, amt)
        if out:
            d_out, h_out, pay_mode = out
            with _at(min(day(d_out, h_out), now - timedelta(minutes=10))):
                b = hotel.checkout(s["id"])
                if b["status"] != "paid":
                    b = inventory.set_mode(b["id"], pay_mode)
                    inventory.receive(b["id"], b["due_inr"])
        return s

    stay(3, 13, "101", "Priya Nair", 2, 1000, "upi",
         [(2, 8, "Breakfast", 2, None), (2, 20, "Meal Thali", 2, None), (1, 7, "Tea", 2, None)], (1, 11, "upi"))
    stay(2, 15, "201", "Rahul Mehta", 2, 2000, "card",
         [(1, 9, "Laundry", 6, None), (1, 18, "Spa", 1, None), (0, 7, "Coffee", 2, None)], (0, 9, "card"))
    stay(1, 14, "102", "Anjali Das", 3, 2000, "upi",
         [(1, 21, "Meal Thali", 1, None), (0, 7, "Tea", 2, None), (0, 8, "Breakfast", 1, None),
          (0, 8, "Laundry", 4, None)])
    stay(0, 7, "202", "Vikram Singh", 1, 3360, "upi", [])   # paid the full room in advance
