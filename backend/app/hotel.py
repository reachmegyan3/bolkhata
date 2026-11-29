"""Hotel desk: rooms, check-in, services during the stay, checkout.

Checkout makes a normal BolKhata bill (same rule as the counter: the final bill exists only
after the full amount is paid). The advance taken at check-in is counted as already paid.

GST on rooms (from 22 Sep 2025, check with your CA): tariff up to Rs 1,000 a night is exempt,
Rs 1,001 to 7,500 is 5% (no ITC), above 7,500 is 18%. Tariffs here are before GST.
"""
from datetime import datetime

from . import db, inventory


def room_gst(tariff: float) -> float:
    if tariff <= 1000:
        return 0
    return 5 if tariff <= 7500 else 18


# ---------------------------------------------------------------- businesses
def businesses() -> list[dict]:
    with db._lock:
        return [dict(r) for r in db._db().execute("SELECT * FROM businesses ORDER BY id")]


def business(bid: int) -> dict | None:
    with db._lock:
        r = db._db().execute("SELECT * FROM businesses WHERE id = ?", (bid,)).fetchone()
        return dict(r) if r else None


def add_business(name: str, kind: str = "kirana", city: str | None = None,
                 gstin: str | None = None) -> dict:
    with db._lock:
        db._db().execute("INSERT OR IGNORE INTO businesses (name, kind, city, gstin, created_at) "
                         "VALUES (?, ?, ?, ?, ?)", (name.strip(), kind, city, gstin, db.now().isoformat()))
        db._db().commit()
        return dict(db._db().execute("SELECT * FROM businesses WHERE name = ?", (name.strip(),)).fetchone())


def business_by_name(text: str) -> dict | None:
    """'Sea View mein' -> the Sea View Hotel."""
    from .translit import name_score, tokenize
    words = tokenize(text)
    best, best_score = None, 0.0
    for b in businesses():
        score = sum(max((name_score(w, part) for w in words), default=0)
                    for part in b["name"].split() if len(part) > 2)
        if score > best_score:
            best, best_score = b, score
    return best if best_score >= 3 else None


def hotels() -> list[dict]:
    return [b for b in businesses() if b["kind"] == "hotel"]


# ---------------------------------------------------------------- rooms
def add_room(business_id: int, number: str, room_type: str, tariff: float) -> dict:
    """A room type is a 'service' product (no stock), so its tariff and GST live in one place."""
    pname = f"{room_type} Room night"
    p = inventory.product_by_name(pname)
    if not p or p["name"] != pname:
        p = inventory.add_product(pname, "night", tariff, room_gst(tariff), "996311",
                                  business_id=business_id, category="Room", kind="service")
    with db._lock:
        db._db().execute("INSERT OR IGNORE INTO rooms (business_id, number, room_type, product_id) "
                         "VALUES (?, ?, ?, ?)", (business_id, str(number), room_type, p["id"]))
        db._db().commit()
    return room_by_number(number, business_id)


def rooms(business_id: int | None = None) -> list[dict]:
    q = ("SELECT r.*, p.price_inr AS tariff_inr, p.gst_rate, b.name AS business_name, "
         "s.id AS stay_id, s.guest_name FROM rooms r JOIN businesses b ON b.id = r.business_id "
         "LEFT JOIN products p ON p.id = r.product_id "
         "LEFT JOIN stays s ON s.room_id = r.id AND s.status = 'in'")
    args = []
    if business_id:
        q, args = q + " WHERE r.business_id = ?", [business_id]
    with db._lock:
        return [dict(r) for r in db._db().execute(q + " ORDER BY r.business_id, r.number", args)]


def room_by_number(number, business_id: int | None = None) -> dict | None:
    for r in rooms(business_id):
        if r["number"] == str(number):
            return r
    return None


