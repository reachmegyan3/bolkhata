"""Conversation engine: turns parsed speech into safe ledger actions.

Safety rules from the BolKhata prompt:
- never save a guess: unclear speech -> "Samajh nahi aaya, phir se boliye"
- two customers match -> ask one clarifying question ("Ramesh Sharma ya Ramesh Verma?")
- amount missing -> ask only "Kitne rupaye likhun?"
- entry above ₹500 or confidence below 0.85 -> hold and ask "Haan ya nahi"
- "Galat hai, 210 karo" / "Last entry hatao" fix the latest entry and recompute balance
All arithmetic happens here, in code, never inside the LLM.
"""
import logging
import os
import time
from urllib.parse import quote

from . import db, hotel, inventory
from .i18n import LANGUAGES, lang_or_default, screen_and_voice, word
from .parser_hotel import parse_hotel
from .parser_llm import llm_enabled, parse_llm
from .parser_rules import first_amount, parse_rules
from .reports import KINDS, report_url, upi_id, upi_link
from .schemas import Parsed
from .translit import name_score, similar, skeleton, tokenize
from .vocab import (DONE_WORDS, EXPIRY_WORDS, QUERY, SUPPLIER_WORDS, HONORIFICS, MODE_CARD, MODE_CASH, MODE_UPI, NO, STOPWORDS,
                    UDHAAR, YES, _sk_set)

log = logging.getLogger("bolkhata.engine")

CONFIRM_ABOVE = int(os.getenv("CONFIRM_ABOVE_INR", "500"))
MIN_CONFIDENCE = float(os.getenv("MIN_CONFIDENCE", "0.85"))
SHOP = os.getenv("SHOP_NAME", "BolKhata Kirana Store")
PENDING_TTL = 90  # seconds a question stays open
BILL_TTL = 600    # a bill on the counter waits up to 10 minutes for payment
BILL_KINDS = {"bill_items", "bill_mode", "bill_cash", "bill_wait", "bill_customer"}

_pending: dict | None = None


def inr(n) -> str:
    """Indian digit grouping: 114000 -> 1,14,000."""
    n = int(round(n))
    s, sign = str(abs(n)), "-" if n < 0 else ""
    if len(s) <= 3:
        return sign + s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join(groups + [tail])


class Reply:
    def __init__(self, transcript: str, lang: str):
        self.transcript = transcript
        self.lang = lang_or_default(lang)
        self.screen: list[str] = []
        self.voice: list[str] = []
        self.options: list[str] = []
        self.expects = False
        self.whatsapp_url: str | None = None
        self.whatsapp_requested = False
        self.parsed: Parsed | None = None
        self.parser = None
        self.file: dict | None = None      # report to open / share (Excel, PDF, Word, PowerPoint)
        self.call_url: str | None = None   # tel: link for the phone dialer
        self.upi: dict | None = None       # UPI pay link + QR for collecting dues
        self.bill: dict | None = None      # bill on the counter / just completed
        self.purchase: dict | None = None  # stock-in just saved
        self.stay: dict | None = None      # hotel guest stay
        self.hotel: dict | None = None     # hotel day report
        self.businesses: list | None = None

    def add(self, key: str, front: bool = False, voice: dict | None = None, **kw):
        roman, deva = screen_and_voice(key, self.lang)
        kw_screen = {k: inr(v) if isinstance(v, (int, float)) else v for k, v in kw.items()}
        kw_voice = {k: str(int(round(v))) if isinstance(v, (int, float)) else v
                    for k, v in kw.items()}
        kw_voice.update(voice or {})   # e.g. say "bill 7" instead of "BK-2026-0007"
        if front:
            self.screen.insert(0, roman.format(**kw_screen))
            self.voice.insert(0, deva.format(**kw_voice))
        else:
            self.screen.append(roman.format(**kw_screen))
            self.voice.append(deva.format(**kw_voice))

    def ask(self, key: str, options: list[str], **kw):
        self.add(key, **kw)
        self.options = options
        self.expects = True

    def out(self) -> dict:
        return {
            "transcript": self.transcript,
            "parsed": self.parsed.model_dump() if self.parsed else None,
            "parser": self.parser,
            "reply_text": " ".join(self.screen),
            "reply_speech": " ".join(self.voice),
            "lang": self.lang,
            "reply_lang": LANGUAGES[self.lang]["browser"],
            "expects_reply": self.expects,
            "options": self.options,
            "whatsapp_url": self.whatsapp_url,
            "whatsapp_requested": self.whatsapp_requested,
            "file": self.file,
            "call_url": self.call_url,
            "upi": self.upi,
            "bill": self.bill,
            "purchase": self.purchase,
            "stay": self.stay,
            "hotel": self.hotel,
            "businesses": self.businesses,
            "command": getattr(self, "hotel_cmd", None),
            "state": state_for(self.lang),
        }


# ---------------------------------------------------------------- helpers
def state_for(lang: str) -> dict:
    """Ledger state plus a WhatsApp reminder link per customer, in the day's language."""
    st = db.state()
    for c in st["customers"]:
        msg = word("wa_reminder", lang).format(name=c["name"], bal=inr(c["balance_inr"]), shop=SHOP)
        c["reminder_url"] = _wa_url(c["phone"], msg)
        c["upi"] = _upi_for(c["balance_inr"])
    st["retail"] = inventory.summary_json()
    ab = st["retail"]["active_bill"]
    st["retail"]["active_upi"] = _upi_for(int(round(ab["due_inr"]))) if ab and \
        ab["status"] == "awaiting_payment" and ab["payment_mode"] == "upi" else None
    st["hotel"] = hotel.summary_json()
    return st



