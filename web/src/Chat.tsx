import { Fragment, useEffect, useRef, useState } from "react";
import { Avatar } from "./Avatar";
import { Composer } from "./Composer";
import { Icon } from "./icons";
import { ShareList } from "./ShareList";
import { OurNumber } from "./OurNumber";
import { normPhone, PHONE_HELP } from "./phone";
import { fileToBase64, q, rs, sendMedia, sendText, shopReply, speak, time, transcribe, type Msg, type Order, type State } from "./api";

export function Chat({ s, refresh, dark, onTheme }: { s: State; refresh: () => Promise<void>; dark: boolean; onTheme: () => void }) {
  const phones = Array.from(new Set([...Object.keys(s.customers), ...Object.keys(s.chats)]));
  const [phone, setPhone] = useState(() => phones[0] ?? "+92-300-5550192");
  const [find, setFind] = useState("");
  const [open, setOpen] = useState(false); // phones: list first, then the conversation
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const msgs = s.chats[phone] ?? [];
  const c = s.customers[phone];
  const real = !!s.whatsapp?.contacts.includes(normPhone(phone) ?? phone); // a person on WhatsApp: typing here is the shop speaking

  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs.length, busy]);

  const [filter, setFilter] = useState<Filter>("All");
  const [favs, setFavs] = useState<string[]>(() => stored("kc-favs", []));
  const [menu, setMenu] = useState<"" | "list" | "chat">("");
  const [inChat, setInChat] = useState<string | null>(null); // search inside the open chat; null = closed
  const searchBox = useRef<HTMLInputElement>(null);
  useEffect(() => { keep("kc-favs", favs); }, [favs]);
  useEffect(() => { setMenu(""); setInChat(null); }, [phone]);
  const newChat = () => { setFilter("All"); setFind(""); searchBox.current?.focus(); };
  const waitingFor = (p: string) => s.decisions.filter((d) => d.phone === p && d.status === "pending").length;
  const passes = (p: string) => filter === "All" || (filter === "Unread" ? waitingFor(p) > 0 : filter === "Favourites" ? favs.includes(p) : s.orders.some((o) => o.phone === p && ["clarify", "new", "packed"].includes(o.status)));
  const wanted = (inChat ?? "").trim().toLowerCase();
  const shown = wanted ? msgs.filter((m) => (m.text + " " + (m.transcript ?? "")).toLowerCase().includes(wanted)) : msgs;
  const digits = phone.replace(/\D/g, "");

  async function go(fn: () => Promise<unknown>, what: string) {
    setBusy(what); setErr("");
    try { await fn(); await refresh(); } catch (e) { setErr((e as Error).message); } finally { setBusy(""); }
  }
  const send = (t: string) => { if (!t.trim()) return; go(() => (real ? shopReply : sendText)(phone, t.trim()), real ? "Sending…" : "✍️ Reading…"); };
  const textOnly = () => setErr("Only typed replies can be sent to WhatsApp customers for now.");

  async function attach(f: File) {
    const kind = f.type.startsWith("audio") || /\.(ogg|opus|mp3|m4a|wav|webm|aac)$/i.test(f.name) ? "voice" : "photo";
    const mime = f.type || (kind === "voice" ? "audio/ogg" : "image/jpeg");
    const data = await fileToBase64(f);
    go(() => sendMedia(phone, kind, mime, data), kind === "voice" ? "🎤 Listening…" : "📷 Reading the list…");
  }
  const voice = async (blob: Blob, mime: string) => { const data = await fileToBase64(blob); go(() => sendMedia(phone, "voice", mime, data), "🎤 Listening…"); };

  const lastBot = [...msgs].reverse().find((m) => m.from === "bot");
  const draft = [...s.orders].reverse().find((o) => o.status === "clarify" && o.phone === (normPhone(phone) ?? phone));

  const lastAt = (p: string) => s.chats[p]?.at(-1)?.at ?? 0;
  const needle = find.trim().toLowerCase();
  const list = phones
    .filter((p) => (needle ? true : passes(p)))
    .filter((p) => !needle || p === normPhone(find) || p.toLowerCase().includes(needle) || (s.customers[p]?.name ?? "").toLowerCase().includes(needle))
    .sort((a, b) => lastAt(b) - lastAt(a));
  const typed = /^[+\d][\d\s\-()]*$/.test(find.trim()); // looks like a number, not a name
  const number = typed ? normPhone(find) : null;
  const canStart = !!number && !phones.includes(number);
  const pick = (p: string) => { setPhone(p); setOpen(true); setErr(""); };
  const startNew = () => { if (number) { pick(number); setFind(""); } };

  return (
    <div className={`chat-page ${open ? "open" : ""}`}>
      <div className="people">
        <div className="list-head">
          <h2>KiyaContact</h2>
          <button type="button" className="hbtn" title="Menu" onClick={() => setMenu(menu === "list" ? "" : "list")}><Icon name="more" /></button>
          <button type="button" className="newchat" title="New chat" onClick={newChat}><Icon name="newchat" /></button>
        </div>
        {menu === "list" && (
          <div className="menu">
            <button type="button" onClick={() => { onTheme(); setMenu(""); }}>{dark ? "Light theme" : "Dark theme"}</button>
            <a href="#home">Home page</a>
            <OurNumber s={s} />
          </div>
        )}
        <form className="search" onSubmit={(e) => { e.preventDefault(); if (number) startNew(); else if (list[0]) { pick(list[0]); setFind(""); } }}>
          <label><Icon name="search" size={18} /><input ref={searchBox} value={find} onChange={(e) => setFind(e.target.value)} placeholder="Search or start a new chat" /></label>
        </form>
        <div className="filters">
          {FILTERS.map((f) => <button type="button" key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>)}
          <button type="button" title="New chat" onClick={newChat}><Icon name="plus" size={18} /></button>
        </div>
        <div className="chats">
          {canStart && <button className="person" onClick={startNew}><Avatar /><span className="info"><span className="line1"><b>New chat</b></span><span className="line2"><span dir="ltr">{number}</span></span></span></button>}
          {list.map((p) => {
            const cu = s.customers[p];
            const m = s.chats[p]?.at(-1);
            const waiting = waitingFor(p);
            return (
              <button key={p} className={`person ${p === phone ? "on" : ""}`} onClick={() => pick(p)}>
                <Avatar name={cu?.name} />
                <span className="info">
                  <span className="line1"><b>{cu?.name ?? p}</b>{m && <time>{time(m.at)}</time>}</span>
                  <span className="line2">
                    <span dir="auto">{m ? <>{m.from === "customer" && <i className="read">✓✓ </i>}{preview(m)}</> : <span dir="ltr">{p}</span>}</span>
                    {waiting > 0 && <em className="count" title="Waiting for your decision">{waiting}</em>}
                  </span>
                </span>
              </button>
            );
          })}
          {list.length === 0 && !canStart && !(number && phones.includes(number)) && (
            <div className="empty">{typed && find.trim().length >= 7 ? PHONE_HELP : !needle && filter !== "All" ? `No chats in ${filter}.` : "No chat found. Type a full number to start one."}</div>
          )}
        </div>
      </div>

      <div className="phone">
        <div className="wa-head">
          <button type="button" className="back" onClick={() => setOpen(false)} title="Back to chats"><Icon name="back" /></button>
          <Avatar name={c?.name} />
          <div className="who"><b>{c?.name ?? "New customer"}</b>{busy && <small>typing…</small>}</div>
          <div className="head-tools">
            <a className="hbtn" title="Video call: opens this number in WhatsApp" href={`https://wa.me/${digits}`} target="_blank" rel="noopener noreferrer"><Icon name="video" /></a>
            <a className="hbtn" title="Call this number" href={`tel:+${digits}`}><Icon name="call" /></a>
            <button type="button" className="hbtn" title="Search in chat" onClick={() => setInChat(inChat === null ? "" : null)}><Icon name="search" /></button>
            <button type="button" className="hbtn" title="Menu" onClick={() => setMenu(menu === "chat" ? "" : "chat")}><Icon name="more" /></button>
          </div>
          {menu === "chat" && (
            <div className="menu">
              <span dir="ltr">{phone}</span>
              {c && <span>📒 Khata: {rs(c.balance)} owed, limit {rs(c.credit_limit)}</span>}
              <button type="button" onClick={() => { setFavs(favs.includes(phone) ? favs.filter((x) => x !== phone) : [...favs, phone]); setMenu(""); }}>{favs.includes(phone) ? "Remove from favourites" : "Add to favourites"}</button>
              <a href={`https://wa.me/${digits}`} target="_blank" rel="noopener noreferrer">Open in WhatsApp</a>
            </div>
          )}
        </div>
        {inChat !== null && <div className="search in-chat-search"><label><Icon name="search" size={18} /><input autoFocus value={inChat} onChange={(e) => setInChat(e.target.value)} placeholder="Search in this chat" /></label></div>}
        <div className="wa-body">
          {msgs.length === 0 && <div className="wa-hint">Type an order, record a voice note or send a list photo.<br /><span className="ur">آرڈر لکھیں، وائس نوٹ یا لسٹ کی تصویر بھیجیں</span></div>}
          {msgs.length > 0 && !wanted && <div className="notice"><Icon name="lock" size={14} /> {real ? "Messages here are sent and received through WhatsApp." : "Practice chat inside KiyaContact. Nothing here is sent to real WhatsApp."}</div>}
          {wanted && !shown.length && <div className="notice">No messages found.</div>}
          {shown.map((m, i) => (
            <Fragment key={m.id}>
              {(i === 0 || day(shown[i - 1].at) !== day(m.at)) && <div className="day">{day(m.at)}</div>}
              <Bubble m={m} phone={phone} onPick={send} last={m.id === lastBot?.id} disabled={!!busy || real} first={i === 0 || shown[i - 1].from !== m.from} />
            </Fragment>
          ))}
          {busy && <div className="bubble bot typing first">{busy}</div>}
          <div ref={end} />
        </div>
        {draft && <DraftList key={draft.id} s={s} o={draft} disabled={!!busy || real} onDone={() => send("bas")} />}
        {err && <div className="banner bad slim">⚠️ {err}</div>}
        {real && <div className="banner note slim">🟢 Real WhatsApp customer. What you type is sent to them as the shop.</div>}
        <Composer key={phone} disabled={!!busy} onSend={send} onFile={real ? textOnly : attach} onVoice={real ? textOnly : voice} onError={setErr} />
      </div>
    </div>
  );
}

