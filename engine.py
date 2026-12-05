"""Shop brain: deterministic code for units, matching, stock, prices, credit, risk, edits and the owner queue.

The model (llm.py) only turns a message into JSON. Everything that touches money or stock is decided here.
State lives in out/state.json and is seeded from data/ (catalog.csv, customers.json, settings.json).
"""
import base64, copy, csv, datetime as dt, difflib, hashlib, io, json, os, pathlib, re, shutil, subprocess, tempfile, threading, time
import llm

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA, OUT = os.path.join(ROOT, "data"), os.path.join(ROOT, "out")
STATE_FILE, MEDIA = os.path.join(OUT, "state.json"), os.path.join(OUT, "media")
LOCK = threading.RLock()

YES = {"haan", "han", "haa", "ha", "ji", "jee", "yes", "y", "ok", "okay", "theek", "thik", "theek hai", "thik hai", "sahi",
       "done", "confirm", "kar dein", "kardo", "bhej dein", "haan ji", "ji haan", "g", "yes please", "same", "wohi", "ہاں", "جی", "ٹھیک"}
NO = {"nahi", "nai", "na", "no", "nope", "nahin", "mat", "cancel", "rehne dein", "نہیں"}
NUM_WORDS = {"aadha": 0.5, "adha": 0.5, "half": 0.5, "sawa": 1.25, "dedh": 1.5, "derh": 1.5, "deढ": 1.5, "dhai": 2.5,
             "dhaai": 2.5, "dhaee": 2.5, "ek": 1, "aik": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "three": 3, "char": 4,
             "chaar": 4, "four": 4, "panch": 5, "paanch": 5, "five": 5, "chay": 6, "chhe": 6, "six": 6, "saat": 7,
             "seven": 7, "aath": 8, "eight": 8, "nau": 9, "nine": 9, "das": 10, "ten": 10, "barah": 12, "twelve": 12,
             "darjan": 12, "dozen": 12, "پاؤ": 0.25, "ڈیڑھ": 1.5, "آدھا": 0.5, "ڈھائی": 2.5}
UNIT_WORDS = {"kg": "kg", "kilo": "kg", "kgs": "kg", "kilogram": "kg", "kilograms": "kg", "کلو": "kg",
              "g": "g", "gm": "g", "gram": "g", "grams": "g", "گرام": "g",
              "paao": "paao", "pao": "paao", "pav": "paao", "paav": "paao", "پاؤ": "paao",
              "dozen": "dozen", "darjan": "dozen", "darjen": "dozen", "darzan": "dozen", "dozens": "dozen", "درجن": "dozen",
              "anday": "piece", "anda": "piece", "ande": "piece", "egg": "piece", "eggs": "piece", "piece": "piece",
              "pieces": "piece", "pc": "piece", "pcs": "piece", "adad": "piece", "عدد": "piece",
              "pack": "pack", "packs": "pack", "packet": "pack", "packets": "pack", "dabba": "pack", "litre": "pack",
              "liter": "pack", "l": "pack", "ltr": "pack", "carton": "pack"}
STATUS = ["clarify", "new", "packed", "delivered"]
SHOW_LIST = {"list", "my list", "meri list", "show list", "show my list", "list dikhao", "list dikhayen", "list batao", "total",
             "kitna hua", "total kitna hua", "order dikhao", "لسٹ", "میری لسٹ"}
LIST_DONE = {"bas", "bus", "bas itna", "bas itna hi", "bas yehi", "bas yahi", "bas ho gaya", "itna hi", "aur kuch nahi", "no more",
             "that's all", "thats all", "that is all", "done", "final", "final list", "list final karein", "بس"}


# ---------------------------------------------------------------- state

def now():
    return time.time()


def today():
    return dt.date.today().isoformat()


def load_catalog_csv(text):
    rows = {}
    for r in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
        r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
        if not r.get("sku"):
            continue
        f = lambda k, d=0.0: float(r[k]) if r.get(k) not in (None, "") else d
        rows[r["sku"]] = {"sku": r["sku"], "name": r.get("name") or r["sku"], "name_ur": r.get("name_ur") or r.get("name"),
                          "aliases": [a.strip().lower() for a in re.split(r"[|;]", r.get("aliases", "")) if a.strip()],
                          "unit": (r.get("unit") or "kg").lower(), "price": f("price"), "bulk_min": f("bulk_min", 0),
                          "bulk_price": f("bulk_price", 0), "stock": f("stock"), "low_level": f("low_level", 0),
                          "household_max": f("household_max", 0), "piece_price": f("piece_price", 0)}
    if not rows:
        raise ValueError("No catalog rows found (need a header with sku,name,aliases,unit,price,stock).")
    return rows


def load_customers_json(text):
    out = {}
    for c in json.loads(text):
        phone = norm_phone(c["phone"])
        orders = []
        for o in c.get("orders", []):
            day = (dt.date.today() - dt.timedelta(days=int(o.get("days_ago", 0)))).isoformat() if "days_ago" in o else o.get("date", today())
            orders.append({"date": day, "lines": [{"sku": l["sku"], "qty": float(l["qty"])} for l in o.get("lines", [])]})
        out[phone] = {"phone": phone, "name": c.get("name", "Customer"), "type": c.get("type", "household"),
                      "credit_limit": float(c.get("credit_limit", 0)), "balance": float(c.get("balance", 0)),
                      "pays": c.get("pays", "cash"), "orders": orders, "new": False}
    return out


def seed():
    read = lambda n: open(os.path.join(DATA, n), encoding="utf-8").read()
    return {"catalog": load_catalog_csv(read("catalog.csv")), "customers": load_customers_json(read("customers.json")),
            "settings": json.loads(read("settings.json")), "orders": [], "sessions": {}, "chats": {}, "decisions": [],
            "trace": [], "learned": {"global": {}}, "ledger": [], "recent": [], "toasts": [],
            "seq": {"order": 0, "msg": 0, "decision": 0, "trace": 0}}


_state = None


def state():
    global _state
    if _state is None:
        if os.path.exists(STATE_FILE):
            _state = json.load(open(STATE_FILE, encoding="utf-8"))
        else:
            _state = seed()
            save()
    return _state


def save():
    os.makedirs(OUT, exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_state, f, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)


def reset():
    global _state
    with LOCK:
        _state = seed()
        save()
    return _state


def next_id(kind):
    s = state()
    s["seq"][kind] += 1
    return s["seq"][kind]


PHONE_HELP = "use 03XX-XXXXXXX or +92 3XX XXXXXXX (other countries: start with +)"


def norm_phone(p):
    """The number in one standard form. Raises ValueError if it cannot be a real mobile number."""
    s = re.sub(r"[\s\-()]", "", str(p or ""))
    s = re.sub(r"\d", lambda m: str(int(m.group())), s)  # Urdu / Arabic digits -> 0-9
    if s.startswith("00"):
        s = "+" + s[2:]
    if re.fullmatch(r"\+?[0-9]+", s):
        plus, d = s.startswith("+"), s.lstrip("+")
        if not plus and d.startswith("03"):
            d = "92" + d[1:]
        if d.startswith("92"):
            if re.fullmatch(r"923[0-9]{9}", d):
                return f"+92-{d[2:5]}-{d[5:]}"
        elif plus and re.fullmatch(r"[1-9][0-9]{7,14}", d):
            return "+" + d
    raise ValueError(f"'{p}' is not a valid mobile number: {PHONE_HELP}.")


def customer(phone):
    s = state()
    if phone not in s["customers"]:
        s["customers"][phone] = {"phone": phone, "name": "New customer " + phone[-4:], "type": "household", "credit_limit": 0,
                                 "balance": 0, "pays": "cash", "orders": [], "new": True}
    return s["customers"][phone]


# ---------------------------------------------------------------- chat helpers

def say(phone, text, options=None, **extra):
    s = state()
    msg = {"id": next_id("msg"), "from": "bot", "at": now(), "text": text, "options": options or [], **extra}
    s["chats"].setdefault(phone, []).append(msg)
    return msg


def toast(text, icon="🧠"):
    s = state()
    s["toasts"] = (s["toasts"] + [{"id": next_id("msg"), "at": now(), "text": text, "icon": icon}])[-8:]


def decision(kind, phone, title, detail, order_id=None, payload=None):
    s = state()
    d = {"id": next_id("decision"), "kind": kind, "phone": phone, "name": customer(phone)["name"], "order_id": order_id,
         "title": title, "detail": detail, "payload": payload or {}, "status": "pending", "at": now()}
    s["decisions"].append(d)
    return d


def rs(n):
    return f"Rs {n:,.0f}"


def fmt_qty(q):
    return f"{q:g}" if q == int(q) else f"{q:.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- units and matching

def to_number(word, number):
    """Quantity in code: 'dedh' -> 1.5, '2' -> 2. The model's own number is used only if the word is unknown."""
    w = (word or "").strip().lower()
    minus = re.match(r"(?:-|−|minus\s)\s*(\d+(?:\.\d+)?)", w)
    if minus:
        return -float(minus.group(1))
    if re.fullmatch(r"\d+(\.\d+)?", w):
        return float(w)
    parts = w.split()
    total, found = 1.0, False
    for p in parts:
        if re.fullmatch(r"\d+(\.\d+)?", p):
            total *= float(p); found = True
        elif p in NUM_WORDS and p not in ("darjan", "dozen"):
            total *= NUM_WORDS[p]; found = True
    if found:
        return total
    if w in ("paao", "pao", "پاؤ"):
        return 1.0  # "paao cheeni": one paao (the unit is paao)
    try:
        return float(number) if number not in (None, "") else None
    except (TypeError, ValueError):
        return None


