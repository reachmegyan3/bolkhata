"use client";
// Payments tab: the shop's bank accounts (each with its own UPI QR) and today's incoming
// payments, whether they came by UPI, QR scan or tap & pay on the soundbox.
import { useEffect, useState } from "react";
import { api, apiUrl } from "../lib/api";
import { FileButtons } from "./ConnectedApps";

const HOW = { upi: "UPI", qr: "QR", tap: "Tap & pay", card: "Card", netbanking: "Net banking" };
const rupees = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");

export default function PaymentsPanel({ refreshKey }) {
  const [accounts, setAccounts] = useState([]);
  const [pays, setPays] = useState(null);
  const [label, setLabel] = useState("");
  const [upi, setUpi] = useState("");
  const [qr, setQr] = useState(null);
  const [err, setErr] = useState("");

  const load = () => {
    api.accounts().then(setAccounts).catch(() => {});
    api.payments("today").then(setPays).catch(() => {});
  };
  useEffect(load, [refreshKey]);

  const add = async (e) => {
    e.preventDefault();
    setErr("");
    try {
      setAccounts(await api.addAccount(label.trim(), upi.trim()));
      setLabel("");
      setUpi("");
    } catch {
      setErr("UPI ID aisa hona chahiye: naam@bank");
    }
  };

  return (
    <div className="payments">
      <section className="paytotal">
        <div>
          <span>Aaj online aaye</span>
          <b className="green">{rupees(pays?.total)}</b>
        </div>
        <div className="byacc">
          {Object.entries(pays?.by_account || {}).map(([a, v]) => (
            <span key={a}>
              {a}: <b>{rupees(v)}</b>
            </span>
          ))}
        </div>
      </section>

      <h3>Bank accounts / UPI IDs</h3>
      <ul className="list">
        {accounts.map((a) => (
          <li key={a.id}>
            <div>
              <b>
                {a.label} {a.is_default ? <span className="badge note">default</span> : null}
              </b>
              <small>{a.upi_id}</small>
            </div>
            <div className="right">
              <button className="mini linklike" onClick={() => setQr(qr === a.id ? null : a.id)}>
                {qr === a.id ? "QR band" : "QR dikhao"}
              </button>
              <button className="mini linklike" onClick={async () => setAccounts(await api.removeAccount(a.id))}>
                Hatao
              </button>
            </div>
          </li>
        ))}
        {!accounts.length && <li className="empty">Koi UPI ID nahi. Neeche apna bank aur UPI ID jodiye.</li>}
      </ul>
      {qr && (
        <div className="upi">
          <img src={apiUrl(`/api/upi-qr?account_id=${qr}`)} alt="UPI QR" width="180" height="180" />
          <p>Customer koi bhi amount bhej sakta hai</p>
        </div>
      )}
      <form className="addcust row" onSubmit={add}>
        <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Bank (SBI)" aria-label="Bank name" />
        <input value={upi} onChange={(e) => setUpi(e.target.value)} placeholder="shop@sbi" aria-label="UPI ID" />
        <button type="submit" disabled={!label.trim() || !upi.trim()}>
          + Jodo
        </button>
      </form>
      {err && <p className="error">{err}</p>}

      <h3>Aaj ke payments</h3>
      <ul className="list">
        {pays?.payments?.map((p) => (
          <li key={p.id}>
            <div>
              <b>{p.customer_name || p.payer_name || "Customer"}</b>
              <small>
                {HOW[p.method] || p.method} · {p.account_label}
                {p.khata_txn_id ? " · khata mein jama" : ""}
                {p.source === "demo" ? " · demo" : ""}
              </small>
            </div>
            <div className="right">
              <b className="green">{rupees(p.amount_inr)}</b>
              <small>{new Date(p.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</small>
            </div>
          </li>
        ))}
        {pays && !pays.payments.length && <li className="empty">Abhi tak koi payment nahi aaya</li>}
      </ul>
      <FileButtons url="/api/report/xlsx?period=month" label="Excel" />

      <details className="tryme">
        <summary>Demo: payment aane ka test</summary>
        <p className="hint">
          Asli dukaan mein payment provider (PhonePe/Paytm/Razorpay soundbox) BolKhata ko webhook bhejta hai. Video ke liye
          yeh button ek nakli payment bhejta hai.
        </p>
        <button onClick={() => api.demoPayment().then(load)}>Demo payment bhejo</button>
      </details>
    </div>
  );
}