/** The list the bot is building from this chat, always visible above the message box. */
function DraftList({ s, o, disabled, onDone }: { s: State; o: Order; disabled: boolean; onDone: () => void }) {
  const lines = o.lines.filter((l) => !l.removed && !l.hidden);
  if (!lines.length) return null;
  const rows = lines.map((l) => {
    const item = l.sku ? s.catalog[l.sku] : undefined;
    return item && l.qty > 0
      ? { name: `${q(l.qty)} ${item.unit} ${item.name}`, price: rs(l.total ?? 0) }
      : { name: l.said, price: "❓" };
  });
  // the shared copy says it is not final yet, so nobody takes it for a confirmed bill
  const shared = ["🛒 *KiyaContact · Your list* (not confirmed yet)", ...rows.map((r, i) => `${i + 1}. ${r.name} - ${r.price}`), `*Total so far: ${rs(o.total)}*`].join("\n");
  return (
    <details className="draft" open={window.innerHeight > 720}>
      <summary><b>🛒 Your list · {lines.length} item{lines.length > 1 ? "s" : ""}</b><span>{rs(o.total)}</span></summary>
      <ul>
        {rows.map((r, i) => <li key={i}><span>{r.name}</span><b>{r.price}</b></li>)}
      </ul>
      {o.waiting_owner ? <p>Waiting for the shop owner.</p>
        : <button type="button" className="btn green" disabled={disabled} onClick={onDone}>That's all, show final list</button>}
      <ShareList text={shared} phone={o.phone} />
    </details>
  );
}

const FILTERS = ["All", "Unread", "Favourites", "Orders"] as const;
type Filter = (typeof FILTERS)[number];
function stored<T>(key: string, other: T): T {
  try { const v = localStorage.getItem(key); return v === null ? other : (JSON.parse(v) as T); } catch { return other; }
}
const keep = (key: string, value: unknown) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* ignore */ } };

