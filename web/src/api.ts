export interface Item { sku: string; name: string; name_ur: string; aliases: string[]; unit: string; price: number; bulk_min: number; bulk_price: number; stock: number; low_level: number; household_max: number }
export interface Line { raw: string; said: string; sku: string | null; qty: number; removed: boolean; change: "changed" | "added" | "removed" | null; prev_qty: number | null; total?: number; unit_price?: number; bulk?: boolean; note: string; match: string; confidence: number | null; hidden?: boolean }
export interface Version { v: number; at: number; note: string; total: number }
export interface Order { id: number; phone: string; name: string; status: "clarify" | "new" | "packed" | "delivered" | "cancelled"; lines: Line[]; version: number; payment: "cash" | "credit"; delivery: string; created: number; total: number; versions: Version[]; waiting_owner: boolean; confirmed: boolean; question?: { type: string; text?: string } | null }
export interface Option { label: string; value: string }
export interface Msg { wa?: string; by?: string; id: number; from: "bot" | "customer"; at: number; text: string; options?: Option[]; kind?: string; media?: string; transcript?: string; language?: string; order_id?: number; items?: { label: string; box?: number[] | null; confidence?: number | null }[] }
export interface Customer { phone: string; name: string; type: string; credit_limit: number; balance: number; pays: string; new: boolean; orders: { date: string; lines: { sku: string; qty: number }[] }[] }
export interface Decision { id: number; kind: "credit" | "edit_packed" | "duplicate" | "complaint" | "question"; phone: string; name: string; order_id: number | null; title: string; detail: string; status: "pending" | "approved" | "rejected"; at: number; note?: string }
export interface Trace { id: number; at: number; phone: string; name: string; kind: string; input: string; steps: { step: string; detail: string }[]; extracted: unknown; flags: string[]; model: string; tokens: { input: number; output: number; total: number }; ms: number }
export interface Ledger { at: number; date: string; phone: string; name: string; order_id: number; kind: string; amount: number; payment: string; balance_after: number }
export interface State {
  whatsapp?: { number: string; connected: boolean; missing: string[]; contacts: string[] };
  catalog: Record<string, Item>; customers: Record<string, Customer>; orders: Order[]; chats: Record<string, Msg[]>;
  decisions: Decision[]; ledger: Ledger[]; trace: Trace[]; toasts: { id: number; text: string; icon: string }[];
  settings: { shop_name: string; shop_name_ur: string }; learned: Record<string, Record<string, string>>;
  summary: { orders_today: number; sales_today: number; credit_today: number; cash_today: number; low_stock: Item[]; pending: number };
  models: { gemini: boolean; gemini_model: string; groq: boolean; groq_model: string };
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, body === undefined ? undefined : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("Server not reachable. Is `python server.py` running?");
  }
  const data = await res.json().catch(() => ({ error: `Server returned ${res.status}` }));
  if (!res.ok) throw new Error(data.error ?? `Server returned ${res.status}`);
  return data as T;
}

export const getState = () => call<State>("/api/state");
export const sendText = (phone: string, text: string) => call("/api/message", { phone, text });
export const sendMedia = (phone: string, kind: "voice" | "photo", mime: string, data: string) => call("/api/message", { phone, kind, media: { mime, data } });
export const decide = (id: number, approve: boolean, note = "") => call("/api/decide", { id, approve, note });
export const setStatus = (order_id: number, status: string) => call("/api/status", { order_id, status });
export const correct = (order_id: number, line: number, sku: string) => call("/api/correct", { order_id, line, sku });
export const saveItem = (sku: string, stock: number, price: number) => call("/api/item", { sku, stock, price });
export const importData = (kind: "catalog" | "customers", text: string) => call("/api/import", { kind, text });
export const runBatch = (text: string) => call<{ processed: number; skipped: string[] }>("/api/batch", { text });
export const shopReply = (phone: string, text: string) => call<{ ok: boolean }>("/api/shop-reply", { phone, text });
export const transcribe = (id: number) => call<{ transcript: string }>("/api/transcribe", { id });
export const getSample = () => call<{ text: string }>("/api/sample");
export const resetAll = () => call("/api/reset", {});

export const rs = (n: number) => "Rs " + Math.round(n).toLocaleString("en-US");
export const q = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(2).replace(/\.?0+$/, ""));
export const time = (t: number) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function fileToBase64(file: Blob): Promise<string> {
  return new Promise((ok, bad) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",")[1] ?? "");
    r.onerror = () => bad(r.error);
    r.readAsDataURL(file);
  });
}

export function speak(text: string) {
  try {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text.replace(/[*~✅❌✏️➕🙏•|]/g, " "));
    const ur = speechSynthesis.getVoices().find((v) => v.lang.startsWith("ur") || v.lang.startsWith("hi"));
    if (ur) u.voice = ur;
    u.lang = ur?.lang ?? "en-US";
    u.rate = 0.95;
    speechSynthesis.speak(u);
  } catch { /* no speech on this device */ }
}