def _wa_url(phone: str | None, message: str) -> str:
    if upi_id():
        message += f"\nUPI: {upi_id()}"
    return f"https://wa.me/{phone or ''}?text={quote(message)}"


def _upi_for(amount: int) -> dict | None:
    """Pay-now QR for the default account; other accounts listed so the shopkeeper can switch."""
    if not upi_id() or amount <= 0:
        return None
    return {"link": upi_link(amount), "qr": f"/api/upi-qr?amount={int(amount)}", "id": upi_id(),
            "amount": int(amount),
            "accounts": [{"id": a["id"], "label": a["label"], "upi_id": a["upi_id"],
                          "qr": f"/api/upi-qr?amount={int(amount)}&account_id={a['id']}",
                          "link": upi_link(amount, account_id=a["id"])} for a in db.accounts()]}


def _items_text(items: list[dict]) -> str:
    parts = []
    for it in items:
        qty = it.get("qty")
        if qty:
            q = int(qty) if float(qty).is_integer() else qty
            parts.append(f"{q} {it.get('unit') or ''} {it['name']}".replace("  ", " "))
        else:
            parts.append(it["name"])
    return ", ".join(parts)


def resolve_customers(name: str | None) -> list[dict]:
    """Best-matching customers for a spoken name ("Ramesh" -> both Rameshes)."""
    if not name:
        return []
    words = [t for t in tokenize(name) if skeleton(t) not in HONORIFICS]
    scored = []
    for c in db.customers():
        # each part of the customer's name takes its best-matching spoken word
        score = sum(max((name_score(w, part) for w in words), default=0)
                    for part in c["name"].split())
        if score > 0:
            scored.append((score, c))
    if not scored:
        return []
    best = max(sc for sc, _ in scored)
    return [c for sc, c in scored if sc == best]


def _spoken_name(text: str) -> str | None:
    words = [t for t in tokenize(text) if skeleton(t) not in STOPWORDS and not t.isdigit()]
    return " ".join(w.title() for w in words[:2]) or None


def _yes_no(r: Reply) -> list[str]:
    return [word("yes", r.lang), word("no", r.lang)]


def _set_pending(kind: str, draft: dict):
    global _pending
    ttl = BILL_TTL if kind in BILL_KINDS else PENDING_TTL
    _pending = {"kind": kind, "draft": draft, "expires": time.time() + ttl}


def _clear_pending():
    global _pending
    _pending = None


def _ask_choice(draft: dict, matches: list[dict], r: Reply):
    draft["choices"] = matches
    _set_pending("choose_customer", draft)
    names = [c["name"] for c in matches]
    or_screen, or_voice = screen_and_voice("or", r.lang)
    r.screen.append(f" {or_screen} ".join(names) + "?")
    r.voice.append(f" {or_voice} ".join(names) + "?")
    r.options, r.expects = names, True


# ---------------------------------------------------------------- actions
def _finalize(draft: dict, r: Reply):
    """Ask whatever is still missing, otherwise save the entry."""
    if draft.get("query"):
        return _answer_query(draft, r)
    if draft.get("call"):
        return _answer_call(draft, r)
    ttype = draft["ttype"]
    if ttype in ("udhaar", "payment") and not draft.get("customer"):
        said = draft.get("said_name")
        matches = resolve_customers(said)
        if len(matches) == 1:
            draft["customer"] = matches[0]
        elif len(matches) > 1:
            return _ask_choice(draft, matches, r)
        elif said:
            if draft.get("amount") is None:
                _set_pending("ask_amount", draft)
                return r.ask("ask_amount", [])
            draft["new_name"] = said
            _set_pending("new_customer", draft)
            return r.ask("new_customer", _yes_no(r), name=said, amt=draft["amount"])
        else:
            _set_pending("ask_customer", draft)
            return r.ask("ask_customer", [])
    if draft.get("amount") is None:
        _set_pending("ask_amount", draft)
        return r.ask("ask_amount", [])
    if not draft.get("confirmed") and (
            draft["amount"] > CONFIRM_ABOVE or draft.get("confidence", 1) < MIN_CONFIDENCE):
        _set_pending("confirm", draft)
        name = draft["customer"]["name"] if draft.get("customer") else ""
        return r.ask(f"confirm_{ttype}", _yes_no(r), name=name, amt=draft["amount"])
    _commit(draft, r)


def _commit(draft: dict, r: Reply):
    _clear_pending()
    c = draft.get("customer")
    t = db.add_transaction(c["id"] if c else None, draft["ttype"], draft.get("items", []),
                           draft["amount"], draft.get("raw"), draft.get("note"))
    if draft.get("payment_id"):
        db.link_payment(draft["payment_id"], t["id"])
    if not c:
        r.add("cash", amt=t["amount_inr"])
        return
    c = db.customer(c["id"])
    bal = c["balance_inr"]
    if draft["ttype"] == "udhaar":
        r.add("udhaar", name=c["name"], amt=t["amount_inr"], bal=bal)
        what = _items_text(draft.get("items", [])) or "-"
        msg = word("wa_udhaar", r.lang).format(name=c["name"], what=what, amt=inr(t["amount_inr"]),
                                               bal=inr(bal), shop=SHOP)
    else:
        r.add("payment", name=c["name"], amt=t["amount_inr"], bal=bal)
        msg = word("wa_payment", r.lang).format(name=c["name"], amt=inr(t["amount_inr"]),
                                                bal=inr(bal), shop=SHOP)
    r.whatsapp_url = _wa_url(c["phone"], msg)
    if draft.get("wants_whatsapp"):
        r.whatsapp_requested = True
        r.add("whatsapp")


