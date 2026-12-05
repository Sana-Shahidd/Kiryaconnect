import { useState } from "react";
import { q, rs, setStatus, time, type Order, type State } from "./api";
import { Avatar } from "./Avatar";
import { Bill } from "./Owner";

type P = { s: State; refresh: () => Promise<void> };

const ICON = {
  box: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9M8 5.2l8 4.6",
  wait: "M6 3h12M6 21h12M7 3v3c0 3 5 4 5 6s-5 3-5 6v3M17 3v3c0 3-5 4-5 6s5 3 5 6v3",
  scooter: "M6 15a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM18 15a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM8.500 17.500h7M15.500 17.500L13 10H9M18 15l-3-10h-3M3 9h6v4H4z",
  check: "M5 12.500l4.500 4.500L19 7",
  truck: "M3 6h11v10H3zM14 10h4l3 3v3h-7M7 15.500a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM17 15.500a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
  bill: "M7 3h10v18l-2.500-1.500L12 21l-2.500-1.500L7 21zM10 8h4M10 12h4",
};
function Draw({ d, size = 24 }: { d: keyof typeof ICON; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON[d]} /></svg>;
}

const TABS = [
  { id: "new", icon: "box", title: "To Pack", ur: "پیک کرنا ہے", sub: "Items to be prepared", none: "Nothing to pack right now." },
  { id: "clarify", icon: "wait", title: "Waiting", ur: "انتظار", sub: "Awaiting an answer", none: "No order is waiting for an answer." },
  { id: "packed", icon: "scooter", title: "To Deliver", ur: "پہنچانا ہے", sub: "Packed, ready to go", none: "Nothing to deliver right now." },
  { id: "delivered", icon: "check", title: "Done", ur: "مکمل", sub: "Successfully delivered", none: "No delivered orders yet." },
] as const;
type Tab = (typeof TABS)[number]["id"] | "all";
const STEPS = [{ id: "new", label: "Received", icon: "box" }, { id: "packed", label: "Packed", icon: "box" }, { id: "delivered", label: "Delivered", icon: "truck" }] as const;
async function act(fn: () => Promise<unknown>, refresh: () => Promise<void>) {
  try { await fn(); await refresh(); } catch (e) { alert((e as Error).message); }
}

export function Orders({ s, refresh }: P) {
  const count = (id: Tab) => s.orders.filter((o) => o.status === id).length;
  const [tab, setTab] = useState<Tab>(() => TABS.find((t) => count(t.id) > 0)?.id ?? "new");
  const [open, setOpen] = useState<number | null>(null);
  const order = s.orders.find((o) => o.id === open);
  const list = s.orders.filter((o) => (tab === "all" ? o.status !== "cancelled" : o.status === tab)).slice().reverse();
  return (
    <div className="mo">
      <header className="mo-head">
        <div><h1>My Orders <small className="ur">میرے آرڈر</small></h1><p>Track and manage your orders easily</p></div>
        <svg viewBox="0 0 150 90" aria-hidden="true">
          <ellipse cx="85" cy="80" rx="64" ry="12" fill="var(--green)" opacity=".16" />
          <path d="M62 28h50l6 56H56z" fill="var(--nav)" />
          <path d="M74 36V20a13 13 0 0 1 26 0v16" fill="none" stroke="var(--green)" strokeWidth="4" strokeLinecap="round" />
          <path d="M73 48h6l5 16h17l4-11H82M86 72h.1M99 72h.1" fill="none" stroke="#fff" strokeWidth="3.500" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M30 40l12 5M36 24l9 10M47 18l3 11" stroke="var(--green)" strokeWidth="3" strokeLinecap="round" />
        </svg>
      </header>

      <div className="mo-tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className={`mo-${t.id}`} onClick={() => setTab(t.id)}>
            <span className="mo-ic"><Draw d={t.icon} size={34} /></span>
            <span><b>{count(t.id)}</b><strong>{t.title}</strong><small>{t.sub}</small><small className="ur">{t.ur}</small></span>
          </button>
        ))}
      </div>

      {list.map((o) => <Card key={o.id} s={s} o={o} refresh={refresh} onOpen={() => setOpen(o.id)} />)}
      {list.length === 0 && <div className="mo-none">{TABS.find((t) => t.id === tab)?.none ?? "No orders yet."}</div>}

      <button type="button" className="mo-all" onClick={() => setTab(tab === "all" ? "new" : "all")}>
        <Draw d="bill" size={18} /> {tab === "all" ? "Show To Pack only" : `See All Orders (${s.orders.filter((o) => o.status !== "cancelled").length})`} ›
      </button>
      {order && <Bill s={s} o={order} onClose={() => setOpen(null)} refresh={refresh} />}
    </div>
  );
}

function Card({ s, o, refresh, onOpen }: P & { o: Order; onOpen: () => void }) {
  const lines = o.lines.filter((l) => !l.removed && !l.hidden);
  const step = STEPS.findIndex((x) => x.id === o.status);
  const asked = [...(s.chats[o.phone] ?? [])].reverse().find((m) => m.from === "bot" && m.order_id === o.id)?.text.split("\n").at(-1);
  return (
    <article className="mo-card">
      <div className="mo-pic"><Avatar name={o.name} /></div>
      <div className="mo-info">
        <h2>{o.name.replace(/^New customer (\d+)$/, "New Customer #$1")}</h2>
        <p>Order #{o.id} placed • {time(o.created)}</p>
        <ul>
          {lines.map((l, i) => {
            const item = l.sku ? s.catalog[l.sku] : undefined;
            return <li key={i}><b>{item && l.qty > 0 ? `${q(l.qty)} ${item.unit}` : "?"}</b><span>{item?.name ?? l.said}</span></li>;
          })}
        </ul>
      </div>
      {step >= 0 ? (
        <ol className="mo-steps">{STEPS.map((x, i) => <li key={x.id} className={i <= step ? "done" : ""}><i><Draw d={x.icon} size={20} /></i>{x.label}</li>)}</ol>
      ) : (
        <div className="mo-asking">
          {o.waiting_owner ? <b>This order needs your Yes or No.</b>
            : o.status === "cancelled" ? <b>Cancelled</b>
              : <><b>Waiting for the customer to answer:</b><p dir="auto">{o.question?.text ?? asked ?? "A question was sent on chat."}</p></>}
        </div>
      )}
      <div className="mo-price"><b>{rs(o.total)}</b><span>{o.payment === "credit" ? "📒 Udhaar" : "💵 Cash"}</span></div>
      <footer>
        <span>🛵 Deliver: <b>{o.delivery}</b></span>
        {o.waiting_owner && <button type="button" className="mo-do" onClick={() => { location.hash = "decide"; }}>Answer now</button>}
        {o.status === "new" && <button type="button" className="mo-do" onClick={() => act(() => setStatus(o.id, "packed"), refresh)}>📦 I have packed it</button>}
        {o.status === "packed" && <button type="button" className="mo-do" onClick={() => act(() => setStatus(o.id, "delivered"), refresh)}>✅ I have delivered it</button>}
        <button type="button" onClick={onOpen}>🧾 See bill</button>
      </footer>
    </article>
  );
}