def unit_of(raw_unit, quantity_word):
    u = (raw_unit or "").strip().lower()
    if any(UNIT_WORDS.get(w) == "paao" for w in (quantity_word or "").lower().split()):
        return "paao"  # "paao cheeni" is 250 g, even if the model also wrote g or kg beside it
    if u in UNIT_WORDS:
        return UNIT_WORDS[u]
    for w in (quantity_word or "").lower().split():  # "dedh paao", "dedh darjan" said without a unit field
        if w in UNIT_WORDS and w not in ("l",):
            return UNIT_WORDS[w]
    return None


def convert(qty, unit, item):
    """Return (qty in the item's own unit, needs_unit_question, note)."""
    target = item["unit"]
    if qty is None:
        return None, False, ""
    if target == "kg":
        if unit == "g":
            return qty / 1000, False, f"{fmt_qty(qty)} g = {fmt_qty(qty / 1000)} kg"
        if unit == "paao":
            return qty * 0.25, False, f"{fmt_qty(qty)} paao = {fmt_qty(qty * 250)} g"
        return qty, False, ""
    if target == "pack" and unit == "dozen":
        return qty * 12, False, f"{fmt_qty(qty)} darjan = {fmt_qty(qty * 12)} pack"
    if target == "dozen":
        if unit == "dozen":
            return qty, False, f"{fmt_qty(qty)} darjan = {fmt_qty(qty * 12)} anday" if qty != int(qty) else ""
        if unit == "piece":
            return qty / 12, False, f"{fmt_qty(qty)} anday = {fmt_qty(qty / 12)} darjan"
        return qty, qty < 12, ""  # "2 anday" vs "2 dozen anday": ask
    return qty, False, ""


MIN_KG = 0.05  # nothing is weighed out below 50 g
UNITS_FOR = {"kg": (None, "kg", "g", "paao"), "dozen": (None, "dozen", "piece"), "pack": (None, "pack", "piece", "dozen")}


def qty_problem(qty, unit, item):
    """Why a said quantity cannot be sold, or None if it is fine. Checked in code, never left to the model."""
    if qty is None:
        return None
    if qty <= 0:
        return "miqdaar zero ya minus nahi ho sakti (quantity cannot be zero or minus)"
    if item["unit"] in UNITS_FOR and unit not in UNITS_FOR[item["unit"]]:
        return f"yeh cheez {item['unit']} mein milti hai (this item is sold by {item['unit']})"
    sold = convert(qty, unit, item)[0]
    if item["unit"] == "kg" and sold < MIN_KG:
        return "bohat kam wazan hai, kam az kam 50 g (too little, at least 50 g)"
    if item["unit"] == "pack" and abs(sold - round(sold)) > 1e-6:
        return "pack poora hota hai, adha pack nahi (packs must be whole numbers)"
    if item["unit"] == "dozen" and abs(sold * 12 - round(sold * 12)) > 1e-6:
        return "anday poore hote hain (eggs must be whole)"
    return None


def candidates(word, brand, phone):
    """SKUs that the word (and brand) could mean. Learned owner corrections come first."""
    s = state()
    cat = s["catalog"]
    w, b = (word or "").strip().lower(), (brand or "").strip().lower()
    for scope in (phone, "global"):
        sku = s["learned"].get(scope, {}).get(w)
        if sku and sku in cat:
            return [sku], "learned"
    if b:
        hit = [k for k, it in cat.items() if b in it["name"].lower() or b in it["aliases"]]
        if hit:
            return hit, "brand"
    hits = [k for k, it in cat.items() if w and (w in it["aliases"] or w == it["sku"].lower() or w in it["name"].lower())]
    if not hits and len(w.split()) > 1:  # "sella chawal": every word must describe the same item
        hits = [k for k, it in cat.items()
                if all(t in it["aliases"] or t in re.findall(r"\w+", it["name"].lower()) for t in w.split())]
    if not hits and w:
        names = {a: k for k, it in cat.items() for a in it["aliases"] + [it["name"].lower()]}
        close = difflib.get_close_matches(w, list(names), n=3, cutoff=0.72)
        hits = list(dict.fromkeys(names[c] for c in close))
        if hits:
            return hits, "fuzzy"
    return hits, "alias"


def history_counts(phone):
    counts = {}
    for o in customer(phone)["orders"]:
        for l in o["lines"]:
            counts[l["sku"]] = counts.get(l["sku"], 0) + 1
    return counts


def last_order(phone):
    orders = customer(phone)["orders"]
    return orders[-1] if orders else None


def unit_price(item, qty):
    if item["bulk_min"] and qty >= item["bulk_min"] and item["bulk_price"]:
        return item["bulk_price"], True
    return item["price"], False


def line_total(line):
    item = state()["catalog"][line["sku"]]
    p, bulk = unit_price(item, line["qty"])
    line["unit_price"], line["bulk"] = p, bulk
    line["total"] = round(line["qty"] * p)
    return line["total"]


def label(line):
    it = state()["catalog"].get(line.get("sku") or "", {})
    return f"{fmt_qty(line['qty'])} {it.get('unit', '')} {it.get('name', line.get('raw', ''))}".strip() if line.get("qty") is not None else line.get("raw", "")


# ---------------------------------------------------------------- order building

def new_order(phone, payment):
    o = {"id": next_id("order"), "phone": phone, "name": customer(phone)["name"], "status": "clarify", "lines": [],
         "version": 0, "payment": payment, "delivery": "today", "created": now(), "total": 0, "versions": [],
         "waiting_owner": False, "credit_ok": False, "flags": [], "confirmed": False}
    state()["orders"].append(o)
    state()["sessions"][phone] = o["id"]
    return o


def order_by_id(oid):
    return next((o for o in state()["orders"] if o["id"] == oid), None)


def add_lines(order, items, phone, flags):
    """Turn extracted items into order lines. Questions are worked out later, one at a time, by next_question()."""
    cat = state()["catalog"]
    for it in items:
        word = (it.get("item") or "").strip()
        if it.get("same_as_last") and not word:  # "the usual": whole last order, confirmed once
            last = last_order(phone)
            if not last:
                flags.append("no previous order for 'the usual'")
                continue
            for l in last["lines"]:
                order["lines"].append(base_line(l["sku"], l["sku"], l["qty"], last_ask=True, whole=True))
            continue
        qty = to_number(it.get("quantity_word"), it.get("quantity"))
        unit = unit_of(it.get("unit"), it.get("quantity_word"))
        if unit == "piece" and (it.get("unit") or "").strip().lower() in {"anday", "anda", "ande", "egg", "eggs", word.lower()}:
            unit = None  # "2 anday": the unit is just the item's name, so 2 eggs or 2 dozen is still open
        skus, how = candidates(word, it.get("brand"), phone)
        line = base_line(word, None, None)
        line.update({"said": " ".join(str(x) for x in (it.get("quantity_word") or "", it.get("unit") or "", word) if x).strip(),
                     "confidence": it.get("confidence"), "match": how, "options": skus, "box": it.get("box")})
        if not skus:
            line["unknown"] = True
            flags.append(f"unknown item '{word}'")
        if it.get("same_as_last"):
            last = last_order(phone)
            prev = next((l for l in (last or {"lines": []})["lines"] if l["sku"] in skus), None)
            if prev:
                line["sku"], line["options"], line["last_ask"], line["match"] = prev["sku"], [prev["sku"]], True, "last order"
                if qty is None:
                    qty, unit = prev["qty"], cat[prev["sku"]]["unit"]
        if not line["sku"] and len(skus) == 1:
            line["sku"] = skus[0]
        elif not line["sku"] and len(skus) > 1:
            counts = history_counts(phone)
            ranked = sorted(skus, key=lambda k: -counts.get(k, 0))
            line["options"] = ranked
            prices = {cat[k]["price"] for k in skus}
            if counts.get(ranked[0]):
                line["sku"], line["match"] = ranked[0], "history"
            elif len(prices) == 1:
                line["sku"], line["match"] = ranked[0], "same price"
        if qty is None:
            qty = 1
            flags.append(f"no quantity for '{word}', assumed 1 and asked")
            line["qty_ask"] = True
        line["qty_said"], line["unit_said"] = qty, unit
        if line["sku"]:
            settle_qty(line, phone)
        order["lines"].append(line)


def base_line(raw, sku, qty, last_ask=False, whole=False):
    return {"raw": raw, "said": raw, "sku": sku, "options": [sku] if sku else [], "qty": qty, "unit_ask": False,
            "sanity": None, "last_ask": last_ask, "whole_last": whole, "stock_ok": False, "sub": None, "removed": False,
            "change": None, "prev_qty": None, "note": "", "confidence": None, "match": "last order" if sku else "",
            "box": None, "qty_ask": False}


def settle_qty(line, phone):
    """Convert the said quantity into the item's unit and run the household sanity check."""
    item = state()["catalog"][line["sku"]]
    said = line.get("qty_said", line["qty"])
    line["sanity"], line["bad"] = None, qty_problem(said, line.get("unit_said"), item)
    if line["bad"]:  # kept at 0 so it is never billed until the customer gives a valid number
        line.update({"qty": 0, "unit_ask": False, "qty_ask": False, "note": ""})
        return
    qty, ask, note = convert(said, line.get("unit_said"), item)
    line["qty"], line["note"] = qty, note
    line["unit_ask"] = ask and item["unit"] == "dozen" and line.get("unit_said") is None
    c = customer(phone)
    if c["type"] == "household" and item["household_max"] and qty and qty > item["household_max"] and not line.get("sanity_ok"):
        guess = qty / 100 if qty >= 100 else qty / 10
        line["sanity"] = round(guess, 2) if item["unit"] == "kg" else max(1, round(guess))


def find_sub(sku, qty):
    cat = state()["catalog"]
    item = cat[sku]
    group = item["aliases"][0] if item["aliases"] else ""
    subs = [k for k, it in cat.items() if k != sku and group and group in it["aliases"] and it["stock"] >= qty]
    return sorted(subs, key=lambda k: abs(cat[k]["price"] - item["price"]))[0] if subs else None


