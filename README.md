# BolKhata · बोलखाता

**A hands-free voice khata for kirana shops.** The shopkeeper speaks naturally in Hinglish or Hindi while serving customers. BolKhata writes the udhaar (credit) entry, updates the customer's balance, adds finished items to tomorrow's order list, and reads back a 3-second confirmation, all without touching the screen.

> "Ramesh ji ka do kilo aata aur ek liter tel 240 rupaye udhaar likh lo, aur Amul doodh khatam hai kal ke order mein daal do."
> → *"Amul Doodh kal ki order list mein joda. Ramesh Sharma ya Ramesh Verma?"* → "Sharma"
> → *"Ramesh Sharma ji ke khate mein 240 rupaye udhaar joda. Kul baaki 1,140 rupaye."*

It has grown into a voice assistant for selling and finance: counter billing that waits for full
payment, stock that updates itself, supplier deliveries with GSTIN, and a hotel desk. One owner can
run a kirana, a hotel or a bar from the same app and ask in the morning:
*"Suno BolKhata, Sea View mein aaj kitne check-in hue?"*

<<<<<<< Updated upstream
Entry for **India Runs on Voice** (Scaler × Wispr Flow), Track 04 · Livelihoods & Small Business.
=======
Entry for **India Runs on Voice** (Scaler × Wispr Flow), Track 04 · Livlihoods & Small Business.
>>>>>>> Stashed changes

## Run it (one command, no keys needed)

```bash
git clone https://github.com/reachmegyan3/bolkhata.git
cd bolkhata
docker compose up --build
```

Open **http://localhost:3000** in **Chrome or Edge**, allow the microphone, tap the mic and speak.
No `.env` file and no API keys are needed. The app starts with demo data: customers, stock, suppliers, bills and a hotel.

| Feature | Without keys (default) | With keys (optional, see `.env.example`) |
|---|---|---|
| Speech to text | Browser speech recognition (Chrome/Edge) | `SARVAM_API_KEY`: Sarvam Saaras, all 11 languages incl. Odia and Assamese |
| Understanding | Built-in rules: keywords for all 11 languages, any Indian script | `LLM_API_KEY`: any OpenAI-compatible LLM (Gemini default) |
| Voice reply | The phone/browser's own voice, if it has that language | `SARVAM_API_KEY`: Sarvam Bulbul voice (10 languages; Assamese uses the phone voice) |
| WhatsApp | Prefilled `wa.me` links in the day's language (no API) | same |

The screen shows a "key not set" note for each missing key. Tap **Demo commands** if you have no mic.

## Two ways to talk: tap or call its name

- **Tap** the big mic button.
- **Hands-free, like "Hey Google":** turn on **Hands-free** and just say
  **"Suno BolKhata, Ramesh ji ka 240 udhaar likh lo"**, or say "Suno BolKhata" and then
  the command. The name is recognised in every language and script ("बोलखाता", "বোলখাতা" ...).
  It stops listening for its name while it is speaking, then starts again. Hands-free mode
  keeps the screen on, so a phone on a stand at the counter stays ready.
- Limit: a web app can only listen while the page is open on screen. Listening with the phone
  locked, like Google Assistant, needs a native Android app (on the roadmap).

## Connected to the apps already on the phone or PC

| Say / tap | What opens |
|---|---|
| "Aaj ka hisaab **Excel** mein bhejo" | `.xlsx` (Summary, Khata, Transactions, Restock): Excel, Google Sheets, Numbers, WPS |
| "**PDF** report bhejo" | Today's report as a PDF |
| "Mahine ki report **Word** mein" | `.docx` monthly report: Word, Google Docs, Pages |
| "**PowerPoint** banao" | 4-slide `.pptx` summary: PowerPoint, Google Slides, Keynote |
| **Share** button | Phone share menu: WhatsApp, Gmail, Drive, Telegram... (download on a PC) |
| "Sunita ji ko **call** karo" | Phone dialer with her number |
| "Ramesh ka baaki batao" | Balance + **UPI QR** (GPay / PhonePe / Paytm / BHIM) for exactly that amount |
| WhatsApp reminder | Includes the shop's UPI ID |
| **+ Contacts se customer** | Picks name + number from phone contacts (Android Chrome); typing works everywhere |

The **Reports** tab has all four files one tap away. UPI features appear once `SHOP_UPI_ID`
is set. The app still runs without it and shows "not set".

## Payments from every bank: UPI, QR and tap & pay

Bigger shops have several UPI IDs and banks, each with its own QR, plus a soundbox with tap & pay.
BolKhata puts all of them in one place:

1. **Several accounts:** add each bank + UPI ID in the **Payments** tab (or set
   `SHOP_UPI_ACCOUNTS="SBI=shop@sbi,HDFC=shop@hdfcbank"`). Each has its own QR, and the
   pay-now QR can be switched between banks.