def _answer_query(draft: dict, r: Reply):
    _clear_pending()
    c = db.customer(draft["customer"]["id"])
    r.add("balance", name=c["name"], bal=c["balance_inr"])
    msg = word("wa_reminder", r.lang).format(name=c["name"], bal=inr(c["balance_inr"]), shop=SHOP)
    r.whatsapp_url = _wa_url(c["phone"], msg)
    r.upi = _upi_for(c["balance_inr"])
    if draft.get("wants_whatsapp"):
        r.whatsapp_requested = True
        r.add("whatsapp")


def _payments_summary(r: Reply, period: str = "today"):
    from .reports import _period_start
    pays = db.payments_since(_period_start(period))
    if not pays:
        r.add("pay_none")
        return
    by_acc: dict[str, int] = {}
    for p in pays:
        by_acc[p["account_label"]] = by_acc.get(p["account_label"], 0) + p["amount_inr"]
    r.add("pay_summary", n=len(pays), total=sum(by_acc.values()))
    r.screen.append(" · ".join(f"{a}: ₹{inr(v)}" for a, v in by_acc.items()))
    r.voice.append(", ".join(f"{a} {v}" for a, v in by_acc.items()))
    r.file = {"url": f"/api/report/xlsx?period={period}", "kind": "xlsx", "label": "Excel"}


def payment_feed(after_id: int, lang: str) -> dict:
    """New payments since `after_id`, announced in the day's language. If the payer is a
    customer who owes money, BolKhata asks once whether to mark it in the khata."""
    r = Reply("", lang)
    items = db.payments_after(after_id)
    # payments that completed a bill on the counter: announce the bill, close its question
    for p in items:
        if p.get("bill_id"):
            b = inventory.bill(p["bill_id"])
            if b and b["bill_no"]:
                if _pending and _pending["draft"].get("bid") == b["id"]:
                    _clear_pending()
                _bill_done(b, r)
    items_plain = [p for p in items if not p.get("bill_id")]
    if len(items_plain) > 3:    # rush: say the total, not 20 separate sentences
        r.add("pay_batch", n=len(items_plain), total=sum(p["amount_inr"] for p in items_plain))
    for p in (items_plain if len(items_plain) <= 3 else []):
        if p["customer_name"]:
            r.add("payment_in_from", name=p["customer_name"], amt=p["amount_inr"],
                  account=p["account_label"])
        else:
            r.add("payment_in", amt=p["amount_inr"], account=p["account_label"])
    # offer to update the khata for the latest matched payment (never automatically)
    for p in reversed(items_plain):
        c = db.customer(p["customer_id"]) if p["customer_id"] else None
        if c and c["balance_inr"] > 0 and not p["khata_txn_id"] and not _pending:
            draft = {"ttype": "payment", "customer": c, "amount": p["amount_inr"],
                     "raw": f"UPI {p['ref'] or ''} via {p['account_label']}".strip(),
                     "payment_id": p["id"],
                     "note": f"{p['method'].upper()} · {p['account_label']}"}
            _set_pending("confirm", draft)
            r.ask("confirm_payment", _yes_no(r), name=c["name"], amt=p["amount_inr"])
            break
    out = r.out()
    out["payments"] = items
    out["last_id"] = items[-1]["id"] if items else after_id
    return out


def _answer_call(draft: dict, r: Reply):
    _clear_pending()
    c = db.customer(draft["customer"]["id"])
    if c["phone"]:
        r.call_url = f"tel:+{c['phone'].lstrip('+')}"
        r.add("calling", name=c["name"])
    else:
        r.add("no_phone", name=c["name"])


# ---------------------------------------------------------------- retail: bills and stock
DONE = DONE_WORDS | _sk_set(["mila", "mile", "mili", "received", "paid", "aa gaya", "mil gaya",
                             "পেয়েছি", "পেলাম", "ମିଳିଲା", "వచ్చింది", "வந்தது", "मिळाले",
                             "મળ્યા", "ಬಂತು", "मिला", "मिल", "हो", "गया"])
CANCEL = _sk_set(["cancel", "radd", "raddh", "cancelled", "रद्द", "रद", "বাতিল", "ବାତିଲ",
                  "రద్దు", "ரத்து", "ರದ್ದು", "રદ", "kensel"])
NEW_WORDS = _sk_set(["naya", "nayi", "naye", "new", "নতুন", "ନୂଆ", "కొత్త", "புதிய", "नवीन",
                     "નવું", "ಹೊಸ", "नया", "नई"])
MODE_OPTIONS = ["Cash", "UPI", "Card", "Udhaar"]


def _num(q) -> str:
    q = float(q or 0)
    return str(int(q)) if q.is_integer() else f"{q:g}"


def _mode_of(S: set) -> str | None:
    if S & UDHAAR:
        return "udhaar"
    if S & MODE_UPI:
        return "upi"
    if S & MODE_CARD:
        return "card"
    if S & MODE_CASH:
        return "cash"
    return None


def _to_products(items: list[dict], r: Reply) -> list[tuple[dict, float]]:
    """Spoken items -> shop products (with simple gram/ml conversion)."""
    out = []
    for it in items:
        p = inventory.product_by_name(it["name"])
        if not p:
            r.add("unknown_item", item=it["name"])
            continue
        qty = float(it.get("qty") or 1)
        unit = (it.get("unit") or "").lower()
        if unit in ("g", "gm", "gram", "grams") and p["unit"] == "kg":
            qty /= 1000
        elif unit in ("ml",) and p["unit"] in ("litre", "liter", "l"):
            qty /= 1000
        out.append((p, qty))
    return out


def _bill_recent(b: dict) -> bool:
    from datetime import datetime
    try:
        age = (db.now() - datetime.fromisoformat(b["created_at"])).total_seconds()
    except Exception:
        return True
    return age < BILL_TTL