def yes_no():
    return [{"label": "✅ Haan / Yes", "value": "haan"}, {"label": "❌ Nahi / No", "value": "nahi"}]


def next_question(order):
    """The first open question on the order, or None when everything is settled. One question at a time."""
    cat = state()["catalog"]
    for i, l in enumerate(order["lines"]):
        if l["removed"]:
            continue
        if l.get("unknown"):
            return {"type": "unknown", "line": i, "text": f"Maaf kijiye, '{l['raw']}' hamare paas nahi hai / we don't stock this. "
                    "Isay hata dein? (Remove it?)", "options": yes_no()}
        if not l["sku"]:
            opts = [{"label": f"{n + 1}. {cat[k]['name']} — {rs(cat[k]['price'])}/{cat[k]['unit']}", "value": str(n + 1)}
                    for n, k in enumerate(l["options"])]
            return {"type": "choose", "line": i, "text": f"'{l['raw']}' kaun sa chahiye? Qeemat mukhtalif hai. (Which one? Prices differ.)",
                    "options": opts}
        it = cat[l["sku"]]
        if l.get("bad"):
            return {"type": "badqty", "line": i, "text": f"'{l['said']}' sahi miqdaar nahi: {l['bad']}. {it['name']} kitna chahiye? "
                    f"(That number is not valid. How much, in {it['unit']}?)",
                    "options": [{"label": f"{n} {it['unit']}", "value": f"{n} {it['unit']}"} for n in (1, 2, 5)]
                    + [{"label": "❌ Hata dein / Remove", "value": "nahi"}]}
        if l["unit_ask"]:
            q = fmt_qty(l["qty"])
            return {"type": "unit", "line": i, "text": f"{q} anday ya {q} darjan anday? ({q} eggs or {q} dozen?)",
                    "options": [{"label": f"🥚 {q} anday ({q} eggs)", "value": "anday"},
                                {"label": f"📦 {q} darjan ({fmt_qty(l['qty'] * 12)} eggs)", "value": "darjan"}]}
        if l["sanity"] is not None:
            return {"type": "sanity", "line": i, "text": f"Yeh {fmt_qty(l['qty'])} {it['unit']} {it['name']} hai. Kya aap ka matlab "
                    f"{fmt_qty(l['sanity'])} {it['unit']} tha? (That is {fmt_qty(l['qty'])} {it['unit']}, did you mean {fmt_qty(l['sanity'])} {it['unit']}?)",
                    "options": [{"label": f"✅ {fmt_qty(l['sanity'])} {it['unit']}", "value": fmt_qty(l["sanity"])},
                                {"label": f"⚠️ {fmt_qty(l['qty'])} {it['unit']} hi chahiye", "value": fmt_qty(l["qty"])}]}
        if l["qty_ask"]:
            return {"type": "qty", "line": i, "text": f"{it['name']} kitna chahiye? (How much, in {it['unit']}?)",
                    "options": [{"label": f"{q} {it['unit']}", "value": str(q)} for q in (1, 2, 5)]}
        if it["stock"] < l["qty"] and not l["stock_ok"]:
            sub = find_sub(l["sku"], l["qty"])
            last = "Pichli baar aap ne " + it["name"] + " liya tha. " if l["last_ask"] else ""
            if sub:
                s_it = cat[sub]
                diff = s_it["price"] - it["price"]
                word = f"Rs {abs(diff):,.0f} sasta (cheaper)" if diff < 0 else (f"Rs {diff:,.0f} mehnga (dearer)" if diff > 0 else "same price")
                l["sub"] = sub
                return {"type": "sub", "line": i, "text": f"{last}{it['name']} stock mein nahi hai (out of stock). {s_it['name']} "
                        f"{word} hai — {rs(s_it['price'])}/{s_it['unit']}. {fmt_qty(l['qty'])} {s_it['unit']} bhej dein? OK?",
                        "options": [{"label": f"✅ {s_it['name']}", "value": "haan"}, {"label": "❌ Hata dein / Remove", "value": "nahi"}]}
            if it["stock"] > 0:
                return {"type": "partial", "line": i, "text": f"{it['name']} sirf {fmt_qty(it['stock'])} {it['unit']} hai (only this much). "
                        "Itna bhej dein?", "options": yes_no()}
            return {"type": "unknown", "line": i, "text": f"{it['name']} khatam hai aur koi mutabadil nahi (out of stock, no substitute). "
                    "Isay hata dein?", "options": yes_no()}
        old = order["lines"][l["merge"]] if l.get("merge") is not None else None
        if old and not old["removed"] and old["sku"] == l["sku"]:
            u, total = it["unit"], fmt_qty(old["qty"] + l["qty"])
            return {"type": "merge", "line": i, "text": f"{it['name']} pehle se list mein {fmt_qty(old['qty'])} {u} hai, ab aap ne "
                    f"{fmt_qty(l['qty'])} {u} kaha. Dono jama karein (total {total} {u}) ya sirf {fmt_qty(l['qty'])} {u}? "
                    "(Already on your list: add both, or only the new amount?)",
                    "options": [{"label": f"➕ Total {total} {u}", "value": "jama"},
                                {"label": f"🔁 Sirf {fmt_qty(l['qty'])} {u}", "value": "sirf"}]}
        if l["last_ask"]:
            if l.get("whole_last"):
                idx = [j for j, x in enumerate(order["lines"]) if x.get("whole_last") and x["last_ask"]]
                summary = ", ".join(label(order["lines"][j]) for j in idx)
                return {"type": "last_all", "line": i, "text": f"Pichli baar (last time): {summary}. Wohi? (Same?)", "options": yes_no()}
            return {"type": "last", "line": i, "text": f"Pichli baar aap ne {label(l)} liya tha. Wohi? (Same as last time?)",
                    "options": yes_no()}
    live = [l for l in order["lines"] if not l["removed"]]
    if not live:
        return {"type": "empty", "line": None, "text": "Order mein koi cheez nahi bachi. Kya chahiye? (Nothing left in the order.)", "options": []}
    return None


def recalc(order):
    order["total"] = sum(line_total(l) for l in order["lines"] if not l["removed"] and l["sku"] and l["qty"] is not None)
    return order["total"]


def advance(order, trace=None):
    """Ask the next question, or the credit check, or the final confirmation."""
    phone = order["phone"]
    if order["waiting_owner"]:
        return say(phone, "Aap ka udhaar order owner ki manzoori ke liye bheja gaya hai. Thori der mein batate hain. "
                   "(Your credit order is waiting for the owner's approval.)", order_id=order["id"])
    recalc(order)
    q = next_question(order)
    if q:
        order["status"], order["question"] = "clarify", q
        if q["type"] == "empty":
            order["status"] = "cancelled"
            state()["sessions"].pop(phone, None)
        return say(phone, q["text"], q["options"], order_id=order["id"])
    total = recalc(order)
    c = customer(phone)
    s = state()["settings"]
    if order["payment"] == "credit" and not order["credit_ok"]:
        risky = (c["new"] and total > s["new_number_credit_max"]) or (c["balance"] + total > c["credit_limit"])
        if risky:
            why = (f"New number asks {rs(total)} on credit (new-number limit {rs(s['new_number_credit_max'])})" if c["new"]
                   else f"Credit would reach {rs(c['balance'] + total)} (limit {rs(c['credit_limit'])})")
            if trace is not None:
                trace["flags"].append("credit risk: " + why)
            if not order["waiting_owner"]:
                decision("credit", phone, f"Udhaar approval — {rs(total)}", why, order["id"])
            order["waiting_owner"], order["status"], order["question"] = True, "clarify", {"type": "owner", "text": why}
            return say(phone, f"Aap ka {rs(total)} ka udhaar order owner ki manzoori ke liye bheja gaya hai. Thori der mein batate hain. "
                       "(Your credit order is waiting for the owner's approval.)", order_id=order["id"])
    order["question"] = {"type": "final"}
    lines = "\n".join(f"• {label(l)} — {rs(l['total'])}" + (" (bulk rate)" if l["bulk"] else "") for l in order["lines"] if not l["removed"])
    pay = "Khata / udhaar" if order["payment"] == "credit" else "Cash"
    return say(phone, f"Aap ka order (your order):\n{lines}\nKul (total): {rs(total)} · {pay} · delivery {order['delivery']}\nConfirm karein?",
               [{"label": "✅ Confirm", "value": "haan"}, {"label": "✏️ Change", "value": "nahi"}], order_id=order["id"])


def keep_minus(data, said):
    """Models tend to drop a minus sign ('-2 kg' read as 2). Put it back from the message itself."""
    for x in (data.get("items") or []) + (data.get("edits") or []):
        q = str(x.get("quantity_word") or x.get("quantity") or "").strip()
        if not re.fullmatch(r"\d+(\.\d+)?", q):
            continue
        n = re.escape(q) + r"(?!\.?\d)"
        minus = re.findall(r"(?<![\w\-−])[-−]" + n, said)
        item = re.escape(str(x.get("item") or ""))
        beside = item and re.search(r"(?<![\w\-−])[-−]" + n + r"\s*(?:[^\W\d]+\s+)?" + item, said, re.I)
        if beside or (minus and len(minus) == len(re.findall(r"(?<![\d.])" + n, said))):  # minus beside this item, or on every mention
            x["quantity_word"] = "-" + q


def reply_qty(a):
    """A reply that is only a quantity ('2', '500g', 'dedh kg', '-1') -> (number, unit). Anything else -> (None, None)."""
    words = re.sub(r"(\d)(?=[^\d\s.])", r"\1 ", a).split()
    unit = UNIT_WORDS[words.pop()] if len(words) > 1 and words[-1] in UNIT_WORDS else None
    if not words or not all(re.fullmatch(r"-?\d+(\.\d+)?", w) or w in NUM_WORDS for w in words):
        return None, None
    return to_number(" ".join(words), None), unit