# ---------------------------------------------------------------- stays
def stay(sid: int) -> dict | None:
    with db._lock:
        r = db._db().execute(
            "SELECT s.*, r.number AS room_number, r.room_type, b.name AS business_name FROM stays s "
            "JOIN rooms r ON r.id = s.room_id JOIN businesses b ON b.id = s.business_id WHERE s.id = ?",
            (sid,)).fetchone()
        if not r:
            return None
        s = dict(r)
        s["services"] = [dict(x) for x in db._db().execute(
            "SELECT * FROM stay_services WHERE stay_id = ? ORDER BY id", (sid,))]
    gst = room_gst(s["rate_inr"])
    s["room_gst_rate"] = gst
    s["room_total_inr"] = round(s["rate_inr"] * s["nights"] * (1 + gst / 100), 2)
    s["services_total_inr"] = round(sum(x["amount_inr"] for x in s["services"]), 2)
    s["total_inr"] = round(s["room_total_inr"] + s["services_total_inr"], 2)
    s["due_inr"] = round(max(0.0, s["total_inr"] - s["advance_inr"]), 2)
    if s.get("bill_id"):
        s["bill"] = inventory.bill(s["bill_id"])
    return s


def stays(business_id: int | None = None, status: str | None = None,
          since: str | None = None, field: str = "checkin_at") -> list[dict]:
    q, args = "SELECT id FROM stays WHERE 1=1", []
    if business_id:
        q, args = q + " AND business_id = ?", args + [business_id]
    if status:
        q, args = q + " AND status = ?", args + [status]
    if since:
        q, args = q + f" AND substr({field}, 1, 10) >= ?", args + [since]
    with db._lock:
        ids = [r[0] for r in db._db().execute(q + " ORDER BY id DESC", args)]
    return [stay(i) for i in ids]


def check_in(room_number, guest: str, nights: int = 1, business_id: int | None = None,
             phone: str | None = None, guests: int = 1, rate: float | None = None,
             advance: float = 0, advance_mode: str | None = None) -> dict:
    room = room_by_number(room_number, business_id)
    if not room:
        raise ValueError("room not found")
    if room["stay_id"]:
        raise ValueError("room occupied")
    with db._lock:
        cur = db._db().execute(
            "INSERT INTO stays (business_id, room_id, guest_name, guest_phone, guests, checkin_at, nights, "
            "rate_inr, advance_inr, advance_mode, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'in')",
            (room["business_id"], room["id"], guest.strip(), phone, guests, db.now().isoformat(),
             max(1, int(nights or 1)), float(rate or room["tariff_inr"]), float(advance or 0), advance_mode))
        db._db().execute("UPDATE rooms SET status = 'occupied' WHERE id = ?", (room["id"],))
        db._db().commit()
    return stay(cur.lastrowid)


