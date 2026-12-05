/** Same rule as norm_phone() in engine.py. Returns the standard form, or null if the number is not valid. */
export function normPhone(raw: string): string | null {
  let p = raw.replace(/[\s\-()]/g, "");
  if (p.startsWith("00")) p = "+" + p.slice(2);
  if (!/^\+?\d+$/.test(p)) return null;
  const plus = p.startsWith("+");
  let d = plus ? p.slice(1) : p;
  if (!plus && d.startsWith("03")) d = "92" + d.slice(1);
  if (d.startsWith("92")) return /^923\d{9}$/.test(d) ? `+92-${d.slice(2, 5)}-${d.slice(5)}` : null;
  return plus && /^[1-9]\d{7,14}$/.test(d) ? "+" + d : null;
}

export const PHONE_HELP = "Not a valid mobile number. Use 03XX-XXXXXXX or +92 3XX XXXXXXX (other countries: start with +).";
