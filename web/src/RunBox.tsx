import { useRef, useState } from "react";
import { fileToBase64, getSample, resetAll, runBatch, sendMedia, sendText, type State } from "./api";
import { Icon } from "./icons";
import { Keyboard } from "./Keyboard";
import { normPhone, PHONE_HELP } from "./phone";

const LINE = /^\s*\+?\d[\d\- ]*[:|]/m; // "phone: message"

/** Try the bot from one box: type (any language), paste a message file, record voice or add an image. */
export function RunBox({ s, refresh }: { s: State; refresh: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [phone, setPhone] = useState("+92-300-0000001"); // a spare number, so a try does not answer a real customer's open question
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState<{ bad: boolean; text: string } | null>(null);
  const [keys, setKeys] = useState(false);
  const [rec, setRec] = useState<MediaRecorder | null>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const image = useRef<HTMLInputElement>(null);
  const audio = useRef<HTMLInputElement>(null);
  const textFile = useRef<HTMLInputElement>(null);
  const isFile = LINE.test(text);

  async function go(what: string, fn: () => Promise<string>) {
    setBusy(what); setNote(null);
    try { const done = await fn(); await refresh(); setNote({ bad: false, text: done }); }
    catch (e) { setNote({ bad: true, text: (e as Error).message }); }
    finally { setBusy(""); }
  }

  /** The bot's latest answer to this number, shown right here. */
  const reply = async (p: string) => {
    const state: State = await (await fetch("/api/state")).json();
    const digits = (x: string) => x.replace(/\D/g, "");
    const chat = Object.entries(state.chats).find(([k]) => digits(k) === digits(p))?.[1];
    return "Reply: " + ([...(chat ?? [])].reverse().find((m) => m.from === "bot")?.text ?? "sent.");
  };

  function run() {
    if (isFile) return go("Running…", async () => { const r = await runBatch(text); setText(""); return [`${r.processed} message(s) processed. See the details below.`, ...r.skipped.map((x) => "⚠️ Skipped " + x)].join("\n"); });
    const to = normPhone(phone);
    if (!to) return setNote({ bad: true, text: PHONE_HELP });
    return go("Reading…", async () => { await sendText(to, text.trim()); setText(""); return reply(to); });
  }

  function media(kind: "voice" | "photo", mime: string, blob: Blob) {
    const to = normPhone(phone);
    if (!to) return setNote({ bad: true, text: PHONE_HELP });
    return go(kind === "voice" ? "Listening…" : "Reading the image…", async () => {
      await sendMedia(to, kind, mime, await fileToBase64(blob));
      return reply(to);
    });
  }

  async function record() {
    if (rec) { rec.stop(); setRec(null); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const r = new MediaRecorder(stream);
      const parts: Blob[] = [];
      r.ondataavailable = (e) => parts.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const mime = (r.mimeType || "audio/webm").split(";")[0];
        media("voice", mime, new Blob(parts, { type: mime }));
      };
      r.start();
      setRec(r); setNote(null);
    } catch { setNote({ bad: true, text: "Microphone not allowed. Use “Audio file” instead." }); }
  }

  /** Insert or delete at the cursor, then put the cursor back. */
  function edit(insert: string | null) {
    const el = area.current!;
    let from = el.selectionStart;
    const to = el.selectionEnd;
    if (insert === null && from === to) from = Math.max(0, from - 1);
    const next = text.slice(0, from) + (insert ?? "") + text.slice(to);
    const at = from + (insert ?? "").length;
    setText(next);
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(at, at); });
  }

  const picked = (e: React.ChangeEvent<HTMLInputElement>, fn: (f: File) => void) => { const f = e.target.files?.[0]; if (f) fn(f); e.target.value = ""; };

  return (
    <div className="card runbox">
      <h3>Try a message <small className="mute">type, speak or send an image</small></h3>
      <label className="to">Customer number
        <input value={phone} onChange={(e) => setPhone(e.target.value)} list="numbers" dir="ltr" />
        <datalist id="numbers">{Object.values(s.customers).map((c) => <option key={c.phone} value={c.phone}>{c.name}</option>)}</datalist>
      </label>
      <textarea ref={area} rows={5} value={text} onChange={(e) => setText(e.target.value)} dir={isFile || !text ? "ltr" : "auto"}
        placeholder={"Type one order here…\nor many, one “phone: message” per line"} />

      <div className="actions">
        <button type="button" className={`btn ${rec ? "red" : ""}`} disabled={!!busy} onClick={record}><Icon name={rec ? "stop" : "mic"} size={18} />{rec ? "Stop and send" : "Record voice"}</button>
        <button type="button" className="btn" disabled={!!busy || !!rec} onClick={() => image.current?.click()}><Icon name="image" size={18} />Add image</button>
        <button type="button" className="btn ghost" disabled={!!busy || !!rec} onClick={() => audio.current?.click()}><Icon name="attach" size={18} />Audio file</button>
        <button type="button" className={`btn ghost ${keys ? "on" : ""}`} aria-pressed={keys} onClick={() => setKeys(!keys)}><Icon name="keyboard" size={18} />Keyboard</button>
        <input ref={image} type="file" accept="image/*" hidden onChange={(e) => picked(e, (f) => media("photo", f.type || "image/jpeg", f))} />
        <input ref={audio} type="file" accept="audio/*,.ogg,.opus,.m4a" hidden onChange={(e) => picked(e, (f) => media("voice", f.type || "audio/ogg", f))} />
      </div>

      {keys && <Keyboard onKey={(k) => edit(k)} onDelete={() => edit(null)} />}
      {busy && <div className="banner note">{busy}</div>}
      {note && <div className={`banner ${note.bad ? "bad" : "note"}`} dir="auto">{note.text}</div>}

      <div className="actions run">
        <button type="button" className="btn green" disabled={!!busy || !!rec || !text.trim()} onClick={run}><Icon name="send" size={18} />{isFile ? "Run file" : "Send"}</button>
        <button type="button" className="btn ghost" onClick={() => textFile.current?.click()}>Open file</button>
        <input ref={textFile} type="file" accept=".txt" hidden onChange={(e) => picked(e, (f) => f.text().then(setText))} />
        <button type="button" className="btn ghost" onClick={() => getSample().then((x) => setText(x.text))}>Practice messages</button>
        <a className="btn ghost" href="/api/export/trace.json">Trace JSON</a>
        <button type="button" className="btn red" disabled={!!busy} onClick={() => confirm("Start fresh from the data files? All orders and chats are cleared.") && go("Resetting…", async () => { await resetAll(); return "Started fresh."; })}>Reset</button>
      </div>
    </div>
  );
}
