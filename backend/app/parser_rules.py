"""Rule-based parser: works with no API key, for Hindi / Hinglish (Roman or Devanagari).

It turns "Ramesh ji ka do kilo aata aur ek liter tel 240 rupaye udhaar likh lo,
aur Amul doodh khatam hai kal ke order mein daal do" into the same JSON the LLM
parser returns. The engine, not the parser, does all the money maths.
"""
import re

from .schemas import Item, Parsed
from .translit import name_score, skeleton, to_roman, tokenize
from .vocab import (BILL_TOTAL, BILL_WORDS, FROM_WORDS, LOW_WORDS, MODE_CARD, MODE_CASH, MODE_UPI,
                    STOCK_ASK, STOCK_IN, SUPPLIER_PAID)
from .vocab import (ALIAS_TO_ITEM, AMBIGUOUS_NUMBERS, CALL, CASH, CORRECT_STRONG, EXPORT_KIND, GAVE,
                    HONORIFICS, MONTH_WORDS, PAYMENT_SUMMARY, REPORT_WORDS,
                    ITEM_UNIT, MODIFIERS, MULTIPLIERS, NAME_BEFORE, NUMBER_WORDS, PARTICLES, PAYMENT, QUERY,
                    RESTOCK, RUPEE_WORDS, STOPWORDS, TODAY, UDHAAR, UNDO, UNITS, VERB_AFTER_DAAL,
                    WHATSAPP, WRITE_VERBS)

_UNUSED = (BILL_TOTAL,)
_DIGIT_RE = re.compile(r"^\d+(\.\d+)?$")
_TXN_WORDS = UDHAAR | WRITE_VERBS | PAYMENT | CASH


def _digit(tok: str):
    return float(tok) if _DIGIT_RE.match(tok) else None


def number_spans(tokens: list[str], strict: bool = True) -> list[tuple[int, int, float]]:
    """Find spoken or written numbers. Returns (start, end_exclusive, value).

    "do sau chaalis" -> 240, "two forty" -> 240, "dedh kilo" -> 1.5, "1,140" -> 1140.
    With strict=True, words like "do" ("daal do" = put it) only count as numbers
    when followed by a unit, a rupee word, an item or another number.
    """
    sks = [skeleton(t) for t in tokens]
    n = len(tokens)

    def numberish(k: int) -> bool:
        if k >= n:
            return False
        s = sks[k]
        return (s in UNITS or s in MULTIPLIERS or s in RUPEE_WORDS or s in ALIAS_TO_ITEM
                or s in NUMBER_WORDS or _digit(tokens[k]) is not None)

    spans = []
    i = 0
    while i < n:
        j, total, cur, mod, got, last_small = i, 0.0, None, 0.0, False, False
        while j < n:
            tok, s = tokens[j], sks[j]
            v = _digit(tok)
            if v is None and s in NUMBER_WORDS:
                if strict and s in AMBIGUOUS_NUMBERS and not got and not numberish(j + 1):
                    break
                v = NUMBER_WORDS[s]
            if v is not None:
                if cur is None:
                    cur, mod = v + mod, 0.0
                elif last_small and cur < 10 and 10 <= v < 100:
                    cur = cur * 100 + v                      # "two forty" -> 240
                elif cur >= 100 and cur % 100 == 0 and v < 100:
                    cur += v                                 # "do sau chaalis" -> 240
                elif v < 10 and cur % 10 == 0 and cur % 100 >= 20:
                    cur += v                                 # "twenty five" -> 25
                else:
                    break
                got, last_small = True, v < 10
                j += 1
                continue
            if s in MULTIPLIERS:
                if strict and s in AMBIGUOUS_NUMBERS and not got:
                    break
                m = MULTIPLIERS[s]
                if m >= 1000:
                    total += (cur if cur is not None else 1) * m
                    cur = None
                else:
                    cur = (cur if cur is not None else 1) * m
                got, last_small = True, False
                j += 1
                continue
            if s == "and" and got and j + 1 < n and (
                    sks[j + 1] in NUMBER_WORDS or _digit(tokens[j + 1]) is not None):
                j += 1                                       # "two hundred and forty"
                continue
            if s in MODIFIERS and not got and j + 1 < n and (
                    sks[j + 1] in NUMBER_WORDS or _digit(tokens[j + 1]) is not None):
                mod = MODIFIERS[s]
                j += 1
                continue
            break
        if got:
            spans.append((i, j, total + (cur or 0)))
            i = j
        else:
            i += 1
    return spans


