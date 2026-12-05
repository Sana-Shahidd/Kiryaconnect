import { useState } from "react";
import { importData, q, saveItem, type Item, type State } from "./api";

const TEXT = {
  en: { eyebrow: "Inventory", title: "Catalog & stock", live: "Catalog & live stock", export: "Export stock CSV", order: "+ New order",
    sku: "SKU", item: "Item", price: "Price", bulk: "Bulk rule", stock: "Stock", status: "Status", noBulk: "No bulk discount",
    in: "In stock", low: "Low stock", hint: "Click a row to change its price or stock.", save: "Save", cancel: "Cancel",
    catalog: "Load new catalog (CSV)", customers: "Load customers (JSON)" },
  ur: { eyebrow: "ذخیرہ", title: "سامان اور اسٹاک", live: "موجودہ اسٹاک", export: "اسٹاک فائل ڈاؤن لوڈ", order: "+ نیا آرڈر",
    sku: "کوڈ", item: "چیز", price: "قیمت", bulk: "تھوک ریٹ", stock: "اسٹاک", status: "حالت", noBulk: "تھوک رعایت نہیں",
    in: "موجود", low: "کم اسٹاک", hint: "قیمت یا اسٹاک بدلنے کے لیے لائن دبائیں۔", save: "محفوظ کریں", cancel: "منسوخ",
    catalog: "نئی کیٹلاگ (CSV)", customers: "گاہک فائل (JSON)" },
};

function readFile(accept: string, fn: (text: string) => void) {
  const i = document.createElement("input");
  i.type = "file"; i.accept = accept;
  i.onchange = () => i.files?.[0]?.text().then(fn);
  i.click();
}

export function Stock({ s, refresh }: { s: State; refresh: () => Promise<void> }) {
  const [ur, setUr] = useState(false);
  const [large, setLarge] = useState(false);
  const [edit, setEdit] = useState<{ sku: string; stock: string; price: string } | null>(null);
  const t = TEXT[ur ? "ur" : "en"];
  const money = (n: number) => `Rs ${n.toLocaleString("en-PK")}`;

  async function act(fn: () => Promise<unknown>) {
    try { await fn(); await refresh(); return true; } catch (e) { alert((e as Error).message); return false; }
  }
  async function save() {
    if (!edit) return;
    const stock = Number(edit.stock), price = Number(edit.price);
    if (!edit.stock.trim() || !(stock >= 0) || !(price > 0)) return alert("Stock must be 0 or more, and price more than 0.");
    if (await act(() => saveItem(edit.sku, stock, price))) setEdit(null);
  }
  const open = (it: Item) => edit?.sku !== it.sku && setEdit({ sku: it.sku, stock: q(it.stock), price: String(it.price) });

  return (
    <div className={`inv ${large ? "large" : ""}`} dir={ur ? "rtl" : "ltr"}>
      <header className="inv-top">
        <div><small>{t.eyebrow}</small><h1>{t.title}</h1></div>
        <div className="inv-actions">
          <button type="button" onClick={() => setUr(!ur)}>اردو / EN</button>
          <button type="button" aria-pressed={large} title="Bigger text" onClick={() => setLarge(!large)}>A<em>+</em></button>
          <a href="/api/export/stock.csv" title={t.export}>⇩</a>
          <a className="primary" href="#chat">{t.order}</a>
        </div>
      </header>

      <div className="inv-body">
        <section className="inv-side">
          <div className="inv-title">
            <div><small>{t.eyebrow}</small><h2>{t.live}</h2></div>
            <a className="inv-btn" href="/api/export/stock.csv">{t.export}</a>
          </div>
          <p>{t.hint}</p>
          <button type="button" className="inv-btn" onClick={() => readFile(".csv", (x) => act(() => importData("catalog", x)))}>{t.catalog}</button>
          <button type="button" className="inv-btn" onClick={() => readFile(".json", (x) => act(() => importData("customers", x)))}>{t.customers}</button>
        </section>

        <div className="inv-card">
          <table>
            <thead><tr><th>{t.sku}</th><th>{t.item}</th><th>{t.price}</th><th>{t.bulk}</th><th>{t.stock}</th><th>{t.status}</th></tr></thead>
            <tbody>
              {Object.values(s.catalog).map((it) => {
                const low = it.stock <= it.low_level;
                const e = edit?.sku === it.sku ? edit : null;
                return (
                  <tr key={it.sku} className={e ? "editing" : ""} tabIndex={0} onClick={() => open(it)} onKeyDown={(k) => k.key === "Enter" && !e && open(it)}>
                    <td dir="ltr">{it.sku}</td>
                    <td>{ur ? it.name_ur || it.name : it.name}</td>
                    <td><bdi>{e ? <>Rs <input type="number" min="0" aria-label={t.price} value={e.price} onChange={(x) => setEdit({ ...e, price: x.target.value })} /></> : money(it.price)} / {it.unit}</bdi></td>
                    <td><bdi>{it.bulk_min ? `${q(it.bulk_min)}+ ${it.unit}: ${money(it.bulk_price)} / ${it.unit}` : t.noBulk}</bdi></td>
                    <td className={low ? "low" : ""}><bdi>{e ? <input type="number" min="0" aria-label={t.stock} value={e.stock} onChange={(x) => setEdit({ ...e, stock: x.target.value })} /> : q(it.stock)} {it.unit}</bdi></td>
                    <td>{e
                      ? <span className="inv-save"><button type="button" className="primary" onClick={save}>{t.save}</button>
                        <button type="button" onClick={(x) => { x.stopPropagation(); setEdit(null); }}>{t.cancel}</button></span>
                      : <span className={`tag ${low ? "low" : ""}`}>{low ? t.low : t.in}</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
