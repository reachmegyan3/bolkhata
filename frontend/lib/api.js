// In Docker the API is on the same origin. In dev, set NEXT_PUBLIC_API_BASE=http://localhost:8000
const BASE = process.env.NEXT_PUBLIC_API_BASE || "";

async function call(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = "";
    try {
      detail = (await res.json()).detail;
    } catch {}
    throw new Error(typeof detail === "string" && detail ? detail : `${path} failed (${res.status})`);
  }
  return res.json();
}

export const apiUrl = (path) => BASE + path;

export const api = {
  accounts: () => call("/api/accounts"),
  addAccount: (label, upi_id) => call("/api/accounts", { method: "POST", body: JSON.stringify({ label, upi_id, bank: label }) }),
  removeAccount: (id) => call(`/api/accounts/${id}`, { method: "DELETE" }),
  payments: (period = "today") => call(`/api/payments?period=${period}`),
  paymentFeed: (after, lang) => call(`/api/payments/feed?after=${after}&lang=${lang}`),
  demoPayment: () => call("/api/payments/demo", { method: "POST" }),
  addCustomer: (name, phone, lang) =>
    call(`/api/customers?lang=${lang}`, { method: "POST", body: JSON.stringify({ name, phone }) }),
  setPhone: (id, phone, lang) =>
    call(`/api/customers/${id}/phone?lang=${lang}`, { method: "POST", body: JSON.stringify({ name: "-", phone }) }),
  health: () => call("/api/health"),
  state: (lang) => call(`/api/state?lang=${lang || "hinglish"}`),
  command: (text, lang) => call("/api/command", { method: "POST", body: JSON.stringify({ text, lang }) }),
  restock: (id, status, lang) => call(`/api/restock/${id}/${status}?lang=${lang}`, { method: "POST" }),
  reset: (lang) => call(`/api/reset?lang=${lang}`, { method: "POST" }),
  // counter bills (a bill number is given only after full payment)
  bills: () => call("/api/bills"),
  newBill: () => call("/api/bills", { method: "POST" }),
  billAdd: (id, product_id, qty) => call(`/api/bills/${id}/items`, { method: "POST", body: JSON.stringify({ product_id, qty }) }),
  billRemove: (id, itemId) => call(`/api/bills/${id}/items/${itemId}`, { method: "DELETE" }),
  billPay: (id, body, lang) => call(`/api/bills/${id}/pay?lang=${lang}`, { method: "POST", body: JSON.stringify(body) }),
  billCancel: (id) => call(`/api/bills/${id}/cancel`, { method: "POST" }),
  billDemoUpi: (id) => call(`/api/bills/${id}/demo-upi`, { method: "POST" }),
  // stock and suppliers
  products: () => call("/api/products"),
  addProduct: (p) => call("/api/products", { method: "POST", body: JSON.stringify(p) }),
  adjust: (id, change, reason, note) => call(`/api/products/${id}/adjust`, { method: "POST", body: JSON.stringify({ change, reason, note }) }),
  suppliers: () => call("/api/suppliers"),
  paySupplier: (id, amount_inr, mode) => call(`/api/suppliers/${id}/pay`, { method: "POST", body: JSON.stringify({ amount_inr, mode }) }),
  purchases: () => call("/api/purchases"),
  addPurchase: (p) => call("/api/purchases", { method: "POST", body: JSON.stringify(p) }),
  // hotel desk
  hotel: () => call("/api/hotel"),
  checkIn: (b) => call("/api/hotel/checkin", { method: "POST", body: JSON.stringify(b) }),
  addService: (sid, name, qty, amount_inr) => call(`/api/hotel/stays/${sid}/services`, { method: "POST", body: JSON.stringify({ name, qty, amount_inr }) }),
  checkOut: (sid) => call(`/api/hotel/stays/${sid}/checkout`, { method: "POST" }),
  roomClean: (rid) => call(`/api/hotel/rooms/${rid}/clean`, { method: "POST" }),
  // Optional Sarvam speech-to-text (only used when the server has SARVAM_API_KEY)
  stt: async (blob, lang) => {
    const form = new FormData();
    form.append("file", blob, "speech.webm");
    form.append("lang", lang);
    const res = await fetch(BASE + "/api/stt", { method: "POST", body: form });
    return res.json();
  },
  // Optional Sarvam voice for replies. Returns null when the browser voice should be used.
  tts: async (text, lang) => {
    const res = await fetch(BASE + "/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang }),
    });
    return res.ok ? res.json() : null;
  },
};
