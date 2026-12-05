import { useEffect, useRef, useState } from "react";
import { Icon } from "./icons";

const DEFAULT_REPLIES = ["haan", "nahi", "meri list", "bas", "wohi jo pichli baar liya tha", "kal delivery chahiye", "udhaar pe likh dein"];
const EMOJI = "😀 😊 😂 😍 🤔 😢 😡 👍 👎 🙏 👌 💪 ❤️ ✅ ❌ 🥚 🥛 🍚 🍬 🧅 🍅 🥔 🛒 🚚".split(" ");
const STICKERS = ["👍", "🙏", "😊", "🎉", "❤️", "🚚", "🛒", "⏰"];

function load(): string[] {
  try { const x = JSON.parse(localStorage.getItem("kc-replies") ?? "[]"); return Array.isArray(x) ? x : []; } catch { return []; }
}

interface Props {
  disabled: boolean;
  onSend: (text: string) => void;
  onFile: (f: File) => void;
  onVoice: (blob: Blob, mime: string) => void;
  onError: (message: string) => void;
}

/** The message box: text on top; My reply, stickers, attach, camera and mic below. */
export function Composer({ disabled, onSend, onFile, onVoice, onError }: Props) {
  const [text, setText] = useState("");
  const [panel, setPanel] = useState<"" | "reply" | "emoji">("");
  const [mine, setMine] = useState(load);
  const [rec, setRec] = useState<MediaRecorder | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [camera, setCamera] = useState<MediaStream | null>(null);
  const keep = useRef(true);
  const file = useRef<HTMLInputElement>(null);
  const shot = useRef<HTMLInputElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!rec) return;
    setSeconds(0);
    const id = setInterval(() => setSeconds((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [rec]);
  useEffect(() => { if (camera && video.current) video.current.srcObject = camera; return () => camera?.getTracks().forEach((t) => t.stop()); }, [camera]);
  useEffect(() => () => { keep.current = false; }, []); // leaving the screen never sends a half-recorded note
  useEffect(() => () => { if (rec && rec.state !== "inactive") rec.stop(); }, [rec]);

  const saveReplies = (list: string[]) => { setMine(list); try { localStorage.setItem("kc-replies", JSON.stringify(list)); } catch { /* ignore */ } };
  const send = (t: string) => { if (!t.trim() || disabled) return; onSend(t.trim()); setText(""); setPanel(""); };
  const insert = (t: string) => { setText((x) => x + t); box.current?.focus(); };
  const picked = (e: React.ChangeEvent<HTMLInputElement>) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; };

  async function record() {
    setPanel("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const r = new MediaRecorder(stream);
      const parts: Blob[] = [];
      keep.current = true;
      r.ondataavailable = (e) => parts.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const mime = (r.mimeType || "audio/webm").split(";")[0];
        if (keep.current) onVoice(new Blob(parts, { type: mime }), mime);
      };
      r.start();
      setRec(r);
    } catch { onError("Microphone not allowed. Use the paperclip to attach a voice note file."); }
  }
  const finish = (sendIt: boolean) => { keep.current = sendIt; rec?.stop(); setRec(null); };

  async function openCamera() {
    setPanel("");
    try { setCamera(await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } })); }
    catch { shot.current?.click(); } // no camera or not allowed: pick a photo instead
  }
  function snap() {
    const v = video.current;
    if (!v?.videoWidth) return;
    const c = document.createElement("canvas");
    c.width = v.videoWidth; c.height = v.videoHeight;
    c.getContext("2d")!.drawImage(v, 0, 0);
    c.toBlob((b) => { if (b) onFile(new File([b], "camera.jpg", { type: "image/jpeg" })); setCamera(null); }, "image/jpeg", 0.9);
  }

  return (
    <div className="composer-wrap">
      {panel === "reply" && (
        <div className="panel">
          <b>My replies</b>
          <div className="chips">
            {[...DEFAULT_REPLIES, ...mine].map((r) => (
              <span key={r} className="chip">
                <button type="button" onClick={() => { setText(r); setPanel(""); box.current?.focus(); }}>{r}</button>
                {mine.includes(r) && <button type="button" title="Delete this reply" onClick={() => saveReplies(mine.filter((x) => x !== r))}>✕</button>}
              </span>
            ))}
          </div>
          <button type="button" className="link" disabled={!text.trim() || [...DEFAULT_REPLIES, ...mine].includes(text.trim())} onClick={() => saveReplies([...mine, text.trim()])}>
            ➕ Save the typed message as a reply
          </button>
        </div>
      )}
      {panel === "emoji" && (
        <div className="panel">
          <b>Emoji</b>
          <div className="emojis">{EMOJI.map((e) => <button type="button" key={e} onClick={() => insert(e)}>{e}</button>)}</div>
          <b>Stickers</b>
          <div className="emojis big">{STICKERS.map((e) => <button type="button" key={e} disabled={disabled} onClick={() => send(e)}>{e}</button>)}</div>
        </div>
      )}

      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        {rec ? (
          <div className="recording">
            <button type="button" className="tool" onClick={() => finish(false)} title="Delete recording"><Icon name="trash" /></button>
            <span><i /> Recording {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span>
            <button type="button" className="mic" onClick={() => finish(true)} title="Send voice message"><Icon name="send" /></button>
          </div>
        ) : (
          <>
            <div className="tools">
              <button type="button" className="tool" title="Attach photo or voice note" disabled={disabled} onClick={() => file.current?.click()}><Icon name="plus" /></button>
              <button type="button" className="tool" title="Emoji and stickers" onClick={() => setPanel(panel === "emoji" ? "" : "emoji")}><Icon name="sticker" /></button>
              <button type="button" className={`reply ${panel === "reply" ? "on" : ""}`} onClick={() => setPanel(panel === "reply" ? "" : "reply")}>My reply</button>
              <textarea ref={box} rows={1} dir="auto" value={text} placeholder="Type a message" onChange={(e) => setText(e.target.value)} onFocus={() => setPanel("")}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text); } }} />
              <button type="button" className="tool" title="Camera" disabled={disabled} onClick={openCamera}><Icon name="camera" /></button>
              {text.trim()
                ? <button className="mic" disabled={disabled} title="Send"><Icon name="send" /></button>
                : <button type="button" className="mic" disabled={disabled} onClick={record} title="Record voice message"><Icon name="mic" /></button>}
            </div>
          </>
        )}
        <input ref={file} type="file" accept="image/*,audio/*,.ogg,.opus,.m4a" hidden onChange={picked} />
        <input ref={shot} type="file" accept="image/*" capture="environment" hidden onChange={picked} />
      </form>

      {camera && (
        <div className="camera">
          <video ref={video} autoPlay playsInline muted />
          <div>
            <button type="button" className="btn ghost" onClick={() => setCamera(null)}>Cancel</button>
            <button type="button" className="btn green" onClick={snap}>Take photo and send</button>
          </div>
        </div>
      )}
    </div>
  );
}