2. **Every payment is recorded automatically.** The shop's payment provider calls our webhook
   (`POST /api/payments/incoming`, or `/api/payments/razorpay` with signature check). UPI, QR
   scans and tap & pay all arrive the same way. The bank reference stops double counting.
3. **Spoken in the language of the day:** *"Ramesh Sharma se 500 rupaye HDFC mein aaye."*
4. **Recognises the customer** from the phone number in their UPI ID (or their name) and asks
   *"Ramesh Sharma ji se 500 rupaye jama karun?"* It never changes the khata without a yes.
5. **Saved to Excel with no touch:** after every payment, `reports/bolkhata-YYYY-MM.xlsx` is
   rewritten on the server (next to the database). It has a Payments sheet and totals per bank.
6. **Ask anytime:** "Aaj kitne payment aaye?" → *"Aaj 2 payment aaye, kul 620 rupaye.
   SBI: ₹120 · HDFC: ₹500"* + the Excel file. Word, PDF and PowerPoint reports include payments too.

Generic webhook body (any bank, PSP or soundbox integration can send this):

```json
POST /api/payments/incoming   (header X-BolKhata-Secret if PAYMENTS_WEBHOOK_SECRET is set)
{"amount": 500, "account_upi": "shop@hdfcbank", "method": "tap",
 "payer_name": "R SHARMA", "payer_vpa": "9000000001@ybl", "ref": "BANKREF123"}
```

**Demo vs real:** real payment alerts need a merchant account with a provider (PhonePe for
Business, Paytm, Razorpay, Cashfree) that sends webhooks. For the demo, the Payments tab has a
"Demo payment bhejo" button (turn off with `DEMO_PAYMENTS=off`).

