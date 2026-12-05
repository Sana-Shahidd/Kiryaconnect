"""Real WhatsApp, both directions, through Meta's WhatsApp Cloud API. Standard library only.

In:  Meta calls POST /webhook (its own port, so only this one address is ever put on the internet).
Out: every new bot or shop message in a real WhatsApp customer's chat is sent back to that customer.

Settings (.env):
  WHATSAPP_NUMBER           KiyaContact's number, shown in the app
  WHATSAPP_PHONE_NUMBER_ID  from Meta > WhatsApp > API Setup
  WHATSAPP_TOKEN            access token
  WHATSAPP_APP_SECRET       Meta app > Settings > Basic
  WHATSAPP_VERIFY_TOKEN     any long word you invent; type the same one in Meta's webhook form
  WHATSAPP_WEBHOOK_PORT     default 8001
"""
import base64, hashlib, hmac, json, os, queue, sys, threading, time, urllib.error, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
import engine, llm

NEEDED = ("WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_TOKEN", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN")
WINDOW = 24 * 3600  # WhatsApp allows ordinary replies only this long after the customer's last message
MAX_MEDIA = 16_000_000
INBOX = queue.Queue()


def setting(name, default=""):
    llm.load_env()
    v = os.environ.get(name, "").strip()
    return default if not v or v.startswith("paste_") else v


def connected():
    return all(setting(n) for n in NEEDED)


def log(text):
    print("WhatsApp: " + text, file=sys.stderr, flush=True)


def book():
    """Saved with the rest of the app state."""
    return engine.state().setdefault("whatsapp", {"contacts": {}, "seen": []})


def public():
    """What the screens may know. Never a token or secret."""
    number = ""
    if setting("WHATSAPP_NUMBER"):
        try:
            number = engine.norm_phone(setting("WHATSAPP_NUMBER"))
        except ValueError:
            log("WHATSAPP_NUMBER is not a valid number")
    with engine.LOCK:
        contacts = list(book()["contacts"])
    return {"number": number, "connected": connected(), "missing": [n for n in NEEDED if not setting(n)], "contacts": contacts}


def is_contact(phone):
    """True when this chat belongs to a real person on WhatsApp."""
    try:
        phone = engine.norm_phone(phone)
    except ValueError:
        return False
    with engine.LOCK:
        return phone in book()["contacts"]


# ---------------------------------------------------------------- talking to Meta

def api(url, body=None, raw=False):
    if not url.startswith("http"):
        base = setting("WHATSAPP_API_BASE", "https://graph.facebook.com")
        url = f"{base}/{setting('WHATSAPP_API_VERSION', 'v27.0')}/{url}"
    headers = {"Authorization": "Bearer " + setting("WHATSAPP_TOKEN"), "User-Agent": "kiryana/1.0"}
    data = None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
            got = r.read(MAX_MEDIA + 1)
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e)["error"]["message"]
        except Exception:
            why = e.reason
        raise RuntimeError(f"Meta said {e.code}: {why}")
    except OSError as e:
        raise RuntimeError(f"could not reach Meta ({e})")
    if len(got) > MAX_MEDIA:
        raise RuntimeError("file too large")
    return got if raw else json.loads(got or b"{}")


def payloads(to, msg):
    """One app message -> what to send. Up to three choices become tap buttons."""
    base = {"messaging_product": "whatsapp", "to": "".join(ch for ch in to if ch.isdigit())}
    text, options = msg["text"], msg.get("options") or []
    plain = lambda t: {**base, "type": "text", "text": {"body": t[:4096]}}
    if not options:
        return [plain(text)]
    if len(options) > 3:
        return [plain(text + "\n\n" + "\n".join(f"• {o['label']} (reply: {o['value']})" for o in options))]
    buttons = [{"type": "reply", "reply": {"id": str(o["value"])[:256], "title": str(o["label"])[:20]}} for o in options]
    first = [] if len(text) <= 1024 else [plain(text)]
    ask = text if not first else "Jawab chunein (choose):"
    return first + [{**base, "type": "interactive",
                     "interactive": {"type": "button", "body": {"text": ask}, "action": {"buttons": buttons}}}]


def flush():
    """Send every message the customer has not received yet."""
    if not connected():
        return
    with engine.LOCK:
        waiting = []
        for phone, c in book()["contacts"].items():
            for m in engine.state()["chats"].get(phone, []):
                if m["id"] > c["sent"] and m["from"] == "bot":
                    c["sent"] = m["id"]
                    waiting.append((phone, m, time.time() - c["last_in"] > WINDOW))
        if waiting:
            engine.save()
    for phone, m, late in waiting:
        if late:
            status = "Not sent: more than 24 hours since this customer last wrote."
        else:
            try:
                for p in payloads(phone, m):
                    api(setting("WHATSAPP_PHONE_NUMBER_ID") + "/messages", p)
                status = "sent"
            except RuntimeError as e:
                status = f"Not sent: {e}"
        if status != "sent":
            log(f"{phone}: {status}")
        with engine.LOCK:
            m["wa"] = status
            engine.save()