def list_text(order):
    """The running list: everything the customer has said so far. Items with an open question are marked."""
    recalc(order)
    rows = []
    for l in order["lines"]:
        if l["removed"]:
            continue
        open_q = (not l["sku"] or not l["qty"] or l.get("bad") or l["unit_ask"] or l["sanity"] is not None or l["qty_ask"]
                  or l.get("merge") is not None)
        rows.append("• " + re.sub(r"\b(\w+) \1\b", r"\1", l["said"] or l["raw"]) + " ❓" if open_q else f"• {label(l)} — {rs(l['total'])}")
    total = sum(l.get("total", 0) for l in order["lines"] if not l["removed"] and l["sku"] and l["qty"])
    return "📝 Ab tak ki list (your list so far):\n" + "\n".join(rows) + f"\nAndazan total (so far): {rs(total)}"


def list_command(phone, order, a, trace):
    """'list' shows what is noted, 'bas' closes the list. Handled in code. Returns True if the message was one of these."""
    if a not in SHOW_LIST and a not in LIST_DONE:
        return False
    if order and a == "done" and (order.get("question") or {}).get("type") == "final":
        return False  # "done" to "Confirm?" means confirm
    trace["steps"].append({"step": "list", "detail": "customer asked for the list" if a in SHOW_LIST else "customer closed the list"})
    if order:
        if (order.get("question") or {}).get("type") != "final":
            say(phone, list_text(order), order_id=order["id"])
        advance(order, trace)  # the next open question, or the final list with "Confirm?"
    else:
        last = next((o for o in reversed(state()["orders"]) if o["phone"] == phone and o["confirmed"] and o["status"] != "delivered"), None)
        say(phone, whatsapp_text(last) if last else "Abhi list khali hai. Cheezein likhein, jaise '2 kg cheeni'. (Your list is empty.)",
            **({"order_id": last["id"]} if last else {}))
    return True


def apply_answer(order, ans, trace):
    """Handle a reply to the open question. Returns True if the reply was understood as an answer."""
    q = order.get("question") or {}
    a = ans.strip().lower().strip("!.? ")
    is_yes, is_no = a in YES or a.startswith(("haan", "ji ", "yes", "theek", "ok")), a in NO or a.startswith(("nahi", "no ", "nahin"))
    num = re.fullmatch(r"-?\d+(\.\d+)?", a)
    t = q.get("type")
    if t is None or any(x.get("quantity_word") for x in rule_parse(a)["items"]):  # "ok 2 kg cheeni": read it, don't lose it
        return False
    if t == "final":
        if is_yes:
            confirm(order)
            return True
        if is_no:
            order["question"] = {"type": "change"}
            say(order["phone"], "Kya tabdeeli karni hai? Likh dein, jaise 'chawal 5 kg kar dein' ya 'anday hata dein'. (What should change?)")
            return True
        return False
    if t == "owner":
        say(order["phone"], "Owner abhi dekh rahe hain, thora intezar karein. (The owner is checking.)")
        return True
    line = order["lines"][q["line"]] if q.get("line") is not None else None
    cat = state()["catalog"]
    trace["steps"].append({"step": "answer", "detail": f"'{ans}' answers question '{t}'"})
    if t in ("unknown", "partial"):
        if is_yes and t == "unknown":
            line["removed"] = True
        elif is_yes:
            line["qty"], line["stock_ok"] = cat[line["sku"]]["stock"], True
        elif is_no and t == "partial":
            line["removed"] = True
        elif is_no:
            say(order["phone"], "Theek hai, aap kisi aur cheez ka naam likh dein. (Tell us another item.)")
            line["removed"] = True
        else:
            return False
    elif t == "choose":
        pick = None
        if num and 1 <= int(float(a)) <= len(line["options"]):
            pick = line["options"][int(float(a)) - 1]
        else:
            pick = next((k for k in line["options"] if a and (a in cat[k]["name"].lower() or a in cat[k]["aliases"])), None)
        if not pick:
            return False
        line["sku"], line["match"] = pick, "customer chose"
        settle_qty(line, order["phone"])
    elif t == "merge":
        old = order["lines"][line["merge"]]
        if is_yes or a.startswith(("jama", "add", "total", "dono", "both")):
            line["qty"] += old["qty"]
        elif not (a.startswith(("sirf", "only", "new", "naya")) or is_no):
            return False
        old["removed"], old["hidden"] = True, True
        line["merge"], line["stock_ok"] = None, False
    elif t == "badqty":
        qty, unit = reply_qty(a)
        if qty is not None:
            line.update({"qty_said": qty, "unit_said": unit, "sanity_ok": False, "stock_ok": False,
                         "said": f"{ans.strip()} {line['raw']}"})
            settle_qty(line, order["phone"])
        elif is_no or a.startswith(("remove", "hata")):
            line["removed"], line["bad"] = True, None
        else:
            return False
    elif t == "unit":
        if a == "1" or a.startswith(("anda", "ande", "egg", "piece")):
            line["qty"], line["note"] = line["qty"] / 12, f"{fmt_qty(line['qty'])} anday = {fmt_qty(line['qty'] / 12)} darjan"
        elif a == "2" or a.startswith(("darjan", "dozen")):
            pass
        else:
            return False
        line["unit_ask"] = False
        bad = qty_problem(line["qty"], "dozen", cat[line["sku"]])
        if bad:
            line["bad"], line["qty"] = bad, 0
    elif t == "sanity":
        if num:
            bad = qty_problem(float(a), None, cat[line["sku"]])
            line["bad"], line["qty"] = bad, 0 if bad else float(a)
        elif is_yes:
            line["qty"] = line["sanity"]
        elif is_no:
            pass
        else:
            return False
        line["sanity"], line["sanity_ok"] = None, True
        trace["flags"].append(f"quantity confirmed by customer: {fmt_qty(line['qty'])}")
    elif t == "qty":
        if not num:
            return False
        line["qty_said"], line["qty_ask"] = float(a), False
        settle_qty(line, order["phone"])
    elif t == "sub":
        if is_yes:
            old = cat[line["sku"]]["name"]
            line["sku"], line["stock_ok"], line["last_ask"], line["note"] = line["sub"], False, False, f"substitute for {old}"
        elif is_no:
            line["removed"] = True
        else:
            return False
    elif t in ("last", "last_all"):
        targets = [x for x in order["lines"] if x.get("whole_last") and x["last_ask"]] if t == "last_all" else [line]
        if is_yes:
            for x in targets:
                x["last_ask"] = False
        elif is_no:
            for x in targets:
                if t == "last_all":
                    x["removed"] = True
                else:
                    x["last_ask"] = False
                    opts, _ = candidates(x["raw"], None, order["phone"])
                    if len(opts) > 1:
                        x["sku"], x["options"] = None, opts
            if t == "last_all":
                say(order["phone"], "Theek hai. Kya chahiye? Likh dein ya voice note bhej dein. (Tell us what you need.)")
        else:
            return False
    else:
        return False
    advance(order, trace)
    return True


def confirm(order):
    s = state()
    c = customer(order["phone"])
    total = recalc(order)
    for l in order["lines"]:
        if not l["removed"]:
            s["catalog"][l["sku"]]["stock"] -= l["qty"]
    order.update({"status": "new", "confirmed": True, "version": 1, "question": None, "confirmed_at": now()})
    order["versions"] = [snapshot(order, "Order confirmed")]
    if order["payment"] == "credit":
        c["balance"] += total
    ledger(order, "sale", total)
    c["orders"].append({"date": today(), "lines": [{"sku": l["sku"], "qty": l["qty"]} for l in order["lines"] if not l["removed"]]})
    s["sessions"].pop(order["phone"], None)
    say(order["phone"], whatsapp_text(order), order_id=order["id"], kind="invoice")


def snapshot(order, note):
    return {"v": order["version"], "at": now(), "note": note, "total": order["total"],
            "lines": [{k: l.get(k) for k in ("sku", "qty", "total", "removed", "change", "prev_qty")} for l in order["lines"]],
            "delivery": order["delivery"]}


def ledger(order, kind, amount):
    c = customer(order["phone"])
    state()["ledger"].append({"at": now(), "date": today(), "phone": order["phone"], "name": c["name"], "order_id": order["id"],
                              "kind": kind, "amount": amount, "payment": order["payment"], "balance_after": c["balance"]})


def whatsapp_text(order):
    st = state()["settings"]
    marks = {"changed": "✏️ ", "added": "➕ ", "removed": "❌ "}
    rows = []
    for l in order["lines"]:
        if l["removed"] and l["change"] != "removed":
            continue
        it = state()["catalog"][l["sku"]]
        txt = f"{marks.get(l['change'] or '', '')}{fmt_qty(l['qty'])} {it['unit']} {it['name']} — {rs(l.get('total', 0))}"
        if l["change"] == "removed":
            txt = f"❌ ~{it['name']}~ (removed)"
        elif l["change"] == "changed" and l.get("prev_qty") is not None:
            txt += f" (was {fmt_qty(l['prev_qty'])})"
        rows.append(txt)
    v = f" v{order['version']}" if order["version"] > 1 else ""
    pay = "Khata (credit)" if order["payment"] == "credit" else "Cash on delivery"
    was = order.get("delivery_prev")
    deliv = f"✏️ Delivery: {order['delivery']} (was {was})" if was else f"Delivery: {order['delivery']}"
    return (f"✅ *{st['shop_name']}* — Order #{order['id']}{v}\n" + "\n".join(rows) +
            f"\n*Total: {rs(order['total'])}* · {pay}\n{deliv}\nShukriya! 🙏")


# ---------------------------------------------------------------- edits after confirmation

def find_line(order, word, phone):
    skus, _ = candidates(word, None, phone)
    for l in order["lines"]:
        if not l["removed"] and (l["sku"] in skus or (word and word.lower() in (l["raw"] or "").lower())):
            return l
    return None


def too_big(qty, sku, phone):
    item = state()["catalog"][sku]
    return customer(phone)["type"] == "household" and bool(item["household_max"]) and qty > item["household_max"]