**RBI and safety:** BolKhata never touches the money (it goes straight to the shop's bank),
never stores card numbers, keeps payment data on an Indian server, and was load-tested with 520
alerts from 3 QR codes at once with zero errors. Details: [docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## Billing, stock and suppliers (shops, malls, pharmacies)

| Say | What happens |
|---|---|
| "Bill banao 2 packet Maggi aur 1 kilo chawal" | Bill opens: *"Kul 88 rupaye. Payment kaise hoga: cash, UPI, card ya udhaar?"* |
| "Cash" → "50" | *"Abhi 38 rupaye kam hain. Poora payment hone par hi bill banega."* |
| "50" | *"Bill number BK-2026-0001 ban gaya. 12 rupaye wapas dijiye."* |
| "UPI" | Exact-amount QR. When the bank alert for that amount arrives, the bill completes by itself |
| "Udhaar Sunita" | Bill goes to Sunita's khata |
| "Kalinga Wholesale se 20 kilo chawal aaya, bill 1200, 500 diye" | Read-back, then stock +20 and supplier due ₹700 |
| "Kalinga ko 500 diye" | Supplier payment, new due |
| "Maggi kitna bacha?" · "Kya kya kam hai?" · "Kya expire hone wala hai?" · "Suppliers ka kitna baaki hai?" | Answers from the stock tables |

- **No bill until it is paid.** A bill gets its number (`BK-YYYY-NNNN`) only when the full amount is
  in, or when it is written to a customer's udhaar. Then, in one step: stock goes down, the sale is
  written to the khata, the customer gets a PDF receipt / WhatsApp, and the owner's copy is saved to
  the Excel file automatically.
- **Stock ledger.** Every change (purchase, sale, damage, expiry, return) is a row with the balance
  after it. Batches and expiry dates are tracked, and the batch that expires first is sold first.
- **GST.** Supplier GSTINs are checked (format and checksum). Prices include GST; bills and reports
  show taxable value, CGST and SGST per rate. Check the rates with your CA.
- See [docs/DATABASE.md](docs/DATABASE.md) for every table and a worked case study.

## Hotel desk and many businesses

| Say | What happens |
|---|---|
| "Room 301 mein Amit Kumar ka check-in, 2 raat, advance 5000" | Stay starts; tariff and GST slab come from the room type |
| "Room 102 mein 2 chai aur laundry 300" | Services added to the stay |
| "Room 102 checkout" | Final bill = nights + GST + services − advance, then the same payment flow. If the advance covered it: *"already paid"* |
| "Sea View mein aaj kitne check-in hue?" / "Kaun kaun ruka hai?" / "Aaj kya services di?" / "Checkout pe payment kaise mila?" | The owner's morning questions |
| "Sab business ka aaj ka total batao" | Today's sales of every business, and the total |

Room GST follows the slabs in force since 22 Sep 2025 (up to ₹1,000 exempt, up to ₹7,500 at 5%, above
at 18%). The demo adds **Sea View Hotel, Puri** next to the kirana, so both can be tried at once.

## 11 languages: the language of the day

On the first open each day, BolKhata asks **"Aaj kis bhasha mein baat karein?"**. Every reply,
on screen and spoken, and every WhatsApp message then uses that language:
Hinglish, Hindi, English, Bengali, Odia, Assamese, Telugu, Tamil, Marathi, Gujarati and Kannada.

- Replies are fixed templates written for each language (`backend/app/i18n.py`). Amounts are
  filled in by code, so a translation can never change a number.
- Understanding works in any Indian script. Text is converted to Roman letters
  (`রমেশ` → `ramesh`), so customer names match across scripts, even with grammar endings
  (`রমেশের`) or script quirks (Bengali `ভার্মা` = Verma, Tamil `சுனிதா` = Sunita).
- With a Sarvam key, speech in Bengali, Odia, Tamil and the other non-Hindi languages is
  translated to English by Sarvam before parsing, which is the most reliable path.

## What it does

- **Udhaar / payment / cash sale by voice**: "Sunita ji ne 200 rupaye diye", "do packet maggi 28 rupaye cash"
- **Spoken read-back after every action**, in Hindi
- **Voice correction**: "Galat hai, 210 karo" and "Last entry hatao" fix the latest entry and recompute the balance
- **Never saves a guess**:
  - two customers match → *"Ramesh Sharma ya Ramesh Verma?"*
  - amount missing → *"Kitne rupaye likhun?"*
  - entry above ₹500 or low confidence → *"Haan ya nahi boliye"* before saving
  - unclear speech → *"Shoor zyada tha, phir se boliye"*, and the mic reopens
- **Spoken numbers**: "do sau chaalis" / "two forty" → 240, "dedh sau" → 150
- **Restock list**: "Cheeni khatam ho gayi" adds Cheeni to tomorrow's order
- **Queries + WhatsApp**: "Aaj ka total aur Ramesh Sharma ka baaki batao, WhatsApp bhej do"
- Hands-free follow-ups: when BolKhata asks a question, it listens again automatically
- Mic button states: green = listening, amber = processing, blue = speaking. Installable as a PWA.

## How it works

```
Voice ──► Speech-to-text ──► Parser ──► Engine ──► SQLite ledger
          browser / Sarvam    rules / LLM   confirmations,   customers, transactions,
                              → strict JSON  corrections,     restock_items
                                             all maths in code
                                   │
                                   ▼
                     Spoken reply (TTS) + screen + WhatsApp link
```

- **backend/** — Python FastAPI. `parser_rules.py` (works offline, no key), `parser_llm.py` (optional), `engine.py` (dialog and safety rules), `db.py` (SQLite).
- **frontend/** — Next.js (static export). `app/page.js` is the UI, `lib/voice.js` handles mic, voice activity detection and TTS.
- **Dockerfile** builds the frontend, and FastAPI serves it together with the API on port 3000 (one container).

Parser output (same for rules and LLM):

```json
{"intent": "transaction", "customer_name": "Ramesh", "transaction_type": "udhaar",
 "items": [{"name": "Aata", "qty": 2, "unit": "kg"}, {"name": "Tel", "qty": 1, "unit": "litre"}],
 "amount_inr": 240, "restock_item": "Amul Doodh", "confidence": 0.95, "missing_field": null}
```

## Live link on Vercel

`vercel.json` deploys both parts as one Vercel project (Vercel Services, beta): the Next.js
frontend, and the FastAPI backend behind `/api`. Import the GitHub repo in Vercel and press
Deploy; no settings or keys are needed. On Vercel the database lives in `/tmp`, so the demo data
starts fresh whenever the server sleeps. For a real shop, use the Docker setup with its volume.

## Develop without Docker

```bash
# terminal 1: API on :8000
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest
uvicorn app.main:app --reload --port 8000
pytest -q                      # 67 tests, no keys needed

# terminal 2: UI on :3000
cd frontend && npm install
NEXT_PUBLIC_API_BASE=http://localhost:8000 npm run dev
```

Browsers allow the microphone only on `localhost` or `https`. To test on a phone, use the deployed HTTPS link.

## Limits (honest)

- Reply wording in each language should be checked by a native speaker.
- Without keys, other languages rely on keywords plus digits for amounts. Spoken number words
  are understood in Hindi and English only. With a Sarvam or LLM key this limit goes away.
- Browser speech recognition needs internet and works in Chrome/Edge (not Firefox). Not every
  browser has a mic or voice for Odia and Assamese. Sarvam covers both for the mic, and Odia
  for the voice.
- One device, no login or staff roles yet (biller vs owner). Many businesses share one database.
- The demo "customer scanned the QR" button fakes a bank alert. Real alerts need the shop's payment
  provider to call the webhook.
- GST rates and HSN codes are a starting point, not tax advice.

## Built with Wispr Flow

This project was built by voice, the same way a shopkeeper would use BolKhata.

- **Round 1:** the Idea, Prompt and Impact answers were dictated with Wispr Flow.
- **Round 2:** features, bug reports and fixes were explained to the AI coding assistant by speaking
  through Wispr Flow, in a mix of Hindi and English, instead of typing them.
