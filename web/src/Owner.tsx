import { useState } from "react";
import { RunBox } from "./RunBox";
import { ShareList } from "./ShareList";
import { correct, q, rs, setStatus, time, type Order, type State } from "./api";

type P = { s: State; refresh: () => Promise<void> };

async function act(fn: () => Promise<unknown>, refresh: () => Promise<void>) {
  try { await fn(); await refresh(); } catch (e) { alert((e as Error).message); }
}

function Head({ icon, en, ur, sub }: { icon: string; en: string; ur: string; sub?: string }) {
  return (
    <header className="head">
      <h1><span>{icon}</span> {en} <small className="ur">{ur}</small></h1>
      {sub && <p className="mute">{sub}</p>}
    </header>
  );
}

export function Bill({ s, o, onClose, refresh }: { s: State; o: Order; onClose: () => void; refresh: () => Promise<void> }) {
  const [fixing, setFixing] = useState<number | null>(null);
  const waText = (s.chats[o.phone] ?? []).filter((m) => m.kind === "invoice" && m.order_id === o.id).at(-1)?.text ?? "";
  return (
    <div className="drawer-bg" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="row"><h2>🧾 Bill #{o.id}{o.version > 1 ? ` · v${o.version}` : ""}</h2><button className="ghost" onClick={onClose}>✖</button></div>
        <p className="mute">{o.name} · <span dir="ltr">{o.phone}</span> · {o.payment === "credit" ? "📒 Khata" : "💵 Cash"} · 🚚 {o.delivery}</p>
        {o.version > 1 && <div className="legend"><span className="changed">✏️ changed</span><span className="added">➕ added</span><span className="removed">❌ removed</span></div>}
        <table className="bill">
          <tbody>
            {o.lines.map((l, i) => (l.hidden || !l.sku && !l.raw) ? null : (
              <tr key={i} className={l.change ?? (l.removed ? "gone" : "")}>
                <td>
                  <b>{l.sku ? s.catalog[l.sku]?.name : `❓ ${l.raw}`}</b>
                  <div className="mute small">said “{l.said || l.raw}” · {l.match}{l.note ? ` · ${l.note}` : ""}{l.prev_qty != null && l.change === "changed" ? ` · was ${q(l.prev_qty)}` : ""}</div>
                  {fixing === i ? (
                    <select autoFocus defaultValue="" onChange={(e) => { setFixing(null); act(() => correct(o.id, i, e.target.value), refresh); }}>
                      <option value="" disabled>Choose the right item…</option>
                      {Object.values(s.catalog).map((it) => <option key={it.sku} value={it.sku}>{it.name}</option>)}
                    </select>
                  ) : !l.removed && <button className="link" onClick={() => setFixing(i)}>✏️ Wrong item? Correct it (bot learns 🧠)</button>}
                </td>
                <td className="n">{l.qty != null ? `${q(l.qty)} ${l.sku ? s.catalog[l.sku]?.unit : ""}` : "—"}</td>
                <td className="n">{l.removed ? "—" : rs(l.total ?? 0)}{l.bulk && <div className="pill green small">bulk</div>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="bill-total">Total · کل <b>{rs(o.total)}</b></div>
        <div className="actions">
          <a className="btn" href={`/invoice/${o.id}.pdf?lang=en`} target="_blank">📄 PDF English</a>
          <a className="btn" href={`/invoice/${o.id}.pdf?lang=ur`} target="_blank">📄 PDF اردو</a>
          {waText && <button className="btn ghost" onClick={() => navigator.clipboard?.writeText(waText)}>📋 Copy</button>}
          {o.status === "new" && <button className="btn amber" onClick={() => act(() => setStatus(o.id, "packed"), refresh)}>📦 Packed</button>}
          {o.status === "packed" && <button className="btn green" onClick={() => act(() => setStatus(o.id, "delivered"), refresh)}>🚚 Delivered</button>}
        </div>
        {waText && <ShareList key={o.id} text={waText} phone={o.phone} />}
        {o.versions.length > 0 && (
          <div className="versions"><h3>🕘 Versions</h3>{o.versions.map((v) => <div key={v.v}><b>v{v.v}</b> · {time(v.at)} · {rs(v.total)} · {v.note}</div>)}</div>
        )}
      </div>
    </div>
  );
}

export function Details({ s, refresh }: P) {
  const tokens = s.trace.reduce((a, t) => a + (t.tokens?.total ?? 0), 0);
  return (
    <>
      <Head icon="🔍" en="Details for judges" ur="تفصیل" sub={`Every step, extracted JSON, risk flag and token count. ${s.trace.length} messages · ${tokens.toLocaleString()} tokens.`} />
      <RunBox s={s} refresh={refresh} />
      {s.trace.slice().reverse().map((t) => (
        <details key={t.id} className="card trace">
          <summary>
            <b>#{t.id}</b> {time(t.at)} · {t.name} · {t.kind === "voice" ? "🎤" : t.kind === "photo" ? "📷" : "💬"} “{t.input.slice(0, 60)}”
            <span className="mute"> · {t.model} · {t.tokens?.total ?? 0} tok · {t.ms} ms</span>
            {t.flags.map((f, i) => <span key={i} className="pill red small">🚩 {f}</span>)}
          </summary>
          <ol>{t.steps.map((st, i) => <li key={i}><b>{st.step}</b> — {st.detail}</li>)}</ol>
          {t.extracted != null && <pre dir="ltr">{JSON.stringify(t.extracted, null, 2)}</pre>}
          <div className="mute small">tokens in {t.tokens?.input ?? 0} · out {t.tokens?.output ?? 0}</div>
        </details>
      ))}
    </>
  );
}
