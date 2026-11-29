"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { AddCustomer, FileButtons, ReportsPanel, UpiQr } from "../components/ConnectedApps";
import PaymentsPanel from "../components/Payments";
import { BillPanel, HotelPanel, StockPanel } from "../components/Business";
import {
  browserSpeechSupported,
  chime,
  hasBrowserVoice,
  listenWithBrowser,
  playBase64,
  recordWithVAD,
  speak,
  startWakeListener,
} from "../lib/voice";

// Language of the day. `browser` = code for the mic and the phone's own voice.
const LANGS = [
  { code: "hinglish", label: "Hinglish", browser: "hi-IN" },
  { code: "hi", label: "हिन्दी", browser: "hi-IN" },
  { code: "en", label: "English", browser: "en-IN" },
  { code: "bn", label: "বাংলা", browser: "bn-IN" },
  { code: "or", label: "ଓଡ଼ିଆ", browser: "or-IN" },
  { code: "as", label: "অসমীয়া", browser: "as-IN" },
  { code: "te", label: "తెలుగు", browser: "te-IN" },
  { code: "ta", label: "தமிழ்", browser: "ta-IN" },
  { code: "mr", label: "मराठी", browser: "mr-IN" },
  { code: "gu", label: "ગુજરાતી", browser: "gu-IN" },
  { code: "kn", label: "ಕನ್ನಡ", browser: "kn-IN" },
];
const langInfo = (code) => LANGS.find((l) => l.code === code) || LANGS[0];

const EXAMPLES = [
  "Ramesh ji ka do kilo aata aur ek liter tel 240 rupaye udhaar likh lo, aur Amul doodh khatam hai kal ke order mein daal do",
  "Sharma",
  "Galat hai, 210 karo",
  "Sunita ji ke khate mein 850 rupaye udhaar likho",
  "Ramesh Verma ne 100 rupaye diye",
  "Aaj ka total aur Ramesh Sharma ka baaki batao, WhatsApp bhej do",
  "Last entry hatao",
  "Bill banao 2 packet Maggi aur 1 kilo chawal",
  "UPI",
  "Kalinga Wholesale se 20 kilo chawal aaya, bill 1200, 500 diye",
  "Kya kya kam hai stock mein",
  "Kya kya expire hone wala hai",
  "Suppliers ka kitna baaki hai",
  "Sea View mein aaj kitne check-in hue",
  "Room 102 mein 2 chai aur laundry 300",
  "Room 102 checkout",
  "Sab business ka aaj ka total batao",
];

// One sample sentence per language, so judges can try every language without a mic
const LANG_EXAMPLE = {
  hi: "सुनीता जी के खाते में 120 रुपये उधार लिखो",
  en: "Write 240 rupees credit for Ramesh Sharma",
  bn: "রমেশ ভার্মা ১০০ টাকা জমা দিয়েছে",
  or: "ସୁନୀତା ଦେବୀଙ୍କ ଖାତାରେ 120 ଟଙ୍କା ଉଧାର ଲେଖ",
  as: "ৰমেশ শৰ্মাৰ খাতাত 50 টকা ধাৰ লিখক",
  te: "సునీత గారి ఖాతాలో 120 రూపాయలు అప్పు రాయండి",
  ta: "சுனிதா 200 ரூபாய் கொடுத்தார்",
  mr: "सुनीता यांच्या खात्यात 40 रुपये उधार लिहा",
  gu: "રમેશ 60 રૂપિયા ઉધાર લખો",
  kn: "ರಮೇಶ್ ವರ್ಮಾ ಅವರ ಖಾತೆಗೆ 75 ರೂಪಾಯಿ ಸಾಲ ಬರೆ",
};

const STATUS_LABEL = {
  idle: "Bolne ke liye dabaiye",
  listening: "Sun raha hoon…",
  processing: "Samajh raha hoon…",
  speaking: "Bol raha hoon…",
};

const TYPE_LABEL = { udhaar: "Udhaar", payment: "Jama", cash: "Nakad" };

const rupees = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");
const todayKey = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, local

