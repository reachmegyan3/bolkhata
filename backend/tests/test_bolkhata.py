"""Run: cd backend && pytest -q   (no API keys needed)"""
import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ.pop("LLM_API_KEY", None)
os.environ["DEMO_DATA"] = "off"   # tests use only the 3 starter customers

import pytest  # noqa: E402

from app import db, engine  # noqa: E402
from app.parser_rules import first_amount, parse_rules  # noqa: E402
from app.translit import to_roman  # noqa: E402

NAMES = ["Ramesh Sharma", "Ramesh Verma", "Sunita Devi"]


@pytest.fixture(autouse=True)
def fresh():
    from app import payments
    payments.cancel_autosave()
    db.reset()
    engine._clear_pending()


def say(text):
    return engine.handle(text)


# ---------------------------------------------------------------- parser
@pytest.mark.parametrize("text,value", [
    ("do sau chaalis", 240), ("two forty", 240), ("240", 240), ("1,140", 1140),
    ("dedh sau", 150), ("saadhe teen sau", 350), ("ek hazaar do sau", 1200), ("pachaas", 50),
    ("दो सौ चालीस", 240),
])
def test_numbers(text, value):
    assert first_amount(text) == value


def test_prompt_example_roman():
    p = parse_rules("Ramesh ji ka do kilo aata aur ek liter tel 240 rupaye udhaar likh lo, "
                    "aur Amul doodh khatam hai kal ke order mein daal do.", NAMES)
    assert p.intent == "transaction" and p.transaction_type == "udhaar"
    assert p.amount_inr == 240 and p.customer_name == "Ramesh"
    assert [(i.name, i.qty) for i in p.items] == [("Aata", 2), ("Tel", 1)]
    assert p.restock_item == "Amul Doodh"


def test_prompt_example_devanagari():
    text = "रमेश जी का दो किलो आटा और एक लीटर तेल 240 रुपये उधार लिख लो और अमूल दूध खत्म है कल के ऑर्डर में डाल दो"
    assert "ramesh" in to_roman(text)
    p = parse_rules(text, NAMES)
    assert p.intent == "transaction" and p.amount_inr == 240
    assert {i.name for i in p.items} == {"Aata", "Tel"}
    assert p.restock_item == "Amul Doodh"


def test_payment_and_cash_and_query():
    assert parse_rules("Sunita ji ne 200 rupaye diye", NAMES).transaction_type == "payment"
    assert parse_rules("do packet maggi 28 rupaye cash", NAMES).transaction_type == "cash"
    q = parse_rules("Aaj ka total aur Ramesh ji ka baaki batao, WhatsApp bhej do", NAMES)
    assert q.intent == "query_balance" and q.wants_today_total and q.wants_whatsapp
    assert parse_rules("Galat hai, 210 karo", NAMES).intent == "correct_last"
    assert parse_rules("Last entry hatao", NAMES).intent == "undo_last"
    assert parse_rules("cheeni khatam ho gayi", NAMES).intent == "restock"
    assert parse_rules("asdf qwerty", NAMES).intent == "unknown"


# ---------------------------------------------------------------- full conversations
def test_two_rameshes_then_choice_gives_1140():
    r = say("Ramesh ji ka do kilo aata aur ek liter tel 240 rupaye udhaar likh lo, "
            "aur Amul doodh khatam hai kal ke order mein daal do")
    assert r["expects_reply"] and r["options"] == ["Ramesh Sharma", "Ramesh Verma"]
    assert "order list" in r["reply_text"]
    r = say("Sharma")
    assert "1,140" in r["reply_text"]
    assert r["whatsapp_url"].startswith("https://wa.me/919000000001")
    assert any(x["item_name"] == "Amul Doodh" for x in r["state"]["restock"])


def test_high_value_needs_confirmation():
    r = say("Sunita ji ke khate mein 850 rupaye udhaar likho")
    assert r["expects_reply"] and "Haan ya nahi" in r["reply_text"]
    assert db.customer(3)["balance_inr"] == 450          # nothing saved yet
    r = say("haan")
    assert db.customer(3)["balance_inr"] == 1300 and "1,300" in r["reply_text"]


