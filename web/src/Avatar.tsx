import { Icon } from "./icons";

/** A customer's profile picture: the first letter of their name on a colour that stays the same for that name. */
export function Avatar({ name }: { name?: string }) {
  const letter = [...(name?.trim() ?? "")][0];
  if (!letter) return <span className="avatar"><Icon name="person" size={28} /></span>;
  const tone = [...name!].reduce((n, ch) => n + ch.charCodeAt(0), 0) % 5;
  return <span className={`avatar tone${tone}`} aria-hidden="true">{letter.toUpperCase()}</span>;
}