def unclear_items(order, e):
    """SKUs to choose between when a change could mean more than one thing and the prices differ, else None."""
    cat = state()["catalog"]
    act = (e.get("action") or "").lower()
    word = e.get("item")
    if act not in ("remove", "set_qty", "add") or not word:
        return None
    skus, _ = candidates(word, e.get("brand"), order["phone"])
    on_order = list(dict.fromkeys(l["sku"] for l in order["lines"] if not l["removed"] and l["sku"] in skus))
    if len(on_order) > 1:
        return on_order
    if act == "add" and not on_order and len(skus) > 1 and len({cat[k]["price"] for k in skus}) > 1:
        counts = history_counts(order["phone"])
        if not any(counts.get(k) for k in skus):
            return skus
    return None


def ask_which(order, e, skus, trace):
    """One question about one unclear change. The change waits until the customer picks."""
    cat = state()["catalog"]
    phone = order["phone"]
    state().setdefault("pending_edit", {})[phone] = {"order_id": order["id"], "edit": e, "options": skus}
    trace["flags"].append(f"unclear change '{describe_edit(e)}': asking which item")
    opts = [{"label": f"{n + 1}. {cat[k]['name']} — {rs(cat[k]['price'])}/{cat[k]['unit']}", "value": str(n + 1)}
            for n, k in enumerate(skus)]
    say(phone, f"'{e.get('item')}' kaun sa? ({describe_edit(e)}: which one?)", opts, order_id=order["id"])


def answer_which(phone, text, trace):
    """The reply to ask_which. Returns True when it was an answer."""
    pend = state().setdefault("pending_edit", {}).get(phone)
    if not pend:
        return False
    a = text.strip().lower().strip("!.?۔ ")
    order = order_by_id(pend["order_id"])
    if len(a.split()) > 5 or not order:
        state()["pending_edit"].pop(phone)
        return False
    options = pend["options"]
    if a.isdigit() and 1 <= int(a) <= len(options):
        sku = options[int(a) - 1]
    else:
        named, _ = candidates(a, None, phone)
        match = [k for k in options if k in named or a == state()["catalog"][k]["name"].lower()]
        if len(match) != 1:
            return False
        sku = match[0]
    state()["pending_edit"].pop(phone)
    edit = {**pend["edit"], "item": sku.lower(), "brand": None}
    (apply_edits if order["confirmed"] else edit_draft)(order, [edit], trace)
    return True


def apply_edits(order, edits, trace, force=False):
    """Change only the affected lines, adjust stock and credit, and send a highlighted v2. Packed orders go to the owner."""
    phone = order["phone"]
    if order["status"] in ("packed", "delivered") and not force:
        said = "; ".join(describe_edit(e) for e in edits)
        trace["flags"].append(f"edit on {order['status']} order blocked, owner warned")
        decision("edit_packed", phone, f"Order #{order['id']} already {order['status']} — customer wants a change",
                 said, order["id"], {"edits": edits})
        return say(phone, f"Aap ka order #{order['id']} pack ho chuka hai. Tabdeeli ({said}) owner ko bhej di hai, woh confirm karenge. "
                   "(Your order is already packed; the owner will confirm the change.)", order_id=order["id"])
    cat = state()["catalog"]
    for l in order["lines"]:
        l["change"], l["prev_qty"] = None, None
        if l["removed"]:
            l["hidden"] = True
    old_total, done, problems, large, unclear = order["total"], [], [], [], []
    order["delivery_prev"] = None
    for e in edits:
        act = (e.get("action") or "").lower()
        if act == "delivery" or (e.get("delivery") and act not in ("remove", "set_qty", "add")):
            new_day = e.get("delivery") or "tomorrow"
            if new_day != order["delivery"]:
                order["delivery_prev"] = order["delivery"]
            order["delivery"] = new_day
            done.append(f"delivery → {order['delivery']}")
            continue
        options = unclear_items(order, e)
        if options:
            unclear.append((e, options))
            continue
        line = find_line(order, e.get("item"), phone)
        if act == "remove":
            if not line:
                problems.append(f"'{e.get('item')}' is not in the order"); continue
            cat[line["sku"]]["stock"] += line["qty"]
            line.update({"removed": True, "change": "removed", "prev_qty": line["qty"], "hidden": False})
            done.append(f"removed {cat[line['sku']]['name']}")
        elif act in ("set_qty", "add"):
            qty = to_number(e.get("quantity_word"), e.get("quantity"))
            unit = unit_of(e.get("unit"), e.get("quantity_word"))
            if line and qty is not None:
                bad = qty_problem(qty, unit, cat[line["sku"]])
                if bad:
                    problems.append(f"{cat[line['sku']]['name']}: {bad}"); continue
                new_q, _, _ = convert(qty, unit, cat[line["sku"]])
                if not force and too_big(new_q, line["sku"], phone):
                    large.append((e, f"{fmt_qty(new_q)} {cat[line['sku']]['unit']} {cat[line['sku']]['name']}")); continue
                delta = new_q - line["qty"]
                if delta > cat[line["sku"]]["stock"]:
                    problems.append(f"only {fmt_qty(cat[line['sku']]['stock'])} {cat[line['sku']]['unit']} more {cat[line['sku']]['name']} in stock")
                    continue
                cat[line["sku"]]["stock"] -= delta
                line.update({"prev_qty": line["qty"], "qty": new_q, "change": "changed"})
                done.append(f"{cat[line['sku']]['name']} {fmt_qty(line['prev_qty'])} → {fmt_qty(new_q)}")
            elif not line and act == "add" and qty is not None:
                skus, _ = candidates(e.get("item"), None, phone)
                if not skus:
                    problems.append(f"'{e.get('item')}' is not in our catalog"); continue
                counts = history_counts(phone)
                sku = sorted(skus, key=lambda k: (-counts.get(k, 0), cat[k]["price"]))[0]
                bad = qty_problem(qty, unit, cat[sku])
                if bad:
                    problems.append(f"{cat[sku]['name']}: {bad}"); continue
                new_q, _, _ = convert(qty, unit, cat[sku])
                if not force and too_big(new_q, sku, phone):
                    large.append((e, f"{fmt_qty(new_q)} {cat[sku]['unit']} {cat[sku]['name']}")); continue
                if cat[sku]["stock"] < new_q:
                    problems.append(f"{cat[sku]['name']} has only {fmt_qty(cat[sku]['stock'])} in stock"); continue
                cat[sku]["stock"] -= new_q
                nl = base_line(e.get("item"), sku, new_q)
                nl.update({"change": "added", "last_ask": False})
                order["lines"].append(nl)
                done.append(f"added {fmt_qty(new_q)} {cat[sku]['unit']} {cat[sku]['name']}")
            else:
                problems.append(f"could not tell which line to change ({describe_edit(e)})")
    if large:  # an unusually large household quantity may be a typing mistake: the owner decides
        what = ", ".join(text for _, text in large)
        trace["flags"].append("quantity sanity on edit: " + what + ", sent to owner")
        decision("edit_packed", phone, f"Order #{order['id']} — unusually large change", what, order["id"],
                 {"edits": [e for e, _ in large]})
        say(phone, f"{what} bohat zyada lag raha hai, owner se confirm karwa rahe hain. Ghalti hai to sahi number likh dein. "
            "(That is unusually large; the owner will check. If it is a mistake, send the right number.)", order_id=order["id"])
        if not done and not problems and not unclear:
            return
    if unclear and not done:
        return ask_which(order, *unclear[0], trace)
    if not done:
        return say(phone, "Maaf kijiye, yeh tabdeeli nahi ho saki: " + "; ".join(problems or ["samajh nahi aaya"]) +
                   ". Dobara likh dein? (Could not apply this change.)", order_id=order["id"])
    recalc(order)
    diff = order["total"] - old_total
    c = customer(phone)
    if order["payment"] == "credit":
        c["balance"] += diff
    order["version"] += 1
    order["versions"].append(snapshot(order, "; ".join(done)))
    ledger(order, "edit", diff)
    trace["steps"].append({"step": "edit applied", "detail": "; ".join(done) + f" · total {rs(old_total)} → {rs(order['total'])}"})
    say(phone, whatsapp_text(order) + ("\n⚠️ " + "; ".join(problems) if problems else ""), order_id=order["id"], kind="invoice")
    if unclear:
        ask_which(order, *unclear[0], trace)


def edit_draft(order, edits, trace, ask=True):
    """Changes before the order is confirmed: just fix the draft and carry on with the questions."""
    unclear = None
    for e in edits:
        if (e.get("action") == "delivery") or e.get("delivery"):
            order["delivery"] = e.get("delivery") or "tomorrow"
            continue
        options = unclear_items(order, e)
        if options:
            unclear = unclear or (e, options)
            continue
        line = find_line(order, e.get("item"), order["phone"])
        if not line:
            continue
        if e.get("action") == "remove":
            line["removed"] = True
        else:
            qty = to_number(e.get("quantity_word"), e.get("quantity"))
            if qty is not None:
                line["qty_said"], line["unit_said"] = qty, unit_of(e.get("unit"), e.get("quantity_word"))
                line["stock_ok"], line["sanity_ok"] = False, False
                line["said"] = " ".join(str(x) for x in (e.get("quantity_word") or qty, e.get("unit") or "", line["raw"]) if x != "")
                if line["sku"]:
                    settle_qty(line, order["phone"])
    trace["steps"].append({"step": "draft edited", "detail": "; ".join(describe_edit(e) for e in edits)})
    if unclear:
        return ask_which(order, *unclear, trace)
    if ask:
        advance(order, trace)


def describe_edit(e):
    a = e.get("action")
    if a == "delivery" or e.get("delivery"):
        return f"deliver {e.get('delivery') or 'later'}"
    q = " ".join(str(x) for x in (e.get("quantity_word") or e.get("quantity") or "", e.get("unit") or "") if x)
    return f"{'change' if a == 'set_qty' else a} {e.get('item') or ''} {q}".strip()


