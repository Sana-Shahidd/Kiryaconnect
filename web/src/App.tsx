import { useCallback, useEffect, useRef, useState } from "react";
import { getState, type State } from "./api";
import { Chat } from "./Chat";
import { Icon } from "./icons";
import { Landing } from "./Landing";
import { Decisions } from "./Decisions";
import { Details } from "./Owner";
import { Khata } from "./Khata";
import { Orders } from "./Orders";
import { Stock } from "./Stock";

const VIEWS = [
  { id: "chat", en: "Chats", ur: "گاہک" },
  { id: "orders", en: "Orders", ur: "آرڈر" },
  { id: "decide", en: "Decide", ur: "فیصلے" },
  { id: "stock", en: "Stock", ur: "اسٹاک" },
  { id: "khata", en: "Khata", ur: "کھاتہ" },
  { id: "details", en: "Details", ur: "تفصیل" },
] as const;
export type View = (typeof VIEWS)[number]["id"];

/** Hashes of the landing page, including its own "How it works" style anchors. */
const isLanding = (hash: string) => hash === "" || hash === "home" || hash.startsWith("lp-");
/** The landing page is the first screen; a link such as /#orders still opens that page directly. */
const screen = (hash: string): View | "home" | null => (isLanding(hash) ? "home" : VIEWS.find((v) => v.id === hash)?.id ?? null);

export default function App() {
  const [s, setS] = useState<State | null>(null);
  const [err, setErr] = useState("");
  const [view, setView] = useState<View | "home">(() => screen(location.hash.slice(1)) ?? "home");
  const [dark, setDark] = useState(() => { try { return localStorage.getItem("kc-theme") !== "light"; } catch { return true; } });
  const [toast, setToast] = useState<{ id: number; text: string; icon: string } | null>(null);
  const seen = useRef<number>(-1);
  const [menu, setMenu] = useState(() => { try { return localStorage.getItem("kc-menu") !== "hidden"; } catch { return true; } });
  const [tip, setTip] = useState<{ text: string; x: number; y: number } | null>(null);
  useEffect(() => { setTip(null); try { localStorage.setItem("kc-menu", menu ? "shown" : "hidden"); } catch { /* ignore */ } }, [menu]);
  /** The name that pops up beside an icon, for mouse and keyboard users. */
  const hint = (text: string) => {
    const show = (e: React.SyntheticEvent<HTMLElement>) => {
      if (!window.matchMedia("(hover: hover) and (min-width: 761px)").matches) return;
      const r = e.currentTarget.getBoundingClientRect();
      setTip({ text, x: r.right + 4, y: r.top + r.height / 2 });
    };
    return { "aria-label": text, onMouseEnter: show, onFocus: show, onMouseLeave: () => setTip(null), onBlur: () => setTip(null) };
  };

  const refresh = useCallback(() => getState().then((x) => { setS(x); setErr(""); }).catch((e: Error) => setErr(e.message)), []);
  useEffect(() => { refresh(); const id = setInterval(refresh, 2500); return () => clearInterval(id); }, [refresh]);
  useEffect(() => {
    if (view !== "home" || !isLanding(location.hash.slice(1))) location.hash = view;
    window.scrollTo(0, 0);
  }, [view]);
  useEffect(() => {
    const on = () => { const h = screen(location.hash.slice(1)); if (h) setView(h); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = document.documentElement.dataset.chat = dark ? "dark" : "light";
    try { localStorage.setItem("kc-theme", dark ? "dark" : "light"); } catch { /* ignore */ }
  }, [dark]);
  useEffect(() => {
    const last = s?.toasts.at(-1);
    if (!last) return;
    if (seen.current === -1) { seen.current = last.id; return; }
    if (last.id !== seen.current) {
      seen.current = last.id;
      setToast(last);
      const id = setTimeout(() => setToast(null), 5000);
      return () => clearTimeout(id);
    }
  }, [s]);

  const pending = s?.summary.pending ?? 0;

  if (view === "home") return <Landing onEnter={(v) => setView(screen(v) ?? "chat")} />;

  return (
    <div className={`shell in-chat ${menu ? "" : "menu-hidden"}`}>
      <aside onScroll={() => setTip(null)}>
        <button type="button" className="theme" {...hint("Hide menu")} onClick={() => setMenu(false)}><Icon name="menu" /></button>
        <nav>
          {VIEWS.map((v) => (
            <button key={v.id} {...hint(v.en)} className={view === v.id ? "on" : ""} onClick={() => setView(v.id)}>
              <span className="ic">{v.id === "chat" ? <img className="navlogo" src="/logo.png" alt="" /> : <Icon name={v.id} />}{v.id === "decide" && pending > 0 && <span className="badge">{pending}</span>}</span>
              <span className="lbl">{v.en}<small className="ur">{v.ur}</small></span>
            </button>
          ))}
        </nav>
        <div className="side-foot">
          <button type="button" className="theme" {...hint("Home page")} onClick={() => { setTip(null); setView("home"); }}><Icon name="home" /></button>
          <button type="button" className="theme" {...hint(dark ? "Light mode" : "Dark mode")} onClick={() => setDark(!dark)}><Icon name="theme" /></button>
          {s && (
            <span className={`model ${s.models.gemini || s.models.groq ? "ok" : "bad"}`}
              title={s.models.gemini ? s.models.gemini_model : s.models.groq ? s.models.groq_model : "No model key"}>
              {s.models.gemini || s.models.groq ? "AI on" : "No AI key"}
            </span>
          )}
        </div>
      </aside>
      {!menu && <button type="button" className="show-menu" aria-label="Show menu" title="Show menu" onClick={() => setMenu(true)}><Icon name="open" size={18} />{pending > 0 && <span className="badge">{pending}</span>}</button>}
      {tip && <div className="tip" role="tooltip" style={{ left: tip.x, top: tip.y }}>{tip.text}</div>}
      <main className={view === "chat" ? "full" : view === "stock" ? "bleed" : ""}>
        {err && <div className="banner bad">⚠️ {err}</div>}
        {!s ? <div className="card">⏳ Loading…</div> : (
          <>
            {view === "chat" && <Chat s={s} refresh={refresh} dark={dark} onTheme={() => setDark(!dark)} />}
            {view === "orders" && <Orders s={s} refresh={refresh} />}
            {view === "decide" && <Decisions s={s} refresh={refresh} />}
            {view === "stock" && <Stock s={s} refresh={refresh} />}
            {view === "khata" && <Khata s={s} />}
            {view === "details" && <Details s={s} refresh={refresh} />}
          </>
        )}
      </main>
      {toast && <div className="toast" role="status"><span className="big">{toast.icon}</span>{toast.text}</div>}
    </div>
  );
}
