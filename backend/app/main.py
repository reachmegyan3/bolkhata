"""BolKhata API (FastAPI). Also serves the built Next.js app, so one container = one port."""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db, engine, payments, reports
from .api_business import router as business_router
from .parser_llm import llm_enabled
from .i18n import LANGUAGES, lang_or_default
from .schemas import AccountIn, CommandIn, CustomerIn, PaymentIn, SpeakIn

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bolkhata")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.state()  # creates tables + 3 sample customers on first launch
    log.info("BolKhata ready. parser=%s stt=%s", "llm" if llm_enabled() else "rules",
             "sarvam" if os.getenv("SARVAM_API_KEY") else "browser")
    yield


app = FastAPI(title="BolKhata API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(business_router)


@app.get("/api/health")
def health():
    missing = [k for k in ("SARVAM_API_KEY", "LLM_API_KEY") if not os.getenv(k)]
    if not db.accounts():
        missing.append("SHOP_UPI_ID")
    return {
        "ok": True,
        "parser": "llm" if llm_enabled() else "rules",
        "stt": "sarvam" if os.getenv("SARVAM_API_KEY") else "browser",
        "tts": "sarvam" if os.getenv("SARVAM_API_KEY") else "browser",
        "languages": {code: {"name": v["name"], "browser": v["browser"],
                             "sarvam_voice": bool(v["tts"])} for code, v in LANGUAGES.items()},
        "keys_missing": missing,
        "notes": {
            "SARVAM_API_KEY": "key not set: using the browser's speech recognition and voice",
            "LLM_API_KEY": "key not set: using built-in rules (11 languages)",
            "SHOP_UPI_ID": "no UPI account yet: add one in the Payments tab",
        },
    }


@app.get("/api/state")
def get_state(lang: str = "hinglish"):
    return {**engine.state_for(lang), "pending": engine.pending_question()}


@app.post("/api/command")
def command(body: CommandIn):
    return engine.handle(body.text, body.lang)


@app.post("/api/restock/{rid}/{status}")
def restock_status(rid: int, status: str, lang: str = "hinglish"):
    if status not in ("pending", "done"):
        raise HTTPException(400, "status must be pending or done")
    db.set_restock_status(rid, status)
    return engine.state_for(lang)


@app.get("/api/report/{kind}")
def report(kind: str, period: str | None = None):
    """Excel / PDF / Word / PowerPoint report, ready to open or share to any app."""
    if kind not in reports.KINDS:
        raise HTTPException(404, "kind must be xlsx, pdf, docx or pptx")
    data, mime, name = reports.build(kind, period)
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/upi-qr")
def upi_qr(amount: int = 0, note: str = "BolKhata", account_id: int | None = None):
    """QR code the customer scans with GPay / PhonePe / Paytm to pay the shop."""
    png = reports.upi_qr_png(amount, note, account_id)
    if png is None:
        return JSONResponse(status_code=503, content={"error": "key not set",
                                                      "detail": "SHOP_UPI_ID not set"})
    return Response(png, media_type="image/png")


@app.post("/api/customers")
def add_customer(body: CustomerIn, lang: str = "hinglish"):
    """New customer, e.g. picked from the phone's contacts."""
    phone = "".join(ch for ch in (body.phone or "") if ch.isdigit())
    if len(phone) == 10:
        phone = "91" + phone
    db.add_customer(body.name.strip(), phone or None)
    return engine.state_for(lang)


@app.post("/api/customers/{cid}/phone")
def set_phone(cid: int, body: CustomerIn, lang: str = "hinglish"):
    phone = "".join(ch for ch in (body.phone or "") if ch.isdigit())
    if len(phone) == 10:
        phone = "91" + phone
    db.set_phone(cid, phone or None)
    return engine.state_for(lang)


# ---------------------------------------------------------------- bank accounts
@app.get("/api/accounts")
def list_accounts():
    return db.accounts()


@app.post("/api/accounts")
def create_account(body: AccountIn):
    if "@" not in body.upi_id:
        raise HTTPException(400, "UPI ID looks like name@bank")
    db.add_account(body.label.strip(), body.bank, body.upi_id.strip())
    return db.accounts()


@app.delete("/api/accounts/{aid}")
def remove_account(aid: int):
    db.delete_account(aid)
    return db.accounts()


# ---------------------------------------------------------------- incoming payments
def _check_secret(secret: str | None):
    expected = os.getenv("PAYMENTS_WEBHOOK_SECRET", "")
    if expected and secret != expected:
        raise HTTPException(401, "bad webhook secret")


@app.post("/api/payments/incoming")
def payment_incoming(body: PaymentIn, x_bolkhata_secret: str | None = Header(default=None)):
    """Generic webhook: any bank, payment provider or soundbox can post here."""
    _check_secret(x_bolkhata_secret)
    try:
        p = payments.record(body.amount, body.account_upi, body.account_label, body.method,
                            body.payer_name, body.payer_vpa, body.ref)
    except payments.PaymentError as e:
        raise HTTPException(422, str(e))
    # 200 for duplicates too, so the provider stops retrying an alert we already have
    return {"stored": bool(p), "duplicate": p is None, "payment": p}


@app.post("/api/payments/razorpay")
async def payment_razorpay(request: Request,
                           x_razorpay_signature: str | None = Header(default=None)):
    """Razorpay webhook (event payment.captured), signature checked with the webhook secret."""
    raw = await request.body()
    if not payments.verify_razorpay(raw, x_razorpay_signature):
        raise HTTPException(401, "bad signature or RAZORPAY_WEBHOOK_SECRET not set")
    try:
        fields = payments.from_razorpay(await request.json())
        if not fields:
            return {"ignored": True}
        p = payments.record(**fields)
    except (payments.PaymentError, KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, f"unexpected payload: {e}")
    return {"stored": bool(p), "duplicate": p is None}


@app.post("/api/payments/demo")
def payment_demo():
    """Demo only: pretend a customer just paid by UPI / QR / tap. Turn off with DEMO_PAYMENTS=off."""
    if os.getenv("DEMO_PAYMENTS", "on") == "off":
        raise HTTPException(403, "demo payments are off")
    return {"payment": payments.demo_payment()}


@app.get("/api/payments/feed")
def payment_feed(after: int = -1, lang: str = "hinglish"):
    """The app polls this. after=-1 returns just the latest id (nothing announced)."""
    if after < 0:
        return {"last_id": db.last_payment_id(), "payments": []}
    return engine.payment_feed(after, lang)


@app.get("/api/payments")
def list_payments(period: str = "today"):
    pays = db.payments_since(reports._period_start(period))
    by_acc: dict[str, int] = {}
    for p in pays:
        by_acc[p["account_label"]] = by_acc.get(p["account_label"], 0) + p["amount_inr"]
    return {"payments": pays, "by_account": by_acc, "total": sum(by_acc.values())}


@app.post("/api/reset")
def reset(lang: str = "hinglish"):
    db.reset()
    engine._clear_pending()
    return engine.state_for(lang)


@app.post("/api/stt")
async def speech_to_text(file: UploadFile = File(...), lang: str = Form("hinglish")):
    """Optional: Sarvam Saaras speech-to-text (22 Indian languages, code-mixed).

    Hindi/Hinglish/English are transcribed as spoken. For the other languages we ask
    Sarvam to translate the speech to English, which the parser reads reliably.
    """
    key = os.getenv("SARVAM_API_KEY")
    if not key:
        return JSONResponse(status_code=503, content={"error": "key not set",
                                                      "detail": "SARVAM_API_KEY not set"})
    lang = lang_or_default(lang)
    mode = "transcribe" if lang in ("hinglish", "hi", "en") else "translate"
    audio = await file.read()
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": key},
                files={"file": (file.filename or "audio.webm", audio,
                                file.content_type or "audio/webm")},
                data={"model": os.getenv("SARVAM_MODEL", "saaras:v4"), "mode": mode,
                      "language_code": LANGUAGES[lang]["stt"]},
            )
        resp.raise_for_status()
        data = resp.json()
        return {"transcript": data.get("transcript", ""), "mode": mode,
                "language_code": data.get("language_code")}
    except Exception as e:
        log.warning("Sarvam STT failed: %s", e)
        return JSONResponse(status_code=502, content={"error": "stt_failed", "detail": str(e)})


