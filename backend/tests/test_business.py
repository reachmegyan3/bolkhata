"""Stock, billing, supplier and hotel flows. Run: cd backend && pytest -q"""
import os
import tempfile

os.environ.setdefault("DB_PATH", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ.pop("LLM_API_KEY", None)
os.environ["DEMO_DATA"] = "off"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, engine, hotel, inventory, payments  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh():
    payments.cancel_autosave()
    db.reset()
    engine._clear_pending()
    yield
    payments.cancel_autosave()


def say(text, lang="hinglish"):
    return engine.handle(text, lang)


def stock(name):
    return inventory.product_by_name(name)["stock_qty"]


def make_hotel():
    h = hotel.add_business("Sea View Hotel", "hotel", "Puri")
    hotel.add_room(h["id"], "101", "Standard", 1800)
    hotel.add_room(h["id"], "201", "Deluxe", 3200)
    inventory.add_product("Tea", "cup", 30, 5, business_id=h["id"], kind="service")
    inventory.add_product("Laundry", "piece", 60, 18, business_id=h["id"], kind="service")
    return h


# ---------------------------------------------------------------- GSTIN
def test_gstin_checksum():
    assert inventory.gstin_valid("27AAPFU0939F1ZV")
    assert not inventory.gstin_valid("27AAPFU0939F1ZX")
    assert inventory.find_gstin("GSTIN 27 AAPFU 0939 F1ZV") == "27AAPFU0939F1ZV"


# ---------------------------------------------------------------- counter bills
def test_cash_bill_short_then_change_and_stock_goes_down():
    before = stock("Maggi")
    o = say("bill banao 2 packet maggi aur 1 kg chawal")
    assert o["bill"]["total_inr"] == 88 and o["options"] == engine.MODE_OPTIONS
    o = say("cash")
    o = say("50")
    assert o["bill"]["status"] == "awaiting_payment" and o["bill"]["bill_no"] is None   # no bill yet
    assert "38" in o["reply_text"]
    o = say("50")
    assert o["bill"]["status"] == "paid" and o["bill"]["bill_no"].startswith("BK-")
    assert o["bill"]["change_inr"] == 12
    assert stock("Maggi") == before - 2


def test_upi_bill_completed_by_payment_alert():
    db.add_account("SBI", "SBI", "shop@sbi")
    say("bill banao 3 maggi")
    o = say("UPI")
    assert o["upi"] and o["upi"]["amount"] == 42
    bid = o["bill"]["id"]
    payments.record(42, account_label="UPI", method="upi", payer_name="Walk-in", ref="T-1")
    b = inventory.bill(bid)
    assert b["status"] == "paid" and b["payment_id"]
    feed = engine.payment_feed(0, "hinglish")
    assert b["bill_no"] in feed["reply_text"]
    assert engine.pending_question() is None


def test_wrong_amount_does_not_complete_bill():
    say("bill banao 3 maggi")
    bid = say("UPI")["bill"]["id"]
    payments.record(40, account_label="UPI", ref="T-2")
    assert inventory.bill(bid)["status"] == "awaiting_payment"


def test_udhaar_bill_goes_to_khata():
    before = db.customer(3)["balance_inr"]
    say("bill 1 kg cheeni")
    o = say("udhaar Sunita")
    assert o["bill"]["status"] == "udhaar"
    assert db.customer(3)["balance_inr"] == before + 45


def test_bill_cancel_keeps_stock():
    before = stock("Maggi")
    say("bill banao 5 maggi")
    o = say("bill cancel karo")
    assert inventory.active_bill() is None and stock("Maggi") == before


def test_bengali_bill_reply():
    o = say("বিল বানাও ২ প্যাকেট ম্যাগি", "bn")
    assert "মোট" in o["reply_text"]
    o = say("ক্যাশ", "bn")
    o = say("৫০০ দিলেন", "bn")
    assert o["bill"]["status"] == "paid" and "ফেরত" in o["reply_text"]


def test_bill_api_gated_on_payment():
    b = client.post("/api/bills").json()
    pid = inventory.product_by_name("Aata")["id"]
    client.post(f"/api/bills/{b['id']}/items", json={"product_id": pid, "qty": 2})
    r = client.post(f"/api/bills/{b['id']}/pay", json={"mode": "cash", "amount_inr": 50}).json()
    assert r["bill"]["bill_no"] is None
    assert client.get(f"/api/bills/{b['id']}/pdf").status_code == 404
    r = client.post(f"/api/bills/{b['id']}/pay", json={"mode": "cash", "amount_inr": 50}).json()
    assert r["bill"]["bill_no"]
    pdf = client.get(f"/api/bills/{b['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


# ---------------------------------------------------------------- stock in, suppliers, expiry
def test_stock_in_by_voice_with_supplier_due():
    before = stock("Chawal")
    o = say("Sharma Traders se 20 kg chawal aaya, bill 1200, 500 diye")
    assert "1,200" in o["reply_text"] and "500" in o["reply_text"]
    o = say("haan")
    assert stock("Chawal") == before + 20
    assert o["purchase"]["due_inr"] == 700


def test_stock_in_asks_supplier_and_total():
    assert "supplier" in say("20 packet maggi aaya")["reply_text"].lower()
    assert "rupaye" in say("Gupta Agency")["reply_text"]
    say("600")
    assert say("haan")["purchase"]["supplier_name"] == "Gupta Agency"


def test_bad_gstin_is_not_saved():
    o = say("Gupta Agency se 5 kg aata aaya bill 300 GSTIN 27AAPFU0939F1ZX")
    assert "GSTIN" in o["reply_text"]


def test_supplier_payment_by_voice():
    inventory.add_purchase("Kalinga Traders", [{"product": "Aata", "qty": 10}], 400, 0)
    o = say("Kalinga ko 150 diye")
    assert "250" in o["reply_text"]


def test_expiry_and_fefo():
    soon = (db.now().date()).isoformat()
    later = "2099-01-01"
    inventory.add_purchase("Dairy", [{"product": "Amul Doodh", "qty": 5, "batch_no": "OLD",
                                      "expiry_date": soon},
                                     {"product": "Amul Doodh", "qty": 5, "batch_no": "NEW",
                                      "expiry_date": later}], 200, 200)
    assert "Amul Doodh" in say("kya expire hone wala hai")["reply_text"]
    inventory.move_stock(inventory.product_by_name("Amul Doodh")["id"], -3, "sale")
    left = {b["batch_no"]: b["qty_left"] for b in db._db().execute(
        "SELECT batch_no, qty_left FROM product_batches").fetchall()}
    assert left == {"OLD": 2, "NEW": 5}


def test_stock_query_and_low_list():
    assert "packet" in say("Maggi kitna bacha hai")["reply_text"]
    p = inventory.product_by_name("Namak")
    inventory.move_stock(p["id"], 2 - p["stock_qty"], "damage")
    assert "Namak" in say("kya kya kam hai stock mein")["reply_text"]


def test_stock_ledger_balance():
    p = inventory.product_by_name("Dal")
    inventory.move_stock(p["id"], -3, "damage", note="torn bag")
    last = inventory.stock_ledger(p["id"])[0]
    assert last["balance_after"] == p["stock_qty"] - 3 and last["reason"] == "damage"


# ---------------------------------------------------------------- hotel
def test_hotel_checkin_service_checkout_gated():
    make_hotel()
    o = say("Room 101 mein Amit Kumar ka check-in 2 raat advance 1000")
    assert o["stay"]["nights"] == 2 and o["stay"]["advance_inr"] == 1000
    o = say("Room 101 mein 2 chai aur laundry 300")
    assert o["stay"]["services_total_inr"] == 360
    o = say("Room 101 checkout")
    total = round(1800 * 2 * 1.05 + 360, 2)
    assert o["bill"]["total_inr"] == total and o["bill"]["due_inr"] == total - 1000
    assert o["bill"]["bill_no"] is None                       # not until the balance is paid
    say("card")
    o = say("payment mila")
    assert o["bill"]["status"] == "paid"
    assert hotel.room_by_number("101")["status"] == "cleaning"


def test_hotel_already_paid_at_checkin():
    make_hotel()
    say("Room 201 check in Vikram Singh 1 night advance 3360")
    o = say("Room 201 checkout")
    assert o["bill"]["status"] == "paid" and o["bill"]["bill_no"]


def test_owner_questions():
    make_hotel()
    say("Room 101 mein Neha Gupta ka check-in 1 raat")
    say("Room 101 mein 2 chai")
    assert "1 check-in" in say("Sea View mein aaj kitne check-in hue")["reply_text"]
    assert "Neha Gupta" in say("hotel mein kaun kaun ruka hai")["reply_text"]
    assert "Tea" in say("Sea View mein aaj kya kya services di")["reply_text"]
    o = say("sab business ka aaj ka total batao")
    assert len(o["businesses"]) == 2


def test_hotel_reply_in_odia():
    make_hotel()
    o = say("Room 101 mein Rina Das ka check-in 2 raat", "or")
    assert "ରୁମ" in o["reply_text"]


def test_hotel_api():
    h = make_hotel()
    s = client.post("/api/hotel/checkin", json={"room": "201", "guest": "Asha", "nights": 1,
                                                "business_id": h["id"]}).json()
    assert client.post("/api/hotel/checkin", json={"room": "201", "guest": "X",
                                                   "business_id": h["id"]}).status_code == 409
    client.post(f"/api/hotel/stays/{s['id']}/services", json={"name": "Tea", "qty": 2})
    r = client.post(f"/api/hotel/stays/{s['id']}/checkout").json()
    assert r["bill"]["status"] == "open" and r["bill"]["due_inr"] == 3360 + 60


# ---------------------------------------------------------------- reports
def test_reports_have_business_sheets():
    import io

    from openpyxl import load_workbook
    say("bill banao 2 maggi")
    say("cash 50")
    wb = load_workbook(io.BytesIO(client.get("/api/report/xlsx").content))
    for sheet in ("Bills", "Bill items", "Stock", "Stock ledger", "Purchases", "Suppliers", "GST"):
        assert sheet in wb.sheetnames