def _bill_kind(b: dict) -> str:
    """Which question a bill on the counter is waiting for."""
    if not b["items"]:
        return "bill_items"
    if b["status"] == "awaiting_payment":
        return "bill_cash" if b["payment_mode"] == "cash" else "bill_wait"
    return "bill_mode"


def _add_items(b: dict, items: list[dict], r: Reply) -> dict:
    for p, qty in _to_products(items, r):
        for name in inventory.add_to_bill(b["id"], p["id"], qty):
            left = inventory.product_by_name(name)
            r.add("stock_warn", item=name, qty=_num(left["stock_qty"]) if left else "0")
    return inventory.bill(b["id"])


def _bill_ask_mode(b: dict, r: Reply):
    r.bill = b
    r.ask("bill_total", MODE_OPTIONS, n=len(b["items"]), total=b["total_inr"])
    _set_pending("bill_mode", {"bid": b["id"]})


def _bill_done(b: dict, r: Reply):
    """The bill exists only now: full payment received (or written as udhaar)."""
    _clear_pending()
    r.bill = b
    short_no = str(int(b["bill_no"].split("-")[-1]))
    if b["status"] == "udhaar":
        r.add("bill_udhaar", no=b["bill_no"], total=b["total_inr"],
              name=b.get("customer_name") or "", voice={"no": short_no})
    else:
        r.add("bill_paid", no=b["bill_no"], total=b["total_inr"], voice={"no": short_no})
        if b.get("change_inr"):
            r.add("bill_change", change=b["change_inr"])
    r.file = {"url": f"/api/bills/{b['id']}/pdf", "kind": "pdf", "label": "Bill"}
    lines = "\n".join(f"{_num(i['qty'])} {i['unit']} {i['name']}: ₹{inr(i['amount_inr'])}"
                      for i in b["items"])
    msg = (f"{SHOP}\nBill {b['bill_no']}\n{lines}\nTotal: ₹{inr(b['total_inr'])}"
           f" ({(b['payment_mode'] or '').upper()})\nThank you!")
    r.whatsapp_url = _wa_url(b.get("customer_phone"), msg)


def _bill_cash(b: dict, amount: float, r: Reply):
    b = inventory.receive(b["id"], amount)
    if b["status"] == "paid":
        return _bill_done(b, r)
    r.bill = b
    r.ask("bill_short", [], short=b["due_inr"])
    _set_pending("bill_cash", {"bid": b["id"]})


def _bill_udhaar(b: dict, said_name: str | None, r: Reply, choices: list[dict] | None = None):
    matches = resolve_customers(said_name) if said_name else []
    if choices:
        ids = {c["id"] for c in choices}
        matches = [c for c in matches if c["id"] in ids] or ([] if said_name else choices)
    if len(matches) == 1:
        inventory.set_mode(b["id"], "udhaar")
        return _bill_done(inventory.to_khata(b["id"], matches[0]), r)
    r.bill = b
    if len(matches) > 1:
        _set_pending("bill_customer", {"bid": b["id"], "choices": matches})
        names = [c["name"] for c in matches]
        or_screen, or_voice = screen_and_voice("or", r.lang)
        r.screen.append(f" {or_screen} ".join(names) + "?")
        r.voice.append(f" {or_voice} ".join(names) + "?")
        r.options, r.expects = names, True
        return
    if said_name:
        r.add("no_such_customer", name=said_name)
    _set_pending("bill_customer", {"bid": b["id"]})
    r.ask("ask_customer", [])


def _bill_set_mode(b: dict, mode: str, r: Reply, paid: float | None = None,
                   said_name: str | None = None):
    if mode == "udhaar":
        return _bill_udhaar(b, said_name, r)
    b = inventory.set_mode(b["id"], mode)
    r.bill = b
    if mode == "cash":
        if paid:
            return _bill_cash(b, paid, r)
        _set_pending("bill_cash", {"bid": b["id"]})
        return r.ask("bill_cash_ask", [], total=b["due_inr"])
    _set_pending("bill_wait", {"bid": b["id"]})
    if mode == "upi":
        r.upi = _upi_for(int(round(b["due_inr"])))
        r.ask("bill_upi", ["Payment mila"], total=b["due_inr"])
    else:
        r.ask("bill_card", ["Payment mila"], total=b["due_inr"])


def _bill_start(p: Parsed, raw: str, r: Reply):
    S = {skeleton(t) for t in tokenize(raw)}
    b = inventory.active_bill()
    if S & CANCEL and not p.items:
        _clear_pending()
        if b:
            inventory.cancel_bill(b["id"])
        return r.add("bill_cancelled")
    if b and (S & NEW_WORDS or not _bill_recent(b) or b["paid_inr"] > 0):
        inventory.cancel_bill(b["id"])
        b = None
    b = b or inventory.new_bill(raw)
    b = _add_items(b, [i.model_dump() for i in p.items], r)
    if not b["items"]:
        r.bill = b
        _set_pending("bill_items", {"bid": b["id"]})
        return r.ask("bill_ask_items", [])
    if p.bill_mode:
        return _bill_set_mode(b, p.bill_mode, r, p.paid_inr, p.customer_name)
    _bill_ask_mode(b, r)