# ---------------------------------------------------------------- messages coming in

def receive(item):
    """One incoming WhatsApp message -> the same engine the app's chat uses."""
    try:
        phone = engine.norm_phone("+" + str(item.get("from", "")).lstrip("+"))
    except ValueError:
        return log("ignored a message without a usable phone number")
    with engine.LOCK:
        contacts = book()["contacts"]
        c = contacts.setdefault(phone, {"sent": engine.state()["seq"]["msg"], "last_in": 0})  # old test chat is never sent
        c["last_in"] = float(item.get("timestamp") or time.time())
        if item.get("name"):
            who = engine.customer(phone)
            if who.get("new"):
                who["name"] = item["name"][:60]
        engine.save()
    kind, text, media = item.get("type"), "", None
    try:
        if kind == "text":
            text = item["text"]["body"]
        elif kind == "interactive":  # a tapped button
            text = item["interactive"]["button_reply"]["id"]
        elif kind == "button":
            text = item["button"]["text"]
        elif kind in ("audio", "image"):
            part = item[kind]
            info = api(part["id"])
            data = api(info["url"], raw=True)
            mime = (part.get("mime_type") or info.get("mime_type") or "").split(";")[0]
            media = (mime, base64.b64encode(data).decode())
            text = part.get("caption", "")
        elif kind in ("sticker", "reaction"):
            return
        else:
            with engine.LOCK:
                engine.say(phone, "Sirf likha hua, voice note ya photo bhejein. (Please send text, a voice note or a photo.)")
                engine.save()
            return
        if not media and not text.strip():
            return
        engine.handle(phone, text, media, {"audio": "voice", "image": "photo"}.get(kind, "text"))
    except Exception as e:  # one bad message must not stop the line
        log(f"{phone}: could not process {kind}: {type(e).__name__}: {e}")
        with engine.LOCK:
            engine.say(phone, "Maaf kijiye, yeh paigham parha nahi ja saka. Dobara bhejein? (Could not read this, please send again.)")
            engine.save()


def accept(body):
    """Queue the new messages in one webhook call. Meta repeats calls, so each message id counts once."""
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            v = change.get("value", {})
            if v.get("metadata", {}).get("phone_number_id") != setting("WHATSAPP_PHONE_NUMBER_ID"):
                continue
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in v.get("contacts", [])}
            for m in v.get("messages", []):
                with engine.LOCK:
                    seen = book()["seen"]
                    if not m.get("id") or m["id"] in seen:
                        continue
                    seen.append(m["id"])
                    del seen[:-1000]
                    engine.save()
                INBOX.put({**m, "name": names.get(m.get("from"))})


def signed(raw, header):
    secret = setting("WHATSAPP_APP_SECRET")
    good = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return bool(secret) and hmac.compare_digest(good.encode(), (header or "").encode())


class Webhook(BaseHTTPRequestHandler):
    def reply(self, status, text=""):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # Meta checks the address once
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        token = setting("WHATSAPP_VERIFY_TOKEN")
        if u.path == "/webhook" and q.get("hub.mode") == "subscribe" and token \
                and hmac.compare_digest(q.get("hub.verify_token", "").encode(), token.encode()):
            return self.reply(200, q.get("hub.challenge", ""))
        self.reply(403 if u.path == "/webhook" else 404)

    def do_POST(self):
        if urlparse(self.path).path != "/webhook":
            return self.reply(404)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= 1_000_000:
                return self.reply(413)
            raw = self.rfile.read(n)
            if not signed(raw, self.headers.get("X-Hub-Signature-256")):
                return self.reply(401)
            accept(json.loads(raw))
        except (ValueError, AttributeError, TypeError):
            return self.reply(400)
        self.reply(200, "ok")

    def log_message(self, fmt, *args):
        pass  # the address line can carry the verify token


def work():
    while True:
        try:
            receive(INBOX.get(timeout=1))
        except queue.Empty:
            pass
        except Exception as e:
            log(f"{type(e).__name__}: {e}")


def send_loop():
    while True:
        time.sleep(1)
        try:
            flush()
        except Exception as e:
            log(f"{type(e).__name__}: {e}")


def start(host="127.0.0.1"):
    if not connected():
        return log("not connected (add the WHATSAPP_ settings to .env). The in-app chat works without it.")
    port = int(setting("WHATSAPP_WEBHOOK_PORT", "8001"))
    server = ThreadingHTTPServer((host, port), Webhook)
    for job in (server.serve_forever, work, send_loop):
        threading.Thread(target=job, daemon=True).start()
    log(f"connected. Webhook on port {port}, path /webhook")
