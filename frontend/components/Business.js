"use client";
// Bill, Stock and Hotel tabs. Everything here can also be done by voice; these are the forms
// for the biller and the owner.
import { useEffect, useState } from "react";
import { api, apiUrl } from "../lib/api";
import { FileButtons, UpiQr } from "./ConnectedApps";

const rupees = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const qty = (n) => Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 3 });
const MODE = { cash: "Cash", upi: "UPI", card: "Card", udhaar: "Udhaar", advance: "Advance" };
const when = (iso) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";

function Err({ msg }) {
  return msg ? <p className="error">{msg}</p> : null;
}

// ---------------------------------------------------------------- Bill
export function BillPanel({ data, lang, onChange }) {
  const retail = data?.retail;
  const products = (retail?.products || []).filter((p) => p.business_id === 1);
  const [bill, setBill] = useState(retail?.active_bill || null);
  const [done, setDone] = useState(null);
  const [pid, setPid] = useState("");
  const [q, setQ] = useState(1);
  const [cash, setCash] = useState("");
  const [cust, setCust] = useState("");
  const [history, setHistory] = useState([]);
  const [err, setErr] = useState("");
  const [warn, setWarn] = useState([]);
  const [upi, setUpi] = useState(null);

  useEffect(() => setBill(retail?.active_bill || null), [retail?.active_bill?.id, retail?.active_bill?.status, retail?.active_bill?.total_inr]);
  useEffect(() => {
    api.bills().then((r) => setHistory(r.bills)).catch(() => {});
  }, [done, data]);

  const run = async (fn) => {
    setErr("");
    try {
      return await fn();
    } catch (e) {
      setErr(e.message);
    }
  };
  const finish = (r) => {
    if (r?.bill?.bill_no) {
      setDone(r.bill);
      setBill(null);
      setCash("");
    } else if (r?.bill) setBill(r.bill);
    setUpi(r?.upi || null);
    if (r?.state) onChange(r.state);
  };

  const add = () =>
    run(async () => {
      const b = bill || (await api.newBill());
      const r = await api.billAdd(b.id, Number(pid), Number(q));
      setBill(r.bill);
      setWarn(r.warnings || []);
      setDone(null);
      setQ(1);
    });
  const pay = (mode, extra = {}) => run(async () => finish(await api.billPay(bill.id, { mode, ...extra }, lang)));
  const demoUpi = () =>
    run(async () => {
      await api.billDemoUpi(bill.id);
      const r = await api.bills();
      const b = r.bills.find((x) => x.id === bill.id);
      if (b) finish({ bill: b, state: await api.state(lang) });
    });

  const due = bill ? bill.due_inr : 0;
  const change = bill && cash ? Math.max(0, Number(cash) + bill.paid_inr - bill.total_inr) : 0;

  return (
    <div className="biz">
      <p className="hint">Boliye: “Bill banao 2 packet Maggi aur 1 kilo chawal” → “UPI”. Bill tabhi banta hai jab poora paisa mil jaye.</p>
      <section className="card">
        <h3>Counter bill {bill ? <span className="badge note">{bill.status === "open" ? "ban raha hai" : "payment ka intezaar"}</span> : null}</h3>
        <div className="row">
          <select value={pid} onChange={(e) => setPid(e.target.value)} aria-label="Product">
            <option value="">Saamaan chuniye…</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} · {rupees(p.price_inr)}/{p.unit} · stock {qty(p.stock_qty)}
              </option>
            ))}
          </select>
          <input type="number" min="0.001" step="any" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Quantity" style={{ width: 70 }} />
          <button onClick={add} disabled={!pid || !(q > 0)}>
            Jodo
          </button>
        </div>
        {warn.length > 0 && <p className="error">Stock kam hai: {warn.join(", ")}</p>}
        {bill?.items?.length > 0 && (
          <table className="tbl">
            <tbody>
              {bill.items.map((i) => (
                <tr key={i.id}>
                  <td>{i.name}</td>
                  <td>
                    {qty(i.qty)} {i.unit}
                  </td>
                  <td className="r">{rupees(i.amount_inr)}</td>
                  <td>
                    {bill.status === "open" && (
                      <button className="link" onClick={() => run(async () => setBill(await api.billRemove(bill.id, i.id)))} aria-label={`Remove ${i.name}`}>
                        ✕
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              <tr>
                <td colSpan={2}>GST (included) CGST {rupees(bill.cgst_inr)} + SGST {rupees(bill.sgst_inr)}</td>
                <td className="r">
                  <b>{rupees(bill.total_inr)}</b>
                </td>
                <td />
              </tr>
              {bill.paid_inr > 0 && (
                <tr>
                  <td colSpan={2}>Mil gaye / baaki</td>
                  <td className="r">
                    {rupees(bill.paid_inr)} / <b className="red">{rupees(due)}</b>
                  </td>
                  <td />
                </tr>
              )}
            </tbody>
          </table>
        )}
        {bill?.items?.length > 0 && (
          <>
            <p>
              <b>Customer kaise pay karega?</b>
            </p>
            <div className="options">
              {["cash", "upi", "card", "udhaar"].map((m) => (
                <button key={m} className={bill.payment_mode === m ? "on" : ""} onClick={() => (m === "udhaar" ? setBill({ ...bill, payment_mode: "udhaar" }) : pay(m))}>
                  {MODE[m]}
                </button>
              ))}
            </div>
            {bill.payment_mode === "cash" && (
              <div className="row">
                <input type="number" min="0" placeholder={`Kitne diye? (baaki ${rupees(due)})`} value={cash} onChange={(e) => setCash(e.target.value)} aria-label="Cash given" />
                <button onClick={() => pay("cash", { amount_inr: Number(cash) })} disabled={!(Number(cash) > 0)}>
                  Paisa liya
                </button>
                {change > 0 && <span className="green">Wapas: {rupees(change)}</span>}
              </div>
            )}
            {bill.payment_mode === "upi" && bill.status === "awaiting_payment" && (
              <>
                {upi || retail?.active_upi ? (
                  <UpiQr upi={upi || retail.active_upi} />
                ) : (
                  <p className="hint">Payments tab mein UPI ID jodiye, tab yahan QR aayega.</p>
                )}
                <div className="row">
                  <button onClick={() => pay("upi", { amount_inr: due })}>Payment mila (check kiya)</button>
                  <button className="link" onClick={demoUpi}>
                    Demo: customer ne QR scan kiya
                  </button>
                </div>
              </>
            )}
            {bill.payment_mode === "card" && bill.status === "awaiting_payment" && (
              <div className="row">
                <span>Card machine par {rupees(due)} lijiye.</span>
                <button onClick={() => pay("card", { amount_inr: due })}>Payment ho gaya</button>
              </div>
            )}
            {bill.payment_mode === "udhaar" && (
              <div className="row">
                <select value={cust} onChange={(e) => setCust(e.target.value)} aria-label="Customer">
                  <option value="">Kiske khate mein?</option>
                  {(data?.customers || []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <button disabled={!cust} onClick={() => pay("udhaar", { customer_id: Number(cust) })}>
                  Udhaar likho
                </button>
              </div>
            )}
            <button className="link" onClick={() => run(async () => (await api.billCancel(bill.id), setBill(null)))}>
              Bill cancel karo
            </button>
          </>
        )}
        <Err msg={err} />
      </section>

      {done && (
        <section className="card done">
          <h3>
            Bill {done.bill_no} ✓ <span className="badge note">{MODE[done.payment_mode] || done.payment_mode}</span>
          </h3>
          <p>
            Kul {rupees(done.total_inr)}
            {done.change_inr > 0 && <> · wapas {rupees(done.change_inr)}</>}
          </p>
          <p className="hint">Customer ki copy: share / WhatsApp. Admin ki copy Excel aur reports mein apne aap save ho gayi.</p>
          <FileButtons url={`/api/bills/${done.id}/pdf`} label="Bill" />
        </section>
      )}

      <h3>Aaj ke bills</h3>
      <ul className="list">
        {history.map((b) => (
          <li key={b.id}>
            <div>
              <b>{b.bill_no}</b> <span className="badge note">{MODE[b.payment_mode] || b.payment_mode}</span>
              <small>
                {b.items.map((i) => `${qty(i.qty)} ${i.name}`).join(", ")} {b.customer_name ? `· ${b.customer_name}` : ""}
              </small>
            </div>
            <div className="right">
              <b>{rupees(b.total_inr)}</b>
              <a className="mini" href={apiUrl(`/api/bills/${b.id}/pdf`)} target="_blank" rel="noreferrer">
                PDF ↗
              </a>
            </div>
          </li>
        ))}
        {history.length === 0 && <li>Aaj abhi tak koi bill nahi.</li>}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- Stock
const emptyLine = { product: "", qty: "", cost: "", batch_no: "", expiry_date: "" };

export function StockPanel({ onChange, lang }) {
  const [prods, setProds] = useState(null);
  const [sups, setSups] = useState([]);
  const [purs, setPurs] = useState([]);
  const [form, setForm] = useState({ supplier: "", gstin: "", invoice_no: "", total_inr: "", paid_inr: "", mode: "cash" });
  const [lines, setLines] = useState([{ ...emptyLine }]);
  const [np, setNp] = useState({ name: "", unit: "piece", price_inr: "", cost_inr: "", gst_rate: "0", stock_qty: "", reorder_level: "5", category: "" });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = () => {
    api.products().then(setProds).catch(() => {});
    api.suppliers().then((r) => setSups(r.suppliers)).catch(() => {});
    api.purchases().then((r) => setPurs(r.purchases.slice(0, 10))).catch(() => {});
  };
  useEffect(load, []);
  const after = async () => {
    load();
    onChange(await api.state(lang));
  };
  const run = async (fn, ok) => {
    setErr("");
    setMsg("");
    try {
      await fn();
      setMsg(ok);
      await after();
    } catch (e) {
      setErr(e.message);
    }
  };

  const savePurchase = (e) => {
    e.preventDefault();
    const items = lines
      .filter((l) => l.product.trim() && Number(l.qty) > 0)
      .map((l) => ({ product: l.product.trim(), qty: Number(l.qty), cost: l.cost ? Number(l.cost) : null, batch_no: l.batch_no || null, expiry_date: l.expiry_date || null }));
    run(
      () =>
        api.addPurchase({
          supplier: form.supplier.trim(),
          gstin: form.gstin.trim() || null,
          invoice_no: form.invoice_no.trim() || null,
          items,
          total_inr: form.total_inr ? Number(form.total_inr) : null,
          paid_inr: Number(form.paid_inr || 0),
          mode: form.mode,
        }),
      "Stock jud gaya, supplier ka hisaab update ho gaya."
    ).then(() => {
      setLines([{ ...emptyLine }]);
      setForm({ supplier: "", gstin: "", invoice_no: "", total_inr: "", paid_inr: "", mode: "cash" });
    });
  };

  const goods = (prods?.products || []).filter((p) => p.kind === "goods");
  return (
    <div className="biz">
      <p className="hint">Boliye: “Kalinga Wholesale se 20 kilo chawal aaya, bill 1200, 500 diye” · “Maggi kitna bacha?” · “Kya expire hone wala hai?”</p>
      <section className="paytotal">
        <div>
          <span>Stock ki keemat (cost)</span>
          <b>{rupees(prods?.stock_value_inr)}</b>
        </div>
        <div className="byacc">
          {(prods?.low_stock || []).length > 0 && (
            <span className="red">Kam: {prods.low_stock.map((p) => `${p.name} ${qty(p.stock_qty)}`).join(", ")}</span>
          )}
          {(prods?.expiring || []).length > 0 && (
            <span>Expiry: {prods.expiring.map((x) => `${x.name} ${x.expiry_date.slice(8, 10)}/${x.expiry_date.slice(5, 7)}`).join(", ")}</span>
          )}
        </div>
      </section>

      <details className="card">
        <summary>
          <b>Maal aaya (stock in)</b>
        </summary>
        <form onSubmit={savePurchase} className="formgrid">
          <input required placeholder="Supplier ka naam" value={form.supplier} onChange={(e) => setForm({ ...form, supplier: e.target.value })} />
          <input placeholder="GSTIN (15 akshar)" value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value.toUpperCase() })} maxLength={15} />
          <input placeholder="Invoice number" value={form.invoice_no} onChange={(e) => setForm({ ...form, invoice_no: e.target.value })} />
          {lines.map((l, i) => (
            <div className="row" key={i}>
              <input list="prodnames" placeholder="Saamaan" value={l.product} onChange={(e) => setLines(lines.map((x, k) => (k === i ? { ...x, product: e.target.value } : x)))} />
              <input type="number" min="0" step="any" placeholder="Qty" value={l.qty} style={{ width: 64 }} onChange={(e) => setLines(lines.map((x, k) => (k === i ? { ...x, qty: e.target.value } : x)))} />
              <input type="number" min="0" step="any" placeholder="Cost/unit" value={l.cost} style={{ width: 84 }} onChange={(e) => setLines(lines.map((x, k) => (k === i ? { ...x, cost: e.target.value } : x)))} />
              <input placeholder="Batch" value={l.batch_no} style={{ width: 70 }} onChange={(e) => setLines(lines.map((x, k) => (k === i ? { ...x, batch_no: e.target.value } : x)))} />
              <input type="date" aria-label="Expiry date" value={l.expiry_date} onChange={(e) => setLines(lines.map((x, k) => (k === i ? { ...x, expiry_date: e.target.value } : x)))} />
            </div>
          ))}
          <datalist id="prodnames">
            {goods.map((p) => (
              <option key={p.id} value={p.name} />
            ))}
          </datalist>
          <button type="button" className="link" onClick={() => setLines([...lines, { ...emptyLine }])}>
            + aur saamaan
          </button>
          <div className="row">
            <input type="number" min="0" placeholder="Bill total ₹" value={form.total_inr} onChange={(e) => setForm({ ...form, total_inr: e.target.value })} />
            <input type="number" min="0" placeholder="Abhi diye ₹" value={form.paid_inr} onChange={(e) => setForm({ ...form, paid_inr: e.target.value })} />
            <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })} aria-label="Paid by">
              <option value="cash">Cash</option>
              <option value="upi">UPI</option>
              <option value="neft">NEFT</option>
              <option value="cheque">Cheque</option>
            </select>
          </div>
          <button type="submit">Stock mein jodo</button>
        </form>
      </details>

      <details className="card">
        <summary>
          <b>Naya saamaan</b>
        </summary>
        <form
          className="formgrid"
          onSubmit={(e) => {
            e.preventDefault();
            run(
              () =>
                api.addProduct({
                  ...np,
                  price_inr: Number(np.price_inr || 0),
                  cost_inr: Number(np.cost_inr || 0),
                  gst_rate: Number(np.gst_rate || 0),
                  stock_qty: Number(np.stock_qty || 0),
                  reorder_level: Number(np.reorder_level || 0),
                }),
              `${np.name} jud gaya.`
            ).then(() => setNp({ ...np, name: "", price_inr: "", cost_inr: "", stock_qty: "" }));
          }}
        >
          <input required placeholder="Naam (jaise Surf Excel 1kg)" value={np.name} onChange={(e) => setNp({ ...np, name: e.target.value })} />
          <div className="row">
            <select value={np.unit} onChange={(e) => setNp({ ...np, unit: e.target.value })} aria-label="Unit">
              {["piece", "packet", "kg", "litre", "bottle", "box", "strip"].map((u) => (
                <option key={u}>{u}</option>
              ))}
            </select>
            <input type="number" min="0" step="any" placeholder="MRP ₹" value={np.price_inr} onChange={(e) => setNp({ ...np, price_inr: e.target.value })} />
            <input type="number" min="0" step="any" placeholder="Cost ₹" value={np.cost_inr} onChange={(e) => setNp({ ...np, cost_inr: e.target.value })} />
          </div>
          <div className="row">
            <select value={np.gst_rate} onChange={(e) => setNp({ ...np, gst_rate: e.target.value })} aria-label="GST rate">
              {["0", "5", "12", "18", "28", "40"].map((g) => (
                <option key={g} value={g}>
                  GST {g}%
                </option>
              ))}
            </select>
            <input type="number" min="0" step="any" placeholder="Abhi stock" value={np.stock_qty} onChange={(e) => setNp({ ...np, stock_qty: e.target.value })} />
            <input type="number" min="0" step="any" placeholder="Reorder at" value={np.reorder_level} onChange={(e) => setNp({ ...np, reorder_level: e.target.value })} />
          </div>
          <input placeholder="Category (Grocery, Dairy, Medicine…)" value={np.category} onChange={(e) => setNp({ ...np, category: e.target.value })} />
          <button type="submit">Jodo</button>
        </form>
      </details>
      {msg && <p className="green">{msg}</p>}
      <Err msg={err} />

      <h3>Stock</h3>
      <ul className="list">
        {goods.map((p) => (
          <li key={p.id} className={p.stock_qty <= p.reorder_level ? "low" : ""}>
            <div>
              <b>{p.name}</b> {p.stock_qty <= p.reorder_level && <span className="badge udhaar">kam</span>}
              <small>
                {p.category || "-"} · MRP {rupees(p.price_inr)} · GST {p.gst_rate}% {p.hsn ? `· HSN ${p.hsn}` : ""}
              </small>
            </div>
            <div className="right">
              <b>
                {qty(p.stock_qty)} {p.unit}
              </b>
              <span>
                <button className="mini" onClick={() => run(() => api.adjust(p.id, -1, "damage", "kharab"), `${p.name}: 1 kharab likha`)} aria-label={`1 ${p.name} damaged`}>
                  −1 kharab
                </button>
              </span>
            </div>
          </li>
        ))}
      </ul>

      <h3>Suppliers</h3>
      <ul className="list">
        {sups.map((s) => (
          <li key={s.id}>
            <div>
              <b>{s.name}</b> {s.gstin && <span className={"badge " + (s.gstin_valid ? "payment" : "udhaar")}>{s.gstin}</span>}
              <small>
                Bill {rupees(s.billed_inr)} · diye {rupees(s.paid_inr)}
              </small>
            </div>
            <div className="right">
              <b className={s.due_inr > 0 ? "red" : "green"}>{rupees(s.due_inr)}</b>
              {s.due_inr > 0 && (
                <button
                  className="mini"
                  onClick={() => {
                    const v = prompt(`${s.name} ko kitne diye? (baaki ${rupees(s.due_inr)})`);
                    if (v && Number(v) > 0) run(() => api.paySupplier(s.id, Number(v), "cash"), `${s.name} ko ${rupees(v)} diye.`);
                  }}
                >
                  Paisa diya
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>

      <h3>Haal ki deliveries</h3>
      <ul className="list">
        {purs.map((p) => (
          <li key={p.id}>
            <div>
              <b>{p.supplier_name}</b> <span className="badge note">{p.invoice_no || "no invoice"}</span>
              <small>{p.items.map((i) => `${qty(i.qty)} ${i.unit} ${i.name}${i.expiry_date ? ` (exp ${i.expiry_date})` : ""}`).join(", ")}</small>
            </div>
            <div className="right">
              <b>{rupees(p.total_inr)}</b>
              <small>{when(p.created_at)}</small>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- Hotel
export function HotelPanel({ lang, onChange, sendText }) {
  const [h, setH] = useState(null);
  const [ci, setCi] = useState({ room: "", guest: "", phone: "", nights: 1, advance_inr: "", advance_mode: "upi" });
  const [svc, setSvc] = useState({});
  const [err, setErr] = useState("");
  const load = () => api.hotel().then(setH).catch(() => {});
  useEffect(() => {
    load();
  }, []);
  const run = async (fn) => {
    setErr("");
    try {
      const r = await fn();
      load();
      onChange(await api.state(lang));
      return r;
    } catch (e) {
      setErr(e.message);
    }
  };
  if (h && !h.hotels?.length) return <p className="hint">Abhi koi hotel nahi juda. Demo data reset karne se Sea View Hotel aa jayega.</p>;
  const t = h?.today;
  const free = (h?.rooms || []).filter((r) => !r.stay_id && r.status === "free");
  const modeTotals = Object.entries(t?.checkout_by_mode || {});
  return (
    <div className="biz">
      <p className="hint">Boliye: “Sea View mein aaj kitne check-in hue?” · “Room 102 mein 2 chai” · “Room 102 checkout”</p>
      <section className="summary">
        <div>
          <span>Check-in aaj</span>
          <b>{t?.checkins?.length ?? "–"}</b>
        </div>
        <div>
          <span>Check-out aaj</span>
          <b>{t?.checkouts?.length ?? "–"}</b>
        </div>
        <div>
          <span>Kamre bhare</span>
          <b>
            {t?.occupied ?? "–"}/{t?.rooms ?? "–"}
          </b>
        </div>
        <div>
          <span>Checkout kamai</span>
          <b className="green">{rupees(t?.revenue_inr)}</b>
        </div>
      </section>
      {modeTotals.length > 0 && <p className="hint">Payment: {modeTotals.map(([m, v]) => `${MODE[m] || m} ${rupees(v)}`).join(" · ")}</p>}
      <div className="options">
        <button onClick={() => sendText("Hotel mein aaj kitne check-in hue")}>Aaj ka hotel report ▶</button>
        <button onClick={() => sendText("Sab business ka aaj ka total batao")}>Sab business ka total ▶</button>
      </div>

      <h3>Kamre</h3>
      <div className="rooms">
        {(h?.rooms || []).map((r) => (
          <div key={r.id} className={"room " + (r.stay_id ? "occ" : r.status)}>
            <b>{r.number}</b>
            <small>
              {r.room_type} · {rupees(r.tariff_inr)}
            </small>
            <small>{r.stay_id ? r.guest_name : r.status === "cleaning" ? "safai" : "khali"}</small>
            {r.status === "cleaning" && !r.stay_id && (
              <button className="mini" onClick={() => run(() => api.roomClean(r.id))}>
                Saaf ho gaya
              </button>
            )}
          </div>
        ))}
      </div>

      <details className="card">
        <summary>
          <b>Check-in</b>
        </summary>
        <form
          className="formgrid"
          onSubmit={(e) => {
            e.preventDefault();
            run(() =>
              api.checkIn({ ...ci, nights: Number(ci.nights), advance_inr: Number(ci.advance_inr || 0), business_id: h.hotels[0].id })
            ).then((r) => r && setCi({ room: "", guest: "", phone: "", nights: 1, advance_inr: "", advance_mode: "upi" }));
          }}
        >
          <div className="row">
            <select required value={ci.room} onChange={(e) => setCi({ ...ci, room: e.target.value })} aria-label="Room">
              <option value="">Room</option>
              {free.map((r) => (
                <option key={r.id} value={r.number}>
                  {r.number} {r.room_type} {rupees(r.tariff_inr)}
                </option>
              ))}
            </select>
            <input type="number" min="1" max="60" value={ci.nights} onChange={(e) => setCi({ ...ci, nights: e.target.value })} aria-label="Nights" style={{ width: 64 }} />
            <span>raat</span>
          </div>
          <input required placeholder="Guest ka naam" value={ci.guest} onChange={(e) => setCi({ ...ci, guest: e.target.value })} />
          <input placeholder="Phone (WhatsApp bill ke liye)" value={ci.phone} onChange={(e) => setCi({ ...ci, phone: e.target.value })} />
          <div className="row">
            <input type="number" min="0" placeholder="Advance ₹" value={ci.advance_inr} onChange={(e) => setCi({ ...ci, advance_inr: e.target.value })} />
            <select value={ci.advance_mode} onChange={(e) => setCi({ ...ci, advance_mode: e.target.value })} aria-label="Advance paid by">
              <option value="upi">UPI</option>
              <option value="cash">Cash</option>
              <option value="card">Card</option>
            </select>
          </div>
          <button type="submit">Check-in karo</button>
        </form>
      </details>
      <Err msg={err} />

      <h3>Abhi ruke hain</h3>
      <ul className="list">
        {(h?.staying || []).map((s) => (
          <li key={s.id}>
            <div>
              <b>
                {s.room_number} · {s.guest_name}
              </b>
              <small>
                {s.nights} raat × {rupees(s.rate_inr)} + GST {s.room_gst_rate}% · advance {rupees(s.advance_inr)} {s.advance_mode ? `(${MODE[s.advance_mode] || s.advance_mode})` : ""}
              </small>
              {s.services.length > 0 && <small>{s.services.map((x) => `${qty(x.qty)} ${x.name} ${rupees(x.amount_inr)}`).join(", ")}</small>}
              <div className="row">
                <select value={svc[s.id] || ""} onChange={(e) => setSvc({ ...svc, [s.id]: e.target.value })} aria-label="Service">
                  <option value="">+ service</option>
                  {["Tea", "Coffee", "Breakfast", "Meal Thali", "Laundry", "Mineral Water", "Spa", "Taxi"].map((n) => (
                    <option key={n}>{n}</option>
                  ))}
                </select>
                <button className="mini" disabled={!svc[s.id]} onClick={() => run(() => api.addService(s.id, svc[s.id], 1, null))}>
                  Jodo
                </button>
              </div>
            </div>
            <div className="right">
              <b>{rupees(s.total_inr)}</b>
              <small>baaki {rupees(s.due_inr)}</small>
              <button className="mini" onClick={() => sendText(`Room ${s.room_number} checkout`)}>
                Checkout ▶
              </button>
            </div>
          </li>
        ))}
        {h?.staying?.length === 0 && <li>Abhi koi guest nahi.</li>}
      </ul>

      <h3>Aaj ke checkout</h3>
      <ul className="list">
        {(t?.checkouts || []).map((s) => (
          <li key={s.id}>
            <div>
              <b>
                {s.room_number} · {s.guest_name}
              </b>
              <small>
                {s.nights} raat · services {rupees(s.services_total_inr)} · {when(s.checkout_at)}
              </small>
            </div>
            <div className="right">
              <b>{rupees(s.bill?.total_inr)}</b>
              <span className="badge note">{MODE[s.bill?.payment_mode] || s.bill?.payment_mode}</span>
              {s.bill_id && (
                <a className="mini" href={apiUrl(`/api/bills/${s.bill_id}/pdf`)} target="_blank" rel="noreferrer">
                  Bill ↗
                </a>
              )}
            </div>
          </li>
        ))}
        {t?.checkouts?.length === 0 && <li>Aaj abhi tak koi checkout nahi.</li>}
      </ul>
    </div>
  );
}