def _answer_bill(kind: str, draft: dict, text: str, r: Reply) -> bool:
    b = inventory.bill(draft["bid"])
    if not b or b["status"] not in ("open", "awaiting_payment"):
        _clear_pending()
        return False
    toks = tokenize(text)
    S = {skeleton(t) for t in toks}
    amount = first_amount(text)
    fresh = parse_rules(text, [c["name"] for c in db.customers()],
                        [x["name"] for x in inventory.products()])
    if S & CANCEL and amount is None:
        inventory.cancel_bill(b["id"])
        _clear_pending()
        r.add("bill_cancelled")
        return True
    if kind == "bill_customer":
        said = fresh.customer_name or _spoken_name(text)
        if S & NO and not said:
            return False
        _bill_udhaar(b, said, r, draft.get("choices"))
        return True
    mode = _mode_of(S)
    if fresh.items and kind in ("bill_items", "bill_mode") and not (mode and not fresh.items):
        b = _add_items(b, [i.model_dump() for i in fresh.items], r)
        if b["items"]:
            if mode:
                _bill_set_mode(b, mode, r, amount if mode == "cash" else None, fresh.customer_name)
            else:
                _bill_ask_mode(b, r)
        else:
            r.bill = b
            _set_pending("bill_items", {"bid": b["id"]})
            r.ask("bill_ask_items", [])
        return True
    if not b["items"]:
        return False
    if mode and kind in ("bill_mode", "bill_cash", "bill_wait"):
        _bill_set_mode(b, mode, r, amount if mode == "cash" else None, fresh.customer_name)
        return True
    if kind == "bill_cash" and amount:
        _bill_cash(b, amount, r)
        return True
    if kind == "bill_mode" and amount:          # "500 diye" = cash handed over
        b = inventory.set_mode(b["id"], "cash")
        _bill_cash(b, amount, r)
        return True
    if kind == "bill_wait" and S & DONE:
        # the biller confirms the UPI / card payment arrived on the speaker or machine
        _bill_done(inventory.receive(b["id"], b["due_inr"]), r)
        return True
    return False


def _resume_bill() -> None:
    """A bill still on the counter keeps listening for its payment, even after other commands."""
    if _pending:
        return
    b = inventory.active_bill()
    if b and _bill_recent(b):
        _set_pending(_bill_kind(b), {"bid": b["id"]})


def _stock_query(p: Parsed, r: Reply):
    if p.items:
        for prod, _ in _to_products([i.model_dump() for i in p.items], r):
            r.add("stock_level", item=prod["name"], qty=_num(prod["stock_qty"]), unit=prod["unit"])
        return
    low = inventory.low_stock()
    if not low:
        return r.add("low_none")
    r.add("low_list", items=", ".join(f"{x['name']} {_num(x['stock_qty'])} {x['unit']}" for x in low))


def _stock_in(p: Parsed, raw: str, r: Reply):
    gstin = p.gstin
    if gstin and not inventory.gstin_valid(gstin):
        r.add("gstin_bad")
        gstin = None
    draft = {"supplier": p.supplier_name, "gstin": gstin, "invoice_no": p.invoice_no,
             "items": [{"product": prod["name"], "qty": qty, "unit": prod["unit"]}
                       for prod, qty in _to_products_or_new([i.model_dump() for i in p.items])],
             "total": p.amount_inr, "paid": p.paid_inr or 0, "mode": p.bill_mode, "raw": raw}
    _stock_in_next(draft, r)


def _to_products_or_new(items: list[dict]) -> list[tuple[dict, float]]:
    """Stock-in may bring products the shop never had: keep the spoken name."""
    out = []
    for it in items:
        p = inventory.product_by_name(it["name"]) or {"name": it["name"], "unit": it.get("unit") or "piece"}
        out.append((p, float(it.get("qty") or 1)))
    return out


def _stock_in_next(draft: dict, r: Reply):
    known = inventory.supplier_by_name(draft["supplier"]) if draft.get("supplier") else None
    if known:
        draft["supplier"] = known["name"]
    if not draft.get("supplier"):
        _set_pending("stock_in_supplier", draft)
        return r.ask("stock_in_ask_supplier", [])
    if not draft.get("total"):
        _set_pending("stock_in_total", draft)
        return r.ask("ask_amount", [])
    items = ", ".join(f"{_num(i['qty'])} {i['unit']} {i['product']}" for i in draft["items"]) or "maal"
    _set_pending("stock_in_confirm", draft)
    r.ask("stock_in_confirm", _yes_no(r), supplier=draft["supplier"], items=items,
          total=draft["total"], paid=draft["paid"])


def _stock_in_save(draft: dict, r: Reply):
    _clear_pending()
    pur = inventory.add_purchase(draft["supplier"], draft["items"], draft["total"], draft["paid"],
                                 draft.get("mode"), draft.get("invoice_no"), draft.get("gstin"),
                                 draft.get("raw"))
    r.purchase = pur
    due = max(0, (pur.get("total_inr") or 0) - (pur.get("paid_inr") or 0))
    r.add("stock_in_done", supplier=pur.get("supplier_name") or draft["supplier"], due=due)
    try:
        from .payments import autosave
        autosave()
    except Exception:
        pass


def _answer_stock_in(kind: str, draft: dict, text: str, r: Reply) -> bool:
    S = {skeleton(t) for t in tokenize(text)}
    yes, no = bool(S & YES), bool(S & NO)
    amount = first_amount(text)
    if kind == "stock_in_confirm":
        if yes and not no:
            _stock_in_save(draft, r)
        elif no:
            _clear_pending()
            r.add("cancelled")
        else:
            return False
        return True
    if no and amount is None and kind != "stock_in_supplier":
        _clear_pending()
        r.add("cancelled")
        return True
    if kind == "stock_in_total":
        if amount is None:
            return False
        draft["total"] = amount
    elif kind == "stock_in_supplier":
        if no and not yes and len(tokenize(text)) <= 2:
            _clear_pending()
            r.add("cancelled")
            return True
        words = [t for t in tokenize(text) if skeleton(t) not in STOPWORDS and not t.isdigit()]
        if not words:
            return False
        draft["supplier"] = " ".join(w.title() for w in words[:4])
    _stock_in_next(draft, r)
    return True


