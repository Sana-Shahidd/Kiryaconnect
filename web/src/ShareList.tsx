import { useState } from "react";
import { normPhone, PHONE_HELP } from "./phone";

/** Send the final list to any valid WhatsApp number. WhatsApp opens with the text ready; the person presses send. */
export function ShareList({ text, phone }: { text: string; phone: string }) {
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState(phone);
  const number = normPhone(to);
  // WhatsApp's link page can turn emoji into broken "?" boxes, so the shared copy has none
  const clean = text.replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu, "").replace(/^[ \t]+|[ \t]+$/gm, "").trim();
  const link = number ? `https://wa.me/${number.replace(/\D/g, "")}?text=${encodeURIComponent(clean)}` : undefined;

  if (!open) return <button type="button" className="wa-share" onClick={() => setOpen(true)}>🟢 Share on WhatsApp</button>;
  return (
    <div className="share">
      <label>WhatsApp number
        <input type="tel" dir="ltr" autoFocus value={to} onChange={(e) => setTo(e.target.value)} placeholder="03XX-XXXXXXX" />
      </label>
      {!number && <p className="bad-number">{PHONE_HELP}</p>}
      <div>
        {link ? <a className="btn green" href={link} target="_blank" rel="noopener noreferrer">Open WhatsApp</a>
          : <button type="button" className="btn green" disabled>Open WhatsApp</button>}
        <button type="button" className="btn ghost" onClick={() => setOpen(false)}>Close</button>
      </div>
    </div>
  );
}
