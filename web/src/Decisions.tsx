import { useEffect, useRef, useState } from "react";
import { decide, rs, time, type Decision, type State } from "./api";

type P = { s: State; refresh: () => Promise<void> };
type Result = { bad: boolean; text: string };

const ICON = {
  question: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.500 2.300c-.7.3-1 .9-1 1.700M12 17h.01",
  complaint: "M4 5h16v11H9l-5 4zM12 8v3.500M12 13.800h.01",
  credit: "M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18M7 15h4",
  duplicate: "M9 9h11v11H9zM5 15H4V4h11v1",
  edit_packed: "M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9",
  check: "M5 12.500l4.500 4.500L19 7",
  cross: "M6 6l12 12M18 6L6 18",
  skip: "M5 5l8 7-8 7M17 5v14",
};
function Draw({ d, size = 22 }: { d: keyof typeof ICON; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON[d]} /></svg>;
}

const KIND: Record<Decision["kind"], string> = {
  question: "Customer question", complaint: "Complaint", credit: "Udhaar approval", duplicate: "Duplicate order", edit_packed: "Order change",
};
/** Questions and complaints are answered; everything else moves money or goods and needs a yes or no. */
const isTalk = (d: Decision) => d.kind === "question" || d.kind === "complaint";

const when = (t: number) => {
  const d = new Date(t * 1000);
  return d.toDateString() === new Date().toDateString() ? `Today, ${time(t)}` : `${d.toLocaleDateString([], { day: "numeric", month: "short" })}, ${time(t)}`;
};

/** What the customer actually wrote: for money decisions, their last real message before the bot asked (not just "haan"). */
function customerMessage(s: State, d: Decision) {
  if (isTalk(d)) return d.detail;
  const said = (s.chats[d.phone] ?? []).filter((m) => m.from === "customer" && m.at <= d.at + 1)
    .map((m) => m.text || m.transcript || (m.kind === "voice" ? "Voice message" : m.kind === "photo" ? "Photo of a list" : ""));
  return [...said].reverse().find((t) => t.trim().split(/\s+/).length > 1) ?? said.at(-1) ?? "";
}

function outcome(d: Decision, approve: boolean, note: string) {
  if (isTalk(d)) return approve ? (note ? `Done. Your reply was sent to ${d.name}.` : `Done. ${d.name}'s message is closed.`) : `Skipped ${d.name}'s message. No reply was sent.`;
  if (d.kind === "credit") return approve ? `Udhaar approved for ${d.name}.` : `Udhaar rejected. ${d.name} was asked to pay cash.`;
  if (d.kind === "duplicate") return approve ? `Second order allowed. ${d.name} was asked to send it again.` : "Duplicate rejected. Only one order is booked.";
  return approve ? `Change approved for ${d.name}. The chat shows what was applied.` : `Change rejected. ${d.name} was told.`;
}