def first_amount(text: str) -> float | None:
    """Any number in a short answer like "do sau chaalis" or "210"."""
    spans = number_spans(tokenize(text), strict=False)
    return spans[0][2] if spans else None


def _find_customer(tokens, sks, customer_names):
    """Return (name as said, exact_match). Uses known customers first."""
    said: list[str] = []
    exact = True
    for tok, s in zip(tokens, sks):
        if s in STOPWORDS:
            continue
        best = max((name_score(tok, part) for full in customer_names for part in full.split()),
                   default=0)
        if best > 0 and tok not in said:
            said.append(tok)
            exact = exact and best >= 3
    if said:
        # return the words as spoken; the engine picks the best-matching customer
        return " ".join(w.title() for w in said), exact
    # unknown customer: a word right before "ji / bhai / ka / ne ...", or after "for"
    for i, s in enumerate(sks):
        if (i > 0 and sks[i - 1] in NAME_BEFORE and s not in STOPWORDS and len(s) >= 3
                and _digit(tokens[i]) is None):
            return tokens[i].title(), False
    for i, s in enumerate(sks[:-1]):
        if (s not in STOPWORDS and len(s) >= 3 and _digit(tokens[i]) is None
                and (sks[i + 1] in HONORIFICS or sks[i + 1] in PARTICLES)):
            return tokens[i].title(), False
    return None, True


def _find_items(tokens, sks, spans):
    span_end = {b: v for a, b, v in spans}
    items = []           # (position, Item)
    for i, s in enumerate(sks):
        name = ALIAS_TO_ITEM.get(s)
        if not name:
            continue
        if name == "Dal" and i + 1 < len(sks) and sks[i + 1] in VERB_AFTER_DAAL:
            continue
        if items and items[-1][1].name == name and items[-1][0] >= i - 2:
            continue     # "Amul doodh", "chai patti"
        qty, unit = None, None
        if i >= 1 and sks[i - 1] in UNITS:
            unit = UNITS[sks[i - 1]]
            qty = span_end.get(i - 1)
        elif i in span_end:
            qty = span_end[i]
        items.append((i, Item(name=name, qty=qty, unit=unit or (ITEM_UNIT[name] if qty else None))))
    return items


_STOCK_STRONG = {skeleton(w) for w in ["stock", "bacha", "bachi", "bache", "inventory", "left",
                                        "remaining"]} | (STOCK_ASK - {skeleton(w) for w in
                                                                      ["kitna", "kitne", "baki"]})
_INVOICE_RE = re.compile(r"(?:bill|invoice|challan)\s*(?:number|no|nambar|namber|num)\.?\s*[:#-]?\s*"
                         r"([A-Za-z]*[-/]?\d[\w/-]*)", re.I)


def _strip_gstin(tokens: list[str], gstin: str | None) -> list[str]:
    """Remove the spoken GSTIN ("27 AAPFU 0939 F 1 Z V") so its digits are not read as amounts."""
    if not gstin:
        return tokens
    for i in range(len(tokens)):
        acc = ""
        for j in range(i, min(len(tokens), i + 15)):
            acc += tokens[j].upper()
            if acc == gstin:
                k = i - 1 if i > 0 and skeleton(tokens[i - 1]) in {"gstin", "gst", "number", "no"} else i
                return tokens[:k] + tokens[j + 1:]
            if not gstin.startswith(acc):
                break
    return tokens


def _dynamic_items(tokens, sks, spans, product_names, taken):
    """Shop products that are not in the starter catalog ("Surf Excel", "Dolo 650")."""
    span_end = {b: v for a, b, v in spans}
    found = []
    for name in product_names:
        if name in taken:
            continue
        first = name.split()[0]
        for i, tok in enumerate(tokens):
            if sks[i] in STOPWORDS and skeleton(first) != sks[i]:
                continue
            if name_score(tok, first) >= 2:
                qty, unit = None, None
                if i >= 1 and sks[i - 1] in UNITS:
                    unit, qty = UNITS[sks[i - 1]], span_end.get(i - 1)
                elif i in span_end:
                    qty = span_end[i]
                found.append((i, Item(name=name, qty=qty, unit=unit)))
                break
    return found


