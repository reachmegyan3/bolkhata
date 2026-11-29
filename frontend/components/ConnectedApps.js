"use client";
// Connections to the apps already on the phone/PC: share files to any app (WhatsApp, Gmail,
// Drive, Excel, Word...), the phone dialer, UPI apps (GPay, PhonePe, Paytm) and contacts.
import { useState } from "react";
import { api, apiUrl } from "../lib/api";

const REPORTS = [
  { kind: "xlsx", label: "Excel", hint: "Poora khata, sab entries", period: "all" },
  { kind: "pdf", label: "PDF", hint: "Aaj ki report", period: "today" },
  { kind: "docx", label: "Word", hint: "Is mahine ki report", period: "month" },
  { kind: "pptx", label: "PowerPoint", hint: "Mahine ka summary", period: "month" },
];

async function fetchFile(url) {
  const res = await fetch(apiUrl(url));
  if (!res.ok) throw new Error("report failed");
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const name = (cd.match(/filename="([^"]+)"/) || [])[1] || "bolkhata-report";
  return new File([blob], name, { type: blob.type });
}

function download(file) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(file);
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/** Share to any app through the phone's share menu; falls back to a download on PCs. */
export async function shareReport(url, label) {
  const file = await fetchFile(url);
  if (navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file], title: `BolKhata ${label} report` });
      return;
    } catch (e) {
      if (e.name === "AbortError") return; // user closed the share menu
    }
  }
  download(file);
}

export function FileButtons({ url, label }) {
  const [busy, setBusy] = useState(false);
  const run = async (fn) => {
    setBusy(true);
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  };
  return (
    <span className="filebtns">
      <button disabled={busy} onClick={() => run(() => shareReport(url, label))}>
        Share {label} ↗
      </button>
      <button className="ghost" disabled={busy} onClick={() => run(async () => download(await fetchFile(url)))}>
        Download
      </button>
    </span>
  );
}

export function ReportsPanel() {
  return (
    <ul className="list">
      {REPORTS.map((r) => (
        <li key={r.kind}>
          <div>
            <b>{r.label}</b>
            <small>{r.hint}</small>
          </div>
          <FileButtons url={`/api/report/${r.kind}?period=${r.period}`} label={r.label} />
        </li>
      ))}
      <li className="empty">Ya boliye: “Aaj ka hisaab Excel mein bhejo”</li>
    </ul>
  );
}

export function UpiQr({ upi, onClose }) {
  const [pick, setPick] = useState(0);
  if (!upi) return null;
  const accts = upi.accounts?.length ? upi.accounts : [{ label: "UPI", upi_id: upi.id, qr: upi.qr, link: upi.link }];
  const a = accts[Math.min(pick, accts.length - 1)];
  return (
    <div className="upi" role="dialog">
      {accts.length > 1 && (
        <div className="options">
          {accts.map((x, i) => (
            <button key={x.label + i} className={i === pick ? "on" : ""} onClick={() => setPick(i)}>
              {x.label}
            </button>
          ))}
        </div>
      )}
      <img src={apiUrl(a.qr)} alt={`UPI QR for ₹${upi.amount}`} width="180" height="180" />
      <p>
        Scan karke ₹{upi.amount.toLocaleString("en-IN")} bhejiye · {a.upi_id}
      </p>
      <a className="wa" href={a.link}>
        UPI app kholo ↗
      </a>
      {onClose && (
        <button className="link" onClick={onClose}>
          Band karo
        </button>
      )}
    </div>
  );
}

/** Add a customer: pick from phone contacts (Android Chrome) or type name + number. */
export function AddCustomer({ lang, onSaved }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const canPick = typeof navigator !== "undefined" && "contacts" in navigator && "select" in (navigator.contacts || {});

  const pick = async () => {
    try {
      const [c] = await navigator.contacts.select(["name", "tel"], { multiple: false });
      if (c) {
        setName(c.name?.[0] || "");
        setPhone(c.tel?.[0] || "");
        setOpen(true);
      }
    } catch {
      setOpen(true);
    }
  };
  const save = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    onSaved(await api.addCustomer(name, phone, lang));
    setName("");
    setPhone("");
    setOpen(false);
  };

  return (
    <div className="addcust">
      {!open && (
        <div className="row">
          {canPick && <button onClick={pick}>+ Contacts se customer</button>}
          <button className={canPick ? "ghost" : ""} onClick={() => setOpen(true)}>
            + Naya customer
          </button>
        </div>
      )}
      {open && (
        <form onSubmit={save} className="row">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Naam" aria-label="Customer name" />
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone" inputMode="tel" aria-label="Phone" />
          <button type="submit">Save</button>
        </form>
      )}
    </div>
  );
}