const day = (t: number) => {
  const d = new Date(t * 1000);
  return d.toDateString() === new Date().toDateString() ? "Today" : d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" });
};

const preview = (m: Msg) => (m.kind === "voice" && m.media ? "🎤 Voice message" : m.kind === "photo" && m.media ? "📷 Photo" : m.text.replace(/[*~]/g, "").replace(/\s+/g, " "));

/** WhatsApp-style *bold* and ~strike~. */
const rich = (text: string) => text.split(/(\*[^*\n]+\*|~[^~\n]+~)/).map((p, i) =>
  /^\*.+\*$/.test(p) ? <b key={i}>{p.slice(1, -1)}</b> : /^~.+~$/.test(p) ? <s key={i}>{p.slice(1, -1)}</s> : p);

function Bubble({ m, phone, onPick, last, disabled, first }: { m: Msg; phone: string; onPick: (v: string) => void; last: boolean; disabled: boolean; first: boolean }) {
  const mine = m.from === "customer";
  const isImg = m.media && m.kind === "photo";
  const isAudio = m.media && m.kind === "voice";
  return (
    <div className={`bubble ${mine ? "me" : "bot"} ${first ? "first" : ""} ${m.kind === "invoice" ? "invoice" : ""}`}>
      {isImg && <PhotoList m={m} />}
      {isAudio && <><audio controls src={m.media} /><Transcript m={m} /></>}
      {m.text && <div className={`t ${isSticker(m.text) ? "sticker" : ""}`} dir="auto">{rich(m.text)}</div>}
      {mine && m.transcript && m.kind === "photo" && (
        <div className="heard">📷 Read: <i>{m.transcript}</i>{m.language && <span className="lang">{m.language}</span>}</div>
      )}
      {mine && !isImg && m.items && m.items.length > 0 && (
        <div className="ticks">{m.items.map((it, i) => <span key={i}>✓ {it.label}</span>)}</div>
      )}
      {!mine && (
        <div className="bot-tools">
          <button onClick={() => speak(m.text)} title="Read aloud">🔊</button>
          {m.kind === "invoice" && m.order_id && (
            <>
              <a href={`/invoice/${m.order_id}.pdf?lang=en`} target="_blank">📄 Bill EN</a>
              <a href={`/invoice/${m.order_id}.pdf?lang=ur`} target="_blank">📄 بل اردو</a>
            </>
          )}
        </div>
      )}
      {!mine && m.kind === "invoice" && <ShareList text={m.text} phone={phone} />}
      {!mine && last && m.options && m.options.length > 0 && (
        <div className="opts">{m.options.map((o) => <button key={o.value + o.label} disabled={disabled} onClick={() => onPick(o.value)}>{o.label}</button>)}</div>
      )}
      {m.wa && m.wa !== "sent" && <div className="wa-fail">⚠️ {m.wa}</div>}
      <span className="when">{m.by === "shop" && "You · "}{m.wa === "sent" && "✓ WhatsApp · "}{time(m.at)}{mine && <i className="read"> ✓✓</i>}</span>
    </div>
  );
}