export function Decisions({ s, refresh }: P) {
  const open = s.decisions.filter((d) => d.status === "pending").slice().reverse();
  const closed = s.decisions.filter((d) => d.status !== "pending").slice().reverse();
  const [result, setResult] = useState<Result | null>(null);
  useEffect(() => {
    if (!result || result.bad) return;
    const id = setTimeout(() => setResult(null), 6000);
    return () => clearTimeout(id);
  }, [result]);

  return (
    <div className="dc">
      <header className="dc-head">
        <div>
          <h1>Needs Your Decision</h1>
          <p className="dc-ur ur" lang="ur" dir="rtl">آپ کا فیصلہ</p>
          <p>The bot never guesses on money. It asks you here.</p>
        </div>
        <div className={`dc-count ${open.length ? "" : "none"}`} aria-live="polite"><b>{open.length}</b><span>pending</span></div>
      </header>

      <div role="status">{result && <div className={`dc-result ${result.bad ? "bad" : ""}`}><Draw d={result.bad ? "cross" : "check"} size={18} /><span>{result.text}</span><button type="button" aria-label="Close message" onClick={() => setResult(null)}><Draw d="cross" size={16} /></button></div>}</div>

      {open.length === 0 && <div className="dc-empty"><Draw d="check" size={34} /><b>Nothing is waiting for you.</b><span className="ur" lang="ur" dir="rtl">سب ٹھیک ہے</span></div>}
      <div className="dc-grid">
        {open.map((d) => <Card key={d.id} s={s} d={d} refresh={refresh} onResult={setResult} />)}
      </div>

      {closed.length > 0 && (
        <details className="dc-closed">
          <summary>Closed decisions ({closed.length})</summary>
          {closed.map((d) => (
            <div key={d.id}>
              <span><b>{d.title}</b> · {d.name} · {when(d.at)}{d.note ? ` · “${d.note}”` : ""}</span>
              <em className={d.status}>{isTalk(d) ? (d.status === "approved" ? "Done" : "Skipped") : d.status === "approved" ? "Approved" : "Rejected"}</em>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}

function Card({ s, d, refresh, onResult }: P & { d: Decision; onResult: (r: Result) => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<"" | "yes" | "no">("");
  const [sure, setSure] = useState(false);
  const sent = useRef(false); // blocks a second click that lands before the buttons are disabled
  const talk = isTalk(d);
  const order = d.order_id ? s.orders.find((o) => o.id === d.order_id) : undefined;
  const message = customerMessage(s, d);
  const reason = talk ? "" : d.detail.replace(/\s*Message: '[\s\S]*'$/, "");

  async function answer(approve: boolean) {
    if (sent.current) return;
    sent.current = true;
    setBusy(approve ? "yes" : "no");
    const reply = talk && approve ? note.trim() : "";
    try {
      await decide(d.id, approve, reply);
      onResult({ bad: false, text: outcome(d, approve, reply) });
      await refresh();
    } catch (e) {
      onResult({ bad: true, text: `Could not save your decision for ${d.name}: ${(e as Error).message}` });
      await refresh();
      sent.current = false;
      setBusy(""); setSure(false);
    }
  }

  return (
    <article className={`dc-card k-${d.kind}`} aria-busy={!!busy}>
      <div className="dc-top">
        <span className="dc-icon"><Draw d={d.kind} size={24} /></span>
        <div>
          <small>{KIND[d.kind]}</small>
          <h2>{d.title}</h2>
        </div>
      </div>
      <div className="dc-who">
        <b>{d.name}</b>
        <bdi dir="ltr">{d.phone}</bdi>
        <time>{when(d.at)}</time>
      </div>
      {message && <blockquote dir="auto">{message}</blockquote>}
      {reason && <p className="dc-why">{reason}{order && order.total > 0 && d.kind !== "duplicate" ? ` · Order #${order.id}: ${rs(order.total)}` : ""}</p>}
      <div className="dc-foot">
        {talk && <textarea aria-label={`Reply to ${d.name} (optional)`} dir="auto" rows={2} placeholder="Reply to customer (optional) · جواب" value={note} disabled={!!busy} onChange={(e) => setNote(e.target.value)} />}
        {sure && <p className="dc-sure">Reject this request? This cannot be undone.</p>}
        <div className="dc-actions">
          {talk ? (
            <>
              <button type="button" className="dc-yes" disabled={!!busy} onClick={() => answer(true)}><Draw d="check" size={18} />{busy === "yes" ? "Saving…" : "Done"}</button>
              <button type="button" className="dc-skip" disabled={!!busy} title="Close without sending a reply" onClick={() => answer(false)}><Draw d="skip" size={18} />{busy === "no" ? "Saving…" : "Skip"}</button>
            </>
          ) : sure ? (
            <>
              <button type="button" className="dc-no" disabled={!!busy} onClick={() => answer(false)}><Draw d="cross" size={18} />{busy === "no" ? "Saving…" : "Yes, reject"}</button>
              <button type="button" className="dc-skip" disabled={!!busy} onClick={() => setSure(false)}>Go back</button>
            </>
          ) : (
            <>
              <button type="button" className="dc-yes" disabled={!!busy} onClick={() => answer(true)}><Draw d="check" size={18} />{busy === "yes" ? "Saving…" : "Approve"}</button>
              <button type="button" className="dc-no" disabled={!!busy} onClick={() => setSure(true)}><Draw d="cross" size={18} />Reject</button>
            </>
          )}
        </div>
      </div>
    </article>
  );
}
