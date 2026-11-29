# BolKhata: RBI rules and safety (how the design follows them)

> This is a design note for a prototype, not legal advice. Before going live with real shops,
> get it reviewed by a payments lawyer and by the payment provider the shop uses.

## 1. BolKhata never touches the money
The customer's UPI app sends money **directly to the shop's own bank account** through UPI (NPCI)
and the shop's licensed provider (bank / PhonePe for Business / Paytm / Razorpay ...).
BolKhata only **receives the "payment received" alert** and keeps the shop's records.

- It does not collect, hold, pool or settle funds, so it is not a Payment Aggregator. RBI's PA/PG
  guidelines (17 Mar 2020, updated) decide authorisation by whether the intermediary handles funds.
- The UPI QR codes contain the shop's own UPI ID (`upi://pay?pa=shop@bank...`), so money never
  passes through BolKhata.

## 2. No card data is stored
RBI: merchants must not store customer card credentials (tokenisation rules).
- BolKhata stores only: amount, account label, method, payer name / UPI ID, bank reference, time.
- `payments.scrub()` masks anything that looks like a card number (13-19 digits) to `XXXX1234`
  before it reaches the database or any report. Test: `test_card_numbers_are_never_stored...`.

## 3. Payment data stays in India
RBI circular "Storage of Payment System Data" (6 Apr 2018) requires payment data to be stored
only in India. For a real deployment:
- Host the server, database volume and backups in an Indian region (e.g. Mumbai / Hyderabad).
- The auto-saved Excel files are written next to the database (`/data/reports`), i.e. on the
  same Indian server.
- With the optional Sarvam key, speech is processed by Sarvam AI (Indian company). Check each
  provider's data location before launch.

## 4. Webhook security
- `PAYMENTS_WEBHOOK_SECRET`: alerts without the shared secret are rejected (401).
- Razorpay alerts are checked with HMAC-SHA256 (`X-Razorpay-Signature`).
- Every alert is validated: amount must be a real number between ₹1 and `MAX_PAYMENT_INR`
  (default ₹10 lakh). Bad alerts get 422 and are never saved.
- The bank reference is UNIQUE in the database: a provider re-sending the same alert can never
  double-count money (even with several server processes).

## 5. The khata never changes without the shopkeeper's yes
A payment that matches a customer is announced, then BolKhata asks *"Ramesh ji se 500 rupaye jama
karun?"*. A wrong match must never silently change someone's balance.

## 6. Customer privacy (India's DPDP Act, 2023)
- Store only what the shop needs (name, phone, balance). Ask customers before sending WhatsApp
  reminders.
- Roadmap: "delete my data" on request, and an export for the customer.

## 7. Udhaar is not lending by BolKhata
The khata records the shop's own informal credit to neighbours (no interest, no loans by us).
If BolKhata later offers credit or BNPL using this data, RBI's Digital Lending rules apply and it
must be done with a regulated lender.

## 8. Never crashes in a rush (tested)
`backend/tests/loadtest.py` against a live server, 1 and 4 workers:
520 alerts in ~8 s from 3 QR codes (SBI, HDFC, Paytm) incl. 100 bank re-sends and 20 broken
alerts, while the shopkeeper keeps talking → **0 server errors, 400/400 payments stored once,
totals exact to the rupee, Excel file complete.**

How: SQLite WAL mode + busy timeout, `INSERT OR IGNORE` on the bank reference, a single
Excel write per burst (debounced, atomic file swap), rush announcements summarised
("12 payment aaye, kul ₹1,860"), and validation before anything is stored.

## 9. Bills and GST

- A bill gets its number only after full payment (or when the shopkeeper writes it as udhaar),
  so there are no unpaid bills with numbers and no gaps from abandoned carts. Numbers run
  `BK-YYYY-0001` upward.
- Supplier GSTINs are checked for format and checksum before they are saved. A wrong GSTIN is
  refused, not stored.
- Bills show taxable value and CGST + SGST per rate (intra-state supply). Hotel rooms use the
  room-tariff slabs in force since 22 Sep 2025. These rates and the HSN/SAC codes are a starting
  point; the shop's CA should confirm them before filing returns. BolKhata does not file GST returns.
- A guest's advance is shown on the checkout bill, so the guest sees exactly what was already paid.
