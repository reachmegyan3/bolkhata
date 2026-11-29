"""API for stock, suppliers, bills and the hotel desk (the forms in the Bill, Stock and Hotel tabs).
Voice does the same things through /api/command."""
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import db, engine, hotel, inventory, payments

router = APIRouter(prefix="/api")


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    unit: str = "piece"
    price_inr: float = Field(0, ge=0)
    cost_inr: float = Field(0, ge=0)
    gst_rate: float = Field(0, ge=0, le=40)
    hsn: str | None = None
    stock_qty: float = Field(0, ge=0)
    reorder_level: float = Field(5, ge=0)
    category: str | None = None
    kind: str = "goods"
    business_id: int = 1


class StockAdjustIn(BaseModel):
    change: float
    reason: str = "adjust"     # adjust, damage, expired, return
    note: str | None = None


class PurchaseLine(BaseModel):
    product: str
    qty: float = Field(gt=0)
    cost: float | None = Field(None, ge=0)
    unit: str | None = None
    batch_no: str | None = None
    expiry_date: str | None = None


class PurchaseIn(BaseModel):
    supplier: str = Field(min_length=1)
    gstin: str | None = None
    invoice_no: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    items: list[PurchaseLine] = []
    total_inr: float | None = Field(None, ge=0)
    paid_inr: float = Field(0, ge=0)
    mode: str | None = None
    business_id: int = 1


class SupplierPayIn(BaseModel):
    amount_inr: float = Field(gt=0)
    mode: str | None = "cash"
    note: str | None = None


class BillItemIn(BaseModel):
    product_id: int
    qty: float = Field(gt=0)


class BillPayIn(BaseModel):
    mode: str                      # cash, upi, card, udhaar
    amount_inr: float | None = None
    customer_id: int | None = None


class CheckInIn(BaseModel):
    room: str
    guest: str = Field(min_length=1)
    phone: str | None = None
    nights: int = Field(1, ge=1, le=60)
    guests: int = Field(1, ge=1, le=20)
    rate_inr: float | None = Field(None, ge=0)
    advance_inr: float = Field(0, ge=0)
    advance_mode: str | None = None
    business_id: int | None = None


class ServiceIn(BaseModel):
    name: str
    qty: float = Field(1, gt=0)
    amount_inr: float | None = Field(None, ge=0)


class RoomIn(BaseModel):
    business_id: int
    number: str
    room_type: str = "Standard"
    tariff_inr: float = Field(gt=0)


class BusinessIn(BaseModel):
    name: str = Field(min_length=1)
    kind: str = "kirana"
    city: str | None = None
    gstin: str | None = None


def _state(lang: str):
    return engine.state_for(lang)


# ---------------------------------------------------------------- businesses
@router.get("/businesses")
def list_businesses():
    return {"businesses": hotel.businesses()}


@router.post("/businesses")
def create_business(body: BusinessIn):
    if body.gstin and not inventory.gstin_valid(body.gstin.upper()):
        raise HTTPException(400, "GSTIN is not valid")
    return hotel.add_business(body.name, body.kind, body.city, body.gstin and body.gstin.upper())


# ---------------------------------------------------------------- products and stock
@router.get("/products")
def list_products(business_id: int | None = None):
    return {"products": inventory.products(business_id), "low_stock": inventory.low_stock(business_id),
            "expiring": inventory.expiring(30), "stock_value_inr": inventory.stock_value()}


@router.post("/products")
def create_product(body: ProductIn):
    if inventory.product_by_name(body.name) and inventory.product_by_name(body.name)["name"].lower() == body.name.lower():
        raise HTTPException(409, "product already exists")
    return inventory.add_product(body.name, body.unit, body.price_inr, body.gst_rate, body.hsn,
                                 body.stock_qty, body.reorder_level, body.business_id, body.category,
                                 body.kind, body.cost_inr)


@router.put("/products/{pid}")
def update_product(pid: int, body: ProductIn):
    if not inventory.product(pid):
        raise HTTPException(404, "no such product")
    with db._lock:
        db._db().execute("UPDATE products SET name=?, unit=?, price_inr=?, cost_inr=?, gst_rate=?, hsn=?, "
                         "reorder_level=?, category=?, kind=? WHERE id=?",
                         (body.name, body.unit, body.price_inr, body.cost_inr, body.gst_rate, body.hsn,
                          body.reorder_level, body.category, body.kind, pid))
        db._db().commit()
    return inventory.product(pid)


@router.post("/products/{pid}/adjust")
def adjust_stock(pid: int, body: StockAdjustIn):
    if not inventory.product(pid):
        raise HTTPException(404, "no such product")
    if body.reason not in inventory.MOVE_REASONS:
        raise HTTPException(400, f"reason must be one of {inventory.MOVE_REASONS}")
    inventory.move_stock(pid, body.change, body.reason, None, body.note)
    payments.autosave()
    return inventory.product(pid)


@router.get("/products/{pid}/ledger")
def product_ledger(pid: int):
    return {"product": inventory.product(pid), "moves": inventory.stock_ledger(pid)}


# ---------------------------------------------------------------- suppliers and purchases
@router.get("/suppliers")
def list_suppliers():
    return {"suppliers": inventory.suppliers()}


@router.post("/suppliers/{sid}/pay")
def pay_supplier(sid: int, body: SupplierPayIn):
    if not any(s["id"] == sid for s in inventory.suppliers()):
        raise HTTPException(404, "no such supplier")
    s = inventory.pay_supplier(sid, body.amount_inr, body.mode, body.note)
    payments.autosave()
    return s


@router.get("/purchases")
def list_purchases(since: str = "2000-01-01"):
    return {"purchases": inventory.purchases_since(since)}


