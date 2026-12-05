import { useState } from "react";

/** On-screen keyboard, so any script can be typed without changing the computer's settings. */
const LAYOUTS = [
  { id: "en", name: "English", rtl: false, rows: ["q w e r t y u i o p", "a s d f g h j k l", "z x c v b n m"] },
  { id: "ur", name: "اردو", rtl: true, rows: ["ا آ ب پ ت ٹ ث ج چ ح خ", "د ڈ ذ ر ڑ ز ژ س ش ص ض", "ط ظ ع غ ف ق ک گ ل م ن", "ں و ؤ ہ ھ ء ئ ی ے"] },
  { id: "pa", name: "پنجابی", rtl: true, rows: ["ا آ ب پ ت ٹ ث ج چ ح خ", "د ڈ ذ ر ڑ ز ژ س ش ص ض", "ط ظ ع غ ف ق ک گ ل ࣇ م", "ن ݨ ں و ہ ھ ء ئ ی ے"] },
  { id: "sd", name: "سنڌي", rtl: true, rows: ["ا ب ٻ ڀ پ ت ٿ ٽ ٺ ث ج ڄ ڃ", "چ ڇ ح خ د ڌ ڏ ڊ ڍ ذ ر ڙ ز", "س ش ص ض ط ظ ع غ ف ڦ ق ڪ ک", "گ ڳ ڱ ل م ن ڻ و ه ھ ء ي ۽ ۾"] },
  { id: "ps", name: "پښتو", rtl: true, rows: ["ا آ ب پ ت ټ ث ج ځ چ څ ح خ", "د ډ ذ ر ړ ز ژ ږ س ش ښ ص ض", "ط ظ ع غ ف ق ک ګ ل م ن ڼ", "و ه ء ی ي ې ۍ ئ"] },
  { id: "ar", name: "العربية", rtl: true, rows: ["ض ص ث ق ف غ ع ه خ ح ج د", "ش س ي ب ل ا ت ن م ك ط", "ئ ء ؤ ر ى ة و ز ظ ذ أ إ آ"] },
  { id: "hi", name: "हिन्दी", rtl: false, rows: ["अ आ इ ई उ ऊ ए ऐ ओ औ", "क ख ग घ च छ ज झ ट ठ ड ढ ण", "त थ द ध न प फ ब भ म", "य र ल व श ष स ह", "ा ि ी ु ू े ै ो ौ ं ँ ् ़"] },
];
const COMMON = "1 2 3 4 5 6 7 8 9 0 + - : , . ?";

export function Keyboard({ onKey, onDelete }: { onKey: (k: string) => void; onDelete: () => void }) {
  const [lang, setLang] = useState("ur");
  const l = LAYOUTS.find((x) => x.id === lang)!;
  const key = (k: string, label = k, cls = "") => (
    <button type="button" key={label} className={cls} onMouseDown={(e) => e.preventDefault()} onClick={() => onKey(k)}>{label}</button>
  );
  return (
    <div className="kb">
      <div className="kb-langs">
        {LAYOUTS.map((x) => <button type="button" key={x.id} className={x.id === lang ? "on" : ""} onClick={() => setLang(x.id)}>{x.name}</button>)}
      </div>
      <div className="kb-row" dir="ltr">{COMMON.split(" ").map((k) => key(k))}</div>
      {l.rows.map((r, i) => <div className="kb-row" key={l.id + i} dir={l.rtl ? "rtl" : "ltr"}>{r.split(" ").map((k) => key(k))}</div>)}
      <div className="kb-row">
        {key(" ", "Space", "wide")}
        {key("\n", "↵ New line", "mid")}
        <button type="button" className="mid" onMouseDown={(e) => e.preventDefault()} onClick={onDelete}>⌫ Delete</button>
      </div>
    </div>
  );
}