# ---------------------------------------------------------------- rule parser (used only when no model answers)

def rule_parse(text):
    t = text.lower()
    intent = "order"
    if re.search(r"kharab|ganda|complain|shikayat|late|der se|wrong|ghalat|bad|kharaab|خراب", t):
        intent = "complaint"
    elif re.search(r"\b(remove|hata|nikal|instead|kar dein|kardo|make the|change)\b", t):
        intent = "edit"
    elif t.strip().strip("!.?") in YES | NO:
        intent = "answer"
    out = {"transcript": text, "language": "roman_urdu", "intent": intent, "credit": bool(re.search(r"udhaar|udhar|credit|khata|ادھار", t)),
           "credit_amount_rs": None, "delivery": "tomorrow" if re.search(r"tomorrow|kal\b", t) and intent != "complaint" else None,
           "items": [], "edits": []}
    m = re.search(r"(\d{4,})\s*(?:rs|rupay|ka)", t)
    if m:
        out["credit_amount_rs"] = float(m.group(1))
    words = sorted({a for it in state()["catalog"].values() for a in it["aliases"]}, key=len, reverse=True)
    qty_re = r"(?<![\w.])(-?\d+(?:\.\d+)?(?![\d.])|(?:aadha|adha|sawa|dedh|derh|dhai|ek|aik|do|teen|char|panch|paanch|das|paao)\b)"
    unit_re = r"(kg|kilo|g|gram|paao|pao|dozen|darjan|pack|packet|litre|anday)?"
    for chunk in re.split(r",|\baur\b|\band\b|\n", t):
        chunk = chunk.strip()
        word = next((w for w in words if re.search(r"\b" + re.escape(w) + r"\b", chunk)), None)
        if not word:
            continue
        m = re.search(qty_re + r"\s*" + unit_re, chunk)
        qw, unit = (m.group(1), m.group(2)) if m else (None, None)
        same = bool(re.search(r"wohi|same|pichli|usual", chunk))
        if intent == "complaint":
            continue
        if intent == "edit":
            act = "remove" if re.search(r"remove|hata|nikal", chunk) else "set_qty"
            out["edits"].append({"action": act, "item": word, "quantity_word": qw, "quantity": None, "unit": unit})
        else:
            out["items"].append({"item": word, "brand": None, "quantity_word": qw, "quantity": None, "unit": unit,
                                 "same_as_last": same, "confidence": 0.6})
    if intent == "edit" and out["delivery"]:
        out["edits"].append({"action": "delivery", "delivery": out["delivery"]})
    if intent == "order" and not out["items"] and re.search(r"usual|same as last|wohi.*pichli", t):
        out["items"].append({"item": None, "same_as_last": True})
    if intent == "order" and not out["items"]:
        out["intent"] = "question" if "?" in t else "other"
    return out


# ---------------------------------------------------------------- the pipeline

def save_media(b64, mime):
    os.makedirs(MEDIA, exist_ok=True)
    raw = base64.b64decode(b64)
    ext = {"image/png": "png", "image/webp": "webp", "audio/webm": "webm", "audio/ogg": "ogg", "audio/mpeg": "mp3",
           "audio/mp4": "m4a", "audio/wav": "wav"}.get(mime.split(";")[0], "jpg" if mime.startswith("image") else "bin")
    name = hashlib.sha1(raw).hexdigest()[:16] + "." + ext
    with open(os.path.join(MEDIA, name), "wb") as f:
        f.write(raw)
    return name, hashlib.sha1(raw).hexdigest()


def transcribe(mid):
    """The words in one voice message. Uses the saved transcript, or asks the model again if it was never read."""
    with LOCK:
        found = next(((p, m) for p, chat in state()["chats"].items() for m in chat if m["id"] == mid), None)
    if not found or found[1].get("kind") != "voice" or not found[1].get("media"):
        raise ValueError("No such voice message.")
    phone, msg = found
    if not msg.get("transcript"):
        name = os.path.basename(msg["media"])
        mime = {"webm": "audio/webm", "ogg": "audio/ogg", "mp3": "audio/mpeg", "m4a": "audio/mp4", "wav": "audio/wav"}.get(name.rsplit(".", 1)[-1], "audio/ogg")
        with open(os.path.join(MEDIA, name), "rb") as f:
            audio = base64.b64encode(f.read()).decode()
        try:
            data, _ = llm.extract("voice", context_for(phone), media=(mime, audio), trace=[])
        except RuntimeError as e:
            raise ValueError(f"Could not transcribe: {e}")
        if not data.get("transcript"):
            raise ValueError("No words were heard in this voice message.")
        with LOCK:
            msg["transcript"], msg["language"] = data["transcript"], data.get("language")
            save()
    return {"transcript": msg["transcript"]}


def context_for(phone):
    cat = state()["catalog"]
    known = "; ".join(f"{it['name']} ({', '.join(it['aliases'])})" for it in cat.values())
    return f"Shop products (for spelling only): {known}\nCustomer: {customer(phone)['name']}"


def tick_label(i):
    """'2 kg chawal' under a message. A word the model repeats ('paao', unit 'paao') is shown once."""
    words = " ".join(str(x) for x in (i.get("quantity_word") or i.get("quantity") or "", i.get("unit") or "",
                                      i.get("item") or "pichli baar wala") if x).split()
    return " ".join(w for n, w in enumerate(words) if not n or w.lower() != words[n - 1].lower())