def _supplier(tokens, sks):
    """'Shree Ganesh Traders se ...' or '... from Bharat Wholesale'."""
    for k, s in enumerate(sks):
        if s not in FROM_WORDS:
            continue
        if s == "from":
            words = []
            for t, sk in zip(tokens[k + 1:], sks[k + 1:]):
                if sk in STOPWORDS or _digit(t) is not None or len(words) == 4:
                    break
                words.append(t.title())
            if words:
                return " ".join(words)
        else:
            words = []
            for t, sk in zip(reversed(tokens[:k]), reversed(sks[:k])):
                if sk in STOPWORDS or _digit(t) is not None or sk in ALIAS_TO_ITEM or len(words) == 4:
                    break
                words.insert(0, t.title())
            if words:
                return " ".join(words)
    return None


def parse_rules(text: str, customer_names: list[str],
                product_names: list[str] | None = None) -> Parsed:
    from .inventory import find_gstin
    gstin = find_gstin(to_roman(text)) if re.search(r"gst", to_roman(text), re.I) else None
    tokens = _strip_gstin(tokenize(text), gstin)
    sks = [skeleton(t) for t in tokens]
    S = set(sks)
    if not tokens:
        return Parsed(intent="unknown", confidence=0.0)

    spans = number_spans(tokens)
    amount, amount_explicit, loose = None, False, []
    for a, b, v in spans:
        nxt = sks[b] if b < len(sks) else ""
        prev = sks[a - 1] if a > 0 else ""
        if nxt in RUPEE_WORDS or prev in RUPEE_WORDS:
            amount, amount_explicit = v, True
        elif nxt in UNITS or nxt in ALIAS_TO_ITEM:
            continue                                   # a quantity, not money
        else:
            loose.append(v)
    if amount is None and loose:
        amount = loose[-1]

    customer, exact_name = _find_customer(tokens, sks, customer_names)

    # items vs restock notes
    found = _find_items(tokens, sks, spans)
    if product_names:
        found += _dynamic_items(tokens, sks, spans, product_names, {i.name for _, i in found})
        found.sort(key=lambda x: x[0])
    restock_pos = [k for k, s in enumerate(sks) if s in RESTOCK]
    txn_items, restock_items = [], []
    for pos, item in found:
        is_restock = False
        for k in restock_pos:
            if pos - 3 <= k <= pos + 6 and k != pos:
                lo, hi = sorted((pos, k))
                if not any(sks[m] in _TXN_WORDS for m in range(lo + 1, hi)):
                    is_restock = True
                    break
        (restock_items if is_restock else txn_items).append(item)

    # transaction type
    if S & PAYMENT or ("ne" in S and S & GAVE):
        ttype, type_explicit = "payment", True
    elif customer and amount is not None and "se" in S and S & {skeleton(w) for w in
                                                               ["aaye", "aaya", "aayi", "mile", "mila"]}:
        ttype, type_explicit = "payment", True              # "Ramesh se 500 aaye"
    elif S & CASH:
        ttype, type_explicit = "cash", True
    elif S & UDHAAR:
        ttype, type_explicit = "udhaar", True
    else:
        ttype, type_explicit = None, False

    has_query = bool(S & QUERY)
    has_wa = bool(S & WHATSAPP)
    wants_today = bool(S & TODAY) and has_query or ("total" in S and not customer)

    p = Parsed(customer_name=customer, wants_whatsapp=has_wa)
    if restock_items:
        p.restock_item = ", ".join(i.name for i in restock_items)

    asks_question = has_query and amount is None and not (S & WRITE_VERBS)

    # exact word, or the word with a grammar ending ("এক্সেলে" = in Excel)
    all_items = txn_items + restock_items
    mode = ("udhaar" if S & UDHAAR else "upi" if S & MODE_UPI else "card" if S & MODE_CARD
            else "cash" if S & MODE_CASH else None)
    supplier = _supplier(tokens, sks) if S & STOCK_IN else None

    if S & STOCK_IN and (all_items or "mal" in S or gstin) and (supplier or gstin or "mal" in S
                                                                or not customer):
        p.intent, p.confidence = "stock_in", 0.85
        p.items = all_items
        p.supplier_name, p.gstin = supplier, gstin
        m = _INVOICE_RE.search(to_roman(text))
        p.invoice_no = m.group(1).upper() if m else None
        total, paid = None, None
        for a, b, v in spans:
            nxt = sks[b] if b < len(sks) else ""
            if nxt in UNITS or nxt in ALIAS_TO_ITEM:
                continue
            # "500 diye" / "advance 500": the paid word sits right next to its own number
            nxt_span = min([x for x, _, _ in spans if x >= b] or [len(sks)])
            near = set(sks[b:min(b + 2, nxt_span)]) | set(sks[max(0, a - 1):a])
            if near & SUPPLIER_PAID:
                paid = v
            else:
                total = max(total or 0, v)
        p.amount_inr, p.paid_inr = total or paid, paid
        p.bill_mode = mode if mode != "udhaar" else None
        p.restock_item = None
        if not supplier:
            p.missing_field = "supplier_name"
        return p
    if S & BILL_WORDS and not (S & STOCK_IN):
        p.intent, p.confidence = "bill", 0.9
        p.items = all_items
        p.bill_mode = mode
        p.paid_inr = amount if mode == "cash" else None
        p.restock_item = None
        return p
    if amount is None and not customer and (S & _STOCK_STRONG or (
            all_items and S & {skeleton("kitna"), skeleton("kitne")})):
        p.intent, p.confidence = "stock_query", 0.9
        p.items = all_items
        p.wants_today_total = False
        p.restock_item = None
        if S & LOW_WORDS and not all_items:
            p.missing_field = "low"
        return p

    export = next((kind for s in sks for w, kind in EXPORT_KIND.items()
                   if s == w or (len(w) >= 5 and s.startswith(w) and len(s) - len(w) <= 3)), None)
    if export is None and S & REPORT_WORDS:
        export = "pdf"

    if export and amount is None:
        p.intent, p.export_kind, p.confidence = "export", export, 0.95
        p.export_period = ("month" if S & MONTH_WORDS else "today" if S & TODAY else None)
    elif ((S & PAYMENT_SUMMARY or "payment" in S) and amount is None and not customer
          and (has_query or "summary" in S or S & TODAY)):
        p.intent, p.confidence = "payments_summary", 0.9
        p.export_period = "month" if S & MONTH_WORDS else "today"
    elif S & CALL and customer and amount is None:
        p.intent, p.confidence = "call", 0.9
    elif S & UNDO and amount is None and not txn_items:
        p.intent, p.confidence = "undo_last", 0.95
    elif amount is not None and (S & CORRECT_STRONG or (
            S & {"karo", "kar"} and not customer and not txn_items and not ttype)):
        p.intent, p.amount_inr, p.confidence = "correct_last", amount, 0.9
    elif asks_question:
        p.wants_today_total = wants_today
        p.intent = "query_balance" if (customer or has_wa) else "query_today"
        if p.intent == "query_balance" and not customer:
            p.missing_field = "customer_name"
        p.confidence = 0.9
    elif ttype or (amount is not None and (customer or txn_items)) or (
            txn_items and customer and S & WRITE_VERBS):
        p.intent = "transaction"
        p.transaction_type = ttype or ("udhaar" if customer else "cash")
        p.items = txn_items
        p.amount_inr = amount
        conf = 0.95
        if amount is not None and not amount_explicit:
            conf -= 0.1
        if not type_explicit:
            conf -= 0.05
        if customer and not exact_name:
            conf -= 0.1
        p.confidence = round(conf, 2)
        if amount is None:
            p.missing_field = "amount_inr"
        elif p.transaction_type in ("udhaar", "payment") and not customer:
            p.missing_field = "customer_name"
    elif has_query or has_wa:
        p.wants_today_total = wants_today
        if customer or has_wa:
            p.intent = "query_balance"
            if not customer:
                p.missing_field = "customer_name"
        else:
            p.intent = "query_today"
        p.confidence = 0.9
    elif restock_items:
        p.intent, p.confidence = "restock", 0.9
    else:
        p.intent, p.confidence = "unknown", 0.3
    return p