@router.post("/purchases")
def create_purchase(body: PurchaseIn):
    gstin = body.gstin.upper().replace(" ", "") if body.gstin else None
    if gstin and not inventory.gstin_valid(gstin):
        raise HTTPException(400, "GSTIN is not valid (format or checksum)")
    if not body.items and not body.total_inr:
        raise HTTPException(400, "add items or a bill total")
    p = inventory.add_purchase(body.supplier, [i.model_dump() for i in body.items], body.total_inr,
                               body.paid_inr, body.mode, body.invoice_no, gstin, "form",
                               body.business_id, body.invoice_date, body.due_date)
    payments.autosave()
    return p


# ---------------------------------------------------------------- bills
@router.get("/bills")
def list_bills(since: str | None = None):
    day = since or db.now().date().isoformat()
    return {"active": inventory.active_bill(), "bills": inventory.bills_since(day)}


@router.post("/bills")
def create_bill(business_id: int = 1):
    return inventory.new_bill("form", business_id)


@router.post("/bills/{bid}/items")
def bill_add_item(bid: int, body: BillItemIn):
    b = inventory.bill(bid)
    if not b or b["status"] not in ("open", "awaiting_payment"):
        raise HTTPException(409, "bill is not open")
    if not inventory.product(body.product_id):
        raise HTTPException(404, "no such product")
    warnings = inventory.add_to_bill(bid, body.product_id, body.qty)
    return {"bill": inventory.bill(bid), "warnings": warnings}


@router.delete("/bills/{bid}/items/{item_id}")
def bill_remove_item(bid: int, item_id: int):
    inventory.remove_from_bill(bid, item_id)
    return inventory.bill(bid)


@router.post("/bills/{bid}/pay")
def bill_pay(bid: int, body: BillPayIn, lang: str = "hinglish"):
    """Cash: amount handed over (change is worked out). UPI / card: confirm the payment arrived.
    Udhaar: customer_id. The bill number is given only when the full amount is in."""
    b = inventory.bill(bid)
    if not b or b["status"] not in ("open", "awaiting_payment"):
        raise HTTPException(409, "bill is not open")
    if not b["items"]:
        raise HTTPException(400, "bill has no items")
    if body.mode == "udhaar":
        c = db.customer(body.customer_id) if body.customer_id else None
        if not c:
            raise HTTPException(400, "pick the customer for udhaar")
        inventory.set_mode(bid, "udhaar")
        b = inventory.to_khata(bid, c)
    elif body.mode in ("cash", "upi", "card"):
        b = inventory.set_mode(bid, body.mode)
        if body.amount_inr:
            b = inventory.receive(bid, body.amount_inr)
    else:
        raise HTTPException(400, "mode must be cash, upi, card or udhaar")
    if b["status"] in ("paid", "udhaar"):
        engine._clear_pending()
    upi = engine._upi_for(int(round(b["due_inr"]))) if b["status"] == "awaiting_payment" \
        and b["payment_mode"] == "upi" else None
    return {"bill": b, "state": _state(lang), "upi": upi}


@router.post("/bills/{bid}/cancel")
def bill_cancel(bid: int):
    inventory.cancel_bill(bid)
    engine._clear_pending()
    return {"ok": True}


@router.post("/bills/{bid}/demo-upi")
def bill_demo_upi(bid: int):
    """Demo only: the customer scans the QR and pays exactly the amount due."""
    if os.getenv("DEMO_PAYMENTS", "on") == "off":
        raise HTTPException(403, "demo payments are off")
    b = inventory.bill(bid)
    if not b or b["status"] != "awaiting_payment" or b["payment_mode"] not in ("upi", "card"):
        raise HTTPException(409, "choose UPI for the bill first")
    return {"payment": payments.demo_payment(round(b["due_inr"]))}


@router.get("/bills/{bid}/pdf")
def bill_pdf(bid: int):
    b = inventory.bill(bid)
    if not b or not b["bill_no"]:
        raise HTTPException(404, "the bill is made only after full payment")
    return Response(inventory.bill_pdf(bid), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{b["bill_no"]}.pdf"'})


# ---------------------------------------------------------------- hotel
@router.get("/hotel")
def hotel_overview(business_id: int | None = None):
    return {"rooms": hotel.rooms(business_id), "staying": hotel.stays(business_id, "in"),
            "today": hotel.day_report(business_id), "hotels": hotel.hotels()}


@router.post("/hotel/rooms")
def hotel_add_room(body: RoomIn):
    return hotel.add_room(body.business_id, body.number, body.room_type, body.tariff_inr)


@router.post("/hotel/checkin")
def hotel_checkin(body: CheckInIn):
    try:
        return hotel.check_in(body.room, body.guest, body.nights, body.business_id, body.phone,
                              body.guests, body.rate_inr, body.advance_inr, body.advance_mode)
    except ValueError as e:
        raise HTTPException(409, str(e))


@router.post("/hotel/stays/{sid}/services")
def hotel_service(sid: int, body: ServiceIn):
    s = hotel.stay(sid)
    if not s or s["status"] != "in":
        raise HTTPException(404, "no such stay")
    try:
        return hotel.add_service(sid, body.name, body.qty, body.amount_inr)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/hotel/stays/{sid}/checkout")
def hotel_checkout(sid: int):
    s = hotel.stay(sid)
    if not s or s["status"] != "in":
        raise HTTPException(404, "no such stay")
    return {"bill": hotel.checkout(sid), "stay": hotel.stay(sid)}


@router.post("/hotel/rooms/{rid}/clean")
def hotel_room_clean(rid: int):
    hotel.mark_clean(rid)
    return {"ok": True}
