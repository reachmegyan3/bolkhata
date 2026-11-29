# Run against a live server: python backend/tests/loadtest.py  (needs httpx)
"""Busy-shop load test: 3 QR codes paying at once, banks re-sending alerts, junk alerts."""
import asyncio, random, sys, time, httpx
BASE = "http://127.0.0.1:3000"
ACCOUNTS = ["kirana@sbi", "kirana@hdfcbank", "kirana@paytm"]
async def main(n=400, dup=100, junk=20):
    payments = [{"amount": random.choice([10, 20, 50, 99, 120, 240, 500, 1250]),
                 "account_upi": ACCOUNTS[i % 3], "method": random.choice(["upi", "qr", "tap"]),
                 "payer_name": random.choice(["R SHARMA", "Sunita", "guest", None]),
                 "payer_vpa": random.choice(["9000000001@ybl", "9000000003@okaxis", "x@upi"]),
                 "ref": f"LOAD{i}"} for i in range(n)]
    resend = random.sample(payments, dup)                      # bank retries
    junk_p = [{"amount": v, "account_upi": "kirana@sbi"} for v in [0, -1, 1e12]] * (junk // 3) + \
             [{"amount": "abc"}, {"no_amount": 1}]
    batch = payments + resend + junk_p
    random.shuffle(batch)
    codes = {}
    async with httpx.AsyncClient(base_url=BASE, timeout=60, limits=httpx.Limits(max_connections=200)) as c:
        t = time.time()
        async def send(b):
            for attempt in range(4):           # real webhook providers retry on network errors
                try:
                    r = await c.post("/api/payments/incoming", json=b)
                    codes[r.status_code] = codes.get(r.status_code, 0) + 1
                    return
                except httpx.TransportError:
                    codes["retried"] = codes.get("retried", 0) + 1
                    await asyncio.sleep(0.2 * (attempt + 1))
            codes["gave_up"] = codes.get("gave_up", 0) + 1
        async def voice():   # shopkeeper keeps talking during the rush
            for _ in range(20):
                r = await c.post("/api/command", json={"text": "aaj kitne payment aaye", "lang": "hinglish"})
                codes[("cmd", r.status_code)] = codes.get(("cmd", r.status_code), 0) + 1
        async def feed():
            for _ in range(20):
                r = await c.get("/api/payments/feed", params={"after": 0, "lang": "bn"})
                codes[("feed", r.status_code)] = codes.get(("feed", r.status_code), 0) + 1
        await asyncio.gather(*(send(b) for b in batch), voice(), feed())
        took = time.time() - t
        s = (await c.get("/api/payments", params={"period": "today"})).json()
    expected = sum(p["amount"] for p in payments)
    print(f"sent {len(batch)} alerts in {took:.1f}s -> status codes {codes}")
    print(f"stored {len(s['payments'])} (expected {n}), total ₹{s['total']} (expected ₹{expected})")
    print("by account:", s["by_account"])
    ok = len(s["payments"]) == n and s["total"] == expected and not any(
        isinstance(k, int) and k >= 500 or isinstance(k, tuple) and k[1] >= 500 for k in codes) \
        and "gave_up" not in codes
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
asyncio.run(main())