const isSticker = (t: string) => t.length <= 8 && /\p{Extended_Pictographic}/u.test(t) && !/[\p{L}\p{N}]/u.test(t);

/** Like WhatsApp: a voice message has a "Transcribe" link that shows what was said. */
function Transcript({ m }: { m: Msg }) {
  const [show, setShow] = useState(false);
  const [text, setText] = useState("");
  const [state, setState] = useState<"" | "busy" | "failed">("");
  const said = m.transcript || text;
  async function toggle() {
    if (show) return setShow(false);
    if (said) return setShow(true);
    setState("busy");
    try { setText((await transcribe(m.id)).transcript); setState(""); setShow(true); } catch { setState("failed"); }
  }
  return (
    <div className="transcript">
      <button type="button" className="link" disabled={state === "busy"} onClick={toggle}>{state === "busy" ? "Transcribing…" : show ? "Hide transcript" : "Transcribe"}</button>
      {show && <p dir="auto">{said}</p>}
      {state === "failed" && <p className="mute">Could not transcribe this voice message. Try again.</p>}
    </div>
  );
}

/** Wow: the handwritten list with a box around every line the bot read, and a tick list under it. */
function PhotoList({ m }: { m: Msg }) {
  const boxes = (m.items ?? []).filter((i) => Array.isArray(i.box) && i.box.length === 4);
  return (
    <div className="photo">
      <div className="photo-wrap">
        <img src={m.media} alt="Shopping list photo" />
        {boxes.map((it, i) => {
          const [y0, x0, y1, x1] = it.box as number[];
          return <span key={i} className="box" style={{ top: `${y0 / 10}%`, left: `${x0 / 10}%`, height: `${(y1 - y0) / 10}%`, width: `${(x1 - x0) / 10}%` }}><em>✓ {i + 1}</em></span>;
        })}
      </div>
      {(m.items ?? []).length > 0 && (
        <div className="ticks">{m.items!.map((it, i) => (
          <span key={i} className={(it.confidence ?? 1) < 0.6 ? "low" : ""}>✓ {i + 1}. {it.label}{(it.confidence ?? 1) < 0.6 ? " ❓" : ""}</span>
        ))}</div>
      )}
    </div>
  );
}