@app.post("/api/tts")
async def text_to_speech(body: SpeakIn):
    """Optional: Sarvam Bulbul voice for the reply. Returns base64 WAV.
    503 = use the browser's own voice instead (no key, or language not supported)."""
    key = os.getenv("SARVAM_API_KEY")
    code = LANGUAGES[lang_or_default(body.lang)]["tts"]
    if not key or not code:
        return JSONResponse(status_code=503, content={
            "error": "key not set" if not key else "language not supported by Sarvam voice"})
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={"api-subscription-key": key},
                json={"text": body.text[:2500], "language_code": code,
                      "model": os.getenv("SARVAM_TTS_MODEL", "bulbul:v3"),
                      "speaker": os.getenv("SARVAM_SPEAKER", "shubh")},
            )
        resp.raise_for_status()
        return {"audio": resp.json()["audios"][0], "format": "wav"}
    except Exception as e:
        log.warning("Sarvam TTS failed: %s", e)
        return JSONResponse(status_code=502, content={"error": "tts_failed", "detail": str(e)})


# Serve the exported Next.js frontend (built into ./static by the Dockerfile).
_static = Path(os.getenv("STATIC_DIR", Path(__file__).resolve().parent.parent / "static"))
if _static.is_dir():
    app.mount("/", StaticFiles(directory=_static, html=True), name="web")
else:
    @app.get("/")
    def root():
        return {"app": "BolKhata API", "frontend": "run `npm run dev` in /frontend (port 3000)"}