def handle(phone, text="", media=None, kind="text"):
    """One customer message in, bot reply (or owner alert) out. Every step goes into the trace."""
    with LOCK:
        s = state()
        phone = norm_phone(phone)
        c = customer(phone)
        tr = {"id": next_id("trace"), "at": now(), "phone": phone, "name": c["name"], "kind": kind, "input": text or kind,
              "steps": [], "extracted": None, "flags": [], "model": "", "tokens": {"input": 0, "output": 0, "total": 0}, "ms": 0}
        s["trace"].append(tr)
        msg = {"id": next_id("msg"), "from": "customer", "at": now(), "text": text, "kind": kind}
        media_key = None
        if media:
            name, media_key = save_media(media[1], media[0])
            msg["media"] = "/api/media/" + name
            tr["steps"].append({"step": "received " + kind, "detail": f"{media[0]}, {len(media[1]) * 3 // 4 // 1024} KB"})
        s["chats"].setdefault(phone, []).append(msg)

        if kind == "text" and not media and not re.search(r"\w", text):  # a sticker or emoji alone never changes an order
            tr["model"] = "none (sticker or emoji)"
            return finish(tr)

        # A short reply to the open question is handled in code; no model needed.
        order = order_by_id(s["sessions"].get(phone)) if s["sessions"].get(phone) else None
        if kind == "text" and list_command(phone, order, text.strip().lower().strip("!.?۔ "), tr):
            tr["model"] = "none (list handled in code)"
            return finish(tr)
        if kind == "text" and answer_which(phone, text, tr):
            tr["model"] = "none (answer handled in code)"
            return finish(tr)
        if kind == "text" and order and order.get("question") and len(text.split()) <= 4:
            if apply_answer(order, text, tr):
                tr["model"] = "none (answer handled in code)"
                return finish(tr)

        # 1) speech-to-text / OCR / text -> structured JSON
        tr["steps"].append({"step": {"voice": "speech-to-text + extraction", "photo": "OCR + extraction"}.get(kind, "extraction"),
                            "detail": "model reads the message into JSON"})
        try:
            data, info = llm.extract(kind, context_for(phone), text=text or None, media=media, trace=tr["steps"])
        except RuntimeError as e:
            tr["flags"].append(str(e))
            say(phone, "Maaf kijiye, yeh paigham parha nahi ja saka. Likh kar bhej dein? (Could not read this, please type it.)")
            return finish(tr)
        if data is None:
            data = rule_parse(text)
            tr["steps"].append({"step": "rule parser", "detail": "no model answered; parsed with fixed rules" + (f" ({info.get('error')})" if info.get("error") else "")})
        tr.update({"model": info["model"], "tokens": info["tokens"], "ms": info["ms"], "extracted": data, "raw": info.get("raw", "")})
        said = data.get("transcript") or text
        keep_minus(data, text or said)
        msg["transcript"], msg["language"] = said, data.get("language")
        msg["items"] = [{"label": tick_label(i), "box": i.get("box"), "confidence": i.get("confidence")} for i in data.get("items") or []]
        tr["steps"].append({"step": "language detection", "detail": data.get("language") or "unknown"})

        # 2) duplicate within the window (same sender, same content)
        key = media_key or re.sub(r"\W+", " ", said.lower()).strip()
        window = s["settings"].get("duplicate_window_seconds", 120)
        dup = next((r for r in reversed(s["recent"]) if r["phone"] == phone and r["key"] == key and now() - r["at"] <= window), None)
        intent = data.get("intent") or "order"
        if dup and intent == "order":
            tr["flags"].append(f"duplicate of message sent {int(now() - dup['at'])} s ago (order #{dup['order_id']})")
            decision("duplicate", phone, "Same order sent twice", f"'{said}' came again within {int(now() - dup['at'])} s. "
                     f"Not booked twice (order #{dup['order_id']}). Approve only if they really want two.", dup["order_id"],
                     {"data": data})
            say(phone, f"Yeh order pehle hi mil chuka hai (#{dup['order_id']}), dobara nahi banaya. Agar do baar chahiye to batayein. "
                "(Already received; not booked twice.)")
            return finish(tr)

        # 3) route by intent
        if intent in ("complaint", "question") or (intent in ("greeting", "other") and not data.get("items") and not data.get("edits")):
            if intent == "greeting":
                say(phone, "Assalam o Alaikum! Apna order likhein, voice note ya list ki photo bhejein. 🛒")
            else:
                tr["flags"].append(f"{intent} routed to owner")
                decision("complaint" if intent == "complaint" else "question", phone,
                         "Complaint" if intent == "complaint" else "Customer question", said)
                say(phone, "Shukriya. Aap ka paigham owner ko bhej diya gaya hai, woh khud jawab denge. "
                    "(Sent to the shop owner, they will reply.)")
            return finish(tr)

        active = next((o for o in reversed(s["orders"]) if o["phone"] == phone and o["confirmed"] and o["status"] != "delivered"), None)
        if order:  # "aur anday bhi add karo" while the list is open is just another item
            adds = [e for e in data.get("edits") or [] if (e.get("action") or "").lower() == "add" and e.get("item")]
            if adds:
                data["items"] = (data.get("items") or []) + [{k: e.get(k) for k in ("item", "quantity_word", "quantity", "unit")} for e in adds]
                data["edits"] = [e for e in data["edits"] if e not in adds]
                intent = "order" if not data["edits"] else intent
        if (intent == "edit" or data.get("edits")) and active and not order:
            edits = data.get("edits") or []
            if not edits and data.get("delivery"):
                edits = [{"action": "delivery", "delivery": data["delivery"]}]
            apply_edits(active, edits, tr)
            return finish(tr)

        if order and data.get("edits") and data.get("items"):
            edit_draft(order, data["edits"], tr, ask=False)
        if order and (intent == "edit" or data.get("edits")) and not data.get("items"):
            edit_draft(order, data.get("edits") or [{"action": "delivery", "delivery": data.get("delivery")}], tr)
            return finish(tr)

        if order and order.get("question") and intent == "answer":
            if not apply_answer(order, said, tr):
                say(phone, "Maaf kijiye, samajh nahi aaya. " + (order["question"].get("text") or ""), order["question"].get("options"))
            return finish(tr)

        if not data.get("items"):
            say(phone, "Maaf kijiye, order samajh nahi aaya. Cheez aur miqdaar likhein, jaise '2 kg chawal'. (Please write item and quantity.)")
            return finish(tr)

        added_to_list = bool(order)
        if not order:
            pay = "credit" if data.get("credit") or (c["pays"] == "credit" and not c["new"]) else "cash"
            order = new_order(phone, pay)
        elif data.get("credit"):
            order["payment"] = "credit"
        if data.get("delivery"):
            order["delivery"] = data["delivery"]
        before = len(order["lines"])
        add_lines(order, data["items"], phone, tr["flags"])
        for j in range(before, len(order["lines"])):  # the same product said again: ask, never silently double it
            new = order["lines"][j]
            new["merge"] = next((k for k in range(j) if new["sku"] and new["qty"] and not order["lines"][k]["removed"]
                                 and order["lines"][k]["sku"] == new["sku"] and order["lines"][k]["qty"]), None)
        for l in order["lines"]:
            if l.get("bad") and not l["removed"]:
                tr["flags"].append(f"invalid quantity '{l['said']}': asking again")
            if l.get("sanity") is not None:
                tr["flags"].append(f"quantity sanity: {fmt_qty(l['qty'])} for household, asking {fmt_qty(l['sanity'])}?")
            if l.get("unit_ask"):
                tr["flags"].append(f"unit conflict: '{l['said']}' could be anday or darjan")
        if order["payment"] == "credit" and c["new"] and not order["credit_ok"] and not order["waiting_owner"]:
            est = sum(l["qty"] * min(s["catalog"][k]["price"] for k in (l["options"] or [l["sku"]]))
                      for l in order["lines"] if not l["removed"] and (l["sku"] or l["options"]) and l["qty"])
            asked = max(est, float(data.get("credit_amount_rs") or 0))
            if asked > s["settings"]["new_number_credit_max"]:
                why = f"New number {phone} asks about {rs(asked)} on credit (new-number limit {rs(s['settings']['new_number_credit_max'])}). Message: '{said}'"
                tr["flags"].append("high-value credit from new number: " + rs(asked))
                decision("credit", phone, f"New number wants {rs(asked)} on udhaar", why, order["id"])
                order["waiting_owner"] = True
                recalc(order)
        tr["steps"].append({"step": "matching", "detail": "; ".join(f"{l['said'] or l['raw']} → {l['sku'] or '?'} ({l['match']})"
                                                                   for l in order["lines"])})
        s["recent"] = [r for r in s["recent"] if now() - r["at"] <= 600] + [{"phone": phone, "key": key, "at": now(), "order_id": order["id"]}]
        recalc(order)
        if added_to_list and not order["waiting_owner"] and next_question(order):
            say(phone, list_text(order), order_id=order["id"])  # show it was noted, even while a question is open
        advance(order, tr)
        return finish(tr)


def finish(tr):
    save()
    return tr


# ---------------------------------------------------------------- owner actions

def decide(did, approve, note=""):
    with LOCK:
        s = state()
        d = next((x for x in s["decisions"] if x["id"] == did), None)
        if not d or d["status"] != "pending":
            raise ValueError("That decision is already closed.")
        d["status"], d["closed_at"], d["note"] = ("approved" if approve else "rejected"), now(), note
        o = order_by_id(d["order_id"]) if d["order_id"] else None
        tr = {"steps": [], "flags": []}
        if d["kind"] == "credit" and o:
            o["waiting_owner"] = False
            if approve:
                o["credit_ok"] = True
                for l in o["lines"]:  # the owner approved this size, so no household quantity question afterwards
                    l["sanity"], l["sanity_ok"] = None, True
                say(o["phone"], "✅ Owner ne udhaar manzoor kar diya. (Credit approved.)", order_id=o["id"])
                advance(o)
            else:
                o["payment"], o["credit_ok"] = "cash", True
                say(o["phone"], "Maaf kijiye, is order par udhaar nahi ho sakta. Cash on delivery chalega? (Credit not approved; cash?)",
                    yes_no(), order_id=o["id"])
                o["question"] = {"type": "final"}
        elif d["kind"] == "edit_packed" and o:
            if approve:
                apply_edits(o, d["payload"]["edits"], tr, force=True)
            else:
                say(o["phone"], f"Order #{o['id']} pack ho chuka hai, is liye tabdeeli nahi ho saki. (Change not possible.)", order_id=o["id"])
        elif d["kind"] == "duplicate" and approve:
            say(d["phone"], "Owner ne doosra order bhi manzoor kar diya. Dobara order likh dein. (Please send it once more.)")
            s["recent"] = [r for r in s["recent"] if r["phone"] != d["phone"]]
        elif d["kind"] in ("complaint", "question") and note:
            say(d["phone"], "🧑‍💼 Owner: " + note)
        save()
        return d


def set_status(oid, status):
    with LOCK:
        o = order_by_id(oid)
        if not o or not o["confirmed"]:
            raise ValueError("Only confirmed orders can move.")
        if status not in ("new", "packed", "delivered"):
            raise ValueError("Unknown status.")
        o["status"] = status
        if status == "delivered":
            say(o["phone"], f"🚚 Order #{o['id']} deliver ho gaya. Shukriya!", order_id=o["id"])
        save()
        return o


def correct(oid, idx, sku):
    """Owner fixes a matched item. The word is learned for this customer and for everyone."""
    with LOCK:
        s = state()
        o = order_by_id(oid)
        line = o["lines"][idx]
        if sku not in s["catalog"]:
            raise ValueError("Unknown item.")
        old = line["sku"]
        word = (line["raw"] or "").lower()
        if o["confirmed"] and old:
            s["catalog"][old]["stock"] += line["qty"]
            s["catalog"][sku]["stock"] -= line["qty"]
        line["sku"], line["match"] = sku, "owner corrected"
        if not o["confirmed"]:  # the item may have had no match yet, so its quantity is worked out now
            line["unknown"], line["stock_ok"] = False, False
            settle_qty(line, o["phone"])
        if word:
            s["learned"].setdefault(o["phone"], {})[word] = sku
            meanings = [it for it in s["catalog"].values() if word in it["aliases"]]
            if len(meanings) < 2:  # "chawal" means several rices: one customer's choice must not stop asking the others
                s["learned"]["global"][word] = sku
        old_total = o["total"]
        recalc(o)
        if o["confirmed"]:
            c = customer(o["phone"])
            if o["payment"] == "credit":
                c["balance"] += o["total"] - old_total
            line["change"], line["prev_qty"] = "changed", None  # the item changed, not the quantity
            o["delivery_prev"] = None
            o["version"] += 1
            o["versions"].append(snapshot(o, f"owner corrected {word} → {s['catalog'][sku]['name']}"))
            ledger(o, "edit", o["total"] - old_total)
            say(o["phone"], whatsapp_text(o), order_id=o["id"], kind="invoice")
        else:
            advance(o)
        toast(f"Bot learned: '{word}' = {s['catalog'][sku]['name']}")
        save()
        return o


def update_item(sku, stock=None, price=None):
    with LOCK:
        it = state()["catalog"][sku]
        if stock is not None:
            it["stock"] = float(stock)
        if price is not None:
            it["price"] = float(price)
        save()
        return it


def import_data(kind, text):
    with LOCK:
        s = state()
        if kind == "catalog":
            s["catalog"] = load_catalog_csv(text)
        elif kind == "customers":
            s["customers"].update(load_customers_json(text))
        else:
            raise ValueError("kind must be catalog or customers")
        save()


def batch(text):
    """A message file: one 'phone: message' per line. Processed in order, like a WhatsApp stream."""
    done, skipped = 0, []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([^:|]+)[:|]\s*(.+)$", line)
        if not m:
            skipped.append(f"line {n}: not in 'phone: message' form")
            continue
        try:
            phone = norm_phone(m.group(1).strip())
        except ValueError:
            skipped.append(f"line {n}: '{m.group(1).strip()}' is not a valid mobile number")
            continue
        handle(phone, m.group(2))
        done += 1
    return {"processed": done, "skipped": skipped}


# ---------------------------------------------------------------- views and exports

