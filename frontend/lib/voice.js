// Voice in/out helpers. All of these run in the browser and need no API key.

export function browserSpeechSupported() {
  return typeof window !== "undefined" && !!(window.SpeechRecognition || window.webkitSpeechRecognition);
}

/** Browser speech recognition (Chrome / Edge / Android Chrome). Returns the recognizer so it can be stopped. */
export function listenWithBrowser(lang, { onInterim, onEnd, onError }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const rec = new SR();
  rec.lang = lang;
  rec.interimResults = true;
  rec.continuous = false; // stops by itself after a pause
  rec.maxAlternatives = 1;
  let finalText = "";
  rec.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) finalText += r[0].transcript + " ";
      else interim += r[0].transcript;
    }
    onInterim?.((finalText + interim).trim());
  };
  rec.onerror = (e) => onError?.(e.error);
  rec.onend = () => onEnd?.(finalText.trim());
  rec.start();
  return rec;
}

/**
 * Record audio for a server-side speech engine (Sarvam), with simple voice activity
 * detection: stops after 1.5 s of silence once the shopkeeper has spoken.
 */
export async function recordWithVAD({ silenceMs = 1500, maxMs = 15000, onLevel } = {}) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { noiseSuppression: true, echoCancellation: true, autoGainControl: true },
  });
  const recorder = new MediaRecorder(stream);
  const chunks = [];
  recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);

  const ctx = new AudioContext();
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 1024;
  ctx.createMediaStreamSource(stream).connect(analyser);
  const buf = new Float32Array(analyser.fftSize);

  let spoke = false;
  let lastLoud = Date.now();
  const started = Date.now();
  let finish;
  const done = new Promise((resolve) => (finish = resolve));
  const stop = () => recorder.state !== "inactive" && recorder.stop();

  const timer = setInterval(() => {
    analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += v * v;
    const rms = Math.sqrt(sum / buf.length);
    onLevel?.(rms);
    const now = Date.now();
    if (rms > 0.03) {
      spoke = true;
      lastLoud = now;
    }
    if ((spoke && now - lastLoud > silenceMs) || now - started > maxMs || (!spoke && now - started > 6000)) stop();
  }, 100);

  recorder.onstop = () => {
    clearInterval(timer);
    stream.getTracks().forEach((t) => t.stop());
    ctx.close();
    finish({ blob: new Blob(chunks, { type: recorder.mimeType || "audio/webm" }), spoke });
  };
  recorder.start(250);
  return { stop, done };
}

/** Does this device have a built-in voice for the language? (null = not known yet) */
export function hasBrowserVoice(lang) {
  if (typeof window === "undefined" || !window.speechSynthesis) return false;
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return null;
  const prefix = lang.slice(0, 2).toLowerCase();
  return voices.some((v) => v.lang?.replace("_", "-").toLowerCase().startsWith(prefix));
}

/** Speak a reply with the browser's built-in voice. Resolves when finished. */
export function speak(text, lang = "hi-IN") {
  return new Promise((resolve) => {
    if (typeof window === "undefined" || !window.speechSynthesis || !text) return resolve();
    const synth = window.speechSynthesis;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang;
    const voices = synth.getVoices();
    const prefix = lang.slice(0, 2).toLowerCase();
    const voice =
      voices.find((v) => v.lang?.replace("_", "-") === lang) ||
      voices.find((v) => v.lang?.toLowerCase().startsWith(prefix));
    if (voice) u.voice = voice;
    let finished = false;
    const end = () => {
      if (!finished) {
        finished = true;
        resolve();
      }
    };
    u.onend = end;
    u.onerror = end;
    setTimeout(end, Math.min(20000, 2000 + text.length * 90)); // Chrome sometimes never fires onend
    synth.speak(u);
  });
}

/** Play base64 WAV audio (from Sarvam). Resolves when finished. */
export function playBase64(b64, format = "wav") {
  return new Promise((resolve) => {
    const audio = new Audio(`data:audio/${format};base64,${b64}`);
    audio.onended = resolve;
    audio.onerror = resolve;
    audio.play().catch(resolve);
  });
}

