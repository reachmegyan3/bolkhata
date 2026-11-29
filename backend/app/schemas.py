"""The structured output every parser (rules or LLM) must produce.

Matches the JSON contract in the BolKhata Round 1 prompt:
{intent, customer_name, transaction_type, items[], amount_inr, restock_item,
 confidence, missing_field, spoken_reply}
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Intent = Literal[
    "transaction",      # udhaar / cash sale / payment
    "restock",          # only a restock note
    "query_balance",    # "Ramesh ji ka baaki batao"
    "query_today",      # "aaj ka total batao"
    "correct_last",     # "galat hai, 210 karo"
    "undo_last",        # "last entry hatao"
    "export",           # "aaj ka hisaab Excel mein bhejo" -> file to share
    "call",             # "Ramesh ji ko call karo" -> phone dialer
    "payments_summary", # "aaj kitne payment aaye?" -> total per bank account
    "bill",             # "bill banao: 2 kilo aata, 3 Maggi" -> counter bill, then payment mode
    "stock_in",         # "Ganesh Traders se 50 packet Maggi aaya, bill 700" -> purchase
    "stock_query",      # "Maggi kitna bacha hai?" / "kam stock batao"
    "unknown",
]


class Item(BaseModel):
    name: str
    qty: Optional[float] = None
    unit: Optional[str] = None


class Parsed(BaseModel):
    intent: Intent = "unknown"
    customer_name: Optional[str] = None
    transaction_type: Optional[Literal["udhaar", "cash", "payment"]] = None
    items: list[Item] = Field(default_factory=list)
    amount_inr: Optional[float] = None
    restock_item: Optional[str] = None
    confidence: float = 0.0
    missing_field: Optional[str] = None
    spoken_reply: Optional[str] = None
    # extras (not in the original contract, used for combined commands)
    wants_whatsapp: bool = False
    wants_today_total: bool = False
    export_kind: Optional[Literal["xlsx", "pdf", "docx", "pptx"]] = None
    export_period: Optional[Literal["today", "month", "all"]] = None
    supplier_name: Optional[str] = None
    gstin: Optional[str] = None
    invoice_no: Optional[str] = None
    paid_inr: Optional[float] = None
    bill_mode: Optional[Literal["cash", "upi", "card", "udhaar"]] = None


class CommandIn(BaseModel):
    text: str = ""
    lang: Optional[str] = None   # language of the day: hinglish, hi, en, bn, or, as, te, ta, mr, gu, kn


class SpeakIn(BaseModel):
    text: str
    lang: Optional[str] = None


class CustomerIn(BaseModel):
    name: str
    phone: Optional[str] = None


class AccountIn(BaseModel):
    label: str                    # what BolKhata says: "SBI", "HDFC"
    upi_id: str
    bank: Optional[str] = None


class PaymentIn(BaseModel):
    """Generic incoming-payment webhook (any bank / PSP / soundbox can be mapped to this)."""
    amount: float
    account_upi: Optional[str] = None      # which of the shop's UPI IDs received it
    account_label: Optional[str] = None
    method: str = "upi"                    # upi, qr, tap, card
    payer_name: Optional[str] = None
    payer_vpa: Optional[str] = None
    ref: Optional[str] = None              # bank reference: duplicates are ignored