def test_no_cancels():
    say("Sunita ji ke khate mein 850 rupaye udhaar likho")
    r = say("nahi")
    assert "nahi likha" in r["reply_text"] and db.customer(3)["balance_inr"] == 450


def test_missing_amount_asks_once():
    r = say("Sunita ji ka do kilo cheeni udhaar likh lo")
    assert "Kitne rupaye" in r["reply_text"]
    r = say("nabbe")
    assert db.customer(3)["balance_inr"] == 540


def test_correction_and_undo():
    say("Sunita ji ke khate mein 240 rupaye udhaar likho")
    r = say("Galat hai, 210 karo")
    assert db.customer(3)["balance_inr"] == 660 and "210" in r["reply_text"]
    say("last entry hatao")
    assert db.customer(3)["balance_inr"] == 450


def test_payment_reduces_balance():
    say("Ramesh Verma ne 100 rupaye diye")
    assert db.customer(2)["balance_inr"] == 200
    say("रमेश शर्मा ने ₹500 दिए")
    assert db.customer(1)["balance_inr"] == 400


def test_new_customer():
    r = say("Mohan bhai ke khate mein 120 rupaye udhaar likho")
    assert "naya khata" in r["reply_text"].lower() or "khata nahi" in r["reply_text"]
    say("haan")
    assert any(c["name"] == "Mohan" and c["balance_inr"] == 120 for c in db.customers())


def test_today_summary_and_cash():
    say("50 rupaye cash")
    r = say("aaj ka total batao")
    assert "nakad 50" in r["reply_text"]


def test_gibberish_is_never_saved():
    r = say("hmm kuch bhi")
    assert r["expects_reply"] and "phir se boliye" in r["reply_text"]
    assert len(db.state()["transactions"]) == 3          # only opening balances


# ---------------------------------------------------------------- 11 languages
@pytest.mark.parametrize("lang,text,expect", [
    ("bn", "রমেশ শর্মার খাতায় ২৪০ টাকা ধার লিখে রাখো", "টাকা ধার লেখা হলো"),
    ("or", "ସୁନୀତା ଦେବୀଙ୍କ ଖାତାରେ 120 ଟଙ୍କା ଉଧାର ଲେଖ", "ଟଙ୍କା ଉଧାର ଲେଖାଗଲା"),
    ("as", "ৰমেশ শৰ্মাৰ খাতাত 50 টকা ধাৰ লিখক", "টকা ধাৰ লিখা হ'ল"),
    ("te", "సునీత గారి ఖాతాలో 120 రూపాయలు అప్పు రాయండి", "అప్పు రాశాను"),
    ("ta", "சுனிதா 200 ரூபாய் கொடுத்தார்", "வரவு வைக்கப்பட்டது"),
    ("kn", "ರಮೇಶ್ ವರ್ಮಾ ಅವರ ಖಾತೆಗೆ 75 ರೂಪಾಯಿ ಸಾಲ ಬರೆ", "ಸಾಲ ಬರೆಯಲಾಗಿದೆ"),
    ("gu", "સુનીતા ના ખાતામાં 60 રૂપિયા ઉધાર લખો", "ઉધાર લખ્યા"),
    ("mr", "सुनीता यांच्या खात्यात 40 रुपये उधार लिहा", "उधार लिहिले"),
    ("hi", "सुनीता जी के खाते में 120 रुपये उधार लिखो", "उधार जोड़ा"),
    ("en", "Write 240 rupees credit for Ramesh Sharma", "Added 240 rupees credit"),
])
def test_reply_in_language_of_the_day(lang, text, expect):
    r = engine.handle(text, lang)
    assert expect in r["reply_text"], r["reply_text"]
    assert r["lang"] == lang


def test_bengali_verma_is_not_sharma():
    engine.handle("রমেশ ভার্মা ১০০ টাকা জমা দিয়েছে", "bn")
    assert db.customer(2)["balance_inr"] == 200 and db.customer(1)["balance_inr"] == 900


