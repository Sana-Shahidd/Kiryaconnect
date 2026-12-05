import { useState } from "react";
import { rs, time, type Customer, type State } from "./api";
import { Avatar } from "./Avatar";

const ICON = {
  trend: "M3 17l6-6 4 4 8-8M15 7h6v6",
  list: "M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM9 8h6M9 12h6M9 16h4",
  bag: "M9 8L7 3h10l-2 5M9 8h6c3 3 5 6 5 8.500 0 3-2 4.500-8 4.500s-8-1.500-8-4.500C4 14 6 11 9 8zM14 12.500h-3a1.500 1.500 0 0 0 0 3h2a1.500 1.500 0 0 1 0 3h-3M12 11v1.500M12 18.500V20",
  wallet: "M4 7a2 2 0 0 1 2-2h11v3M4 7v11a2 2 0 0 0 2 2h13a1 1 0 0 0 1-1V9a1 1 0 0 0-1-1H6a2 2 0 0 1-2-1zM16 14h.1",
  alert: "M12 4l9 16H3zM12 10v4M12 17h.1",
  bell: "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  person: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 20c0-4 3.600-6 8-6s8 2 8 6z",
  chart: "M5 20V11M12 20V4M19 20v-7",
  clock: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4l3 2",
  box: "M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9",
  check: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12.500l3 3 5-6",
  pie: "M12 3a9 9 0 1 0 9 9h-9zM15 3.500A9 9 0 0 1 20.500 9H15z",
};
function Draw({ d, size = 22 }: { d: keyof typeof ICON; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICON[d]} /></svg>;
}

export function Khata({ s }: { s: State }) {
  const m = s.summary;
  const low = m.low_stock.map((i) => i.name.split(" (")[0]).join(", ");
  return (
    <div className="kh">
      <header className="kh-head">
        <div>
          <h1>Khata <Draw d="trend" size={34} /> <small className="ur">کھاتہ</small></h1>
          <p>Your business at a glance. Green is safe, red is near the limit.</p>
        </div>
        <div className="kh-tools">
          <a href="#decide" title={m.pending ? `${m.pending} waiting for your decision` : "Nothing waiting"} aria-label="Decisions"><Draw d="bell" />{m.pending > 0 && <i />}</a>
          <a href="#details" className="kh-me" title="Details" aria-label="Details"><Draw d="person" /></a>
        </div>
      </header>

      <div className="kh-stats">
        <div className="blue"><Draw d="list" size={40} /><span><b>{m.orders_today}</b><small>Orders today · آج کے آرڈر</small></span></div>
        <a className="green" href="/api/export/ledger.csv"><Draw d="bag" size={40} /><span><b>{rs(m.sales_today)}</b><small>Sales · Today · فروخت</small></span></a>
        <div className="amber"><Draw d="wallet" size={40} /><span><b>{rs(m.credit_today)}</b><small>On Khata · ادھار</small></span></div>
        <a className={m.low_stock.length ? "red" : "green"} href="#stock"><Draw d="alert" size={40} /><span><b>{m.low_stock.length}</b><small>{low ? `Low stock: ${low}` : "Low stock · کم اسٹاک"}</small></span></a>
      </div>

      <a className="kh-ledger" href="/api/export/ledger.csv"><Draw d="chart" size={18} /> Daily sales & Khata ledger →</a>

      <div className="kh-grid">{Object.values(s.customers).map((c) => <Account key={c.phone} s={s} c={c} />)}</div>
    </div>
  );
}

function Account({ s, c }: { s: State; c: Customer }) {
  const [all, setAll] = useState(false);
  const pct = c.credit_limit ? (c.balance / c.credit_limit) * 100 : c.balance > 0 ? 100 : 0;
  const level = pct >= 85 ? "red" : pct >= 60 ? "amber" : "green";
  const entries = s.ledger.filter((e) => e.phone === c.phone).slice(-5).reverse();
  return (
    <article className={`kh-card ${level}`}>
      <div className="kh-who">
        <Avatar name={c.name} />
        <div><h2>{c.name}</h2><p><bdi dir="ltr">{c.phone}</bdi> • {c.type}</p></div>
        <span className="kh-pct"><Draw d={level === "green" ? "check" : level === "amber" ? "pie" : "alert"} size={16} />{Math.round(pct)}%</span>
      </div>
      <div className="kh-money"><b>{rs(c.balance)}</b> / {rs(c.credit_limit)}</div>
      <div className="kh-bar" role="progressbar" aria-valuenow={Math.round(Math.min(100, pct))} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${Math.min(100, pct)}%` }} /></div>
      {entries.length === 0 && <div className="kh-line">No entries today</div>}
      {(all ? entries : entries.slice(0, 1)).map((e, i) => (
        <div key={i} className="kh-line">
          <span><Draw d="clock" size={15} /> {time(e.at)}</span><span><Draw d="box" size={15} /> #{e.order_id}{e.kind === "edit" ? " (edited)" : ""}</span>
          <b>{e.amount >= 0 ? "+" : ""}{rs(e.amount)}</b>
        </div>
      ))}
      {entries.length > 1 && <button type="button" className="link" onClick={() => setAll(!all)}>{all ? "Show less" : `Show ${entries.length - 1} more`}</button>}
    </article>
  );
}
