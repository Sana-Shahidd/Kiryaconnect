import { useEffect, useState } from "react";
import "./landing.css";

/** First screen. onEnter("chat") opens the customer chat, onEnter("orders") the owner board. */
type Item = { sku: string; name: string; unit: string; price: number; stock: number };

const EMOJI: Record<string, string> = { RICE: "🍚", MILK: "🥛", EGG: "🥚", SUG: "🧂", OIL: "🫒", FLOUR: "🌾", ATTA: "🌾", DAL: "🫘", TEA: "🍵" };
const icon = (sku: string) => EMOJI[sku.split("-")[0]] ?? "🛒";

export function Landing({ onEnter, brand = "KiyaContact" }: { onEnter: (view: string) => void; brand?: string }) {
  const [items, setItems] = useState<Item[]>([]);
  useEffect(() => {
    fetch("/api/state").then((r) => r.json()).then((s) => setItems(Object.values(s.catalog ?? {}) as Item[])).catch(() => {});
  }, []);
  const deals = items.filter((i) => i.stock > 0).slice(0, 3);

  return (
    <div className="lp">
      <header className="lp-nav">
        <div className="lp-logo"><span>🛒</span>{brand}</div>
        <nav>
          <a href="#lp-how">How it works</a>
          <a href="#lp-shop">Today's prices</a>
          <a href="#lp-owner">For owners</a>
        </nav>
        <button className="lp-btn" onClick={() => onEnter("chat")}>💬 Open app</button>
      </header>

      <section className="lp-hero">
        <div>
          <span className="lp-chip">⚡ Text · 🎤 Voice · 📷 Photo</span>
          <h1>Your Local <em>Kiryana</em> Store,<br />Now on WhatsApp</h1>
          <p>Send your order the way you talk, as a text, voice note or a photo of your list. We check stock and price and confirm it in seconds.</p>
          <p className="lp-ur">آرڈر لکھیں، بولیں یا لسٹ کی تصویر بھیجیں</p>
          <div className="lp-ctas">
            <button className="lp-btn lg" onClick={() => onEnter("chat")}>▶ Start ordering</button>
            <button className="lp-btn lg ghost" onClick={() => onEnter("orders")}>🧑‍💼 Owner dashboard →</button>
          </div>
          <div className="lp-trust">
            <div><span>🗣️</span><b>Urdu & English</b><small>Roman Urdu too</small></div>
            <div><span>🛡️</span><b>No guessing</b><small>Asks before money</small></div>
            <div><span>📒</span><b>Khata built in</b><small>Credit tracked</small></div>
          </div>
        </div>

        <div className="lp-stage" aria-hidden="true">
          <div className="lp-blob" />
          <span className="lp-leaf l1">🍃</span><span className="lp-leaf l2">🍃</span><span className="lp-leaf l3">🍃</span>
          <div className="lp-phone">
            <div className="lp-notch" />
            <div className="lp-wa-head"><span>T</span><div><b>Tariq Mahmood</b><small>online</small></div></div>
            <div className="lp-wa-body">
              <div className="lp-b me">2 kg chawal, dedh dozen anday, aur wohi doodh 🎤</div>
              <div className="lp-b bot">Olper's khatam hai. Tarang Rs 20 sasta hai. OK?
                <div className="lp-opts"><i>✅ Haan</i><i>❌ Nahi</i></div></div>
              <div className="lp-b me">Haan</div>
              <div className="lp-b bot bill">✅ Order #1<br />2 kg Basmati · Rs 640<br />1.5 dozen anday · Rs 540<br />1 Tarang · Rs 270<br /><b>Total Rs 1,450</b></div>
            </div>
          </div>
          <div className="lp-bag">🛍️<span>🥖🥬🍅</span></div>
        </div>
      </section>

      <section className="lp-strip">
        {[
          ["⏱️", "Instant reply", "Order checked in seconds"],
          ["📦", "Live stock", "Substitutes with exact price"],
          ["🏷️", "Bulk prices", "Discounts applied for you"],
          ["✅", "Owner approval", "Risky orders need a tap"],
        ].map(([i, t, d]) => (
          <div key={t}><span>{i}</span><b>{t}</b><small>{d}</small></div>
        ))}
      </section>

      <section className="lp-how" id="lp-how">
        <span className="lp-chip">🧭 How it works</span>
        <h2>Three steps. No app to learn.</h2>
        <div className="lp-steps">
          <div><span className="n">1</span><span className="i">📲</span><b>Send your list</b><small>Type it, speak it, or snap a photo of the paper list.</small></div>
          <div><span className="n">2</span><span className="i">❓</span><b>Answer one question</b><small>Only if something is unclear, like "2 anday or 2 dozen?"</small></div>
          <div><span className="n">3</span><span className="i">🧾</span><b>Get your bill</b><small>PDF in English or Urdu, delivered to your door.</small></div>
        </div>
      </section>

      <section className="lp-cats" id="lp-shop">
        <div className="lp-cats-text">
          <span className="lp-chip">🥬 Today's prices</span>
          <h2>Everything You Need,<br />All in One Place</h2>
          <p>Live stock and today's rates, straight from the shop.</p>
          <button className="lp-btn" onClick={() => onEnter("chat")}>🛒 Order now →</button>
        </div>
        <div className="lp-grid">
          {(items.length ? items : []).slice(0, 7).map((it) => (
            <div key={it.sku} className={`lp-tile ${it.stock <= 0 ? "out" : ""}`}>
              <span>{icon(it.sku)}</span>
              <b>{it.name.replace(/\s*\(.*\)/, "")}</b>
              <small>Rs {it.price.toLocaleString()}/{it.unit}</small>
              {it.stock <= 0 && <em>Out of stock</em>}
            </div>
          ))}
          {items.length === 0 && ["🍚 Rice", "🥛 Milk", "🥚 Eggs", "🧂 Sugar", "🫘 Daal", "🧴 Household", "🧼 Personal care"].map((x) => (
            <div key={x} className="lp-tile"><span>{x.split(" ")[0]}</span><b>{x.split(" ").slice(1).join(" ")}</b></div>
          ))}
          <div className="lp-tile more" onClick={() => onEnter("stock")}><span>•••</span><b>All stock</b></div>
        </div>
      </section>

      {deals.length > 0 && (
        <section className="lp-deals">
          <h3>🔥 In stock now</h3>
          <div>{deals.map((d) => (
            <div key={d.sku} className="lp-deal"><span>{icon(d.sku)}</span><b>{d.name.replace(/\s*\(.*\)/, "")}</b>
              <small>Rs {d.price.toLocaleString()}/{d.unit}</small><button onClick={() => onEnter("chat")}>Add +</button></div>
          ))}</div>
        </section>
      )}

      <section className="lp-banner" id="lp-owner">
        <div>
          <h2>A Smarter Way to Run<br />Your <em>Dukaan</em></h2>
          <p>One screen for orders, stock and khata. Big buttons, clear colours: 🟢 OK · 🟡 Check · 🔴 Problem.</p>
          <p className="lp-ur light">آرڈر، اسٹاک اور کھاتہ، سب ایک جگہ</p>
          <div className="lp-ctas">
            <button className="lp-btn white" onClick={() => onEnter("orders")}>🗂️ See orders</button>
            <button className="lp-btn outline" onClick={() => onEnter("decide")}>👆 Decisions</button>
          </div>
        </div>
        <div className="lp-banner-art" aria-hidden="true">
          <div className="lp-mini"><b>👆 Needs your decision</b><span>💳 New number wants Rs 18,000 on udhaar</span><div><i className="g">👍 Approve</i><i className="r">👎 Reject</i></div></div>
        </div>
      </section>

      <footer className="lp-foot">
        <div className="lp-logo"><span>🛒</span>{brand}<small>Shop smart. Live better.</small></div>
        <nav><a href="#lp-how">How it works</a><a href="#lp-shop">Prices</a><a href="#lp-owner">Owners</a></nav>
        <small>HackSphere 2026 · GDG On Campus COMSATS Attock</small>
      </footer>
    </div>
  );
}
