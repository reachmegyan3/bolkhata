"""Reports the shopkeeper can open in any app: Excel, PDF, Word, PowerPoint.

"Aaj ka hisaab Excel mein bhejo" -> .xlsx; "PDF report" -> daily PDF;
"Word mein mahine ki report" -> .docx; "PowerPoint" -> summary deck.
Files are built in memory and shared through the phone's share menu.
"""
import io
import json
import os
from urllib.parse import quote

from . import db

SHOP = os.getenv("SHOP_NAME", "BolKhata Kirana Store")
TYPE_LABEL = {"udhaar": "Udhaar (credit)", "payment": "Jama (paid)", "cash": "Nakad (cash sale)"}

KINDS = {
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Excel"),
    "pdf": ("application/pdf", "PDF"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Word"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "PowerPoint"),
}
DEFAULT_PERIOD = {"xlsx": "all", "pdf": "today", "docx": "month", "pptx": "month"}


def _rows(period: str) -> tuple[list[dict], str]:
    """Transactions for the period (newest first) and a human label for it."""
    now = db.now()
    if period == "today":
        since, label = now.date().isoformat(), now.strftime("%d %b %Y")
    elif period == "month":
        since, label = now.replace(day=1).date().isoformat(), now.strftime("%B %Y")
    else:
        since, label = "0000", "All entries"
    with db._lock:
        rows = db._db().execute(
            "SELECT t.*, c.name AS customer_name FROM transactions t "
            "LEFT JOIN customers c ON c.id = t.customer_id "
            "WHERE substr(t.created_at, 1, 10) >= ? ORDER BY t.id DESC", (since,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["items"] = json.loads(d.pop("items_json") or "[]")
        out.append(d)
    return out, label


def _items(items: list[dict]) -> str:
    return ", ".join(
        f"{i['qty']:g} {i.get('unit') or ''} {i['name']}".replace("  ", " ") if i.get("qty") else i["name"]
        for i in items)


def _totals(rows: list[dict]) -> dict:
    t = {"cash": 0, "udhaar": 0, "payment": 0}
    for r in rows:
        if r.get("note") != "opening balance":
            t[r["type"]] += r["amount_inr"]
    return t


def _context(period: str) -> dict:
    rows, label = _rows(period)
    customers = sorted(db.customers(), key=lambda c: -c["balance_inr"])
    restock = [r for r in db.state()["restock"] if r["status"] == "pending"]
    pays = db.payments_since(_period_start(period))
    by_account: dict[str, int] = {}
    for p in pays:
        by_account[p["account_label"]] = by_account.get(p["account_label"], 0) + p["amount_inr"]
    ctx = {"rows": rows, "label": label, "totals": _totals(rows), "customers": customers,
           "restock": restock, "total_due": sum(c["balance_inr"] for c in customers),
           "payments": pays, "by_account": by_account}
    ctx.update(_business(period))
    return ctx


def _business(period: str) -> dict:
    """Stock, bills, purchases, GST and hotel for the same period."""
    from . import hotel, inventory
    from .inventory import split_gst
    start = _period_start(period)
    start = "2000-01-01" if start == "0000" else start
    bills = sorted(inventory.bills_since(start), key=lambda b: b["id"])
    biz = {b["id"]: b["name"] for b in hotel.businesses()}
    purchases = sorted(inventory.purchases_since(start), key=lambda p: p["id"])
    with db._lock:
        moves = [dict(r) for r in db._db().execute(
            "SELECT m.*, p.name, p.unit FROM stock_moves m JOIN products p ON p.id = m.product_id "
            "WHERE substr(m.created_at, 1, 10) >= ? ORDER BY m.id", (start,))]
    gst: dict[float, list] = {}       # rate -> [taxable, tax] on sales
    for b in bills:
        for it in b["items"]:
            taxable, tax = split_gst(it["amount_inr"], it["gst_rate"])
            g = gst.setdefault(it["gst_rate"], [0.0, 0.0])
            g[0] += taxable
            g[1] += tax
    stays = hotel.stays(since=start)
    by_mode: dict[str, float] = {}
    for b in bills:
        by_mode[b["payment_mode"] or "-"] = by_mode.get(b["payment_mode"] or "-", 0) + b["total_inr"]
    return {"bills": bills, "business_names": biz, "products": inventory.products(),
            "low_stock": inventory.low_stock(), "expiring": inventory.expiring(30), "moves": moves,
            "purchases": purchases, "suppliers": inventory.suppliers(),
            "gst": {k: [round(v[0], 2), round(v[1], 2)] for k, v in sorted(gst.items())},
            "input_gst": round(sum(p["gst_inr"] for p in purchases), 2),
            "stock_value": inventory.stock_value(), "stays": stays, "bills_by_mode": by_mode,
            "bill_total": round(sum(b["total_inr"] for b in bills), 2)}


MODE_LABEL = {"cash": "Cash", "upi": "UPI", "card": "Card", "udhaar": "Udhaar", "advance": "Advance"}


def _period_start(period: str) -> str:
    now = db.now()
    if period == "today":
        return now.date().isoformat()
    if period == "month":
        return now.replace(day=1).date().isoformat()
    return "0000"


METHOD_LABEL = {"upi": "UPI", "qr": "QR scan", "tap": "Tap & pay", "card": "Card",
                "netbanking": "Net banking"}


# ---------------------------------------------------------------- Excel
def build_xlsx(ctx: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="0F5132")

    def sheet(ws, headers, rows, widths):
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill = head, fill
        for r in rows:
            ws.append(r)
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        ws.freeze_panes = "A2"

    ws = wb.active
    ws.title = "Summary"
    t = ctx["totals"]
    sheet(ws, ["", ""], [
        ["Shop", SHOP], ["Period", ctx["label"]], ["Cash sales (₹)", t["cash"]],
        ["Udhaar given (₹)", t["udhaar"]], ["Payments received (₹)", t["payment"]],
        ["Total due from all customers (₹)", ctx["total_due"]],
        ["Online payments received (₹)", sum(ctx["by_account"].values())],
    ] + [[f"  into {acc} (₹)", amt] for acc, amt in ctx["by_account"].items()] + [
        ["Bills made", len(ctx["bills"])], ["Bill sales (₹)", ctx["bill_total"]],
    ] + [[f"  paid by {MODE_LABEL.get(m, m)} (₹)", v] for m, v in ctx["bills_by_mode"].items()] + [
        ["Stock value at cost (₹)", ctx["stock_value"]],
        ["Items low on stock", ", ".join(p["name"] for p in ctx["low_stock"]) or "none"],
        ["Supplier dues (₹)", round(sum(max(0, x["due_inr"]) for x in ctx["suppliers"]), 2)],
        ["Output GST on bills (₹)", round(sum(v[1] for v in ctx["gst"].values()), 2)],
        ["Hotel stays", len(ctx["stays"])],
    ], [34, 26])
    sheet(wb.create_sheet("Khata"), ["Customer", "Phone", "Baaki / due (₹)"],
          [[c["name"], c["phone"] or "", c["balance_inr"]] for c in ctx["customers"]], [24, 16, 16])
    sheet(wb.create_sheet("Transactions"),
          ["Date & time", "Customer", "Type", "Items", "Amount (₹)", "Note", "What was said"],
          [[r["created_at"][:16].replace("T", " "), r["customer_name"] or "Walk-in",
            TYPE_LABEL[r["type"]], _items(r["items"]), r["amount_inr"], r["note"] or "",
            r["raw_transcript"] or ""] for r in ctx["rows"]],
          [17, 18, 18, 30, 12, 22, 60])
    sheet(wb.create_sheet("Payments"),
          ["Date & time", "Account / bank", "Amount (₹)", "How", "Payer", "Payer UPI ID",
           "Customer (khata)", "Marked in khata", "Bank reference"],
          [[p["created_at"][:16].replace("T", " "), p["account_label"], p["amount_inr"],
            METHOD_LABEL.get(p["method"], p["method"]), p["payer_name"] or "", p["payer_vpa"] or "",
            p["customer_name"] or "", "yes" if p["khata_txn_id"] else "", p["ref"] or ""]
           for p in ctx["payments"]], [17, 16, 12, 12, 20, 22, 18, 15, 22])
    sheet(wb.create_sheet("Restock"), ["Item", "Quantity", "Added"],
          [[r["item_name"], r["quantity"] or "", r["created_at"][:16].replace("T", " ")]
           for r in ctx["restock"]], [20, 12, 18])
    _business_sheets(wb, ctx, sheet)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _business_sheets(wb, ctx: dict, sheet) -> None:
    biz = ctx["business_names"]
    sheet(wb.create_sheet("Bills"),
          ["Bill no", "Business", "Paid at", "Customer / guest", "Mode", "Taxable (₹)", "CGST (₹)",
           "SGST (₹)", "Total (₹)", "Received (₹)", "Change (₹)", "Status"],
          [[b["bill_no"], biz.get(b.get("business_id") or 1, ""), (b["paid_at"] or "")[:16].replace("T", " "),
            b.get("customer_name") or (b.get("raw_transcript") or "").replace("Checkout ", "") or "Walk-in",
            MODE_LABEL.get(b["payment_mode"], b["payment_mode"] or ""), b["subtotal_inr"], b["cgst_inr"],
            b["sgst_inr"], b["total_inr"], b["paid_inr"], b["change_inr"], b["status"]]
           for b in ctx["bills"]], [14, 20, 17, 24, 9, 12, 10, 10, 11, 12, 10, 9])
    sheet(wb.create_sheet("Bill items"),
          ["Bill no", "Item", "Qty", "Unit", "Rate (₹)", "GST %", "Amount (₹)"],
          [[b["bill_no"], i["name"], i["qty"], i["unit"], i["rate_inr"], i["gst_rate"], i["amount_inr"]]
           for b in ctx["bills"] for i in b["items"]], [14, 24, 8, 9, 10, 8, 12])
    sheet(wb.create_sheet("Stock"),
          ["Product", "Business", "Category", "HSN", "Unit", "In stock", "Reorder at", "Cost (₹)",
           "MRP (₹)", "GST %", "Stock value at cost (₹)", "Status"],
          [[p["name"], biz.get(p["business_id"], ""), p["category"] or "", p["hsn"] or "", p["unit"],
            p["stock_qty"], p["reorder_level"], p["cost_inr"], p["price_inr"], p["gst_rate"],
            round(max(p["stock_qty"], 0) * (p["cost_inr"] or p["price_inr"]), 2),
            "LOW" if p["stock_qty"] <= p["reorder_level"] else "ok"]
           for p in ctx["products"] if p["kind"] == "goods"], [20, 20, 14, 8, 8, 9, 10, 9, 9, 7, 16, 7])
    sheet(wb.create_sheet("Stock ledger"),
          ["Date & time", "Product", "Change", "Unit", "Reason", "Balance after", "Note"],
          [[m["created_at"][:16].replace("T", " "), m["name"], m["change_qty"], m["unit"], m["reason"],
            m["balance_after"], m["note"] or ""] for m in ctx["moves"]], [17, 20, 9, 8, 10, 13, 30])
    sheet(wb.create_sheet("Expiry"), ["Product", "Batch", "Expiry date", "Qty left"],
          [[e["name"], e["batch_no"] or "", e["expiry_date"], e["qty_left"]] for e in ctx["expiring"]],
          [20, 12, 12, 10])
    sheet(wb.create_sheet("Purchases"),
          ["Date", "Supplier", "GSTIN", "Invoice no", "Invoice date", "Items", "Total (₹)", "GST (₹)",
           "Paid (₹)", "Due (₹)", "Due date"],
          [[p["created_at"][:10], p["supplier_name"], p["gstin"] or "", p["invoice_no"] or "",
            p.get("invoice_date") or "", ", ".join(f"{i['qty']:g} {i['unit']} {i['name']}" for i in p["items"]),
            p["total_inr"], p["gst_inr"], p["paid_inr"], p["due_inr"], p.get("due_date") or ""]
           for p in ctx["purchases"]], [11, 24, 17, 12, 12, 40, 10, 9, 9, 9, 11])
    sheet(wb.create_sheet("Suppliers"),
          ["Supplier", "GSTIN", "GSTIN valid", "Billed (₹)", "Paid (₹)", "Due (₹)"],
          [[x["name"], x["gstin"] or "", "yes" if x["gstin_valid"] else "no", x["billed_inr"], x["paid_inr"],
            x["due_inr"]] for x in ctx["suppliers"]], [26, 17, 11, 11, 11, 11])
    gst_rows = [[f"{rate:g}%", v[0], round(v[1] / 2, 2), round(v[1] / 2, 2), v[1]] for rate, v in ctx["gst"].items()]
    gst_rows.append(["Total output GST", round(sum(v[0] for v in ctx["gst"].values()), 2), "", "",
                     round(sum(v[1] for v in ctx["gst"].values()), 2)])
    gst_rows.append(["Input GST on purchases (estimate)", "", "", "", ctx["input_gst"]])
    sheet(wb.create_sheet("GST"), ["GST rate", "Taxable value (₹)", "CGST (₹)", "SGST (₹)", "Total GST (₹)"],
          gst_rows, [32, 16, 11, 11, 13])
    if ctx["stays"]:
        sheet(wb.create_sheet("Hotel stays"),
              ["Hotel", "Room", "Type", "Guest", "Check-in", "Nights", "Rate/night (₹)", "Services (₹)",
               "Advance (₹)", "Total (₹)", "Check-out", "Paid by", "Status"],
              [[s["business_name"], s["room_number"], s["room_type"], s["guest_name"],
                s["checkin_at"][:16].replace("T", " "), s["nights"], s["rate_inr"], s["services_total_inr"],
                s["advance_inr"], s["total_inr"], (s["checkout_at"] or "")[:16].replace("T", " "),
                MODE_LABEL.get((s.get("bill") or {}).get("payment_mode"), ""), s["status"]]
               for s in ctx["stays"]], [16, 6, 9, 18, 17, 7, 13, 12, 11, 10, 17, 9, 7])
        sheet(wb.create_sheet("Hotel services"),
              ["Date & time", "Room", "Guest", "Service", "Qty", "Rate (₹)", "GST %", "Amount (₹)"],
              [[x["created_at"][:16].replace("T", " "), s["room_number"], s["guest_name"], x["name"], x["qty"],
                x["rate_inr"], x["gst_rate"], x["amount_inr"]] for s in ctx["stays"] for x in s["services"]],
              [17, 6, 18, 16, 6, 9, 7, 11])


# ---------------------------------------------------------------- PDF
def build_pdf(ctx: dict) -> bytes:
    """Daily report. Uses Roman text and 'Rs.' (built-in PDF fonts have no ₹ or Indic glyphs)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    def ascii_(s):
        return (s or "").encode("ascii", "ignore").decode() or "-"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"{SHOP} - {ctx['label']}")
    st = getSampleStyleSheet()
    t = ctx["totals"]
    style = TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F5132")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
                        ("FONTSIZE", (0, 0), (-1, -1), 9)])
    story = [
        Paragraph(f"{ascii_(SHOP)} - BolKhata report", st["Title"]),
        Paragraph(f"Period: {ctx['label']}", st["Normal"]),
        Spacer(1, 10),
        Table([["Cash sales", "Udhaar given", "Payments received", "Total due"],
               [f"Rs. {t['cash']:,}", f"Rs. {t['udhaar']:,}", f"Rs. {t['payment']:,}",
                f"Rs. {ctx['total_due']:,}"]], style=style),
        Spacer(1, 14), Paragraph("Entries", st["Heading2"]),
    ]
    rows = [["Time", "Customer", "Type", "Items", "Amount"]] + [
        [r["created_at"][11:16], ascii_(r["customer_name"] or "Walk-in"), TYPE_LABEL[r["type"]],
         ascii_(_items(r["items"]))[:40], f"Rs. {r['amount_inr']:,}"]
        for r in ctx["rows"] if r.get("note") != "opening balance"]
    story.append(Table(rows if len(rows) > 1 else rows + [["-", "No entries", "", "", ""]],
                       style=style, repeatRows=1))
    if ctx["payments"]:
        story += [Spacer(1, 14), Paragraph("Online payments by account", st["Heading2"]),
                  Table([["Account", "Received"]] + [[ascii_(a), f"Rs. {v:,}"]
                                                     for a, v in ctx["by_account"].items()],
                        style=style)]
    story += [Spacer(1, 14), Paragraph("Who owes the most", st["Heading2"]),
              Table([["Customer", "Due"]] + [[ascii_(c["name"]), f"Rs. {c['balance_inr']:,}"]
                                             for c in ctx["customers"][:10]], style=style)]
    if ctx["bills"]:
        story += [Spacer(1, 14), Paragraph("Bills (only fully paid or udhaar bills get a number)", st["Heading2"]),
                  Table([["Bill no", "Mode", "Total", "GST"]] + [
                      [b["bill_no"], MODE_LABEL.get(b["payment_mode"], b["payment_mode"] or "-"),
                       f"Rs. {b['total_inr']:,.2f}", f"Rs. {b['gst_inr']:,.2f}"] for b in ctx["bills"][-25:]],
                      style=style, repeatRows=1)]
    story += [Spacer(1, 14), Paragraph("Stock", st["Heading2"]),
              Table([["Product", "In stock", "Reorder at", "Status"]] + [
                  [ascii_(p["name"]), f"{p['stock_qty']:g} {p['unit']}", f"{p['reorder_level']:g}",
                   "LOW" if p["stock_qty"] <= p["reorder_level"] else "ok"]
                  for p in ctx["products"] if p["kind"] == "goods"], style=style, repeatRows=1)]
    if ctx["suppliers"]:
        story += [Spacer(1, 14), Paragraph("Suppliers", st["Heading2"]),
                  Table([["Supplier", "GSTIN", "Billed", "Due"]] + [
                      [ascii_(x["name"]), x["gstin"] or "-", f"Rs. {x['billed_inr']:,.0f}", f"Rs. {x['due_inr']:,.0f}"]
                      for x in ctx["suppliers"]], style=style)]
    if ctx["gst"]:
        story += [Spacer(1, 14), Paragraph("GST on bills", st["Heading2"]),
                  Table([["Rate", "Taxable", "CGST", "SGST"]] + [
                      [f"{r:g}%", f"Rs. {v[0]:,.2f}", f"Rs. {v[1] / 2:,.2f}", f"Rs. {v[1] / 2:,.2f}"]
                      for r, v in ctx["gst"].items()], style=style)]
    if ctx["stays"]:
        story += [Spacer(1, 14), Paragraph("Hotel stays", st["Heading2"]),
                  Table([["Room", "Guest", "Nights", "Total", "Paid by", "Status"]] + [
                      [s["room_number"], ascii_(s["guest_name"]), str(s["nights"]), f"Rs. {s['total_inr']:,.0f}",
                       MODE_LABEL.get((s.get("bill") or {}).get("payment_mode"), "-"), s["status"]]
                      for s in ctx["stays"]], style=style, repeatRows=1)]
    if ctx["restock"]:
        story += [Spacer(1, 14), Paragraph("To order tomorrow", st["Heading2"]),
                  Paragraph(", ".join(ascii_(r["item_name"]) for r in ctx["restock"]), st["Normal"])]
    doc.build(story)
    return buf.getvalue()


# ---------------------------------------------------------------- Word
def build_docx(ctx: dict) -> bytes:
    from docx import Document

    d = Document()
    t = ctx["totals"]
    d.add_heading(f"{SHOP} — BolKhata report", 0)
    d.add_paragraph(f"Period: {ctx['label']}")
    d.add_heading("Summary", level=1)
    for k, v in [("Cash sales", t["cash"]), ("Udhaar given", t["udhaar"]),
                 ("Payments received", t["payment"]), ("Total due from customers", ctx["total_due"])]:
        d.add_paragraph(f"{k}: ₹{v:,}", style="List Bullet")


    def table(headers, rows):
        tb = d.add_table(rows=1, cols=len(headers))
        tb.style = "Light Grid Accent 1"
        for i, h in enumerate(headers):
            tb.rows[0].cells[i].text = h
        for r in rows:
            cells = tb.add_row().cells
            for i, v in enumerate(r):
                cells[i].text = str(v)

    if ctx["payments"]:
        d.add_heading("Online payments (UPI / QR / tap & pay)", level=1)
        table(["Account", "Received (₹)"], [[a, f"{v:,}"] for a, v in ctx["by_account"].items()])
        d.add_paragraph("")
        table(["Date", "Account", "Amount (₹)", "How", "Payer"],
              [[p["created_at"][:16].replace("T", " "), p["account_label"], f"{p['amount_inr']:,}",
                METHOD_LABEL.get(p["method"], p["method"]), p["payer_name"] or "-"]
               for p in ctx["payments"]])
    d.add_heading("Khata: who owes what", level=1)
    table(["Customer", "Phone", "Due (₹)"],
          [[c["name"], c["phone"] or "-", f"{c['balance_inr']:,}"] for c in ctx["customers"]])
    d.add_heading("Entries", level=1)
    table(["Date", "Customer", "Type", "Items", "Amount (₹)"],
          [[r["created_at"][:16].replace("T", " "), r["customer_name"] or "Walk-in",
            TYPE_LABEL[r["type"]], _items(r["items"]) or "-", f"{r['amount_inr']:,}"]
           for r in ctx["rows"] if r.get("note") != "opening balance"])
    if ctx["bills"]:
        d.add_heading("Bills", level=1)
        d.add_paragraph("A bill gets its number only after the full amount is paid (or written as udhaar).")
        table(["Bill no", "Paid at", "Customer / guest", "Mode", "Total (₹)", "GST (₹)"],
              [[b["bill_no"], (b["paid_at"] or "")[:16].replace("T", " "), b.get("customer_name") or "Walk-in",
                MODE_LABEL.get(b["payment_mode"], b["payment_mode"] or "-"), f"{b['total_inr']:,.2f}",
                f"{b['gst_inr']:,.2f}"] for b in ctx["bills"]])
    d.add_heading("Stock", level=1)
    d.add_paragraph(f"Stock value at cost: ₹{ctx['stock_value']:,.0f}. Low on stock: "
                    + (", ".join(p["name"] for p in ctx["low_stock"]) or "none") + ".")
    table(["Product", "Category", "In stock", "Reorder at", "Cost (₹)", "MRP (₹)", "GST %"],
          [[p["name"], p["category"] or "-", f"{p['stock_qty']:g} {p['unit']}", f"{p['reorder_level']:g}",
            f"{p['cost_inr']:g}", f"{p['price_inr']:g}", f"{p['gst_rate']:g}"]
           for p in ctx["products"] if p["kind"] == "goods"])
    if ctx["expiring"]:
        d.add_heading("Expiring in the next 30 days", level=2)
        table(["Product", "Batch", "Expiry", "Qty left"],
              [[e["name"], e["batch_no"] or "-", e["expiry_date"], f"{e['qty_left']:g}"] for e in ctx["expiring"]])
    if ctx["purchases"]:
        d.add_heading("Stock received from suppliers", level=1)
        table(["Date", "Supplier", "GSTIN", "Invoice", "Total (₹)", "Paid (₹)", "Due (₹)"],
              [[p["created_at"][:10], p["supplier_name"], p["gstin"] or "-", p["invoice_no"] or "-",
                f"{p['total_inr']:,.0f}", f"{p['paid_inr']:,.0f}", f"{p['due_inr']:,.0f}"] for p in ctx["purchases"]])
    if ctx["suppliers"]:
        d.add_heading("Supplier dues", level=2)
        table(["Supplier", "Billed (₹)", "Paid (₹)", "Due (₹)"],
              [[x["name"], f"{x['billed_inr']:,.0f}", f"{x['paid_inr']:,.0f}", f"{x['due_inr']:,.0f}"]
               for x in ctx["suppliers"]])
    if ctx["gst"]:
        d.add_heading("GST on bills", level=1)
        table(["Rate", "Taxable (₹)", "CGST (₹)", "SGST (₹)"],
              [[f"{r:g}%", f"{v[0]:,.2f}", f"{v[1] / 2:,.2f}", f"{v[1] / 2:,.2f}"] for r, v in ctx["gst"].items()])
        d.add_paragraph("Rates in the app are a starting point. Check them with your CA before filing.")
    if ctx["stays"]:
        d.add_heading("Hotel", level=1)
        table(["Hotel", "Room", "Guest", "Check-in", "Nights", "Services (₹)", "Total (₹)", "Paid by", "Status"],
              [[s["business_name"], s["room_number"], s["guest_name"], s["checkin_at"][:16].replace("T", " "),
                str(s["nights"]), f"{s['services_total_inr']:,.0f}", f"{s['total_inr']:,.0f}",
                MODE_LABEL.get((s.get("bill") or {}).get("payment_mode"), "-"), s["status"]] for s in ctx["stays"]])
    if ctx["restock"]:
        d.add_heading("To order", level=1)
        for r in ctx["restock"]:
            d.add_paragraph(r["item_name"], style="List Bullet")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- PowerPoint
def build_pptx(ctx: dict) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    prs = Presentation()
    t = ctx["totals"]
    green = RGBColor(0x0F, 0x51, 0x32)

    def slide(title, lines):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        s.shapes.title.text_frame.paragraphs[0].font.color.rgb = green
        body = s.placeholders[1].text_frame
        body.text = lines[0] if lines else "-"
        for line in lines[1:]:
            body.add_paragraph().text = line
        for p in body.paragraphs:
            p.font.size = Pt(24)

    first = prs.slides.add_slide(prs.slide_layouts[0])
    first.shapes.title.text = SHOP
    first.placeholders[1].text = f"BolKhata report · {ctx['label']}"
    slide("Money this period", [f"Cash sales: ₹{t['cash']:,}", f"Udhaar given: ₹{t['udhaar']:,}",
                                f"Payments received: ₹{t['payment']:,}",
                                f"Total due from customers: ₹{ctx['total_due']:,}"])
    slide("Money received by bank account",
          [f"{a}: ₹{v:,}" for a, v in ctx["by_account"].items()] or ["No online payments"])
    slide("Who owes the most", [f"{c['name']}: ₹{c['balance_inr']:,}" for c in ctx["customers"][:5]])
    slide("To order", [r["item_name"] for r in ctx["restock"]] or ["Nothing pending"])
    slide("Bills and stock", [f"Bills made: {len(ctx['bills'])}, sales ₹{ctx['bill_total']:,.0f}"]
          + [f"{MODE_LABEL.get(m, m)}: ₹{v:,.0f}" for m, v in ctx["bills_by_mode"].items()]
          + [f"Stock value: ₹{ctx['stock_value']:,.0f}",
             "Low: " + (", ".join(p["name"] for p in ctx["low_stock"]) or "none")])
    slide("Suppliers", [f"{x['name']}: due ₹{x['due_inr']:,.0f}" for x in ctx["suppliers"]] or ["No suppliers yet"])
    if ctx["stays"]:
        slide("Hotel", [f"Room {s['room_number']} {s['guest_name']}: ₹{s['total_inr']:,.0f} ({s['status']})"
                        for s in ctx["stays"][:6]])
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


BUILDERS = {"xlsx": build_xlsx, "pdf": build_pdf, "docx": build_docx, "pptx": build_pptx}


def build(kind: str, period: str | None = None) -> tuple[bytes, str, str]:
    """Returns (file bytes, mime type, file name)."""
    period = period if period in ("today", "month", "all") else DEFAULT_PERIOD[kind]
    data = BUILDERS[kind](_context(period))
    name = f"bolkhata-{period}-{db.now().date().isoformat()}.{kind}"
    return data, KINDS[kind][0], name


def report_url(kind: str, period: str | None = None) -> str:
    return f"/api/report/{kind}?period={period or DEFAULT_PERIOD[kind]}"


# ---------------------------------------------------------------- UPI
def upi_id(account_id: int | None = None) -> str:
    """UPI ID of the given account, else the default account, else SHOP_UPI_ID."""
    accs = db.accounts()
    for a in accs:
        if account_id is None or a["id"] == account_id:
            return a["upi_id"]
    return os.getenv("SHOP_UPI_ID", "").strip()


def upi_link(amount: int | None = None, note: str = "BolKhata",
             account_id: int | None = None) -> str | None:
    """upi://pay link that GPay, PhonePe, Paytm and BHIM all open."""
    pa = upi_id(account_id)
    if not pa:
        return None
    link = f"upi://pay?pa={quote(pa)}&pn={quote(SHOP)}&cu=INR&tn={quote(note)}"
    if amount and amount > 0:
        link += f"&am={int(amount)}"
    return link


def upi_qr_png(amount: int | None = None, note: str = "BolKhata",
               account_id: int | None = None) -> bytes | None:
    link = upi_link(amount, note, account_id)
    if not link:
        return None
    import qrcode

    img = qrcode.make(link, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