def test_question_and_yes_no_in_language():
    r = engine.handle("రమేష్ 60 రూపాయలు అప్పు", "te")
    assert "లేదా" in r["reply_text"] and r["options"] == ["Ramesh Sharma", "Ramesh Verma"]
    r = engine.handle("Sunita ke khate mein 900 rupaye udhaar", "ta")   # new command replaces question
    assert r["options"] == ["ஆமாம்", "இல்லை"]
    r = engine.handle("ஆமாம்", "ta")
    assert db.customer(3)["balance_inr"] == 1350


def test_english_numbers_and_query():
    engine.handle("Write two hundred and forty five rupees credit for Sunita", "en")
    assert db.customer(3)["balance_inr"] == 695
    r = engine.handle("How much does Sunita owe", "en")
    assert "owes 695 rupees" in r["reply_text"]


def test_noise_reply_in_language():
    assert "আবার বলুন" in engine.handle("", "bn")["reply_text"]


# ---------------------------------------------------------------- connected apps
def test_reports_open_in_office_apps():
    import io
    from docx import Document
    from openpyxl import load_workbook
    from pptx import Presentation
    from app import reports

    say("Sunita ji ke khate mein 120 rupaye udhaar likho")
    say("cheeni khatam ho gayi")
    data, mime, name = reports.build("xlsx")
    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames[:5] == ["Summary", "Khata", "Transactions", "Payments", "Restock"] and name.endswith(".xlsx")
    assert any(row[0].value == "Sunita Devi" and row[2].value == 570 for row in wb["Khata"].iter_rows(min_row=2))
    assert reports.build("pdf")[0][:4] == b"%PDF"
    assert "Sunita Devi" in "\n".join(c.text for t in Document(io.BytesIO(reports.build("docx")[0])).tables
                                       for row in t.rows for c in row.cells)
    assert len(Presentation(io.BytesIO(reports.build("pptx")[0])).slides) >= 7


def test_voice_asks_for_reports_and_calls():
    r = say("Aaj ka hisaab Excel mein bhejo")
    assert r["file"]["kind"] == "xlsx" and r["file"]["url"] == "/api/report/xlsx?period=today"
    r = engine.handle("মাসের রিপোর্ট ওয়ার্ডে দাও", "bn")
    assert r["file"]["kind"] == "docx" and "রিপোর্ট তৈরি" in r["reply_text"]
    r = say("Sunita ji ko call karo")
    assert r["call_url"] == "tel:+919000000003"
    r = say("Ramesh ko phone lagao")
    assert r["options"] == ["Ramesh Sharma", "Ramesh Verma"]
    assert say("Verma")["call_url"] == "tel:+919000000002"


def test_upi_link_and_qr(monkeypatch):
    from app import reports
    monkeypatch.setenv("SHOP_UPI_ID", "kirana@upi")
    r = say("Sunita ji ka baaki batao")
    assert r["upi"]["link"].startswith("upi://pay?pa=kirana%40upi") and "am=450" in r["upi"]["link"]
    assert reports.upi_qr_png(450)[:4] == b"\x89PNG"
    assert "UPI%3A%20kirana%40upi" in r["whatsapp_url"]


# ---------------------------------------------------------------- incoming payments
@pytest.fixture
def two_banks():
    db.add_account("SBI", "SBI", "kirana@sbi")
    db.add_account("HDFC", "HDFC", "kirana@hdfcbank")


def test_payment_is_stored_announced_and_offered_to_khata(two_banks):
    from app import payments
    start = db.last_payment_id()
    p = payments.record(500, account_upi="kirana@hdfcbank", method="tap",
                        payer_name="R SHARMA", payer_vpa="9000000001@ybl", ref="T1")
    assert p["account_label"] == "HDFC" and p["customer_id"] == 1
    assert payments.record(500, account_upi="kirana@hdfcbank", ref="T1") is None   # duplicate
    feed = engine.payment_feed(start, "hinglish")
    assert "Ramesh Sharma se 500 rupaye HDFC mein aaye" in feed["reply_text"]
    assert feed["options"] == ["Haan", "Nahi"]                                   # mark in khata?
    say("haan")
    assert db.customer(1)["balance_inr"] == 400 and db.payment(p["id"])["khata_txn_id"]