def summary():
    s = state()
    td = today()
    sales = [e for e in s["ledger"] if e["date"] == td]
    return {"orders_today": len({e["order_id"] for e in sales}), "sales_today": sum(e["amount"] for e in sales),
            "credit_today": sum(e["amount"] for e in sales if e["payment"] == "credit"),
            "cash_today": sum(e["amount"] for e in sales if e["payment"] != "credit"),
            "low_stock": [it for it in s["catalog"].values() if it["stock"] <= it["low_level"]],
            "pending": sum(1 for d in s["decisions"] if d["status"] == "pending")}


def public_state():
    s = state()
    out = copy.deepcopy({k: s[k] for k in ("catalog", "customers", "orders", "chats", "decisions", "ledger", "settings", "toasts", "learned")})
    out["trace"] = s["trace"][-80:]
    out["summary"] = summary()
    out["models"] = llm.status()
    return out


def stock_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["sku", "name", "unit", "price", "bulk_min", "bulk_price", "stock", "low_level", "status"])
    for it in state()["catalog"].values():
        w.writerow([it["sku"], it["name"], it["unit"], it["price"], it["bulk_min"] or "", it["bulk_price"] or "",
                    fmt_qty(it["stock"]), it["low_level"], "LOW" if it["stock"] <= it["low_level"] else "ok"])
    return "﻿" + buf.getvalue()


def ledger_csv():
    s = state()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["DAILY SALES", today()])
    w.writerow(["time", "order", "customer", "phone", "entry", "amount_rs", "payment", "credit_balance_after"])
    for e in s["ledger"]:
        w.writerow([dt.datetime.fromtimestamp(e["at"]).strftime("%Y-%m-%d %H:%M"), e["order_id"], e["name"], e["phone"], e["kind"],
                    round(e["amount"]), e["payment"], round(e["balance_after"])])
    sm = summary()
    w.writerow([])
    w.writerow(["TOTAL SALES", "", "", "", "", round(sm["sales_today"])])
    w.writerow(["of which credit", "", "", "", "", round(sm["credit_today"])])
    w.writerow([])
    w.writerow(["CREDIT LEDGER (KHATA)"])
    w.writerow(["customer", "phone", "credit_limit", "balance", "available"])
    for c in s["customers"].values():
        w.writerow([c["name"], c["phone"], round(c["credit_limit"]), round(c["balance"]), round(c["credit_limit"] - c["balance"])])
    return "﻿" + buf.getvalue()


UR = {"invoice": "رسید", "order": "آرڈر", "customer": "گاہک", "item": "چیز", "qty": "مقدار", "rate": "ریٹ", "amount": "رقم",
      "total": "کل رقم", "payment": "ادائیگی", "credit": "ادھار (کھاتہ)", "cash": "نقد", "delivery": "ڈیلیوری", "removed": "ہٹا دیا",
      "changed": "تبدیل", "added": "نیا", "thanks": "شکریہ! دوبارہ تشریف لائیں", "balance": "کھاتے کا بقایا", "version": "ورژن",
      "today": "آج", "tomorrow": "کل", "date": "تاریخ", "print": "پی ڈی ایف محفوظ کریں"}
EN = {k: k.capitalize() for k in UR}
EN.update({"qty": "Qty", "credit": "Credit (khata)", "thanks": "Thank you! Please visit again", "balance": "Khata balance",
           "print": "Save as PDF", "total": "Total"})


def pdf_browser():
    """Chrome, Edge or Chromium: it already knows how to lay out Urdu and write a PDF."""
    names = [os.environ.get("CHROME_PATH", ""), shutil.which("chromium"), shutil.which("chromium-browser"),
             shutil.which("google-chrome"), shutil.which("msedge")]
    for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        if root:
            names += [os.path.join(root, "Google", "Chrome", "Application", "chrome.exe"),
                      os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe")]
    names += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    return next((n for n in names if n and os.path.isfile(n)), None)


def invoice_pdf(oid, lang="en"):
    """The invoice as real PDF bytes, or None when this computer has no browser that can make one."""
    with LOCK:
        html = invoice_html(oid, "ur" if lang == "ur" else "en")
    exe = pdf_browser()
    if not exe:
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page, out = os.path.join(tmp, "invoice.html"), os.path.join(tmp, "invoice.pdf")
        with open(page, "w", encoding="utf-8") as f:
            f.write(html)
        args = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                "--user-data-dir=" + os.path.join(tmp, "profile"), "--virtual-time-budget=8000",
                "--print-to-pdf=" + out, pathlib.Path(page).as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:  # inside a container
            args.insert(1, "--no-sandbox")
        try:
            subprocess.run(args, capture_output=True, timeout=45)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if not os.path.isfile(out):
            return None
        with open(out, "rb") as f:
            return f.read()


def invoice_html(oid, lang="en"):
    s = state()
    o = order_by_id(oid)
    if not o:
        raise ValueError("No such order.")
    ur = lang == "ur"
    L = UR if ur else EN
    st = s["settings"]
    c = customer(o["phone"])
    rows = []
    for l in o["lines"]:
        if not l["sku"] or (l["removed"] and l["change"] != "removed"):
            continue
        it = s["catalog"][l["sku"]]
        name = it["name_ur"] if ur else it["name"]
        cls = l["change"] or ""
        tag = f'<span class="tag {cls}">{L[cls]}</span>' if cls else ""
        was = f' <small>({"پہلے" if ur else "was"} {fmt_qty(l["prev_qty"])})</small>' if cls == "changed" and l.get("prev_qty") not in (None, l["qty"]) else ""
        bulk = " <small>bulk</small>" if l.get("bulk") else ""
        amt = "—" if l["removed"] else f"{l.get('total', 0):,.0f}"
        rows.append(f'<tr class="{cls}"><td>{name} {tag}</td><td class="n">{fmt_qty(l["qty"])} {it["unit"]}{was}</td>'
                    f'<td class="n">{l.get("unit_price", it["price"]):,.0f}{bulk}</td><td class="n">{amt}</td></tr>')
    when = dt.datetime.fromtimestamp(o.get("confirmed_at") or o["created"]).strftime("%d-%m-%Y %H:%M")
    pay = L["credit"] if o["payment"] == "credit" else L["cash"]
    deliv = L.get(o["delivery"], o["delivery"])
    if o.get("delivery_prev"):
        deliv = f'<mark style="background:#fef3c7">{deliv}</mark> <small>({"پہلے" if ur else "was"} {L.get(o["delivery_prev"], o["delivery_prev"])})</small>'
    v = f" · {L['version']} {o['version']}" if o["version"] > 1 else ""
    font = "'Noto Nastaliq Urdu', serif" if ur else "'Plus Jakarta Sans', system-ui, sans-serif"
    return f"""<!doctype html><html lang="{lang}" dir="{'rtl' if ur else 'ltr'}"><head><meta charset="utf-8">
<title>Invoice-{o['id']}-v{o['version']}-{lang}</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Nastaliq+Urdu:wght@400;700&family=Plus+Jakarta+Sans:wght@400;600;800&display=swap">
<style>
body{{font-family:{font};color:#0f172a;max-width:720px;margin:24px auto;padding:0 20px;{'line-height:2.2' if ur else ''}}}
.top{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:3px solid #0f172a;padding-bottom:10px}}
h1{{margin:0;font-size:24px}} .muted{{color:#64748b;font-size:13px}} table{{width:100%;border-collapse:collapse;margin-top:16px}}
th,td{{padding:8px;border-bottom:1px solid #e2e8f0;text-align:start}} th{{background:#f1f5f9;font-size:13px}} .n{{text-align:end;font-variant-numeric:tabular-nums;direction:ltr}}
tr.changed td{{background:#fef3c7}} tr.added td{{background:#d1fae5}} tr.removed td{{background:#ffe4e6;text-decoration:line-through;color:#9f1239}}
.tag{{font-size:11px;padding:1px 8px;border-radius:99px;background:#e2e8f0;text-decoration:none;display:inline-block}}
.tag.changed{{background:#f59e0b;color:#fff}} .tag.added{{background:#059669;color:#fff}} .tag.removed{{background:#e11d48;color:#fff}}
.total{{font-size:22px;font-weight:800;text-align:end;margin-top:14px}} .meta{{display:grid;grid-template-columns:1fr 1fr;gap:4px;margin-top:12px;font-size:14px}}
button{{margin-top:20px;padding:12px 22px;font-size:16px;border-radius:12px;border:0;background:#0f172a;color:#fff;cursor:pointer}}
@media print{{button{{display:none}} body{{margin:0}}}}
</style></head><body>
<div class="top"><div><h1>{st['shop_name_ur'] if ur else st['shop_name']}</h1><div class="muted"><bdi dir="ltr">{st['shop_phone']}</bdi></div></div>
<div style="text-align:end"><b>{L['invoice']} #{o['id']}{v}</b><div class="muted">{when}</div></div></div>
<div class="meta"><div>{L['customer']}: <b>{c['name']}</b></div><div dir="ltr" style="text-align:end">{c['phone']}</div>
<div>{L['payment']}: <b>{pay}</b></div><div style="text-align:end">{L['delivery']}: <b>{deliv}</b></div></div>
<table><tr><th>{L['item']}</th><th class="n">{L['qty']}</th><th class="n">{L['rate']} (Rs)</th><th class="n">{L['amount']} (Rs)</th></tr>
{''.join(rows)}</table>
<div class="total">{L['total']}: Rs {o['total']:,.0f}</div>
{f'<div class="muted" style="text-align:end">{L["balance"]}: Rs {c["balance"]:,.0f} / {c["credit_limit"]:,.0f}</div>' if o['payment'] == 'credit' else ''}
<p class="muted" style="margin-top:24px">{L['thanks']}</p>
<button onclick="print()">🖨️ {L['print']}</button>
<script>if(location.hash==='#print')setTimeout(()=>print(),700)</script>
</body></html>"""