def add_service(sid: int, name: str, qty: float = 1, amount: float | None = None) -> dict:
    """Room service, laundry, minibar... Known services take their price from the product list;
    a new one needs the amount ("laundry 300")."""
    s = stay(sid)
    p = inventory.product_by_name(name)
    if p:
        rate = float(amount) / qty if amount else p["price_inr"]
        pid, pname, gst = p["id"], p["name"], p["gst_rate"]
        if p["kind"] == "goods":   # minibar water, a beer from the bar: stock goes down
            inventory.move_stock(p["id"], -qty, "sale", sid, f"room {s['room_number']}")
    else:
        if not amount:
            raise ValueError("amount needed")
        rate, pid, pname, gst = float(amount) / qty, None, name.title(), 18
    with db._lock:
        db._db().execute("INSERT INTO stay_services (stay_id, product_id, name, qty, rate_inr, gst_rate, "
                         "amount_inr, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (sid, pid, pname, qty, rate, gst, round(rate * qty, 2), db.now().isoformat()))
        db._db().commit()
    return stay(sid)


def checkout(sid: int) -> dict:
    """Make the final bill: room nights (tariff + GST) and every service. The advance counts as
    paid. If nothing is left to pay, the bill is complete at once ("already paid")."""
    s = stay(sid)
    if s["bill_id"]:
        b = inventory.bill(s["bill_id"])
        if b and b["status"] in ("open", "awaiting_payment", "paid"):
            return b
    b = inventory.new_bill(f"Checkout room {s['room_number']} {s['guest_name']}", s["business_id"], sid)
    room_product = rooms(s["business_id"])
    rp = next((r for r in room_product if r["number"] == s["room_number"]), None)
    line_rate = round(s["rate_inr"] * (1 + s["room_gst_rate"] / 100), 2)
    with db._lock:
        db._db().execute(
            "INSERT INTO bill_items (bill_id, product_id, name, qty, unit, rate_inr, gst_rate, amount_inr) "
            "VALUES (?, ?, ?, ?, 'night', ?, ?, ?)",
            (b["id"], rp["product_id"] if rp else 0, f"Room {s['room_number']} ({s['room_type']})",
             s["nights"], line_rate, s["room_gst_rate"], round(line_rate * s["nights"], 2)))
        for x in s["services"]:
            db._db().execute(
                "INSERT INTO bill_items (bill_id, product_id, name, qty, unit, rate_inr, gst_rate, amount_inr) "
                "VALUES (?, ?, ?, ?, 'service', ?, ?, ?)",
                (b["id"], x["product_id"] or 0, x["name"], x["qty"], x["rate_inr"], x["gst_rate"],
                 x["amount_inr"]))
        db._db().execute("UPDATE stays SET bill_id = ? WHERE id = ?", (b["id"], sid))
        db._db().execute("UPDATE bills SET paid_inr = ? WHERE id = ?", (s["advance_inr"], b["id"]))
        db._db().commit()
    inventory._recalc(b["id"])
    b = inventory.bill(b["id"])
    if b["due_inr"] <= 0.5:
        inventory.set_mode(b["id"], s["advance_mode"] or "advance")
        b = inventory._complete(b["id"], "paid")
    return b


def on_bill_complete(b: dict) -> None:
    """Called by inventory when a checkout bill is paid: the guest is out, the room needs cleaning."""
    if not b.get("stay_id"):
        return
    with db._lock:
        r = db._db().execute("SELECT room_id FROM stays WHERE id = ?", (b["stay_id"],)).fetchone()
        db._db().execute("UPDATE stays SET status = 'out', checkout_at = ? WHERE id = ?",
                         (db.now().isoformat(), b["stay_id"]))
        if r:
            db._db().execute("UPDATE rooms SET status = 'cleaning' WHERE id = ?", (r["room_id"],))
        db._db().commit()


def mark_clean(room_id: int) -> None:
    with db._lock:
        db._db().execute("UPDATE rooms SET status = 'free' WHERE id = ? AND status = 'cleaning'", (room_id,))
        db._db().commit()


def day_report(business_id: int | None = None, day: str | None = None) -> dict:
    """What the owner asks in the morning: check-ins, check-outs, who is staying, services,
    how each guest paid."""
    day = day or db.now().date().isoformat()
    ins = [s for s in stays(business_id, since=day) if s["checkin_at"][:10] == day]
    outs = [s for s in stays(business_id, status="out", since=day, field="checkout_at")
            if (s["checkout_at"] or "")[:10] == day]
    staying = stays(business_id, status="in")
    services = []
    for s in staying + outs:
        for x in s["services"]:
            if x["created_at"][:10] == day:
                services.append({**x, "room_number": s["room_number"], "guest_name": s["guest_name"]})
    all_rooms = rooms(business_id)
    by_mode: dict[str, float] = {}
    for s in outs:
        b = s.get("bill") or {}
        mode = b.get("payment_mode") or "-"
        by_mode[mode] = by_mode.get(mode, 0) + (b.get("total_inr") or 0)
    return {"day": day, "checkins": ins, "checkouts": outs, "staying": staying,
            "services": services, "rooms": len(all_rooms),
            "occupied": sum(1 for r in all_rooms if r["stay_id"]),
            "checkout_by_mode": by_mode,
            "revenue_inr": round(sum((s.get("bill") or {}).get("total_inr") or 0 for s in outs), 2)}


def summary_json() -> dict:
    return {"businesses": businesses(), "rooms": rooms(), "staying": stays(status="in"),
            "today": day_report()}


def parse_day(iso: str) -> datetime:
    return datetime.fromisoformat(iso)