function itemsText(items = []) {
  return items.map((i) => (i.qty ? `${i.qty} ${i.unit || ""} ${i.name}`.replace(/\s+/g, " ") : i.name)).join(", ");
}

function waLink(phone, message) {
  return `https://wa.me/${phone || ""}?text=${encodeURIComponent(message)}`;
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" width="38" height="38" aria-hidden="true">
      <path
        fill="currentColor"
        d="M12 14a3 3 0 0 0 3-3V5a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2Z"
      />
    </svg>
  );
}

export default function Home() {
  const [health, setHealth] = useState(null);
  const [data, setData] = useState(null);
  const [status, setStatus] = useState("idle");
  const [lang, setLangState] = useState("hinglish");
  const [askLang, setAskLang] = useState(false); // new day -> ask the language of the day
  const [interim, setInterim] = useState("");
  const [heard, setHeard] = useState("");
  const [reply, setReply] = useState(null);
  const [tab, setTab] = useState("khata");
  const [typed, setTyped] = useState("");
  const [error, setError] = useState("");
  const [voiceNote, setVoiceNote] = useState("");
  const [showJson, setShowJson] = useState(false);
  const [supported, setSupported] = useState(true);
  const [wakeMode, setWakeMode] = useState(false); // hands-free: "Suno BolKhata"
  const [qrFor, setQrFor] = useState(null); // customer whose UPI QR is open
  const [payTick, setPayTick] = useState(0); // refreshes the Payments tab
  const lastPayRef = useRef(null);
  const statusRef = useRef("idle");
  statusRef.current = status;

  const recRef = useRef(null);
  const stopRecRef = useRef(null);
  const audioRef = useRef(false);
  const followUps = useRef(0);
  const startRef = useRef(null); // latest startListening, for hands-free follow-ups
  const wakeRef = useRef(null); // background "Suno BolKhata" listener
  const langRef = useRef("hinglish");
  const healthRef = useRef(null);
  langRef.current = lang;
  healthRef.current = health;

  useEffect(() => {
    setSupported(browserSpeechSupported());
    api.health().then(setHealth).catch(() => setError("Server se connect nahi ho paaya."));
    let code = "hinglish";
    try {
      code = JSON.parse(localStorage.getItem("bolkhata.lang") || "null")?.code || code;
    } catch {}
    api.state(code).then(setData).catch(() => {});
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
    window.speechSynthesis?.getVoices(); // Chrome loads voices async
    try {
      const saved = JSON.parse(localStorage.getItem("bolkhata.lang") || "null");
      if (saved?.code) setLangState(saved.code);
      if (!saved || saved.date !== todayKey()) setAskLang(true);
    } catch {
      setAskLang(true);
    }
    try {
      setWakeMode(localStorage.getItem("bolkhata.wake") === "on");
    } catch {}
  }, []);

  const setLang = (code) => {
    setLangState(code);
    setAskLang(false);
    setVoiceNote("");
    api.state(code).then(setData).catch(() => {}); // reminders in the new language
    try {
      localStorage.setItem("bolkhata.lang", JSON.stringify({ code, date: todayKey() }));
    } catch {
      /* private mode: language just isn't remembered */
    }
  };

  /** Speak in the language of the day: Sarvam voice if the server has a key, else the phone's voice. */
  const say = useCallback(async (text, code) => {
    if (!text) return;
    const info = langInfo(code);
    if (healthRef.current?.tts === "sarvam" && healthRef.current?.languages?.[code]?.sarvam_voice) {
      const res = await api.tts(text, code).catch(() => null);
      if (res?.audio) {
        audioRef.current = true;
        await playBase64(res.audio, res.format);
        audioRef.current = false;
        return;
      }
    }
    if (hasBrowserVoice(info.browser) === false) {
      setVoiceNote(
        `Is phone/browser mein ${info.label} ki awaaz installed nahi hai, isliye jawab sirf screen par hai. ` +
          "Android: Settings → Text-to-speech → Google → language install karein, ya SARVAM_API_KEY lagaiye."
      );
      return;
    }
    await speak(text, info.browser);
  }, []);

  const sendText = useCallback(
    async (text, { allowEmpty = false } = {}) => {
      if (!text?.trim() && !allowEmpty) return;
      if (text) setHeard(text);
      setInterim("");
      setError("");
      setStatus("processing");
      try {
        const code = langRef.current;
        const res = await api.command(text || "", code);
        setReply(res);
        setData(res.state);
        setStatus("speaking");
        await say(res.reply_speech, code);
        setStatus("idle");
        // keep the conversation hands-free: if BolKhata asked a question, listen again
        if (res.expects_reply && followUps.current < 2) {
          followUps.current += 1;
          startRef.current?.(true);
        } else {
          followUps.current = 0;
        }
      } catch (e) {
        setStatus("idle");
        setError("Server error: " + e.message);
      }
    },
    [say]
  );

  // nothing heard: the server answers "too much noise, say again" in the day's language
  const onNoise = useCallback(() => sendText("", { allowEmpty: true }), [sendText]);

  const startListening = useCallback(
    async (auto = false) => {
      setError("");
      setInterim("");
      if (!auto) followUps.current = 0;
      chime();
      const code = langRef.current;

      // Option A: Sarvam (server key set) -> record with VAD, transcribe on the server
      if (healthRef.current?.stt === "sarvam") {
        try {
          setStatus("listening");
          const { stop, done } = await recordWithVAD();
          stopRecRef.current = stop;
          const { blob, spoke } = await done;
          stopRecRef.current = null;
          if (!spoke) return auto ? setStatus("idle") : onNoise();
          setStatus("processing");
          const res = await api.stt(blob, code);
          if (res.transcript?.trim()) return sendText(res.transcript);
          if (res.error) setError("Sarvam: " + (res.detail || res.error) + " — browser mic try kar rahe hain.");
          else return onNoise();
        } catch (e) {
          setError("Mic nahi mila: " + e.message);
          setStatus("idle");
          return;
        }
      }

      // Option B (default, no key): the browser's own speech recognition
      if (!browserSpeechSupported()) {
        setStatus("idle");
        setError("Is browser mein voice nahi chalti. Chrome use karein, ya neeche type karein.");
        return;
      }
      setStatus("listening");
      recRef.current = listenWithBrowser(langInfo(code).browser, {
        onInterim: setInterim,
        onError: (err) => {
          if (auto) return; // a follow-up listen failing silently is fine; the buttons still work
          if (err === "not-allowed" || err === "service-not-allowed")
            setError("Mic ki permission dijiye (address bar mein mic icon).");
          else if (err === "network") setError("Browser speech ko internet chahiye.");
          else if (err === "language-not-supported")
            setError(`Is browser ka mic ${langInfo(code).label} nahi samajhta. SARVAM_API_KEY lagaiye ya type karein.`);
        },
        onEnd: (finalText) => {
          recRef.current = null;
          if (finalText) sendText(finalText);
          else {
            setStatus((s) => (s === "listening" ? "idle" : s));
            if (!auto) onNoise();
            else followUps.current = 0;
          }
        },
      });
    },
    [sendText, onNoise]
  );
  startRef.current = startListening;

  // Hands-free mode: listen for "Suno BolKhata" whenever BolKhata is idle
  useEffect(() => {
    if (!wakeMode || status !== "idle") return;
    const wake = startWakeListener(langInfo(lang).browser, {
      onWake: (rest) => {
        wake.stop();
        chime(660);
        followUps.current = 0;
        // "Suno BolKhata, Ramesh ka 240 likho" -> run it now; just "Suno BolKhata" -> listen for the command
        if (rest) sendText(rest);
        else setTimeout(() => startRef.current?.(false), 300);
      },
      onError: (err) => {
        setWakeMode(false);
        setError(
          err === "language-not-supported"
            ? `Hands-free ${langInfo(lang).label} mein is browser par nahi chalta. Mic button dabaiye.`
            : err === "network"
              ? "Voice service se connect nahi ho paya. Internet check kijiye, aur Brave ki jagah Chrome ya Edge use kijiye."
              : "Hands-free ke liye mic permission chahiye: address bar mein mic icon par Allow kijiye (Chrome ya Edge)."
        );
      },
    });
    wakeRef.current = wake;
    return () => wake.stop();
  }, [wakeMode, status, lang, sendText]);

  // Incoming payments (UPI / QR / tap & pay): announce them as they arrive
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      if (stop) return;
      try {
        if (lastPayRef.current === null) {
          lastPayRef.current = (await api.paymentFeed(-1, langRef.current)).last_id;
        } else if (statusRef.current === "idle") {
          const res = await api.paymentFeed(lastPayRef.current, langRef.current);
          if (res.payments?.length) {
            lastPayRef.current = res.last_id;
            setPayTick((n) => n + 1);
            setHeard("");
            setReply(res);
            setData(res.state);
            setStatus("speaking");
            await say(res.reply_speech, langRef.current);
            setStatus("idle");
            if (res.expects_reply) startRef.current?.(true); // "Ramesh ji ke khate mein jama karun?"
          }
        }
      } catch {
        /* server busy: try again next tick */
      }
      if (!stop) setTimeout(tick, 4000);
    };
    tick();
    return () => {
      stop = true;
    };
  }, [say]);

  // keep the screen on while hands-free mode is on (counter phone on a stand)
  useEffect(() => {
    if (!wakeMode || !("wakeLock" in navigator)) return;
    let lock = null;
    navigator.wakeLock.request("screen").then((l) => (lock = l)).catch(() => {});
    return () => lock?.release().catch(() => {});
  }, [wakeMode]);

  const toggleWake = () => {
    const next = !wakeMode;
    if (next && !browserSpeechSupported()) {
      setError("Is browser mein voice pehchan nahi hoti (jaise Brave, Firefox). BolKhata ko Chrome ya Edge mein kholiye.");
      return;
    }
    setWakeMode(next);
    setError("");
    if (next) chime(660);
    try {
      localStorage.setItem("bolkhata.wake", next ? "on" : "off");
    } catch {}
  };

  const onMic = () => {
    if (status === "listening") {
      recRef.current?.stop();
      stopRecRef.current?.();
      return;
    }
    if (status === "speaking") {
      window.speechSynthesis?.cancel();
      audioRef.current = false;
      setStatus("idle");
      return;
    }
    if (status === "idle") {
      if (wakeRef.current) {
        wakeRef.current.stop(); // free the mic from the wake listener first
        wakeRef.current = null;
        setTimeout(() => startListening(false), 250);
      } else startListening(false);
    }
  };

  const onTyped = (e) => {
    e.preventDefault();
    const t = typed;
    setTyped("");
    followUps.current = 0;
    sendText(t);
  };

  const toggleRestock = async (r) => setData(await api.restock(r.id, r.status === "done" ? "pending" : "done", lang));
  const resetDemo = async () => {
    setData(await api.reset(lang));
    setReply(null);
    setHeard("");
  };

  const s = data?.summary;
  const pending = data?.restock?.filter((r) => r.status === "pending").length || 0;
  const lowCount = data?.retail?.low_stock?.length || 0;

  return (
    <main className="app">
      <header className="top">
        <div>
          <h1>
            BolKhata <span className="hi">बोलखाता</span>
          </h1>
          <p className="tagline">Bolo, khata likh jaayega</p>
        </div>
        <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label="Language of the day">
          {LANGS.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </select>
      </header>

      {health?.keys_missing?.length > 0 && (
        <div className="keys">
          {health.keys_missing.map((k) => (
            <span key={k} className="chip muted" title={health.notes?.[k]}>
              {health.notes?.[k] ? `${k}: ${health.notes[k]}` : `${k}: key not set`}
            </span>
          ))}
        </div>
      )}
      {askLang && (
        <section className="daylang" aria-label="Language of the day">
          <p>
            <b>Aaj kis bhasha mein baat karein?</b> BolKhata din bhar isi bhasha mein jawab dega.
          </p>
          <div>
            {LANGS.map((l) => (
              <button key={l.code} className={l.code === lang ? "on" : ""} onClick={() => setLang(l.code)}>
                {l.label}
              </button>
            ))}
          </div>
        </section>
      )}

      <section className="summary" aria-label="Aaj ka hisaab">
        <div>
          <span>Aaj nakad</span>
          <b>{rupees(s?.cash)}</b>
        </div>
        <div>
          <span>Aaj udhaar</span>
          <b className="red">{rupees(s?.udhaar)}</b>
        </div>
        <div>
          <span>Aaj jama</span>
          <b className="green">{rupees(s?.payment)}</b>
        </div>
        <div>
          <span>Kul baaki</span>
          <b>{rupees(s?.total_baaki)}</b>
        </div>
      </section>

      <section className="convo" aria-live="polite">
        {status === "listening" && <p className="interim">{interim || "…"}</p>}
        {heard && status !== "listening" && (
          <p className="heard">
            <span>Aapne kaha:</span> {heard}
          </p>
        )}
        {reply && (
          <div className="reply">
            <p>{reply.reply_text}</p>
            {reply.options?.length > 0 && (
              <div className="options">
                {reply.options.map((o) => (
                  <button key={o} onClick={() => sendText(o)}>
                    {o}
                  </button>
                ))}
              </div>
            )}
            {reply.whatsapp_url && (
              <a className={"wa" + (reply.whatsapp_requested ? " strong" : "")} href={reply.whatsapp_url} target="_blank" rel="noreferrer">
                WhatsApp {reply.whatsapp_requested ? "bhejo" : "receipt"} ↗
              </a>
            )}
            {reply.call_url && (
              <a className="wa strong" href={reply.call_url}>
                Call ↗
              </a>
            )}
            {reply.file && <FileButtons url={reply.file.url} label={reply.file.label} />}
            {reply.upi && <UpiQr upi={reply.upi} />}
            {reply.bill && reply.bill.status === "awaiting_payment" && reply.bill.payment_mode === "upi" && (
              <button className="link" onClick={async () => { await api.billDemoUpi(reply.bill.id); }}>
                Demo: customer ne QR scan karke {rupees(reply.bill.due_inr)} bheje
              </button>
            )}
            {reply.parsed && (
              <button className="link" onClick={() => setShowJson((v) => !v)}>
                {showJson ? "JSON chhupao" : `Kya samjha (${reply.parser})`}
              </button>
            )}
            {showJson && reply.parsed && <pre>{JSON.stringify(reply.parsed, null, 2)}</pre>}
          </div>
        )}
        {!reply && !heard && (
          <div className="examples">
            <p>Mic dabaiye aur boliye, jaise:</p>
            {EXAMPLES.slice(0, 1).map((e) => (
              <button key={e} onClick={() => sendText(e)}>
                “{e}”
              </button>
            ))}
          </div>
        )}
        {error && <p className="error">{error}</p>}
        {voiceNote && <p className="hint">{voiceNote}</p>}
        {!supported && health?.stt !== "sarvam" && (
          <p className="error">Voice ke liye Chrome ya Edge kholiye. Tab tak neeche type kar sakte hain.</p>
        )}
      </section>

      <nav className="tabs" role="tablist">
        {[
          ["khata", "Khata"],
          ["bill", "Bill"],
          ["stock", `Stock${lowCount ? ` (${lowCount})` : ""}`],
          ...(data?.hotel?.rooms?.length ? [["hotel", "Hotel"]] : []),
          ["restock", `Restock${pending ? ` (${pending})` : ""}`],
          ["log", "Log"],
          ["payments", "Payments"],
          ["reports", "Reports"],
        ].map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? "on" : ""} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </nav>

      {tab === "khata" && <AddCustomer lang={lang} onSaved={setData} />}
      {tab === "khata" && qrFor?.upi && <UpiQr upi={qrFor.upi} onClose={() => setQrFor(null)} />}
      {tab === "khata" && (
        <ul className="list">
          {[...(data?.customers || [])]
            .sort((a, b) => b.balance_inr - a.balance_inr)
            .map((c) => (
              <li key={c.id}>
                <div>
                  <b>{c.name}</b>
                  <small>{c.phone ? "+" + c.phone : "phone nahi"}</small>
                </div>
                <div className="right">
                  <b className={c.balance_inr > 0 ? "red" : "green"}>{rupees(c.balance_inr)}</b>
                  <a
                    className="mini"
                    target="_blank"
                    rel="noreferrer"
                    href={c.reminder_url || waLink(c.phone, `Namaste ${c.name} ji, aapka kul baaki ${rupees(c.balance_inr)} hai.`)}
                  >
                    Reminder ↗
                  </a>
                  {c.phone && (
                    <a className="mini" href={`tel:+${c.phone}`}>
                      Call ↗
                    </a>
                  )}
                  {c.upi && (
                    <button className="mini linklike" onClick={() => setQrFor(c)}>
                      UPI QR
                    </button>
                  )}
                </div>
              </li>
            ))}
        </ul>
      )}

      {tab === "restock" && (
        <ul className="list">
          {!data?.restock?.length && <li className="empty">Kuch khatam hua? Boliye: “Cheeni khatam ho gayi”</li>}
          {data?.restock?.map((r) => (
            <li key={r.id} className={r.status === "done" ? "done" : ""}>
              <label>
                <input type="checkbox" checked={r.status === "done"} onChange={() => toggleRestock(r)} /> {r.item_name}
                {r.quantity ? ` · ${r.quantity}` : ""}
              </label>
              <small>{new Date(r.created_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</small>
            </li>
          ))}
        </ul>
      )}

      {tab === "bill" && <BillPanel data={data} lang={lang} onChange={setData} />}
      {tab === "stock" && <StockPanel lang={lang} onChange={setData} />}
      {tab === "hotel" && <HotelPanel lang={lang} onChange={setData} sendText={sendText} />}
      {tab === "reports" && <ReportsPanel />}
      {tab === "payments" && <PaymentsPanel refreshKey={payTick} />}

      {tab === "log" && (
        <ul className="list log">
          {data?.transactions?.map((t) => (
            <li key={t.id}>
              <div>
                <span className={"badge " + t.type}>{TYPE_LABEL[t.type]}</span> <b>{t.customer_name || "Walk-in"}</b>
                {t.note && <span className="badge note">{t.note}</span>}
                {t.items?.length > 0 && <small>{itemsText(t.items)}</small>}
                {t.raw_transcript && <small className="raw">“{t.raw_transcript}”</small>}
              </div>
              <div className="right">
                <b>{rupees(t.amount_inr)}</b>
                <small>{new Date(t.created_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</small>
                {t.customer_phone && t.note !== "opening balance" && (
                  <a
                    className="mini"
                    target="_blank"
                    rel="noreferrer"
                    href={waLink(t.customer_phone, `Namaste ${t.customer_name} ji, ${TYPE_LABEL[t.type]}: ${rupees(t.amount_inr)}${t.items?.length ? " (" + itemsText(t.items) + ")" : ""}. Dhanyavaad!`)}
                  >
                    Receipt ↗
                  </a>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      <form className="type" onSubmit={onTyped}>
        <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Ya yahan type karein…" aria-label="Type a command" />
        <button type="submit" disabled={!typed.trim() || status === "processing"}>
          Bhejo
        </button>
      </form>

      <details className="tryme">
        <summary>Demo commands (tap to run)</summary>
        {LANG_EXAMPLE[lang] && (
          <button onClick={() => sendText(LANG_EXAMPLE[lang])}>
            {langInfo(lang).label}: {LANG_EXAMPLE[lang]}
          </button>
        )}
        {EXAMPLES.map((e) => (
          <button key={e} onClick={() => sendText(e)}>
            {e}
          </button>
        ))}
        <button className="reset" onClick={resetDemo}>
          Demo data reset karo
        </button>
      </details>

      <div className="micbar">
        <button className={"wake" + (wakeMode ? " on" : "")} onClick={toggleWake} aria-pressed={wakeMode}>
          {wakeMode ? "● Hands-free ON" : "○ Hands-free OFF"}
        </button>
        <button className={"mic " + status + (wakeMode && status === "idle" ? " waiting" : "")} onClick={onMic} aria-label={STATUS_LABEL[status]}>
          <MicIcon />
        </button>
        <span className="miclabel">
          {wakeMode && status === "idle" ? "Boliye “Suno BolKhata…” ya mic dabaiye" : STATUS_LABEL[status]}
        </span>
      </div>
    </main>
  );
}
