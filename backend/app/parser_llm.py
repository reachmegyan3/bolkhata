"""Optional LLM parser (any OpenAI-compatible API: Gemini, Groq, OpenAI ...).

Used only when LLM_API_KEY is set. It handles languages and phrasings the rules
can't (Odia, Bengali, Tamil, long sentences). If the call fails or the JSON is
invalid, the caller falls back to the rule parser, so the app never breaks.
"""
import json
import logging
import os

import httpx

from .schemas import Parsed
from .vocab import CATALOG

log = logging.getLogger("bolkhata.llm")

SYSTEM_PROMPT = """You are the intent parser for BolKhata, a voice ledger for Indian kirana shops.
The shopkeeper speaks any Indian language (Hindi, Hinglish, English, Bengali, Odia, Assamese,
Telugu, Tamil, Marathi, Gujarati, Kannada) or a mix. Customer names may be in any script; return
them in the Roman spelling of the matching known customer. Return ONLY one JSON object:
{
 "intent": "transaction" | "restock" | "query_balance" | "query_today" | "correct_last" | "undo_last" | "bill" | "stock_in" | "stock_query" | "unknown",
 "customer_name": string or null,      // as spoken, prefer the known-customer spelling
 "transaction_type": "udhaar" | "cash" | "payment" | null,
 "items": [{"name": catalog name or spoken name, "qty": number or null, "unit": "kg"|"g"|"litre"|"packet"|"piece"|"dozen"|null}],
 "amount_inr": number or null,         // rupees spoken by the user; NEVER compute or guess
 "restock_item": string or null,       // item that ran out / must be ordered ("khatam hai", "order mein daal do")
 "confidence": number 0-1,             // how sure you are about customer AND amount
 "missing_field": "amount_inr" | "customer_name" | null,
 "spoken_reply": short reply in the shop language,
 "wants_whatsapp": boolean,            // user asked to send a WhatsApp message / reminder / receipt
 "wants_today_total": boolean,         // user asked for today's total
 "supplier_name": string or null,      // stock_in: who delivered the goods
 "gstin": string or null,              // stock_in: 15-character GSTIN if spoken
 "invoice_no": string or null,
 "paid_inr": number or null,           // stock_in: paid to supplier now; bill: cash handed over
 "bill_mode": "cash" | "upi" | "card" | "udhaar" | null
}
Rules:
- udhaar = goods given on credit (udhaar likh lo, khate mein daal do). payment = customer paid back (ne 500 diye, jama). cash = paid sale (cash, UPI).
- "galat hai, 210 karo" => correct_last with amount_inr 210. "last entry hatao" => undo_last.
- Normalise spoken numbers: "do sau chaalis" or "two forty" => 240, "dedh" => 1.5.
- "daal do" means "put it", it is not the item dal.
- bill = make a customer bill at the counter ("bill banao 2 Maggi", "bill cancel"). stock_in = goods arrived from a supplier ("Sharma Traders se 20 kilo chawal aaya, bill 1200, 500 diye": amount_inr 1200, paid_inr 500). stock_query = how much stock is left / what is low ("Maggi kitna bacha", "kya kam hai").
- If the amount was not spoken, amount_inr is null and missing_field is "amount_inr". Never invent amounts or customers.
"""


def llm_enabled() -> bool:
    return bool(os.getenv("LLM_API_KEY"))


def parse_llm(text: str, customer_names: list[str], language: str = "Hinglish") -> Parsed:
    base = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    model = os.getenv("LLM_MODEL", "gemini-2.5-flash")
    catalog = ", ".join(name for name, *_ in CATALOG)
    user = (f"Shop language today: {language}\n"
            f"Known customers: {', '.join(customer_names) or 'none'}\n"
            f"Catalog: {catalog}\n"
            f"Shopkeeper said: {text}")
    resp = httpx.post(
        base.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['LLM_API_KEY']}"},
        json={
            "model": model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": user}],
        },
        timeout=float(os.getenv("LLM_TIMEOUT", "12")),
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    content = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    return Parsed.model_validate(json.loads(content))