def test_payments_summary_by_bank_in_bengali(two_banks):
    from app import payments
    payments.record(300, account_upi="kirana@sbi", ref="A")
    payments.record(200, account_label="HDFC", ref="B")
    r = engine.handle("আজ কত পেমেন্ট এসেছে", "bn")
    assert "মোট 500 টাকা" in r["reply_text"] and "SBI: ₹300" in r["reply_text"]
    assert r["file"]["kind"] == "xlsx"


def test_payment_autosaves_excel(two_banks, tmp_path, monkeypatch):
    from openpyxl import load_workbook
    from app import payments
    import time
    monkeypatch.setenv("REPORTS_DIR", str(tmp_path))
    monkeypatch.setenv("AUTOSAVE_DELAY", "0.1")
    payments.record(240, account_upi="kirana@sbi", payer_name="Walk-in", ref="X")
    time.sleep(1)
    files = list(tmp_path.glob("bolkhata-*.xlsx"))
    assert files and load_workbook(files[0])["Payments"]["C2"].value == 240


def test_razorpay_signature():
    import hashlib, hmac, json, os
    from app import payments
    os.environ["RAZORPAY_WEBHOOK_SECRET"] = "s3cret"
    body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {
        "id": "pay_1", "amount": 12000, "method": "upi", "vpa": "x@upi", "notes": {}}}}}).encode()
    sig = hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert payments.verify_razorpay(body, sig) and not payments.verify_razorpay(body, "bad")
    assert payments.from_razorpay(json.loads(body))["amount"] == 120
    del os.environ["RAZORPAY_WEBHOOK_SECRET"]


def test_card_numbers_are_never_stored_and_bad_amounts_rejected(two_banks):
    from app import payments
    p = payments.record(100, account_label="SBI", method="card",
                        payer_name="paid with 4111 1111 1111 1111", ref="C1")
    assert "4111 1111" not in p["payer_name"] and p["payer_name"].endswith("XXXX1111")
    for bad in (0, -5, float("nan"), float("inf"), 10**9, "abc"):
        with pytest.raises(payments.PaymentError):
            payments.record(bad, account_label="SBI")


def test_rush_of_payments_is_announced_as_one_total(two_banks):
    from app import payments
    start = db.last_payment_id()
    for i in range(12):
        payments.record(10 + i, account_upi=["kirana@sbi", "kirana@hdfcbank"][i % 2], ref=f"R{i}")
    feed = engine.payment_feed(start, "hinglish")
    assert feed["reply_text"].startswith("12 payment aaye, kul 186 rupaye")
    assert len(feed["payments"]) == 12


def test_rush_with_a_matching_customer_does_not_crash(two_banks):
    from app import payments
    start = db.last_payment_id()
    for i in range(6):
        payments.record(50, account_upi="kirana@sbi", payer_vpa="9000000001@ybl", ref=f"M{i}")
    feed = engine.payment_feed(start, "bn")
    assert "6টি পেমেন্ট" in feed["reply_text"] and feed["expects_reply"]


def test_demo_data_makes_a_lived_in_shop(monkeypatch):
    monkeypatch.setenv("DEMO_DATA", "on")
    db.reset()
    st = db.state()
    assert len(st["customers"]) == 12
    assert {c["name"]: c["balance_inr"] for c in st["customers"]}["Ramesh Sharma"] == 900
    assert len(db.accounts()) == 3 and len(db.payments_since("0000")) > 10
    assert any(r["status"] == "pending" for r in st["restock"])
    for c in st["customers"]:
        assert c["balance_inr"] >= 0                       # nobody paid more than they owed
    r = engine.handle("Ramesh ji ka 240 rupaye udhaar likh lo")
    r = engine.handle("Sharma")
    assert "1,140" in r["reply_text"]                     # demo script still works
