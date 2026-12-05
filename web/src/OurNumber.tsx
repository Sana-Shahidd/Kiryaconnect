import type { State } from "./api";

/** KiyaContact's own WhatsApp number: what customers save and message. */
export function OurNumber({ s }: { s: State }) {
  const w = s.whatsapp;
  if (!w?.number) return null;
  const link = `https://wa.me/${w.number.replace(/\D/g, "")}?text=${encodeURIComponent("Assalam o alaikum, mera order:")}`;
  return (
    <div className="our-number">
      <span>📞 Customers WhatsApp us on <b dir="ltr">{w.number}</b></span>
      {!w.connected && <small>Bot not connected yet. Messages to this number will not appear here.</small>}
      <div>
        <button type="button" onClick={() => navigator.clipboard?.writeText(link)}>📋 Copy customer link</button>
        <a href={link} target="_blank" rel="noopener noreferrer">Open</a>
      </div>
    </div>
  );
}