# ---------------------------------------------------------------- hotel desk and the owner's questions
def _hotel_for(name: str | None) -> dict | None:
    if name:
        b = next((x for x in hotel.businesses() if x["name"] == name), None)
        if b:
            return b
    hs = hotel.hotels()
    return hs[0] if hs else None


def _room(h: dict | None, number: str, r: Reply) -> dict | None:
    room = hotel.room_by_number(number, h["id"] if h else None)
    if not room:
        r.add("hotel_no_room", room=number)
    return room


def _hotel_execute(cmd: dict, raw: str, r: Reply):
    intent = cmd["intent"]
    if intent == "business_summary":
        return _business_summary(r)
    h = _hotel_for(cmd.get("business"))
    if intent == "hotel_checkin":
        room = _room(h, cmd["room"], r)
        if not room:
            return
        if room["stay_id"]:
            return r.add("hotel_occupied", room=room["number"], guest=room["guest_name"])
        if not cmd.get("guest"):
            _set_pending("hotel_guest", cmd)
            return r.ask("hotel_need_guest", [])
        s = hotel.check_in(room["number"], cmd["guest"], cmd.get("nights") or 1, room["business_id"],
                           rate=cmd.get("rate"), advance=cmd.get("advance") or 0,
                           advance_mode=cmd.get("advance_mode"))
        r.stay = s
        r.add("hotel_checkin_done", room=s["room_number"], guest=s["guest_name"], nights=s["nights"],
              rate=s["rate_inr"])
        if s["advance_inr"]:
            r.add("hotel_advance", advance=s["advance_inr"])
        return
    if intent in ("hotel_service", "hotel_checkout", "hotel_room"):
        room = _room(h, cmd["room"], r)
        if not room:
            return
        if not room["stay_id"]:
            return r.add("hotel_no_stay", room=room["number"])
        sid = room["stay_id"]
        if intent == "hotel_service":
            added = []
            for x in cmd["services"]:
                try:
                    hotel.add_service(sid, x["name"], x["qty"] or 1, x.get("amount"))
                    added.append(f"{_num(x['qty'] or 1)} {x['name']}")
                except ValueError:
                    r.add("unknown_item", item=x["name"])
            s = hotel.stay(sid)
            r.stay = s
            if added:
                r.add("hotel_service_added", room=room["number"], items=", ".join(added), total=s["total_inr"])
            return
        if intent == "hotel_room":
            s = hotel.stay(sid)
            r.stay = s
            r.add("hotel_room_status", room=room["number"], guest=s["guest_name"], nights=s["nights"],
                  total=s["total_inr"], advance=s["advance_inr"], due=s["due_inr"])
            if s["services"]:
                r.screen.append(" · ".join(f"{_num(x['qty'])} {x['name']} ₹{inr(x['amount_inr'])}"
                                           for x in s["services"]))
            return
        # checkout: the final bill, gated on full payment like the counter
        b = hotel.checkout(sid)
        r.stay = hotel.stay(sid)
        if b["status"] == "paid":
            r.add("hotel_already_paid", room=room["number"], total=b["total_inr"])
            return _bill_done(b, r)
        r.bill = b
        r.ask("hotel_checkout_due", MODE_OPTIONS, room=room["number"], total=b["total_inr"],
              advance=b["paid_inr"], due=b["due_inr"])
        _set_pending("bill_mode", {"bid": b["id"]})
        return
    if intent == "hotel_report":
        return _hotel_report(h, cmd.get("what") or "all", r)


def _hotel_report(h: dict | None, what: str, r: Reply):
    rep = hotel.day_report(h["id"] if h else None)
    name = h["name"] if h else "Hotel"
    r.hotel = rep
    if what in ("all", "checkins", "checkouts"):
        r.add("hotel_report", hotel=name, ins=len(rep["checkins"]), outs=len(rep["checkouts"]),
              rooms=rep["rooms"], occ=rep["occupied"])
    if what in ("all", "staying", "checkins"):
        if rep["staying"]:
            r.add("hotel_staying", list=", ".join(f"{s['room_number']} {s['guest_name']}"
                                                  for s in rep["staying"]))
        elif what == "staying":
            r.add("hotel_none_staying")
    if what in ("all", "services"):
        if rep["services"]:
            groups: dict[str, list] = {}
            for x in rep["services"]:
                g = groups.setdefault(x["name"], [0, 0])
                g[0] += x["qty"]
                g[1] += x["amount_inr"]
            r.add("hotel_services", list=", ".join(f"{_num(q)} {n} ₹{inr(a)}" for n, (q, a) in groups.items()),
                  total=sum(a for _, a in groups.values()),
                  voice={"list": ", ".join(f"{_num(q)} {n} {int(round(a))}" for n, (q, a) in groups.items())})
        elif what == "services":
            r.add("hotel_no_services")
    if what in ("all", "payments", "checkouts"):
        if rep["checkouts"]:
            parts = []
            for s in rep["checkouts"]:
                b = s.get("bill") or {}
                parts.append(f"{s['room_number']} {s['guest_name']} {(b.get('payment_mode') or '').upper()} "
                             f"₹{inr(b.get('total_inr') or 0)}")
            r.add("hotel_paid", list=", ".join(parts), total=rep["revenue_inr"],
                  voice={"list": ", ".join(p.replace("₹", "").replace(",", "") for p in parts)})
        elif what in ("payments", "checkouts"):
            r.add("hotel_no_checkout")