/** Short chime so the shopkeeper knows the mic is listening without looking. */
export function chime(freq = 880) {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0.15, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.18);
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.2);
    setTimeout(() => ctx.close(), 400);
  } catch {
    /* audio not available */
  }
}

// ---------------------------------------------------------------- wake word
// "Suno BolKhata" works like "Hey Google": while hands-free mode is on, the page keeps
// listening, and only acts when it hears its name. The name is matched in every script the
// mic may write it in, with or without a space ("bol khata", "बोल खाता", "বোলখাতা" ...).
const WAKE_WORDS = [
  "bolkhata", "bolkhaata", "bolkatha", "bholkhata", "bolekhata", "boolkhata", "bulkhata",
  "बोलखाता", "बोलखता", "बोलखाते", "বোলখাতা", "বলখাতা", "ବୋଲଖାତା", "బోల్ఖాతా", "బోలఖాతా",
  "போல்காதா", "போல்கதா", "போல்காத்தா", "ಬೋಲ್ಖಾತಾ", "ಬೋಲ್ ಖಾತಾ", "બોલખાતા",
  // how speech recognition often mishears the name
  "bolkhatha", "bolkhatta", "bolkhataa", "volkhata", "bolkata", "bolkaata", "boleykhata",
  "बोलखत्ता", "बोलकाता", "बोलकता", "भोलखाता", "बोलखाटा", "বোলকাতা", "বলকাতা",
  "sunokolkata", "सुनोकोलकाता", "শোনোকলকাতা",
  // last resort: "suno bol…" (only when nothing longer matched)
  "sunobol", "सुनोबोल", "শোনোবোল",
].map((w) => w.replace(/\s+/g, ""));

/** If the text contains the wake name, return what was said after it (may be ""), else null. */
export function findWake(text) {
  const chars = [];
  const index = []; // position in the original text for each kept character
  [...text].forEach((ch, i) => {
    if (/[\s.,!?।'"-]/.test(ch)) return;
    chars.push(ch.toLowerCase());
    index.push(i);
  });
  const compact = chars.join("");
  for (const w of WAKE_WORDS) {
    const at = compact.indexOf(w);
    if (at >= 0) {
      const endChar = index[at + w.length - 1];
      return text
        .slice(endChar + 1)
        .replace(/^[\s,.!?।-]+/, "")
        .trim();
    }
  }
  return null;
}

/**
 * Keep listening in the background (browser speech recognition, page must be open) and call
 * onWake(restOfSentence) when the name is heard. Restarts itself after pauses.
 */
export function startWakeListener(lang, { onWake, onError }) {
  let netErrors = 0;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    onError?.("not-supported");
    return { stop() {} };
  }
  let active = true;
  let rec = null;
  let heardWake = false;

  const begin = () => {
    if (!active) return;
    rec = new SR();
    rec.lang = lang;
    rec.continuous = true;
    rec.maxAlternatives = 4;
    rec.interimResults = true;
    rec.onresult = (e) => {
      netErrors = 0;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i];
        // look at every guess the recogniser made, not only the first one
        let rest = null;
        for (let k = 0; k < r.length && rest === null; k++) rest = findWake(r[k].transcript);
        if (rest === null) continue;
        heardWake = true;
        // wait for the end of the sentence, so "Suno BolKhata, Ramesh ka 240 likho" arrives whole
        if (r.isFinal) {
          active = false;
          rec.stop();
          onWake(rest);
          return;
        }
      }
    };
    rec.onerror = (e) => {
      // Brave exposes speech recognition but its service always fails with "network"
      if (e.error === "network" && ++netErrors >= 3) {
        active = false;
        onError?.("network");
        return;
      }
      if (e.error === "not-allowed" || e.error === "service-not-allowed" || e.error === "language-not-supported") {
        active = false;
        onError?.(e.error);
      }
    };
    rec.onend = () => {
      if (active) setTimeout(begin, heardWake ? 0 : 250); // Chrome stops after silence: start again
    };
    try {
      rec.start();
    } catch {
      setTimeout(begin, 500);
    }
  };
  begin();
  return {
    stop() {
      active = false;
      try {
        rec?.abort();
      } catch {
        /* already stopped */
      }
    },
  };
}