def _business_summary(r: Reply):
    """Owner of many businesses: today's sales of each one, then the total."""
    day = db.now().date().isoformat()
    rows = []
    for b in hotel.businesses():
        total = sum(x["total_inr"] for x in inventory.bills_since(day)
                    if x.get("business_id", 1) == b["id"] and x["status"] in ("paid", "udhaar"))
        if b["id"] == 1:   # cash entries spoken directly into the khata (not through a bill)
            total += sum(t["amount_inr"] for t in db.state()["transactions"]
                         if t["type"] == "cash" and t["created_at"][:10] == day
                         and not (t.get("note") or "").startswith("Bill"))
        rows.append((b["name"], total))
    r.add("biz_total", total=sum(t for _, t in rows))
    r.screen.append(" · ".join(f"{n}: ₹{inr(t)}" for n, t in rows))
    r.voice.append(", ".join(f"{n} {int(round(t))}" for n, t in rows))
    r.businesses = [{"name": n, "total_inr": t} for n, t in rows]


def _owner_extras(text: str, r: Reply) -> bool:
    """Expiry list, supplier dues, paying a supplier by voice."""
    S = {skeleton(t) for t in tokenize(text)}
    amount = first_amount(text)
    if S & EXPIRY_WORDS and amount is None:
        soon = inventory.expiring(30)
        if not soon:
            r.add("expiry_none")
        else:
            r.add("expiry_list", items=", ".join(f"{e['name']} {_num(e['qty_left'])} {e['unit']} "
                                                 f"({e['expiry_date'][8:10]}/{e['expiry_date'][5:7]})"
                                                 for e in soon))
        return True
    if S & SUPPLIER_WORDS and amount is None and S & QUERY:
        dues = [x for x in inventory.suppliers() if x["due_inr"] > 0]
        r.add("supplier_dues", items=", ".join(f"{x['name']} ₹{inr(x['due_inr'])}" for x in dues) or "-",
              voice={"items": ", ".join(f"{x['name']} {int(round(x['due_inr']))}" for x in dues) or "-"})
        return True
    if amount and parse_rules(text, [c["name"] for c in db.customers()],
                              [x["name"] for x in inventory.products()]).intent == "transaction":
        sup = inventory.supplier_by_name(text)
        if sup and not resolve_customers(sup["name"]):
            s = inventory.pay_supplier(sup["id"], amount, _mode_of(S) or "cash", text)
            r.add("supplier_paid", supplier=s["name"], amt=amount, due=max(0, s["due_inr"]))
            try:
                from .payments import autosave
                autosave()
            except Exception:
                pass
            return True
    return False


def _execute(p: Parsed, raw: str, r: Reply):
    restocked = []
    if p.restock_item:
        for name in [s.strip() for s in p.restock_item.split(",") if s.strip()]:
            db.add_restock(name)
            restocked.append(name)

    if p.intent == "transaction":
        draft = {
            "ttype": p.transaction_type or ("udhaar" if p.customer_name else "cash"),
            "said_name": p.customer_name,
            "items": [i.model_dump() for i in p.items],
            "amount": p.amount_inr,
            "confidence": p.confidence,
            "raw": raw,
            "wants_whatsapp": p.wants_whatsapp,
        }
        if draft["ttype"] == "cash" and p.customer_name:
            matches = resolve_customers(p.customer_name)
            draft["customer"] = matches[0] if len(matches) == 1 else None
        _finalize(draft, r)
    elif p.intent == "query_balance":
        if p.wants_today_total:
            s = db.today_summary()
            r.add("today", cash=s["cash"], udhaar=s["udhaar"], paid=s["payment"])
        draft = {"query": True, "wants_whatsapp": p.wants_whatsapp}
        matches = resolve_customers(p.customer_name)
        if len(matches) == 1:
            draft["customer"] = matches[0]
            _answer_query(draft, r)
        elif len(matches) > 1:
            _ask_choice(draft, matches, r)
        elif p.customer_name:
            r.add("no_such_customer", name=p.customer_name)
        else:
            _set_pending("ask_customer", draft)
            r.ask("ask_customer_query", [])
    elif p.intent == "bill":
        _bill_start(p, raw, r)
    elif p.intent == "stock_in":
        _stock_in(p, raw, r)
    elif p.intent == "stock_query":
        _stock_query(p, r)
    elif p.intent == "export" and p.export_kind in KINDS:
        url = report_url(p.export_kind, p.export_period)
        r.file = {"url": url, "kind": p.export_kind, "label": KINDS[p.export_kind][1]}
        r.add("report_ready", kind=KINDS[p.export_kind][1])
    elif p.intent == "payments_summary":
        _payments_summary(r, p.export_period or "today")
    elif p.intent == "call":
        draft = {"call": True}
        matches = resolve_customers(p.customer_name)
        if len(matches) == 1:
            draft["customer"] = matches[0]
            _answer_call(draft, r)
        elif len(matches) > 1:
            _ask_choice(draft, matches, r)
        else:
            r.add("no_such_customer", name=p.customer_name or "?")
    elif p.intent == "query_today":
        s = db.today_summary()
        r.add("today", cash=s["cash"], udhaar=s["udhaar"], paid=s["payment"])
    elif p.intent in ("correct_last", "undo_last"):
        t = db.latest_transaction()
        if not t:
            r.add("nothing_to_fix")
        elif p.intent == "correct_last" and p.amount_inr:
            old = t["amount_inr"]
            t = db.update_amount(t["id"], p.amount_inr, f"corrected from {old}")
            r.add("corrected", old=old, new=t["amount_inr"])
        elif p.intent == "correct_last":
            r.ask("ask_amount", [])
            _set_pending("fix_amount", {"tid": t["id"]})
            return
        else:
            db.delete_transaction(t["id"])
            r.add("undone")
        if t and t.get("customer_id"):
            c = db.customer(t["customer_id"])
            r.add("bal_after", name=c["name"], bal=c["balance_inr"])
    elif not restocked:
        r.ask("not_understood", [])

    if restocked:
        r.add("restock", front=r.expects, item=", ".join(restocked))


def _answer_pending(text: str, r: Reply) -> bool:
    """Treat the utterance as the answer to the open question. False = it's a new command."""
    kind, draft = _pending["kind"], _pending["draft"]
    # a complete new command ("Sunita ke khate mein 300 likho") is not an answer
    fresh = parse_rules(text, [c["name"] for c in db.customers()],
                        [x["name"] for x in inventory.products()])
    if (fresh.intent == "transaction" and fresh.amount_inr is not None and fresh.customer_name
            and len(tokenize(text)) >= 3) or fresh.intent in ("undo_last", "query_today"):
        return False
    if fresh.intent in ("stock_in", "stock_query", "export", "payments_summary", "call"):
        return False
    if kind in BILL_KINDS:
        if fresh.intent == "bill":
            return False
        return _answer_bill(kind, draft, text, r)
    if kind.startswith("stock_in"):
        return _answer_stock_in(kind, draft, text, r)
    if kind == "hotel_guest":
        words = [t for t in tokenize(text) if skeleton(t) not in STOPWORDS and not t.isdigit()]
        if not words:
            return False
        _clear_pending()
        draft["guest"] = " ".join(w.title() if w.isascii() else w for w in words[:3])
        _hotel_execute(draft, text, r)
        return True
    S = {skeleton(t) for t in tokenize(text)}
    yes, no = bool(S & YES), bool(S & NO)
    amount = first_amount(text)

    if kind == "confirm":
        if amount is not None and amount != draft["amount"]:
            draft["amount"], draft["confirmed"] = amount, True     # "nahi, 750 likho"
            _commit(draft, r)
        elif yes and not no:
            draft["confirmed"] = True
            _commit(draft, r)
        elif no:
            _clear_pending()
            r.add("cancelled")
        else:
            return False
        return True
    if kind == "choose_customer":
        if no and not yes:
            _clear_pending()
            r.add("cancelled")
            return True
        names = [c["name"] for c in draft["choices"]]
        # words that tell the options apart (surnames)
        picked = [c for c in draft["choices"]
                  if any(similar(t, part) for t in tokenize(text) for part in c["name"].split()
                         if sum(part in n.split() for n in names) == 1)]
        if len(picked) != 1:
            return False
        draft["customer"] = picked[0]
        _finalize(draft, r)
        return True
    if kind in ("ask_amount", "fix_amount"):
        if no and amount is None:
            _clear_pending()
            r.add("cancelled")
            return True
        if amount is None:
            return False
        if kind == "fix_amount":
            _clear_pending()
            t = db.transaction(draft["tid"])
            old = t["amount_inr"]
            db.update_amount(t["id"], amount, f"corrected from {old}")
            r.add("corrected", old=old, new=amount)
            return True
        draft["amount"] = amount
        _finalize(draft, r)
        return True
    if kind == "ask_customer":
        if no and not yes:
            _clear_pending()
            r.add("cancelled")
            return True
        matches = resolve_customers(text)
        if len(matches) == 1:
            draft["customer"] = matches[0]
            _finalize(draft, r)
        elif len(matches) > 1:
            _ask_choice(draft, matches, r)
        elif draft.get("query"):
            _clear_pending()
            r.add("no_such_customer", name=_spoken_name(text) or text)
        else:
            draft["said_name"] = _spoken_name(text)
            if not draft["said_name"]:
                return False
            _finalize(draft, r)
        return True
    if kind == "new_customer":
        if yes and not no:
            draft["customer"] = db.add_customer(draft["new_name"])
            draft["confirmed"] = True
            _finalize(draft, r)
        elif no:
            _clear_pending()
            r.add("cancelled")
        else:
            return False
        return True
    return False


def parse(text: str, lang: str = "hinglish") -> tuple[Parsed, str]:
    names = [c["name"] for c in db.customers()]
    if llm_enabled():
        try:
            p = parse_llm(text, names, LANGUAGES[lang_or_default(lang)]["name"])
            if p.intent != "unknown":
                return p, "llm"
        except Exception as e:  # network, quota, bad JSON -> rules keep the shop running
            log.warning("LLM parser failed, using rules: %s", e)
    return parse_rules(text, names, [x["name"] for x in inventory.products()]), "rules"


def handle(text: str, lang: str | None = None) -> dict:
    """One utterance in, one reply out (in the shop's language of the day)."""
    text = (text or "").strip()
    r = Reply(text, lang)
    if not text:                  # nothing heard: noise or silence
        r.ask("noise", [])
        return r.out()
    if _pending and _pending["expires"] < time.time():
        _clear_pending()
    _resume_bill()
    if _pending:
        if _answer_pending(text, r):
            r.parser = "followup"
            return r.out()
        _clear_pending()          # a fresh command replaces the open question
    if _owner_extras(text, r):
        r.parser = "rules"
        return r.out()
    cmd = parse_hotel(text, [b["name"] for b in hotel.businesses()]) if len(hotel.businesses()) > 1 \
        or hotel.hotels() else None
    if cmd:
        r.parser = "rules"
        r.parsed = Parsed(intent="unknown", confidence=0.9)
        r.hotel_cmd = cmd
        _hotel_execute(cmd, text, r)
        return r.out()
    p, source = parse(text, r.lang)
    r.parsed, r.parser = p, source
    _execute(p, text, r)
    return r.out()


def pending_question() -> dict | None:
    return {"kind": _pending["kind"]} if _pending else None
